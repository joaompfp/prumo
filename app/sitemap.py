"""The public sitemap, resolved from one read-only snapshot.

Only addresses that answer 200 are listed: the static editorial surfaces, published CMS
documents that still render, served primary series and served calculated series. A chart
assigned to a comparison appears once under `/comparar`. `lastmod` is a stored receipt or
publication time and is omitted when no such time can be grounded.
"""
from dataclasses import dataclass
from datetime import datetime
from xml.sax.saxutils import escape

from app import cms_reads, seo
from ingest.db import Db


@dataclass(frozen=True)
class Entry:
    path: str
    lastmod: str | None = None


def _time(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return None
    return value


def _static_entries(series_rows: list[dict]) -> list[Entry]:
    entries = [Entry("/"), Entry("/pesquisa"), Entry("/fontes"), Entry("/metodologia"),
               Entry("/comparar"), Entry("/paginas")]
    themes = sorted({row["theme"] for row in series_rows if row.get("theme")})
    entries.extend(Entry(f"/temas/{theme}") for theme in themes)
    return entries


def _home_lastmod(db: Db, entries: list[Entry]) -> None:
    state = cms_reads.home_state(db)
    if state.mode == "unusable":
        entries[:] = [entry for entry in entries if entry.path != "/"]
        return
    if state.mode != "published":
        return
    published = db.cms_publication_times("page").get(cms_reads.HOME_SLUG)
    entries[:] = [Entry(entry.path, _time(published)) if entry.path == "/" else entry
                  for entry in entries]


def _cms_entries(db: Db) -> list[Entry]:
    entries: list[Entry] = []
    page_times = db.cms_publication_times("page")
    for meta in db.cms_list("page", published_only=True):
        if meta["slug"] == cms_reads.HOME_SLUG:
            continue
        if cms_reads.public_page(db, meta["slug"]) is None:
            continue
        entries.append(Entry(f"/paginas/{meta['slug']}", _time(page_times.get(meta["slug"]))))

    chart_times = db.cms_publication_times("chart")
    for meta in db.cms_list("chart", published_only=True):
        view = cms_reads.public_chart(db, meta["slug"])
        if view is None:
            continue
        entries.append(Entry(seo.chart_path(view), _time(chart_times.get(meta["slug"]))))
    return entries


def build(db: Db) -> tuple[Entry, ...]:
    series_rows = db.public_sitemap_series()
    entries = _static_entries(series_rows)
    _home_lastmod(db, entries)
    entries.extend(_cms_entries(db))
    entries.extend(Entry(f"/series/{row['id']}", _time(row["lastmod"]))
                   for row in series_rows)
    entries.extend(Entry(f"/calculadas/{row['key']}", _time(row["lastmod"]))
                   for row in db.public_sitemap_derived())
    return tuple(entries)


def render(entries: tuple[Entry, ...]) -> str:
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for entry in entries:
        lines.append("  <url>")
        lines.append(f"    <loc>{escape(seo.canonical_url(entry.path))}</loc>")
        if entry.lastmod:
            lines.append(f"    <lastmod>{escape(entry.lastmod)}</lastmod>")
        lines.append("  </url>")
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"
