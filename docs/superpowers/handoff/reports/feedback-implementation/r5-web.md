# R5 web delivery: app metadata, sitemap and versioned asset cache

## Scope delivered

R5.1 app-level SEO and R5.3 local-asset version/cache contract, on the isolated
`feature/review-delivery` worktree from `8f94144`. The edge proxy rule for `X-Robots-Tag`
and the CSV export contract remain outside this delivery.

## R5.1 public metadata

- One canonical origin, `https://joao.date/dados`, is a code constant. Host,
  `X-Forwarded-Host`, `X-Forwarded-Proto` and `X-Forwarded-Prefix` never choose the
  canonical host or scheme. The cae alias keeps serving the same pages.
- Every public HTML page now carries a page-specific title, description, robots value,
  self-referencing canonical and Open Graph `type`, `site_name`, `locale`, `title`,
  `description` and `url`.
- Covered surfaces: the home page (legacy, CMS and neutral states), theme pages, series,
  calculated series, sources, methodology, the pages index, the comparisons index,
  published CMS pages, published CMS charts and published comparisons.
- A chart assigned to a comparison is canonical under `/comparar/{slug}`, including when
  the reader opens the same chart at `/graficos/{slug}`. Non-comparison CMS charts are
  canonical under `/graficos/{slug}`.
- `noindex, follow` is emitted in both the meta and `X-Robots-Tag` for the Caderno,
  catalogue searches and selections, unknown or draft CMS addresses, 400/404/503 pages
  and failed sitemap reads. CSV exports carry `X-Robots-Tag: noindex, follow`.
- The authenticated CMS preview emits `noindex, nofollow` in both the meta and the
  response header. Its static, script-free CSP is unchanged.

## R5.1 sitemap

- `GET/HEAD /sitemap.xml` builds the document inside one `read_db_readonly` snapshot.
  Eligibility SQL stays in `ingest/db.py`:
  - `public_sitemap_series`: active primary series from a redistributable source, joined
    explicitly to `served_observation` with `kind = 'fetched'`.
  - `public_sitemap_derived`: active calculated series whose base source is
    redistributable and whose `served_derived` values exist.
  - `cms_publication_times`: the stored `published` event time for the revision now
    public, not the document's draft update time.
- Listed addresses: home and the static editorial surfaces, themes that have served
  series, parseable published CMS pages, drawable published CMS charts, published
  comparisons under `/comparar`, eligible series and eligible calculated series.
- Excluded: unknown, draft, unpublished and unparseable CMS documents; charts that no
  longer render because a selected series is withheld or unavailable; cross-check,
  inactive and withheld series; duplicate comparison addresses.
- `lastmod` is `MAX(served fetched_at)` for a series, `MAX(served computed_at)` for a
  calculated series, and the current published revision's `published` event time for a
  CMS document. Static pages, the legacy home and any value that cannot be parsed as a
  stored date omit `lastmod` instead of using the clock.

## R5.3 asset version and cache contract

- New `app/assets.py` is the single helper used by the public app and the backoffice. The
  version is the first 12 hex characters of the SHA-256 of the actual file bytes.
- Public and Admin templates now version every local stylesheet, font preload, favicon,
  selection helper and the local chart bundle. The ECharts URL is produced by the same
  helper instead of a second manifest-only path.
- `VersionedStaticFiles` grants `Cache-Control: public, max-age=31536000, immutable` only
  when exactly one `v` parameter equals the current byte version. Unversioned, stale,
  full-hash and multi-valued versions receive `Cache-Control: no-cache`.
- HTML, CSV exports and sitemap responses receive `Cache-Control: no-store` through the
  existing security middleware. No stale-while-revalidate policy was added.
- Existing CSP values are unchanged. No CDN, inline execution, tracking or runtime
  network request was introduced. Admin CMS previews remain non-executable.

## Tests

Run from `/home/joao/projects/prumo-review-delivery` with
`/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest`.

- New focused contracts:
  - `tests/app/test_seo_metadata.py` 9 passed
  - `tests/app/test_sitemap.py` 3 passed
  - `tests/app/test_asset_cache.py` 3 passed
- Affected renderer and shell files:
  - `tests/app/test_public_ui.py tests/app/test_routes.py tests/app/test_navigation.py tests/app/test_app_workspace.py tests/app/test_app_shell.py` 89 passed
  - `tests/app/test_discovery_selection.py tests/app/test_comparisons.py tests/app/test_country_comparisons.py tests/backoffice/test_admin_ui.py tests/backoffice/test_tabler_ui.py` 119 passed
  - `tests/backoffice/test_cms_routes.py tests/backoffice/test_cms_home.py tests/app/test_seo_metadata.py tests/app/test_sitemap.py tests/app/test_asset_cache.py` 69 passed
  - `tests/app/test_analytical_pages.py` 15 passed with the browser acceptance case deselected
  - `tests/app/test_app_shell_layout.py tests/app/test_visual_identity.py tests/app/test_review_addresses.py tests/backoffice/test_admin_access.py` 105 passed
  - `tests/app/test_cms_evidence_labels.py tests/app/test_cms_multiseries.py tests/app/test_notebook_workspace.py` 40 passed
  - `tests/test_legibility_assets.py tests/test_typography.py tests/test_frontend_toolkit.py tests/app/test_visual_identity.py` 37 passed
  - `tests/test_docker_contract.py` 26 passed
- `ruff check app ingest backoffice tests`: all checks passed.

## Residuals

- The live `X-Robots-Tag: none` comes from the shared edge router; the controller owns
  that proxy change. The app now emits the matching index/noindex policy and metadata,
  but public indexation only becomes effective after the router update and activation.
- Font preload URLs and stylesheets are byte-versioned. The `@font-face` URLs inside
  `fonts.css` and `icons.css` remain relative and therefore revalidate with
  `Cache-Control: no-cache`; they are never served immutable. A dependency-aware CSS
  version would be needed to make the font files themselves immutable, which was left
  out to avoid a second cache-version contract.
- `/sitemap.xml` runs the public rendering checks for published CMS pages and charts so
  that a withdrawn chart cannot be listed. That makes the route heavier as the published
  corpus grows; it is deliberately not cached.
- Pre-existing failures at the base commit, verified unchanged at `8f94144`:
  - `tests/app/test_notebook.py::test_limits_and_malformed_values_are_the_generic_404`
  - `tests/app/test_notebook.py::test_head_only_serves_no_script_cookie_or_write`
  - `tests/app/test_interactive.py::test_series_payload_uses_the_same_periods_and_exact_tokens`
  - `tests/app/test_notebook_chart.py::test_malformed_chart_parameters_are_404_before_any_database_read`
- No full suite, browser loop, deployment, proxy edit or backoffice form change was run
  or made in this delivery.
