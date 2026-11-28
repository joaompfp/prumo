# R4 home: compact authored entry with native card overflow

## Scope and base

- Worktree: `/home/joao/projects/prumo-review-home`
- Branch: `feature/review-home`
- Base: `2fc0668`
- No `app/main.py` change, no migration, no new seeded page. The controller owns README,
  roadmap, handoff and the CMS refs manifest.
- The public Admin search is suppressed through the existing template context, not through a
  second navigation model. `_site_header.html` reads `page.has_hero_search`; `/` does not need
  a route hunk.

## Implemented contracts

- `PageDocument` now accepts optional `initial_cards` (integer, 1..12, default absent/None) and
  `compact` (boolean, default absent/False). Older bodies remain canonical because
  `canonical_body(..., exclude_unset=True)` does not materialize the defaults.
- `HeroBlock` now accepts optional `search` (boolean, default absent/False).
- The Admin create form, page editor, save parser, add-block path, submitted-value recovery and
  typed validation all carry the three fields. Label controls are real selects/checkboxes.
  Clearing `initial_cards` or unchecking `compact` omits the field again.
- Invalid `initial_cards` values stay visible in recovery as `valor inválido`, preserve
  `compact`, the rest of the submitted form and the expected version, and write nothing.
- `CmsPageView` carries `initial_cards`, `compact`, `has_hero_search` and `groups`. Card runs
  are grouped after eligibility drops, so a withdrawn card cannot shift the first-view count.
- The CMS card renderer uses the card label as the main series link. It keeps value, unit,
  period, status flag, calculated variation, sparkline, source and collection date, and keeps
  one discreet `Criar caderno` action. `Série e proveniência` is no longer repeated on these
  cards. No anchor is nested inside another anchor.
- A limited run renders its first N cards in the normal grid and the remainder inside one
  native `<details>` with `Ver restantes (N)`. Without `initial_cards`, the existing whole-grid
  markup is unchanged. With JavaScript disabled, activating the summary still reveals all
  remaining cards.
- An authored hero with `search` renders a native GET form to `/pesquisa` with a labelled
  search input and 44px controls. The duplicate masthead search is not rendered on that page.
- Compact styling is scoped to `.cms-compact` on the CMS main element. It reduces vertical
  rhythm only; the 22px root, 16.5px metadata, 41.8px card values, sparkline height and the
  carmim/plumb-bob assets are unchanged.

## Candidate homepage

- Isolated copy, never the shared acceptance file or production:
  `/home/joao/.hermes/cache/scratch/prumo-review20261128/r4-home-acceptance.sqlite3`
- Candidate page `inicio` published only in that copy: page version 6, published revision 46.
- Candidate body committed for the controller:
  `docs/superpowers/handoff/reports/feedback-implementation/r4-home/candidate-home-body.json`
- The body uses the current live body (revision 6) with `initial_cards: 4`, `compact: true`,
  hero `search: true`, and these content edits:
  - Hero note: `Valores confirmados por amostragem; leitura arredondada com o original disponível.`
  - Highlights note: `Portugal. Leitura arredondada; o valor original acompanha cada série.`
- The candidate is not published live, and the CMS refs manifest was not touched.

Screenshots in the same directory:

- `home-390.png`: 390x844 first viewport.
- `home-1440.png`: 1440x1000 first viewport.
- `home-390-restantes.png`: 390px with the native overflow open.
- `home-390-full.png`, `home-1440-full.png`: full-page context.

Measured with the candidate and local fonts:

- 390x844: first card value `3,9 %` spans y=736.4..820.0, fully inside the viewport. Search and
  action controls are 44px high. No horizontal overflow (`scrollWidth=390`). Root is 22px and
  card label/source stay 16.5px.
- 1440x1000: first card value spans y=526.2..609.8, fully inside the viewport. No horizontal
  overflow (`scrollWidth=1440`).
- The page has one `name="q"` field because the masthead search is suppressed while the hero
  search is present.
- With JavaScript disabled, the native disclosure opens and exposes all 8 remaining cards.

## Verification

Focused commands and final results:

```bash
/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/ingest/test_cms.py tests/app/test_cms_home.py \
  tests/backoffice/test_cms_routes.py -q
# 110 passed

/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/backoffice/test_cms_home.py tests/backoffice/test_cms_editor_roundtrip.py \
  tests/backoffice/test_editor_usability.py tests/app/test_cms_reads.py \
  tests/ingest/test_cms_storage.py tests/test_legibility_assets.py -q
# 73 passed after the one CMS home card-markup assertion was updated

/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/app/test_cms_comparisons.py tests/app/test_cms_evidence_labels.py \
  tests/app/test_cms_multiseries.py tests/app/test_cms_reads.py \
  tests/backoffice/test_cms_service.py tests/backoffice/test_cms_multiseries_routes.py -q
# 94 passed

/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/app/test_card_create.py tests/app/test_home_composition.py \
  tests/backoffice/test_editorial.py -q
# 65 passed

/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/app/test_app_shell.py tests/app/test_navigation.py \
  tests/test_legibility_assets.py -q
# 43 passed

/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m ruff check app ingest backoffice tests
# All checks passed
```

## Pending for the controller

- Publish the candidate `inicio` body through the approved live CMS operation and refresh the
  CMS refs manifest if that manifest carries the homepage composition. This branch does not
  publish or mutate production.
- Run the controller's full-suite gate on the exact committed SHA.
- Human screen-reader acceptance and the final live visual check remain separate gates.
