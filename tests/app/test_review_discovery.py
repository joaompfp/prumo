from dataclasses import replace
from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient

from app import cms_comparisons, cms_reads, discovery, notebook, notebook_chart, reads
from app.main import create_app
from ingest.db import open_db
from tests.app.conftest import HICP
from tests.app.test_cms_multiseries import chart_body, publish, site
from tests.app.test_discovery_search import _catalogue_row, _FakeDb
from tests.app.test_notebook_chart import build_site


def test_reviewed_vocabulary_and_portugal_ranking(monkeypatch):
    rows = [_catalogue_row(0, geography='DE'), _catalogue_row(1, geography='PT')]
    monkeypatch.setattr(reads, 'catalogue', lambda db, **options: rows)
    page = reads.search_page(_FakeDb(), 'inflation')
    assert len(page.rows) == 2
    assert page.rows[0].geography_text == 'Portugal'
    assert reads.search_page(_FakeDb(), 'inflation Germany').rows[0].geography_text == 'Alemanha'
    assert discovery.terms('electricidade') == discovery.terms('eletricidade')
    assert sorted(['Índia', 'Bulgária', 'Bélgica', 'Brasil'], key=discovery.sort_key) == [
        'Bélgica', 'Brasil', 'Bulgária', 'Índia']


def test_family_identity_keeps_statistical_dimensions_separate():
    baseline = _catalogue_row(1)
    assert discovery.family_key(baseline) == discovery.family_key(baseline | {'geography': 'ES'})
    for key, value in [('source', 'worldbank'), ('frequency', 'A'), ('unit', 'EUR'),
                       ('base_year', 2021), ('seasonal_adjustment', 'SA'), ('multiplier', 6)]:
        assert discovery.family_key(baseline) != discovery.family_key(baseline | {key: value})


def test_family_country_filter_and_coverage_are_rendered(site_path):
    db = open_db(site_path)
    try:
        row = next(row for row in reads.catalogue(db, fresh=True) if row['id'] == HICP)
        page = reads.search_page(db, family=discovery.family_key(row), geography='PT')
        assert page.rows and page.rows[0].coverage_text
        assert all(item.geography_text == 'Portugal' for item in page.rows)
    finally:
        db.close()


def test_theme_catalogue_groups_by_family_key_and_shows_true_coverage(monkeypatch):
    rows = [
        _catalogue_row(0),
        _catalogue_row(1) | {'seasonal_adjustment': 'SA'},
        _catalogue_row(2, source='eurostat'),
    ]
    monkeypatch.setattr(reads, 'catalogue', lambda db, **options: rows)
    db = _FakeDb()
    page = reads.theme(db, 'economy')
    assert page is not None

    # Three actual family keys share one translated title; none is merged away.
    assert len(page.groups) == 3
    titles = [group.title for group in page.groups]
    assert len(set(titles)) == 3
    assert any('ajustada de sazonalidade' in title for title in titles)
    assert any('Eurostat' in title for title in titles)

    listed = {row.id: row for group in page.groups for row in group.rows}
    searched = {row.id: row for row in reads.search_page(db, '').rows}
    assert set(listed) == set(searched)
    for series_id, row in listed.items():
        assert row.coverage_text
        assert row.coverage_text == searched[series_id].coverage_text
        assert '2020' in row.coverage_text and '2026' in row.coverage_text


def test_sparse_union_is_explicit_and_old_links_keep_their_periods(tmp_path):
    a, b = 'ine.hicp.PT', 'ine.unemp.PT'
    path = build_site(tmp_path, [
        {'id': a, 'key': 'hicp_yoy.PT.M', 'unit': '%',
         'periods': {'2026-01': '2.10', '2026-02': '2.20', '2026-03': '2.30'}},
        {'id': b, 'key': 'unemployment_rate.PT.M', 'unit': '%',
         'periods': {'2026-01': '5.10', '2026-02': '5.20'}},
    ], name='union.db')
    db = open_db(path)
    try:
        common = notebook.page(db, (a, b)).chart_panel
        union = notebook.page(db, (a, b), chart_settings=replace(
            notebook_chart.ChartSettings(), coverage='all')).chart_panel
        assert len(common.table_rows) == 2
        assert len(union.table_rows) == 3
        assert union.table_rows[0].cells[1].missing
        assert 'sem interpolação' in union.alignment_text
        parsed = notebook_chart.parse_settings({'cobertura': ['all']}, (a, b))
        assert parsed.coverage == 'all'
        params = parse_qs(urlsplit(notebook.selection_path((a, b), chart=parsed)).query)
        assert notebook_chart.parse_settings(params, (a, b)) == parsed
    finally:
        db.close()


def test_cms_owns_examples_and_coverage(tmp_path):
    path, cms = site(tmp_path)
    body = chart_body(comparison_group='portugal', notebook_example=True, coverage='all')
    publish(cms, 'exemplo-publicado', body)
    cms.create('chart', 'exemplo-privado', body, actor='owner', note='rascunho')
    db = open_db(path)
    try:
        examples = cms_comparisons.notebook_examples(db)
        assert len(examples) == 1 and examples[0].published_path == '/comparar/exemplo-publicado'
        assert 'cobertura=all' in examples[0].notebook_path
        view = cms_reads.public_chart(db, 'exemplo-publicado')
        assert view.analysis.settings.coverage == 'all'
    finally:
        db.close()
    response = TestClient(create_app(str(path))).get('/caderno')
    assert response.status_code == 200
    assert 'exemplo-publicado' in response.text and 'exemplo-privado' not in response.text
    assert 'doze indicadores' in response.text


def test_comparison_search_preserves_published_filter(tmp_path):
    path, cms = site(tmp_path)
    publish(cms, 'publicado', chart_body(comparison_group='portugal'))
    cms.create('chart', 'privado', chart_body(comparison_group='portugal'), actor='owner', note='criar')
    db = open_db(path)
    try:
        assert cms_comparisons.index(db, query='revista', theme='economy').count == 1
        assert cms_comparisons.index(db, query='nada-distante').count == 0
        assert cms_comparisons.index(db, theme='energy').count == 0
    finally:
        db.close()
