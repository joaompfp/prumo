"""Reader-facing metadata for every public route.

Canonical addresses are built from the one owner-approved public origin, never from Host,
X-Forwarded-Host or X-Forwarded-Proto. Routes pass the view they actually prepared, so the
title, description and Open Graph tags describe that page without inventing data.
"""
from dataclasses import dataclass
from urllib.parse import quote

CANONICAL_ORIGIN = "https://joao.date/dados"
DEFAULT_TITLE = "Prumo - estatísticas oficiais com proveniência"
DEFAULT_DESCRIPTION = (
    "Estatísticas oficiais de Portugal, da Europa e do mundo, cada valor ligado à publicação "
    "original e à data em que foi recolhido e verificado."
)
INDEX = "index, follow"
NOINDEX = "noindex, follow"
DESCRIPTION_LIMIT = 200


@dataclass(frozen=True)
class PageMeta:
    title: str
    description: str
    canonical: str | None = None
    robots: str = INDEX
    og_type: str = "website"


DEFAULT_META = PageMeta(DEFAULT_TITLE, DEFAULT_DESCRIPTION, None, NOINDEX)
# The authenticated CMS preview renders the public templates without a public meta; it is
# private and must never be indexed by either the meta or the response header.
PREVIEW_META = PageMeta(DEFAULT_TITLE, DEFAULT_DESCRIPTION, None, "noindex, nofollow")


def canonical_url(path: str) -> str:
    """An absolute canonical URL for an application path, never for a request header."""
    value = path if path.startswith("/") else "/" + path
    if value != "/":
        value = value.rstrip("/")
    return CANONICAL_ORIGIN + quote(value, safe="/-._~")


def _description(text: str, limit: int = DESCRIPTION_LIMIT) -> str:
    clean = " ".join(text.split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit - 3].rsplit(" ", 1)[0]
    return cut + "..."


def _sentence(text: str) -> str:
    """A fragment that already carries its own final punctuation is not terminated twice."""
    return text if text.endswith(".") else text + "."


def _article(title: str, description: str, path: str) -> PageMeta:
    return PageMeta(f"{title} - Prumo", _description(description), canonical_url(path),
                    INDEX, "article")


def series_meta(page) -> PageMeta:
    series = page.series
    description = (f"{series.title}. {series.geography_text}, {series.frequency_text}. "
                   f"Unidade: {_sentence(series.unit_text)} Fonte: {series.source_title}. "
                   f"Último valor em {series.latest.period_text}.")
    return _article(series.title, description, f"/series/{series.id}")


def derived_meta(page) -> PageMeta:
    description = (f"Série calculada pelo Prumo a partir de {page.base_title}. "
                   f"Unidade: {_sentence(page.unit_text)} "
                   f"Último valor em {page.latest.period_text}.")
    return _article(page.title, description, f"/calculadas/{page.key}")


def cms_page_meta(page, path: str) -> PageMeta:
    introduction = page.introduction[0] if page.introduction else ""
    description = introduction or (f"{page.section_text}. Página editorial do Prumo com "
                                   f"valores oficiais e proveniência.")
    return _article(page.title, description, path)


def cms_chart_meta(view, path: str) -> PageMeta:
    description = view.note or (f"{view.frequency_text}. {view.window_text}. "
                                f"Gráfico editorial do Prumo com valores oficiais.")
    return _article(view.title, description, path)


def chart_path(view) -> str:
    """The canonical address of a published chart: comparisons live under /comparar."""
    return (f"/comparar/{view.slug}" if view.comparison_group is not None
            else f"/graficos/{view.slug}")


def home_meta(template: str, context: dict, status: int) -> PageMeta:
    page = context.get("page")
    if status >= 500:
        return noindex_meta("Início indisponível - Prumo",
                            "A página inicial publicada não pode ser lida neste momento.")
    if template == "cms_home.html" and page is not None:
        return cms_page_meta(page, "/")
    if template == "home_unpublished.html":
        return PageMeta("Início - Prumo", "A página inicial do Prumo está por publicar.",
                        canonical_url("/"), INDEX)
    return PageMeta(DEFAULT_TITLE, DEFAULT_DESCRIPTION, canonical_url("/"), INDEX)


def theme_meta(page) -> PageMeta:
    description = f"{page.total} séries publicadas nesta secção do catálogo do Prumo."
    return _article(page.title, description, f"/temas/{page.code}")


def search_meta(page, *, indexable: bool) -> PageMeta:
    title = f"Pesquisa: {page.query} - Prumo" if page.query else "Catálogo de séries - Prumo"
    description = (f"{page.total} séries publicadas no catálogo do Prumo, com indicador, "
                   f"geografia, fonte e frequência identificados.")
    return PageMeta(title, _description(description),
                    canonical_url("/pesquisa") if indexable else None,
                    INDEX if indexable else NOINDEX)


def sources_meta(page) -> PageMeta:
    count = len(page.published)
    if count == 1:
        description = "Fonte, licença e atribuição da instituição publicada pelo Prumo."
    else:
        description = (f"Fontes, licenças e atribuições das {count} instituições publicadas "
                       f"pelo Prumo.")
    return PageMeta("Fontes e licenças - Prumo", _description(description),
                    canonical_url("/fontes"), INDEX)


def methodology_meta() -> PageMeta:
    return PageMeta(
        "Metodologia - Prumo",
        "Como o Prumo recolhe, valida e verifica cada número, e o que deliberadamente não faz.",
        canonical_url("/metodologia"), INDEX)


def comparisons_meta(*, indexable: bool = True) -> PageMeta:
    return PageMeta("Comparações - Prumo",
                    "Indicadores relacionados, com escalas, períodos e proveniência "
                    "identificados.",
                    canonical_url("/comparar") if indexable else None,
                    INDEX if indexable else NOINDEX)


def pages_meta() -> PageMeta:
    return PageMeta("Páginas - Prumo",
                    "Leituras editoriais dos números oficiais, cada valor ligado à fonte e "
                    "à data da recolha.",
                    canonical_url("/paginas"), INDEX)


def notebook_meta(title: str) -> PageMeta:
    return noindex_meta(title, "Exploração de séries no Caderno do Prumo; a composição não "
                               "é guardada.")


def notebook_error_meta() -> PageMeta:
    return noindex_meta("Rever configuração do Caderno - Prumo",
                        "Um dos parâmetros do Caderno não é válido.")


def noindex_meta(title: str, description: str) -> PageMeta:
    return PageMeta(title, _description(description), None, NOINDEX)


def error_meta(status: int) -> PageMeta:
    if status == 404:
        return noindex_meta("Página não encontrada - Prumo",
                            "O endereço não corresponde a nenhuma página publicada.")
    if status == 503:
        return noindex_meta("Serviço indisponível - Prumo",
                            "Esta página não está disponível neste momento.")
    return noindex_meta(DEFAULT_TITLE, "Esta página não está disponível.")
