"""Review-round completion regressions.

Two findings stay pinned here: a theme block must reject an invalid, unknown or repeated
code at the select the operator actually used (blank selects before it included), and the
nav-reachable legacy editorial pages must speak PT-PT while keeping stored instants exact.
"""
import re

import pytest

from backoffice.editorial import Editorial
from tests.backoffice.test_cms_routes import ORIGIN, page_create, page_form
from tests.backoffice.test_cms_routes import Env as CmsEnv
from tests.backoffice.test_editorial import Env as EditorialEnv


def _editor_version(client, slug="precos"):
    html = client.get(f"/cms/page/{slug}").text
    match = re.search(r'name="version" value="(\d+)"', html)
    assert match is not None
    return int(match.group(1))


def _save_themes(client, themes, *, title="TEMAS MANTIDOS"):
    return client.post("/cms/page/precos/save", headers=ORIGIN, data=page_form(
        _editor_version(client), title=title,
        blocks=[{"type": "themes", "title": title, "themes": themes}]))


def _select(html: str, position: int) -> str:
    match = re.search(
        rf'<select[^>]*id="block-theme-0-{position}".*?</select>', html, re.S)
    assert match is not None
    return match.group(0)


def _assert_untouched(env, version):
    meta = env.meta("page", "precos")
    assert meta is not None and meta["version"] == version
    assert len(env.revisions("page", "precos")) == 1
    stored = env.client().get("/cms/page/precos").text
    assert 'value="Preços no consumidor"' in stored


@pytest.mark.parametrize(("themes", "bad", "message"), [
    (["economy", "", "not-a-theme!"], 2, "não é uma referência de registo"),
    (["economy", "", "unknown-theme"], 2, "tema desconhecido: unknown-theme"),
    (["economy", "", "economy"], 2, "não repita um tema"),
    (["economy", "economy"], 1, "não repita um tema"),
])
def test_theme_errors_mark_the_submitted_slot(tmp_path, themes, bad, message):
    env = CmsEnv(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    version = _editor_version(c)

    refused = _save_themes(c, themes)

    assert refused.status_code == 422
    assert f'id="block-theme-0-{bad}" aria-invalid="true"' in refused.text
    assert f'aria-describedby="block-theme-0-{bad}-error"' in refused.text
    for other in range(3):
        if other != bad:
            assert f'id="block-theme-0-{other}" aria-invalid="true"' not in refused.text
    assert message in refused.text
    # The submitted value stays under the control that submitted it, ready to correct.
    assert f'name="block_theme_0_{bad}"' in refused.text
    assert themes[bad] in _select(refused.text, bad)
    assert "TEMAS MANTIDOS" in refused.text
    _assert_untouched(env, version)


def test_invalid_theme_keeps_the_earlier_valid_select_and_marks_the_invalid_option(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    version = _editor_version(c)

    refused = _save_themes(c, ["economy", "", "not-a-theme!"])

    assert refused.status_code == 422
    first = _select(refused.text, 0)
    assert '<option value="economy" selected>Economia</option>' in first
    second = _select(refused.text, 1)
    assert '<option value="">(sem tema)</option>' in second
    invalid = _select(refused.text, 2)
    assert '<option value="not-a-theme!" selected>not-a-theme! (inválido)</option>' in invalid
    _assert_untouched(env, version)


def test_unknown_theme_cannot_be_saved_as_a_draft(tmp_path):
    env = CmsEnv(tmp_path)
    c = env.client()
    assert page_create(c).status_code == 303
    version = _editor_version(c)

    refused = _save_themes(c, ["unknown-theme"])

    assert refused.status_code == 422
    assert 'id="block-theme-0-0" aria-invalid="true"' in refused.text
    _assert_untouched(env, version)


# --- legacy editorial presentation -----------------------------------------------------------

def _publish_inicio(env):
    editorial = Editorial(env.db_path, env.db_path)
    editorial.add("inicio", "ine.hicp_yoy.PT", None, 0, "adicionar para o teste")
    editorial.publish("inicio", 1, "publicar para o teste")


def test_legacy_editorial_list_is_pt_and_renders_the_publish_instant(tmp_path):
    env = EditorialEnv(tmp_path)
    _publish_inicio(env)
    html = env.client().get("/editorial").text

    assert "Composição editorial" in html
    assert "Última publicação" in html
    assert "Cartões publicados" in html and "Cartões em rascunho" in html
    assert "Editorial composition" not in html and ">Page<" not in html
    assert "never" not in html
    assert re.search(r'<time datetime="[^"]+" title="[^"]+">[^<]+</time>', html)


def test_legacy_editorial_detail_is_pt_and_keeps_instants_and_technical_evidence(tmp_path):
    env = EditorialEnv(tmp_path)
    _publish_inicio(env)
    html = env.client().get("/editorial/inicio").text

    assert "Última publicação" in html and "Versão" in html
    assert "Rascunho" in html and "Publicação" in html and "Auditoria" in html
    assert "No composition" not in html and "Nothing published" not in html
    # Audit instants keep the exact stored value in the element and technical detail raw.
    assert re.search(r'<time datetime="[^"]+" title="[^"]+">[^<]+</time>', html)
    assert "ine.hicp_yoy.PT" in html
    assert 'name="version"' in html
