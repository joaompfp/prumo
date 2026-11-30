"""The public Prumo site: server-rendered, read-only and progressively enhanced.

Every page reads through `ingest.db.read_db_readonly`, which opens the database strictly
read-only and refuses a schema that does not match this code (HTTP 503, like `ingest status`).
Only GET and HEAD are routed. Assets are local; the CSP forbids everything else.
"""
import logging
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from jinja2 import Environment, FileSystemLoader

from app import (
    addresses,
    assets,
    cms_comparisons,
    cms_reads,
    cms_routes,
    discovery_documents,
    discovery_selection,
    exports,
    interactive,
    navigation,
    notebook,
    notebook_chart,
    notebook_routes,
    reads,
    seo,
    sitemap,
)
from app import home as home_page
from app.addresses import mount_base as _base
from app.charts import chart_legend, chart_plot, chart_svg, line_chart, sparkline, two_series_chart
from app.formatting import format_count, format_date, format_datetime, format_period, format_value
from ingest.db import ReadOnlyOpenError, read_db_readonly
from presentation import MissingText
from presentation.notebook import text as notebook_text

BASE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = BASE_DIR / "templates"
STATIC_DIR = BASE_DIR.parent / "static"
DEFAULT_DB = "/data/prumo.sqlite3"
PAGE_METHODS = ["GET", "HEAD"]
# Retained for the backoffice preview context; the public header renders nav_model.
NAV = navigation.legacy_links()
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self' data:; "
                               "font-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # A rendered page can depend on publication, withdrawal and the mount prefix. It is
    # never stored; static files set their own exact-version policy in the mount below.
    "Cache-Control": "no-store",
}
# Only successful responses that actually carry a local executable asset get this; summaries,
# errors, exports and the backoffice keep the no-script policy above. The chart bundle and the
# small progressive selection enhancement share one policy: local source only, no attributes.
SCRIPT_CSP = (SECURITY_HEADERS["Content-Security-Policy"]
              + "; script-src 'self'; script-src-attr 'none'")
# The chart-only name is the installed contract used by the chart routes and their tests.
CHART_CSP = SCRIPT_CSP
# Indexable HTML points readers and agents at the one plain-text description of the site.
DESCRIBED_BY = f'<{seo.canonical_url("/llms.txt")}>; rel="describedby"; type="text/plain"'


log = logging.getLogger("prumo.app")


def _templates() -> Jinja2Templates:
    env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=True)
    env.globals.update(chart=line_chart, chart_two=two_series_chart, chart_svg=chart_svg,
                       chart_plot=chart_plot, chart_legend=chart_legend,
                       chart_js=interactive.asset_path(),
                       selection_js=assets.asset_url("js/selection.js"),
                       asset=assets.asset_url, default_meta=seo.PREVIEW_META,
                       spark=sparkline,
                       format_value=format_value, format_period=format_period,
                       format_datetime=format_datetime, format_date=format_date,
                       format_count=format_count, notebook_path=notebook.selection_path,
                       site_navigation=navigation.build_navigation,
                       notebook_copy=notebook_text("pt"))
    return Jinja2Templates(env=env)


def _render(templates: Jinja2Templates, request: Request, name: str, context: dict,
            status: int = 200, script: bool = False,
            meta: seo.PageMeta | None = None) -> HTMLResponse:
    base = _base(request)
    path = navigation.request_path(request)
    nav_model = navigation.build_navigation(
        path, base, getattr(request.app.state, "notebook_label", "Caderno"))
    if meta is None:
        meta = seo.error_meta(status) if status >= 400 else seo.DEFAULT_META
    elif status >= 400:
        # An error never advertises itself as indexable, whatever the caller prepared.
        meta = seo.noindex_meta(meta.title, meta.description)
    response = templates.TemplateResponse(request, name, {"base": base, "nav": NAV,
                                                          "nav_model": nav_model,
                                                          "path": path, "meta": meta,
                                                          **context},
                                          status_code=status)
    response.headers["X-Robots-Tag"] = meta.robots
    if meta.robots == seo.INDEX:
        response.headers["Link"] = DESCRIBED_BY
    if script:
        # One effective policy: the middleware setdefault leaves this explicit header alone.
        response.headers["Content-Security-Policy"] = CHART_CSP
    return response


def _read(request: Request, work):
    """Run a read function on a read-only handle; ReadOnlyOpenError becomes a 503 page."""
    return read_db_readonly(request.app.state.db_path, work)


def _csv_response(export: reads.CsvExport, format_code: str = "legacy", path: str = "") -> Response:
    return exports.response(export, format_code=format_code, path=path)


def create_app(db_path: str | None = None) -> FastAPI:
    app = FastAPI(title="Prumo", docs_url=None, redoc_url=None, openapi_url=None,
                  redirect_slashes=False)
    app.state.db_path = db_path or os.environ.get("PRUMO_DB_PATH") or DEFAULT_DB
    templates = _templates()
    app.state.notebook_label = notebook_text("pt").nav_label
    app.mount("/static", assets.VersionedStaticFiles(directory=STATIC_DIR), name="static")

    @app.middleware("http")
    async def headers(request: Request, call_next):
        target = addresses.canonical_redirect(request)
        response = (RedirectResponse(target, status_code=308) if target
                    else await call_next(request))
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if request.url.path == "/caderno":
            response.headers["X-Robots-Tag"] = "noindex, follow"
        # A cached page must not be reused across mount prefixes.
        vary = response.headers.get("Vary")
        if not vary:
            response.headers["Vary"] = "X-Forwarded-Prefix"
        elif "x-forwarded-prefix" not in vary.lower():
            response.headers["Vary"] = f"{vary}, X-Forwarded-Prefix"
        return response

    def unavailable(request: Request, exc: Exception):
        """503 for an unusable database: the reason belongs in the log, not on a public page
        (the exception string carries the database path and the schema versions)."""
        log.error("database unusable on %s: %s", request.url.path, exc)
        return _render(templates, request, "503.html", {}, status=503)

    def page(name: str, work, status: int = 200):
        """Decorator: read on a read-only handle, render `name`, 503 on an unusable database."""
        def route(request: Request):
            try:
                data = _read(request, work)
            except ReadOnlyOpenError as exc:
                return unavailable(request, exc)
            if data is None:
                return _render(templates, request, "404.html", {}, status=404)
            return _render(templates, request, name, {"page": data}, status=status)
        return route

    @app.api_route("/healthz", methods=PAGE_METHODS)
    def healthz():
        return {"status": "ok"}

    @app.api_route("/sitemap.xml", methods=PAGE_METHODS)
    def sitemap_xml(request: Request):
        """One read-only snapshot; only pages that answer 200 are listed."""
        try:
            body = _read(request, lambda db: sitemap.render(sitemap.build(db)))
        except ReadOnlyOpenError as exc:
            log.error("database unusable on %s: %s", request.url.path, exc)
            return PlainTextResponse(status_code=503,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        return Response(body, media_type="application/xml")

    @app.api_route("/llms.txt", methods=PAGE_METHODS)
    def llms_txt():
        """A static description for language models; no database, asset or auth read."""
        return Response(discovery_documents.llms_text(),
                        media_type="text/plain; charset=utf-8",
                        headers={"X-Robots-Tag": "noindex, follow"})

    @app.api_route("/robots.txt", methods=PAGE_METHODS)
    def robots_txt():
        """Crawling is allowed; the canonical sitemap is advertised from the fixed origin."""
        return Response(discovery_documents.robots_text(),
                        media_type="text/plain; charset=utf-8",
                        headers={"X-Robots-Tag": "noindex, follow"})

    # CSV routes first: `/series/{id}` would otherwise swallow the `.csv` suffix.
    @app.api_route("/series/{series_id}.csv", methods=PAGE_METHODS)
    def series_csv(request: Request, series_id: str, formato: str = "legacy"):
        if formato not in exports.FORMATS:
            return PlainTextResponse("Formato inválido.", status_code=400,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        try:
            export = _read(request, lambda db: reads.series_csv(db, series_id))
        except ReadOnlyOpenError as exc:
            log.error("database unusable on %s: %s", request.url.path, exc)
            return PlainTextResponse(status_code=503,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        if export is None:
            return PlainTextResponse("Série não publicada.", status_code=404,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        return _csv_response(export, formato, (_base(request) or
                             navigation.root_path_base(request)) + navigation.request_path(request))

    @app.api_route("/calculadas/{key:path}.csv", methods=PAGE_METHODS)
    def derived_csv(request: Request, key: str, formato: str = "legacy"):
        if formato not in exports.FORMATS:
            return PlainTextResponse("Formato inválido.", status_code=400,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        try:
            export = _read(request, lambda db: reads.derived_csv(db, key))
        except ReadOnlyOpenError as exc:
            log.error("database unusable on %s: %s", request.url.path, exc)
            return PlainTextResponse(status_code=503,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        if export is None:
            return PlainTextResponse("Série não publicada.", status_code=404,
                                     headers={"X-Robots-Tag": "noindex, follow"})
        return _csv_response(export, formato, (_base(request) or
                             navigation.root_path_base(request)) + navigation.request_path(request))

    @app.api_route("/", methods=PAGE_METHODS, response_class=HTMLResponse)
    def home(request: Request):
        """Legacy home until the first CMS publication; the CMS page thereafter."""
        try:
            plan = _read(request, lambda db: home_page.page(db))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        return _render(templates, request, plan.template, plan.context, status=plan.status,
                       script=plan.script,
                       meta=seo.home_meta(plan.template, plan.context, plan.status))

    @app.api_route("/temas/{code}", methods=PAGE_METHODS, response_class=HTMLResponse)
    def theme(request: Request, code: str, grupo: str = "", fonte: str = "",
              frequencia: str = "", pagina: str = "1"):
        page = reads.parse_page_number(pagina)
        try:
            data, cms_pages = _read(request, lambda db: (
                reads.theme(db, code, group=grupo, source=fonte, frequency=frequencia,
                            page=page),
                cms_reads.section_pages(db, code)))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        if data is None:
            return _render(templates, request, "404.html", {}, status=404)
        return _render(templates, request, "theme.html", {"page": data, "cms_pages": cms_pages},
                       meta=seo.theme_meta(data))

    @app.api_route("/series/{series_id}", methods=PAGE_METHODS, response_class=HTMLResponse)
    def series(request: Request, series_id: str, janela: str = "max", dia: str | None = None):
        try:
            data = _read(request, lambda db: reads.series_page(
                db, series_id, window=janela, day=dia))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        if data is None:
            return _render(templates, request, "404.html", {}, status=404)
        return _render(templates, request, "series.html", {"page": data},
                       script=data.chart_payload is not None, meta=seo.series_meta(data))

    @app.api_route("/calculadas/{key:path}", methods=PAGE_METHODS, response_class=HTMLResponse)
    def derived(request: Request, key: str):
        try:
            data = _read(request, lambda db: reads.derived_page(db, key))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        if data is None:
            return _render(templates, request, "404.html", {}, status=404)
        return _render(templates, request, "derived.html", {"page": data},
                       script=data.chart_payload is not None, meta=seo.derived_meta(data))

    @app.api_route("/pesquisa", methods=PAGE_METHODS, response_class=HTMLResponse)
    def search(request: Request, q: str = "", tema: str = "", grupo: str = "",
               fonte: str = "", frequencia: str = "", pagina: str = "1",
               familia: str = "", pais: str = ""):
        page = reads.parse_page_number(pagina)
        raw_refs = request.query_params.getlist("s")
        selection = discovery_selection.parse_references(raw_refs)
        previous_order = discovery_selection.parse_references(request.query_params.getlist("ordem"))
        if selection is None or previous_order is None:
            # The bound and the identifier syntax are checked before the read-only handle is
            # opened; the generic page never echoes the offending value.
            return _render(templates, request, "404.html", {}, status=404)
        duplicates = len(raw_refs) - len(selection)
        selection = discovery_selection.preserve_order(selection, previous_order)

        clear = request.query_params.get("limpar", "")
        if clear == "selecao":
            selection = ()
            duplicates = 0
        elif clear == "filtros":
            tema = grupo = fonte = frequencia = familia = pais = ""
            page = 1
        elif clear == "pesquisa":
            q = ""
            tema = grupo = fonte = frequencia = familia = pais = ""
            page = 1

        selection = discovery_selection.retire(
            selection, request.query_params.getlist("retirar"))
        # A chart group that outlived an unchecked current-page reference is pruned here, so
        # the handoff redirects to a canonical notebook instead of 404ing on a stale `g`.
        settings = discovery_selection.read_chart_settings(request.query_params, selection)
        if settings is None:
            return _render(templates, request, "404.html", {}, status=404)
        if clear == "selecao":
            settings = notebook_chart.ChartSettings()
        acao = request.query_params.get("acao", "")
        if acao in ("abrir", "pesquisar_caderno"):
            # The quick-search form submits both the query and the checked results here. A
            # notebook search is bounded exactly like the notebook address before any read;
            # an over-limit selection falls through to the catalogue recovery page instead.
            notebook_query = ""
            if acao == "pesquisar_caderno":
                notebook_query = notebook.parse_query(request.query_params.get("q", ""))
                if notebook_query is None:
                    return _render(templates, request, "404.html", {}, status=404)
            if len(selection) <= notebook.MAX_SELECTION:
                target = (f"{_base(request)}"
                          f"{notebook.selection_path(selection, notebook_query, chart=settings)}")
                if acao == "pesquisar_caderno":
                    target = f"{target}#pesquisa"
                return RedirectResponse(target, status_code=303)

        def discover(db):
            data = reads.search_page(
                db, q, theme=tema, group=grupo, source=fonte, frequency=frequencia,
                page=page, selection=selection, duplicate_count=duplicates,
                family=familia, geography=pais)
            visible = {row.id for row in data.rows}
            related = tuple(row for group in cms_comparisons.index(db).groups
                            for row in group.rows if visible.intersection(row.series_ids))
            return data, related[:6]

        try:
            data, related = _read(request, discover)
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        return _render(templates, request, "search.html", {
            "page": data, "related": related,
            "chart_fields": discovery_selection.chart_form_params(settings),
        }, script=bool(data.rows),
            meta=seo.search_meta(data, indexable=not request.query_params))

    @app.api_route("/fontes", methods=PAGE_METHODS, response_class=HTMLResponse)
    def sources(request: Request):
        try:
            data = _read(request, lambda db: reads.sources_page(db))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        return _render(templates, request, "sources.html", {"page": data},
                       meta=seo.sources_meta(data))

    @app.api_route("/metodologia", methods=PAGE_METHODS, response_class=HTMLResponse)
    def methodology(request: Request):
        return _render(templates, request, "methodology.html", {},
                       meta=seo.methodology_meta())

    @app.api_route("/comparar", methods=PAGE_METHODS, response_class=HTMLResponse)
    def comparisons_index(request: Request, q: str = "", tema: str = ""):
        try:
            data = _read(request, lambda db: cms_comparisons.index(db, query=q, theme=tema))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        return _render(templates, request, "compare_index.html", {"page": data},
                       meta=seo.comparisons_meta(indexable=not request.query_params))

    @app.api_route("/comparar/paises/{slug}", methods=PAGE_METHODS,
                   response_class=HTMLResponse)
    def country_comparison(request: Request, slug: str):
        """Keep old country bookmarks while the CMS owns the canonical comparison."""
        try:
            data = _read(request, lambda db: cms_comparisons.public_chart(db, slug))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        if data is None or data.comparison_group != "countries":
            return _render(templates, request, "404.html", {}, status=404)
        return RedirectResponse(f"{_base(request)}/comparar/{slug}", status_code=301)

    @app.api_route("/comparar/{slug}", methods=PAGE_METHODS, response_class=HTMLResponse)
    def comparison(request: Request, slug: str):
        """Display the operator's published revision; URL settings cannot override it."""
        try:
            data = _read(request, lambda db: cms_comparisons.public_chart(db, slug))
        except ReadOnlyOpenError as exc:
            return unavailable(request, exc)
        if data is None:
            return _render(templates, request, "404.html", {}, status=404)
        return _render(templates, request, "cms_chart.html", {"page": data},
                       script=data.chart_payload is not None,
                       meta=seo.cms_chart_meta(data, seo.chart_path(data)))

    cms_routes.add_routes(app, templates=templates, render=_render, unavailable=unavailable)
    notebook_routes.add_routes(app, templates=templates, render=_render, unavailable=unavailable)

    @app.exception_handler(MissingText)
    def missing_reader_text(request: Request, exc: MissingText):
        """A code with no catalogue text is an operator fault, not a reader's: serve the
        same 503 page as an unusable database, but log the code so the gap can be fixed."""
        log.error("MissingText on %s: %s", request.url.path, exc)
        return _render(templates, request, "503.html", {}, status=503)

    @app.exception_handler(sqlite3.OperationalError)
    def unusable_database(request: Request, exc: sqlite3.OperationalError):
        """Right schema version but a view or table this code expects is missing."""
        log.exception("unusable database on %s", request.url.path)
        return _render(templates, request, "503.html", {}, status=503)

    @app.exception_handler(404)
    def not_found(request: Request, exc):
        return _render(templates, request, "404.html", {}, status=404)

    return app


app = create_app()
