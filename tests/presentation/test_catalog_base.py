"""The base-series catalogue must cover every series the site can serve.

The registry is the authority: every active series whose source may be redistributed must
resolve a Portuguese family, geography, unit, theme, frequency and (when declared) adjustment,
so a page render can never fall back to a raw code.
"""
import re
from pathlib import Path

import pytest
import yaml

from presentation import (
    MissingText,
    base_unit_text,
    card_scale_label,
    derived_unit_text,
    family_title,
    flag_text,
    frequency_text,
    geography_name,
    seasonal_text,
    series_title,
    series_unit_text,
    source_title,
    theme_text,
    unit_scale_exponent,
    withheld_note,
)
from presentation.catalog import en, pt

REGISTRY = Path(__file__).resolve().parents[2] / "registry" / "core.yaml"


def _registry():
    return yaml.safe_load(REGISTRY.read_text())


def _family(indicator_key: str) -> str:
    parts = indicator_key.split(".")
    return ".".join(parts[:-2]) if len(parts) >= 3 else indicator_key


def _served_series():
    data = _registry()
    rows = [s for s in data["series"]
            if s.get("active") is not False
            and data["sources"][s["source"]].get("redistribution_ok")]
    assert rows, "registry has no active redistributable series"
    return data, rows


def test_catalogue_covers_every_served_series():
    _, rows = _served_series()
    for s in rows:
        assert family_title("pt", _family(s["indicator_key"]))
        assert geography_name("pt", s["geography"])
        assert base_unit_text("pt", s["unit"])
        assert theme_text("pt", s["theme"])
        assert frequency_text("pt", s["frequency"])
        assert source_title("pt", s["source"])
        if s.get("seasonal_adjustment"):
            assert seasonal_text("pt", s["seasonal_adjustment"])


def test_catalogue_has_no_orphan_family_titles():
    _, rows = _served_series()
    used = {_family(s["indicator_key"]) for s in rows}
    assert set(pt.FAMILIES) == used


def test_series_title_composes_with_geography():
    assert series_title("pt", "ine_population", "PT") == "População residente - Portugal"
    assert series_title("pt", "unemployment_rate", "DE") == "Taxa de desemprego - Alemanha"
    assert series_title("pt", "eur_usd", "EA") == "Taxa de câmbio euro-dólar"


def test_flags_match_the_ingest_vocabulary():
    # A hand-written list missed `revised` once: one such Eurostat row 500s every page that
    # renders it, so the catalogue is compared with the vocabulary the adapters write.
    from ingest.flags import FLAGS as INGEST_FLAGS

    assert set(pt.FLAGS) == set(INGEST_FLAGS)
    assert flag_text("pt", "provisional") == "provisório"
    assert flag_text("pt", "normal") == ""
    assert flag_text("pt", "revised") == "revisto"


def test_every_withheld_source_has_a_reader_note():
    data = _registry()
    withheld = {name for name, src in data["sources"].items()
                if not src.get("redistribution_ok")}
    assert withheld, "registry has no withheld source"
    for name in withheld:
        note = withheld_note("pt", name)
        assert note and "UNVERIFIED" not in note and "pending" not in note
    assert set(pt.WITHHELD_NOTES) == withheld


def test_missing_base_key_raises():
    for call in (lambda: family_title("pt", "nope"),
                 lambda: geography_name("pt", "XX"),
                 lambda: base_unit_text("pt", "nope"),
                 lambda: flag_text("pt", "nope"),
                 lambda: theme_text("pt", "nope"),
                 lambda: frequency_text("pt", "nope"),
                 lambda: seasonal_text("pt", "nope"),
                 lambda: source_title("pt", "nope"),
                 lambda: series_title("pt", "nope", "PT")):
        with pytest.raises(MissingText):
            call()


def test_english_catalogue_is_explicitly_empty_and_refuses():
    assert en.FAMILIES == {}
    assert en.GEOGRAPHIES == {}
    assert en.SELF_LOCATING_FAMILIES == frozenset()
    with pytest.raises(MissingText):
        family_title("en", "ine_population")


def test_curated_home_resolves_to_active_series_and_declared_derived():
    data, rows = _served_series()
    ids = {s["id"] for s in rows}
    by_id = {s["id"]: s for s in rows}
    derived = {d["key"]: d for d in data["derived"]}
    assert 8 <= len(pt.CURATED_HOME) <= 16
    seen = set()
    for card in pt.CURATED_HOME:
        assert set(card) == {"series", "label", "derived"}
        assert card["series"] in ids, card["series"]
        assert card["series"] not in seen, f"duplicate curated series {card['series']}"
        seen.add(card["series"])
        assert by_id[card["series"]].get("role", "primary") == "primary"
        assert card["label"].strip()
        if card["derived"] is not None:
            assert card["derived"] in derived, card["derived"]
            assert derived[card["derived"]]["base"] == card["series"]
            assert derived[card["derived"]].get("active") is not False


def test_highlights_name_the_bond_yield_and_the_electricity_band():
    labels = {card["series"]: card["label"] for card in pt.CURATED_HOME}
    assert labels["bportugal.pt_10y.PT"] == "Juro das OT a 10 anos"
    assert labels["eurostat.electricity_price_household.PT"] == "Eletricidade doméstica"
    electricity = pt.FAMILIES["eurostat_electricity_price_household"]
    assert "2 500 a 4 999 kWh/ano" in electricity
    assert "impostos" in electricity and "semestral" in electricity
    assert "Dívida pública a 10 anos" not in labels.values()


def test_context_units_are_only_used_where_the_definition_names_the_count():
    assert series_unit_text("pt", "N.º", "ine_population") == "habitantes"
    assert series_unit_text("pt", "N.º", "ine_live_births") == "nados-vivos"
    assert series_unit_text("pt", "N.º", "worldbank_population") == "habitantes"
    assert series_unit_text("pt", "balance", "consumer_confidence") == "pontos de saldo"
    assert series_unit_text("pt", "N.º", "ine_deaths") == "número"
    assert series_unit_text("pt", "%", "hicp_yoy") == "%"
    assert {family for family, _ in pt.UNIT_CONTEXTS} <= set(pt.FAMILIES)


def test_card_scale_labels_are_explicit_and_never_scale_unsupported_units():
    assert card_scale_label("pt", "N.º", "ine_population", 6) == "milhões de habitantes"
    assert card_scale_label("pt", "N.º", "ine_population", 6,
                            singular=True) == "milhão de habitantes"
    assert card_scale_label("pt", "MEUR", "credit_consumer", 9) == "mil milhões de euros"
    assert card_scale_label("pt", "EUR", "eurostat_gdp_quarterly", 6) == "milhões de euros"
    assert card_scale_label("pt", "N.º", "ine_deaths", 6) is None
    assert card_scale_label("pt", "%", "hicp_yoy", 6) is None


@pytest.mark.parametrize("unit", ["%", "pp", "balance", "I15", "EUR/kWh", "GWh", "tep/M€",
                                  "Mton CO2e"])
def test_rates_indices_and_physical_units_never_receive_a_card_scale(unit):
    assert unit_scale_exponent(unit) is None


def test_derived_balance_units_use_points_only_for_the_consumer_survey():
    assert derived_unit_text("pt", "balance", "consumer_confidence") == "pontos de saldo"
    assert derived_unit_text("pt", "balance", "ine_conf_manufacturing") == "saldo"
    assert derived_unit_text("pt", "pp", "pt_10y") == "p.p."


def test_every_derived_title_states_its_unit():
    """The derived page's chart omits the separate unit because the title already ends with
    it. A key whose title lacks that parenthetical would render a chart with no unit at all."""
    data = _registry()
    for d in data["derived"]:
        key = d["key"]
        title = pt.TITLES.get(key)
        assert title, f"derived key with no Portuguese title: {key}"
        assert re.search(r"\([^)]*\)$", title), (key, title)


def test_no_visible_text_is_a_raw_code():
    # Units whose publisher symbol is already the reader text ('%', 'GWh', ...) may match.
    identical_ok = {"%", "anos", "GWh", "kWh"}
    for table in (pt.FAMILIES, pt.GEOGRAPHIES, pt.BASE_UNITS, pt.THEMES,
                  pt.FREQUENCIES, pt.SOURCE_TITLES):
        for code, text in table.items():
            assert text.strip(), code
            if table is pt.BASE_UNITS and code in identical_ok:
                continue
            assert text != code, code
