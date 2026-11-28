"""sitemap.xml is built from one read-only snapshot and lists only live public content.

Eligibility is the same rule the pages use: published CMS revisions that still render,
served primary series and served calculated series. Drafts, unknown addresses, cross-check
entries and withheld sources never appear. `lastmod` is a stored receipt or editorial
publication time, never the wall clock, and is omitted when that time cannot be grounded.
"""
import xml.etree.ElementTree as ET

from backoffice.cms import Cms
from ingest.db import open_db
from tests.app.conftest import (
    DERIVED,
    HICP,
    INACTIVE,
    T2,
    T3,
    T4,
    UNEMP,
    WITHHELD,
    WORLD,
    XCHECK,
)
from tests.app.test_cms_comparisons import body as comparison_body
from tests.app.test_cms_reads import _chart, _page, publish

NS = {"s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
CANONICAL = "https://joao.date/dados"


def _entries(client):
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/xml")
    root = ET.fromstring(response.content)
    assert root.tag == f"{{{NS['s']}}}urlset"
    out = {}
    for url in root.findall("s:url", NS):
        loc = url.findtext("s:loc", namespaces=NS)
        assert loc and loc not in out, f"duplicate sitemap loc: {loc}"
        out[loc] = url.findtext("s:lastmod", namespaces=NS)
    return out


def _publication_time(path, kind, slug):
    db = open_db(path)
    try:
        events = db.cms_events(kind, slug)
    finally:
        db.close()
    return next(event["ts"] for event in events if event["action"] == "published")


def test_sitemap_lists_only_eligible_series_content_and_derived(site_path, client):
    cms = Cms(site_path, site_path)
    publish(cms, "page", "precos-e-desemprego", _page([
        {"type": "text", "text": "Leitura editorial publicada."},
    ]))
    publish(cms, "chart", "inflacao-desemprego", _chart())
    publish(cms, "chart", "inflacao-e-desemprego", comparison_body())
    cms.create("page", "rascunho", _page([{"type": "text", "text": "Rascunho."}]),
               actor="fixture", note="criar")
    cms.create("chart", "grafico-rascunho", _chart(), actor="fixture", note="criar")

    locs = _entries(client)

    for expected in (
        CANONICAL + "/",
        CANONICAL + "/pesquisa",
        CANONICAL + "/fontes",
        CANONICAL + "/metodologia",
        CANONICAL + "/comparar",
        CANONICAL + "/paginas",
        CANONICAL + "/temas/economy",
        CANONICAL + f"/series/{HICP}",
        CANONICAL + f"/series/{UNEMP}",
        CANONICAL + f"/series/{WORLD}",
        CANONICAL + f"/calculadas/{DERIVED}",
        CANONICAL + "/paginas/precos-e-desemprego",
        CANONICAL + "/graficos/inflacao-desemprego",
        CANONICAL + "/comparar/inflacao-e-desemprego",
    ):
        assert expected in locs, expected

    for excluded in (
        CANONICAL + f"/series/{WITHHELD}",
        CANONICAL + f"/series/{XCHECK}",
        CANONICAL + f"/series/{INACTIVE}",
        CANONICAL + "/paginas/rascunho",
        CANONICAL + "/graficos/grafico-rascunho",
        CANONICAL + "/graficos/inflacao-e-desemprego",
        CANONICAL + "/paginas/nao-existe",
        CANONICAL + "/graficos/nao-existe",
    ):
        assert excluded not in locs, excluded


def test_sitemap_lastmod_comes_from_stored_receipts_and_publication(site_path, client):
    cms = Cms(site_path, site_path)
    publish(cms, "page", "precos-e-desemprego", _page([
        {"type": "text", "text": "Leitura editorial publicada."},
    ]))
    publish(cms, "chart", "inflacao-desemprego", _chart())
    page_published = _publication_time(site_path, "page", "precos-e-desemprego")
    chart_published = _publication_time(site_path, "chart", "inflacao-desemprego")

    locs = _entries(client)

    assert locs[CANONICAL + f"/series/{HICP}"] == T3
    assert locs[CANONICAL + f"/series/{UNEMP}"] == T3
    assert locs[CANONICAL + f"/series/{WORLD}"] == T2
    assert locs[CANONICAL + f"/calculadas/{DERIVED}"] == T4
    assert locs[CANONICAL + "/paginas/precos-e-desemprego"] == page_published
    assert locs[CANONICAL + "/graficos/inflacao-desemprego"] == chart_published
    assert page_published.startswith("2026-11-")
    assert locs[CANONICAL + "/fontes"] is None
    assert locs[CANONICAL + "/"] is None  # legacy home has no editorial publication


def test_sitemap_drops_a_chart_when_its_source_licence_is_revoked(site_path, client):
    cms = Cms(site_path, site_path)
    publish(cms, "chart", "pib-mundial", _chart(
        title="PIB mundial", series_a=WORLD, series_b=None))
    publish(cms, "page", "leitura-mundial", _page([
        {"type": "card", "series_id": WORLD, "derived_key": None},
    ], title="Leitura mundial"))

    assert CANONICAL + "/graficos/pib-mundial" in _entries(client)

    db = open_db(site_path)
    try:
        db.conn.execute("UPDATE source SET redistribution_ok = 0 WHERE name = 'worldbank'")
    finally:
        db.close()

    locs = _entries(client)
    assert CANONICAL + "/graficos/pib-mundial" not in locs
    assert CANONICAL + f"/series/{WORLD}" not in locs
    # The page still renders with a generic availability note, so it stays listed.
    assert CANONICAL + "/paginas/leitura-mundial" in locs
    assert client.get("/graficos/pib-mundial").status_code == 404
