"""R0.1/R1.1/R1.3 completion regressions for shared chart evidence.

The simple one/two-series CMS path keeps its reviewed chart geometry but must render the
same evidence contract as the Caderno: named labels, licence, exact original tokens and a
completed INE attribution. These tests publish through the real CMS service and read the
real standalone, embedded, private-preview and notebook routes.
"""
from __future__ import annotations

import re
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app import country_comparisons
from app.formatting import localize_exact, prepare_value
from app.main import _templates, create_app
from backoffice.cms import Cms
from ingest.db import open_db
from ingest.models import SeriesSpec
from ingest.registry import sync_registry
from tests.app.conftest import T1, fetch

A = "ine.ine_evidence_a.PT"
B = "ine.ine_evidence_b.PT"
NATIVE = "0012345:Dim2=PT"
INE_ATTRIBUTION = (
    "Fonte: Instituto Nacional de Estatística, IP – Portugal "
    "(identificação da informação estatística referida, período de referência da informação)")
INE = SimpleNamespace(
    name="ine", licence="CC BY 4.0", licence_url="https://www.ine.pt/x/terms",
    attribution=INE_ATTRIBUTION, redistribution_ok=True)


def _source():
    from ingest.models import SourceSpec
    return SourceSpec(name="ine", licence=INE.licence, licence_url=INE.licence_url,
                      attribution=INE.attribution, redistribution_ok=True)


def site(tmp_path, *, frequency="M", periods=None, name="review-evidence.db"):
    path = tmp_path / name
    rows = periods or {"2026-08": "1.23456", "2026-09": "2.34567"}
    db = open_db(path)
    try:
        specs = [
            SeriesSpec(id=A, source=_source(), indicator_key="credit_consumer.PT.M",
                       role="primary", theme="economy", geography="PT", frequency=frequency,
                       unit="MEUR", active=True, native_code=NATIVE),
            SeriesSpec(id=B, source=_source(), indicator_key="credit_housing.PT.M",
                       role="primary", theme="economy", geography="PT", frequency=frequency,
                       unit="MEUR", active=True, native_code=NATIVE),
        ]
        sync_registry(db, specs)
        fetch(db, A, rows, T1)
        b_rows = rows if frequency == "PT15M" else {
            "2026-08": "3.45678", "2026-09": "4.56789"}
        fetch(db, B, b_rows, T1)
    finally:
        db.close()
    return path


def chart_body(series_a=A, series_b=None, title="Gráfico simples"):
    return {"title": title, "note": "", "series_a": series_a, "series_b": series_b,
            "derived_key": None, "window": "max", "scale": "single", "day": None}


def publish(cms, kind, slug, body):
    meta = cms.create(kind, slug, body, actor="owner", note="criar")
    return cms.publish(kind, slug, meta["version"], actor="owner", note="publicar")


def rendered(client, path):
    response = client.get(path)
    assert response.status_code == 200, path
    return response.text


def assert_evidence(html):
    assert "Definições e fontes das séries" in html
    assert "Ver tabela completa do gráfico" in html
    for label in ("Unidade", "Frequência", "Geografia", "Fonte", "Licença"):
        assert f">{label}<" in html, label
    assert "CC BY 4.0" in html
    assert "identificação da informação estatística referida" not in html
    assert "período de referência: setembro de 2026" in html
    assert NATIVE in html
    assert 'class="original-value"' in html
    assert "1.23456" in html


def test_localize_exact_preserves_leading_zeros_and_raw_token():
    assert localize_exact("00123") == "00123"
    assert localize_exact("000.500") == "000,500"
    prepared = prepare_value("00123")
    assert prepared.token == "00123"
    assert prepared.exact == "00123"
    assert prepared.display == "123"


def test_simple_cms_charts_render_complete_shared_evidence(tmp_path):
    path = site(tmp_path)
    cms = Cms(path, path)
    publish(cms, "chart", "um-simples", chart_body())
    publish(cms, "chart", "dois-simples",
            chart_body(series_b=B, title="Dois simples"))
    publish(cms, "page", "pagina-simples", {
        "title": "Página simples", "introduction": "Introdução.",
        "section": "general", "blocks": [
            {"type": "chart", "chart_slug": "um-simples"},
            {"type": "chart", "chart_slug": "dois-simples"},
        ]})

    with TestClient(create_app(str(path))) as client:
        one = rendered(client, "/graficos/um-simples")
        two = rendered(client, "/graficos/dois-simples")
        embedded = rendered(client, "/paginas/pagina-simples")

    for html in (one, two, embedded):
        assert_evidence(html)
    assert embedded.count("Definições e fontes das séries") == 2
    assert one.count('class="original-value"') >= 2
    assert two.count('class="original-value"') >= 2

    name, view = cms.preview("chart", "um-simples")
    preview = _templates().env.get_template(name).render(
        page=view, preview=True, admin_base="/dados/admin/cms/graficos/um-simples",
        base="/dados", nav=[], path="/dados/admin/cms/graficos/um-simples/preview")
    assert_evidence(preview)
    assert "Pré-visualização" in preview

    page_name, page_view = cms.preview("page", "pagina-simples")
    page_preview = _templates().env.get_template(page_name).render(
        page=page_view, preview=True, admin_base="/dados/admin/cms/page/pagina-simples",
        base="/dados", nav=[], path="/dados/admin/cms/page/pagina-simples/preview")
    assert page_preview.count("Definições e fontes das séries") == 2
    assert_evidence(page_preview)


def test_caderno_chart_table_carries_exact_original_tokens(tmp_path):
    path = site(tmp_path)
    with TestClient(create_app(str(path))) as client:
        html = rendered(client, f"/caderno?s={A}&s={B}")

    assert_evidence(html)
    assert html.count('class="original-value"') >= 2
    assert "Token de origem: <code>1.23456</code>" in html


def test_country_comparison_side_completes_the_ine_attribution():
    row = {"id": A, "family": "credit_consumer", "geography": "PT", "source": "ine",
           "attribution": INE_ATTRIBUTION, "unit": "MEUR", "native_code": NATIVE,
           "licence": "CC BY 4.0", "licence_url": INE.licence_url}
    db = SimpleNamespace(public_provenance_at=lambda *_: None)
    side = country_comparisons._side(
        db, row, {"value_text": "1.23456", "status_flag": None}, "2026-09", "M", "pt")
    assert "Crédito ao consumo" in side.attribution
    assert "período de referência: setembro de 2026" in side.attribution
    assert NATIVE in side.attribution
    assert "identificação da informação estatística referida" not in side.attribution


def test_annual_recovery_link_resets_coverage_to_common(tmp_path):
    path = site(tmp_path)
    with TestClient(create_app(str(path))) as client:
        html = rendered(client, f"/caderno?s={A}&transformacao=base100&cobertura=all")

    href = re.search(r'href="([^"]*frequencia=anual[^"]*)"', html)
    assert href is not None
    target = href.group(1)
    assert "frequencia=anual" in target
    assert "transformacao=base100" in target
    assert "cobertura=all" not in target


def test_pt15m_coverage_all_is_refused_explicitly(tmp_path):
    path = site(tmp_path, frequency="PT15M", name="review-evidence-15m.db", periods={
        "2026-11-01T00:00:00+00:00": "10.0",
        "2026-11-01T00:15:00+00:00": "11.0",
    })
    with TestClient(create_app(str(path))) as client:
        html = rendered(
            client, f"/caderno?s={A}&cobertura=all&dia=2026-11-01")

    assert "Todos os períodos não está disponível para séries de intervalos de 15 minutos." in html
    assert 'data-chart-state="unavailable"' in html
    assert "chart-data" not in html
