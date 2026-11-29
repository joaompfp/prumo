"""Public route for the indicator notebook.

Registered by `app.main.create_app` next to the other thin public routes, so the notebook
shares the shell, mount prefix, security headers and 503 policy. Only GET and HEAD are routed;
a malformed or over-limit address returns 400 with bounded selection recovery.
Unknown or unpublished content retains the generic 404 policy.
"""
from fastapi import Request
from fastapi.responses import HTMLResponse

from app import addresses, cms_comparisons, notebook, notebook_chart, seo
from ingest.db import ReadOnlyOpenError, read_db_readonly

PAGE_METHODS = ["GET", "HEAD"]


def add_routes(app, *, templates, render, unavailable) -> None:
    """Add `/caderno` to `app`.

    `render` is the public `_render(templates, request, name, context, status=..., meta=...)`
    function and `unavailable` the 503 handler owned by `app.main`; passing them keeps this
    module free of a second template loader or a second error policy. The response carries the
    notebook's noindex header and the matching robots meta from the prepared page metadata.
    """

    def noindex(response):
        response.headers["X-Robots-Tag"] = "noindex, follow"
        return response

    def load(request: Request, work):
        """(data, None) or (None, a 503 response): one read-only snapshot per request."""
        try:
            return read_db_readonly(request.app.state.db_path, work), None
        except ReadOnlyOpenError as exc:
            return None, unavailable(request, exc)

    @app.api_route("/caderno", methods=PAGE_METHODS, response_class=HTMLResponse)
    def notebook_page(request: Request):
        selection = notebook.parse_selection(request.query_params.getlist("s"))
        query = notebook.parse_query(request.query_params.get("q", ""))
        if selection is None or query is None:
            refs, recovery = addresses.notebook_recovery(request)
            return noindex(render(templates, request, "400.html", {
                "recovery_path": recovery, "retained_count": len(refs),
            }, status=400, meta=seo.notebook_error_meta()))
        # Chart parameters are bounded and validated before the read-only handle is opened:
        # repeated singleton parameters, a malformed day and an over-limit group are addresses
        # this page does not serve, not a reason to touch the database.
        chart_values = {name: request.query_params.getlist(name)
                        for name in notebook_chart.PARAM_NAMES}
        settings = notebook_chart.parse_settings(chart_values, selection)
        if settings is None:
            refs, recovery = addresses.notebook_recovery(request)
            return noindex(render(templates, request, "400.html", {
                "recovery_path": recovery, "retained_count": len(refs),
            }, status=400, meta=seo.notebook_error_meta()))
        result, failure = load(request, lambda db: (notebook.page(
            db, selection, query, chart_settings=settings),
            cms_comparisons.notebook_examples(db) if not selection else ()))
        if failure is not None:
            return noindex(failure)
        assert result is not None
        data, examples = result
        selection_script = bool(data.query and data.results)
        return noindex(render(templates, request, "notebook.html", {"page": data, "examples": examples},
                              script=data.chart_panel.chart_payload is not None
                              or selection_script,
                              meta=seo.notebook_meta(data.copy.title)))
