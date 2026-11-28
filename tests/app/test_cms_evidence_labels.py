"""Rendered contracts for the shared CMS evidence fragment.

Every document here is published through the real CMS service, then read through the public
application or the exact private preview template. The assertions inspect the rendered labels,
table headings, accessible names and provenance values, not merely the route status or the chosen
template. A synthetic page-shaped mapping previously made ``page.copy`` resolve ``dict.copy`` and
silently emptied the evidence labels.
"""
from __future__ import annotations

import re

from fastapi.testclient import TestClient

from app import reads
from app.main import _templates, create_app
from backoffice.cms import Cms
from ingest.db import open_db
from presentation.notebook import text as notebook_text
from tests.app.conftest import EUROSTAT, T1
from tests.app.test_notebook_chart import build_site

A = "ine.hicp_labels.PT"
B = "ine.unemp_labels.PT"
C = "ine.credit_labels.PT"
PARTNER_ID = "eurostat.credit_labels.PT"

REQUIRED_SUMMARIES = (
    "Definições e fontes das séries",
    "Ver tabela completa do gráfico",
)
PROVENANCE_SUMMARIES = (
    "Ver proveniência do último período comum",
    "Ver proveniência dos períodos originais",
    "Ver entradas originais e proveniência",
)
REQUIRED_DEFINITION_LABELS = {"Unidade", "Frequência", "Geografia", "Fonte", "Licença"}
REQUIRED_COPY_FIELDS = (
    "chart_definition_summary",
    "chart_table_summary",
    "chart_table_period",
    "chart_provenance_summary",
    "chart_provenance_summary_own",
    "chart_meta_unit",
    "chart_meta_frequency",
    "chart_meta_geography",
    "chart_meta_period",
    "chart_meta_licence",
    "chart_meta_terms",
    "chart_evidence_summary",
    "chart_evidence_method",
    "chart_evidence_source_unit",
    "chart_evidence_chart_unit",
)


def monthly(start_year: int, end_year: int, first: str) -> dict[str, str]:
    """Twelve monthly tokens per year, shifted by a tenth each year to exercise calculations."""
    base = int(first.split(".")[0])
    out: dict[str, str] = {}
    for year in range(start_year, end_year + 1):
        value = f"{base + (year - start_year) / 10:.1f}"
        for month in range(1, 13):
            out[f"{year:04d}-{month:02d}"] = value
    return out


def site(tmp_path):
    return build_site(tmp_path, [
        {"id": A, "key": "hicp_yoy.PT.M", "unit": "%",
         "periods": monthly(2022, 2026, "2.0"), "at": T1},
        {"id": B, "key": "unemployment_rate.PT.M", "unit": "%",
         "periods": monthly(2022, 2026, "6.0"), "at": T1},
        {"id": C, "key": "credit_consumer.PT.M", "unit": "MEUR",
         "periods": monthly(2022, 2026, "10.0"), "at": T1},
        {"id": PARTNER_ID, "key": "credit_consumer.PT.M", "unit": "MEUR",
         "source": EUROSTAT, "periods": monthly(2022, 2026, "20.0"), "at": T1},
    ], name="cms-evidence-labels.db")


def chart_body(**overrides):
    data = {
        "title": "Comparação com rótulos",
        "note": "Uma leitura publicada pelo CMS.",
        "series_a": A,
        "series_b": B,
        "derived_key": None,
        "window": "max",
        "scale": "single",
        "day": None,
    }
    data.update(overrides)
    return data


def page_body(blocks, title="Página com gráfico"):
    return {"title": title, "introduction": "Introdução escrita no CMS.",
            "section": "general", "blocks": blocks}


def publish(cms: Cms, kind: str, slug: str, body: dict) -> dict:
    meta = cms.create(kind, slug, body, actor="owner", note="criar")
    return cms.publish(kind, slug, meta["version"], actor="owner", note="publicar")


def rendered(client: TestClient, path: str, prefix: str | None = None) -> str:
    headers = {"X-Forwarded-Prefix": prefix} if prefix else {}
    response = client.get(path, headers=headers)
    assert response.status_code == 200, path
    return response.text


def element_text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def summaries(html: str) -> list[str]:
    return [element_text(item) for item in
            re.findall(r"<summary[^>]*>(.*?)</summary>", html, re.S)]


def definitions(html: str) -> list[str]:
    return [element_text(item) for item in re.findall(r"<dt[^>]*>(.*?)</dt>", html, re.S)]


def headings(html: str) -> list[str]:
    return [element_text(item) for item in
            re.findall(r"<th[^>]*>(.*?)</th>", html, re.S)]


def assert_complete_evidence(html: str) -> None:
    """The rendered evidence contract: named disclosures, labels, table and region name."""
    labels = summaries(html)
    assert all(label for label in labels), labels
    for required in REQUIRED_SUMMARIES:
        assert required in labels, labels
    assert any(required in labels for required in PROVENANCE_SUMMARIES), labels

    raw_definitions = re.findall(r"<dt[^>]*>(.*?)</dt>", html, re.S)
    assert all(item.strip() for item in raw_definitions), raw_definitions
    assert REQUIRED_DEFINITION_LABELS <= set(definitions(html)), definitions(html)

    table_headings = headings(html)
    assert table_headings[0] == "Período", table_headings
    assert all(item for item in table_headings), table_headings
    assert any("(%)" in item or "(milhões de euros)" in item or "(p.p.)" in item
               for item in table_headings), table_headings

    region_names = re.findall(r'role="region" aria-label="([^"]*)"', html)
    assert "Ver tabela completa do gráfico" in region_names, region_names
    assert "<summary></summary>" not in html
    assert "<dt></dt>" not in html
    assert "<th scope=\"col\"></th>" not in html


def render_preview(name: str, view, admin_base: str) -> str:
    return _templates().env.get_template(name).render(
        page=view, preview=True, admin_base=admin_base, base="/dados", nav=[],
        path=f"{admin_base}/preview")


def test_published_comparison_transformation_keeps_every_mandatory_label(tmp_path):
    path = site(tmp_path)
    cms = Cms(path, path)
    publish(cms, "chart", "rotulos", chart_body(
        frequency="annual", transform="pp", base="2025", comparison_group="portugal"))

    with TestClient(create_app(str(path))) as client:
        html = rendered(client, "/comparar/rotulos")
        mounted = rendered(client, "/comparar/rotulos", prefix="/dados")

    assert_complete_evidence(html)
    assert "Método" in definitions(html) and "Fórmula" in definitions(html)
    assert "Arredondamento" in definitions(html)
    assert "Unidade da fonte" in definitions(html)
    assert "Unidade do gráfico" in definitions(html)
    assert "CC BY 4.0" in html and "termos" in html
    assert "https://www.ine.pt/x/terms" in html
    # The annual calculation keeps the original monthly tokens in closed disclosures.
    assert "2.0" in html and "2.1" in html
    assert "6.0" in html and "6.1" in html
    assert 'href="/series/ine.hicp_labels.PT"' in html
    assert 'href="/dados/series/ine.hicp_labels.PT"' in mounted
    assert "Recolhido" in headings(html)


def test_standalone_chart_and_embedded_block_share_the_same_contract(tmp_path):
    path = site(tmp_path)
    cms = Cms(path, path)
    publish(cms, "chart", "duplo", chart_body(
        series_extra=[C], scale="dual", axes=[0, 0, 1], comparison_group=None,
        title="Unidades diferentes"))
    publish(cms, "page", "pagina-grafico", page_body([
        {"type": "text", "text": "Texto antes do gráfico."},
        {"type": "chart", "chart_slug": "duplo"},
    ]))

    with TestClient(create_app(str(path))) as client:
        standalone = rendered(client, "/graficos/duplo")
        embedded = rendered(client, "/paginas/pagina-grafico", prefix="/dados")

    for html in (standalone, embedded):
        assert_complete_evidence(html)
        assert "milhões de euros" in html and "%" in html
        assert "Portugal" in html

    assert "Texto antes do gráfico." in embedded
    assert 'href="/dados/series/ine.credit_labels.PT"' in embedded
    assert 'href="/dados/graficos/duplo"' in embedded
    assert embedded.count("Definições e fontes das séries") == 1


def test_caderno_reads_the_same_explicit_evidence_contract(tmp_path):
    path = site(tmp_path)
    with TestClient(create_app(str(path))) as client:
        html = rendered(client, f"/caderno?s={A}&s={B}")

    assert_complete_evidence(html)
    assert "Definições e fontes das séries" in summaries(html)
    assert 'href="/series/ine.hicp_labels.PT"' in html
    assert "Unidade" in definitions(html) and "Licença" in definitions(html)


def test_private_static_previews_keep_labels_and_stay_script_free(tmp_path):
    path = site(tmp_path)
    cms = Cms(path, path)
    publish(cms, "chart", "rotulos", chart_body(
        frequency="annual", transform="pp", base="2025", comparison_group="portugal"))
    publish(cms, "page", "pagina-grafico", page_body([
        {"type": "chart", "chart_slug": "rotulos"},
    ]))

    chart_name, chart_view = cms.preview("chart", "rotulos")
    assert chart_name is not None and chart_view is not None
    chart_html = render_preview(chart_name, chart_view,
                                "/dados/admin/cms/graficos/rotulos")
    page_name, page_view = cms.preview("page", "pagina-grafico")
    assert page_name is not None and page_view is not None
    page_html = render_preview(page_name, page_view,
                               "/dados/admin/cms/page/pagina-grafico")

    for html in (chart_html, page_html):
        assert "Pré-visualização" in html
        assert_complete_evidence(html)
        assert "<script src=" not in html.lower()
        assert "/static/js/prumo-charts" not in html
    assert 'href="/dados/admin/cms/graficos/rotulos"' in chart_html
    assert 'href="/dados/admin/cms/page/pagina-grafico"' in page_html


def test_withheld_source_drops_only_its_block_and_preserves_the_other_labels(tmp_path):
    path = site(tmp_path)
    cms = Cms(path, path)
    publish(cms, "chart", "rotulos", chart_body(
        frequency="annual", transform="pp", base="2025", comparison_group="portugal"))
    publish(cms, "chart", "parceiro", chart_body(
        title="Gráfico do parceiro", series_a=PARTNER_ID, series_b=None,
        scale="single", frequency="annual", transform="original", comparison_group=None))
    publish(cms, "page", "pagina-grafico", page_body([
        {"type": "chart", "chart_slug": "rotulos"},
        {"type": "chart", "chart_slug": "parceiro"},
    ]))

    db = open_db(path)
    try:
        db.conn.execute("UPDATE source SET redistribution_ok = 0 WHERE name = 'eurostat'")
    finally:
        db.close()
    reads.clear_cache()

    with TestClient(create_app(str(path))) as client:
        html = rendered(client, "/paginas/pagina-grafico")
        unavailable = client.get("/graficos/parceiro")

    assert_complete_evidence(html)
    assert "Gráfico do parceiro" not in html
    assert 'href="/graficos/parceiro"' not in html
    assert "Parte desta página não está disponível neste momento." in html
    assert unavailable.status_code == 404


def test_mandatory_evidence_copy_is_never_an_empty_string():
    copy = notebook_text("pt")
    for name in REQUIRED_COPY_FIELDS:
        assert getattr(copy, name, "").strip(), name
