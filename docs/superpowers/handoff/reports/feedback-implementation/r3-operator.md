# R3.1/R3.2 - operator presentation and form recovery

Worktree `/home/joao/projects/prumo-review-operator`, branch `feature/review-r3-operator`,
based on `406d1a7`. The previous implementer left the R3.1/R3.2 delta complete and scoped-tested
but uncommitted after hitting its iteration limit. This recovery pass inspected that existing
delta, re-ran the focused and scoped checks, repaired one malformed paragraph tag, wrote this
record and committed the intended files. No R3.3 documentation, deployment, production session or
new feature work is included.

## Outcome

The backoffice now separates language-neutral pipeline codes from the PT-PT words an operator
reads, and renders the operational pages through that one catalog. The CMS form parser and
submitted-document recovery moved out of the HTTP module. A refused create or edit request
returns 422 with the submitted draft intact, the failing control marked and the relevant
disclosure open. CMS section links are ordinary links rather than tab controls, and each section
has one create action.

## What changed

### Operator presentation

- `presentation/operator.py` (new) is the PT-PT catalog for run states, availability, stale
  reasons, derived states, blockers, severities, queue kinds and truncated reads. It also owns
  the one `series_state` phrase. Unknown codes fall back to the raw token; empty codes fall back
  to `-`; a label lookup never raises.
- `backoffice/reads.py` uses the catalog for `status_label` and the derived list. Derived rows
  keep the raw `state` for colour and expose `state_text` for the operator.
- `backoffice/app.py` registers `op` and `display_time` as Jinja globals.
- `_nav.html`, `overview.html`, `queue.html`, `series_list.html`, `series_detail.html`,
  `derived_list.html`, `derived_detail.html`, `editorial_list.html` and `cms_home.html` use the
  PT-PT labels and render stored instants through `<time datetime="...">`.
- `_report_age.html` is now a macro component shared by the overview and queue pages. The
  machine-readable instant is preserved in `datetime` and `title`; the visible text is the
  readable PT-PT date and the cache age.
- Raw codes remain available in `data-state`, `data-blocker` and identified technical details.
  Colour is selected from the code, never from the translated label.
- `static/css/admin.css` makes `.jump` an inline link row without border or fill, styles inline
  field errors and technical details, and adjusts wrapping and unit spacing without hiding the
  source/collection columns.

### CMS form boundary and 422 recovery

- `backoffice/cms_forms.py` (new) owns bounded form parsing, form-to-document conversion, the
  typed pre-check, field and anchor location, `FormError(field, anchor, tech)` and
  `form_error_view`. It has no FastAPI import; `tests/backoffice/test_operator_presentation.py`
  asserts that boundary.
- `backoffice/cms_routes.py` keeps the HTTP read, origin guard, service call and status mapping,
  and now passes `values`, `error_field`, `error_anchor` and `error_tech` to the re-render.
- `cms_macros.html`, `cms_editor.html` and `cms_list.html` add `aria-invalid`,
  `aria-describedby`, inline field errors, autofocus and the opening of the failing disclosure.
  Submitted values, the stale `version` and the technical receipt survive the refusal.
- `cms_list.html` has one create action per section, carried by the disclosure summary. Section
  anchors are links; the previous button styling and the duplicate empty-state create links are
  gone.
- One recovery repair: the legacy editorial alert lost its `<p>` opening tag in the existing
  delta. This pass restored the tag without changing the intended label.

## Files

- `backoffice/app.py`
- `backoffice/cms_routes.py`
- `backoffice/reads.py`
- `backoffice/cms_forms.py` (new)
- `backoffice/templates/_nav.html`
- `backoffice/templates/_report_age.html`
- `backoffice/templates/cms_editor.html`
- `backoffice/templates/cms_home.html`
- `backoffice/templates/cms_list.html`
- `backoffice/templates/cms_macros.html`
- `backoffice/templates/derived_detail.html`
- `backoffice/templates/derived_list.html`
- `backoffice/templates/editorial_list.html`
- `backoffice/templates/overview.html`
- `backoffice/templates/queue.html`
- `backoffice/templates/series_detail.html`
- `backoffice/templates/series_list.html`
- `presentation/operator.py` (new)
- `static/css/admin.css`
- `tests/backoffice/test_admin_ui.py`
- `tests/backoffice/test_app_derived.py`
- `tests/backoffice/test_app_overview.py`
- `tests/backoffice/test_app_series.py`
- `tests/backoffice/test_review_minors.py`
- `tests/backoffice/test_operator_presentation.py` (new)

No `app/` or `ingest/` file changed.

## Test receipt

From `/home/joao/projects/prumo-review-operator` with
`/home/joao/projects/prumo-pipeline/.venv-ci/bin/python`:

- `-m pytest tests/backoffice/test_operator_presentation.py -q`: 12 passed, 1 warning in 14.76 s.
- `-m pytest tests/backoffice -q`: 350 passed, 1 warning in 294.06 s (0:04:54).
- `-m pytest tests/backoffice/test_editorial.py tests/backoffice/test_admin_ui.py -q`: 59 passed,
  1 warning in 52.26 s, run after the one-line markup repair.
- `ruff check` on every changed Python file: All checks passed.

The 350-test scoped backoffice receipt matches the previous worker's count. The prior receipt also
listed 29 guard checks; this recovery did not separately reproduce that count. The focused file,
the scoped backoffice suite and ruff are the verification performed here.

## Browser evidence scope

The visual evidence behind this delta came from the previous worker's local, synthetic browser
pass. It used a private populated CMS fixture built from `tests.backoffice.test_cms_routes.Env` in
`/home/joao/.hermes/cache/scratch/r3-operator-fixture`, served at `http://127.0.0.1:8099`.
Playwright Chromium captured `/`, `/cms`, `/cms/page/retrato`, `/cms/page/retrato/preview` and
`/derived` at 1440x950, 390x844 and 320x700, plus dark-mode captures at 390x844. The fixture held
one synthetic chart and one synthetic page, not a copy of the production database. There was no
Authelia session and no production deployment.

Screenshots and the geometry probe remain in
`/home/joao/.hermes/cache/scratch/r3-operator-shots` and
`/home/joao/.hermes/cache/scratch/probe-r3.json`; they are not committed. The probe recorded equal
document `clientWidth` and `scrollWidth` for the checked pages at all three widths and no border
or fill on `.jump`. It also recorded individual table cells and the preview chart extending beyond
their columns at narrow widths, inside scroll containers. This is not a claim that every element
fits at 320 px, and this recovery did not repeat the browser pass. Controller independent review
and any production or authenticated visual acceptance remain separate.

## Residual limits

- R3.3 executable documentation is not part of this delta.
- No deployment, migration, live CMS write or production database read was performed.
- The full repository test suite was not run; only the focused file, the scoped `tests/backoffice`
  suite and the post-repair template consumers were run.
- Human screen-reader acceptance, production Authelia behaviour and controller visual review
  remain separate.

## R3 independent review fixes

An independent R3 specification review found three unresolved defects in this delta. They are
fixed in one additional commit on `b09eceb`; no other work is included.

- `presentation/operator.py` now labels every dataset run state that migration 0011 accepts,
  including `fetched`, `failed-validation` and `blocked-stale`, so those codes no longer reach
  the operator as raw English.
- `queue_summary` returns ordered `QueueSummary` pieces instead of a preformatted string. Stored
  instants travel as `SummaryTime` values and `_queue_summary.html` renders each through the
  existing `time` macro, keeping the exact ISO value in `datetime` and `title`. Text pieces stay
  autoescaped; the module builds no `Markup` from queue detail. The technical JSON detail is
  unchanged.
- `cms_forms._loc_field` strips the discriminated block model tag from pydantic locations and
  maps `actions.*.label`/`href`, `action.*`, `steps.*.label`/`text` and `themes` to the control
  ids the editor renders (`block-link-*`, `block-step-*`, `block-theme-i-j`). A refused theme
  submission keeps an invalid submitted code as a selected option, and typed values and the
  stale version remain in the re-render.

Tests: `tests/backoffice/test_r3_review_fixes.py` (14 passed) covers migration-0011 run-state
coverage, structured queue instants plus their `<time>` output, and overlong-label plus
invalid-theme recovery. `tests/backoffice` passed 364 tests after the change; `ruff check`
passed on the changed Python files. No `app/`, `ingest/` or roadmap file changed.
