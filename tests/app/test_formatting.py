"""PT reader formatting is bounded without changing source tokens."""
from decimal import Decimal

from app.formatting import (
    decimal_or_none,
    format_axis,
    format_count,
    format_date,
    format_datetime,
    format_period,
    format_value,
    localize_exact,
    prepare_value,
    scaled_card_value,
)


def test_value_limits_significant_figures_and_groups_thousands():
    assert format_value("1234567.80") == "1\u00a0235\u00a0000"
    assert format_value("3.90") == "3,9"
    assert format_value("3.9") == "3,9"
    assert format_value("-0.50") == "-0,5"
    assert format_value("0") == "0"


def test_unparseable_token_is_returned_unchanged():
    assert format_value("n/d") == "n/d"
    assert format_value("1,5") == "1,5"


def test_axis_ticks_round_and_use_pt_separators():
    assert format_axis(Decimal("5000")) == "5\u00a0000"
    assert format_axis(Decimal("2.5")) == "2,5"
    assert format_axis(Decimal("-0.25")) == "-0,25"
    assert format_axis(Decimal("0.0001")) == "1e-4"


def test_periods_in_portuguese():
    assert format_period("2026", "A") == "2026"
    assert format_period("2026-10", "M") == "outubro de 2026"
    assert format_period("2026-Q1", "Q") == "1.º trimestre de 2026"
    assert format_period("2026-S2", "S") == "2.º semestre de 2026"
    assert format_period("2026-11-13", "D") == "13/11/2026"
    assert format_period("2026-11-13T14:30:00+00:00", "PT15M") == "13/11/2026, 14:30 UTC"


def test_unknown_period_shape_falls_back_to_the_stored_string():
    assert format_period("2026-Q9", "Q") == "2026-Q9"


def test_timestamps_are_utc():
    assert format_datetime("2026-11-15T08:49:47.174522+00:00") == "15/11/2026, 08:49 UTC"
    assert format_datetime("2026-11-15T10:49:47+02:00") == "15/11/2026, 08:49 UTC"
    assert format_date("2026-11-15T08:49:47+00:00") == "15/11/2026"
    assert format_datetime(None) == ""


def test_counts_are_grouped():
    assert format_count(1308) == "1\u00a0308"
    assert format_count(0) == "0"


def test_decimal_helper_is_strict():
    assert decimal_or_none("1.50") == Decimal("1.50")
    assert decimal_or_none("n/d") is None


def test_prepared_value_keeps_the_raw_token_and_a_localized_exact_form():
    prepared = prepare_value("11420000")
    assert (prepared.token, prepared.display) == ("11420000", "11\u00a0420\u00a0000")
    assert prepared.exact == "11\u00a0420\u00a0000"
    assert prepared.number == Decimal("11420000")

    revision = prepare_value("2.3451")
    assert (revision.token, revision.display) == ("2.3451", "2,345")
    assert revision.exact == "2,3451"

    scientific = prepare_value("1.234567e-8")
    assert scientific.display == "1,235e-8"
    assert scientific.exact == "1,234567e-8"


def test_exact_localization_never_rounds_or_drops_fractional_digits():
    assert localize_exact("1234567.80") == "1\u00a0234\u00a0567,80"
    assert localize_exact("-0.005") == "-0,005"
    assert localize_exact("n/d") == "n/d"


def test_card_scale_uses_explicit_millions_and_billions():
    population = scaled_card_value(prepare_value("11420000"), source_exponent=0)
    assert population is not None
    assert population.exponent == 6 and population.value.display == "11,42"

    billions = scaled_card_value(prepare_value("7610000000"), source_exponent=0)
    assert billions is not None
    assert billions.exponent == 9 and billions.value.display == "7,61"


def test_card_scale_never_reapplies_a_million_to_a_series_already_in_millions():
    millions = scaled_card_value(prepare_value("7610"), source_exponent=6)
    assert millions is not None
    assert millions.exponent == 9 and millions.value.display == "7,61"

    below = scaled_card_value(prepare_value("500"), source_exponent=6)
    assert below is None


def test_card_scale_is_bounded_to_meaningful_magnitudes_and_shapes():
    assert scaled_card_value(prepare_value("999999"), source_exponent=0) is None
    assert scaled_card_value(prepare_value("0"), source_exponent=0) is None
    assert scaled_card_value(prepare_value("-11420000"), source_exponent=0).value.display == "-11,42"
    assert scaled_card_value(prepare_value("n/d"), source_exponent=0) is None
