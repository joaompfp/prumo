"""Public discovery documents, generated as plain text without reading any data.

`llms.txt` describes the published site for language models; `robots.txt` only states the
crawl rule and the one canonical sitemap. Both are static text built from `seo.canonical_url`,
so they never depend on the request host, the mount prefix, the database or the network.
"""
from app import seo

SUMMARY = (
    "Estatísticas oficiais de Portugal, da Europa e do mundo: os valores oficiais ficam "
    "ligados à publicação original e à data de recolha; as séries calculadas ficam ligadas "
    "às séries de entrada e ao cálculo."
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

- Apresentação: nas páginas e nos gráficos, os valores usam até quatro algarismos \
significativos. É uma apresentação e pode diferir do número guardado.
- Valor original e CSV: «Valor original» mostra o número exato; os CSV mantêm a precisão \
completa e, quando aplicável, o token original publicado.
- Amostragem: a verificação independente compara uma amostra aleatória do conjunto de \
dados com o mesmo editor por outra via. Não confirma cada valor nem cada série. Uma recolha \
posterior com os mesmos valores ou bytes confirma a atualidade, mas não é uma nova \
observação nem uma nova verificação por amostra.
- Séries calculadas: são calculadas pelo Prumo a partir de séries oficiais identificadas na \
página. A fonte original e as entradas do cálculo são apresentadas em separado; a série \
calculada não tem publicação original própria.
- Interpretação editorial: as leituras editoriais distinguem a interpretação do Prumo dos \
valores oficiais que citam.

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
