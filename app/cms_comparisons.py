"""Discover only the operator's eligible, published comparison revisions."""
from dataclasses import dataclass

from app import cms_reads, discovery, notebook, notebook_chart
from ingest import cms as documents
from ingest.db import Db
from presentation import MissingText, base_unit_text, family_of, series_title, theme_text

GROUPS = (("portugal", "Portugal"), ("countries", "Entre países"), ("general", "Outras leituras"))


@dataclass(frozen=True)
class ComparisonSummary:
    slug: str
    title: str
    note: str
    window_text: str
    series_count: int
    series_ids: tuple[str, ...] = ()
    themes: tuple[str, ...] = ()


@dataclass(frozen=True)
class ComparisonGroup:
    code: str
    title: str
    rows: tuple[ComparisonSummary, ...]


@dataclass(frozen=True)
class ComparisonIndex:
    groups: tuple[ComparisonGroup, ...]
    query: str = ""
    theme: str = ""
    theme_options: tuple[tuple[str, str], ...] = ()
    count: int = 0


@dataclass(frozen=True)
class NotebookExample:
    title: str
    published_path: str
    notebook_path: str


def public_chart(db: Db, slug: str, lang: str = "pt") -> cms_reads.CmsChartView | None:
    view = cms_reads.public_chart(db, slug, lang)
    return view if view is not None and view.comparison_group is not None else None


def _published(db: Db, lang: str):
    """Resolve definitions once, using fresh publication and source eligibility facts."""
    catalogue = {row["id"]: {**row, "family": family_of(row["indicator_key"])}
                 for row in db.public_catalogue()}
    for meta in db.cms_list("chart", published_only=True):
        revision = db.cms_revision("chart", meta["slug"], meta["published_revision_id"])
        if revision is None:
            continue
        try:
            doc = documents.parse_body("chart", revision["body_json"])
        except (documents.CmsDocumentError, ValueError):
            continue
        if not isinstance(doc, documents.ChartDocument) or doc.comparison_group is None:
            continue
        rows = tuple(catalogue[sid] for sid in doc.series_ids if sid in catalogue)
        if cms_reads.chart_definition_problem(doc, rows):
            continue
        try:
            for row in rows:
                series_title(lang, row["family"], row["geography"])
                base_unit_text(lang, row["unit"])
        except MissingText:
            continue
        yield meta, doc, rows


def index(db: Db, lang: str = "pt", *, query: str = "", theme: str = "") -> ComparisonIndex:
    groups: dict[str, list[ComparisonSummary]] = {code: [] for code, _ in GROUPS}
    seen_themes: set[str] = set()
    terms = discovery.terms(query[:200])
    for meta, doc, rows in _published(db, lang):
        themes = tuple(sorted({row['theme'] for row in rows}))
        seen_themes.update(themes)
        haystack = discovery.search_text(doc.title + ' ' + doc.note)
        if theme and theme not in themes:
            continue
        if terms and not all(term in haystack for term in terms):
            continue
        groups[doc.comparison_group].append(ComparisonSummary(
            slug=meta['slug'], title=doc.title, note=doc.note,
            window_text=cms_reads.WINDOW_TEXT[doc.window], series_count=len(rows),
            series_ids=doc.series_ids, themes=themes))
    prepared = tuple(ComparisonGroup(code, title, tuple(rows))
                     for code, title in GROUPS if (rows := groups[code]))
    return ComparisonIndex(prepared, query[:200], theme,
        tuple((code, theme_text(lang, code)) for code in sorted(seen_themes)),
        sum(len(group.rows) for group in prepared))


def notebook_examples(db: Db, lang: str = 'pt') -> tuple[NotebookExample, ...]:
    """Examples are an explicit editable CMS choice, never a code-curated analysis."""
    examples = []
    for meta, doc, rows in _published(db, lang):
        if not doc.notebook_example or doc.window == '1y':
            continue
        # Reader addresses infer axis allocation. Do not offer a misleading copy
        # of a document whose explicit membership reverses that allocation.
        signatures = tuple(notebook_chart.axis_signature(row) for row in rows)
        scale = 'dupla' if doc.scale == 'dual' else 'comum'
        automatic = notebook_chart.allocate_axes(signatures, scale)
        if doc.axes is not None and tuple(doc.axes) != automatic.axes:
            continue
        if public_chart(db, meta['slug'], lang) is None:
            continue
        settings = notebook_chart.ChartSettings(
            mode='explicit', group=doc.series_ids, scale=scale,
            window={'max': 'max', '5y': '5a', '10y': '10a'}[doc.window],
            day=doc.day, frequency='anual' if doc.frequency == 'annual' else 'original',
            transform=doc.transform, base=doc.base, coverage=doc.coverage)
        examples.append(NotebookExample(doc.title, '/comparar/' + meta['slug'],
                                        notebook.selection_path(doc.series_ids, chart=settings)))
        if len(examples) == 6:
            break
    return tuple(examples)
