# R1.1 / R1.2: reader value preparation, card scales and exact originals

Branch: `feature/review-r1-values`, based on controller HEAD `c6795e5`.

Scope: public reader presentation only. No `app/main.py`, backoffice, ingest, roadmap or handoff
files were changed. Stored tokens, calculations, chart geometry, CSV exports and eligibility are
unchanged.

## Shared value contract

`app/formatting.py` now owns one prepared-value contract:

- `PreparedValue(token, display, exact, number)`.
- `token` is the publisher spelling and is never rewritten.
- `display` is the approved at-most-four-significant-figures reading.
- `exact` localizes the same token without rounding, preserving fractional digits and
  scientific notation.
- `number` is the finite `Decimal`, or `None` for unknown text.
- `format_value()` delegates to `prepare_value().display`, so there is one display rule.
- `scaled_card_value()` shifts a card value to an explicit `10^6` or `10^9` scale.
  `source_exponent` records the scale the stored unit already applies. `MEUR` is 6, so a
  series already published in millions is never multiplied by a million again. Steps at or
  below the source scale are skipped.

Reader labels are resolved in `presentation`, not in templates:

- `series_unit_text()` applies a contextual noun only for an exact `(family, unit)` pair:
  population and live births (`N.º` / `hab.`) and the consumer survey balance.
- `card_scale_label()` adds `milhões de` / `mil milhões de` only for count and currency units
  whose definition supplies a noun. Percentages, rates, indices, balances and physical units
  never receive a card scale.
- `derived_unit_text()` uses `pontos de saldo` only for the consumer-confidence balance.

## Reader-visible result

- Population card: `11,42` + `milhões de habitantes`.
- A `MEUR` token of `7610`: `7,61` + `mil milhões de euros`, while `Card.unit_text` keeps the
  stored `milhões de euros` for identity.
- Series detail header and figure use the contextual unit (`habitantes`, `nados-vivos`,
  `pontos de saldo` where the definition supports it).
- Series value table, revisions table, cross-check table, derived value table, derived input
  table and latest-value figures now render the shared `original_value` disclosure. It shows
  the localized exact number and, when different, a labelled `Token de origem` with the raw
  publisher spelling. No CSV download is needed.
- Series and derived tables carry a short note that display values are rounded to four
  significant figures and that `Valor original` keeps the complete number.
- The `Calculado` badge moved from the primary status cluster to the variation line. The status
  flag remains alone in `card-tags`; the badge is separated with `calc-badge` spacing.
- `Dívida pública a 10 anos` is now `Juro das OT a 10 anos`.
- The electricity title is now `Preço semestral da eletricidade doméstica (2 500 a 4 999
  kWh/ano, com impostos)`, covering band, taxes and frequency; the highlight label is
  `Eletricidade doméstica`.

## Files

- `app/formatting.py`
- `app/reads.py`
- `app/templates/_card.html`
- `app/templates/_original_value.html`
- `app/templates/_series_latest.html`
- `app/templates/_derived_latest.html`
- `app/templates/series.html`
- `app/templates/derived.html`
- `presentation/__init__.py`
- `presentation/catalog/pt.py`
- `presentation/catalog/en.py`
- `static/css/prumo.css`
- `tests/app/test_card_scales.py` (new)
- `tests/app/test_formatting.py`
- `tests/app/test_card_create.py`
- `tests/app/test_decimal_display.py`
- `tests/app/test_decimal_evidence.py`
- `tests/app/test_country_comparisons.py`
- `tests/app/golden/home_code_list.html`
- `tests/presentation/test_catalog_base.py`

The golden change is exactly the two reviewed card lines: the status flag keeps its place and
the `Calculado` badge moves to the variation line. `home_before_editorial.html` was not edited.

## Verification

Run from the committed worktree with `/home/joao/projects/prumo-pipeline/.venv-ci/bin`:

```
python -m pytest tests/app/test_formatting.py tests/app/test_card_scales.py \
  tests/app/test_card_create.py tests/app/test_decimal_display.py \
  tests/app/test_decimal_evidence.py tests/app/test_reads.py \
  tests/app/test_home_composition.py tests/app/test_country_comparisons.py \
  tests/presentation/test_catalog.py tests/presentation/test_catalog_base.py -q
```

Result: 226 passed for the command above. Adding the discovery search/selection files to the same
post-commit run gave 275 passed. Both runs used the committed tree.

Additional affected surface run:

```
python -m pytest tests/app/test_routes.py tests/app/test_public_ui.py \
  tests/app/test_app_workspace.py tests/app/test_app_shell_layout.py \
  tests/app/test_analytical_pages.py tests/app/test_cms_home.py \
  tests/app/test_cms_reads.py tests/app/test_notebook.py \
  tests/app/test_legibility_review.py tests/test_legibility_assets.py \
  tests/test_typography.py tests/backoffice/test_boundaries.py -q
```

Result: 176 passed.

`ruff check app/ presentation/ tests/`: all checks passed.

No browser, full-suite or live-database run was performed in this slice; the controller owns
those gates.

## Boundaries

- Cards never scale percentages, rates, indices, balances or physical units.
- A series stored in millions is converted to billions only when the magnitude reaches `10^9`;
  it is never multiplied by a million again.
- The exact disclosure is collapsed by default and appears only when the reading differs from
  the stored token.
- CSV exports, chart payloads, sparklines and calculation inputs still use the raw tokens.
