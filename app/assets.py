"""One content-versioned address for every local static asset.

The version is the SHA-256 of the bytes on disk, so a page can safely name an immutable
asset only while that address still identifies those exact bytes. Templates and both apps
use `asset_url`; the mounted static server uses `VersionedStaticFiles` with the same
helper, so a stale or missing version is served revalidating, never immutable.
"""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, quote

from starlette.staticfiles import StaticFiles

STATIC_ROOT = Path(__file__).resolve().parent.parent / "static"
VERSION_LENGTH = 12
IMMUTABLE_CACHE = "public, max-age=31536000, immutable"
REVALIDATE_CACHE = "no-cache"


def _relative(path: str) -> str | None:
    """A clean path below the static root, or None for anything else."""
    value = path.strip().lstrip("/")
    if value.startswith("static/"):
        value = value[len("static/"):]
    if not value or value.startswith("../") or ".." in value.split("/") or "\\" in value:
        return None
    return value


def _file(path: str) -> Path | None:
    relative = _relative(path)
    if relative is None:
        return None
    root = STATIC_ROOT.resolve()
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None


@lru_cache(maxsize=512)
def content_sha256(path: str) -> str | None:
    """The full SHA-256 of one static file, or None when it does not exist."""
    file = _file(path)
    if file is None:
        return None
    return sha256(file.read_bytes()).hexdigest()


def content_version(path: str) -> str | None:
    """The short URL version derived from the current bytes."""
    digest = content_sha256(path)
    return digest[:VERSION_LENGTH] if digest else None


def asset_url(path: str) -> str:
    """`/static/<clean path>?v=<byte version>`, or the bare path when it is unknown.

    Accepts both `css/prumo.css` and `/static/css/prumo.css`; the returned value always
    starts at the mount root so a template only prepends its validated base.
    """
    relative = _relative(path)
    if relative is None:
        return path if path.startswith("/") else "/" + path
    url = "/static/" + quote(relative, safe="/-._~")
    version = content_version(relative)
    return f"{url}?v={version}" if version else url


class VersionedStaticFiles(StaticFiles):
    """Static files with a cache policy that depends on the exact URL version."""

    async def get_response(self, path: str, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            supplied = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            offered = supplied.get("v", [])
            current = content_version(path)
            if current is not None and offered == [current]:
                response.headers["Cache-Control"] = IMMUTABLE_CACHE
            else:
                response.headers["Cache-Control"] = REVALIDATE_CACHE
        return response
