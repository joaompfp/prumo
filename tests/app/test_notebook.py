"""Scoped contract for the indicator notebook: address, eligibility, cards and actions.

Every request goes through the real `create_app` registration, read-only handle, template
environment and security middleware. No test-only route registration substitutes for the
installed application contract.
"""
import hashlib
import re
import shutil
import sqlite3
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import notebook, notebook_chart
from app.main import create_app
from ingest.db import open_db
from ingest.models import Observation
from ingest.registry import sync_registry
from tests.app.conftest import (
    DERIVED,
    EUROSTAT,
    HICP,
    INACTIVE,
    INE,
    REN,
    T1,
    T2,
    T3,
    UNEMP,
    WITHHELD,
    WORLD,
    WORLDBANK,
    XCHECK,
    build,
    fetch,
    make_spec,
)

ROBOTS = "noindex, follow"


def _client(path):
    return TestClient(create_app(str(path)))


@pytest.fixture
def notebook_client(site_path):
    with _client(site_path) as client:
        yield client


def visible(html: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html))


def card_count(html: str) -> int:
    return len(re.findall(r'<article class="card">', html))


def card_labels(html: str) -> list[str]:
    return [unescape(label) for label in re.findall(r'<p class="card-label">(.*?)</p>', html)]


def hidden_selection(html: str) -> list[str]:
    """The `s` inputs of the one notebook search form that are not visible checkboxes.

    The chart settings form repeats the addressed selection on purpose; parsing every hidden
    `s` on the page would confuse the two forms and hide a real regression in either.
    """
    match = re.search(r'<form id="notebook-search-form".*?</form>', html, re.S)
    assert match is not None
    return re.findall(r'<input type="hidden" name="s" value="([^"]+)">', match.group(0))


def quick_search_form(html: str) -> str:
    """The one notebook form that owns both the query and the result checkboxes."""
    match = re.search(r'<form id="notebook-search-form".*?</form>', html, re.S)
    assert match is not None
    return match.group(0)


def form_selection(form: str, *, checked=(), unchecked=()) -> list[str]:
    """The `s` values a native submission sends for the form's current checkbox state."""
    values = re.findall(r'<input type="hidden" name="s" value="([^"]+)">', form)
    for value, attrs in re.findall(
            r'<input [^>]*type="checkbox" name="s" value="([^"]+)"([^>]*)>', form):
        is_checked = " checked" in attrs
        if value in checked:
            is_checked = True
        if value in unchecked:
            is_checked = False
        if is_checked:
            values.append(value)
    return values


def native_search(form: str, query: str, *, checked=(), unchecked=()) -> list[tuple[str, str]]:
    """Serialize the unified form the way a native GET search submission would."""
    hidden = re.findall(r'<input type="hidden" name="([^"]+)" value="([^"]*)">', form)
    hidden_selection_ids = {value for name, value in hidden if name == "s"}
    params = list(hidden)
    params.append(("q", query))
    params.extend(("s", value) for value in form_selection(
        form, checked=checked, unchecked=unchecked) if value not in hidden_selection_ids)
    params.append(("acao", "pesquisar_caderno"))
    return params


def canonical_href(html: str) -> str:
    match = re.search(r'<a class="btn btn-outline-secondary" id="ligacao-limpa" href="([^"]+)"', html)
    assert match is not None
    return unescape(match.group(1))


def card_remove_href(html: str) -> str:
    match = re.search(r'class="[^"]*card-remove[^"]*" href="([^"]+)"', html)
    assert match is not None
    return unescape(match.group(1))


def clear_href(html: str) -> str | None:
    match = re.search(r'<a class="btn btn-link" href="([^"]+)">(?:(?!</a>).)*Limpar seleção</a>', html, re.S)
    return unescape(match.group(1)) if match else None


# --- address parsing -------------------------------------------------------------------------

def test_selection_parser_accepts_domain_ids_and_rejects_bounds():
    assert notebook.parse_selection(["a.b-c_d", "S_2.0"]) == ("a.b-c_d", "S_2.0")
    assert notebook.parse_selection(["a", "a", "b"]) == ("a", "b")
    assert notebook.parse_selection(["x" * 255]) == ("x" * 255,)
    assert notebook.parse_selection(["x" * 256]) is None
    for malformed in ("", "a b", "a/b", "a#b", "../a", "a\nb"):
        assert notebook.parse_selection([malformed]) is None
    assert notebook.parse_selection([str(i) for i in range(13)]) is None
    # Over-limit is a bound on the address, not on its deduplicated result.
    assert notebook.parse_selection(["a"] * 13) is None


def test_query_parser_trims_and_bounds_the_transient_search():
    assert notebook.parse_query("  desemprego  ") == "desemprego"
    assert notebook.parse_query("") == ""
    assert notebook.parse_query("x" * 200) == "x" * 200
    assert notebook.parse_query("x" * 201) is None
    assert notebook.parse_query(" " * 201) is None
    assert notebook.parse_query("a\nb") is None
    assert notebook.parse_query("a\x7fb") is None


def test_selection_path_is_local_and_keeps_order():
    assert notebook.selection_path(("b", "a")) == "/caderno?s=b&s=a"
    assert notebook.selection_path(("b", "a"), None) == "/caderno?s=b&s=a"
    assert notebook.selection_path(("a.b",), "x y") == "/caderno?s=a.b&q=x+y"
    assert notebook.selection_path(()) == "/caderno"
    assert "://" not in notebook.selection_path(("a",), "https://evil.example")


# --- page ------------------------------------------------------------------------------------

def test_notebook_shows_exact_values_sources_flags_and_svg(notebook_client):
    response = notebook_client.get(f"/caderno?s={HICP}&s={UNEMP}")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert response.headers["x-robots-tag"] == ROBOTS
    html = response.text
    text = visible(html)

    assert "Caderno de indicadores" in text
    assert "2 de 12 séries." in text
    assert "Qualquer pessoa com esta ligação pode abrir a seleção." in text
    assert "não é um retrato histórico" in text
    assert "Cada abertura mostra os valores atuais" in text
    assert card_labels(html) == ["Taxa de variação homóloga do IHPC - Portugal",
                                 "Taxa de desemprego - Portugal"]
    assert text.index("Taxa de variação homóloga do IHPC") < text.index("Taxa de desemprego")
    assert "1,8" in text and "6,2" in text
    assert "outubro de 2026" in text
    assert "provisório" in text
    assert "INE - Instituto Nacional de Estatística" in text
    assert "recolha original: 03/11/2026" in text
    assert html.count('class="spark"') == 2
    # A drawable chart is the one notebook response allowed the local chart bundle. The payload
    # is still inert JSON and no reader value is stored anywhere in the browser.
    assert 'class="chart-data"' in html
    assert 'src="/static/js/prumo-charts' in html
    assert "script-src 'self'" in response.headers["content-security-policy"]
    assert "localStorage" not in html and "sessionStorage" not in html
    assert "set-cookie" not in response.headers

    head = notebook_client.head(f"/caderno?s={HICP}")
    assert head.status_code == 200
    assert head.text == ""
    assert head.headers["x-robots-tag"] == ROBOTS


def test_search_echo_is_escaped_and_never_becomes_markup(notebook_client):
    response = notebook_client.get(
        "/caderno?q=%3Cscript%3Ealert(1)%3C%2Fscript%3E")
    assert response.status_code == 200
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text
    assert "alert(1)" in visible(response.text)


def test_missing_built_in_catalogue_text_is_a_logged_503(notebook_client, monkeypatch):
    from presentation.catalog import pt

    monkeypatch.delitem(pt.FAMILIES, "hicp_yoy")
    response = notebook_client.get(f"/caderno?s={HICP}")
    assert response.status_code == 503
    assert "Serviço indisponível" in response.text
    assert HICP not in response.text


def test_selection_is_deduplicated_preserving_the_reader_order(notebook_client):
    response = notebook_client.get(
        f"/caderno?s={UNEMP}&s={HICP}&s={UNEMP}&s={HICP}")
    assert response.status_code == 200
    html = response.text
    assert "2 de 12 séries." in visible(html)
    assert card_count(html) == 2
    assert card_labels(html) == ["Taxa de desemprego - Portugal",
                                 "Taxa de variação homóloga do IHPC - Portugal"]
    assert canonical_href(html) == f"/caderno?s={UNEMP}&s={HICP}"
    assert card_remove_href(html) == f"/caderno?s={HICP}#selecao"


def test_limits_and_malformed_values_have_bounded_400_recovery(notebook_client):
    over = "&".join(f"s=ine.series_{i}.PT" for i in range(13))
    duplicates = "&".join(f"s={HICP}" for _ in range(13))
    malformed = ("s=", "s=bad%20id", "s=..%2Fetc", f"s={'x' * 256}")
    for query in (over, duplicates, *malformed):
        response = notebook_client.get(f"/caderno?{query}")
        assert response.status_code == 400, query
        assert response.headers["x-robots-tag"] == ROBOTS
        assert "Rever configuração do Caderno" in response.text
        assert "Serviço indisponível" not in response.text
        assert "prumo-charts" not in response.text

    for query in ("q=" + "x" * 201, "q=ok%0Athen", f"s={HICP}&q=" + "x" * 201):
        response = notebook_client.get(f"/caderno?{query}")
        assert response.status_code == 400, query
        assert "Rever configuração do Caderno" in response.text


def test_unknown_and_ineligible_selections_are_omitted_with_one_count(notebook_client):
    response = notebook_client.get(
        f"/caderno?s={HICP}&s=ine.unknown.PT&s={INACTIVE}&s={WITHHELD}"
        f"&s={XCHECK}&s={DERIVED}")
    assert response.status_code == 200
    html = response.text
    text = visible(html)
    assert "1 de 12 séries." in text
    assert card_count(html) == 1
    assert "5 séries desta ligação já não podem ser mostradas e foram omitidas." in text
    for series_id in ("ine.unknown.PT", INACTIVE, WITHHELD, XCHECK, DERIVED):
        assert series_id not in text
    # The canonical link keeps the whole addressed selection, so a series that merely became
    # ineligible is not silently dropped from the link the reader shares.
    assert canonical_href(html).count("s=") == 6
    assert "REN" not in text and "Eurostat" not in text
    for reason in ("unknown_series", "inactive", "withheld", "cross_check",
                   "no_served_value", "legacy_only"):
        assert reason not in html


def test_legacy_only_and_withdrawn_series_are_skipped(tmp_path):
    path = tmp_path / "notebook-legacy.db"
    build(path)
    legacy_id = "ine.notebook_legacy.PT"
    db = open_db(path)
    try:
        sync_registry(db, [
            make_spec(HICP),
            make_spec(UNEMP, key="unemployment_rate.PT.M"),
            make_spec(XCHECK, source=EUROSTAT, role="cross_check"),
            make_spec(INACTIVE, active=False),
            make_spec(WITHHELD, source=REN, key="ren_electricity_biomass.PT.M", unit="GWh"),
            make_spec(WORLD, source=WORLDBANK, key="worldbank_gdp_growth.US.A",
                      geography="US", frequency="A"),
            make_spec(legacy_id, key="ine_live_births.PT.M"),
        ])
        legacy_run = db.legacy_run(INE.name, "legacy:ine", T2)
        db.write_legacy_observations(
            legacy_run, [(Observation.from_raw(legacy_id, "2026-10", "99.9"), T2)])
        db.conn.execute("UPDATE setting SET value = '1' WHERE key = 'legacy_served'")
        db.conn.commit()
        # The view really does serve the legacy row; eligibility must still refuse it.
        assert db.conn.execute("SELECT COUNT(*) FROM served_observation WHERE series_id = ?",
                               (legacy_id,)).fetchone()[0] == 1
        world_run = db.conn.execute(
            "SELECT r.id FROM dataset_run r JOIN source p ON p.id = r.source_id "
            "WHERE p.name = ? AND r.input_origin <> 'legacy' ORDER BY r.id",
            (WORLDBANK.name,)).fetchone()[0]
        db.withdraw_run(world_run, "test withdrawal", T3)
        assert db.conn.execute("SELECT COUNT(*) FROM served_observation WHERE series_id = ?",
                               (WORLD,)).fetchone()[0] == 0
    finally:
        db.close()

    with _client(path) as client:
        response = client.get(f"/caderno?s={legacy_id}&s={WORLD}&s={HICP}")
    assert response.status_code == 200
    html = response.text
    text = visible(html)
    assert card_count(html) == 1
    assert "1 de 12 séries." in text
    assert "2 séries desta ligação já não podem ser mostradas e foram omitidas." in text
    assert "1,8" in text
    assert "99,9" not in text and "2,3" not in text
    assert legacy_id not in text and WORLD not in text
    assert canonical_href(html).count("s=") == 3
    assert "Nados-vivos" not in text and "Crescimento do PIB" not in text


def test_fresh_rights_and_activity_beat_the_warm_catalogue_cache(site_path):
    with _client(site_path) as client:
        home = client.get("/temas/economy")
        assert home.status_code == 200 and "Taxa de variação homóloga do IHPC" in home.text
        first_search = client.get("/caderno?q=desemprego")
        assert first_search.status_code == 200 and "Taxa de desemprego" in first_search.text

        db = open_db(site_path)
        try:
            db.conn.execute("UPDATE source SET redistribution_ok = 0 WHERE name = ?",
                            (INE.name,))
            db.conn.commit()
        finally:
            db.close()

        response = client.get(f"/caderno?s={HICP}&q=desemprego")
        assert response.status_code == 200
        html = response.text
        text = visible(html)
        assert "0 de 12 séries." in text
        assert "1 série desta ligação já não pode ser mostrada e foi omitida." in text
        assert "1,8" not in text
        assert "Taxa de desemprego" not in text
        assert "Sem resultados para «desemprego»." in text
        # The addressed selection survives the rights loss in the canonical and search links;
        # the card and the chart are the parts that disappear.
        assert canonical_href(html) == f"/caderno?s={HICP}"
        assert hidden_selection(html) == [HICP]
        assert "Nenhuma das séries desta ligação pode ser mostrada no gráfico" in text
        assert "chart-data" not in html and "prumo-charts" not in html


def test_quick_search_has_one_native_form_for_the_query_and_the_batch(notebook_client):
    response = notebook_client.get(f"/caderno?s={HICP}&q=desemprego")
    assert response.status_code == 200
    html = response.text
    form = quick_search_form(html)
    assert html.count('id="notebook-search-form"') == 1
    assert 'id="notebook-batch-form"' not in html
    assert 'name="q"' in form
    assert 'action="/pesquisa"' in form and 'method="get"' in form
    assert 'name="acao" value="pesquisar_caderno"' in form
    assert 'name="acao" value="abrir"' in form
    assert f'<input type="hidden" name="s" value="{HICP}">' in form
    assert f'<input type="hidden" name="ordem" value="{HICP}">' in form
    assert f'type="checkbox" name="s" value="{UNEMP}"' in form
    assert "Acrescentar selecionadas" in visible(form)
    assert "Acrescentar ao caderno" not in form and "Remover do caderno" not in form
    assert "#grafico" not in form and "#pesquisa" not in form
    assert "Catálogo completo" in visible(html)
    assert "Pesquisa rápida neste caderno" not in visible(html)

    assert '<script src="/static/js/selection.js?v=' in html
    assert "script-src 'self'" in response.headers["content-security-policy"]


def test_quick_search_batch_never_duplicates_a_visible_member_and_keeps_it_checked(notebook_client):
    response = notebook_client.get(f"/caderno?s={HICP}&s={UNEMP}&q=desemprego")
    assert response.status_code == 200
    form = quick_search_form(response.text)
    assert re.search(rf'<input [^>]*type="checkbox" name="s" value="{UNEMP}"[^>]*checked', form)
    assert form.count(f'name="s" value="{UNEMP}"') == 1
    assert f'<input type="hidden" name="s" value="{HICP}">' in form
    assert 'class="notebook-result-row is-selected"' in form
    # The one form carries the page-wide selection with no duplicate for a visible member.
    assert form_selection(form) == [HICP, UNEMP]
    assert hidden_selection(response.text) == [HICP]


def test_quick_search_native_search_keeps_results_ticked_but_not_yet_submitted(notebook_client):
    html = notebook_client.get("/caderno?q=taxa").text
    form = quick_search_form(html)
    assert form_selection(form) == []

    searched = notebook_client.get("/pesquisa", params=native_search(
        form, "taxa", checked=(HICP, UNEMP)), follow_redirects=False)
    assert searched.status_code == 303
    assert searched.headers["location"] == f"/caderno?s={HICP}&s={UNEMP}&q=taxa#pesquisa"

    followed = notebook_client.get(searched.headers["location"])
    assert "2 de 12 séries." in visible(followed.text)
    result_form = quick_search_form(followed.text)
    for series_id in (HICP, UNEMP):
        assert re.search(rf'<input [^>]*type="checkbox" name="s" value="{series_id}"[^>]*checked',
                         result_form)


def test_quick_search_native_search_drops_a_visible_member_unchecked_but_not_submitted(
        notebook_client):
    html = notebook_client.get(f"/caderno?s={HICP}&s={UNEMP}&q=taxa").text
    form = quick_search_form(html)
    assert re.search(rf'<input [^>]*type="checkbox" name="s" value="{UNEMP}"[^>]*checked', form)

    searched = notebook_client.get("/pesquisa", params=native_search(
        form, "taxa", unchecked=(UNEMP,)), follow_redirects=False)
    assert searched.status_code == 303
    assert searched.headers["location"] == f"/caderno?s={HICP}&q=taxa#pesquisa"

    followed = notebook_client.get(searched.headers["location"])
    assert "1 de 12 séries." in visible(followed.text)
    assert card_count(followed.text) == 1
    assert not re.search(
        rf'<input [^>]*type="checkbox" name="s" value="{UNEMP}"[^>]*checked',
        quick_search_form(followed.text))


def test_quick_search_zero_results_keeps_one_form_with_selection_and_chart_metadata(
        notebook_client):
    response = notebook_client.get("/caderno", params=[
        ("s", HICP), ("grafico", "on"), ("g", HICP), ("q", "termo-sem-serie")])
    assert response.status_code == 200
    html = response.text
    form = quick_search_form(html)
    assert re.search(r'name="q" type="search"[^>]*value="termo-sem-serie"', form)
    assert f'<input type="hidden" name="s" value="{HICP}">' in form
    assert f'<input type="hidden" name="ordem" value="{HICP}">' in form
    assert 'name="grafico" value="on"' in form
    assert f'name="g" value="{HICP}"' in form
    assert 'name="acao" value="pesquisar_caderno"' in form
    assert "Acrescentar selecionadas" not in form
    assert "Sem resultados para «termo-sem-serie»." in visible(html)


def test_quick_search_batch_appends_new_refs_after_the_addressed_order(notebook_client):
    html = notebook_client.get(f"/caderno?s={HICP}&s={WORLD}&q=desemprego").text
    form = quick_search_form(html)
    assert f'<input type="hidden" name="s" value="{HICP}">' in form
    assert f'<input type="hidden" name="s" value="{WORLD}">' in form
    assert f'type="checkbox" name="s" value="{UNEMP}"' in form

    opened = notebook_client.get("/pesquisa", params=[
        ("s", HICP), ("s", WORLD), ("ordem", HICP), ("ordem", WORLD),
        ("s", UNEMP), ("acao", "abrir")], follow_redirects=False)
    assert opened.status_code == 303
    assert opened.headers["location"] == f"/caderno?s={HICP}&s={WORLD}&s={UNEMP}"


def test_quick_search_batch_keeps_settings_and_prunes_an_unchecked_group_side(notebook_client):
    settings = notebook_chart.ChartSettings(
        mode="explicit", group=(HICP, UNEMP), scale="dupla", window="5a",
        frequency="anual")
    html = notebook_client.get("/caderno", params=[
        ("s", HICP), ("s", UNEMP), *settings.params(), ("q", "desemprego")]).text
    form = quick_search_form(html)
    assert 'name="grafico" value="on"' in form
    assert form.count('name="g" value=') == 2
    assert 'name="escala" value="dupla"' in form
    assert 'name="janela" value="5a"' in form
    assert 'name="frequencia_grafico" value="anual"' in form
    assert f'<input type="hidden" name="s" value="{HICP}">' in form
    assert form.count(f'name="s" value="{UNEMP}"') == 1

    # Native unchecking submits the off-result HICP hidden field, the prior order and the
    # unchanged chart fields; the server prunes the group side that is no longer selected.
    opened = notebook_client.get("/pesquisa", params=[
        ("s", HICP), ("ordem", HICP), ("ordem", UNEMP),
        ("grafico", "on"), ("g", HICP), ("g", UNEMP), ("escala", "dupla"),
        ("janela", "5a"), ("frequencia_grafico", "anual"), ("acao", "abrir")],
        follow_redirects=False)
    assert opened.status_code == 303
    assert opened.headers["location"] == (
        f"/caderno?s={HICP}&grafico=on&g={HICP}&escala=dupla&janela=5a&frequencia=anual")

    # The same form searched natively keeps the actual chart settings in the notebook
    # address; unchecking the visible group side prunes only that side.
    searched = notebook_client.get("/pesquisa", params=native_search(
        form, "desemprego", unchecked=(UNEMP,)), follow_redirects=False)
    assert searched.status_code == 303
    assert searched.headers["location"] == (
        f"/caderno?s={HICP}&grafico=on&g={HICP}&escala=dupla&janela=5a"
        "&frequencia=anual&q=desemprego#pesquisa")


def test_quick_search_batch_retains_an_unavailable_addressed_reference(notebook_client):
    html = notebook_client.get(f"/caderno?s={INACTIVE}&q=desemprego").text
    form = quick_search_form(html)
    assert f'<input type="hidden" name="s" value="{INACTIVE}">' in form
    assert f'<input type="hidden" name="ordem" value="{INACTIVE}">' in form

    opened = notebook_client.get("/pesquisa", params=[
        ("s", INACTIVE), ("ordem", INACTIVE), ("s", UNEMP), ("acao", "abrir")],
        follow_redirects=False)
    assert opened.status_code == 303
    assert opened.headers["location"] == f"/caderno?s={INACTIVE}&s={UNEMP}"

    reopened = notebook_client.get(opened.headers["location"])
    assert reopened.status_code == 200
    text = visible(reopened.text)
    assert "1 de 12 séries." in text
    assert "1 série desta ligação já não pode ser mostrada" in text


def test_quick_search_batch_over_limit_is_reported_not_truncated(notebook_client):
    twelve = tuple(f"missing.caderno.{i:02d}" for i in range(12))
    html = notebook_client.get("/caderno", params=[
        *[("s", series_id) for series_id in twelve], ("q", "desemprego")]).text
    form = quick_search_form(html)
    assert "Acrescentar selecionadas" in visible(form)
    assert "O caderno tem 12 séries, o máximo." in visible(html)
    assert f'type="checkbox" name="s" value="{UNEMP}"' in form

    blocked = notebook_client.get("/pesquisa", params=[
        *[("s", series_id) for series_id in twelve],
        *[("ordem", series_id) for series_id in twelve],
        ("s", UNEMP), ("acao", "abrir")])
    assert blocked.status_code == 200
    assert "13 referências selecionadas" in visible(blocked.text)
    assert "A seleção tem 13 referências" in visible(blocked.text)
    assert "Remova 1 referência" in visible(blocked.text)

    # The native search action uses the same recovery: the query and the full over-limit
    # selection stay on the catalogue page instead of a redirect or a 404.
    searched = notebook_client.get("/pesquisa", params=[
        *[("s", series_id) for series_id in twelve],
        *[("ordem", series_id) for series_id in twelve],
        ("s", UNEMP), ("q", "desemprego"), ("acao", "pesquisar_caderno")])
    assert searched.status_code == 200
    assert "13 referências selecionadas" in visible(searched.text)
    assert "Taxa de desemprego" in visible(searched.text)


def test_native_search_rejects_a_malformed_query_before_opening_the_database(tmp_path):
    with _client(tmp_path / "missing.db") as client:
        malformed = client.get("/pesquisa", params=[
            ("q", "x" * 201), ("acao", "pesquisar_caderno")])
        assert malformed.status_code == 404
        assert "Página não encontrada" in malformed.text
        # A valid address would reach the missing database, proving the 404 above happened
        # before any read-only handle was opened.
        assert client.get("/caderno?s=a").status_code == 503


def test_notebook_selection_asset_only_accompanies_quick_search_results(notebook_client):
    from app.main import SCRIPT_CSP, SECURITY_HEADERS

    no_query = notebook_client.get(f"/caderno?s={HICP}")
    assert 'id="notebook-search-form"' in no_query.text
    assert "notebook-batch-bar" not in no_query.text
    assert "selection.js" not in no_query.text

    no_results = notebook_client.get(f"/caderno?s={HICP}&q=termo-sem-serie")
    assert 'id="notebook-search-form"' in no_results.text
    assert re.search(r'name="q" type="search"[^>]*value="termo-sem-serie"', no_results.text)
    assert 'name="acao" value="pesquisar_caderno"' in no_results.text
    assert "notebook-batch-bar" not in no_results.text
    assert "selection.js" not in no_results.text

    off = notebook_client.get(f"/caderno?s={HICP}&grafico=off")
    assert off.headers["content-security-policy"] == SECURITY_HEADERS[
        "Content-Security-Policy"]

    results = notebook_client.get(f"/caderno?s={HICP}&q=desemprego")
    assert results.headers["content-security-policy"] == SCRIPT_CSP
    assert '<script src="/static/js/selection.js?v=' in results.text
    assert "onclick=" not in results.text and "javascript:" not in results.text


def test_full_notebook_still_shows_selection_and_refuses_a_thirteenth(tmp_path):
    path = tmp_path / "notebook-full.db"
    rows = (
        ("ine.notebook_01.PT", "hicp_yoy.PT.M"),
        ("ine.notebook_02.PT", "unemployment_rate.PT.M"),
        ("ine.notebook_03.PT", "consumer_confidence.PT.M"),
        ("ine.notebook_04.PT", "ine_deaths.PT.M"),
        ("ine.notebook_05.PT", "ine_live_births.PT.M"),
        ("ine.notebook_06.PT", "ine_population.PT.M"),
        ("ine.notebook_07.PT", "pt_10y.PT.M"),
        ("ine.notebook_08.PT", "euribor_3m.PT.M"),
        ("ine.notebook_09.PT", "worldbank_life_expectancy.PT.M"),
        ("ine.notebook_10.PT", "ipi_total.PT.M"),
        ("ine.notebook_11.PT", "worldbank_gdp_growth.PT.M"),
        ("ine.notebook_12.PT", "eurostat_gdp_quarterly.PT.M"),
        ("ine.notebook_13.PT", "worldbank_gini.PT.M"),
    )
    db = open_db(path)
    try:
        specs = [make_spec(series_id, key=key) for series_id, key in rows]
        sync_registry(db, specs)
        for position, spec in enumerate(specs):
            fetch(db, spec.id, {"2026-10": f"{position + 1}.90"}, T1)
    finally:
        db.close()

    selection = [series_id for series_id, _ in rows[:12]]
    query = "&".join(f"s={series_id}" for series_id in selection)
    with _client(path) as client:
        response = client.get(f"/caderno?{query}&q=Gini")
        assert response.status_code == 200
        html = response.text
        text = visible(html)
        assert "12 de 12 séries." in text
        assert "1,9" in text  # display omits a redundant zero; source token remains 1.90
        assert card_count(html) == 12
        assert hidden_selection(html) == selection
        assert "Coeficiente de Gini" in text
        assert "O caderno tem 12 séries, o máximo. Remova uma para acrescentar outra." in text
        assert 'type="checkbox" name="s" value="ine.notebook_13.PT"' in html
        assert not re.search(r'name="s" value="ine.notebook_13.PT"[^>]*checked', html)
        canonical = canonical_href(html)
        assert canonical.startswith("/caderno?")
        assert canonical.count("s=") == 12 and "q=" not in canonical
        clear = clear_href(html)
        assert clear == "/caderno?q=Gini"

        cleared = client.get(clear)
        assert cleared.status_code == 200
        assert card_count(cleared.text) == 0
        assert "O caderno está vazio." in visible(cleared.text)
        assert "omitidas" not in visible(cleared.text)


def test_same_selection_reopens_under_both_public_prefixes(site_path):
    url = f"/caderno?s={HICP}&s={UNEMP}&q=desemprego"
    with _client(site_path) as client:
        plain = client.get(url)
        prefixed = client.get(url, headers={"X-Forwarded-Prefix": "/dados"})
        hostile = client.get(f"/caderno?s={HICP}",
                             headers={"X-Forwarded-Prefix": "//evil.example"})
    assert plain.status_code == prefixed.status_code == 200
    assert card_labels(plain.text) == card_labels(prefixed.text)
    assert "1,8" in visible(plain.text) and "1,8" in visible(prefixed.text)
    assert "x-forwarded-prefix" in prefixed.headers["vary"].lower()

    prefixed_html = prefixed.text
    assert 'action="/dados/caderno"' in prefixed_html
    assert ('<form id="notebook-search-form" class="notebook-batch" '
            'action="/dados/pesquisa" method="get">') in prefixed_html
    assert '<script src="/dados/static/js/selection.js?v=' in prefixed_html
    assert canonical_href(prefixed_html) == f"/dados/caderno?s={HICP}&s={UNEMP}"
    assert clear_href(prefixed_html) == "/dados/caderno?q=desemprego"
    assert 'href="/dados/series/' in prefixed_html
    assert 'href="/caderno' not in prefixed_html
    assert 'action="/caderno' not in prefixed_html

    assert hostile.status_code == 200
    assert "evil.example" not in hostile.text
    assert canonical_href(hostile.text) == f"/caderno?s={HICP}"


def test_head_only_serves_no_script_cookie_or_write(site_path):
    def digest():
        return hashlib.sha256(site_path.read_bytes()).hexdigest()

    before = digest()
    urls = ("/caderno", f"/caderno?s={HICP}", f"/caderno?s={HICP}&s={UNEMP}&q=desemprego",
            f"/caderno?s={HICP}&s=ine.unknown.PT", "/caderno?s=bad%20id")
    with _client(site_path) as client:
        responses = [client.get(url) for url in urls]
        head = client.head(f"/caderno?s={HICP}")
        assert all(response.status_code in (200, 400, 404) for response in responses)
        assert head.status_code == 200 and head.text == ""
        assert head.headers["x-robots-tag"] == ROBOTS
        for response in [*responses, head]:
            assert "set-cookie" not in response.headers
            assert "localStorage" not in response.text
            assert "sessionStorage" not in response.text
            assert "document.cookie" not in response.text
            assert not re.search(r"<[a-zA-Z][^>]*\son[a-z]+=", response.text)
        for method in ("post", "put", "patch", "delete"):
            assert getattr(client, method)(f"/caderno?s={HICP}").status_code == 405
    assert digest() == before


def test_unavailable_database_is_the_generic_503(tmp_path, site_path):
    missing_view = tmp_path / "notebook-no-view.db"
    shutil.copy(site_path, missing_view)
    connection = sqlite3.connect(missing_view)
    connection.execute("DROP VIEW served_observation")
    connection.commit()
    connection.close()

    missing_schema = tmp_path / "notebook-no-schema.db"
    shutil.copy(site_path, missing_schema)
    connection = sqlite3.connect(missing_schema)
    connection.execute("DELETE FROM schema_migration WHERE version = "
                       "(SELECT version FROM schema_migration LIMIT 1)")
    connection.commit()
    connection.close()

    for path in (missing_view, missing_schema):
        with _client(path) as client:
            response = client.get(f"/caderno?s={HICP}")
            head = client.head(f"/caderno?s={HICP}")
        assert response.status_code == 503
        assert head.status_code == 503
        assert "Serviço indisponível" in response.text
        assert "served_observation" not in response.text
        assert HICP not in response.text


def test_template_asks_the_base_shell_for_the_noindex_meta():
    source = (Path(__file__).parents[2] / "app" / "templates" / "notebook.html").read_text()
    assert '{% block robots %}<meta name="robots" content="noindex, follow">{% endblock %}' in source
    # The only script on the page is the guarded local bundle in the scripts block; there is no
    # unconditional script and no browser storage anywhere in the template.
    assert "{% block scripts %}" in source
    assert "page.chart_panel.chart_payload" in source
    assert "localStorage" not in source and "sessionStorage" not in source
