"""CMS form parsing and document recovery, kept out of the HTTP routes.

The routes own transport (bounded body, status codes, redirects); this module owns the
form's field whitelist, the submitted-document rebuild and the typed-document pre-check.
`backoffice.cms_routes.mutate` stays the one action dispatcher and `backoffice.cms` stays
the authoritative writer.

A refused edit must return the operator's words: `submitted_document` rebuilds the editor
view from the submitted values, `FormError.field` names the control that caused the
refusal, and `form_error_view` maps that field to the rendered DOM id and the relevant
open disclosure. The original technical text stays in `tech` for the identified detail.
"""
from __future__ import annotations

import re

from pydantic import ValidationError

from app import reads
from backoffice.forms import parse_int
from ingest import cms as documents
from ingest.cms import (
    MAX_ACTIONS,
    MAX_BLOCKS,
    MAX_INITIAL_CARDS,
    MAX_STEPS,
    MAX_TEXT,
    MAX_THEME_REFS,
)

# A schema-valid body can reach about 8.4 MB once every field group is rendered and
# percent-encoded; 12 MiB keeps headroom while bounding the authenticated request.
CMS_FORM_MAX_BYTES = 12_582_912
MAX_FIELDS = 1000

MAX_EXTRA_SERIES = 4
SERIES_SLOTS = 6
_FREQUENCIES = ("original", "annual")
_TRANSFORMS = ("original", "base100", "pp")
_COMPARISON_GROUPS = ("portugal", "countries", "general")
_BASE_YEAR = re.compile(r"[0-9]{4}\Z")
_ANALYTICAL_FIELDS = frozenset(
    {"frequency", "transform", "base", "comparison_group", "coverage", "notebook_example"}
    | {f"series_extra_{index}" for index in range(MAX_EXTRA_SERIES)}
    | {f"axis_{index}" for index in range(SERIES_SLOTS)}
)
_SCALARS = frozenset({
    "title", "introduction", "section", "note", "note_text", "version", "block_count",
    "op", "kind", "slug", "new_slug", "revision_id", "series_a", "series_b",
    "derived_key", "window", "scale", "day", "initial_cards", "compact",
}) | _ANALYTICAL_FIELDS
_BLOCK = re.compile(
    r"block_(type|text|series|derived|chart|label|eyebrow|title|note|counts|freshness|"
    r"search|link_label|link_href|theme|step_label|step_text)_([0-9]{1,2})(?:_([0-9]{1,2}))?\Z")
_ADD = re.compile(
    r"add_(type|text|series|derived|chart|label|eyebrow|title|note|counts|freshness|"
    r"search|link_label|link_href|theme|step_label|step_text)(?:_([0-9]{1,2}))?\Z")
_SLOT_LIMITS = {
    "link_label": MAX_ACTIONS, "link_href": MAX_ACTIONS,
    "theme": MAX_THEME_REFS, "step_label": MAX_STEPS, "step_text": MAX_STEPS,
}
_CONTROL = re.compile(r"(move_up|move_down|remove)_([0-9]{1,2})\Z")
SECTIONS = ("economy", "demography", "energy", "general")
WINDOWS = ("max", "1y", "5y", "10y")
SCALES = ("single", "dual")


class FormError(ValueError):
    """A form the editor refuses before or around the service call.

    `field` is the posted field name when known; `anchor` is the disclosure that must open
    on the re-render; `tech` preserves an original English receipt for the identified
    technical detail. The operator-facing `message` is always PT-PT.
    """

    def __init__(self, message: str, *, field: str | None = None,
                 anchor: str | None = None, tech: str | None = None):
        super().__init__(message)
        self.field = field
        self.anchor = anchor
        self.tech = tech


def parse_form(text: str) -> tuple[dict[str, str], dict[str, str]]:
    """Parse one bounded application/x-www-form-urlencoded body.

    Only the names this editor renders are accepted inside their rendered bounds; unknown
    keys are ignored because a submit button carries its action in its name. Duplicate
    names are refused instead of silently keeping one value.
    """
    from urllib.parse import parse_qs
    try:
        parsed = parse_qs(text, keep_blank_values=True, max_num_fields=MAX_FIELDS)
    except ValueError as exc:
        raise FormError(f"formulário inválido: {exc}") from None
    values: dict[str, str] = {}
    controls: dict[str, str] = {}
    for name, items in parsed.items():
        if len(items) != 1:
            raise FormError(f"campo repetido no formulário: {name}")
        value = items[0]
        if name in _SCALARS:
            values[name] = value
            continue
        block = _BLOCK.fullmatch(name)
        if block is not None:
            if int(block.group(2)) >= MAX_BLOCKS:
                raise FormError(f"índice de bloco fora do limite: {name}")
            if block.group(3) is not None:
                limit = _SLOT_LIMITS.get(block.group(1))
                if limit is None or int(block.group(3)) >= limit:
                    raise FormError(f"índice de campo fora do limite: {name}")
            values[name] = value
            continue
        added = _ADD.fullmatch(name)
        if added is not None:
            if added.group(2) is not None:
                limit = _SLOT_LIMITS.get(added.group(1))
                if limit is None or int(added.group(2)) >= limit:
                    raise FormError(f"índice de campo fora do limite: {name}")
            values[name] = value
            continue
        control = _CONTROL.fullmatch(name)
        if control is not None:
            if int(control.group(2)) >= MAX_BLOCKS:
                raise FormError(f"índice de bloco fora do limite: {name}")
            controls[name] = value
            continue
    return values, controls


def version(fields: dict[str, str]) -> int:
    try:
        return parse_int(fields.get("version", ""), field="versão")
    except ValueError:
        raise FormError("versão em falta ou inválida; recarregue o editor",
                        field="version") from None


def note(fields: dict[str, str]) -> str:
    value = fields.get("note", "")
    if not value.strip():
        raise FormError("o motivo é obrigatório", field="note")
    if len(value) > MAX_TEXT:
        raise FormError(f"o motivo não pode exceder {MAX_TEXT} caracteres", field="note")
    return value


def slug(fields: dict[str, str], name: str = "slug") -> str:
    """Validate one slug for the create/duplicate forms, in operator words."""
    try:
        return documents.validate_slug(fields.get(name, ""))
    except documents.CmsDocumentError as exc:
        raise FormError(
            "Endereço inválido: use minúsculas ASCII, dígitos e hífenes, com 1 a "
            f"{documents.MAX_SLUG} caracteres.", field=name, tech=str(exc)) from None


def block_count(fields: dict[str, str]) -> int:
    try:
        count = parse_int(fields.get("block_count", "0") or "0", field="número de blocos")
    except ValueError:
        raise FormError(f"o número de blocos tem de estar entre 0 e {MAX_BLOCKS}",
                        field="block_count") from None
    if count > MAX_BLOCKS:
        raise FormError(f"o número de blocos tem de estar entre 0 e {MAX_BLOCKS}",
                        field="block_count")
    return count


def layout_fields(fields: dict[str, str]) -> dict:
    """Optional reader-layout controls, omitted when the operator leaves them at default.

    The document contract keeps both fields absent from older revisions. The editor must do
    the same on a new save: an empty choice removes `initial_cards`, and an unchecked box
    removes `compact` rather than materializing a default into the stored body.
    """
    layout: dict = {}
    selected = fields.get("initial_cards", "").strip()
    if selected:
        try:
            count = parse_int(selected, field="cartões na primeira vista")
        except ValueError:
            raise FormError(
                f"cartões na primeira vista: indique um número entre 1 e {MAX_INITIAL_CARDS}",
                field="initial_cards") from None
        if not 1 <= count <= MAX_INITIAL_CARDS:
            raise FormError(
                f"cartões na primeira vista: indique um número entre 1 e {MAX_INITIAL_CARDS}",
                field="initial_cards")
        layout["initial_cards"] = count
    if fields.get("compact") == "1":
        layout["compact"] = True
    return layout


def _block_anchor(fields: dict[str, str], where: str) -> str | None:
    match = re.search(r"[Bb]loco (\d+)", where)
    return f"bloco-{match.group(1)}" if match else None


def _link(fields: dict[str, str], label_name: str, href_name: str, where: str) -> dict | None:
    label_value = fields.get(label_name, "").strip()
    href = fields.get(href_name, "").strip()
    if not label_value and not href:
        return None
    if not label_value:
        raise FormError(f"{where}: a etiqueta e o endereço da ligação têm de ser preenchidos",
                        field=label_name, anchor=_block_anchor(fields, where))
    if not href:
        raise FormError(f"{where}: a etiqueta e o endereço da ligação têm de ser preenchidos",
                        field=href_name, anchor=_block_anchor(fields, where))
    return {"label": label_value, "href": href}


def _links(fields: dict[str, str], label_prefix: str, href_prefix: str,
           where: str) -> list[dict]:
    links = []
    for position in range(MAX_ACTIONS):
        link = _link(fields, f"{label_prefix}{position}", f"{href_prefix}{position}", where)
        if link is not None:
            links.append(link)
    return links


def _steps(fields: dict[str, str], label_prefix: str, text_prefix: str,
           where: str) -> list[dict]:
    steps = []
    for position in range(MAX_STEPS):
        label_value = fields.get(f"{label_prefix}{position}", "").strip()
        text = fields.get(f"{text_prefix}{position}", "").strip()
        if not label_value and not text:
            continue
        if not label_value or not text:
            missing = f"{label_prefix}{position}" if not label_value else f"{text_prefix}{position}"
            raise FormError(f"{where}: o passo {position + 1} precisa de etiqueta e texto",
                            field=missing, anchor=_block_anchor(fields, where))
        steps.append({"label": label_value, "text": text})
    if not steps:
        raise FormError(f"{where}: acrescente pelo menos um passo",
                        field=None, anchor=_block_anchor(fields, where))
    return steps


def _themes(fields: dict[str, str], prefix: str, where: str) -> list[str]:
    """The chosen theme codes, validated at the control position that submitted them.

    Blank controls are skipped when building the document, but every non-blank value keeps
    its original slot: an invalid, unknown or repeated code marks its own control instead of
    a compressed list index. The reference syntax check is the document model's own, so a
    form refusal and the service gate cannot disagree.
    """
    codes = []
    seen: set[str] = set()
    for position in range(MAX_THEME_REFS):
        code = fields.get(f"{prefix}{position}", "").strip()
        if not code:
            continue
        field = f"{prefix}{position}"
        try:
            documents._validate_reference(code, "theme")
        except ValueError:
            raise FormError(f"{where}: o tema indicado não é uma referência de registo",
                            field=field, anchor=_block_anchor(fields, where)) from None
        if code not in reads.THEME_ORDER:
            raise FormError(f"{where}: tema desconhecido: {code}",
                            field=field, anchor=_block_anchor(fields, where))
        if code in seen:
            raise FormError(f"{where}: não repita um tema",
                            field=field, anchor=_block_anchor(fields, where))
        seen.add(code)
        codes.append(code)
    if not codes:
        raise FormError(f"{where}: escolha pelo menos um tema",
                        field=f"{prefix}0", anchor=_block_anchor(fields, where))
    return codes


def page_body(fields: dict[str, str]) -> dict:
    blocks = []
    for index in range(block_count(fields)):
        kind = fields.get(f"block_type_{index}", "").strip()
        where = f"Bloco {index + 1}"
        if kind == "text":
            blocks.append({"type": "text", "text": fields.get(f"block_text_{index}", "")})
        elif kind == "card":
            block = {
                "type": "card",
                "series_id": fields.get(f"block_series_{index}", ""),
                "derived_key": fields.get(f"block_derived_{index}", "").strip() or None,
            }
            label_value = fields.get(f"block_label_{index}", "").strip()
            if label_value:
                block["label"] = label_value
            blocks.append(block)
        elif kind == "chart":
            blocks.append({
                "type": "chart",
                "chart_slug": fields.get(f"block_chart_{index}", ""),
            })
        elif kind == "hero":
            block = {
                "type": "hero",
                "eyebrow": fields.get(f"block_eyebrow_{index}", ""),
                "title": fields.get(f"block_title_{index}", ""),
                "note": fields.get(f"block_note_{index}", ""),
                "counts": fields.get(f"block_counts_{index}", "") == "1",
                "freshness": fields.get(f"block_freshness_{index}", "") == "1",
                "actions": _links(fields, f"block_link_label_{index}_",
                                  f"block_link_href_{index}_", where),
            }
            if fields.get(f"block_search_{index}", "") == "1":
                block["search"] = True
            blocks.append(block)
        elif kind == "heading":
            blocks.append({
                "type": "heading",
                "title": fields.get(f"block_title_{index}", ""),
                "note": fields.get(f"block_note_{index}", ""),
            })
        elif kind == "themes":
            blocks.append({
                "type": "themes",
                "title": fields.get(f"block_title_{index}", ""),
                "note": fields.get(f"block_note_{index}", ""),
                "themes": _themes(fields, f"block_theme_{index}_", where),
            })
        elif kind == "verification":
            block = {
                "type": "verification",
                "title": fields.get(f"block_title_{index}", ""),
                "steps": _steps(fields, f"block_step_label_{index}_",
                                f"block_step_text_{index}_", where),
            }
            action = _link(fields, f"block_link_label_{index}",
                           f"block_link_href_{index}", where)
            if action is not None:
                block["action"] = action
            blocks.append(block)
        elif kind == "sources":
            block = {
                "type": "sources",
                "title": fields.get(f"block_title_{index}", ""),
                "note": fields.get(f"block_note_{index}", ""),
            }
            action = _link(fields, f"block_link_label_{index}",
                           f"block_link_href_{index}", where)
            if action is not None:
                block["action"] = action
            blocks.append(block)
        else:
            raise FormError(f"bloco {index + 1}: tipo de bloco desconhecido",
                            field=f"block_type_{index}", anchor=f"bloco-{index + 1}")
    return {
        "title": fields.get("title", ""),
        "introduction": fields.get("introduction", ""),
        "section": fields.get("section", ""),
        "blocks": blocks,
        **layout_fields(fields),
    }


def _chart_choice(fields: dict[str, str], name: str, allowed: tuple[str, ...],
                  label: str) -> str | None:
    value = fields.get(name, "").strip()
    if not value:
        return None
    if value not in allowed:
        raise FormError(f"{label}: escolha uma das opções apresentadas", field=name)
    return value


def chart_body(fields: dict[str, str]) -> dict:
    body = {
        "title": fields.get("title", ""),
        "note": fields.get("note_text", ""),
        "series_a": fields.get("series_a", ""),
        "series_b": fields.get("series_b", "").strip() or None,
        "derived_key": fields.get("derived_key", "").strip() or None,
        "window": fields.get("window", ""),
        "scale": fields.get("scale", ""),
        "day": fields.get("day", "").strip() or None,
    }
    if not any(name in fields for name in _ANALYTICAL_FIELDS):
        return body

    slots = [
        ("A", fields.get("series_a", "").strip()),
        ("B", fields.get("series_b", "").strip()),
    ] + [
        (f"extra {index + 1}", fields.get(f"series_extra_{index}", "").strip())
        for index in range(MAX_EXTRA_SERIES)
    ]
    selected = [(slot, value) for slot, value in enumerate(slots) if value[1]]
    references = [value for _, (_, value) in selected]
    if not references:
        raise FormError("gráfico: escolha pelo menos uma série", field="series_a")
    if not slots[0][1]:
        raise FormError("gráfico: escolha a série A", field="series_a")
    seen: set[str] = set()
    for index, (_, value) in enumerate(slots):
        if not value:
            continue
        if value in seen:
            field = "series_a" if index == 0 else (
                "series_b" if index == 1 else f"series_extra_{index - 2}")
            raise FormError("gráfico: não repita uma série na mesma comparação", field=field)
        seen.add(value)

    derived_key = body["derived_key"]
    if derived_key is not None and len(references) > 1:
        raise FormError("gráfico: uma série calculada só pode acompanhar uma série selecionada",
                        field="derived_key")

    axis_values = [fields.get(f"axis_{index}", "").strip()
                   for index in range(SERIES_SLOTS)]
    axes: list[int] | None = None
    if any(axis_values[slot] for slot, _ in selected):
        axes = []
        for slot, (label_value, reference) in selected:
            value = axis_values[slot]
            if value not in ("0", "1"):
                raise FormError(
                    f"eixo da série {label_value} ({reference}): escolha 0 ou 1 para todas as "
                    "séries selecionadas", field=f"axis_{slot}")
            axes.append(int(value))

    frequency = _chart_choice(fields, "frequency", _FREQUENCIES, "frequência")
    transform = _chart_choice(fields, "transform", _TRANSFORMS, "transformação")
    base = fields.get("base", "").strip() or None
    if base is not None:
        if not _BASE_YEAR.fullmatch(base):
            raise FormError("ano base: indique quatro dígitos, por exemplo 2019", field="base")
        if transform not in ("base100", "pp"):
            raise FormError(
                "o ano base só se aplica às transformações base 100 ou pontos percentuais",
                field="base")
    comparison_group = _chart_choice(
        fields, "comparison_group", _COMPARISON_GROUPS, "categoria de comparação")

    body.update(
        series_a=references[0],
        series_b=slots[1][1] or None,
        series_extra=[slot[1] for slot in slots[2:] if slot[1]],
        axes=axes,
        frequency=frequency,
        transform=transform,
        base=base,
        comparison_group=comparison_group,
        coverage=fields.get("coverage", "common") or "common",
        notebook_example=fields.get("notebook_example") == "on",
    )
    return body


def service_body(kind: str, body: dict) -> dict:
    """Translate the form's absent values into the typed service contract."""
    if kind != "chart":
        return body
    body = dict(body)
    for key in ("frequency", "transform"):
        if body.get(key) is None:
            body.pop(key, None)
    return body


def add_block(fields: dict[str, str]) -> dict:
    kind = fields.get("add_type", "").strip()
    if kind == "text":
        return {"type": "text", "text": fields.get("add_text", "")}
    if kind == "card":
        block = {
            "type": "card",
            "series_id": fields.get("add_series", ""),
            "derived_key": fields.get("add_derived", "").strip() or None,
        }
        label_value = fields.get("add_label", "").strip()
        if label_value:
            block["label"] = label_value
        return block
    if kind == "chart":
        return {"type": "chart", "chart_slug": fields.get("add_chart", "")}
    if kind == "hero":
        block = {
            "type": "hero",
            "eyebrow": fields.get("add_eyebrow", ""),
            "title": fields.get("add_title", ""),
            "note": fields.get("add_note", ""),
            "counts": fields.get("add_counts", "") == "1",
            "freshness": fields.get("add_freshness", "") == "1",
            "actions": _links(fields, "add_link_label_", "add_link_href_", "Novo bloco"),
        }
        if fields.get("add_search", "") == "1":
            block["search"] = True
        return block
    if kind == "heading":
        return {"type": "heading", "title": fields.get("add_title", ""),
                "note": fields.get("add_note", "")}
    if kind == "themes":
        return {"type": "themes", "title": fields.get("add_title", ""),
                "note": fields.get("add_note", ""),
                "themes": _themes(fields, "add_theme_", "Novo bloco")}
    if kind == "verification":
        block = {"type": "verification", "title": fields.get("add_title", ""),
                 "steps": _steps(fields, "add_step_label_", "add_step_text_", "Novo bloco")}
        action = _link(fields, "add_link_label", "add_link_href", "Novo bloco")
        if action is not None:
            block["action"] = action
        return block
    if kind == "sources":
        block = {"type": "sources", "title": fields.get("add_title", ""),
                 "note": fields.get("add_note", "")}
        action = _link(fields, "add_link_label", "add_link_href", "Novo bloco")
        if action is not None:
            block["action"] = action
        return block
    raise FormError("escolha o tipo de bloco a acrescentar", field="add_type")


def chart_slot_document(doc: dict) -> dict:
    """Map a stored chart's selected-order axes onto the editor's fixed series slots."""
    view = dict(doc)
    axes = view.get("axes")
    if axes is None:
        return view
    slots = [view.get("series_a"), view.get("series_b"),
             *list(view.get("series_extra") or ())[:MAX_EXTRA_SERIES]]
    selected = [index for index, reference in enumerate(slots[:SERIES_SLOTS]) if reference]
    axis_slots = [""] * SERIES_SLOTS
    for position, slot in enumerate(selected):
        if position < len(axes):
            axis_slots[slot] = axes[position]
    view["axes"] = axis_slots
    return view


def submitted_document(kind: str, fields: dict[str, str]) -> dict:
    """A display-only document rebuilt from the submitted fields after a refusal.

    It mirrors the keys the editor template reads, using the values exactly as typed. It is
    never validated and never written: `document_from_fields` stays the only authoritative
    parser and every later submit is validated again.
    """
    if kind == "chart":
        return {
            "title": fields.get("title", ""),
            "note": fields.get("note_text", ""),
            "series_a": fields.get("series_a", ""),
            "series_b": fields.get("series_b", ""),
            "series_extra": [fields.get(f"series_extra_{index}", "")
                             for index in range(MAX_EXTRA_SERIES)],
            "derived_key": fields.get("derived_key", ""),
            "window": fields.get("window", ""),
            "scale": fields.get("scale", ""),
            "day": fields.get("day", ""),
            "axes": [fields.get(f"axis_{index}", "") for index in range(SERIES_SLOTS)],
            "frequency": fields.get("frequency", ""),
            "transform": fields.get("transform", ""),
            "base": fields.get("base", ""),
            "comparison_group": fields.get("comparison_group", ""),
            "coverage": fields.get("coverage", "common"),
            "notebook_example": fields.get("notebook_example") == "on",
        }

    merged = dict(fields)
    if fields.get("op", "save") == "add":
        indices = [int(m.group(2)) for name in fields if (m := _BLOCK.fullmatch(name))]
        index = max(indices) + 1 if indices else 0
        for name, value in fields.items():
            added = _ADD.fullmatch(name)
            if added is None:
                continue
            slot = f"_{added.group(2)}" if added.group(2) else ""
            merged[f"block_{added.group(1)}_{index}{slot}"] = value

    indices = {int(m.group(2)) for name in merged if (m := _BLOCK.fullmatch(name))}
    blocks = []
    for index in sorted(indices):
        block_type = merged.get(f"block_type_{index}", "").strip()
        block: dict = {"type": block_type}
        if block_type == "text":
            block["text"] = merged.get(f"block_text_{index}", "")
        elif block_type == "card":
            block.update(series_id=merged.get(f"block_series_{index}", ""),
                         derived_key=merged.get(f"block_derived_{index}", ""),
                         label=merged.get(f"block_label_{index}", ""))
        elif block_type == "chart":
            block["chart_slug"] = merged.get(f"block_chart_{index}", "")
        elif block_type in ("hero", "heading", "themes", "verification", "sources"):
            block["title"] = merged.get(f"block_title_{index}", "")
            block["note"] = merged.get(f"block_note_{index}", "")
            if block_type == "hero":
                block["eyebrow"] = merged.get(f"block_eyebrow_{index}", "")
                block["counts"] = merged.get(f"block_counts_{index}", "") == "1"
                block["freshness"] = merged.get(f"block_freshness_{index}", "") == "1"
                block["search"] = merged.get(f"block_search_{index}", "") == "1"
                block["actions"] = [
                    {"label": merged.get(f"block_link_label_{index}_{position}", ""),
                     "href": merged.get(f"block_link_href_{index}_{position}", "")}
                    for position in range(MAX_ACTIONS)
                ]
            elif block_type == "themes":
                block["themes"] = [
                    merged.get(f"block_theme_{index}_{position}", "")
                    for position in range(MAX_THEME_REFS)
                ]
            elif block_type == "verification":
                block["steps"] = [
                    {"label": merged.get(f"block_step_label_{index}_{position}", ""),
                     "text": merged.get(f"block_step_text_{index}_{position}", "")}
                    for position in range(MAX_STEPS)
                ]
        else:
            block.update(
                text=merged.get(f"block_text_{index}", ""),
                title=merged.get(f"block_title_{index}", ""),
                note=merged.get(f"block_note_{index}", ""),
                eyebrow=merged.get(f"block_eyebrow_{index}", ""),
                label=merged.get(f"block_label_{index}", ""),
                series_id=merged.get(f"block_series_{index}", ""),
                derived_key=merged.get(f"block_derived_{index}", ""),
                chart_slug=merged.get(f"block_chart_{index}", ""),
            )
        if block_type in ("verification", "sources"):
            label_value = merged.get(f"block_link_label_{index}", "")
            href = merged.get(f"block_link_href_{index}", "")
            if label_value or href:
                block["action"] = {"label": label_value, "href": href}
        blocks.append(block)
    return {
        "title": fields.get("title", ""),
        "introduction": fields.get("introduction", ""),
        "section": fields.get("section", ""),
        "initial_cards": fields.get("initial_cards", ""),
        "compact": fields.get("compact", "") == "1",
        "blocks": blocks,
    }


def apply_block_control(body: dict, controls: dict[str, str]) -> dict:
    """Move or remove one rendered block; the whole document is saved afterwards."""
    if len(controls) != 1:
        raise FormError("o formulário traz mais de uma ação de bloco")
    blocks = body["blocks"]
    name, _ = next(iter(controls.items()))
    match = _CONTROL.fullmatch(name)
    assert match is not None  # parse_form only admits this shape
    action, index = match.group(1), int(match.group(2))
    if index >= len(blocks):
        raise FormError(f"bloco {index + 1}: não existe no formulário")
    if action == "remove":
        del blocks[index]
    elif action == "move_up" and index > 0:
        blocks[index - 1], blocks[index] = blocks[index], blocks[index - 1]
    elif action == "move_down" and index < len(blocks) - 1:
        blocks[index], blocks[index + 1] = blocks[index + 1], blocks[index]
    return body


def document_from_fields(kind: str, fields: dict[str, str],
                         controls: dict[str, str]) -> dict:
    if kind == "chart":
        if controls or fields.get("op", "save") != "save":
            raise FormError("um gráfico não tem blocos")
        return chart_body(fields)
    body = page_body(fields)
    if controls:
        return apply_block_control(body, controls)
    op = fields.get("op", "save")
    if op == "save":
        return body
    if op == "add":
        if len(body["blocks"]) >= MAX_BLOCKS:
            raise FormError(f"uma página tem no máximo {MAX_BLOCKS} blocos")
        body["blocks"].append(add_block(fields))
        return body
    raise FormError(f"ação de editor desconhecida: {op}")


# --- typed pre-check and field location ------------------------------------------------------

_FIELD_TEXT = {
    "title": "título", "introduction": "introdução", "section": "secção",
    "initial_cards": "cartões na primeira vista", "compact": "apresentação compacta",
    "series_a": "série A", "series_b": "série B", "series_extra": "série adicional",
    "derived_key": "série calculada", "window": "janela", "scale": "escala",
    "frequency": "frequência", "transform": "transformação", "base": "ano base",
    "comparison_group": "categoria de comparação", "day": "dia UTC",
    "note": "nota", "text": "texto", "label": "etiqueta", "href": "endereço",
    "coverage": "cobertura temporal",
    "themes": "temas", "steps": "passos", "actions": "ligações", "search": "pesquisa de séries",
}


def _field_label(loc) -> str:
    parts = [part for part in loc if isinstance(part, str) and part not in ("blocks",)]
    for part in reversed(parts):
        if part in _FIELD_TEXT:
            return _FIELD_TEXT[part]
    return "campo"


_BLOCK_MEMBERS = frozenset(
    {"text", "heading", "hero", "themes", "verification", "sources", "card", "chart"})


def _loc_field(kind: str, loc) -> str | None:
    """The posted field name for one typed error location.

    A discriminated block error carries the matched block model name after the block index
    (`blocks.0.hero.actions.0.label`), so that tag is stripped before the actual control is
    mapped. Nested lists map to the control the editor rendered for that position.
    """
    if not loc:
        return None
    if loc[0] != "blocks":
        return str(loc[0])
    index = loc[1]
    rest = loc[2:]
    if rest and rest[0] in _BLOCK_MEMBERS:
        rest = rest[1:]
    if not rest:
        return f"block_type_{index}"
    head = rest[0]
    if head == "type":
        return f"block_type_{index}"
    if head in ("text", "series_id", "chart_slug", "label", "eyebrow", "title",
                "note", "counts", "freshness", "search"):
        return f"block_{head}_{index}"
    if head == "derived_key":
        return f"block_derived_{index}"
    if head == "actions" and len(rest) >= 3:
        return f"block_link_{rest[2]}_{index}_{rest[1]}"
    if head == "action" and len(rest) >= 2:
        return f"block_link_{rest[1]}_{index}"
    if head == "steps" and len(rest) >= 3:
        return f"block_step_{rest[2]}_{index}_{rest[1]}"
    if head == "themes":
        position = rest[1] if len(rest) >= 2 and isinstance(rest[1], int) else 0
        return f"block_theme_{index}_{position}"
    return str(loc[0])


def _model_message(kind: str, loc, error: dict) -> str:
    label_value = _field_label(loc)
    prefix = ""
    if loc and loc[0] == "blocks" and len(loc) >= 2:
        prefix = f"Bloco {loc[1] + 1}: "
    kind_name = error.get("type", "")
    if kind_name in ("string_too_short", "missing"):
        message = f"{prefix}{label_value} é obrigatório."
    elif kind_name in ("string_too_long", "too_long"):
        message = f"{prefix}{label_value} excede o tamanho permitido."
    elif kind_name == "literal_error":
        message = f"{prefix}{label_value}: escolha uma das opções apresentadas."
    elif kind_name in ("string_pattern_mismatch", "value_error"):
        message = f"{prefix}{label_value} não tem o formato esperado."
    else:
        message = f"{prefix}{label_value}: valor inválido."
    return message if prefix else message[:1].upper() + message[1:]


def _validation_error(kind: str, exc: ValidationError) -> FormError:
    errors = exc.errors()
    if not errors:
        return FormError("documento inválido: corrija os campos assinalados",
                         tech=str(exc))
    error = errors[0]
    loc = tuple(error.get("loc") or ())
    field_name = _loc_field(kind, loc)
    anchor = (f"bloco-{loc[1] + 1}" if loc and loc[0] == "blocks" and len(loc) >= 2
              else "identity-card" if field_name in ("title", "introduction", "section")
              else None)
    return FormError(_model_message(kind, loc, error), field=field_name, anchor=anchor,
                     tech=str(exc))


def validate_document(kind: str, body: dict) -> None:
    """Run the same typed document gate as the service, to locate an error before HTTP."""
    try:
        documents.canonical_for(kind, body)
    except ValidationError as exc:
        raise _validation_error(kind, exc) from None
    except documents.CmsDocumentError as exc:
        raise FormError(str(exc), tech=str(exc)) from None


def note_field(create: bool, action: str, fields: dict[str, str]) -> str:
    if create:
        return "note"
    if action == "save":
        return "draft-note"
    if action == "publish":
        return "publish-note"
    if action == "unpublish":
        return "unpublish-note"
    if action == "restore":
        return f"restore-note-{fields.get('revision_id', '')}"
    if action == "duplicate":
        return "duplicate-note"
    return "note"


def _dom_field(kind: str, fields: dict[str, str], name: str, *, create: bool,
               action: str) -> str | None:
    if name == "version" or name == "block_count":
        return None
    if create:
        prefix = "new-page" if kind == "page" else "new-chart"
        if name == "slug":
            return f"{prefix}-slug"
        if name == "title":
            return f"{prefix}-title"
        if name == "introduction":
            return f"{prefix}-intro"
        if name == "note_text":
            return f"{prefix}-note"
        if name == "note":
            return f"{prefix}-reason" if kind == "chart" else f"{prefix}-note"
        if name == "section":
            return f"{prefix}-section"
        if name == "initial_cards":
            return f"{prefix}-initial-cards"
        if name == "compact":
            return f"{prefix}-compact"
        if name == "series_a":
            return f"{prefix}-series-0"
        if name == "series_b":
            return f"{prefix}-series-1"
        if name.startswith("series_extra_"):
            return f"{prefix}-series-{int(name.rsplit('_', 1)[1]) + 2}"
        if name.startswith("axis_"):
            return f"{prefix}-axis-{name.rsplit('_', 1)[1]}"
        if name in ("derived_key", "window", "scale", "frequency", "transform", "base",
                    "comparison_group", "day", "coverage"):
            control = "derived" if name == "derived_key" else (
                "group" if name == "comparison_group" else name)
            return f"{prefix}-{control}"
        return f"{prefix}-{name.replace('_', '-')}"
    if name == "note":
        return note_field(False, action, fields)
    if kind == "chart":
        if name == "title":
            return "chart-title"
        if name == "note_text":
            return "chart-note"
        if name == "series_a":
            return "chart-series-0"
        if name == "series_b":
            return "chart-series-1"
        if name.startswith("series_extra_"):
            return f"chart-series-{int(name.rsplit('_', 1)[1]) + 2}"
        if name.startswith("axis_"):
            return f"chart-axis-{name.rsplit('_', 1)[1]}"
        if name == "derived_key":
            return "chart-derived"
        if name == "comparison_group":
            return "chart-group"
        if name in ("window", "scale", "frequency", "transform", "base", "day", "coverage"):
            return f"chart-{name}"
        return name.replace("_", "-")
    if name.startswith("block_"):
        return name.replace("_", "-")
    if name in ("title", "introduction"):
        return f"doc-{'title' if name == 'title' else 'introduction'}"
    if name == "section":
        return "doc-section"
    if name == "initial_cards":
        return "doc-initial-cards"
    if name == "compact":
        return "doc-compact"
    if name == "new_slug":
        return "duplicate-slug"
    return name.replace("_", "-")


def form_error_view(kind: str, fields: dict[str, str], exc: FormError, *,
                    create: bool = False, action: str = "save") -> FormError:
    """Fill the DOM field and open disclosure for a refused form, keeping the receipt."""
    if exc.field is None:
        message = str(exc)
        if "motivo" in message:
            exc.field = "note"
        elif "título" in message:
            exc.field = "title"
        elif "secção" in message:
            exc.field = "section"
        elif "série A" in message or "pelo menos uma série" in message:
            exc.field = "series_a"
        elif "ano base" in message:
            exc.field = "base"
        elif "categoria" in message:
            exc.field = "comparison_group"
        elif "dia UTC" in message or "dia" in message and "UTC" in message:
            exc.field = "day"
    dom = _dom_field(kind, fields, exc.field, create=create, action=action) \
        if exc.field else None
    if dom is not None:
        exc.field = dom
    if create:
        exc.anchor = "nova-pagina" if kind == "page" else "novo-grafico"
    elif exc.anchor is None:
        if exc.field and exc.field.startswith("block-"):
            match = re.match(r"block-[^-]+-(\d+)", exc.field)
            if match:
                exc.anchor = f"bloco-{int(match.group(1)) + 1}"
        elif exc.field in ("doc-title", "doc-introduction", "doc-section",
                           "doc-initial-cards", "doc-compact"):
            exc.anchor = "identity-card"
    return exc
