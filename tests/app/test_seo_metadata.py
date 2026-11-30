"""Reader-facing SEO metadata: one canonical address per indexable page, noindex elsewhere.

The assertions read the served HTML: title, description, robots, canonical and Open Graph
must agree with the page the reader actually received. Canonical hosts never come from a
request header, so the cae alias keeps working while pointing search engines at the one
chosen address.
"""
import re

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from backoffice.cms import Cms
from tests.app.conftest import DERIVED, HICP
from tests.app.test_cms_comparisons import body as comparison_body
from tests.app.test_cms_reads import _page, publish

CANONICAL = "https://joao.date/dados"


def _meta(html: str, name: str) -> str:
    match = re.search(rf'<meta name="{re.escape(name)}" content="([^"]*)">', html)
    assert match is not None, (name, html[:500])
    return match.group(1)


def _property(html: str, prop: str) -> str:
    match = re.search(rf'<meta property="{re.escape(prop)}" content="([^"]*)">', html)
    assert match is not None, (prop, html[:500])
    return match.group(1)


def _title(html: str) -> str:
    match = re.search(r"<title>(.*?)</title>", html, re.S)
    assert match is not None
    return match.group(1).strip()


def _canonical(html: str) -> str:
    match = re.search(r'<link rel="canonical" href="([^"]*)">', html)
    assert match is not None, html[:500]
    return match.group(1)


def _assert_shared_head(html: str, expected_title: str) -> None:
    assert _title(html) == expected_title
    assert _property(html, "og:title") == expected_title
    assert _property(html, "og:description") == _meta(html, "description")
    assert _property(html, "og:url") == _canonical(html)
    assert _property(html, "og:site_name") == "Prumo"
    assert _property(html, "og:locale") == "pt_PT"


def test_public_pages_carry_route_specific_metadata(client):
    home = client.get("/").text
    assert "Prumo" in _title(home)
    assert _canonical(home) == CANONICAL + "/"
    assert _meta(home, "description")
    _assert_shared_head(home, _title(home))

    for path, title, canonical in (
        ("/fontes", "Fontes e licenças - Prumo", CANONICAL + "/fontes"),
        ("/metodologia", "Metodologia - Prumo", CANONICAL + "/metodologia"),
        ("/temas/economy", "Economia - Prumo", CANONICAL + "/temas/economy"),
        (f"/series/{HICP}", "Taxa de variação homóloga do IHPC - Portugal - Prumo",
         CANONICAL + f"/series/{HICP}"),
        (f"/calculadas/{DERIVED}",
         "Taxa de desemprego - variação homóloga (p.p.) - Prumo",
         CANONICAL + f"/calculadas/{DERIVED}"),
    ):
        html = client.get(path).text
        assert _title(html) == title, path
        assert _canonical(html) == canonical, path
        assert _meta(html, "description").strip(), path
        _assert_shared_head(html, title)

    series = client.get(f"/series/{HICP}").text
    description = _meta(series, "description")
    assert "Fonte: INE - Instituto Nacional de Estatística" in description
    assert "outubro de 2026" in description


def test_canonical_never_uses_a_forwarded_host_or_protocol(client):
    response = client.get(f"/series/{HICP}", headers={
        "Host": "evil.example",
        "X-Forwarded-Host": "evil.example",
        "X-Forwarded-Proto": "http",
        "X-Forwarded-Prefix": "/dados",
    })
    assert response.status_code == 200
    assert _canonical(response.text) == CANONICAL + f"/series/{HICP}"
    assert "evil.example" not in response.text


def test_cms_pages_and_charts_publish_their_own_metadata(site_path, client):
    cms = Cms(site_path, site_path)
    publish(cms, "chart", "inflacao-desemprego",
            {"title": "Inflação e desemprego", "note": "Dois indicadores no mesmo gráfico.",
             "series_a": HICP, "series_b": "ine.unemployment_monthly.PT", "derived_key": None,
             "window": "max", "scale": "single", "day": None})
    publish(cms, "page", "precos-e-desemprego", _page([
        {"type": "text", "text": "Uma leitura editorial dos dois indicadores."},
        {"type": "chart", "chart_slug": "inflacao-desemprego"},
    ], introduction="Uma leitura editorial dos dois indicadores."))

    page = client.get("/paginas/precos-e-desemprego").text
    assert _title(page) == "Preços e desemprego - Prumo"
    assert _canonical(page) == CANONICAL + "/paginas/precos-e-desemprego"
    assert "Uma leitura editorial" in _meta(page, "description")
    _assert_shared_head(page, _title(page))

    chart = client.get("/graficos/inflacao-desemprego").text
    assert _title(chart) == "Inflação e desemprego - Prumo"
    assert _canonical(chart) == CANONICAL + "/graficos/inflacao-desemprego"
    assert "Dois indicadores" in _meta(chart, "description")
    _assert_shared_head(chart, _title(chart))


def test_comparison_charts_are_canonical_under_comparar_on_both_addresses(site_path, client):
    cms = Cms(site_path, site_path)
    publish(cms, "chart", "inflacao-e-desemprego", comparison_body())

    comparison = client.get("/comparar/inflacao-e-desemprego").text
    chart = client.get("/graficos/inflacao-e-desemprego").text
    assert _canonical(comparison) == CANONICAL + "/comparar/inflacao-e-desemprego"
    assert _canonical(chart) == CANONICAL + "/comparar/inflacao-e-desemprego"
    assert _title(comparison) == _title(chart) == "Inflação e desemprego - Prumo"


def test_indexable_and_noindex_surfaces_disagree_never(client):
    for path in ("/", "/fontes", "/metodologia", f"/series/{HICP}", "/pesquisa", "/comparar"):
        response = client.get(path)
        assert response.status_code == 200, path
        assert _meta(response.text, "robots") == "index, follow", path
        assert response.headers["x-robots-tag"] == "index, follow", path

    noindex = ("/caderno?s=" + HICP, "/pesquisa?q=inflação", f"/pesquisa?s={HICP}",
               "/comparar?q=inflação", "/comparar?tema=economy", "/comparar?q=", "/nao-existe")
    for path in noindex:
        response = client.get(path)
        assert response.status_code == (404 if path == "/nao-existe" else 200), path
        assert _meta(response.text, "robots") == "noindex, follow", path
        assert response.headers["x-robots-tag"] == "noindex, follow", path
        assert '<link rel="canonical"' not in response.text, path
        assert "link" not in response.headers, path

    unavailable = TestClient(create_app("/does-not-exist"))
    response = unavailable.get("/fontes")
    assert response.status_code == 503
    assert _meta(response.text, "robots") == "noindex, follow"
    assert response.headers["x-robots-tag"] == "noindex, follow"


def test_csv_exports_are_noindex_without_html_metadata(client):
    response = client.get(f"/series/{HICP}.csv")
    assert response.status_code == 200
    assert response.headers["x-robots-tag"] == "noindex, follow"
    assert "<html" not in response.text.lower()


def test_drafts_and_unknown_cms_addresses_are_noindex_404(site_path, client):
    cms = Cms(site_path, site_path)
    cms.create("page", "rascunho", _page([{"type": "text", "text": "Por publicar."}]),
               actor="fixture", note="criar")
    for path in ("/paginas/rascunho", "/graficos/por-publicar", "/paginas/nao-existe"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert _meta(response.text, "robots") == "noindex, follow", path
        assert response.headers["x-robots-tag"] == "noindex, follow", path
        assert '<link rel="canonical"' not in response.text, path


@pytest.mark.parametrize("prefix", ("", "/dados"))
def test_canonical_is_identical_on_both_public_mounts(client, prefix):
    html = client.get(f"/series/{HICP}", headers={"X-Forwarded-Prefix": prefix}).text
    assert _canonical(html) == CANONICAL + f"/series/{HICP}"
