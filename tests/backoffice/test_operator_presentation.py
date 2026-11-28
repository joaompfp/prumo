"""R3.1/R3.2 operator presentation and form recovery.

These tests exercise the real backoffice app over a migrated database and populated CMS
documents: PT-PT operator labels, code-driven colour, a report-age component with
machine-readable times, one create action per CMS section, non-tab section links, 422
recovery that keeps the submitted draft and opens the right form, and a private static
SVG preview of a populated page and chart.
"""
import re
from pathlib import Path

import pytest

from tests.backoffice.conftest import NOW
from tests.backoffice.test_cms_routes import ORIGIN, chart_create, page_create, page_form
from tests.backoffice.test_cms_routes import Env as CmsEnv

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def populated_cms(tmp_path):
    env = CmsEnv(tmp_path)
    return env, _populated_chart_and_page(env)


def _populated_chart_and_page(env):
    """A published chart and a published page that uses it, both real CMS documents."""
    c = env.client()
    assert chart_create(c).status_code == 303
    assert c.post("/cms/chart/inflacao/publish",
                  data={"version": "1", "note": "publicar gráfico"},
                  headers=ORIGIN).status_code == 303
    assert page_create(c, slug="retrato", title="Retrato da inflação").status_code == 303
    blocks = [
        {"type": "hero", "title": "O que mudou"},
        {"type": "text", "text": "A leitura usa valores publicados e períodos observados."},
        {"type": "chart", "chart_slug": "inflacao"},
    ]
    assert c.post("/cms/page/retrato/save",
                  data=page_form(1, title="Retrato da inflação", blocks=blocks),
                  headers=ORIGIN).status_code == 303
    assert c.post("/cms/page/retrato/publish",
                  data={"version": "2", "note": "publicar página"},
                  headers=ORIGIN).status_code == 303
    return c


# --- Operator presentation -------------------------------------------------------------------

def test_navigation_names_the_public_home_pipeline_and_calculated_series(env):
    nav = re.search(r'<nav class="nav".*?</nav>', env.client().get("/").text, re.S).group(0)
    assert "Página inicial pública" in nav
    assert "Estado do pipeline" in nav
    assert "Séries calculadas" in nav
    assert ">Página inicial<" not in nav
    assert ">Visão geral<" not in nav
    assert ">Calculadas<" not in nav


def test_report_age_is_a_component_with_a_readable_pt_time(env):
    clock = [NOW]
    from fastapi.testclient import TestClient

    from backoffice.app import create_app
    c = TestClient(create_app(env.db_path, env.registry, now=lambda: clock[0],
                              monotonic=lambda: 0.0), base_url="http://localhost")
    html = c.get("/").text
    assert "status report generated" not in html
    assert "Relatório de estado gerado em" in html
    assert (f'<time datetime="{NOW.isoformat()}" title="{NOW.isoformat()}">'
            '14/11/2026, 12:00 UTC</time>') in html
    assert "0 s" in html and "30 s" in html


def test_derived_states_are_pt_and_colour_still_comes_from_the_code(make_env, monkeypatch):
    from presentation.catalog import pt
    from tests.backoffice.test_app_derived import CHG, TITLES, _derive_yoy, _env
    for key, title in TITLES.items():
        monkeypatch.setitem(pt.TITLES, key, title)
    env = _env(make_env)
    _derive_yoy(env)  # YOY is current; CHG has base data but no derived run
    html = env.client().get("/derived").text
    assert "Séries calculadas" in html
    assert "No derived series" not in html
    assert "nunca calculada" in html
    row = re.search(rf'<tr class="derived-row" id="row-{re.escape(CHG)}"[^>]*>.*?</tr>',
                    html, re.S).group(0)
    assert 'data-state="never_computed"' in row
    assert 'class="bad"' in row  # the raw code, not the translated label, drives colour


def test_source_blockers_are_pt_and_the_code_stays_available(env):
    html = env.client().get("/").text
    assert "licença não permite redistribuição" in html
    assert 'data-blocker="licence_withheld"' in html


def test_queue_is_pt_and_keeps_the_technical_receipt(env):
    html = env.client().get("/queue").text
    assert "Fonte bloqueada" in html
    assert "licença não permite redistribuição" in html
    assert "informativa" in html
    assert 'class="sev-info"' in html
    detail = re.search(r'<details class="bare"><summary>detalhe</summary><code>(.*?)</code>',
                       html, re.S)
    assert detail and "licence_withheld" in detail.group(1)


def test_cms_section_links_do_not_pretend_to_be_tabs_and_create_once(env):
    html = env.client().get("/cms").text
    jump = re.search(r'<div class="jump".*?</div>', html, re.S)
    if jump is None:
        jump = re.search(r'<nav class="jump".*?</nav>', html, re.S)
    assert jump is not None
    assert "btn" not in jump.group(0)
    assert 'href="#nova-pagina"' not in html
    assert 'href="#novo-grafico"' not in html
    assert html.count('id="nova-pagina"') == 1
    assert html.count('id="novo-grafico"') == 1
    # One entry action per section; the submit button belongs to the opened form.
    assert html.count('<summary><i class="icon icon-plus" aria-hidden="true"></i> Criar página') == 1
    assert html.count('<summary><i class="icon icon-plus" aria-hidden="true"></i> Criar gráfico') == 1


# --- 422 recovery ----------------------------------------------------------------------------

def test_chart_create_422_opens_its_form_keeps_values_and_marks_the_control(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    r = c.post("/cms/new", data={
        "kind": "chart", "slug": "sem-serie", "title": "TÍTULO POR CORRIGIR",
        "note_text": "NOTA POR CORRIGIR", "series_a": "", "series_b": "",
        "derived_key": "", "window": "max", "scale": "single", "day": "",
        "frequency": "", "transform": "", "base": "", "comparison_group": "",
        "note": "criar gráfico",
    }, headers=ORIGIN)
    assert r.status_code == 422
    assert "TÍTULO POR CORRIGIR" in r.text and "NOTA POR CORRIGIR" in r.text
    assert re.search(r'<details class="disclosure" id="novo-grafico" open>', r.text)
    assert 'id="new-chart-series-0" aria-invalid="true"' in r.text
    assert 'aria-describedby="new-chart-series-0-error"' in r.text
    assert "escolha pelo menos uma série" in r.text.lower()
    assert env.meta("chart", "sem-serie") is None


def test_page_create_422_opens_page_form_keeps_note_and_marks_title(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    r = c.post("/cms/new", data={
        "kind": "page", "slug": "nova", "title": "",
        "introduction": "INTRODUÇÃO MANTIDA", "section": "economy",
        "note": "MOTIVO MANTIDO",
    }, headers=ORIGIN)
    assert r.status_code == 422
    assert re.search(r'id="nova-pagina" open', r.text)
    assert 'id="new-page-title" aria-invalid="true"' in r.text
    assert "INTRODUÇÃO MANTIDA" in r.text and 'value="MOTIVO MANTIDO"' in r.text
    assert "Título é obrigatório." in r.text
    assert "Detalhe técnico" in r.text
    assert env.meta("page", "nova") is None

    missing_note = c.post("/cms/new", data={
        "kind": "page", "slug": "sem-motivo", "title": "Título válido",
        "introduction": "", "section": "economy", "note": "",
    }, headers=ORIGIN)
    assert missing_note.status_code == 422
    assert 'id="new-page-note" aria-invalid="true"' in missing_note.text
    assert env.meta("page", "sem-motivo") is None

    bad_slug = c.post("/cms/new", data={
        "kind": "page", "slug": "Endereço Inválido", "title": "Título",
        "introduction": "", "section": "economy", "note": "criar",
    }, headers=ORIGIN)
    assert bad_slug.status_code == 422
    assert 'id="new-page-slug" aria-invalid="true"' in bad_slug.text
    assert "Endereço inválido" in bad_slug.text


def test_edit_422_opens_the_invalid_block_and_keeps_the_stale_version(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    html = c.get("/cms/page/precos").text
    version = re.search(r'name="version" value="(\d+)"', html).group(1)
    invalid = page_form(int(version), title="TÍTULO MANTIDO", blocks=[
        {"type": "hero", "title": "ABERTURA MANTIDA",
         "actions": [{"label": "LIGAÇÃO MANTIDA", "href": ""}]},
    ])
    r = c.post("/cms/page/precos/save", data=invalid, headers=ORIGIN)
    assert r.status_code == 422
    assert "TÍTULO MANTIDO" in r.text and "ABERTURA MANTIDA" in r.text
    assert 'value="LIGAÇÃO MANTIDA"' in r.text
    assert re.search(r'id="bloco-1"[^>]* open', r.text)
    assert 'id="block-link-href-0-0" aria-invalid="true"' in r.text
    assert f'name="version" value="{version}"' in r.text

    corrected = dict(invalid)
    corrected["block_link_href_0_0"] = "/temas/economy"
    saved = c.post("/cms/page/precos/save", data=corrected, headers=ORIGIN)
    assert saved.status_code == 303
    assert env.meta("page", "precos")["version"] == int(version) + 1


def test_stale_conflict_keeps_the_submitted_version_and_the_receipt(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    assert c.post("/cms/page/precos/save",
                  data=page_form(1, title="Outra sessão"), headers=ORIGIN).status_code == 303
    r = c.post("/cms/page/precos/save",
               data=page_form(1, title="Trabalho por guardar"), headers=ORIGIN)
    assert r.status_code == 409
    assert 'name="version" value="1"' in r.text
    assert "Trabalho por guardar" in r.text
    assert "Detalhe técnico" in r.text and "version 2" in r.text


# --- populated private preview ---------------------------------------------------------------

def test_populated_page_preview_is_private_static_and_svg(populated_cms):
    _env, c = populated_cms
    preview = c.get("/cms/page/retrato/preview")
    assert preview.status_code == 200
    assert "Pré-visualização." in preview.text
    assert "Este é o rascunho no backoffice" in preview.text
    assert "<svg" in preview.text
    assert "O que mudou" in preview.text
    assert "A leitura usa valores publicados" in preview.text
    # The JSON payload is inert data; no executable script is offered.
    assert "<script src=" not in preview.text
    assert 'type="application/json"' in preview.text
    assert "script-src" not in preview.headers["content-security-policy"]
    assert "default-src 'none'" in preview.headers["content-security-policy"]

    chart_preview = c.get("/cms/chart/inflacao/preview")
    assert chart_preview.status_code == 200
    assert "<svg" in chart_preview.text
    assert "<script src=" not in chart_preview.text


# --- boundary --------------------------------------------------------------------------------

def test_form_parsing_is_importable_without_http():
    from backoffice import cms_forms
    values, controls = cms_forms.parse_form(
        "title=Preços&block_count=1&block_text_0=Olá&remove_0=1")
    assert values["title"] == "Preços"
    assert values["block_text_0"] == "Olá"
    assert controls == {"remove_0": "1"}
    assert "fastapi" not in (ROOT / "backoffice/cms_forms.py").read_text(encoding="utf-8")
