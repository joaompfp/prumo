"""Public discovery documents, generated as plain text without reading any data.

`llms.txt` describes the published site for language models; `robots.txt` only states the
crawl rule and the one canonical sitemap. Both are static text built from `seo.canonical_url`,
so they never depend on the request host, the mount prefix, the database or the network.
"""
from app import seo

SUMMARY = (
    "Estatísticas oficiais de Portugal, da Europa e do mundo, com cada valor ligado à "
    "publicação original, à data de recolha e ao método usado."
)

LLMS_BODY = f"""# Prumo

> {SUMMARY}

## Entrada no catálogo

- [Início]({seo.canonical_url("/")}): apresentação do Prumo e das leituras em destaque.
- [Pesquisa e catálogo]({seo.canonical_url("/pesquisa")}): procura por indicador, tema, \
geografia, fonte e frequência.

## Comparações e leituras editoriais

- [Comparações]({seo.canonical_url("/comparar")}): indicadores relacionados, com escalas, \
períodos e proveniência identificados.
- [Páginas]({seo.canonical_url("/paginas")}): leituras editoriais que citam valores oficiais \
e os distinguem da interpretação.

## Fontes e método

- [Fontes e licenças]({seo.canonical_url("/fontes")}): instituições publicadas, licenças e \
atribuições.
- [Metodologia]({seo.canonical_url("/metodologia")}): recolha, validação, verificação e \
limites do que o Prumo publica.

## Como ler os valores

- Arredondamento: o valor apresentado nas páginas e nos gráficos segue as casas decimais \
editoriais de cada série e pode diferir do valor exato.
- Valor exato e CSV: o ficheiro CSV de cada série publicada contém o valor exato e a série \
completa, e é obtido a partir da respetiva página.
- Amostragem: cada série identifica a frequência e o período observados; o Prumo não \
interpola nem estima observações em falta.
- Séries calculadas: as séries em /calculadas resultam de cálculo do Prumo sobre séries \
oficiais identificadas na própria página, não de uma publicação original.
- Interpretação editorial: as páginas em /paginas são interpretação do Prumo e estão \
separadas dos valores oficiais que citam.

## Indexação

- [Sitemap]({seo.canonical_url("/sitemap.xml")}): endereços públicos que respondem com \
conteúdo publicado.
"""


def llms_text() -> str:
    """The complete `llms.txt` body: one H1, a summary and linked sections."""
    return LLMS_BODY


def robots_text() -> str:
    """Allow crawling and advertise the one canonical sitemap, independent of the host."""
    return f"User-agent: *\nAllow: /\n\nSitemap: {seo.canonical_url('/sitemap.xml')}\n"
