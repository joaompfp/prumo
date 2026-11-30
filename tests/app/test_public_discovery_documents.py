import re

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

ORIGIN = "https://joao.date/dados"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "absent.sqlite3")))


@pytest.mark.parametrize("prefix", ["", "/dados"])
def test_llms_uses_public_canonical_links_without_reading_the_database(client, prefix):
    headers = {"X-Forwarded-Prefix": prefix, "X-Forwarded-Host": "other.invalid"}
    result = client.get("/llms.txt", headers=headers)
    assert result.status_code == 200
    assert result.headers["content-type"] == "text/plain; charset=utf-8"
    assert result.headers["cache-control"] == "no-store"
    assert result.headers["x-robots-tag"] == "noindex, follow"
    assert result.text.startswith("# Prumo\n\n> ")
    links = re.findall(r"\]\(([^)]+)\)", result.text)
    assert links and len(links) == len(set(links))
    assert all(link.startswith(ORIGIN + "/") for link in links)
    assert {f"{ORIGIN}/{path}" for path in ("pesquisa", "comparar", "metodologia", "sitemap.xml")} <= set(links)
    assert all("/admin" not in link for link in links)
    head = client.head("/llms.txt", headers=headers)
    assert head.status_code == 200 and head.content == b""
    assert head.headers["content-length"] == str(len(result.content))
    assert client.post("/llms.txt", headers=headers).status_code == 405


def test_robots_advertises_the_canonical_sitemap(client):
    result = client.get("/robots.txt")
    assert result.status_code == 200
    assert result.headers["content-type"] == "text/plain; charset=utf-8"
    assert result.text == f"User-agent: *\nAllow: /\n\nSitemap: {ORIGIN}/sitemap.xml\n"
    assert client.head("/robots.txt").content == b""
    assert client.post("/robots.txt").status_code == 405


def test_describedby_only_on_indexable_pages(client):
    result = client.get("/metodologia", headers={"X-Forwarded-Prefix": "/dados"})
    assert result.status_code == 200
    assert result.headers["link"] == f'<{ORIGIN}/llms.txt>; rel="describedby"; type="text/plain"'
    result = client.get("/nao-existe")
    assert result.status_code == 404
    assert result.headers["x-robots-tag"] == "noindex, follow"
    assert "link" not in result.headers
