"""Cards carry one explicit reader scale; detail and tables keep the exact source token.

A card may say `11,42` + `milhões de habitantes`. It may not turn a series already stored in
millions into millions again. The detail page and its tables keep the unrounded token in the
shared `original_value` disclosure, localized for reading and labelled with the raw token that
the publisher supplied.
"""
from fastapi.testclient import TestClient

from app import reads
from app.main import create_app
from ingest.db import open_db
from presentation.catalog import pt
from tests.app.conftest import T4, build, fetch

POP = "ine.population.PT"
CREDIT = "bportugal.credit_consumer.PT"
DEATHS = "ine.deaths.PT"
PCT = "ine.hicp_scale_test.PT"


def _build(path):
    """The served fixture plus synthetic series, inserted directly so its derived run survives."""
    build(path)
    db = open_db(path)
    try:
        for series_id, key, theme, frequency, unit in (
                (POP, "ine_population.PT.A", "demography", "A", "N.º"),
                (CREDIT, "credit_consumer.PT.M", "economy", "M", "MEUR"),
                (DEATHS, "ine_deaths.PT.A", "demography", "A", "N.º"),
                (PCT, "hicp_yoy.PT.M", "economy", "M", "%")):
            db.conn.execute(
                "INSERT INTO series(id, source_id, indicator_key, role, theme, geography, "
                "frequency, unit, active) SELECT ?, source_id, ?, 'primary', ?, 'PT', ?, ?, 1 "
                "FROM series WHERE id = 'ine.hicp_yoy.PT'",
                (series_id, key, theme, frequency, unit))
        fetch(db, POP, {"2025": "11420000"}, T4, sha="1" * 64)
        fetch(db, CREDIT, {"2026-10": "7610"}, T4, sha="2" * 64)
        fetch(db, DEATHS, {"2025": "85000"}, T4, sha="3" * 64)
        fetch(db, PCT, {"2026-10": "1.8"}, T4, sha="4" * 64)
    finally:
        db.close()


def test_cards_scale_counts_and_currency_without_reapplying_the_source_scale(
        tmp_path, monkeypatch):
    path = tmp_path / "scales.db"
    _build(path)
    monkeypatch.setattr(pt, "CURATED_HOME", [
        {"series": POP, "label": "População residente", "derived": None},
        {"series": CREDIT, "label": "Crédito ao consumo", "derived": None},
        {"series": DEATHS, "label": "Óbitos", "derived": None},
        {"series": PCT, "label": "Inflação (IHPC)", "derived": None},
    ])
    reads.clear_cache()
    db = open_db(path)
    try:
        page = reads.home(db)
    finally:
        db.close()
    cards = {card.series_id: card for card in page.cards}

    population = cards[POP]
    assert population.unit_text == "habitantes"
    assert population.value_display == "11,42"
    assert population.value_scale_text == "milhões de habitantes"

    credit = cards[CREDIT]
    assert credit.unit_text == "milhões de euros"       # the stored unit, unchanged
    assert credit.value_display == "7,61"               # not 7 610 000 or 7 610 milhões
    assert credit.value_scale_text == "mil milhões de euros"

    deaths = cards[DEATHS]
    assert deaths.unit_text == "número"
    assert deaths.value_display == "85\u00a0000"
    assert deaths.value_scale_text is None

    inflation = cards[PCT]
    assert inflation.unit_text == "%"
    assert inflation.value_display == "1,8"
    assert inflation.value_scale_text is None


def test_detail_and_tables_expose_the_localized_exact_token_plus_the_raw_one(tmp_path):
    path = tmp_path / "originals.db"
    _build(path)
    with TestClient(create_app(str(path))) as client:
        html = client.get(f"/series/{POP}").text
    assert 'class="figure-unit">habitantes</span>' in html
    assert ('<span class="num">11\u00a0420\u00a0000</span> '
            '<span class="orig-token">Token de origem: <code>11420000</code></span>') in html
    assert html.count('<summary>Valor original</summary>') >= 2  # latest figure and table


def test_derived_page_keeps_localized_and_raw_originals_in_its_tables(tmp_path):
    path = tmp_path / "derived-originals.db"
    _build(path)
    with TestClient(create_app(str(path))) as client:
        html = client.get("/calculadas/derived.unemployment_monthly.PT.yoy_change").text
    assert ('<span class="num">0,3</span> '
            '<span class="orig-token">Token de origem: <code>0.3</code></span>') in html
    assert ('<span class="num">6,4</span> '
            '<span class="orig-token">Token de origem: <code>6.4</code></span>') in html
