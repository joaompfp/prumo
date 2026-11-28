"""Public addresses retain mount and request intent before opening a database."""
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.mark.parametrize("prefix", ["", "/dados"])
@pytest.mark.parametrize("path", ["/pesquisa", "/comparar", "/caderno", "/metodologia",
                                  "/paginas", "/series/ine.population.PT", "/temas/economy"])
def test_trailing_slash_is_a_local_redirect(prefix, path):
    client = TestClient(create_app("/does-not-exist"), base_url="https://joao.date",
                        follow_redirects=False)
    response = client.get(path + "/?q=infla%C3%A7%C3%A3o&s=ine.population.PT",
                          headers={"X-Forwarded-Prefix": prefix,
                                   "X-Forwarded-Host": "evil.example",
                                   "X-Forwarded-Proto": "http"})
    assert response.status_code == 308
    target = response.headers["location"]
    assert target == prefix + path + "?q=infla%C3%A7%C3%A3o&s=ine.population.PT"
    assert not urlparse(target).netloc


@pytest.mark.parametrize("query", ["janela=foo", "base=abc", "dia=2026-13-45",
                                    "escala=dupla&escala=comum"])
def test_malformed_chart_has_actionable_400_without_database(query):
    client = TestClient(create_app("/does-not-exist"))
    response = client.get("/caderno?s=ine.population.PT&" + query,
                          headers={"X-Forwarded-Prefix": "/dados"})
    assert response.status_code == 400
    assert "Rever configuração do Caderno" in response.text
    assert "/dados/caderno?s=ine.population.PT" in response.text
    assert response.headers["X-Robots-Tag"] == "noindex, follow"


def test_over_limit_recovery_retains_every_reference_for_deliberate_removal():
    client = TestClient(create_app("/does-not-exist"))
    query = "&".join(f"s=test.series{i}.PT" for i in range(13))
    response = client.get("/caderno?" + query)
    assert response.status_code == 400
    from html import unescape
    from html.parser import HTMLParser

    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.hrefs = []

        def handle_starttag(self, tag, attrs):
            values = dict(attrs)
            if tag == "a" and values.get("class") == "btn btn-primary":
                self.hrefs.append(unescape(values["href"]))

    links = Links()
    links.feed(response.text)
    target, = links.hrefs
    assert len(parse_qs(urlparse(target).query)["s"]) == 13
    assert target.startswith("/pesquisa?")


def test_unknown_trailing_path_stays_404():
    client = TestClient(create_app("/does-not-exist"), follow_redirects=False)
    assert client.get("/not-a-route/").status_code == 404
