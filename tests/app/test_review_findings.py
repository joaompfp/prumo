import pytest

from app import reads
from app.formatting import is_later
from backoffice.cms_forms import FormError, validate_document
from ingest.db import open_db
from tests.app.conftest import HICP
from tests.app.test_cms_multiseries import chart_body
from tests.app.test_discovery_search import _catalogue_row, _FakeDb


def test_confirmation_compares_full_instants_not_minute_labels(site_path):
    db = open_db(site_path)
    try:
        raw = db.public_provenance(HICP)
        raw['fetched_at'] = '2026-11-28T00:00:00+00:00'
        view = reads.provenance_view(raw, 'M', 'pt',
            confirmed_at='2026-11-28T00:00:30+00:00', confirmed_shortcut=True)
        assert view.confirmation_later and view.confirmation_shortcut
        assert view.confirmed_text == view.fetched_text
        assert not is_later('2026-11-28T01:00:00+01:00', raw['fetched_at'])
    finally:
        db.close()


def test_invalid_second_theme_targets_the_actual_second_control():
    body = {'title': 'Página', 'section': 'general', 'blocks': [
        {'type': 'themes', 'title': 'Temas', 'themes': ['economy', 'not-a-theme!']}]}
    with pytest.raises(FormError) as error:
        validate_document('page', body)
    assert error.value.field == 'block_theme_0_1'


def test_incompatible_coverage_targets_coverage_control():
    body = chart_body(coverage='all', transform='base100', frequency='annual', base='2022')
    with pytest.raises(FormError) as error:
        validate_document('chart', body)
    assert error.value.field == 'coverage'


def test_employment_query_prefers_employment_over_substring_unemployment(monkeypatch):
    rows = [_catalogue_row(0, family='unemployment_rate'),
            _catalogue_row(1, family='worldbank_employment_rate', source='worldbank')]
    monkeypatch.setattr(reads, 'catalogue', lambda db, **options: rows)
    for query in ('emprego', 'employment'):
        page = reads.search_page(_FakeDb(), query)
        assert page.rows[0].family_title == 'Taxa de emprego'
        assert all(item.coverage_text for item in page.rows)


def test_distinct_family_dimensions_have_distinct_reader_labels(monkeypatch):
    rows = [_catalogue_row(0) | {'base_year': 2015, 'seasonal_adjustment': 'SA'},
            _catalogue_row(1) | {'base_year': 2021, 'seasonal_adjustment': 'NSA', 'multiplier': 1}]
    monkeypatch.setattr(reads, 'catalogue', lambda db, **options: rows)
    page = reads.search_page(_FakeDb(), '')
    assert len({label for key, label in page.family_options}) == 2
    assert all(row.definition_text for row in page.rows)


def test_invalid_export_format_is_noindex(client):
    for route in (f'/series/{HICP}.csv', '/calculadas/nonexistent.csv'):
        response = client.get(route + '?formato=invalid')
        assert response.status_code == 400
        assert response.headers['x-robots-tag'] == 'noindex, follow'


def test_css_fonts_match_the_versioned_preloads():
    import re
    from urllib.parse import parse_qs, urlsplit

    from app import assets

    css = assets.STATIC_ROOT / 'css/fonts.css'
    for value in re.findall(r'url\("([^"]+)"\)', css.read_text()):
        parsed = urlsplit(value)
        relative = (css.parent / parsed.path).resolve().relative_to(assets.STATIC_ROOT)
        assert parse_qs(parsed.query)['v'] == [assets.content_version(str(relative))]


def test_changed_asset_bytes_never_retain_old_immutable_promise(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import assets

    file = tmp_path / 'a.css'
    file.write_text('first')
    monkeypatch.setattr(assets, 'STATIC_ROOT', tmp_path)
    original = assets.asset_url('a.css')
    file.write_text('other')
    assert assets.asset_url('a.css') != original
    # The policy can be exercised against the same isolated file root.
    from fastapi import FastAPI
    app = FastAPI()
    app.mount('/static', assets.VersionedStaticFiles(directory=tmp_path))
    response = TestClient(app).get(original)
    assert response.text == 'other' and response.headers['Cache-Control'] == 'no-cache'
