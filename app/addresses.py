"""Mount-safe public address normalization and bounded request recovery.

Only the already validated local mount prefix participates in redirects. Forwarded
hosts and schemes never determine a destination, so a relative Location keeps TLS.
"""
from urllib.parse import quote

from starlette.requests import Request
from starlette.routing import Match

from app import navigation, notebook
from presentation.web import mount_prefix


def mount_base(request: Request) -> str:
    """One validated mount contract for rendered links and action redirects."""
    return mount_prefix(request) or navigation.root_path_base(request)


def canonical_redirect(request: Request) -> str | None:
    """Remove a trailing slash only if the resulting application route exists."""
    path = request.scope.get("path", "/")
    root = str(request.scope.get("root_path") or "").rstrip("/")
    if root and path == root:
        query = request.scope.get("query_string", b"").decode("ascii", errors="replace")
        return root + "/" + ("?" + query if query else "")
    if root and path.startswith(root + "/"):
        path = path[len(root):]
    if path == "/" or not path.endswith("/"):
        return None
    candidate = path.rstrip("/")
    if not candidate.startswith("/") or "//" in candidate or "\\" in candidate:
        return None
    scope = {**request.scope, "path": candidate, "root_path": ""}
    if not any(route.matches(scope)[0] == Match.FULL for route in request.app.routes):
        return None
    base = mount_base(request)
    target = base + quote(candidate, safe="/-._~")
    query = request.scope.get("query_string", b"").decode("ascii", errors="replace")
    return target + ("?" + query if query else "")


def notebook_recovery(request: Request) -> tuple[tuple[str, ...], str]:
    """Retain bounded valid references without interpreting invalid chart settings."""
    raw = request.query_params.getlist("s")
    # A recovery page is not a second unbounded request body parser.
    valid: list[str] = []
    for value in raw[:48]:
        parsed = notebook.parse_selection([value])
        if parsed and value not in valid:
            valid.append(value)
    if len(valid) <= notebook.MAX_SELECTION:
        refs = tuple(valid)
        return refs, notebook.selection_path(refs)
    # The catalogue accepts a larger pending selection and lets the reader remove
    # items deliberately; do not silently discard the thirteenth series.
    from app.discovery_selection import build_address
    return tuple(valid), build_address("/pesquisa", [("s", value) for value in valid])
