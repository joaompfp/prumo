# Spec review: R2/R4/R5 aggregate `070361f`

Status: **REQUEST_CHANGES**

Scope: read-only review of `406d1a7..070361f` against the R2, R4 and R5 acceptance in
`docs/superpowers/plans/2026-11-28-review-driven-roadmap.md`, using the scoped tests named in
the task. R0/R1/R3 were not re-opened. No source files were modified.

Mandatory tests:

```
/home/joao/projects/prumo-pipeline/.venv-ci/bin/python -m pytest \
  tests/app/test_review_discovery.py tests/app/test_tabular_exports.py \
  tests/app/test_seo_metadata.py tests/app/test_sitemap.py \
  tests/app/test_asset_cache.py tests/app/test_cms_home.py -q
# 44 passed
```

## Blocking findings

### B1. R2.1: searching `emprego` ranks `desemprego` first; `employment` is not normalised

`app/discovery.py:19-23` maps `unemployment` to `desemprego` but has no
`employment`/`emprego` entry. `app/reads.py:1129-1131` matches every query term as a raw
substring of the whole haystack, so `emprego` matches `desemprego`. `app/discovery.py:49-54`
then gives both rows the same title-quality score because both titles contain the substring;
the final `sort_key(family_title)` puts `Taxa de desemprego` before `Taxa de emprego`.

Probe with catalogue rows `unemployment_rate.PT.M` and `worldbank_employment_rate.PT.A`
(the titles are `Taxa de desemprego - Portugal` and `Taxa de emprego - Portugal`):

- `search_page(db, "emprego")` returned `['Taxa de desemprego - Portugal',
  'Taxa de emprego - Portugal']`.
- `search_page(db, "employment")` returned the same order; `terms("employment")` is
  `('employment',)`, not the Portuguese term.

This contradicts R2.1's reviewed `emprego`/`desemprego` vocabulary and "sem
correspondências excessivas": a search for employment must not present unemployment as the
more relevant title match. Exact-word/title relevance must distinguish the two, and the
English spelling needs an explicit alias.

### B2. R2.2/R2.1: distinct families can render identical labels, and coverage is absent outside the family filter

`discovery.family_key()` includes `seasonal_adjustment`, `base_year` and `multiplier`, but
the reader-facing family label at `app/reads.py:1265-1267` only shows family title, source,
frequency, base unit and count. `app/templates/_series_results.html:25-30` likewise shows
source, collection and coverage but no seasonal adjustment, base year or multiplier.

Probe with two rows sharing family/source/frequency/unit but differing only in
`seasonal_adjustment` produced two different keys with byte-identical labels:

```
Taxa de variação homóloga do IHPC · INE - Instituto Nacional de Estatística · Mensal · % (1 série)
Taxa de variação homóloga do IHPC · INE - Instituto Nacional de Estatística · Mensal · % (1 série)
```

The reader cannot choose the intended variant, which contradicts R2.2 "Famílias distinguem
... ajuste" and "Abrir família revela ... variantes".

The same boundary is behind the coverage gap: `app/reads.py:1274-1277` fills
`coverage_text` only when `familia` is already in the request. A default catalogue or query
result with repeated-looking titles therefore shows source, frequency and unit but no
coverage, contrary to R2.1 "Séries aparentemente repetidas mostram fonte, frequência, unidade
e cobertura". A probe with two same-title rows left both `coverage_text` values empty until
`family=` was supplied.

### B3. R2 CMS coverage: the cross-field 422 is not associated with the coverage control

`ingest/cms.py:363-367` rejects `coverage="all"` with a derived key, a non-original frequency
or a transformation in a model-level validator, so Pydantic reports an empty location.
`backoffice/cms_forms.py:733-737` turns that into the generic sentence "Campo não tem o
formato esperado.", and `backoffice/cms_forms.py:857-872` has no inference that would map it
to `coverage`; `_dom_field` never receives "coverage" for this error.

Probe with a chart body using `coverage="all"` and `transform="base100"`:

- `validate_document("chart", body)` raised `FormError(field=None, anchor=None, msg="Campo
  não tem o formato esperado.")`.
- `form_error_view("chart", fields, exc, create=False, action="save")` returned
  `field=None, anchor=None`.

The operator sees a top-level alert and the fields are preserved, but the
`chart-coverage` select has no `aria-invalid` or field error. That fails the R3.2-style
requirement that a 422 opens the corresponding form and associates errors with controls, and
leaves the new R2 coverage field without a usable recovery path for the exact combination the
contract deliberately rejects.

### B4. R5.1: invalid CSV formats return a 400 without `X-Robots-Tag: noindex`

`app/main.py:180-181` and `app/main.py:196-197` pre-check `formato` and return a bare
`PlainTextResponse("Formato inválido.", status_code=400)` before `exports.response()` can add
its noindex header. `exports.py:42-44` has the header, but these routes never reach it.

Probe against the fixture app:

```
/series/ine.hicp_yoy.PT.csv?formato=invalid  400  x-robots=None  cache=no-store
/calculadas/anything.csv?formato=invalid     400  x-robots=None  cache=no-store
```

R5.1 requires errors to keep their own noindex policy, and the R5 report claims CSV responses
carry `noindex, follow`. The 404/503 branches of the same routes do; the 400 branch does not.

## Confirmed / accepted

- **R2 family identity:** `family_key()` includes source, family, frequency, unit, multiplier,
  base year and seasonal adjustment, and excludes geography (probe and unit test). Family and
  country filters, stable Portuguese sort order, selection handoff and batch fields are
  present; `app/discovery_selection.py` is untouched by the aggregate.
- **R2 sparse coverage:** `coverage=all` routes A/S/Q/M/D selections through the sparse
  calendar; the probe produced a three-period union with an explicit missing cell, while
  `common` stayed at two rows. A transformed/annual combination with `coverage=all` is
  explicitly refused. `ChartSettings.params()` omits the default `common`, preserving old
  Caderno links.
- **R2 CMS examples/coverage:** examples are read from published eligible CMS comparison
  revisions, drafts are excluded, `notebook_example` and `coverage` are stored/edited through
  the CMS, and the empty notebook explains twelve/six. Comparison search filters exist.
- **R4:** `PageDocument.initial_cards` (1..12, absent by default), `PageDocument.compact` and
  `HeroBlock.search` are optional and `canonical_body(exclude_unset=True)` preserves older
  bodies (probe: absent fields stay absent). The editor/create/add/recovery paths carry the
  fields; `initial_cards` recovery keeps `valor inválido`, `compact` and the expected version
  and writes nothing. The public card renderer uses the label as the main series link, keeps
  value/unit/period/status/derived/spark/source/collection, keeps one `Criar caderno`, has no
  nested anchors, and renders remaining cards in a native `<details>`; older revisions keep
  the full grid. The candidate body, screenshots, measurements and isolated acceptance DB are
  present in `feedback-implementation/r4-home.md`/`r4-home/`; the shared acceptance DB still
  serves its older home body, so the candidate is not live.
- **R5 metadata/sitemap:** canonical origin is fixed at `https://joao.date/dados` and ignores
  forwarded host/proto; route-specific titles, descriptions, robots and Open Graph are
  emitted; query, notebook, preview and error paths are noindex. Sitemap uses stored
  series/receipt, derived computation and CMS publication times, excludes drafts, inactive,
  cross-check and withheld content, deduplicates comparison addresses and omits ungrounded
  `lastmod`. The CMS home/chart publication and comparison canonical paths are covered.
- **R5 assets/exports:** all public and admin static references use the byte-hash helper;
  immutable cache is granted only for an exact single current `v`, with stale, unversioned,
  full-hash and multi-valued requests revalidating. HTML, CSV and sitemap responses are
  no-store. Table/PT/legacy formats and separate metadata JSON meet the delimiter, decimal,
  BOM, precision and footer requirements; legacy remains the default; invalid formats are
  rejected. The Admin CSP remains script-free and the preview keeps its narrower policy.

## Files reviewed

`app/discovery.py`, `app/reads.py` (search/family/coverage paths), `app/cms_comparisons.py`,
`app/notebook.py`, `app/notebook_chart.py`, `app/calendar_notebook.py`,
`app/templates/search.html`, `app/templates/_series_results.html`,
`app/templates/_notebook_settings.html`, `app/templates/notebook.html`,
`app/templates/_cms_blocks.html`, `app/templates/cms_home.html`, `app/templates/base.html`,
`app/templates/_site_header.html`, `app/cms_reads.py`, `app/home.py`, `app/seo.py`,
`app/sitemap.py`, `app/assets.py`, `app/exports.py`, `app/main.py`,
`backoffice/cms_forms.py`, `backoffice/cms_routes.py`, `backoffice/app.py`,
`ingest/cms.py`, `ingest/db.py` (sitemap/source gates), `presentation/catalog/pt.py`,
`presentation/__init__.py`, the R4 report/candidate evidence and the six scoped test files.
