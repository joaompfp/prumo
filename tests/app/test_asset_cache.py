"""Content-versioned local assets and the cache contract that depends on those versions.

Every HTML reference carries a version taken from the bytes actually on disk. The static
server grants `immutable` only when the URL version equals the current bytes; an unversioned
or stale address stays revalidating. HTML itself is never stored, so a reader never receives
a cached draft, a withdrawn value or another mount's page.
"""
import hashlib
from pathlib import Path

from tests.app.conftest import DERIVED, HICP

ROOT = Path(__file__).resolve().parents[2]
IMMUTABLE = "public, max-age=31536000, immutable"


def _digest(path: str) -> str:
    return hashlib.sha256((ROOT / "static" / path).read_bytes()).hexdigest()[:12]


def test_rendered_local_assets_carry_their_actual_byte_version(client):
    home = client.get("/").text
    for path in (
        "css/prumo.css",
        "css/app-shell.css",
        "css/chart-inspector.css",
        "css/discovery.css",
        "css/workspace.css",
        "vendor/bootstrap/bootstrap-subset.css",
        "images/prumo/favicon.svg",
        "fonts/prumo/lato-regular.woff2",
        "fonts/prumo/lato-semibold.woff2",
    ):
        assert f"/static/{path}?v={_digest(path)}" in home, path

    series = client.get(f"/series/{HICP}").text
    assert f"/static/js/prumo-charts.min.js?v={_digest('js/prumo-charts.min.js')}" in series
    assert f"/static/js/selection.js?v={_digest('js/selection.js')}" not in series

    catalogue = client.get("/pesquisa?q=desemprego").text
    assert f"/static/js/selection.js?v={_digest('js/selection.js')}" in catalogue
    assert f"/static/js/prumo-charts.min.js?v={_digest('js/prumo-charts.min.js')}" not in catalogue

    derived = client.get(f"/calculadas/{DERIVED}").text
    assert f"/static/js/prumo-charts.min.js?v={_digest('js/prumo-charts.min.js')}" in derived


def test_static_cache_is_immutable_only_for_the_current_exact_version(client):
    for path in ("css/prumo.css", "fonts/prumo/lato-regular.woff2",
                 "images/prumo/favicon.svg", "js/selection.js",
                 "js/prumo-charts.min.js"):
        digest = _digest(path)
        versioned = client.get(f"/static/{path}?v={digest}")
        assert versioned.status_code == 200, path
        assert versioned.headers["cache-control"] == IMMUTABLE, path

        stale = client.get(f"/static/{path}?v=000000000000")
        assert stale.status_code == 200, path
        assert stale.headers["cache-control"] != IMMUTABLE, path

        unversioned = client.get(f"/static/{path}")
        assert unversioned.status_code == 200, path
        assert unversioned.headers["cache-control"] != IMMUTABLE, path

        full_hash = hashlib.sha256((ROOT / "static" / path).read_bytes()).hexdigest()
        exact_full = client.get(f"/static/{path}?v={full_hash}")
        assert exact_full.headers["cache-control"] != IMMUTABLE, path

    # The served bytes are the committed bytes; a cache key never changes the payload.
    body = (ROOT / "static" / "css" / "prumo.css").read_bytes()
    assert client.get(f"/static/css/prumo.css?v={_digest('css/prumo.css')}").content == body


def test_html_pages_are_never_cached_and_carry_no_swr(client):
    for path in ("/", "/fontes", f"/series/{HICP}", "/nao-existe",
                 "/pesquisa?q=inflacao"):
        headers = client.get(path).headers
        cache_control = headers["cache-control"]
        assert "no-store" in cache_control, path
        assert "max-age" not in cache_control, path
        assert "stale-while-revalidate" not in cache_control, path
