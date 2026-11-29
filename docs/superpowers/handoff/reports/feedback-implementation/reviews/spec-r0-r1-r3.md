# Spec review: R0/R1/R3 aggregate `070361f`

Status: **REQUEST_CHANGES**

Scope: read-only review of `406d1a7..070361f` against the R0/R1/R3 acceptance in
`docs/superpowers/plans/2026-11-28-review-driven-roadmap.md`. The known R0.1 explicit-macro
repair was not re-opened. R0.3's published-CMS revision is a content operation and is not
certified by this checkout; this review covers the code-side R0.2, R1.1-R1.3 and R3.1-R3.2
surfaces named in the task. No repository files were modified.

Mandatory tests:

```
pytest tests/app/test_review_addresses.py tests/app/test_freshness_provenance.py \
  tests/app/test_card_scales.py tests/backoffice/test_r3_review_fixes.py -q
54 passed
```

## Blocking findings

### B1. R1.3: a later confirmation in the same displayed minute is denied, not shown separately

`app/reads.py:325-333` computes `confirmation_later` by comparing the localized display strings:

```python
fetched_text = format_datetime(p["fetched_at"])
confirmed_text = format_datetime(confirmed_at) if confirmed_at else ""
...
confirmation_later=bool(confirmed_at and confirmed_text != fetched_text)
```

`format_datetime` truncates to minutes (`app/formatting.py:174-176`). Therefore a real later
shortcut at `2026-10-01T00:00:30+00:00` against an original at `2026-10-01T00:00:00+00:00` has
`confirmation_later=False`. `app/templates/series.html:87-90` then renders
`É a própria recolha original; não há uma recolha posterior registada.` even though
`Db.public_latest_confirmation()` returned the later shortcut.

Targeted TestClient probe with those two stored instants:

- `db.public_latest_confirmation(...)` returned `Confirmation(at='2026-10-01T00:00:30+00:00',
  shortcut=True)`.
- The series page rendered `01/10/2026, 00:00 UTC` plus the "própria recolha original" sentence.
- The "Recolha posterior com os mesmos valores" branch was absent.

This contradicts R1.3's "Mostrar a confirmação mais recente separadamente" and the same phase's
rule that the page must not imply there was no later confirmation. The comparison must use the
stored instants (`confirmed_at` vs `p["fetched_at"]`, parsed as timestamps), not the
minute-truncated reader text. The existing test only uses dates five weeks apart
(`tests/app/test_freshness_provenance.py:123-145`), so it does not cover this case.

### B2. R3.2: an invalid second/third theme marks the first theme control

`backoffice/cms_forms.py:715-717` maps a `themes` error with this branch:

```python
if head == "themes":
    position = rest[1] if len(rest) >= 3 and isinstance(rest[1], int) else 0
    return f"block_theme_{index}_{position}"
```

Pydantic reports the invalid list at `('blocks', 0, 'themes', 'themes')` (the custom list
validator raises one `value_error` for the whole list, with no item index). After stripping the
discriminated model tag, `rest` is `("themes",)`, so the code always chooses position `0`. For
submitted themes `["economy", "not-a-theme!"]`, the 422 page marks
`block-theme-0-0 aria-invalid="true"` and shows the error under Tema 1, while the invalid
`not-a-theme!` option is selected under `block-theme-0-1`. The failing control is therefore not
the control associated with the error.

The existing parametrized case tests only one theme at position 0
(`tests/backoffice/test_r3_review_fixes.py:116-117`), which is why it passes. This leaves the
earlier "themes corrected" finding only partially closed and contradicts R3.2's acceptance that
an error 422 "associa erros a controlos e permite corrigir sem recomeçar", as well as the R3.1
operator-review claim that `themes` map to the rendered `block-theme-i-j` control.
The mapper needs the actual submitted theme position (per-item validation location or inspection
of the submitted `block_theme_i_j` values), not a position-0 fallback.

## Confirmed / accepted

- **R0.2, mounted redirect + 400 recovery:** `tests/app/test_review_addresses.py` passes for both
  the bare and `/dados` prefixes. A real `root_path="/dados"` probe returned a relative
  `308 /dados/series/ine.population.PT?q=1&x=%C3%A3`; forwarded host/proto were ignored. Unknown
  trailing paths stay 404. Malformed Caderno chart parameters return 400 with the recovery link;
  the 13-reference case retains all 13 in `/pesquisa?...`. The intentional 400 replacing the old
  404 tests matches the task's note.
- **R1.1/R1.2 value preparation:** `PreparedValue` keeps `token`, four-significant-figure
  `display`, unrounded localized `exact` and finite `number`; `format_value()` delegates to it.
  `scaled_card_value()` skips scales at or below the stored unit exponent, so `MEUR` values are
  not multiplied by a million again. `tests/app/test_card_scales.py` and
  `tests/app/test_formatting.py` cover population, `MEUR`, counts, percentages, negatives, zero,
  tiny values and scientific tokens. Series and derived tables expose the `original_value`
  disclosure with the raw token when it differs. The curated labels and unit contexts cover the
  debt-yield, electricity-band and consumer-balance cases; the `p.p..` regressions are absent.
- **R1.3 attribution and the day-separated confirmation path:** `attribution_text()` completes
  the INE template only in presentation with title, period and native code; the stored registry
  text remains unchanged and `/fontes` uses the source-wide pointer. The series page shows
  original collection and latest confirmation separately when the displayed dates differ, with
  shortcut and later-collection wording distinguished. Homepage freshness is labelled as the
  newest collection among published institutions, and `public_counts()` excludes withheld
  sources. `ingest/confirmations.py` follows earlier short-circuits and excludes withdrawn or
  pinned-bundle matches; the public read uses only stored receipt times.
- **R3.1/R3.2 closure except B2:** migration-0011 run states are all labelled PT-PT; queue
  summaries travel as ordered `QueueSummary`/`SummaryTime` pieces and render through the shared
  `<time>` macro; nav names, report age, source/confirmation columns and the private static
  preview remain intact. `tests/backoffice/test_r3_review_fixes.py` passes all 14 cases,
  including queue `<time>` output and first-action/first-step/first-theme targets. Preview keeps
  its non-executable CSP; no auth, origin-guard or writable-table list was widened.

## Files reviewed

`app/addresses.py`, `app/main.py` (address/redirect/render paths only), `app/formatting.py`,
`app/reads.py`, `ingest/confirmations.py` and `Db.public_latest_confirmation` SQL,
`presentation/__init__.py`, `presentation/catalog/pt.py`, `presentation/operator.py`,
`backoffice/cms_forms.py`, the nav/queue/form-error templates, and the four mandatory test files.
