# R1.3 / R0.3: INE attribution, collection and confirmation dates, sampling copy

Branch: `feature/review-freshness`
Worktree: `/home/joao/projects/prumo-review-freshness`
Base: `2fc0668` (`feat(discovery): connect catalogue families and CMS examples with explicit sparse coverage`)

Scope: public reader presentation and the confirmation contract only. No `app/main.py`,
`backoffice/cms_forms.py`, README, roadmap, production deployment or live CMS publication was
changed. Stored registry text, observations, calculations, chart geometry and CSV value rows are
unchanged.

## Outcome

- INE's stored acknowledgement template is completed only when rendered. The public page now
  shows the actual series title, reference period and native indicator, for example:
  `Fonte: Instituto Nacional de Estatística, IP – Portugal (População residente - Portugal;
  período de referência: outubro de 2026; indicador: 0012345:Dim2=PT)`.
- The original collection date stays on the receipt. A later identical-bytes/values re-fetch is
  shown separately as `Última confirmação de atualidade`, with copy stating that it is not a new
  observation, verification or sample.
- Cards label `recolha original` and keep their existing link to the series and provenance.
- The homepage aggregate date is now explicitly the newest collection among published
  institutions, not a simultaneous update. The CMS hero helper uses the same phrase.
- Homepage, methodology, chart help, comparison copy and calculated pages distinguish published
  values, four-significant-figure presentation, calculated values and sample-based verification.
- `p.p..` double termination is removed at the source of the duplication: derived-page metadata,
  page meta descriptions and comparison captions. `p.p.` itself and four-figure presentation are
  preserved.
- `HOME_HERO_NOTE` and the verification step seed in `backoffice/cms.py` now match the honest
  public copy, so a newly prepared CMS home does not reintroduce the old claim. No existing CMS
  revision was rewritten.

## Contracts

### Attribution

`presentation.attribution_text()` owns the one completion rule:

- the literal INE placeholder in `registry/core.yaml` is matched exactly;
- a context with series title and period replaces it with title, reference period and native
  indicator;
- a source-wide list without a series context replaces it with a pointer to each series;
- a non-INE attribution is returned only with the existing display typography normalisation;
- raw registry, receipts and licence strings are never mutated.

`app.reads` now passes context on series detail, provenance, comparisons, derived pages and CSV
footers. `source_text()` keeps the no-placeholder fallback for any presentation caller that does
not yet supply series context.

### Confirmation

`ingest/confirmations.py` is the shared pure contract extracted from `ingest/status.py`:

- a verified run that wrote observations confirms its own fetched data;
- a verified short-circuit with no observations confirms the still-verified run it matched;
- the match is followed through earlier short-circuits, and a withdrawn or pinned-bundle match
  confirms nothing;
- no verification, sample, new observation or scheduler clock is invented.

`Db.public_latest_confirmation(series_id)` applies that contract with narrow reads:
`audit_grade_fetched_at(series_id)`, `verified_run_receipts(keys)` and `runs_overview(keys)` for
the dataset keys that actually hold the series. It returns a `Confirmation(at, shortcut)`:
`shortcut=True` only for the identical-bytes/values re-fetch; a later collection that wrote
observations is `shortcut=False`, so the page never calls it an identical re-fetch.
`ingest.status._shortcut_confirmations()` now delegates to the same pure function, so the operator
status and public page cannot drift.

`ProvenanceView` carries both dates separately: `fetched_text`/`fetched_iso` for the original
collection and `confirmed_text`/`confirmed_iso`, `confirmation_later` and `confirmation_shortcut`
for the latest currency confirmation. The series template labels them separately, uses the
identical-bytes wording only for a shortcut, and describes a later collection separately.

### Public copy

- Homepage lede and verification step name sample-based verification and rounded presentation.
- Homepage section note says published values are rounded for presentation and calculated values
  are marked.
- Methodology states that the sample is drawn from the whole dataset, is not a per-series check
  and does not prove that every value was compared individually.
- Chart settings help distinguishes published/calculated values and points to `Valor original`.
- Calculated page states that the value was not published by the editor and preserves exact input
  values through the existing `Valor original` contract.
- The inflation/unemployment comparison mechanism no longer asserts that falling unemployment
  tends to raise inflation.

## Files

- `app/reads.py`: attribution context, confirmation fields, homepage freshness text, derived/CSV
  attribution context.
- `app/templates/series.html`, `_series_latest.html`, `_card.html`, `compare.html`,
  `compare_countries.html`, `derived.html`, `home.html`, `methodology.html`.
- `app/seo.py`: no double final punctuation in series/derived meta descriptions.
- `app/cms_reads.py`: CMS hero uses the shared aggregate freshness helper (R4-owned file; see
  remaining).
- `backoffice/cms.py`: prepared-home seed copy only, no CMS write.
- `ingest/confirmations.py` (new), `ingest/status.py`, `ingest/db.py`.
- `presentation/__init__.py`, `presentation/catalog/pt.py`, `presentation/catalog/en.py`,
  `presentation/notebook.py`.
- `tests/app/test_freshness_provenance.py` (new), focused copy and golden updates.
- `tests/app/golden/home_code_list.html`: reviewed copy delta only.

## Verification

From the committed worktree with `/home/joao/projects/prumo-pipeline/.venv-ci/bin/python`:

```
pytest tests/app/test_freshness_provenance.py tests/app/test_reads.py \
  tests/app/test_home_composition.py tests/app/test_card_create.py \
  tests/app/test_cms_home.py tests/app/test_cms_reads.py tests/app/test_routes.py \
  tests/app/test_seo_metadata.py tests/app/test_decimal_evidence.py \
  tests/app/test_source_typography.py tests/backoffice/test_cms_home.py \
  tests/ingest/test_status.py tests/ingest/test_db_public_reads.py -q
```

Result: `213 passed`.

Earlier focused runs:

- `pytest tests/app/test_public_ui.py tests/app/test_analytical_pages.py
  tests/app/test_notebook_settings.py tests/app/test_cms_multiseries.py
  tests/app/test_cms_comparisons.py tests/app/test_discovery_search.py
  tests/app/test_series_list_views.py -q`: `80 passed`.
- `pytest tests/ingest/test_task24_verification_status.py
  tests/ingest/test_task24_withdrawal_and_runs.py
  tests/ingest/test_pipeline_content_shortcut.py -q`: `57 passed`.
- `pytest tests/app/test_comparisons.py tests/app/test_country_comparisons.py ... -q`: `71 passed`.
- `pytest tests/backoffice/test_cms_home.py -q`: `19 passed`.

`ruff check` on every changed Python file: all checks passed.

`tests/app/test_notebook.py` has two failures that also reproduce on the untouched base
`2fc0668` in `/home/joao/projects/prumo-review-home`: malformed notebook parameters return 400
where the older test expects 404, and the HEAD sweep sees that same 400. They are not caused by
this slice and were not changed.

No broad whole-suite run, browser loop, live collection or deployment was performed.

## Remaining / ownership

- No CMS revision was published. Existing CMS-authored hero/verification copy remains stored
  content and needs a separate editorial revision; only the prepared-home seed was updated.
- `app/cms_reads.py` is R4-owned and was touched in two places: the hero freshness helper call
  and its `lang` argument. Any R4 merge should preserve `collection_freshness_text(lang, last)`.
- CMS chart provenance still uses the generic no-placeholder fallback because its line model
  does not pass series title/period into the attribution helper. No placeholder reaches a page;
  wiring actual context there belongs to the CMS/R4 slice.
- `Db.public_counts()` now excludes withheld sources from the aggregate collection date, keeping
  the homepage phrase true even when a withheld source was fetched more recently.
