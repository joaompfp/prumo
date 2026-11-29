"""Page composition for the public site: Db reads turned into reader-facing values.

No SQL here (every query is a Db method) and no reader text outside `presentation`. Values keep
their stored token; dates, periods and flags get Portuguese text. Dataclasses are frozen so a
template cannot mutate what the page was assembled from.
"""
import logging
import re
import time
from collections import Counter
from dataclasses import dataclass, replace
from typing import Generic, Sequence, TypeVar
from urllib.parse import urlencode

from app import chart_model, discovery, interactive
from app.chart_model import ComparisonModel, LineChartModel
from app.formatting import (
    decimal_or_none,
    format_count,
    format_date,
    format_datetime,
    format_period,
    format_value,
    is_later,
    prepare_value,
    scaled_card_value,
)
from ingest.db import Db
from ingest.editorial_rules import MAX_SLOTS, SlotFacts, page_problems, slot_problem
from presentation import (
    MissingText,
    attribution_text,
    base_unit_text,
    calculated_attribution,
    card_scale_label,
    caveat_text,
    chart_ui,
    collection_freshness_text,
    comparison_intro,
    comparison_pair,
    comparisons,
    derived_title,
    derived_unit_text,
    describe_formula,
    family_of,
    family_title,
    flag_text,
    frequency_text,
    geography_name,
    page_text,
    search_aliases,
    seasonal_text,
    series_title,
    series_unit_text,
    source_text,
    source_title,
    theme_blurb,
    theme_text,
    unit_scale_exponent,
    unit_text,
    withheld_note,
)
from presentation.catalog import pt

log = logging.getLogger("prumo.app")

PAGE_SIZE = 50
SEARCH_PAGE_SIZE = 24
SEARCH_CAP = 100
SEARCH_MAX_QUERY = 200
SEARCH_MAX_PAGE_DIGITS = 6
TABLE_CAP = 60
REVISION_CAP = 30
CATALOGUE_TTL_S = 30.0

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")

THEME_ORDER = ("economy", "demography", "energy")
EU_GEOS = frozenset({"EU27_2020", "EA", "EU", "EL", "GR"})
PT_GEOS = frozenset({"PT", "Continente"})
GROUPS = (("", "Todos"), ("pt", "Portugal"), ("eu", "União Europeia"), ("world", "Mundo"))

_catalogue_cache: dict[str, tuple[float, list[dict]]] = {}
_day_cache: dict[tuple[str, str], tuple[float, tuple[tuple[str, int], ...]]] = {}
DAY_COUNTS_TTL_S = 60.0


def clear_cache() -> None:
    _catalogue_cache.clear()
    _day_cache.clear()


def _db_key(db: Db) -> str:
    """The database file this handle reads, as the cache key. The PRAGMA lives on the handle
    (`Db.file_label`), so the read layer holds no SQL of its own (see test_boundaries)."""
    return db.file_label()


def catalogue(db: Db, *, fresh: bool = False) -> list[dict]:
    """The served primary catalogue, cached for a few seconds per database file."""
    key = _db_key(db)
    now = time.monotonic()
    hit = _catalogue_cache.get(key)
    if hit is not None and hit[0] > now and not fresh:
        return hit[1]
    rows = db.public_catalogue()
    _catalogue_cache[key] = (now + CATALOGUE_TTL_S, rows)
    return rows


def _day_counts(db: Db, series_id: str) -> tuple[tuple[str, int], ...]:
    """Days and interval counts of a 15-minute series, cached: one scan of the series is 80 ms
    and the page only needs to know which day to open and which days exist."""
    key = (_db_key(db), series_id)
    now = time.monotonic()
    hit = _day_cache.get(key)
    if hit is not None and hit[0] > now:
        return hit[1]
    rows = db.public_day_counts(series_id)
    _day_cache[key] = (now + DAY_COUNTS_TTL_S, rows)
    return rows


def _title(row: dict, lang: str) -> str:
    return series_title(lang, row["family"], row["geography"])


def _flag(row: dict, lang: str) -> str:
    code = row.get("latest_status_flag") or row.get("status_flag")
    return flag_text(lang, code) if code else ""


def _geo_group(geography: str) -> str:
    if geography in PT_GEOS:
        return "pt"
    if geography in EU_GEOS:
        return "eu"
    return "world"


# Built-in series pages count calendar years (10/25 includes the current year); the CMS
# vocabulary is a rolling window that starts that many years before the latest data time.
_CALENDAR_WINDOW_YEARS = {"10": 10, "25": 25}
_ROLLING_WINDOW_YEARS = {"1y": 1, "5y": 5, "10y": 10}


def window_start(latest: str, frequency: str, window: str) -> str | None:
    """First canonical period a window must include, measured from the latest data time.

    None means "no lower bound" (the maximum window, an unknown token or a series whose
    periods are not year-shaped). The clock is never consulted: a stale dataset still shows
    its own newest periods instead of an empty window.
    """
    if not latest[:4].isdigit():
        return None
    if window in _CALENDAR_WINDOW_YEARS:
        target_year = int(latest[:4]) - (_CALENDAR_WINDOW_YEARS[window] - 1)
    elif window in _ROLLING_WINDOW_YEARS:
        target_year = int(latest[:4]) - _ROLLING_WINDOW_YEARS[window]
    else:
        return None
    if frequency == "A":
        return str(target_year)
    if frequency == "M" and len(latest) >= 7:
        return f"{target_year}-{latest[5:7]}"
    if frequency in ("Q", "S") and len(latest) >= 7:
        return f"{target_year}{latest[4:7]}"
    return None


@dataclass(frozen=True)
class ValueView:
    period: str
    period_text: str
    value_text: str
    value_display: str
    status: str | None
    status_text: str
    fetched_at: str
    fetched_text: str
    raw_sha: str | None = None
    value_exact: str = ""


def _value_view(row: dict, frequency: str, lang: str) -> ValueView:
    status = row.get("status_flag")
    prepared = prepare_value(row["value_text"])
    return ValueView(period=row["period"],
                     period_text=format_period(row["period"], frequency),
                     value_text=prepared.token,
                     value_display=prepared.display,
                     status=status, status_text=flag_text(lang, status) if status else "",
                     fetched_at=row.get("fetched_at") or "",
                     fetched_text=format_datetime(row.get("fetched_at")),
                     raw_sha=row.get("raw_sha"),
                     value_exact=prepared.exact)


@dataclass(frozen=True)
class ProvenanceView:
    value_display: str
    period_text: str
    fetched_text: str
    confirmed_text: str
    confirmed_iso: str
    confirmation_later: bool
    confirmation_known: bool
    confirmation_shortcut: bool
    run_id: int
    run_state: str
    http_status: int | None
    sha256: str | None
    bytes_text: str
    raw_url: str | None
    verification_created_text: str
    sample_size_text: str
    verification_passed: bool
    sample_procedure: str
    verifier_channel: str
    sampled: bool
    native_code: str | None
    series_url: str | None
    licence: str
    licence_url: str
    attribution: str


@dataclass(frozen=True)
class VersionView:
    value_display: str
    status_text: str
    fetched_text: str
    served: bool
    raw_value: str = ""
    exact_value: str = ""


@dataclass(frozen=True)
class RevisionView:
    period: str
    period_text: str
    versions: tuple[VersionView, ...]


@dataclass(frozen=True)
class DerivedLink:
    key: str
    title: str
    unit_text: str
    latest_value_text: str | None
    latest_value_display: str | None
    latest_period_text: str | None
    caveats: tuple[str, ...]


@dataclass(frozen=True)
class CrossCheck:
    id: str
    source_title: str
    attribution: str
    value_display: str
    period_text: str
    fetched_text: str
    status_text: str
    unit_text: str
    raw_value: str = ""
    exact_value: str = ""


@dataclass(frozen=True)
class SeriesView:
    id: str
    title: str
    family_title: str
    geography: str
    geography_text: str
    theme: str
    theme_text: str
    frequency: str
    frequency_text: str
    unit: str
    unit_text: str
    seasonal_text: str
    base_year: int | None
    source: str
    source_title: str
    attribution: str
    licence: str
    licence_url: str
    native_code: str | None
    series_url: str | None
    latest: ValueView


@dataclass(frozen=True)
class SeriesDetail:
    series: SeriesView
    values: tuple[ValueView, ...]
    chart_points: tuple[dict, ...]
    chart: LineChartModel | None
    chart_payload: dict | None
    chart_range_label: str
    chart_hint: str
    provenance: ProvenanceView | None
    revisions: tuple[RevisionView, ...]
    revised_periods: int
    unchanged_periods: int
    derived: tuple[DerivedLink, ...]
    cross_checks: tuple[CrossCheck, ...]
    window: str
    windows: tuple[tuple[str, str], ...]
    is_15m: bool
    days: tuple[str, ...]
    day: str | None
    total_periods: int
    table_note: str


def provenance_view(p: dict, frequency: str, lang: str, *,
                    confirmed_at: str | None = None,
                    confirmed_shortcut: bool = False) -> ProvenanceView:
    """One receipt's reader view. `fetched_at` is the original collection; `confirmed_at` is a
    later retrieval that confirmed the retained data is current. `confirmed_shortcut` marks the
    identical-bytes/values re-fetch, which is never a new observation, verification or sample."""
    period_text = format_period(p["period"], frequency)
    title = series_title(lang, family_of(p["indicator_key"]), p["geography"])
    fetched_text = format_datetime(p["fetched_at"])
    confirmed_text = format_datetime(confirmed_at) if confirmed_at else ""
    return ProvenanceView(
        value_display=format_value(p["value_text"]),
        period_text=period_text,
        fetched_text=fetched_text,
        confirmed_text=confirmed_text,
        confirmed_iso=confirmed_at or "",
        confirmation_later=is_later(confirmed_at, p["fetched_at"]),
        confirmation_known=bool(confirmed_at),
        confirmation_shortcut=confirmed_shortcut,
        run_id=p["run_id"], run_state=p["run_state"], http_status=p["http_status"],
        sha256=p["sha256"], bytes_text=format_count(p["bytes"]) if p["bytes"] is not None else "",
        raw_url=p["raw_url"],
        verification_created_text=format_datetime(p["verification_created_at"]),
        sample_size_text=format_count(p["sample_size"]) if p["sample_size"] is not None else "",
        verification_passed=bool(p["verification_passed"]),
        sample_procedure=p["sample_procedure"] or "",
        verifier_channel=p["verifier_channel"] or "",
        sampled=bool(p["sampled"]),
        native_code=p["native_code"], series_url=p["series_url"],
        licence=source_text(p["licence"], lang), licence_url=p["licence_url"],
        attribution=attribution_text(lang, p["attribution"], title=title,
                                     period_text=period_text,
                                     native_code=p["native_code"]))


ChartModel = TypeVar("ChartModel", LineChartModel, ComparisonModel)


@dataclass(frozen=True)
class PreparedChart(Generic[ChartModel]):
    """One prepared chart: the SVG model, its optional browser payload and its control copy.

    The same object feeds the built-in detail pages and a CMS chart block, so the fallback and
    the interactive canvas can never come from two different preparations.
    """

    chart: ChartModel | None
    chart_payload: dict | None
    chart_range_label: str
    chart_hint: str


def prepare_line_chart(points, *, frequency: str, title: str, unit: str = "",
                       display_unit: str | None = None, badge: str = "",
                       lang: str = "pt") -> PreparedChart[LineChartModel]:
    """Prepare a single-series line from stored tokens (`points`: period/value_text)."""
    chart = chart_model.line_model(list(points), frequency=frequency, title=title, unit=unit,
                                   display_unit=display_unit)
    return PreparedChart(
        chart=chart,
        chart_payload=interactive.build_payload(chart, badge=badge) if chart is not None else None,
        chart_range_label=chart_ui(lang, "range"), chart_hint=chart_ui(lang, "hint"))


def prepare_comparison_chart(points, *, frequency: str, title: str,
                             labels: tuple[str, str], unit_a: str, unit_b: str,
                             dual: bool, badge: str = "",
                             lang: str = "pt") -> PreparedChart[ComparisonModel]:
    """Prepare a two-series chart from already aligned points (`a`/`b` tokens)."""
    chart = chart_model.comparison_model(list(points), frequency=frequency, title=title,
                                         labels=labels, unit_a=unit_a, unit_b=unit_b,
                                         dual=dual)
    return PreparedChart(
        chart=chart,
        chart_payload=interactive.build_payload(chart, badge=badge) if chart is not None else None,
        chart_range_label=chart_ui(lang, "range"), chart_hint=chart_ui(lang, "hint"))


def prepare_group_chart(points, *, frequency: str, title: str, labels: tuple[str, ...],
                        unit: str = "", units: tuple[str, ...] | None = None,
                        axes: tuple[int, ...] | None = None, badge: str = "",
                        lang: str = "pt") -> PreparedChart[ComparisonModel]:
    """Prepare three to six series from already aligned points (`values` tokens).

    `units` and `axes` carry the explicit per-series units and 0/1 axis membership; omitting
    them keeps the existing same-unit, single-axis preparation. This is the same preparation
    boundary as the pair wrapper: one model feeds the SVG, the interactive payload and the page
    table, so geometry and exact reader strings cannot diverge.
    """
    chart = chart_model.group_model(list(points), frequency=frequency, title=title,
                                    labels=labels, unit=unit, units=units, axes=axes)
    return PreparedChart(
        chart=chart,
        chart_payload=interactive.build_payload(chart, badge=badge) if chart is not None else None,
        chart_range_label=chart_ui(lang, "range"), chart_hint=chart_ui(lang, "hint"))


def _revision_version(v: dict, lang: str) -> VersionView:
    prepared = prepare_value(v["value_text"])
    return VersionView(value_display=prepared.display, raw_value=prepared.token,
                       exact_value=prepared.exact,
                       status_text=flag_text(lang, v["status_flag"]) if v["status_flag"] else "",
                       fetched_text=format_datetime(v["fetched_at"]), served=v["served"])


def _cross_check(c: dict, frequency: str, lang: str, family: str) -> CrossCheck:
    prepared = prepare_value(c["latest_value_text"])
    return CrossCheck(id=c["id"], source_title=source_title(lang, c["source"]),
                      attribution=source_text(c["attribution"], lang),
                      value_display=prepared.display, raw_value=prepared.token,
                      exact_value=prepared.exact,
                      period_text=format_period(c["latest_period"], frequency),
                      fetched_text=format_datetime(c["latest_fetched_at"]),
                      status_text=flag_text(lang, c["latest_status_flag"])
                      if c["latest_status_flag"] else "",
                      unit_text=series_unit_text(lang, c["unit"], family))


def series_page(db: Db, series_id: str, *, window: str = "max", day: str | None = None,
                lang: str = "pt") -> SeriesDetail | None:
    row = db.public_series(series_id)
    if row is None or row["role"] != "primary":
        return None
    if row["latest_period"] is None:
        return None
    frequency = row["frequency"]
    is_15m = frequency == "PT15M"
    days: tuple[str, ...] = ()
    chosen_day = None
    if is_15m:
        counts = _day_counts(db, series_id)
        if not counts:
            return None
        days = tuple(d for d, _ in counts)
        # The newest day is usually partial; open on the newest day that can draw a line.
        if day is not None:
            if day not in days:
                # An explicitly requested day that the cached metadata lacks gets ONE fresh
                # metadata read on the same handle. If it still does not exist, the reader gets
                # a 404 rather than a different day silently substituted under the same URL.
                counts = db.public_day_counts(series_id)
                days = tuple(d for d, _ in counts)
                if not days or day not in days:
                    return None
            chosen_day = day
        else:
            chosen_day = next((d for d, n in counts if n > 1), days[0])
        # Only the chosen day is read: a 15-minute series holds tens of thousands of rows.
        shown = db.public_values_between(series_id, chosen_day, f"{chosen_day}T99")
        total_periods = len(shown)
        table_rows = list(reversed(shown))[:96]
        table_note = (f"{format_count(total_periods)} intervalos neste dia."
                      if total_periods else "Sem intervalos neste dia.")
    else:
        start = window_start(row["latest_period"], frequency, window)
        shown = (db.public_values_between(series_id, start) if start
                 else db.public_series_values(series_id))
        total_periods = len(shown)
        table_rows = list(reversed(shown))[:TABLE_CAP]
        table_note = (f"A mostrar os {len(table_rows)} períodos mais recentes de "
                      f"{format_count(len(shown))}." if len(shown) > len(table_rows)
                      else f"{format_count(len(shown))} períodos.")
    provenance = db.public_provenance(series_id)
    confirmation = db.public_latest_confirmation(series_id) if provenance else None
    revised, unchanged = db.public_revisions(series_id)
    revisions = []
    for r in revised[:REVISION_CAP]:
        revisions.append(RevisionView(
            period=r["period"], period_text=format_period(r["period"], frequency),
            versions=tuple(_revision_version(v, lang) for v in r["versions"])))
    derived = []
    for d in db.public_derived_for_base(series_id):
        derived.append(DerivedLink(
            key=d["key"], title=derived_title(lang, d["key"]),
            unit_text=derived_unit_text(lang, d["unit"], row["family"]),
            latest_value_text=d["latest_value_text"],
            latest_value_display=format_value(d["latest_value_text"])
            if d["latest_value_text"] is not None else None,
            latest_period_text=format_period(d["latest_period"], frequency)
            if d["latest_period"] is not None else None,
            caveats=tuple(caveat_text(lang, c) for c in d["caveats"])))
    cross = tuple(_cross_check(c, frequency, lang, row["family"])
                  for c in db.public_cross_checks(series_id))
    latest = _value_view({"period": row["latest_period"], "value_text": row["latest_value_text"],
                          "status_flag": row["latest_status_flag"],
                          "fetched_at": row["latest_fetched_at"]}, frequency, lang)
    chart_points = tuple({"period": v["period"], "value_text": v["value_text"]} for v in shown)
    title = _title(row, lang)
    series = SeriesView(
        id=row["id"], title=title, family_title=family_title(lang, row["family"]),
        geography=row["geography"], geography_text=geography_name(lang, row["geography"]),
        theme=row["theme"], theme_text=theme_text(lang, row["theme"]), frequency=frequency,
        frequency_text=frequency_text(lang, frequency), unit=row["unit"],
        unit_text=series_unit_text(lang, row["unit"], row["family"]),
        seasonal_text=seasonal_text(lang, row["seasonal_adjustment"])
        if row["seasonal_adjustment"] else "",
        base_year=row["base_year"], source=row["source"],
        source_title=source_title(lang, row["source"]),
        attribution=attribution_text(lang, row["attribution"], title=title,
                                     period_text=latest.period_text,
                                     native_code=row["native_code"]),
        licence=source_text(row["licence"], lang), licence_url=row["licence_url"],
        native_code=row["native_code"], series_url=row["url"], latest=latest)
    prepared = prepare_line_chart(chart_points, frequency=frequency, title=series.title,
                                  unit=series.unit_text)
    return SeriesDetail(
        series=series,
        values=tuple(_value_view(v, frequency, lang) for v in table_rows),
        chart_points=chart_points,
        chart=prepared.chart,
        chart_payload=prepared.chart_payload,
        chart_range_label=prepared.chart_range_label, chart_hint=prepared.chart_hint,
        provenance=provenance_view(provenance, frequency, lang,
                                   confirmed_at=confirmation.at if confirmation else None,
                                   confirmed_shortcut=confirmation.shortcut
                                   if confirmation else False) if provenance else None,
        revisions=tuple(revisions), revised_periods=len(revised), unchanged_periods=unchanged,
        derived=tuple(derived), cross_checks=cross,
        window=window if window in ("10", "25") else "max",
        windows=(("10", "10 anos"), ("25", "25 anos"), ("max", "Todo o histórico")),
        is_15m=is_15m, days=days, day=chosen_day, total_periods=total_periods,
        table_note=table_note)


@dataclass(frozen=True)
class InputView:
    series_id: str
    title: str
    period_text: str
    value_display: str
    raw_value: str = ""
    exact_value: str = ""


@dataclass(frozen=True)
class DerivedDetail:
    key: str
    title: str
    frequency: str
    formula_text: str
    unit_text: str
    caveats: tuple[str, ...]
    latest: ValueView
    values: tuple[ValueView, ...]
    chart_points: tuple[dict, ...]
    chart: LineChartModel | None
    chart_payload: dict | None
    chart_range_label: str
    chart_hint: str
    base_id: str
    base_title: str
    inputs: tuple[InputView, ...]
    computed_text: str
    licence: str
    licence_url: str
    attribution: str
    served_count: int


def _plain_value_view(period: str, token: str, frequency: str) -> ValueView:
    """A calculated value has no publisher status or receipt of its own."""
    prepared = prepare_value(token)
    return ValueView(period=period, period_text=format_period(period, frequency),
                     value_text=prepared.token, value_display=prepared.display,
                     status=None, status_text="", fetched_at="", fetched_text="",
                     value_exact=prepared.exact)


def derived_page(db: Db, key: str, lang: str = "pt") -> DerivedDetail | None:
    d = db.public_derived(key)
    if d is None or d["latest_period"] is None:
        return None
    frequency = "M"
    base = db.public_series(d["base_series_id"])
    if base is not None:
        frequency = base["frequency"]
    _, rows = db.served_derived_rows(key, 1)
    newest = rows[0] if rows else None
    values = db.public_derived_values(key)
    base_family = family_of(d["base_indicator_key"])
    base_title = series_title(lang, base_family, d["base_geography"])
    inputs = ()
    if newest is not None:
        observed = db.observations_by_ids([i["observation_id"] for i in newest["inputs"]])
        input_views = []
        for i in newest["inputs"]:
            observed_row = observed.get(i["observation_id"])
            prepared = (prepare_value(observed_row["value_text"])
                        if observed_row is not None else None)
            input_views.append(InputView(
                series_id=i["series_id"], title=base_title,
                period_text=format_period(i["period"], frequency),
                value_display=prepared.display if prepared else "",
                raw_value=prepared.token if prepared else "",
                exact_value=prepared.exact if prepared else ""))
        inputs = tuple(input_views)
    title = derived_title(lang, key)
    source_inputs = newest["inputs"] if newest else []
    source_period = (_period_span([i["period"] for i in source_inputs], frequency)
                     if newest else "")
    source = base["attribution"] if base is not None else (newest["attribution"] if newest else "")
    source_code = base["native_code"] if base is not None else None
    chart_points = tuple({"period": v["period"], "value_text": v["value_text"]} for v in values)
    prepared = prepare_line_chart(chart_points, frequency=frequency, title=title,
                                  display_unit=derived_unit_text(lang, d["unit"], base_family),
                                  badge=chart_ui(lang, "calculated"))
    return DerivedDetail(
        key=key, title=title, frequency=frequency,
        formula_text=describe_formula(lang, d["formula"], d["params"], base_title),
        unit_text=derived_unit_text(lang, d["unit"], base_family),
        caveats=tuple(caveat_text(lang, c) for c in d["caveats"]),
        latest=_plain_value_view(d["latest_period"], d["latest_value_text"], frequency),
        values=tuple(_plain_value_view(v["period"], v["value_text"], frequency)
                     for v in reversed(values)),
        chart_points=chart_points,
        chart=prepared.chart,
        chart_payload=prepared.chart_payload,
        chart_range_label=prepared.chart_range_label, chart_hint=prepared.chart_hint,
        base_id=d["base_series_id"],
        base_title=series_title(lang, base_family, d["base_geography"]),
        inputs=inputs,
        computed_text=format_datetime(newest["computed_at"]) if newest else "",
        licence=source_text(newest["licence"], lang) if newest else "",
        licence_url=newest["licence_url"] if newest else "",
        attribution=calculated_attribution(lang, source, title=base_title,
                                           period_text=source_period,
                                           native_code=source_code) if newest else "",
        served_count=d["served_count"])


@dataclass(frozen=True)
class Card:
    series_id: str
    href: str
    label: str
    title: str
    value_display: str
    unit_text: str
    period_text: str
    source_title: str
    fetched_text: str
    status_text: str
    derived_title: str | None
    derived_label: str | None
    derived_value_display: str | None
    derived_unit_text: str | None
    derived_period_text: str | None
    spark_points: tuple[dict, ...]
    value_scale_text: str | None = None


@dataclass(frozen=True)
class ThemeCard:
    code: str
    title: str
    blurb: str
    count: int
    href: str


@dataclass(frozen=True)
class HomePage:
    series_count: int
    source_count: int
    last_update_text: str
    last_update_iso: str
    freshness_text: str
    cards: tuple[Card, ...]
    themes: tuple[ThemeCard, ...]
    sources: tuple[str, ...]
    section_title: str
    note: str
    composed: bool  # True when the page has a published composition (cards may be zero)


def _derived_fact_title(lang: str, key: str | None, d: dict | None) -> str | None:
    """A derived companion must be nameable in this language: title and unit both resolve."""
    if not key or d is None:
        return None
    try:
        unit_text(lang, d["unit"])
        return derived_title(lang, key)
    except MissingText:
        return None


def slot_facts(db: Db, pairs: list[tuple[str, str | None]],
               lang: str = "pt") -> tuple[list[SlotFacts | None], dict[str, dict]]:
    """Resolve the facts the one eligibility rule needs for ordered (series, derived) slots.

    Returns one fact object per requested slot (None for an unknown series) plus the raw
    registry rows by series id. No SQL: `series_facts`/`derived_facts` are one indexed lookup
    per id, which is what both the publish refusal and the render-time drop need.
    """
    del lang  # both catalogues are resolved because the rule is asked per render language
    ids = list(dict.fromkeys(series_id for series_id, _ in pairs))
    raw = db.series_facts(ids)
    keys = list(dict.fromkeys(key for _, key in pairs if key))
    derived = db.derived_facts(keys)
    out: list[SlotFacts | None] = []
    for series_id, key in pairs:
        row = raw.get(series_id)
        if row is None:
            out.append(None)
            continue
        d = derived.get(key) if key else None
        titles: dict[str, str | None] = {}
        derived_titles: dict[str, str | None] = {}
        for language in ("pt", "en"):
            try:
                titles[language] = series_title(language, family_of(row["indicator_key"]),
                                                row["geography"])
            except MissingText:
                titles[language] = None
            derived_titles[language] = _derived_fact_title(language, key, d)
        out.append(SlotFacts(
            series_id=series_id, active=bool(row["active"]), role=row["role"],
            redistribution_ok=bool(row["redistribution_ok"]),
            has_served=bool(row["has_served"]), titles=titles, derived_key=key,
            derived_active=bool(d and d["active"]),
            derived_base_series_id=d["base_series_id"] if d else None,
            derived_titles=derived_titles))
    return out, raw


def page_composition(db: Db, slug: str, lang: str = "pt") -> tuple[tuple[dict, str | None], ...] | None:
    """The published composition of `slug` as (catalogue-shaped row, derived key) pairs.

    Applies the SAME rule the backoffice enforces at publish time (`ingest.editorial_rules`),
    so a series that stopped qualifying costs one card, never the page: it is dropped here with
    one WARNING naming the slug, the series and the reason, and the rest render.

    Returns None when the page has no published composition (the caller renders the list in
    code) and a tuple - possibly EMPTY - when it has one. The distinction matters: a composition
    whose every slot stopped qualifying must render no cards, never twelve series nobody
    published. That is the case a revoked licence produces, and it is why this is not `if not
    slots: return ()`.
    """
    slots = db.editorial_slots(slug, "published")
    if not slots:
        return None  # no composition: the page renders the list in code
    facts, rows = slot_facts(db, [(s["series_id"], s["derived_key"]) for s in slots], lang)
    problems = dict(page_problems(facts, lang=lang))
    out = []
    for position, slot in enumerate(slots):
        if position in problems:
            log.warning("editorial slot dropped slug=%s series=%s reason=%s",
                        slug, slot["series_id"], problems[position])
            continue
        row = dict(rows[slot["series_id"]])
        row["family"] = family_of(row["indicator_key"])
        out.append((row, slot["derived_key"]))
    return tuple(out)


def _card(db: Db, row: dict, value: dict, label: str, derived_key: str | None,
          lang: str) -> Card:
    """One home card. The only place a card is built, so the backoffice preview and the public
    page cannot render different values for the same slot."""
    badge = db.public_derived(derived_key) if derived_key else None
    spark = db.public_recent_values(row["id"], 24)
    prepared = prepare_value(value["value_text"])
    source_exponent = unit_scale_exponent(row["unit"])
    scaled = (scaled_card_value(prepared, source_exponent=source_exponent)
              if source_exponent is not None else None)
    scale_text = None
    value_display = prepared.display
    if scaled is not None:
        scale_text = card_scale_label(lang, row["unit"], row["family"], scaled.exponent,
                                      singular=scaled.value.number == 1)
        if scale_text is not None:
            value_display = scaled.value.display
    return Card(
        series_id=row["id"], href=f"/series/{row['id']}", label=label, title=_title(row, lang),
        value_display=value_display,
        unit_text=series_unit_text(lang, row["unit"], row["family"]),
        period_text=format_period(value["period"], row["frequency"]),
        source_title=source_title(lang, row["source"]),
        fetched_text=format_date(value["fetched_at"]),
        status_text=flag_text(lang, value["status_flag"]) if value["status_flag"] else "",
        derived_title=derived_title(lang, derived_key)
        if badge and badge["latest_value_text"] is not None else None,
        derived_label=("Variação homóloga" if badge["formula"].startswith("yoy")
                       else "Face ao período anterior")
        if badge and badge["latest_value_text"] is not None else None,
        derived_value_display=format_value(badge["latest_value_text"])
        if badge and badge["latest_value_text"] is not None else None,
        derived_unit_text=derived_unit_text(lang, badge["unit"], row["family"])
        if badge and badge["latest_value_text"] is not None else None,
        derived_period_text=format_period(badge["latest_period"], row["frequency"])
        if badge and badge["latest_period"] is not None else None,
        spark_points=tuple({"period": p["period"], "value_text": p["value_text"]}
                           for p in spark),
        value_scale_text=scale_text)


def prepare_card(db: Db, series_id: str, derived_key: str | None = None, *,
                 label: str | None = None, lang: str = "pt",
                 titles_taken: set[str] | None = None) -> tuple[Card | None, str | None]:
    """One eligible card, or (None, the machine reason it may not render).

    The card markup itself still comes from `_card`, the one builder the home uses. This
    wrapper re-applies the shared slot rule at READ time, so a revoked licence, a deactivated
    series, a missing title or a derived companion whose base changed drops the card instead
    of publishing a number the rule forbids. `titles_taken` carries the page-order duplicate
    rule used by an authored page.
    """
    facts, raw = slot_facts(db, [(series_id, derived_key)], lang)
    problem = slot_problem(facts[0], titles_taken=set(titles_taken or ()), lang=lang)
    if problem is not None:
        return None, problem
    row = dict(raw[series_id])
    row["family"] = family_of(row["indicator_key"])
    latest = db.public_latest_values([series_id])
    value = latest.get(series_id)
    if value is None:
        return None, "no_served_value"
    return _card(db, row, value, label or _title(row, lang), derived_key, lang), None


def cards_for(db: Db, wanted: list[tuple[str, str, str | None]],
              lang: str = "pt", *,
              rows_by_id: dict[str, dict] | None = None) -> tuple[Card, ...]:
    """The cards for an ordered (series id, label, derived key) list, skipping any series the
    catalogue does not serve. Used by the home and by the backoffice's publish preview.

    `rows_by_id` lets a caller that already holds fresh registry rows (the composition read,
    which goes through `series_facts`) hand them over instead of looking them up in the 30 s
    catalogue cache. Without it a series that just became eligible would be dropped by
    `cards_for` for up to 30 s after its publish: `page_composition` would keep the slot and
    the card list would silently lose it."""
    by_id = rows_by_id if rows_by_id is not None else {r["id"]: r for r in catalogue(db)}
    ids = [sid for sid, _, _ in wanted if sid in by_id]
    latest = db.public_latest_values(ids)
    out = []
    for sid, label, derived_key in wanted:
        row = by_id.get(sid)
        if row is None or sid not in latest:
            continue
        out.append(_card(db, row, latest[sid], label, derived_key, lang))
    return tuple(out)


def home(db: Db, lang: str = "pt") -> HomePage:
    rows = catalogue(db)
    counts = db.public_counts()
    composed = page_composition(db, "inicio", lang)
    if composed is not None:
        by_id = {row["id"]: row for row, _ in composed}
        wanted = [(row["id"], _title(row, lang), key) for row, key in composed]
        cards = cards_for(db, wanted, lang, rows_by_id=by_id)
    else:
        by_id = {r["id"]: r for r in rows}
        wanted = [(c["series"], c["label"], c["derived"]) for c in pt.CURATED_HOME]
        cards = cards_for(db, wanted, lang)
    themes = tuple(ThemeCard(code=code, title=theme_text(lang, code),
                             blurb=theme_blurb(lang, code),
                             count=sum(1 for r in rows if r["theme"] == code),
                             href=f"/temas/{code}") for code in THEME_ORDER)
    published = tuple(source_title(lang, s["name"]) for s in db.public_sources()
                      if s["redistribution_ok"] and s["series"])
    # Built from the same rows the cards were built from: a composed slot is not in the
    # cached catalogue, and looking it up there raised KeyError inside the read.
    all_pt = all(by_id[c.series_id]["geography"] in PT_GEOS for c in cards)
    text = page_text(lang, "inicio")
    last_update = format_datetime(counts["last_fetched_at"])
    return HomePage(series_count=counts["series"], source_count=counts["sources"],
                    last_update_text=last_update,
                    last_update_iso=counts["last_fetched_at"] or "",
                    freshness_text=collection_freshness_text(lang, last_update),
                    cards=cards, themes=themes, sources=published,
                    section_title=text["section_title"],
                    note=text["note_all_pt"] if all_pt else text["note_mixed"],
                    composed=composed is not None)


@dataclass(frozen=True)
class Row:
    id: str
    href: str
    title: str
    family_title: str
    geography_text: str
    frequency_text: str
    unit_text: str
    source_title: str
    value_display: str
    period_text: str
    status_text: str
    fetched_text: str
    coverage_text: str = ""
    definition_text: str = ""
    family_key: str = ""


@dataclass(frozen=True)
class Group:
    title: str
    rows: tuple[Row, ...]


@dataclass(frozen=True)
class ThemePage:
    code: str
    title: str
    blurb: str
    groups: tuple[Group, ...]
    total: int
    page: int
    pages: int
    group: str
    source: str
    frequency: str
    sources: tuple[tuple[str, str], ...]
    frequencies: tuple[tuple[str, str], ...]
    groups_filter: tuple[tuple[str, str], ...] = GROUPS
    filters_active: bool = False
    clear_path: str = ""
    prev_path: str | None = None
    next_path: str | None = None


@dataclass(frozen=True)
class SelectedReference:
    """One server-submitted selection reference and its resolved reader label.

    Unavailable references keep a generic label: an unknown, withdrawn or withheld id must
    not reveal a stored protected title or expose the id as reader text. The id remains in the
    form value so the native remove control can name what it removes.
    """

    id: str
    title: str
    available: bool


@dataclass(frozen=True)
class SearchPage:
    """The complete served catalogue as the reader can browse and filter it.

    `total` is the real number of catalogue rows that match before pagination, never
    the number of rows prepared for this page. Choices are derived from the whole
    catalogue and kept even when a filter is active, so a reader can widen the search
    again without losing the context that produced an empty page.

    `selection` is the server's last submitted ordered reference list, resolved against the
    same fresh catalogue snapshot as the results. `hidden_refs` are selected references not
    rendered as a checkbox on this page; the form carries them as hidden `s` values. Their
    count is never a live DOM count and never truncated at twelve here.
    """

    query: str
    notice: str
    rows: tuple[Row, ...]
    total: int
    page: int
    pages: int
    per_page: int
    theme: str
    group: str
    source: str
    frequency: str
    theme_options: tuple[tuple[str, str], ...]
    group_options: tuple[tuple[str, str], ...]
    source_options: tuple[tuple[str, str], ...]
    frequency_options: tuple[tuple[str, str], ...]
    filters_active: bool
    clear_path: str
    prev_path: str | None
    next_path: str | None
    rows_missing: int
    selection: tuple[SelectedReference, ...]
    selected_ids: tuple[str, ...]
    hidden_refs: tuple[str, ...]
    selection_count: int
    selection_can_open: bool
    selection_duplicate_notice: str
    selection_limit_notice: str
    selection_chart_notice: str
    family: str = ""
    geography: str = ""
    family_options: tuple[tuple[str, str], ...] = ()
    geography_options: tuple[tuple[str, str], ...] = ()


def _dimensions(row: dict, lang: str) -> str:
    parts = []
    if row.get("seasonal_adjustment"):
        parts.append(seasonal_text(lang, row["seasonal_adjustment"]))
    if row.get("base_year"):
        parts.append("base " + str(row["base_year"]))
    if row.get("multiplier") is not None:
        parts.append("multiplicador " + str(row["multiplier"]))
    return " · ".join(parts)


def _row(row: dict, value: dict, lang: str) -> Row:
    return Row(definition_text=_dimensions(row, lang), id=row["id"], href=f"/series/{row['id']}", title=_title(row, lang),
               family_title=family_title(lang, row["family"]),
               family_key=discovery.family_key(row),
               geography_text=geography_name(lang, row["geography"]),
               frequency_text=frequency_text(lang, row["frequency"]),
               unit_text=series_unit_text(lang, row["unit"], row["family"]),
               source_title=source_title(lang, row["source"]),
               value_display=format_value(value["value_text"]),
               period_text=format_period(value["period"], row["frequency"]),
               status_text=flag_text(lang, value["status_flag"])
               if value["status_flag"] else "",
               fetched_text=format_date(value["fetched_at"]))


def _served_rows(db: Db, rows: list[dict], lang: str) -> tuple[Row, ...]:
    """Prepare the reader-facing row for each catalogue row that still has a served value.

    One latest-value read for the visible rows: a series whose value disappeared between the
    catalogue read and this read is skipped, never rendered with a blank value. Search and
    the theme list share this boundary so their rows always carry the same fields.
    """
    latest = db.public_latest_values([r["id"] for r in rows])
    return tuple(_row(r, latest[r["id"]], lang) for r in rows if r["id"] in latest)


def _with_coverage(db: Db, rows: tuple[Row, ...],
                   chunk: list[dict]) -> tuple[Row, ...]:
    """Fill each visible row's served first-to-newest range from one boundary read.

    Search and the theme catalogue share this boundary, so a reader sees the same true
    coverage on either surface instead of a count-only or missing label.
    """
    frequencies = {r["id"]: r["frequency"] for r in chunk}
    return tuple(replace(row, coverage_text=" a ".join(
        format_period(period, frequencies[row.id])
        for period in db.public_served_bounds(row.id) if period)) for row in rows)


def _grouped_rows(rows: tuple[Row, ...]) -> tuple[Group, ...]:
    """Group prepared rows by family key, keeping the order each family first appears in.

    Two distinct families can share a translated title (a different source, frequency or
    statistical dimension). They stay separate groups, and only those repeated headings gain
    the distinguishing source, frequency and dimensions, mirroring the catalogue's family
    choices.
    """
    grouped: dict[str, list[Row]] = {}
    for row in rows:
        grouped.setdefault(row.family_key or row.family_title, []).append(row)
    repeated = Counter(group[0].family_title for group in grouped.values())
    groups = []
    for group in grouped.values():
        first = group[0]
        title = first.family_title
        if repeated[title] > 1:
            title = " · ".join(
                part for part in (title, first.source_title, first.frequency_text,
                                  first.unit_text, first.definition_text) if part)
        groups.append(Group(title=title, rows=tuple(group)))
    return tuple(groups)


def _filtered_catalogue(rows: list[dict], *, theme: str = "", group: str = "",
                        source: str = "", frequency: str = "") -> list[dict]:
    """Apply the catalogue's theme, geography, source and frequency filters."""
    return [r for r in rows
            if (not theme or r["theme"] == theme)
            and (not group or _geo_group(r["geography"]) == group)
            and (not source or r["source"] == source)
            and (not frequency or r["frequency"] == frequency)]


def _ordered_catalogue(rows: list[dict], lang: str) -> list[dict]:
    """Order catalogue rows by reader-facing family, geography and identifier."""
    return sorted(rows, key=lambda r: (discovery.sort_key(family_title(lang, r["family"])),
                                       discovery.sort_key(geography_name(lang, r["geography"])),
                                       r["id"]))


def _page_slice(rows: list[dict], page: int,
                size: int = PAGE_SIZE) -> tuple[list[dict], int, int]:
    """Clamp a requested page to the list and return its chunk plus page and page count."""
    pages = max(1, (len(rows) + size - 1) // size)
    page = min(max(1, page), pages)
    return rows[(page - 1) * size: page * size], page, pages


def _page_path(path: str, params: list[tuple[str, str]], page: int) -> str:
    """A relative address carrying every non-empty state value plus a non-first page."""
    pairs = [(name, value) for name, value in params if value]
    if page > 1:
        pairs.append(("pagina", str(page)))
    encoded = urlencode(pairs)
    return f"{path}?{encoded}" if encoded else path


def theme(db: Db, code: str, *, group: str = "", source: str = "", frequency: str = "",
          page: int = 1, lang: str = "pt") -> ThemePage | None:
    if code not in THEME_ORDER:
        return None
    rows = [r for r in catalogue(db, fresh=True) if r["theme"] == code]
    sources = sorted({r["source"] for r in rows})
    frequencies = sorted({r["frequency"] for r in rows})
    filtered = _filtered_catalogue(rows, group=group, source=source, frequency=frequency)
    ordered = _ordered_catalogue(filtered, lang)
    chunk, page, pages = _page_slice(ordered, page)
    prepared = _served_rows(db, chunk, lang)
    prepared = _with_coverage(db, prepared, chunk)
    params = [("grupo", group), ("fonte", source), ("frequencia", frequency)]
    path = f"/temas/{code}"
    return ThemePage(
        code=code, title=theme_text(lang, code), blurb=theme_blurb(lang, code),
        groups=_grouped_rows(prepared),
        total=len(ordered), page=page, pages=pages, group=group, source=source,
        frequency=frequency,
        sources=tuple((s, source_title(lang, s)) for s in sources),
        frequencies=tuple((f, frequency_text(lang, f)) for f in frequencies),
        filters_active=any((group, source, frequency)),
        clear_path=path,
        prev_path=_page_path(path, params, page - 1) if page > 1 else None,
        next_path=_page_path(path, params, page + 1) if page < pages else None)


def _norm(text: str) -> str:
    return discovery.normalize(text)


def _search_haystack(row: dict, lang: str) -> str:
    return " ".join((_title(row, lang), geography_name(lang, row["geography"]),
                     source_title(lang, row["source"]), row["id"], row["indicator_key"],
                     search_aliases(lang, row["family"])))


def _catalogue_haystack(row: dict, lang: str) -> str:
    """The complete catalogue's haystack adds the resolved theme title, never its blurb.

    `Energia` helps a reader reach every eligible energy series, while blurb words such as
    `produção` and `preços` would silently turn one theme into a broad, misleading match. The
    bounded notebook phrase search keeps `_search_haystack` unchanged.
    """
    try:
        theme = theme_text(lang, row["theme"])
    except MissingText:
        theme = ""
    return f"{_search_haystack(row, lang)} {theme}"


def _search_terms(query: str) -> tuple[str, ...]:
    """The normalised terms of one reader query; an empty query has no terms."""
    return discovery.terms(query)


def _matches_all(row: dict, terms: tuple[str, ...], lang: str, *,
                 catalogue: bool = False) -> bool:
    """Every term must occur in the same row. Token matching is conjunctive.

    `catalogue=True` selects the discovery haystack; the default keeps the notebook's existing
    phrase contract byte-identical.
    """
    haystack = _catalogue_haystack(row, lang) if catalogue else _search_haystack(row, lang)
    haystack = discovery.search_text(haystack)
    return all(term in haystack for term in terms)


def parse_search_query(value: str) -> str | None:
    """The stripped term, or None when the address carries too much or control bytes."""
    if not isinstance(value, str):
        return None
    if len(value) > SEARCH_MAX_QUERY or _CONTROL.search(value):
        return None
    return value.strip()


def parse_page_number(value: str | int | None) -> int:
    """A safe page number before any `int` conversion of untrusted address text."""
    if isinstance(value, int) and not isinstance(value, bool):
        return max(1, value)
    text = "" if value is None else str(value).strip()
    if not text or len(text) > SEARCH_MAX_PAGE_DIGITS or not text.isdecimal():
        return 1
    return max(1, int(text))


def search(db: Db, query: str, lang: str = "pt") -> tuple[Row, ...]:
    """Keep the notebook's original phrase matching, order and 100-row cap.

    Token matching and full pagination belong to `search_page`; the notebook's
    add/remove workflow continues to consume this existing bounded contract.
    """
    needle = " ".join(discovery.terms(query))
    if not needle:
        return ()
    matched = []
    for r in catalogue(db):
        if needle in discovery.search_text(_search_haystack(r, lang)):
            matched.append(r)
            if len(matched) >= SEARCH_CAP:
                break
    return _served_rows(db, matched, lang)


def _selected_references(rows: list[dict], selection: Sequence[str],
                         lang: str) -> tuple[SelectedReference, ...]:
    """Resolve the submitted references from the fresh catalogue rows already in hand.

    No history read and no second catalogue lookup: a reference either carries a public label
    from this snapshot or gets the generic unavailable label. A missing catalogue title is
    treated as unavailable for the tray instead of echoing a stored protected value.
    """
    by_id = {row["id"]: row for row in rows}
    out: list[SelectedReference] = []
    for series_id in selection:
        row = by_id.get(series_id)
        if row is None:
            out.append(SelectedReference(series_id, "Referência indisponível", False))
            continue
        try:
            title = _title(row, lang)
        except MissingText:
            out.append(SelectedReference(series_id, "Referência indisponível", False))
            continue
        out.append(SelectedReference(series_id, title, True))
    return tuple(out)


def _selection_notices(selection: Sequence[str], duplicate_count: int) -> tuple[str, str, str]:
    """The three server-count messages: duplicates, the twelve limit and the six-plot note."""
    count = len(selection)
    if duplicate_count == 1:
        duplicates = ("Foi ignorada 1 referência repetida; cada série conta uma vez.")
    elif duplicate_count > 1:
        duplicates = (f"Foram ignoradas {format_count(duplicate_count)} referências repetidas; "
                      "cada série conta uma vez.")
    else:
        duplicates = ""
    if count > MAX_SLOTS:
        excess = count - MAX_SLOTS
        noun = "referência" if excess == 1 else "referências"
        limit = (f"A seleção tem {format_count(count)} referências; o caderno aceita "
                 f"{format_count(MAX_SLOTS)}. Remova {format_count(excess)} {noun} para abrir "
                 "o caderno.")
    else:
        limit = ""
    if MAX_SLOTS >= count > chart_model.GROUP_MAX_SERIES:
        chart_note = (f"A seleção tem {format_count(count)} referências; o caderno pode mostrar "
                      f"até {format_count(count)} cartões. Escolha até "
                      f"{format_count(chart_model.GROUP_MAX_SERIES)} para o gráfico.")
    else:
        chart_note = ""
    return duplicates, limit, chart_note


def search_page(db: Db, query: str = "", *, theme: str = "", group: str = "",
                source: str = "", frequency: str = "", page: int = 1,
                lang: str = "pt", selection: Sequence[str] = (),
                duplicate_count: int = 0, family: str = "",
                geography: str = "") -> SearchPage:
    """The complete served catalogue for `/pesquisa`, with honest counts and state.

    Choices are taken from the whole catalogue before any filter is applied. Unknown
    filter values therefore produce a truthful, recoverable empty page instead of a
    silently widened result. The query is bounded here, before the catalogue scan, so
    a hostile address costs one notice, not a request error.
    """
    parsed = parse_search_query(query)
    notice = "" if parsed is not None else (
        "O termo de pesquisa é inválido ou demasiado longo. "
        "O termo não foi aplicado. Reveja a pesquisa; os filtros mantêm-se.")
    clean_query = parsed or ""
    rows = catalogue(db, fresh=True)
    theme_options = tuple((code, theme_text(lang, code)) for code in THEME_ORDER
                          if any(r["theme"] == code for r in rows))
    source_options = tuple((name, source_title(lang, name))
                           for name in sorted({r["source"] for r in rows}))
    frequency_options = tuple((code, frequency_text(lang, code))
                              for code in sorted({r["frequency"] for r in rows}))
    terms = _search_terms(clean_query)
    matched = [r for r in rows if not terms or _matches_all(r, terms, lang, catalogue=True)]
    filtered = _filtered_catalogue(matched, theme=theme, group=group, source=source,
                                   frequency=frequency)
    if family:
        filtered = [r for r in filtered if discovery.family_key(r) == family]
    if geography:
        filtered = [r for r in filtered if r["geography"] == geography]
    countries = {r["geography"] for r in rows}
    explicit_country = bool(geography or group or any(
        _norm(geography_name(lang, code)) in " ".join(terms) for code in countries))
    ordered = sorted(filtered, key=lambda r: discovery.rank(
        r, terms, _title(r, lang), geography_name(lang, r["geography"]),
        family_title(lang, r["family"]), prefer_portugal=not explicit_country))
    families: dict[str, tuple[dict, int]] = {}
    for candidate in matched:
        key = discovery.family_key(candidate)
        example, count = families.get(key, (candidate, 0))
        families[key] = (example, count + 1)
    family_options = tuple((key, f"{family_title(lang, row['family'])} · "
        f"{source_title(lang, row['source'])} · {frequency_text(lang, row['frequency'])} · "
        f"{base_unit_text(lang, row['unit'])}"
        f"{' · ' + _dimensions(row, lang) if _dimensions(row, lang) else ''}"
        f" ({count} {'série' if count == 1 else 'séries'})")
        for key, (row, count) in sorted(families.items(), key=lambda item:
            (discovery.sort_key(family_title(lang, item[1][0]["family"])), item[0])))
    geography_options = tuple((code, geography_name(lang, code)) for code in sorted(
        countries, key=lambda code: discovery.sort_key(geography_name(lang, code))))
    chunk, page, pages = _page_slice(ordered, page, SEARCH_PAGE_SIZE)
    prepared = _served_rows(db, chunk, lang)
    prepared = _with_coverage(db, prepared, chunk)
    refs = tuple(selection)
    selected = _selected_references(rows, refs, lang)
    visible_ids = {row.id for row in prepared}
    hidden_refs = tuple(series_id for series_id in refs if series_id not in visible_ids)
    duplicate_notice, limit_notice, chart_notice = _selection_notices(refs, duplicate_count)
    params = ([("q", clean_query)] + [("s", series_id) for series_id in refs]
              + [("tema", theme), ("grupo", group), ("fonte", source),
                 ("frequencia", frequency), ("familia", family), ("pais", geography)])
    return SearchPage(
        query=clean_query, notice=notice, rows=prepared, total=len(ordered),
        page=page, pages=pages, per_page=SEARCH_PAGE_SIZE,
        theme=theme, group=group, source=source, frequency=frequency,
        theme_options=theme_options, group_options=GROUPS,
        source_options=source_options, frequency_options=frequency_options,
        filters_active=any((theme, group, source, frequency, family, geography)),
        family=family, geography=geography, family_options=family_options,
        geography_options=geography_options,
        clear_path=_page_path(
            "/pesquisa", [("q", clean_query)] + [("s", series_id) for series_id in refs], 1),
        prev_path=_page_path("/pesquisa", params, page - 1) if page > 1 else None,
        next_path=_page_path("/pesquisa", params, page + 1) if page < pages else None,
        rows_missing=len(chunk) - len(prepared),
        selection=selected, selected_ids=refs, hidden_refs=hidden_refs,
        selection_count=len(refs), selection_can_open=len(refs) <= MAX_SLOTS,
        selection_duplicate_notice=duplicate_notice,
        selection_limit_notice=limit_notice, selection_chart_notice=chart_notice)


@dataclass(frozen=True)
class SourceView:
    name: str
    title: str
    licence: str
    licence_url: str
    attribution: str
    series: int
    last_fetched_text: str
    published: bool
    note: str


@dataclass(frozen=True)
class SourcesPage:
    published: tuple[SourceView, ...]
    withheld: tuple[SourceView, ...]


def sources_page(db: Db, lang: str = "pt") -> SourcesPage:
    published, withheld = [], []
    for s in db.public_sources():
        view = SourceView(name=s["name"], title=source_title(lang, s["name"]),
                          licence=source_text(s["licence"], lang), licence_url=s["licence_url"],
                          attribution=source_text(s["attribution"], lang), series=s["series"],
                          last_fetched_text=format_datetime(s["last_fetched_at"]),
                          published=s["redistribution_ok"],
                          note=withheld_note(lang, s["name"]) if not s["redistribution_ok"] else "")
        (published if s["redistribution_ok"] else withheld).append(view)
    return SourcesPage(published=tuple(published), withheld=tuple(withheld))


@dataclass(frozen=True)
class CsvExport:
    filename: str
    header: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]
    footer: tuple[str, ...]


def _export_stamp() -> str:
    from datetime import datetime, timezone
    return f"{datetime.now(timezone.utc):%d/%m/%Y, %H:%M} UTC"


def series_csv(db: Db, series_id: str) -> CsvExport | None:
    """The served values of one series exactly as stored, with the licence in the footer."""
    row = db.public_series(series_id)
    if row is None or row["role"] != "primary":
        return None
    values = db.public_series_values(series_id)
    if not values:
        return None
    title = series_title('pt', family_of(row['indicator_key']), row['geography'])
    period_text = _period_span([v["period"] for v in values], row["frequency"])
    return CsvExport(
        filename=f"{series_id}.csv",
        header=("periodo", "valor", "estado", "recolhido_em"),
        rows=tuple((v["period"], v["value_text"],
                    flag_text("pt", v["status_flag"]) if v["status_flag"] else "",
                    v["fetched_at"])
                   for v in values),
        footer=(f"Série: {title}",
                f"Unidade: {base_unit_text('pt', row['unit'])}",
                attribution_text("pt", row["attribution"], title=title,
                                 period_text=period_text, native_code=row["native_code"]),
                f"Licença: {source_text(row['licence'], 'pt')} - {row['licence_url']}",
                f"Exportado a {_export_stamp()}"))


def derived_csv(db: Db, key: str) -> CsvExport | None:
    """The served values of one calculated series, with its formula and inherited licence."""
    d = db.public_derived(key)
    if d is None or d["latest_period"] is None:
        return None
    values = db.public_derived_values(key)
    if not values:
        return None
    _, rows = db.served_derived_rows(key, 1)
    newest = rows[0] if rows else None
    base_title = series_title("pt", family_of(d["base_indicator_key"]), d["base_geography"])
    base = db.public_series(d["base_series_id"])
    source_period = (_period_span([i["period"] for i in newest["inputs"]],
                                  base["frequency"] if base else "M") if newest else "")
    attribution = (calculated_attribution("pt", newest["attribution"], title=base_title,
                                          period_text=source_period,
                                          native_code=base["native_code"] if base else "")
                   if newest else "")
    footer = tuple(line for line in (
        f"Série calculada: {derived_title('pt', key)}",
        f"Base: {base_title}",
        describe_formula("pt", d["formula"], d["params"], base_title),
        attribution,
        f"Licença: {source_text(newest['licence'], 'pt')} - {newest['licence_url']}" if newest else "",
        f"Exportado a {_export_stamp()}") if line)
    return CsvExport(
        filename=f"{key}.csv",
        header=("periodo", "valor", "unidade"),
        rows=tuple((v["period"], v["value_text"], unit_text("pt", d["unit"])) for v in values),
        footer=footer)


# --- two-series comparisons (project 4, extension) -------------------------------------------
# A comparison is a curated pair in `presentation.catalog`, never two ids from a query string.
# The page plots the periods both series publish; what each side loses is counted, never filled in.

@dataclass(frozen=True)
class ComparisonSeries:
    """One side of a pair: who publishes it, in what unit, and its value on the last period the
    two series share (not on that series' own newest period, which the chart may not reach)."""
    id: str
    title: str
    source_title: str
    attribution: str
    unit_text: str
    frequency: str
    frequency_text: str
    latest_display: str
    latest_period_text: str
    licence: str
    provenance: ProvenanceView | None


@dataclass(frozen=True)
class ComparisonPage:
    slug: str
    title: str
    subtitle: str
    mechanism: str
    caption_note: str
    scale: str
    chart_title: str
    chart_points: tuple[dict, ...]
    chart: ComparisonModel | None
    chart_payload: dict | None
    chart_range_label: str
    chart_hint: str
    table_rows: tuple[dict, ...]
    alignment_text: str
    a: ComparisonSeries
    b: ComparisonSeries


@dataclass(frozen=True)
class ComparisonSummary:
    slug: str
    title: str
    mechanism: str
    span_text: str
    common_text: str


@dataclass(frozen=True)
class ComparisonIndex:
    intro: str
    rows: tuple[ComparisonSummary, ...]


def _periods(n: int) -> str:
    return "1 período" if n == 1 else f"{format_count(n)} períodos"


def _common(n: int) -> str:
    return "1 período comum" if n == 1 else f"{format_count(n)} períodos comuns"


def _period_span(periods: list[str], frequency: str) -> str:
    """The reader text for one period or the first-to-last range actually used."""
    if not periods:
        return ""
    first, last = min(periods), max(periods)
    if first == last:
        return format_period(first, frequency)
    return f"{format_period(first, frequency)} a {format_period(last, frequency)}"


def align_periods(a_values: list[dict],
                  b_values: list[dict]) -> tuple[tuple[dict, ...], int, int, int]:
    """The periods both series publish with a numeric value on both sides, oldest first.

    No interpolation, no carry-forward, no resampling. Returns the points, the count of periods
    each side has that the other lacks, and the count of common periods dropped because a
    publisher token was not a number ("n.d.", an empty cell): the chart cannot draw those, and the
    page must not call the last drawn period "the last common period".
    """
    a_map = {v["period"]: v["value_text"] for v in a_values}
    b_map = {v["period"]: v["value_text"] for v in b_values}
    common = sorted(set(a_map) & set(b_map))
    points = tuple({"period": p, "a": a_map[p], "b": b_map[p]}
                   for p in common
                   if decimal_or_none(a_map[p]) is not None
                   and decimal_or_none(b_map[p]) is not None)
    return (points, len(a_map) - len(common), len(b_map) - len(common),
            len(common) - len(points))


def _comparison_side(db: Db, row: dict, token: str, period: str, frequency: str,
                     lang: str) -> ComparisonSeries:
    # The provenance of the value this page shows, not of the series' newest one.
    provenance = db.public_provenance_at(row["id"], period)
    title = _title(row, lang)
    return ComparisonSeries(
        id=row["id"], title=title, source_title=source_title(lang, row["source"]),
        attribution=attribution_text(lang, row["attribution"], title=title,
                                     period_text=format_period(period, frequency),
                                     native_code=row["native_code"]),
        unit_text=base_unit_text(lang, row["unit"]),
        frequency=frequency, frequency_text=frequency_text(lang, frequency),
        latest_display=format_value(token),
        latest_period_text=format_period(period, frequency),
        licence=source_text(row["licence"], lang),
        provenance=provenance_view(provenance, frequency, lang) if provenance else None)


def _published_pair(db: Db, pair: dict[str, str],
                    slug: str = "") -> tuple[dict, dict, tuple[dict, ...], int, int, int] | None:
    """Both series of a pair, or None when the pair cannot be drawn as it was curated.

    A pair whose series lost its licence or its served values disappears whole: half a
    comparison is a claim the reader cannot check.
    """
    a_row = db.public_series(pair["series_a"])
    b_row = db.public_series(pair["series_b"])
    if a_row is None or b_row is None:
        log.warning("comparison %s hidden: a series is not published", slug or pair["series_a"])
        return None
    if a_row["role"] != "primary" or b_row["role"] != "primary":
        return None
    if a_row["latest_period"] is None or b_row["latest_period"] is None:
        log.warning("comparison %s hidden: a series has no served value", slug)
        return None
    if a_row["frequency"] != b_row["frequency"]:
        # Curated pairs are same-frequency. A mismatch is a catalogue fault, not a reader's.
        log.error("comparison %s mixes frequencies %s and %s", slug,
                  a_row["frequency"], b_row["frequency"])
        return None
    points, dropped_a, dropped_b, unparsed = align_periods(db.public_series_values(a_row["id"]),
                                                           db.public_series_values(b_row["id"]))
    if not points:
        log.warning("comparison %s hidden: no common period", slug)
        return None
    return a_row, b_row, points, dropped_a, dropped_b, unparsed


def alignment_text(points: tuple[dict, ...], dropped_a: int, dropped_b: int, unparsed: int,
                   a_title: str, b_title: str, frequency: str) -> str:
    first = format_period(points[0]["period"], frequency)
    last = format_period(points[-1]["period"], frequency)
    parts = [f"{_common(len(points))}, de {first} a {last}."]
    missing = []
    if dropped_a:
        missing.append(f"{_periods(dropped_a)} de {a_title}")
    if dropped_b:
        missing.append(f"{_periods(dropped_b)} de {b_title}")
    if missing:
        parts.append("Ficam de fora " + " e ".join(missing) + ", sem par na outra série.")
    if unparsed:
        parts.append(f"{_common(unparsed)} sem valor numérico na fonte "
                     + ("fica" if unparsed == 1 else "ficam") + " fora do gráfico e da tabela.")
    if not missing and not unparsed:
        parts.append("As duas séries cobrem exactamente os mesmos períodos.")
    return " ".join(parts)


def comparison_page(db: Db, slug: str, *, lang: str = "pt") -> ComparisonPage | None:
    # An unknown slug is a reader's 404; a pair with a missing key raises MissingText and the app
    # answers 503 with a log line, because that is an operator fault on a page that should exist.
    if slug not in comparisons(lang):
        return None
    pair = comparison_pair(lang, slug)
    published = _published_pair(db, pair, slug)
    if published is None:
        return None
    a_row, b_row, points, dropped_a, dropped_b, unparsed = published
    frequency = a_row["frequency"]
    last = points[-1]
    a = _comparison_side(db, a_row, last["a"], last["period"], frequency, lang)
    b = _comparison_side(db, b_row, last["b"], last["period"], frequency, lang)
    # Every plotted period is in the table: the reader can check any point the chart draws.
    rows = tuple(
        {"period_text": format_period(p["period"], frequency),
         "a_display": format_value(p["a"]), "b_display": format_value(p["b"])}
        for p in reversed(points))
    prepared = prepare_comparison_chart(
        points, frequency=frequency, title=pair["title"], labels=(a.title, b.title),
        unit_a=a.unit_text, unit_b=b.unit_text, dual=(pair["scale"] == "dual_axis"))
    return ComparisonPage(
        slug=slug, title=pair["title"], subtitle=pair["subtitle"], mechanism=pair["mechanism"],
        caption_note=pair["caption_note"], scale=pair["scale"], chart_title=pair["title"],
        chart_points=points, chart=prepared.chart,
        chart_payload=prepared.chart_payload,
        chart_range_label=prepared.chart_range_label, chart_hint=prepared.chart_hint,
        table_rows=rows,
        alignment_text=alignment_text(points, dropped_a, dropped_b, unparsed,
                                      a.title, b.title, frequency),
        a=a, b=b)


def comparisons_index(db: Db, *, lang: str = "pt") -> ComparisonIndex:
    rows = []
    for slug in comparisons(lang):
        pair = comparison_pair(lang, slug)
        published = _published_pair(db, pair, slug)
        if published is None:
            continue
        a_row, _b_row, points, _dropped_a, _dropped_b, _unparsed = published
        frequency = a_row["frequency"]
        rows.append(ComparisonSummary(
            slug=slug, title=pair["title"], mechanism=pair["mechanism"],
            span_text=(f"{format_period(points[0]['period'], frequency)} a "
                       f"{format_period(points[-1]['period'], frequency)}"),
            common_text=_common(len(points))))
    return ComparisonIndex(intro=comparison_intro(lang), rows=tuple(rows))
