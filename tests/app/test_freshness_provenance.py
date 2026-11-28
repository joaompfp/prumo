"""R1.3: INE attribution, original collection and latest currency confirmation.

The registry stores INE's acknowledgement template verbatim. Only the presentation completes it
with the actual series, period and native indicator. A later identical re-fetch confirms the
retained bytes/values but is not a new observation, verification or sample, and never changes
the original collection date.
"""
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import reads
from app.main import create_app
from ingest.confirmations import Confirmation
from ingest.db import open_db
from ingest.models import Observation, SourceSpec
from ingest.registry import sync_registry
from ingest.status import build_status
from presentation import attribution_text, collection_freshness_text
from presentation.catalog import pt
from presentation.notebook import text as notebook_text
from tests.app.conftest import DERIVED
from tests.ingest.fakes import spec

SID = "ine.population.PT"
NATIVE = "0012345:Dim2=PT"
INE_ATTRIBUTION = (
    "Fonte: Instituto Nacional de Estatística, IP – Portugal "
    "(identificação da informação estatística referida, período de referência da informação)")
T0 = "2026-10-01T00:00:00+00:00"
T_VERIFY = "2026-10-01T00:05:00+00:00"
T_CONFIRM = "2026-11-03T00:00:00+00:00"
T_COLLECT = "2026-12-01T00:00:00+00:00"


def _source() -> SourceSpec:
    return SourceSpec(name="ine", licence="CC BY 4.0", licence_url="https://ine.pt/licenca",
                      attribution=INE_ATTRIBUTION, redistribution_ok=True)


def _series():
    return spec(SID, frequency="M", unit="N.º").model_copy(update={
        "source": _source(), "indicator_key": "ine_population.PT.M", "theme": "demography",
        "geography": "PT", "native_code": NATIVE})


def _verification(db, run: int, period: str = "2026-10") -> None:
    verification = db.add_verification(
        run, 2026, 4, True, T_VERIFY, sample_procedure="prumo-sample-v2",
        sample_design={"n_items": 4}, input_origin="live", verifier_channel="live")
    db.add_verification_item(verification, {
        **{column: None for column in (
            "expected_text", "expected_decimal", "expected_unit", "expected_flag",
            "observed_series_id", "observed_period", "observed_text", "observed_decimal",
            "observed_unit", "observed_flag", "evidence_url", "evidence_sha256", "note",
            "reason", "compared", "unit_not_compared", "flag_not_compared")},
        "series_id": SID, "period": period, "match": True})


@pytest.fixture
def freshness_db(tmp_path):
    path = tmp_path / "freshness.db"
    db = open_db(path)
    sync_registry(db, [_series()])
    run = db.begin_run("ine", "ine:population", T0)
    fetched = db.record_raw_fetch(source_name="ine", run_id=run, url="https://ine.pt/x",
                                  params_json=None, fetched_at=T0, http_status=200,
                                  sha256="a" * 64, path="raw/a", n_bytes=100, ok=True)
    db.write_observations(run, [(Observation.from_raw(SID, "2026-10", "10640000"), fetched, T0)])
    _verification(db, run)
    db.set_run_state(run, "verified")
    # The pipeline's identical-bytes short-circuit: a later verified run, no observations and no
    # verification or sample of its own. It confirms run 1 but invents no new collection.
    shortcut = db.begin_run("ine", "ine:population", T_CONFIRM)
    db.record_raw_fetch(source_name="ine", run_id=shortcut, url="https://ine.pt/x",
                        params_json=None, fetched_at=T_CONFIRM, http_status=200,
                        sha256="a" * 64, path="raw/b", n_bytes=100, ok=True)
    db.set_run_state(shortcut, "verified")
    db.close()
    reads.clear_cache()
    return path


def _db(path):
    return open_db(path)


def test_registry_keeps_the_ine_template_as_source_data():
    registry = Path(__file__).resolve().parents[2] / "registry" / "core.yaml"
    assert INE_ATTRIBUTION.split(" (")[1].rstrip(")") in registry.read_text(encoding="utf-8")


def test_ine_placeholder_is_completed_only_in_presentation(freshness_db):
    db = _db(freshness_db)
    try:
        raw = db.public_series(SID)["attribution"]
        assert raw == INE_ATTRIBUTION  # stored copy and its template are untouched
        page = reads.series_page(db, SID)
        attribution = page.series.attribution
        assert "(identificação da informação estatística referida" not in attribution
        assert "População residente - Portugal" in attribution
        assert "período de referência: outubro de 2026" in attribution
        assert NATIVE in attribution
        assert page.provenance.attribution == attribution
    finally:
        db.close()


def test_ine_placeholder_never_reaches_a_public_page(freshness_db):
    with TestClient(create_app(str(freshness_db))) as client:
        for path in ("/", f"/series/{SID}", "/fontes"):
            html = client.get(path).text
            assert "identificação da informação estatística referida" not in html, path
            assert "período de referência da informação)" not in html, path
        series = client.get(f"/series/{SID}").text
        assert "período de referência: outubro de 2026" in series
        sources = client.get("/fontes").text
        assert "indicados em cada série" in sources


def test_original_collection_and_latest_confirmation_are_separate_dates(freshness_db):
    db = _db(freshness_db)
    try:
        assert db.public_latest_confirmation(SID) == Confirmation(T_CONFIRM, shortcut=True)
        page = reads.series_page(db, SID)
        assert page.provenance.fetched_text == "01/10/2026, 00:00 UTC"
        assert page.provenance.confirmed_text == "03/11/2026, 00:00 UTC"
        assert page.provenance.confirmation_later is True
        assert page.provenance.confirmation_known is True
        # The verification is still the original one; the shortcut added neither.
        assert page.provenance.verification_created_text == "01/10/2026, 00:05 UTC"
        assert page.provenance.sample_size_text == "4"
    finally:
        db.close()

    with TestClient(create_app(str(freshness_db))) as client:
        html = client.get(f"/series/{SID}").text
    assert "Recolha original" in html
    assert "01/10/2026, 00:00 UTC" in html
    assert "Última confirmação de atualidade" in html
    assert "03/11/2026, 00:00 UTC" in html
    assert "não acrescenta verificação nem amostra" in html
    assert "Recolhido" not in html


def test_public_confirmation_matches_the_operator_status_contract(freshness_db):
    db = _db(freshness_db)
    try:
        report = build_status(db, [_series()],
                              now=lambda: datetime(2026, 11, 28, tzinfo=timezone.utc))
        status = report.sources[0].series[0]
        assert status.last_confirmed_current == T_CONFIRM
        assert db.public_latest_confirmation(SID).at == status.last_confirmed_current
    finally:
        db.close()


def test_without_a_later_shortcut_the_original_collection_is_the_confirmation(freshness_db):
    db = _db(freshness_db)
    try:
        shortcut = db.conn.execute(
            "SELECT MAX(id) FROM dataset_run WHERE dataset_key = 'ine:population'").fetchone()[0]
        db.set_run_state(shortcut, "failed-verification")
        assert db.public_latest_confirmation(SID) == Confirmation(T0, shortcut=False)
        page = reads.series_page(db, SID)
        assert page.provenance.confirmed_text == "01/10/2026, 00:00 UTC"
        assert page.provenance.confirmation_later is False
        assert page.provenance.confirmation_known is True
    finally:
        db.close()


def test_a_later_collection_is_not_described_as_identical_bytes(freshness_db):
    db = _db(freshness_db)
    try:
        run = db.begin_run("ine", "ine:population", T_COLLECT)
        fetched = db.record_raw_fetch(source_name="ine", run_id=run, url="https://ine.pt/x",
                                      params_json=None, fetched_at=T_COLLECT, http_status=200,
                                      sha256="b" * 64, path="raw/c", n_bytes=100, ok=True)
        # A real later collection that writes an older period, so the newest served value and
        # its original collection date stay unchanged.
        db.write_observations(run, [(Observation.from_raw(SID, "2026-09", "10600000"),
                                     fetched, T_COLLECT)])
        _verification(db, run, period="2026-09")
        db.set_run_state(run, "verified")
        confirmation = db.public_latest_confirmation(SID)
        assert confirmation == Confirmation(T_COLLECT, shortcut=False)
        page = reads.series_page(db, SID)
        assert page.provenance.fetched_text == "01/10/2026, 00:00 UTC"
        assert page.provenance.confirmed_text == "01/12/2026, 00:00 UTC"
        assert page.provenance.confirmation_shortcut is False
    finally:
        db.close()

    with TestClient(create_app(str(freshness_db))) as client:
        html = client.get(f"/series/{SID}").text
    assert "Recolha posterior que escreveu observações" in html
    assert "Recolha posterior com os mesmos valores" not in html


def test_home_freshness_labels_the_newest_collection_as_aggregate(freshness_db):
    db = _db(freshness_db)
    try:
        page = reads.home(db)
        assert page.freshness_text.startswith(
            "Recolha mais recente entre as instituições publicadas:")
        assert "não houve atualização simultânea" in page.freshness_text
        assert page.cards and page.cards[0].fetched_text == "01/10/2026"
    finally:
        db.close()

    with TestClient(create_app(str(freshness_db))) as client:
        html = client.get("/").text
    assert "Recolha mais recente entre as instituições publicadas" in html
    assert "recolha original: 01/10/2026" in html
    assert f"/series/{SID}" in html


def test_methodology_states_sampling_and_rounding_limits(client):
    text = client.get("/metodologia").text
    assert "A amostra é retirada do conjunto de dados inteiro" in text
    assert "não prova que todos os valores tenham sido comparados individualmente" in text
    assert "arredondados para até quatro algarismos significativos" in text
    assert "Valor original" in text

    home = client.get("/").text
    assert "A verificação independente compara uma amostra de cada conjunto, não cada valor." in home
    assert "Os valores publicados aparecem arredondados na apresentação" in home


def test_chart_help_distinguishes_rounded_and_calculated_values(client):
    copy = notebook_text("pt")
    assert "até quatro algarismos significativos" in copy.chart_settings_note
    assert "calculados" in copy.chart_settings_note
    hint = pt.CHART_UI["hint"]
    assert "quatro algarismos significativos" in hint and "calculados" in hint
    html = client.get("/caderno?s=ine.hicp_yoy.PT&s=ine.unemployment_monthly.PT").text
    assert copy.chart_settings_note in html


def test_calculated_page_does_not_double_terminate_pp_and_keeps_originals(client):
    html = client.get(f"/calculadas/{DERIVED}").text
    assert "p.p.." not in html
    assert "p.p." in html
    assert "Valor original" in html
    assert "não publicado pelo editor" in html
    assert "até quatro algarismos significativos" in html


@pytest.mark.parametrize("path", ["/", "/series/ine.unemployment_monthly.PT",
                                 f"/calculadas/{DERIVED}", "/metodologia", "/fontes"])
def test_public_pages_do_not_double_terminate_a_percentage_point_unit(client, path):
    html = client.get(path).text
    assert "p.p.." not in html


def test_presentation_helpers_keep_other_sources_verbatim():
    other = "Source: World Bank"
    assert attribution_text("pt", other) == other
    assert collection_freshness_text("pt", "") == "Sem recolhas verificadas registadas."
