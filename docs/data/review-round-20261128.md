# Review-round interfaces and release boundaries

This guide describes the implementation candidate from the external-review round. It does not assert that the candidate, content proposal or proxy configuration is installed. Read the current `HANDOFF.md` and owner roadmap for acceptance and deployment state.

## Reader values

Normal readings retain at most four significant figures. Cards may use an explicitly named scale, such as millions of inhabitants or billions of euros. The stored multiplier is accounted for once, so a source already in millions is not multiplied again.

The table's `Valor original` disclosure offers the localized exact value and source token. It is shared by primary, calculated, Caderno and CMS chart tables. Calculations, coordinates and source evidence are not rounded by this presentation boundary. Source status and the Prumo-calculated variation have separate positions.

INE attribution is completed from the actual series title, reference period and native code in the presentation layer. Original source templates and receipts remain unchanged. The series page distinguishes the original retained collection from a later confirmation of identical values; a shortcut confirmation is not a new independent sample.

## Discovery and time coverage

Catalogue search has reviewed aliases, deterministic relevance and a Portugal preference when no explicit geography overrides it. Family choices distinguish source, definition, frequency, adjustment, base year and multiplier. Theme results and full search show actual served coverage.

Caderno and CMS charts offer an explicit temporal-coverage choice. Existing addresses and published documents retain common periods by default. `cobertura=all` uses original observations on a sparse calendar without interpolation. It is refused for annual transformations and bounded 15-minute charts when unsupported. Applying the proposed annual-normalization recovery deliberately returns to common coverage.

Caderno remains a reader tool with URL-based state. It does not change the published comparison. Comparison examples are selected through the CMS, not another hard-coded analysis list.

## Export formats

Existing `.csv` addresses keep their legacy default, including the metadata footer. The new UI links explicitly select rectangular output. All options remain GET/HEAD and no-store.

| Query | Delimiter | Decimal | UTF-8 BOM | Metadata |
|---|---|---|---|---|
| none or `formato=legacy` | Semicolon | Dot | Yes | Existing footer |
| `formato=tabela` | Comma | Dot | No | Separate JSON |
| `formato=pt` | Semicolon | Comma | Yes | Separate JSON |
| `formato=metadados` | JSON | Not applicable | No | Columns, row count, periods, formats, notes and precision warning |

For example, `/series/ine.population.PT.csv?formato=tabela` contains only a header and rectangular records. `/series/ine.population.PT.csv?formato=metadados` describes that export. The same contract applies under `/calculadas/` and the `/dados` mount.

The PT option is a locale-specific CSV contract, not a claim that a particular Excel version has been tested. Spreadsheet import can change periods into dates and limit numeric precision. Import period and value as text when exact tokens matter. A real Excel-PT acceptance remains pending.

## Optional authored homepage

The page editor supports `compact`, `initial_cards` and hero search. These fields are optional; old canonical document bodies do not acquire them on read. Extra cards remain in a native disclosure, reachable without JavaScript. The title is the primary series link; the Caderno action stays separate without nested anchors.

The proposed body is in `docs/editorial/review-round-20261128.json`. Its homepage removes repeated hero buttons because search, navigation and the methodology section already provide those destinations. The composition is editable through the CMS, not a route-specific replacement. Owner drafts and the installed public homepage are not overwritten by a code deploy.

## Delimited content correction

`scripts/apply_cms_review.py` defaults to preflight and performs no editorial write unless `--apply` is explicitly supplied. The plan pins every target's published revision and canonical-body SHA-256. A changed publication, a different owner draft or an unknown document causes refusal. Already identical published/draft bodies are preserved without another publication. Save and publish retain their version comparisons and actor/reason audit.

The isolated acceptance publishes through the CMS service and reads each exact revision back. The browser additionally exercises the actual labelled create/save/preview/publish/withdraw forms. None of that authorizes a live publication.

Preflight against an authorized copy:

```bash
python -m scripts.apply_cms_review \
  --db /absolute/path/to/isolated.sqlite3 \
  --plan docs/editorial/review-round-20261128.json \
  --actor operator \
  --reason 'Review the proposed revisions'
```

A future live publication requires approval of the content package and a fresh successful preflight. Do not change the pinned hashes to force a conflict through. On a real partial failure, preserve the receipt and inspect the exact target instead of replaying a regenerated collection. Each attempted target stays in the receipt: `draft_saved` identifies a retained private revision; `published_unconfirmed` identifies a publication whose final readback failed. Both include exact versions/revision ids and leave `completed` false. A saved unpublished draft deliberately blocks automatic retries until the operator reconciles it through the editor; the helper never overwrites or discards it.

## Code and edge installation

The code candidate has no new schema migration. Public templates are also consumed by the Admin's static preview, so a later approved installation affects web and Admin. It does not require a worker restart. Preserve the existing worker identity/restart baseline and all data/history; the historical worker incident is a separate open gate.

`deploy/traefik-prumo-public.yml` is a proposed Prumo-only edge configuration, not a replacement for shared private-service middleware. App metadata cannot overcome the currently inherited edge noindex policy by itself. Confirm the canonical-address choice and diff the actual installed routers before applying any edge change. Admin and its authenticated proxy contract stay separate.

Only exact byte-versioned static assets receive long immutable caching. HTML, sitemap, CSV and private views are not given stale-while-revalidate. Published pages get resource-specific metadata; arbitrary selections, errors and private drafts do not become indexable.
