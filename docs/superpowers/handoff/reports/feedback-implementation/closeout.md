# Review round: local acceptance

The R0-R5 application candidate `1a2e13acf647c2f4cc2e796a7b5d2dc8af88a5e1` passed local acceptance on 29 November 2026. It is based on `406d1a72e13d595fd4f7293a945c29d963312e02`. This record is separate from the tested code. There was no install, CMS publication or proxy change.

## Executed checks

| Check | Result and scope |
|---|---|
| Full offline pytest suite from the clean detached candidate | 3,642 passed, 6 warnings, 1,122.21 seconds. JUnit contains 3,642 distinct cases with zero errors, failures or skips. The default marker excludes live publisher tests. |
| Focused rerun from the same commit | 61 passed, 1 warning. Includes mounted actions, rendered evidence, metadata, CSV and the CMS-plan safety checks. Ruff passed for `app/`, `ingest/`, `presentation/`, `backoffice/`, `tests/` and `scripts/apply_cms_review.py`. |
| Browser acceptance on an isolated production copy | 216 assertions passed. No console errors or off-origin requests. The service and populated editor cycle preserved the schema and the fingerprints of all 20 non-CMS tables. |
| Independent re-review | [Specification pass](reviews/closeout-spec.md), then [quality approval](reviews/closeout-quality.md) on the exact candidate. The earlier [scoped re-review](final-review.md) and its original failures remain available. |

The earlier CMS preservation check on the same snapshot covered eight comparison revisions and the homepage. All 26 unrelated documents, 44 existing revision rows and 89 existing audit rows matched. The matched-data check at runtime `b94f486` compared five chart coordinate/axis cases and three legacy CSV data-record sets with `406d1a7`; they matched. Those checks do not imply identical attribution metadata or request timestamps.

The original result files are retained in `/home/joao/reports/prumo-review-round-20261129/`. The test log `accepted-full.log` has SHA-256 `9c241e358bccc5f9afeb48904886d7ac9b34dd1f47f9d93204b1aac6f1d4a97a` and JUnit `accepted-full.xml` has SHA-256 `334e801bc19721ef7679c8174e462a9097e70a51b287118b4dbc4b2c7b223c18`. `browser-accepted/acceptance.json` has SHA-256 `321d3974dd8c67937d7776e4c19ec0d1df6bef6cdf8cf45d0a1b257f7a844109`. The first attempt to launch the exact-checkout browser harness lacked the checkout on its import path; the successful replay used that checkout explicitly. Earlier whole-suite receipts retain their own results.

## Release boundaries

Both public mounts served the previous homepage and returned a healthy readiness response during closeout. The f0nix deployment checkout is `391d12b`; it contains the report follow-up to installed runtime `acef14b`. Public web and backoffice remain on images `774d2bde` and `81edb4e1`, each with zero restarts. The worker remains on `8679a19d` with its two pre-existing restarts. Repository `main` and the deployed checkout are separate state.

A code-only release affects public web and static-preview backoffice. The branch has no new migration, worker release, CMS auto-publication or live edge change. Use the [operations runbook](../../../../data/operations.md) for a detached prebuild and rollback baseline before advancing the live bind-mounted checkout. Exact hosted CI, installed checks through both public mounts and real reader observation are still pending. `.github/workflows/ci.yml` runs on pushes to `main` or pull requests targeting it; pushing the candidate branch alone does not establish hosted CI.

The existing published revisions stay in place during a code-only release. The [pinned CMS proposal](../../../../editorial/review-round-20261128.json) needs its own approval and a fresh read-only preflight. The proposed homepage is visible in the [390px viewport](assets/home-390.png) and the [1440px viewport](assets/home-1440.png). Both images match the captures from the exact candidate byte for byte. The first mobile value and unit are in view; the period starts at the bottom of that viewport. These are previews from the isolated copy.

The public proxy still returns `X-Robots-Tag: none` on both mounts. Confirm `https://joao.date/dados/` as the canonical address before the separate Prumo-only indexing change. Keep `cae.joao.date` functional and keep private routes protected. Real Excel in Portuguese, human screen-reader acceptance, R6 and the worker incident remain open.
