# R0.1 - mandatory CMS chart and evidence labels

## Outcome

Published CMS comparisons, standalone charts, embedded chart blocks, Caderno and the private
static Admin preview now render nonempty mandatory labels and named disclosures from one explicit
fragment contract. The repair was reproduced first through the real public route and is covered by
rendered semantic tests built from actual CMS publications.

## Cause

`app/templates/_cms_analysis.html` included `_notebook_evidence.html` with an ad hoc mapping
`{"chart_panel": panel, "copy": notebook_copy}`. Jinja prefers an object attribute over a mapping
item, so `page.copy` resolved to `dict.copy`; every subsequent `page.copy.chart_*` lookup was
undefined and rendered as an empty summary, `dt`, `th` or licence label. The calculation macro in
`app/templates/_notebook_analysis.html` repeated the same page-shaped contract.

## Contract

- `_notebook_evidence.html` is now the macro `chart_evidence(panel, copy)`.
- `_notebook_analysis.html` exposes `analysis_evidence(panel, copy)` and
  `evidence_output(output, copy)`.
- No evidence template reads an ambient `page` object or a mapping with a reserved key.
- Caderno passes `NotebookPage.chart_panel` and `NotebookPage.copy`; CMS passes
  `CmsChartView.analysis` and the typed `NotebookCopy`; embedded blocks pass
  `block.chart.analysis`.
- Annual and transformed calculation disclosures carry `licence` and `licence_url` on
  `SideEvidence`, so the licence label is present when the evidence branch renders instead of the
  provenance branch.

`app/cms_reads.py` did not need a new view wrapper: the typed `CmsChartView` already carries the
prepared panel and the shared `NotebookCopy` is the explicit text object. Adding a parallel wrapper
would duplicate an existing contract.

## Files

- `app/templates/_notebook_evidence.html`
- `app/templates/_notebook_analysis.html`
- `app/templates/_cms_analysis.html`
- `app/templates/_cms_blocks.html`
- `app/templates/notebook.html`
- `app/notebook_chart.py`
- `app/calendar_notebook.py`
- `tests/app/test_decimal_evidence.py`
- `tests/app/test_cms_evidence_labels.py` (new)

## Rendered coverage

`tests/app/test_cms_evidence_labels.py` publishes documents through `Cms.create` and
`Cms.publish` on an isolated SQLite database, then reads the rendered HTML:

- comparison page with annual percentage-point transformation;
- standalone chart and embedded chart block on a CMS page;
- Caderno selection;
- private static chart and page previews through `Cms.preview` and the exact public templates
  with `preview=True`;
- withheld source partial case: only the affected block is dropped, the page stays 200, and the
  remaining chart keeps complete labels;
- mandatory copy fields are nonempty.

Assertions cover unit, frequency, geography, period and licence labels, disclosure summaries,
table headings, the table region accessible name, series and chart mount links, original source
tokens, and the absence of an external chart script in preview. They fail on the previous empty
label rendering, not merely on status or template selection.

## Test receipt

From `/home/joao/projects/prumo-review-labels` with
`/home/joao/projects/prumo-pipeline/.venv-ci/bin/python`:

- `pytest tests/app/test_cms_evidence_labels.py -q`: 6 passed.
- `pytest tests/app/test_cms_evidence_labels.py tests/app/test_cms_multiseries.py tests/app/test_cms_comparisons.py tests/app/test_cms_reads.py tests/app/test_decimal_evidence.py tests/app/test_notebook_analysis.py tests/app/test_notebook_chart.py -q`: 116 passed.
- `pytest tests/app/test_cms_home.py tests/backoffice/test_cms_routes.py tests/backoffice/test_cms_multiseries_routes.py tests/test_typography.py tests/backoffice/test_boundaries.py tests/test_legibility_assets.py -q`: 102 passed.
- `ruff check app/calendar_notebook.py app/notebook_chart.py tests/app/test_cms_evidence_labels.py tests/app/test_decimal_evidence.py`: passed.

## Residual issues

- The controller still owns the full-suite gate and any release decision.
- Human screen-reader acceptance remains separate from these rendered DOM assertions.
- Embedded analysis blocks now include the shared definitions, table and provenance so their
  mandatory labels exist without JavaScript. Pages with several chart blocks will be longer;
  visual density belongs to the controller's browser acceptance, not to this label repair.
- No deployment, live CMS publication, migration or remote write was performed.
