# Closeout specification review: candidate 1a2e13a

- Candidate: `1a2e13acf647c2f4cc2e796a7b5d2dc8af88a5e1`
- Previously approved runtime: `b94f486` (`docs/superpowers/handoff/reports/feedback-implementation/final-review.md`)
- Branch: `feature/review-round-20261128`
- Main baseline: `406d1a7` remains an ancestor, unmerged
- Verdict: **PASS**
- Scope: read-only delta review of the runtime hunks, the new CMS review helper, its tests, the review plan and the new operator note. No source, commit, push, deployment, proxy change, live CMS write or whole-suite run.

## Executed checks

Focused test, using the requested interpreter with the Hermes-injected `PYTHONPATH` removed:

```bash
cd /home/joao/projects/prumo-feedback-roadmap
env -u PYTHONPATH /home/joao/projects/prumo-pipeline/.venv-ci/bin/python \
  -m pytest tests/backoffice/test_cms_review_plan.py -q
```

Actual result:

```text
platform linux -- Python 3.12.3, pytest-9.2.0, pluggy-1.7.0
collected 6 items

tests/backoffice/test_cms_review_plan.py ......                          [100%]

6 passed, 1 warning in 4.23s
```

The raw command without `env -u PYTHONPATH` failed before collection because this agent shell exports `PYTHONPATH=/home/joao/.hermes/installs/c5d1a4b8d7893c22/environments/d003431795e8402fb4217d80db035f4d/venv/lib/python3.14/site-packages`, which shadowed the requested interpreter's pydantic with a Python 3.14 build (`ImportError: cannot import name 'ArgsKwargs' from 'pydantic_core._pydantic_core'`). This is an agent environment artifact, not a candidate failure. With the requested interpreter's own site-packages in front, the six tests pass.

Narrow probes, no network:

- `ingest.cms.canonical_for` accepted all 9 plan bodies: 8 chart documents and `page/inicio`.
- On the isolated scratch copy, each plan `expected_revision` (9, 15, 13, 16, 8, 7, 29, 14, 6) matches the corresponding historical revision, and each `expected_sha256` matches that revision's canonical body. The current published body equals the plan body for all 9 targets.
- A read-only preflight of the plan against the applied scratch copy returned `completed: true` with all 9 targets in state `preserved`.
- A temporary fixture probe showed both an unknown target and a never-published target raise `CmsRefused` with `não tem revisão publicada.`

## Requirement evidence

### Code-only deployment does not publish CMS content

`git diff b94f486..1a2e13a` shows only two runtime files, and both changes are docstrings:

- `app/main.py:1` changes the public app docstring only.
- `backoffice/app.py:1-8` changes the backoffice docstring only.

No route, startup hook, template, formatter or publication path changed.

The production image does not contain the plan or the helper. `Dockerfile:6-13` copies `app/`, `analysis/`, `static/`, `ingest/`, `backoffice/`, `presentation/`, `registry/` and `entrypoint.sh`; neither `docs/` nor `scripts/` is copied. The helper is a repository utility, not an image entrypoint.

No runtime module opens `docs/editorial/review-round-20261128.json`. The only references are documentation and the offline acceptance script under `docs/superpowers/handoff/reports/feedback-implementation/acceptance.py:16,62`; the helper reads only the explicit `--plan` path supplied by its caller.

`scripts/apply_cms_review.py:98-104` makes `--apply` opt-in. Without it, `main` constructs `Cms(args.db, None)`, whose `writable_path` is absent, so every read goes through `read_db_readonly` (`backoffice/cms.py:97-99,444-448`). The operator note states the same boundary at `docs/data/review-round-20261128.md:40,44`.

### Read-only preflight is the default

`scripts/apply_cms_review.py:61` calls `preflight` before the mutation loop. `preflight:22-53` only calls `cms.get` and hashes bodies; it never calls `save`, `publish` or any write method.

`tests/backoffice/test_cms_review_plan.py:23-27` runs `apply` without `publish`, asserts `completed`, and asserts the document is unchanged afterwards. The probe against the applied scratch copy returned 9 `preserved` states without opening a writable handle.

### Existing published revision and body are pinned

The plan carries `expected_revision` and `expected_sha256` for every target (`docs/editorial/review-round-20261128.json:7-8` and each document entry). `preflight:48-51` refuses when the current published revision differs from `expected_revision`, when the published body hash differs from `expected_sha256`, or when the draft body differs from the published body.

The isolated-copy probe confirmed the pins are not decorative: revision 9 for `chart/credito-e-taxa`, revision 15 for `chart/divida-publica`, revision 13 for `chart/eletricidade-domestica`, revision 16 for `chart/eletricidade-portugal-espanha-ue`, revision 8 for `chart/euribor-e-inflacao`, revision 7 for `chart/inflacao-e-desemprego`, revision 29 for `chart/nascimentos-obitos-portugal`, revision 14 for `chart/pib-por-habitante` and revision 6 for `page/inicio` all exist in the copy's history, and each stored canonical body hashes to the plan's `expected_sha256`.

### Changed publications and different private drafts are refused

`preflight:48-51` implements both refusals with distinct messages: `a publicação mudou` for a changed published revision and `existe uma edição diferente` for a different owner draft or a draft that is not identical to the published body.

`tests/backoffice/test_cms_review_plan.py:37-45` saves a different owner draft and asserts `CmsRefused` plus an unchanged document. `tests/backoffice/test_cms_review_plan.py:48-57` publishes a different owner revision and asserts the same. The temporary probe confirmed unknown and unpublished targets also refuse before any write.

### Idempotent current desired publications are preserved

`preflight:45-47` returns `preserved` only when both the published body and the draft body already equal the desired plan body. A preserved target is not saved or published again (`scripts/apply_cms_review.py:68`).

`tests/backoffice/test_cms_review_plan.py:28-34` publishes once, repeats the application, receives `preserved`, and asserts the document is unchanged. The scratch-copy preflight returned `completed: true` and nine `preserved` results, which is the expected second-run behavior.

### Every mutation uses the existing CMS version, audit and publication boundary

`scripts/apply_cms_review.py:71-80` calls `cms.save(kind, slug, entry['version'], ...)` and then `cms.publish(kind, slug, saved['version'], ...)`. No SQL or direct table write exists in the helper.

`backoffice/cms.py:283-289` delegates save to `db.cms_save`; `backoffice/cms.py:291-301` delegates publish to `db.cms_publish` with the existing publish eligibility check. `ingest/db.py:2052-2072` performs the version comparison and writes the `saved` audit event; `ingest/db.py:2074-2111` performs the version comparison, canonical body check, publication check and `published` audit event in one transaction.

The isolated copy shows the expected helper pairs. For `chart/credito-e-taxa`: `saved` at version 3, revision 45, actor `qa`, note `Revisão isolada`; then `published` at version 4, revision 45, same actor and note. For `page/inicio`: the helper's pair is `saved` at version 3, revision 53 and `published` at version 4, revision 53; a later Admin editor action produced versions 5 and 6 at revision 56, which is why the current published revision is 56. Both helper writes used the service boundary.

### Partial states are retained and completed is false on error

`scripts/apply_cms_review.py:67` appends the target result before attempting its write, so an earlier or current target cannot disappear from the receipt. `73-74` records `draft_saved` with `draft_revision` and `version` immediately after save. `78-80` records `published_unconfirmed` with `revision` and `version` immediately after publish and before readback. `86-88` sets `completed` only after every target finishes; any exception stores the error and leaves the receipt incomplete.

`tests/backoffice/test_cms_review_plan.py:60-87` covers a refusal at preview and at publish. In both cases it asserts `completed` is false, the result is `draft_saved` with the exact draft revision and version, the draft body equals the desired body, the published revision is unchanged, and a repeat attempt refuses rather than overwriting the retained draft. `tests/backoffice/test_cms_review_plan.py:90-112` covers a failed readback and asserts `published_unconfirmed` with the exact draft revision, published revision and version, `completed` false, and the publication actually present.

The focused command above is the actual result for those cases: 6 passed.

### Existing owner content and statistical tables remain untouched outside named targets

The plan names exactly 9 targets. `preflight:26-37` rejects an empty or over-40 plan, unexpected fields and duplicate targets. `apply` loops only over those prepared targets.

The preservation receipt records 9 intended documents changed, 26 unrelated authored documents preserved, 44 old revision rows preserved and 89 old event rows preserved, scoped to owned offline copies (`docs/superpowers/handoff/reports/feedback-implementation/receipts/cms-preservation.json.gz`). The acceptance script fingerprints every non-CMS table and the schema before and after and asserts equality at `docs/superpowers/handoff/reports/feedback-implementation/acceptance.py:21-35,172`.

The helper does not create missing documents: `preflight:40-41` refuses an unknown or never-published target instead of calling `cms.create`.

### Approved contracts are unchanged

No runtime file for chart evidence, mount handling, exact values, normal four-significant-figure formatting, the public Admin link or the static non-executable preview changed in this delta. `git diff --name-status b94f486..1a2e13a` lists only `app/main.py` and `backoffice/app.py` among runtime files, and both diffs are docstrings.

The test edits in this range (`tests/app/test_comparisons.py`, `test_interactive.py`, `test_series_list_views.py`, `test_analytical_pages.py`, `test_app_workspace.py`, `test_decimal_display.py` and `tests/backoffice/test_admin_access.py`) are assertion alignment for the already approved renderer, export and coverage contracts. They do not change runtime behavior. The four-significant-figure contract remains stated at `README.md` and `docs/data/review-round-20261128.md:7`.

### Edge YAML remains proposed

`deploy/traefik-prumo-public.yml` is a new file, documented as proposed at `docs/data/review-round-20261128.md:64` and not installed according to `docs/superpowers/handoff/HANDOFF.md:13`. No deployment compose, entrypoint or automation references it; the only reference outside the file is the documentation line. No proxy change was made by this review or by the candidate's runtime diff.

## Non-blocking observations

- Preflight refusals raise `CmsRefused` out of `apply`, and `main` does not catch them. A changed publication, a different draft or an unknown target therefore exits the CLI with a traceback rather than a structured `completed: false` receipt. A malformed kind, slug or body can raise `ingest.cms.CmsDocumentError` (a `ValueError`) even earlier. These are all no-write refusals, so they do not violate the mutation receipt requirement: preflight performs no writes and leaves no target results. The tests intentionally assert `pytest.raises` for the named refusals. If a machine-readable refusal is wanted later, catch `CmsRefused` and `CmsDocumentError` in `main` and print a receipt.
- `tests/backoffice/test_cms_review_plan.py` does not contain a unit test for the unknown or unpublished target refusal. The behavior was verified by the narrow probe above and is enforced at `scripts/apply_cms_review.py:40-41`; adding a regression test would lock the explicit requirement.
- `docs/superpowers/handoff/HANDOFF.md:5` still calls `b94f486` the runtime candidate. `1a2e13a` is the reviewed helper, test and documentation follow-up, so this is a handoff freshness note rather than a runtime gap.

## Conclusion

The candidate satisfies the bounded closeout requirements. The helper defaults to read-only preflight, pins the published revision and canonical body, refuses changed or unknown content, preserves already desired publications, delegates every write to the existing CMS service, and retains `draft_saved` and `published_unconfirmed` targets with `completed: false` on partial failure. The focused test file passes 6 of 6, and the isolated-copy probe confirms the plan pins, historical revision preservation and idempotent second run. No source files were modified.
