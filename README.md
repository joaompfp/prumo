# Prumo

Prumo is a public statistics tool for Portuguese, European and world data, with
publisher evidence and independently sampled verification. It runs at
[joao.date/dados](https://joao.date/dados/) and [cae.joao.date](https://cae.joao.date/).

The public site includes a searchable catalogue, published comparisons, thematic
pages and a stateless Caderno. The Caderno keeps up to twelve series in its URL
and plots up to six with explicit scales, frequencies and reviewed transformations.
Published pages, the homepage and comparisons are authored in the private CMS.

## Architecture and boundaries

| Component | Responsibility |
|---|---|
| `ingest/sources/`, `ingest/verifiers/` | Publisher collection and independent verification channels |
| `ingest/db.py`, `ingest/migrations/` | SQLite persistence, eligibility and versioned schema |
| `ingest/scheduler.py`, `ingest/cadence.py` | Scheduled collection and persisted retry state |
| `registry/core.yaml` | Native definitions, active roles and source permissions |
| `app/reads.py`, `app/cms_reads.py` | Public read models from one read-only snapshot |
| `app/main.py`, `app/templates/` | Server-rendered GET/HEAD public routes |
| `app/formatting.py`, `presentation/` | Reader precision, units, labels and operator text |
| `backoffice/`, `ingest/cms.py` | Authenticated editing, atomic publication and immutable revisions |
| `static/`, `assets/` | Pinned local Bootstrap/Tabler, fonts, SVG and modular ECharts |

The worker alone applies migrations. Public SQLite reads are strictly read-only,
including shared-memory handling, and only eligible verified observations are
served. The Admin is protected by Authelia plus a trusted-proxy contract. It can
write only editorial tables; saving a draft never edits statistical observations.
Preview is private and static. It deliberately uses SVG without executable scripts.

There is no React/SPA requirement, external CDN, visitor account, cookie or tracking.
Normal reader values use at most four significant figures; explicit scales and
original-value disclosures distinguish readable figures from exact publisher tokens.
Calculations, chart geometry and original exports retain full precision.

## Local setup

Python 3.12 is the image baseline. From a clean checkout:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt ruff
.venv/bin/python -m ingest --help
.venv/bin/python -m ingest.scheduler --help
```

The help commands do not fetch data. Start the public reader against an isolated,
schema-current SQLite database or a consistent online backup of an authorized store:

```bash
export PRUMO_DB_PATH="$HOME/.hermes/cache/scratch/prumo-local/prumo.sqlite3"
mkdir -p "$(dirname "$PRUMO_DB_PATH")"
.venv/bin/python -c 'import os; from ingest.db import open_db; db = open_db(os.environ["PRUMO_DB_PATH"]); db.close()'
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8080
```

Initialization above creates an empty local database and does not fetch or invent
statistics. `/healthz` reports process readiness. Data routes require verified
eligible observations; a missing/incompatible database returns 503, unknown or
unpublished content returns 404, malformed Caderno settings return a recoverable
400. Never initialize, migrate or copy a live database main file through a reader.

## Tests and lint

```bash
.venv/bin/python -m pytest tests -q
.venv/bin/ruff check app/ ingest/ presentation/ backoffice/ tests/
```

Default pytest selection excludes network tests. Browser tests require an installed
Chromium and the matching Playwright development dependency; hosted skips do not
establish browser acceptance. Use the actual CMS lifecycle and rendered text in
regression tests, not merely HTTP status or selected template names.

## Documentation and operation

- [Documentation map](DOCS_MAP.md)
- [Methodology and sampled-verification limits](docs/data/methodology.md)
- [Source catalogue and permissions](docs/data/sources.md)
- [CMS authoring and private preview](docs/data/cms.md)
- [Review-round interface and export contracts](docs/data/review-round-20261128.md)
- [Numerical display](docs/data/numeric-display.md)
- [Caderno](docs/data/notebook.md)
- [Operations and recovery](docs/data/operations.md)
- [Original-response manual refresh](docs/data/manual-refresh.md)
- [Current technical handoff](docs/superpowers/handoff/HANDOFF.md)

Production is on f0nix. Use its established `dc-web-*` aliases and verify live
mounts, exact image, recovery point and service-specific behavior. A UI-only release
updates public web and Admin's preview consumer, not ingestion. Operator CLI commands
must specify `--db /data/prumo.sqlite3 --raw-dir /data/raw` before the subcommand.
Do not run an independent writer alongside the scheduler.

Collection, sampled agreement, redistribution rights and operational acceptance are
separate gates. REN/FRED/OECD rights, DGEG definitions and the historical worker
incident are not resolved by a UI release. Refer to the dated handoff for evidence.
The retired dashboard and its DuckDB interfaces remain historical at the
`legacy-ui-final` tag; they are not the current runtime or public API.
