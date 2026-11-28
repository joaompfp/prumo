"""Reviewed catalogue vocabulary, stable comparison families and search ranking.

A family shares definitions, publisher and statistical dimensions, never just a
similar translated title. This module holds no database access or HTTP parsing.
"""
import hashlib
import json
import re
import unicodedata


def normalize(text: str) -> str:
    return ''.join(c for c in unicodedata.normalize('NFKD', text.casefold())
                   if not unicodedata.combining(c))


# Query spellings are normalized to the reader catalogue vocabulary. This does
# not equate CPI with HICP or annual unemployment with adjusted monthly rates.
ALIASES = {'electricidade': 'eletricidade', 'electricity': 'eletricidade',
           'inflation': 'inflacao', 'unemployment': 'desemprego', 'employment': 'emprego',
           'population': 'populacao', 'exports': 'exportacoes', 'imports': 'importacoes',
           'germany': 'alemanha', 'spain': 'espanha', 'france': 'franca',
           'portuguese': 'portugal', 'gdp': 'pib'}


def terms(query: str) -> tuple[str, ...]:
    return tuple(ALIASES.get(term, term) for term in normalize(query).split())


def search_text(text: str) -> str:
    return ' '.join(ALIASES.get(word, word)
                    for word in re.split(r'\s+', normalize(text)))


def family_key(row: dict) -> str:
    dimensions = tuple(row.get(key) for key in (
        'family', 'source', 'frequency', 'unit', 'multiplier', 'base_year',
        'seasonal_adjustment'))
    return hashlib.sha256(json.dumps(dimensions, ensure_ascii=True).encode()).hexdigest()[:16]


def sort_key(text: str) -> tuple[str, str]:
    """Portuguese alphabet ordering, accent-insensitive with deterministic ties."""
    return normalize(text), text.casefold()


def rank(row: dict, query_terms: tuple[str, ...], title: str, geography: str,
         family_title: str, *, prefer_portugal: bool) -> tuple:
    visible = search_text(title)
    # Exact phrase/title matches beat occurrences only in source/identifier data.
    phrase = ' '.join(query_terms)
    exact_words = bool(query_terms) and all(
        re.search(r'\b' + re.escape(term) + r'\b', visible) for term in query_terms)
    quality = 0 if phrase and normalize(family_title) == phrase else (
        1 if exact_words else 2 if phrase and phrase in visible else 3)
    national = 0 if prefer_portugal and row['geography'] in ('PT', 'Continente') else 1
    return quality, national, sort_key(family_title), sort_key(geography), row['id']
