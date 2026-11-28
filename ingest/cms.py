"""Typed, bounded documents for the statistics CMS. No I/O and no SQL.

A document body is authored configuration: text, section/block structure and references to
registry series and library charts. It never carries observation values, units or HTML. The
storage layer keeps the canonical JSON produced here, one immutable revision at a time.

Slugs are external keys: lower-kebab-case, at most 60 characters, and never edited in place
(duplicate a document to get a new address).
"""

import html
import json
import re
from datetime import date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

Kind = Literal["page", "chart"]
Section = Literal["economy", "demography", "energy", "general"]
# Authored CMS window vocabulary. The built-in series pages keep their existing 10/25/max
# choices; the service layer maps these four values onto the shared chart preparation.
Window = Literal["max", "1y", "5y", "10y"]
Scale = Literal["single", "dual"]
Frequency = Literal["original", "annual"]
Transform = Literal["original", "base100", "pp"]
ComparisonGroup = Literal["portugal", "countries", "general"]

KINDS = ("page", "chart")
MAX_SLUG = 60
MAX_TITLE = 160
MAX_BLOCKS = 20  # twelve curated cards plus the five authored home sections, with edit margin
MAX_TEXT = 4000
MAX_REFERENCE = 200
MAX_ACTIONS = 4
MAX_THEME_REFS = 6
MAX_STEPS = 6
MAX_SERIES = 6
MAX_EXTRA_SERIES = MAX_SERIES - 2
MAX_INITIAL_CARDS = 12

_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
_REFERENCE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,199}\Z")
_DAY_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}\Z")
_BASE_YEAR_RE = re.compile(r"[0-9]{4}\Z")

# The project forbids U+2014 in authored copy in every spelling. Detection only: the bytes the
# author typed are preserved, or the document is refused. The patterns are assembled so this
# source file itself never contains a forbidden spelling.
_EM_DASH = chr(0x2014)
_BACKSLASH = chr(92)
_EM_DASH_PATTERNS = (
    re.compile(_EM_DASH),
    re.compile(r"&(?:#0*8212|#x0*2014|mdash);?", re.IGNORECASE),
    re.compile("%" + "e2" + "%" + "80" + "%" + "94", re.IGNORECASE),
    re.compile(re.escape(_BACKSLASH) + r"+u(?:0{0,3})?2014", re.IGNORECASE),
    re.compile(re.escape(_BACKSLASH) + r"+u\{0*2014\}", re.IGNORECASE),
    re.compile(re.escape(_BACKSLASH) + r"+U00002014", re.IGNORECASE),
    re.compile(re.escape(_BACKSLASH) + r"+N\{EM DASH\}", re.IGNORECASE),
    re.compile(re.escape(_BACKSLASH) + r"+\{?0*2014\}?(?![0-9A-Fa-f])", re.IGNORECASE),
)


class CmsDocumentError(ValueError):
    """A document outside the typed contract (kind, slug, JSON or canonical form)."""


def validate_kind(kind: str) -> str:
    if kind not in KINDS:
        raise CmsDocumentError(
            f"unknown document kind {kind!r}; expected one of {', '.join(KINDS)}")
    return kind


def validate_slug(slug: str) -> str:
    """Lower-kebab-case external key, 1..60 characters, immutable after creation."""
    if not isinstance(slug, str):
        raise CmsDocumentError("slug must be a string")
    if not 1 <= len(slug) <= MAX_SLUG:
        raise CmsDocumentError(f"slug must be 1..{MAX_SLUG} characters")
    if not _SLUG_RE.fullmatch(slug):
        raise CmsDocumentError(
            f"slug {slug!r} is not lower-kebab-case (letters/digits separated by hyphens)")
    return slug


def _has_em_dash(text: str) -> bool:
    """Detect every spelling without rewriting the authored bytes."""
    if any(pattern.search(text) for pattern in _EM_DASH_PATTERNS):
        return True
    decoded = html.unescape(text)
    return decoded != text and any(
        pattern.search(decoded) for pattern in _EM_DASH_PATTERNS)


def _validate_text(value: str, field: str, *, allow_empty: bool) -> str:
    if not allow_empty and not value.strip():
        raise ValueError(f"{field} must not be empty")
    for char in value:
        if ord(char) < 32 and char not in "\r\n\t":
            raise ValueError(f"{field} contains a control character")
    if _has_em_dash(value):
        raise ValueError(
            f"{field} must not contain a literal or encoded em dash; use an ASCII hyphen")
    return value


def _validate_reference(value: str, field: str) -> str:
    if len(value) > MAX_REFERENCE or not _REFERENCE_RE.fullmatch(value):
        raise ValueError(f"{field} must be a registry reference, not free text")
    return value


def _validate_href(value: str) -> str:
    """An authored link is a bounded path inside this site, never a scheme or free URL."""
    if not value.startswith("/") or value.startswith("//"):
        raise ValueError("href must be a site-relative path starting with one slash")
    if "\\" in value or any(char.isspace() or ord(char) < 32 for char in value):
        raise ValueError("href must not contain whitespace, control characters or backslashes")
    if len(value) > MAX_REFERENCE:
        raise ValueError(f"href must be at most {MAX_REFERENCE} characters")
    return value


class _CmsModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TextBlock(_CmsModel):
    type: Literal["text"]
    text: str = Field(min_length=1, max_length=MAX_TEXT)

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        return _validate_text(value, "text", allow_empty=False)


class CardBlock(_CmsModel):
    type: Literal["card"]
    series_id: str = Field(min_length=1, max_length=MAX_REFERENCE)
    derived_key: str | None = Field(default=None, max_length=MAX_REFERENCE)
    label: str | None = Field(default=None, max_length=MAX_TITLE)

    @field_validator("series_id")
    @classmethod
    def _series(cls, value: str) -> str:
        return _validate_reference(value, "series_id")

    @field_validator("derived_key")
    @classmethod
    def _derived(cls, value: str | None) -> str | None:
        return None if value is None else _validate_reference(value, "derived_key")

    @field_validator("label")
    @classmethod
    def _label(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_text(value, "label", allow_empty=False)


class ChartBlock(_CmsModel):
    type: Literal["chart"]
    chart_slug: str = Field(min_length=1, max_length=MAX_SLUG)

    @field_validator("chart_slug")
    @classmethod
    def _chart_slug(cls, value: str) -> str:
        return validate_slug(value)


class Action(_CmsModel):
    """One authored link. The target is a site path, so the renderer only prefixes the mount."""

    label: str = Field(min_length=1, max_length=MAX_TITLE)
    href: str = Field(min_length=1, max_length=MAX_REFERENCE)

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        return _validate_text(value, "label", allow_empty=False)

    @field_validator("href")
    @classmethod
    def _href(cls, value: str) -> str:
        return _validate_href(value)


class Step(_CmsModel):
    """One step of the verification chain: a short label plus its explanation."""

    label: str = Field(min_length=1, max_length=MAX_TITLE)
    text: str = Field(min_length=1, max_length=MAX_TEXT)

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        return _validate_text(value, "label", allow_empty=False)

    @field_validator("text")
    @classmethod
    def _text(cls, value: str) -> str:
        return _validate_text(value, "text", allow_empty=False)


class HeroBlock(_CmsModel):
    """The home masthead. Counts and freshness are live flags, never stored numbers or text."""

    type: Literal["hero"]
    eyebrow: str = Field(default="", max_length=MAX_TITLE)
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str = Field(default="", max_length=MAX_TEXT)
    counts: bool = False
    freshness: bool = False
    search: bool = False
    actions: list[Action] = Field(default_factory=list, max_length=MAX_ACTIONS)

    @field_validator("eyebrow")
    @classmethod
    def _eyebrow(cls, value: str) -> str:
        return _validate_text(value, "eyebrow", allow_empty=True)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _validate_text(value, "note", allow_empty=True)


class HeadingBlock(_CmsModel):
    """A section head: the only section copy the current home needs besides the body blocks."""

    type: Literal["heading"]
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str = Field(default="", max_length=MAX_TEXT)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _validate_text(value, "note", allow_empty=True)


class ThemesBlock(_CmsModel):
    """The theme directory. References are theme codes; titles, blurbs and counts read live."""

    type: Literal["themes"]
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str = Field(default="", max_length=MAX_TEXT)
    themes: list[Annotated[str, AfterValidator(
        lambda code: _validate_reference(code, "theme"))]] = Field(
            min_length=1, max_length=MAX_THEME_REFS)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _validate_text(value, "note", allow_empty=True)

    @field_validator("themes")
    @classmethod
    def _themes(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("themes must not repeat a theme code")
        return value


class VerificationBlock(_CmsModel):
    type: Literal["verification"]
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    steps: list[Step] = Field(min_length=1, max_length=MAX_STEPS)
    action: Action | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)


class SourcesBlock(_CmsModel):
    type: Literal["sources"]
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str = Field(default="", max_length=MAX_TEXT)
    action: Action | None = None

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _validate_text(value, "note", allow_empty=True)


Block = Annotated[
    TextBlock | CardBlock | ChartBlock | HeroBlock | HeadingBlock | ThemesBlock
    | VerificationBlock | SourcesBlock,
    Field(discriminator="type"),
]


class PageDocument(_CmsModel):
    title: str = Field(min_length=1, max_length=MAX_TITLE)
    introduction: str = Field(default="", max_length=MAX_TEXT)
    section: Section
    blocks: list[Block] = Field(max_length=MAX_BLOCKS)
    # Reader layout is optional so every older revision stays canonical and restorable.
    # None means the complete card run; compact only tightens the authored page shell.
    initial_cards: int | None = Field(default=None, ge=1, le=MAX_INITIAL_CARDS)
    compact: bool = False

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("introduction")
    @classmethod
    def _introduction(cls, value: str) -> str:
        return _validate_text(value, "introduction", allow_empty=True)


class ChartDocument(_CmsModel):
    """One authored chart definition: ordered references plus an optional analytical view.

    `series_a` and the optional `series_b` keep every older revision canonical. `series_extra`
    extends the same ordered selection to at most six distinct references; `derived_key` stays a
    single-series library chart. `axes` is null for validated automatic allocation, otherwise one
    explicit 0/1 assignment per selected series (left/right), never inferred from series order.
    """

    title: str = Field(min_length=1, max_length=MAX_TITLE)
    note: str = Field(max_length=MAX_TEXT)
    series_a: str = Field(min_length=1, max_length=MAX_REFERENCE)
    series_b: str | None = Field(default=None, max_length=MAX_REFERENCE)
    series_extra: list[str] = Field(default_factory=list, max_length=MAX_EXTRA_SERIES)
    derived_key: str | None = Field(default=None, max_length=MAX_REFERENCE)
    window: Window
    scale: Scale
    day: str | None = None
    axes: list[int] | None = None
    frequency: Frequency = "original"
    transform: Transform = "original"
    base: str | None = None
    comparison_group: ComparisonGroup | None = None
    coverage: Literal["common", "all"] = "common"
    notebook_example: bool = False

    @field_validator("coverage")
    @classmethod
    def _coverage_contract(cls, value, info):
        if value == "all" and (info.data.get("derived_key") is not None or
                info.data.get("frequency", "original") != "original" or
                info.data.get("transform", "original") != "original"):
            raise ValueError("todos os períodos requer valores e frequência originais")
        return value

    @property
    def series_ids(self) -> tuple[str, ...]:
        """The ordered selected series references, never the derived companion key."""
        ids = [self.series_a]
        if self.series_b is not None:
            ids.append(self.series_b)
        ids.extend(self.series_extra)
        return tuple(ids)

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _validate_text(value, "title", allow_empty=False)

    @field_validator("note")
    @classmethod
    def _note(cls, value: str) -> str:
        return _validate_text(value, "note", allow_empty=True)

    @field_validator("series_a")
    @classmethod
    def _series_a(cls, value: str) -> str:
        return _validate_reference(value, "series_a")

    @field_validator("series_b")
    @classmethod
    def _series_b(cls, value: str | None) -> str | None:
        return None if value is None else _validate_reference(value, "series_b")

    @field_validator("series_extra")
    @classmethod
    def _series_extra(cls, value: list[str]) -> list[str]:
        return [_validate_reference(item, "series_extra") for item in value]

    @field_validator("derived_key")
    @classmethod
    def _derived(cls, value: str | None) -> str | None:
        return None if value is None else _validate_reference(value, "derived_key")

    @field_validator("day")
    @classmethod
    def _day(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _DAY_RE.fullmatch(value):
            raise ValueError("day must be an ISO date (YYYY-MM-DD)")
        try:
            date.fromisoformat(value)
        except ValueError:
            raise ValueError(f"day {value!r} is not a real calendar date") from None
        return value

    @field_validator("axes")
    @classmethod
    def _axes(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return None
        if any(axis not in (0, 1) for axis in value):
            raise ValueError("axes must assign 0 (left) or 1 (right) to every selected series")
        return value

    @field_validator("base")
    @classmethod
    def _base(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _BASE_YEAR_RE.fullmatch(value) or not 1 <= int(value) <= 9999:
            raise ValueError("base must be a four-digit reference year")
        return value

    @model_validator(mode="after")
    def _coherent(self) -> "ChartDocument":
        series = self.series_ids
        if len(series) > MAX_SERIES:
            raise ValueError(f"a chart selects at most {MAX_SERIES} distinct series")
        if len(set(series)) != len(series):
            raise ValueError("every selected series reference must be distinct")
        if self.derived_key is not None and len(series) != 1:
            raise ValueError("derived_key is only allowed on a single-series chart")
        if len(series) == 1 and self.scale != "single":
            raise ValueError("a single-series chart uses the single scale")
        if self.axes is not None:
            if len(self.axes) != len(series):
                raise ValueError("axes must assign one axis to every selected series")
            if self.scale == "single" and any(axis != 0 for axis in self.axes):
                raise ValueError("a single-scale chart uses only the left axis")
            if self.scale == "dual" and (0 not in self.axes or 1 not in self.axes):
                raise ValueError("a dual chart needs at least one series on each axis")
        if self.transform != "original" and self.frequency != "annual":
            raise ValueError("a transformation requires the annual frequency")
        if self.transform != "original" and self.scale != "single":
            raise ValueError("a transformed view uses the single scale")
        if self.transform != "original" and self.axes is not None \
                and any(axis != 0 for axis in self.axes):
            raise ValueError("a transformed view shares one left axis")
        if self.base is not None and self.transform == "original":
            raise ValueError("base only accompanies a base100 or pp transformation")
        if self.day is not None and (self.frequency == "annual"
                                     or self.transform != "original"):
            raise ValueError("an annual or transformed view does not select a UTC day")
        if self.derived_key is not None and (
                self.series_extra or self.axes is not None or self.frequency != "original"
                or self.transform != "original" or self.comparison_group is not None):
            raise ValueError("a derived chart keeps its single-series library definition")
        return self


Document = PageDocument | ChartDocument


def _reject_constant(value: str) -> None:
    raise CmsDocumentError(f"non-finite JSON constant {value!r} is not allowed")


def _loads(body_json: str) -> object:
    try:
        return json.loads(body_json, parse_constant=_reject_constant)
    except (TypeError, ValueError) as exc:
        raise CmsDocumentError(f"invalid JSON: {exc}") from None


def parse_body(kind: str, body_json: str | bytes | dict) -> Document:
    """Parse one body for `kind` into its typed document, refusing unknown fields."""
    kind = validate_kind(kind)
    if isinstance(body_json, (bytes, bytearray)):
        try:
            body_json = bytes(body_json).decode("utf-8")
        except UnicodeDecodeError as exc:
            raise CmsDocumentError(f"document body is not UTF-8: {exc}") from None
    if isinstance(body_json, str):
        data = _loads(body_json)
    elif isinstance(body_json, dict):
        data = body_json
    else:
        raise CmsDocumentError("document body must be JSON text or an object")
    if not isinstance(data, dict):
        raise CmsDocumentError("document body must be a JSON object")
    if kind == "page":
        return PageDocument.model_validate(data)
    return ChartDocument.model_validate(data)


def shape_problem(document: Document) -> str | None:
    """Render invariants that are not part of the stored JSON schema.

    A page renders exactly one top-level heading, so at most one HeroBlock may carry it.
    This is deliberately not a pydantic model validator: bodies stored before the rule
    existed must stay parseable (canonical, restorable and visible in the editor). The
    canonical save path and every publication check it explicitly.
    """
    if isinstance(document, PageDocument):
        heroes = sum(isinstance(block, HeroBlock) for block in document.blocks)
        if heroes > 1:
            return "a página tem mais de um cabeçalho de abertura; use apenas um"
    return None


def canonical_body(document: Document) -> str:
    """Stable JSON text: sorted keys, compact separators, Unicode kept as authored.

    Optional fields that were absent from the stored body stay absent. That is what keeps an
    older revision canonical (and restorable) after a new optional field is added: the
    storage gate compares this exact text, so re-canonicalizing must not invent defaults.
    """
    if not isinstance(document, (PageDocument, ChartDocument)):
        raise CmsDocumentError("canonical_body needs a typed PageDocument or ChartDocument")
    return json.dumps(
        document.model_dump(mode="json", exclude_unset=True),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def canonical_for(kind: str, body_json: str | bytes | dict) -> str:
    """Validate an untrusted body for `kind`, enforce authoring shape, return canonical text."""
    document = parse_body(kind, body_json)
    problem = shape_problem(document)
    if problem:
        raise CmsDocumentError(problem)
    return canonical_body(document)


def require_canonical_body(kind: str, body_json: str) -> str:
    """The storage gate: only exactly canonical, kind-valid body text is accepted."""
    if not isinstance(body_json, str):
        raise CmsDocumentError("stored body_json must be canonical JSON text")
    document = parse_body(kind, body_json)
    canonical = canonical_body(document)
    if canonical != body_json:
        raise CmsDocumentError(
            "body_json is not canonical; use canonical_for(kind, body) before storing")
    return canonical
