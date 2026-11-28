"""Statistics CMS in the backoffice: labelled forms, lifecycle and the authenticated preview.

This module owns the editor surface only. The typed document contracts live in `ingest.cms`,
the lifecycle and eligibility rules in `backoffice.cms`, the form parsing and submitted
document recovery in `backoffice.cms_forms`, and the public rendering in the public app's
own templates. Here we read the bounded request, map service refusals onto status codes,
and keep every write behind the admin origin check and the authenticated actor.

A form uses one unique field name per block index (`block_text_0`, `block_series_0`, ...),
because `AdminContext.form` flattens repeated names. `cms_forms.parse_form` is stricter: it
bounds the body, rejects duplicate names, accepts only the exact keys this editor renders
inside the block limit, and ignores unknown keys (submit buttons carry their action in
their name).
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.concurrency import run_in_threadpool

from backoffice.access import ADMIN_PREFIX
from backoffice.cms import (
    HOME_SLUG,
    Cms,
    CmsBusy,
    CmsConflict,
    CmsNotFound,
    CmsRefused,
    CmsUnavailable,
)
from backoffice.cms_forms import (
    CMS_FORM_MAX_BYTES,
    MAX_EXTRA_SERIES,
    MAX_FIELDS,  # noqa: F401 - re-exported for the transport tests
    FormError,
    form_error_view,
    parse_form,
    validate_document,
)
from backoffice.cms_forms import (
    SCALES as _SCALES,
)
from backoffice.cms_forms import (
    SECTIONS as _SECTIONS,
)
from backoffice.cms_forms import (
    WINDOWS as _WINDOWS,
)
from backoffice.cms_forms import (
    chart_body as _chart_body,
)
from backoffice.cms_forms import (
    chart_slot_document as _chart_slot_document,
)
from backoffice.cms_forms import (
    document_from_fields as _document_from_fields,
)
from backoffice.cms_forms import (
    layout_fields as _layout_fields,
)
from backoffice.cms_forms import (
    note as _note,
)
from backoffice.cms_forms import (
    service_body as _service_body,
)
from backoffice.cms_forms import (
    slug as _slug,
)
from backoffice.cms_forms import (
    submitted_document as _submitted_document,
)
from backoffice.cms_forms import (
    version as _version,
)
from backoffice.deps import LANG
from backoffice.forms import parse_int
from ingest.cms import (
    KINDS,
    MAX_ACTIONS,
    MAX_BLOCKS,
    MAX_INITIAL_CARDS,
    MAX_REFERENCE,
    MAX_SLUG,
    MAX_STEPS,
    MAX_TEXT,
    MAX_THEME_REFS,
    MAX_TITLE,
)

PAGE_METHODS = ["GET", "HEAD"]
# The preview links the real public stylesheet from this app's /static mount. Everything else
# keeps the backoffice policy from `backoffice.app`; neither policy permits a script.
PREVIEW_CSP = ("default-src 'none'; style-src 'self' 'unsafe-inline'; "
               "font-src 'self'; img-src 'self' data:; form-action 'self'; base-uri 'none'; "
               "frame-ancestors 'none'")

_COMPARISON_GROUPS = ("portugal", "countries", "general")
_GROUP_LABELS = {"portugal": "Portugal", "countries": "Países", "general": "Geral"}


async def _read_form(request: Request) -> tuple[dict[str, str], dict[str, str]]:
    """Read the bounded HTTP body, then hand the text to the pure form parser."""
    length = request.headers.get("content-length", "")
    if length.isdigit() and int(length) > CMS_FORM_MAX_BYTES:
        raise HTTPException(status_code=413, detail="form too large")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > CMS_FORM_MAX_BYTES:
            raise HTTPException(status_code=413, detail="form too large")
        body.extend(chunk)
    try:
        text = bytes(body).decode("utf-8")
    except UnicodeDecodeError:
        raise FormError("o formulário não está em UTF-8") from None
    return parse_form(text)


def _short(value) -> str:
    text = "" if value is None else str(value)
    text = " ".join(text.split())
    return text if len(text) <= 120 else text[:117] + "..."


def _page_label(block: dict) -> str:
    kind = block.get("type")
    if kind == "text":
        return f"texto: {_short(block.get('text'))}"
    if kind == "card":
        label = block.get("label") or block.get("series_id")
        suffix = f" + {block.get('derived_key')}" if block.get("derived_key") else ""
        return f"cartão: {label}{suffix}"
    if kind == "chart":
        return f"gráfico: {block.get('chart_slug')}"
    if kind == "hero":
        return f"cabeçalho: {_short(block.get('title'))}"
    if kind == "heading":
        return f"título: {_short(block.get('title'))}"
    if kind == "themes":
        return f"temas: {', '.join(block.get('themes') or ())}"
    if kind == "verification":
        return f"verificação: {_short(block.get('title'))}"
    if kind == "sources":
        return f"fontes: {_short(block.get('title'))}"
    return "bloco desconhecido"


def _maybe(value) -> str | None:
    return None if value is None or value == "" else str(value)


def _axes_label(axes) -> str:
    values = list(axes or ())
    assigned = [(index, value) for index, value in enumerate(values)
                if value not in (None, "")]
    if not assigned:
        return "automáticos"
    return ", ".join(f"série {index + 1}: eixo {value}" for index, value in assigned)


def _chart_diff_fields(doc: dict) -> tuple[tuple[str, object], ...]:
    extras = list(doc.get("series_extra") or ())
    slots = [doc.get("series_a"), doc.get("series_b")] + [
        extras[index] if index < len(extras) else None for index in range(MAX_EXTRA_SERIES)
    ]
    return (
        ("Título", _maybe(doc.get("title"))),
        ("Nota", _maybe(doc.get("note"))),
        ("Série A", _maybe(slots[0])),
        ("Série B", _maybe(slots[1])),
        ("Série C", _maybe(slots[2])),
        ("Série D", _maybe(slots[3])),
        ("Série E", _maybe(slots[4])),
        ("Série F", _maybe(slots[5])),
        ("Série calculada", _maybe(doc.get("derived_key"))),
        ("Janela", _maybe(doc.get("window"))),
        ("Escala", _maybe(doc.get("scale"))),
        ("Dia UTC", _maybe(doc.get("day"))),
        ("Eixos", _axes_label(doc.get("axes"))),
        ("Frequência", doc.get("frequency") or "original"),
        ("Transformação", doc.get("transform") or "original"),
        ("Ano base", _maybe(doc.get("base"))),
        ("Categoria de comparação", _maybe(doc.get("comparison_group"))),
    )


def _page_layout_text(key: str, value) -> str:
    if key == "initial_cards":
        return "Todos" if value in (None, "") else f"{value} cartões"
    if key == "compact":
        return "Sim" if value else "Não"
    return _short(value) or "(vazio)"


def _diff(kind: str, live: dict | None, draft: dict | None) -> list[dict[str, str]]:
    """The fields that publishing would change, in the operator's words."""
    if live is None or not isinstance(draft, dict):
        return []
    rows: list[dict[str, str]] = []
    if kind == "page":
        fields = (("Título", "title"), ("Introdução", "introduction"), ("Secção", "section"),
                  ("Cartões na primeira vista", "initial_cards"),
                  ("Apresentação compacta", "compact"))
    else:
        fields = _chart_diff_fields(draft)
        live_fields = dict(_chart_diff_fields(live))
        for label, after in fields:
            before = live_fields.get(label)
            if before != after:
                rows.append({"field": label, "live": _short(before) or "(vazio)",
                             "draft": _short(after) or "(vazio)"})
        return rows
    for label, key in fields:
        before, after = live.get(key), draft.get(key)
        if before != after:
            rows.append({"field": label,
                         "live": _page_layout_text(key, before),
                         "draft": _page_layout_text(key, after)})
    if kind == "page":
        old, new = live.get("blocks") or [], draft.get("blocks") or []
        if len(old) != len(new):
            rows.append({"field": "Blocos", "live": str(len(old)), "draft": str(len(new))})
        for index in range(min(len(old), len(new))):
            # Detect the change on the whole block: the 120-character label is display only,
            # so two long texts that differ after that point are still a reported change.
            if old[index] != new[index]:
                rows.append({"field": f"Bloco {index + 1}",
                             "live": _page_label(old[index]),
                             "draft": _page_label(new[index])})
    return rows


def _metadata(meta: dict) -> dict:
    """Template-facing head metadata, with the published time resolved from history."""
    return {
        "kind": meta["kind"],
        "slug": meta["slug"],
        "version": meta["version"],
        "draft_revision_id": meta.get("draft_revision_id"),
        "published_revision_id": meta.get("published_revision_id"),
        "created_at": meta.get("created_at"),
        "updated_at": meta.get("updated_at"),
    }


_PUBLIC_PREFIX = re.compile(r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*)?")


def _public_base(asset_base: str) -> str:
    """The public mount for data links in a preview, or '' when there is no configured one.

    Under the deployed Admin mount the public app is the same origin without the `/admin`
    suffix. Direct development has no shared prefix, so an explicit `PRUMO_PUBLIC_BASE`
    (for example `http://localhost:8000`) is used; an invalid value is ignored, never echoed.
    """
    if asset_base == ADMIN_PREFIX:
        return ADMIN_PREFIX.removesuffix("/admin")
    configured = os.environ.get("PRUMO_PUBLIC_BASE", "").strip().rstrip("/")
    if configured and (configured.startswith("http://") or configured.startswith("https://")):
        return configured
    return configured if _PUBLIC_PREFIX.fullmatch(configured) else ""


def _comparison_library(cms: Cms, charts) -> list[dict]:
    """Charts assigned to a public comparison category, with the published category visible.

    The dashboard already holds chart head summaries. Reading each draft is a bounded extra
    read in the Admin only; it keeps the category out of the service's list contract and lets
    the editor show a draft category that still needs publication.
    """
    rows = []
    for summary in charts:
        data = cms.get("chart", summary["slug"])
        if data is None:
            continue
        draft = data.get("draft")
        published = data.get("published")
        draft_group = getattr(draft, "comparison_group", None)
        published_group = (getattr(published, "comparison_group", None)
                           if published is not None else None)
        if draft_group is None and published_group is None:
            continue
        display = published_group if summary["published"] else draft_group
        if display is None:
            display = draft_group
        if display is None:
            continue
        rows.append({
            "slug": summary["slug"],
            "title": summary["title"],
            "version": summary["version"],
            "published": summary["published"],
            "category": display,
            "category_label": _GROUP_LABELS.get(display, display),
            "pending_category": bool(summary["published"] and draft_group != published_group),
        })
    rows.sort(key=lambda row: (
        _COMPARISON_GROUPS.index(row["category"])
        if row["category"] in _COMPARISON_GROUPS else len(_COMPARISON_GROUPS),
        row["title"].casefold()))
    return rows


def register_cms(app: FastAPI, admin, db_path: Path, editorial_db_path: Path | None) -> None:
    """Mount the CMS editor on an existing backoffice app. No second auth or prefix logic."""
    from app.main import NAV
    from app.main import _templates as public_templates

    cms = Cms(Path(db_path), editorial_db_path, lang=LANG)
    app.state.cms = cms
    preview_templates = public_templates()

    def render_error(request: Request, status: int, title: str, message: str):
        return admin.render(request, "error.html", status, title=title, message=message)

    def editor_page(request: Request, kind: str, slug: str, *, status_code: int = 200,
                    error: str | None = None, doc: dict | None = None,
                    values: dict[str, str] | None = None,
                    expected_version: int | str | None = None,
                    error_field: str | None = None, error_anchor: str | None = None,
                    error_tech: str | None = None):
        if kind not in KINDS:
            return render_error(request, 404, "Documento desconhecido",
                                f"tipo de documento desconhecido: {kind}")
        try:
            data = cms.get(kind, slug)
        except CmsNotFound:
            data = None
        except CmsRefused:
            data = None
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Editor CMS indisponível", str(exc))
        if data is None:
            return render_error(request, 404, "Documento desconhecido",
                                f"{kind}/{slug} não existe")
        meta = _metadata(data["meta"])
        published = data["published"].model_dump(mode="json") if data["published"] else None
        draft = data.get("draft")
        if draft is None:
            return render_error(request, 503, "Documento indisponível",
                                f"{kind}/{slug}: o corpo do rascunho não pôde ser lido")
        if doc is None:
            doc = (_submitted_document(kind, values) if values is not None
                   else draft.model_dump(mode="json"))
        display_doc = doc
        if kind == "chart":
            # A refused save re-renders the raw submitted slots, invalid tokens included. A
            # stored draft is mapped from selected order onto the editor's fixed slots.
            display_doc = (_submitted_document(kind, values) if values is not None
                           else _chart_slot_document(doc))
        history = data.get("history", ())
        published_at = None
        if meta["published_revision_id"] is not None:
            for revision in history:
                if revision["id"] == meta["published_revision_id"]:
                    published_at = revision["created_at"]
                    break
        try:
            choices = cms.choices()
            charts = cms.charts() if kind == "page" else ()
            themes = cms.themes() if kind == "page" else ()
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Editor CMS indisponível", str(exc))
        return admin.render(
            request, "cms_editor.html", status_code=status_code, kind=kind, slug=slug,
            meta=meta, doc=display_doc, published=published, published_at=published_at,
            diff=_diff(kind, published, doc), history=history,
            events=data.get("events", ()), usages=data.get("usages", ()),
            choices=choices, charts=charts, themes=themes, sections=_SECTIONS,
            windows=_WINDOWS, scales=_SCALES, max_blocks=MAX_BLOCKS, max_slug=MAX_SLUG,
            max_title=MAX_TITLE, max_text=MAX_TEXT, max_reference=MAX_REFERENCE,
            max_actions=MAX_ACTIONS, max_theme_refs=MAX_THEME_REFS, max_steps=MAX_STEPS,
            max_initial_cards=MAX_INITIAL_CARDS,
            error=error, error_field=error_field, error_anchor=error_anchor,
            error_tech=error_tech, is_home=(kind == "page" and slug == HOME_SLUG),
            values=values or {}, expected_version=expected_version)

    def list_page(request: Request, *, status_code: int = 200, error: str | None = None,
                  values: dict[str, str] | None = None, error_field: str | None = None,
                  error_anchor: str | None = None, error_tech: str | None = None):
        try:
            pages = cms.list("page")
            charts = cms.list("chart")
            choices = cms.choices()
            home = cms.home()
            library = _comparison_library(cms, charts)
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Editor CMS indisponível", str(exc))
        recovery = values or {}
        chart_doc = (_submitted_document("chart", recovery)
                     if recovery.get("kind") == "chart" else {})
        return admin.render(
            request, "cms_list.html", status_code=status_code, pages=pages, charts=charts,
            choices=choices, values=recovery, chart_doc=chart_doc, home=home, library=library,
            sections=_SECTIONS, windows=_WINDOWS, scales=_SCALES,
            max_blocks=MAX_BLOCKS, max_slug=MAX_SLUG, max_title=MAX_TITLE, max_text=MAX_TEXT,
            max_initial_cards=MAX_INITIAL_CARDS,
            error=error, error_field=error_field, error_anchor=error_anchor,
            error_tech=error_tech)

    @app.api_route("/cms", methods=PAGE_METHODS)
    def cms_dashboard(request: Request):
        return list_page(request)

    def home_page(request: Request, *, status_code: int = 200, error: str | None = None):
        try:
            home = cms.home()
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Editor CMS indisponível", str(exc))
        if home is not None and status_code == 200:
            return RedirectResponse(admin.url(request, f"/cms/page/{HOME_SLUG}"),
                                    status_code=302)
        return admin.render(request, "cms_home.html", status_code=status_code, home=home,
                            available=cms.available(), error=error)

    @app.api_route("/cms/home", methods=PAGE_METHODS)
    def cms_home(request: Request):
        return home_page(request)

    @app.post("/cms/home/prepare")
    async def cms_home_prepare(request: Request):
        """Explicit, same-origin, audited creation of the private home draft."""
        admin.guard(request)
        fields: dict[str, str] = {}
        try:
            fields, _ = await _read_form(request)
            note = _note(fields)
        except FormError as exc:
            return await run_in_threadpool(home_page, request, status_code=422,
                                           error=str(exc))
        except HTTPException:
            raise
        try:
            await run_in_threadpool(cms.prepare_home, actor=admin.actor(request), note=note)
        except CmsConflict as exc:
            return await run_in_threadpool(editor_page, request, "page", HOME_SLUG,
                                           status_code=409, error=str(exc))
        except CmsRefused as exc:
            return await run_in_threadpool(home_page, request, status_code=422, error=str(exc))
        except (CmsUnavailable, CmsBusy) as exc:
            status = 503
            title = ("Editor ocupado" if isinstance(exc, CmsBusy)
                     else "Editor CMS indisponível")
            return render_error(request, status, title, str(exc))
        return RedirectResponse(admin.url(request, f"/cms/page/{HOME_SLUG}"), status_code=303)

    @app.api_route("/cms/{kind}/{slug}/preview", methods=PAGE_METHODS)
    def cms_preview(request: Request, kind: str, slug: str):
        if kind not in KINDS:
            return render_error(request, 404, "Documento desconhecido",
                                f"tipo de documento desconhecido: {kind}")
        try:
            prepared = cms.preview(kind, slug)
        except (CmsNotFound, CmsRefused):
            prepared = None
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Pré-visualização indisponível", str(exc))
        if prepared is None:
            return render_error(request, 404, "Documento desconhecido",
                                f"{kind}/{slug} não existe")
        template_name, view = prepared
        # The service may hand back a ready context dict or the prepared view itself. The
        # public templates read `page` for a page and `chart` for a chart; supplying both names
        # keeps the preview exact without a second rendering path. Admin values come last so a
        # prepared mapping cannot rewrite the mount prefix or turn the script back on.
        context = dict(view) if isinstance(view, Mapping) else {"page": view, "chart": view}
        asset_base = admin.base(request)
        context.update(base=_public_base(asset_base), asset_base=asset_base, nav=NAV,
                       path=request.url.path,
                       admin_base=admin.url(request, f"/cms/{kind}/{slug}"), preview=True)
        response = preview_templates.TemplateResponse(request, template_name, context)
        response.headers["Content-Security-Policy"] = PREVIEW_CSP
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
        return response

    @app.api_route("/cms/{kind}/{slug}", methods=PAGE_METHODS)
    def cms_editor(request: Request, kind: str, slug: str):
        return editor_page(request, kind, slug)

    @app.post("/cms/new")
    async def cms_new(request: Request):
        admin.guard(request)
        fields: dict[str, str] = {}
        kind = ""
        try:
            fields, _ = await _read_form(request)
            kind = fields.get("kind", "")
            if kind not in KINDS:
                return render_error(request, 404, "Documento desconhecido",
                                    f"tipo de documento desconhecido: {kind}")
            slug = _slug(fields)
            note = _note(fields)
            body = (_service_body(kind, _chart_body(fields)) if kind == "chart" else {
                "title": fields.get("title", ""),
                "introduction": fields.get("introduction", ""),
                "section": fields.get("section", ""),
                "blocks": [],
                **_layout_fields(fields),
            })
            validate_document(kind, body)
        except FormError as exc:
            view = form_error_view(kind, fields, exc, create=True, action="create")
            return await run_in_threadpool(
                list_page, request, status_code=422, error=str(view), values=fields,
                error_field=view.field, error_anchor=view.anchor, error_tech=view.tech)
        except HTTPException:
            raise
        try:
            created = await run_in_threadpool(
                cms.create, kind, slug, body, actor=admin.actor(request), note=note)
        except CmsConflict as exc:
            message = "Já existe um documento com este endereço; nada foi criado."
            return await run_in_threadpool(
                list_page, request, status_code=409, error=message, values=fields,
                error_anchor="nova-pagina" if kind == "page" else "novo-grafico",
                error_tech=str(exc))
        except CmsRefused as exc:
            view = form_error_view(kind, fields, FormError(str(exc), tech=str(exc)),
                                   create=True, action="create")
            return await run_in_threadpool(
                list_page, request, status_code=422, error=str(view), values=fields,
                error_field=view.field, error_anchor=view.anchor, error_tech=view.tech)
        except CmsNotFound:
            return render_error(request, 404, "Documento desconhecido", f"{kind}/{slug}")
        except (CmsUnavailable, CmsBusy) as exc:
            return render_error(request, 503, "Editor CMS indisponível", str(exc))
        return RedirectResponse(admin.url(request, f"/cms/{kind}/{created['slug']}"),
                                status_code=303)

    async def mutate(request: Request, kind: str, slug: str, action: str):
        admin.guard(request)
        if kind not in KINDS:
            return render_error(request, 404, "Documento desconhecido",
                                f"tipo de documento desconhecido: {kind}")
        fields: dict[str, str] = {}
        doc = None
        try:
            fields, controls = await _read_form(request)
            version = _version(fields)
            note = _note(fields)
            if action == "save":
                doc = _document_from_fields(kind, fields, controls)
                validate_document(kind, _service_body(kind, doc))
        except FormError as exc:
            view = form_error_view(kind, fields, exc, create=False, action=action)
            return await run_in_threadpool(
                editor_page, request, kind, slug, status_code=422, error=str(view), doc=doc,
                values=fields if action == "save" and fields else None,
                expected_version=fields.get("version") if fields else None,
                error_field=view.field, error_anchor=view.anchor, error_tech=view.tech)
        except HTTPException:
            raise
        try:
            result = None
            if action == "save":
                assert doc is not None  # the save branch above always parses a body
                await run_in_threadpool(cms.save, kind, slug, version,
                                        _service_body(kind, doc),
                                        actor=admin.actor(request), note=note)
            elif action == "publish":
                await run_in_threadpool(cms.publish, kind, slug, version,
                                        actor=admin.actor(request), note=note)
            elif action == "unpublish":
                await run_in_threadpool(cms.unpublish, kind, slug, version,
                                        actor=admin.actor(request), note=note)
            elif action == "restore":
                try:
                    revision = parse_int(fields.get("revision_id", ""), field="revisão")
                except ValueError:
                    raise FormError("revisão em falta ou inválida") from None
                await run_in_threadpool(cms.restore, kind, slug, version, revision,
                                        actor=admin.actor(request), note=note)
            elif action == "duplicate":
                result = await run_in_threadpool(cms.duplicate, kind, slug,
                                                 _slug(fields, "new_slug"), version=version,
                                                 actor=admin.actor(request), note=note)
            else:  # pragma: no cover - each route below names its action
                raise FormError(f"ação desconhecida: {action}")
        except FormError as exc:
            view = form_error_view(kind, fields, exc, create=False, action=action)
            return await run_in_threadpool(
                editor_page, request, kind, slug, status_code=422, error=str(view), doc=doc,
                error_field=view.field, error_anchor=view.anchor, error_tech=view.tech)
        except CmsConflict as exc:
            message = ("O documento foi alterado noutra sessão: a versão guardada é "
                       f"{exc.actual}. Nada foi escrito; recarregue o editor para rever "
                       "a versão mais recente antes de voltar a guardar.")
            return await run_in_threadpool(
                editor_page, request, kind, slug, status_code=409, error=message, doc=doc,
                values=fields if action == "save" and fields else None,
                expected_version=version, error_tech=str(exc))
        except CmsRefused as exc:
            view = form_error_view(kind, fields, FormError(str(exc), tech=str(exc)),
                                   create=False, action=action)
            return await run_in_threadpool(
                editor_page, request, kind, slug, status_code=422, error=str(view), doc=doc,
                values=fields if action == "save" else None,
                expected_version=version, error_field=view.field,
                error_anchor=view.anchor, error_tech=view.tech)
        except CmsNotFound:
            return render_error(request, 404, "Documento desconhecido",
                                f"{kind}/{slug} não existe")
        except (CmsUnavailable, CmsBusy) as exc:
            status = 503
            title = ("Editor ocupado" if isinstance(exc, CmsBusy)
                     else "Editor CMS indisponível")
            return render_error(request, status, title, str(exc))
        target = (f"/cms/{kind}/{result['slug'] if result else slug}"
                  if action == "duplicate" else f"/cms/{kind}/{slug}")
        return RedirectResponse(admin.url(request, target), status_code=303)

    @app.post("/cms/{kind}/{slug}/save")
    async def cms_save(request: Request, kind: str, slug: str):
        return await mutate(request, kind, slug, "save")

    @app.post("/cms/{kind}/{slug}/publish")
    async def cms_publish(request: Request, kind: str, slug: str):
        return await mutate(request, kind, slug, "publish")

    @app.post("/cms/{kind}/{slug}/unpublish")
    async def cms_unpublish(request: Request, kind: str, slug: str):
        return await mutate(request, kind, slug, "unpublish")

    @app.post("/cms/{kind}/{slug}/restore")
    async def cms_restore(request: Request, kind: str, slug: str):
        return await mutate(request, kind, slug, "restore")

    @app.post("/cms/{kind}/{slug}/duplicate")
    async def cms_duplicate(request: Request, kind: str, slug: str):
        return await mutate(request, kind, slug, "duplicate")
