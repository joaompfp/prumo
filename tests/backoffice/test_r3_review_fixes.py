"""R3 independent review fixes.

Pins the three findings: every run state the schema stores has a PT-PT label, queue
timestamps stay structured so the template can keep the exact instant in ``<time>``, and a
nested CMS validation error points at the control the editor actually rendered.
"""
import re
from pathlib import Path

import pytest

from backoffice import cms_forms
from backoffice.cms_forms import FormError
from backoffice.queue import QueueItem
from presentation import operator
from tests.backoffice.test_cms_routes import ORIGIN, Env, page_create, page_form
from tests.ingest.test_task20_serving import _direct_verified

ROOT = Path(__file__).resolve().parents[2]
MIGRATION_0011 = ROOT / "ingest/migrations/0011_data_time_serving_and_withdrawal.sql"
RECENT = "2026-11-14T00:00:00+00:00"


# --- run-state coverage ----------------------------------------------------------------------

def test_run_state_catalog_covers_every_code_migration_0011_allows():
    sql = MIGRATION_0011.read_text(encoding="utf-8")
    match = re.search(
        r"CREATE TABLE dataset_run_0011\(.*?state TEXT NOT NULL CHECK \(state IN \((.*?)\)\)",
        sql, re.S)
    assert match is not None
    stored = set(re.findall(r"'([^']+)'", match.group(1)))
    assert {"fetched", "failed-validation", "blocked-stale"} <= stored
    assert stored <= set(operator.RUN_STATES)


def test_newly_covered_run_states_are_named_in_pt():
    assert operator.run_state("fetched") == "recolhido, por verificar"
    assert operator.run_state("failed-validation") == "validação falhada"
    assert operator.run_state("blocked-stale") == "bloqueado por dados desatualizados"


# --- queue summary pieces --------------------------------------------------------------------

def test_queue_summary_keeps_the_stored_instant_as_a_structured_piece():
    item = QueueItem("stuck_pending", "high", "run:42", "",
                     {"started_at": "2026-11-12T00:00:00+00:00", "run_id": 42})
    summary = operator.queue_summary(item)
    instants = [part for part in summary.parts if isinstance(part, operator.SummaryTime)]
    assert [part.value for part in instants] == ["2026-11-12T00:00:00+00:00"]
    text = "".join(part for part in summary.parts if isinstance(part, str))
    assert "12/11/2026" not in text  # formatting moved to the template
    assert "python -m ingest verify 42" in text


def test_event_summary_keeps_the_event_instant_and_nested_detail_as_plain_text():
    item = QueueItem("verification_failed", "high", "run:7", "",
                     {"event_id": 1, "ts": RECENT, "run_id": 7,
                      "detail": {"series_id": "<script>alert(1)</script>", "reason": "x"}})
    summary = operator.queue_summary(item)
    assert [part.value for part in summary.parts
            if isinstance(part, operator.SummaryTime)] == [RECENT]
    text = "".join(part for part in summary.parts if isinstance(part, str))
    assert "<script>alert(1)</script>" in text  # raw data; the template escapes it


def test_queue_page_renders_the_pending_instant_in_a_time_element(env):
    db = env.db()
    run = db.begin_run("fake", "kp", "2026-11-12T00:00:00+00:00")
    db.set_run_state(run, "pending-verification")
    db.close()
    html = env.client().get("/queue").text
    assert ('<time datetime="2026-11-12T00:00:00+00:00" '
            'title="2026-11-12T00:00:00+00:00">12/11/2026, 00:00 UTC</time>') in html
    assert "Verificação pendente desde 12/11/2026" not in html


def test_queue_page_renders_an_event_instant_in_a_time_element(env):
    db = env.db()
    run = _direct_verified(db, "s1", "2024", "1.0", RECENT, "k1")
    db.add_event(RECENT, "verification_failure", run, {"series_id": "s1"})
    db.close()
    html = env.client().get("/queue").text
    assert (f'<time datetime="{RECENT}" title="{RECENT}">'
            "14/11/2026, 00:00 UTC</time>") in html
    assert "Falha de verificação (run:" in html


# --- nested form error targets ----------------------------------------------------------------

def _page_fields(block_type: str, **extra) -> dict[str, str]:
    fields = {"title": "Título", "introduction": "", "section": "economy",
              "block_count": "1", "block_type_0": block_type}
    fields.update(extra)
    return fields


@pytest.mark.parametrize(("block_type", "extra", "expected"), [
    ("hero", {"block_title_0": "Abertura",
              "block_link_label_0_0": "L" * 161,
              "block_link_href_0_0": "/temas/economy"}, "block_link_label_0_0"),
    ("hero", {"block_title_0": "Abertura",
              "block_link_label_0_0": "Ligação",
              "block_link_href_0_0": "h" * 201}, "block_link_href_0_0"),
    ("verification", {"block_title_0": "Verificação",
                      "block_step_label_0_0": "L" * 161,
                      "block_step_text_0_0": "Texto"}, "block_step_label_0_0"),
    ("verification", {"block_title_0": "Verificação",
                      "block_step_label_0_0": "Etiqueta",
                      "block_step_text_0_0": "T" * 4001}, "block_step_text_0_0"),
    ("verification", {"block_title_0": "Verificação",
                      "block_step_label_0_0": "Etiqueta",
                      "block_step_text_0_0": "Texto",
                      "block_link_label_0": "L" * 161,
                      "block_link_href_0": "/temas/economy"}, "block_link_label_0"),
    ("themes", {"block_title_0": "Temas",
                "block_theme_0_0": "not-a-theme!"}, "block_theme_0_0"),
])
def test_typed_errors_point_at_the_nested_control(block_type, extra, expected):
    with pytest.raises(FormError) as raised:
        cms_forms.validate_document("page", cms_forms.page_body(_page_fields(block_type, **extra)))
    assert raised.value.field == expected


def test_overlong_link_label_marks_the_label_control_and_keeps_the_stale_draft(tmp_path):
    env = Env(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    html = c.get("/cms/page/precos").text
    match = re.search(r'name="version" value="(\d+)"', html)
    assert match is not None
    version = int(match.group(1))
    # Another session moves the stored document on; the refused form keeps its version.
    assert c.post("/cms/page/precos/save",
                  data=page_form(version, title="Outra sessão"), headers=ORIGIN).status_code == 303
    overlong = "L" * 161
    invalid = page_form(version, title="TÍTULO MANTIDO", blocks=[
        {"type": "hero", "title": "ABERTURA MANTIDA",
         "actions": [{"label": overlong, "href": "/temas/economy"}]},
    ])
    r = c.post("/cms/page/precos/save", data=invalid, headers=ORIGIN)
    assert r.status_code == 422
    assert re.search(r'id="bloco-1"[^>]* open', r.text)
    assert 'id="block-link-label-0-0" aria-invalid="true"' in r.text
    assert 'aria-describedby="block-link-label-0-0-error"' in r.text
    assert 'id="block-link-href-0-0" aria-invalid="true"' not in r.text
    assert f'value="{overlong}"' in r.text
    assert 'value="/temas/economy"' in r.text
    assert f'name="version" value="{version}"' in r.text
    assert "etiqueta excede o tamanho permitido" in r.text


def test_invalid_theme_marks_the_theme_select_and_keeps_the_submitted_value(tmp_path):
    env = Env(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    html = c.get("/cms/page/precos").text
    match = re.search(r'name="version" value="(\d+)"', html)
    assert match is not None
    version = int(match.group(1))
    invalid = page_form(version, title="TEMAS MANTIDOS", blocks=[
        {"type": "themes", "title": "TEMAS MANTIDOS", "themes": ["not-a-theme!"]},
    ])
    r = c.post("/cms/page/precos/save", data=invalid, headers=ORIGIN)
    assert r.status_code == 422
    assert re.search(r'id="bloco-1"[^>]* open', r.text)
    assert 'id="block-theme-0-0" aria-invalid="true"' in r.text
    assert 'aria-describedby="block-theme-0-0-error"' in r.text
    assert '<option value="not-a-theme!" selected>not-a-theme! (inválido)</option>' in r.text
    assert f'name="version" value="{version}"' in r.text
    stored = env.meta("page", "precos")
    assert stored is not None and stored["version"] == version
