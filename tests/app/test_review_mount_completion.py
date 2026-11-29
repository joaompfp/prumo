"""Every public action uses the same mount boundary as the rendered links."""
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from backoffice.cms import Cms
from tests.app.conftest import HICP


@pytest.mark.parametrize("prefix", ["", "/dados"])
def test_search_selection_handoff_retains_actual_asgi_mount(site_path, prefix):
    client = TestClient(create_app(str(site_path)), root_path=prefix,
                        base_url="https://joao.date", follow_redirects=False)
    response = client.get(f"/pesquisa?s={HICP}&acao=abrir", headers={
        "X-Forwarded-Host": "evil.example", "X-Forwarded-Proto": "http"})
    assert response.status_code == 303
    target = urlsplit(response.headers["location"])
    assert not target.netloc
    assert target.path == prefix + "/caderno"
    assert parse_qs(target.query)["s"] == [HICP]


@pytest.mark.parametrize("prefix", ["", "/dados"])
def test_published_home_alias_retains_actual_asgi_mount(site_path, prefix):
    cms = Cms(site_path, site_path)
    meta = cms.prepare_home(actor="fixture", note="preparar")
    cms.publish("page", "inicio", meta["version"], actor="fixture", note="publicar")
    client = TestClient(create_app(str(site_path)), root_path=prefix,
                        base_url="https://joao.date", follow_redirects=False)
    response = client.get("/paginas/inicio")
    assert response.status_code == 301
    assert response.headers["location"] == prefix + "/"


def test_exact_asgi_mount_root_preserves_query_without_database():
    client = TestClient(create_app("/does-not-exist"), root_path="/dados",
                        base_url="https://joao.date", follow_redirects=False)
    response = client.get("/dados?q=infla%C3%A7%C3%A3o")
    assert response.status_code == 308
    assert response.headers["location"] == "/dados/?q=infla%C3%A7%C3%A3o"


def test_root_path_trailing_slash_keeps_https_origin_and_encoded_query():
    client = TestClient(create_app("/does-not-exist"), root_path="/dados",
                        base_url="https://joao.date", follow_redirects=False)
    response = client.get("/dados/pesquisa/?q=infla%C3%A7%C3%A3o")
    assert response.status_code == 308
    assert response.headers["location"] == "/dados/pesquisa?q=infla%C3%A7%C3%A3o"
