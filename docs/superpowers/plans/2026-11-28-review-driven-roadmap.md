# Prumo: fiabilidade, descoberta e edição

Estado: implementação autorizada pelo João; candidato integrado em validação a 29/11. Sem merge, instalação ou publicação de conteúdo em produção. O registo atual está no início do HANDOFF e na nota do roadmap; as etapas e portas abaixo continuam a delimitar a entrega.
Data: 28/11/2026.
Baseline de código: `main` e `origin/main` em `406d1a72e13d595fd4f7293a945c29d963312e02`.
Checkout deste plano: `/home/joao/projects/prumo-feedback-roadmap`, ramo `feature/review-round-20261128`.
Main holder: `/home/joao/docker/stacks/web/images/prumo`. Não usar o checkout antigo de `prumo-pipeline` como representação de main.

## Objetivo

Tornar a aplicação fiável naquilo que apresenta, mais rápida a encontrar e comparar indicadores e mais consistente na edição do conteúdo. Corrigir os defeitos demonstrados antes de acrescentar funcionalidades. Manter a organização existente, a autoria pelo CMS e a separação entre apresentação editorial e exploração no Caderno.

Este plano substitui a ordem das entregas ainda não executadas dos ciclos de 19/11 e 26/11. Não reabre funcionalidades já instaladas nem encerra pendências de operação, direitos ou acessibilidade humana. L4 passa para R4; L5 para R2; análises datadas e rascunhos IA continuam em R6. A síntese e a matriz de decisões estão em `../handoff/reports/feedback-2026-11-28/analysis.md`.

## Base de decisão

Foram cruzados os pareceres Gemini, ChatGPT, Claude Code público, Claude Code backoffice e Claude Web. As opiniões externas são hipóteses até verificação. A leitura sem execução de CSS confunde alternativas responsivas com duplicação acessível; fixtures vazias não representam o CMS povoado; contagens de testes não demonstram texto visível correto.

As verificações desta ronda são de leitura: código main, pedidos públicos nos dois endereços, árvore de acessibilidade da homepage e reprodução isolada do problema Jinja. A auditoria auxiliar do backoffice usou uma base sintética local e testes focados, não uma sessão autenticada de produção. O handoff regista runtime `acef14b`, seguido por publicações de conteúdo; não foi feita nova auditoria dos contentores ou da ingestão.

Problemas confirmados que determinam a ordem:

- Comparativos e gráficos CMS têm rótulos de definição, tabela, proveniência e licença vazios. A chave `copy` de um dicionário colide com o método `dict.copy` no lookup Jinja. O catálogo existe, mas o template não o lê.
- Endereços públicos com barra final podem redirecionar para HTTP e perder `/dados`, terminando no blog em 404.
- O texto publicado sobre inflação/desemprego afirma uma tendência geral não demonstrada pela sobreposição. A homepage e a ajuda dos gráficos prometem valores tal como publicados apesar do arredondamento visual aprovado.
- A atribuição do INE apresenta o texto-modelo por preencher. Os destaques incluem o rótulo ambíguo `Dívida pública a 10 anos` e a unidade genérica `número`.
- Pesquisa por desemprego apresenta Alemanha antes de Portugal. `electricidade` e `inflation` não encontram resultados. Existe seleção múltipla funcional; não a reconstruir.
- O cabeçalho de robots do proxy impede indexação das páginas públicas. Faltam canonical, metadados de partilha e sitemap da aplicação.
- O backoffice mistura inglês, estados internos e datas ISO na leitura corrente; há duplicação de ações e problemas na recuperação de erros de formulário. README e partes dos documentos operacionais descrevem uma aplicação antiga.

Não são defeitos confirmados: ausência de compressão, ECharts completo, falta de sparklines, duas etiquetas de navegação lidas simultaneamente por leitores de ecrã, falta de suporte de base 100 para população ou `.pyc` versionados. Não remover o link Admin nem abrir scripts na pré-visualização para responder a essas recomendações.

## Regras que permanecem

1. Observações, tokens de origem, evidência, licenças e inputs de cálculo não são editados por estas entregas. Elegibilidade e `kind='fetched'` continuam obrigatórios. Uma melhoria de apresentação não é autorização para publicar uma fonte retida.
2. Até quatro algarismos significativos nos valores correntes da UI, sem zeros artificiais ou perda de valores pequenos. Uma escala abreviada tem de ser explícita e reversível; não muda a unidade da fonte. Valores originais ficam acessíveis. Não impor centésimas ou um decimal a todas as variações.
3. Páginas, comparativos e textos editoriais são documentos publicados pelo CMS. Corrigir apenas o catálogo ou um manifesto antigo não corrige conteúdo já publicado. Rascunhos e edições do João nunca são sobrescritos por regeneração.
4. Caderno é exploração do leitor, partilhável pelo endereço, sem contas, cookies ou persistência pública. Comparativos editoriais só expõem a revisão publicada; composição, eixos e métodos são configurados no Admin.
5. Conservar Bootstrap público, Tabler Admin, ECharts local nos detalhes e SVG nos resumos/fallback/impressão. Sem SPA ou mudança de biblioteca por razões estéticas. Carmim, ícone aprovado, fontes locais, toque sem sobreposição e hover desktop mantêm-se.
6. Link Admin permanece disponível e protegido pelo Authelia. Acesso direto continua recusado. Não criar outro sistema de contas nem usar identidades forjadas para declarar aceitação humana.
7. Refatorar a fronteira relevante antes de mudar o comportamento. Não reorganizar o projeto inteiro por contagem de linhas.
8. Sem em dashes em texto autoral, código, documentação ou UI. Originais arquivados são preservados.

## Ordem de entregas

| Fase | Resultado utilizável | Prioridade | Estado |
|---|---|---|---|
| R0 | Comparativos legíveis, links corretos e promessas editoriais rigorosas | P0/P1 funcional | Código implementado; revisões CMS só na cópia; instalação pendente |
| R1 | Números, unidades, origem e datas compreensíveis | P1 | Implementado e em aceitação; não instalado |
| R2 | Encontrar o indicador e os países certos sem percorrer dezenas de páginas | P1 | Código implementado; cobertura all explícita, common por omissão; exemplos CMS ainda por publicar |
| R3 | Backoffice coerente, legível e com recuperação de erros | P1 | Implementado; documentação de entrada revista, instruções protegidas intactas |
| R4 | Entrada compacta e cartões úteis, inteiramente pelo CMS | P1 produto | Código e composição candidata na cópia; falta aceitação visual e publicação autorizada |
| R5 | Reutilização, partilha, indexação e cache seguras | P1/P2 | Contratos app implementados; canónico/proxy e prova Excel-PT pendentes |
| R6 | Análises datadas, fontes em falta e IA editorial | Futuro | Desenho/decisões próprios |

R0.1 e R0.2 constituem a primeira instalação candidata. R0.3 deve entrar no mesmo round com publicação editorial auditada, se a revisão do conteúdo não revelar um conflito com rascunhos do operador. R5.1, indexação, pode avançar logo após R0, numa operação de infraestrutura separada. Cada tarefa abaixo é uma fatia verificável; uma fase não é um único commit gigante.

## R0. Recuperar os contratos públicos

### R0.1. Rótulos obrigatórios dos gráficos CMS

Resultado: a página de um comparativo tem definições, tabela e proveniência identificadas, inclusive em HTML sem JavaScript.

Fronteira primeiro: dar ao fragmento de evidência um contrato explícito partilhado com Caderno e Admin, em vez de um dicionário cuja chave colide com atributos. Não ativar `StrictUndefined` globalmente sem avaliar os templates opcionais; a ausência de texto obrigatório precisa de uma recusa controlada/teste, não de vazios silenciosos.

Ficheiros prováveis: `app/templates/_cms_analysis.html`, `_notebook_evidence.html`, `_notebook_analysis.html`, `app/cms_reads.py` e testes CMS correspondentes. Confirmar os consumidores antes de criar um novo módulo.

Aceitação:
- Publicar uma composição na cópia isolada, renderizar a página e o gráfico incorporado e exigir rótulos de unidade, frequência, geografia, período e licença; os summary e nomes acessíveis não podem ser vazios.
- Caderno, gráfico autónomo, comparação e pré-visualização estática usam o mesmo contrato, incluindo transformações e fontes indisponíveis.
- Verificação instalada de todas as composições públicas descobertas no índice, não apenas do nome do template. Links intencionalmente só com ícone precisam de nome acessível; o teste não deve proibir esse padrão legítimo.

Dependências: nenhuma. Recuo: imagens leitoras anteriores; nenhuma migração.

### R0.2. Endereços e erros previsíveis

Resultado: abrir uma ligação com ou sem barra final não sai da app nem perde parâmetros.

Fronteira primeiro: resolver redirecionamentos pelo mesmo contrato de montagem e confiança de proxy que constrói os links. Não aceitar cabeçalhos encaminhados de qualquer cliente nem duplicar regras divergentes na app e no proxy.

Ficheiros prováveis: `app/main.py`, `app/mount.py` ou helper atual equivalente, `app/notebook_routes.py` e testes de montagem/endereços. A solução no proxy, se necessária, fica limitada aos routers Prumo e é instalada separadamente.

Aceitação:
- `/dados/pesquisa/`, `/comparar/`, `/caderno/`, `/metodologia/`, `/paginas/`, `/series/<id>/` e `/temas/<tema>/` mantêm HTTPS, hostname, prefixo e query na forma canónica. O mesmo no domínio sem prefixo. Máximo de um redirecionamento próprio da app.
- `/dados` converge para `/dados/`; URLs desconhecidos ou não publicáveis continuam 404 sem revelar informação privada.
- Parâmetro malformado conhecido do Caderno recebe 400 com mensagem útil e recuperação segura. A seleção válida não se perde; limites de corpo/endereço continuam verificados antes da base. Não substituir erros por valores por omissão silenciosos.

Dependências: nenhuma; provas com links reais nos dois mounts.

### R0.3. Rever o que a aplicação afirma

Resultado: descrição factual, comparabilidade e interpretação editorial ficam distinguíveis, sem atribuir causalidade ou garantia individual à amostragem.

Ficheiros prováveis: catálogo de textos/metodologia e um plano CMS delimitado para as revisões realmente publicadas. O CMS é a autoridade depois da importação inicial.

Aceitação:
- Retirar a afirmação geral `Quando o desemprego desce, a inflação tende a subir` da revisão publicada, substituindo-a por descrição das séries, método e limites. Rever as outras introduções com o mesmo critério, sem eliminar enquadramento legítimo ou opiniões apenas por serem editoriais.
- A homepage distingue valor de origem, apresentação arredondada e variação calculada; menciona verificação por amostragem. Não dizer que todos os valores foram comparados individualmente.
- Novo texto passa por guardar, preview, publicação e leitura pública da revisão exata. Conflitos/rótulos editados pelo João são preservados; migração editorial não regenera todo o acervo.

Dependências: R0.1 para a leitura completa; aprovação do pacote editorial antes da publicação.

### Verificação da primeira instalação

Testes focados e revisão independente dos contratos, seguidos da suite integral no commit candidato. Navegador com e sem JS em 390, 768 e 1440 px, CSP, teclado, toque, SVG/impressão e preview estático. Zero rótulos obrigatórios vazios e zero saída indevida do prefixo. Separar a operação de conteúdo da instalação de código. Não fechar R0 com contagens verdes que só verifiquem seletores ou status 200.

## R1. Apresentação estatística e proveniência

### R1.1. Valor corrente e valor original

Resultado: números grandes legíveis e arredondamento assumido, com precisão de origem recuperável na própria interface.

Refatorar a preparação do valor para transportar token original, representação de leitura, unidade da fonte e escala visual explícita. Reusar `app.formatting`; não arredondar novamente em JavaScript nem alterar coordenadas do gráfico.

Aceitação:
- Cartões podem apresentar `11,42 milhões de habitantes` e `7,61 mil milhões de euros`, com unidade/escala explícitas e âmbito correto. Não multiplicar por um milhão uma série que já vem em milhões. Dimensões de contagens operacionais, IDs e datas continuam exatas.
- Tabelas e detalhe indicam quando a leitura foi arredondada e oferecem `Valor original` ou modo de precisão original, sem obrigar a descarregar um CSV. Localização não elimina dígitos do token; a forma bruta continua identificada quando necessária à auditoria.
- Regressão para moedas, índices, percentagens, pontos percentuais, saldos, contagens, valores negativos/zero/muito pequenos e unidades multiplicadas. Dados, cálculos, geometria e exportação anterior permanecem iguais.

### R1.2. Rótulos e estatuto de cálculo

Resultado: os destaques não confundem rendimento de dívida com dívida ou operação do Prumo com estado da fonte.

Aceitação:
- `Dívida pública a 10 anos` passa a nomear a taxa de rendibilidade/juro das OT. Eletricidade identifica consumo de 2 500 a 4 999 kWh/ano, impostos e frequência semestral onde influencia a interpretação.
- Habitantes/nados-vivos e pontos de saldo substituem `número`/`saldo` apenas quando a definição da série os sustenta. Não converter automaticamente confiança da indústria de `%` para `saldo`, nem substituir a fonte primária sem revisão do conceito.
- O selo de cálculo acompanha a variação, separado do estado provisório do valor principal. Margens, espaço semântico e sinais de variação são consistentes. `p.p..` e outras pontuações duplicadas não passam os testes.

### R1.3. Atribuição e frescura

Resultado: o leitor distingue período estatístico, recolha original, última confirmação de atualidade e publicação editorial.

Aceitação:
- A atribuição INE é completada na apresentação com informação e período reais, seguindo os termos; modelo e recibos originais ficam preservados. Nenhum placeholder é mostrado como atribuição final.
- Recolha que confirma bytes/valores idênticos não finge uma nova observação nem altera a data da verificação original. Mostrar a confirmação mais recente separadamente, usando os factos já existentes.
- A hora agregada da homepage é identificada como agregada; não sugere atualização simultânea de todas as instituições. Datas editoriais vêm da revisão/publicação, não do relógio de cada visita.

Dependências de R1: R0.1/R0.3; nenhuma alteração de metodologia numérica sem decisão explícita.

## R2. Descoberta por indicador e geografia

### R2.1. Ranking e vocabulário

Resultado: uma procura por desemprego destaca Portugal quando não há escolha geográfica explícita, sem esconder outros países.

Aceitação:
- Ranking determinístico: relevância semântica/título antes de preferência por Portugal; a escolha explícita de Espanha ou outro filtro sobrepõe-se ao impulso nacional. A data de recolha não passa a medir relevância ou atualidade estatística.
- Aliases revistos para `electricidade`/`eletricidade`, `inflação`/`inflation`, `emprego`/`desemprego` onde apropriado, sem correspondências excessivas nem prometer indicadores ainda ausentes. Nomes de país são ordenados por regras portuguesas, com resultado estável no runtime.
- Séries aparentemente repetidas mostram fonte, frequência, unidade e cobertura. Contagens são pré-paginação e elegibilidade fresca; seleção múltipla e Caderno sem JS mantêm ordem, escolhas e configurações.

### R2.2. Famílias realmente comparáveis

Resultado: explorar um indicador e escolher países, ou começar pela geografia, sem percorrer entradas repetidas.

Fronteira primeiro: identificar conceitos com base nas definições do registo, não em títulos parecidos. Metadados de comparabilidade ficam fora dos templates e não mudam os valores primários.

Aceitação:
- Famílias distinguem CPI/IHPC, nominal/real, stock/fluxo, periodicidade, ajuste e banda fiscal/de consumo. Não fundir desemprego mensal ajustado com anual de outra fonte como se fosse a mesma série.
- Abrir família revela países disponíveis, cobertura e variantes; o leitor continua a poder ver todo o catálogo e usar filtros existentes.
- Comparações publicadas relacionadas são ligações a revisões CMS elegíveis, não páginas customizadas em código. Biblioteca de comparações ganha filtro por tema existente/pesquisa, sem criar nova área pública.

### R2.3. Primeiro Caderno e lacunas

Resultado: exemplos utilizáveis e avisos que ajudam a compor uma análise, em vez de apenas recusar.

Aceitação:
- Estado vazio oferece exemplos do conteúdo existente e explica doze cartões/seis séries desenhadas; os exemplos são editáveis pelo CMS, não mais um catálogo de análises em código.
- População em base 100 funciona com frequência anual; quando falta essa escolha, uma ação explícita propõe a configuração válida. Não apresentar a regra de frequência como proibição de normalizar população.
- Preservar períodos recentes através de uma vista de união esparsa é uma opção a desenhar e testar. Hoje, frequências iguais usam intersecção e frequências diferentes já usam calendário esparso. Recomenda-se prototipar `Todos os períodos disponíveis` e `Períodos comuns`, sem interpolar. Não alterar a semântica de comparativos publicados nem links existentes silenciosamente; o modo pertence ao CMS/Caderno e à ligação partilhada.

Dependências: R1 para unidades claras; R2.1 antes do agrupamento. O modo temporal exige decisão do João sobre o valor por omissão.

## R3. Backoffice editorial e operacional coerente

### R3.1. Contrato de apresentação do operador

Refatorar primeiro: separar códigos de estado das etiquetas. Usar um catálogo de apresentação de operador, coerente com a organização existente de `presentation/`, sem inserir texto em persistência ou duplicar o catálogo público. Separar parsing dos formulários de HTTP ao tocar nessa fronteira; `mutate` já centraliza as ações e deve ser preservado.

Aceitação:
- Estado do pipeline, séries calculadas, fila e erros de formulário mostram PT-PT. CLI e recibos técnicos podem manter a língua original num detalhe identificado. A cor depende do código, nunca da etiqueta traduzida.
- Idade do relatório tem um componente, e datas legíveis usam `<time datetime>` com o instante original disponível. A tabela de fontes permite ler recolha/confirmação sem esconder essas colunas fora do ecrã.
- Preview continua privado, estático e identificado como tal. CSP, validação de origem, conflitos de revisão, auditoria e lista de tabelas graváveis não são alargados.

### R3.2. Fluxo de edição e consistência visual

Aceitação:
- `Página inicial pública`, `Estado do pipeline` e `Séries calculadas` distinguem destinos. Uma ação de criação por secção; âncoras não fingem ser abas.
- Erro 422 abre o formulário correspondente, conserva campos, associa erros a controlos e permite corrigir sem recomeçar. Guardar e Publicar continuam separados, com proteção de alterações não guardadas.
- Navegação/cartões acomodam a escala existente sem palavras ou unidades órfãs. Verificar CMS povoado numa cópia consistente de produção, não só duas séries fictícias; desktop, móvel, modo escuro, teclado e foco real.

### R3.3. Documentação executável

Atualizar README, mapa documental, instruções de teste, CMS e operações para o produto instalado. Distinguir público read-only de escrita restrita do CMS; não chamar ao backoffice inteiro read-only. Comandos de setup são executados sobre uma base isolada e não iniciam recolhas inadvertidas. `AGENTS.md` e `CLAUDE.md` continuam protegidos: listar correções, pedir a autorização específica e não lhes escrever por arrasto.

Dependências: pode avançar em paralelo com R2 depois de R0. Refactor é pequeno e por responsabilidade; a contagem de linhas não é critério de aceitação nem justificação de reescrita.

## R4. Entrada operacional composta no CMS

Resultado: homepage mais curta e útil, sem perder liberdade editorial.

Aceitação:
- A abertura, os destaques e entradas em comparações são editáveis no CMS. Uma revisão candidata põe pesquisa/valores publicados na primeira vista útil e limita a repetição; não apaga rascunhos, não substitui a homepage por um template fixo e não inventa outra secção.
- Título do indicador é a ligação principal; a ação de Caderno tem nome e alvo claros. Não fazer o cartão inteiro um elemento com links aninhados. Sparklines já existentes são aproveitadas; não entregar a sua suposta introdução como novidade.
- Em 390 px a informação principal não exige uma lista enorme de botões repetidos. Compactar/cartões ou `Ver restantes` conserva acesso sem JS e é configurável editorialmente. Medir tipografia, valor real na primeira vista, largura, toque e foco; não voltar a mudar a escala global para caber.

A pré-visualização com conteúdo real é mostrada ao João antes de publicar a nova composição. O conteúdo continua nas secções atuais.

## R5. Reutilização, partilha e entrega web

### R5.1. Indexação e partilha

Recomendação: `https://joao.date/dados/` como endereço canónico, mantendo `cae.joao.date` funcional. Confirmar esta escolha com o João antes de a fixar em infraestrutura.

Aceitação:
- Routers exclusivamente Prumo deixam de herdar o `none` global nas páginas públicas indexáveis. Admin, preview, erros, Cadernos parametrizados e pesquisas filtradas conservam políticas próprias. Não alterar o middleware global de serviços privados.
- Canonical, título, descrição e Open Graph correspondem à página/revisão. Sitemap lista séries e documentos publicados elegíveis, com `lastmod` real. Filtros e seleções arbitrárias não criam um espaço infinito de URLs indexáveis.
- `/graficos/<slug>` e `/comparar/<slug>` que publicam o mesmo documento têm uma identidade canónica consistente, sem despublicar nem quebrar links antigos. Metadados Dataset só referem licença, cobertura e proveniência efetivas.
- Robots, TLS, redirects, Admin e CSP são testados através do caminho público nos dois domínios, não apenas com TestClient.

### R5.2. Exportações com contrato

Aceitação:
- CSV para análise é uma tabela retangular, sem rodapé de colunas irregulares; metadados completos ficam num recurso/ficheiro separado. Contrato explicita delimitador, decimal, BOM, codificação, períodos e versões.
- Opção para Excel PT tem separador/decimal documentados e é exercitada num programa real antes de prometer compatibilidade. O limite de precisão numérica do Excel é comunicado quando relevante; preservar tokens exatos como texto é diferente de garantir representação numérica exata.
- Importação com biblioteca CSV e pandas/R não perde linhas nem altera valores; exportação anterior não muda silenciosamente. Preservar compatibilidade ou fornecer versão/alternativa clara. SVG/PNG é uma evolução posterior, nunca captura que omita fonte, período e transformação.

### R5.3. Cache e orçamento real

Aceitação:
- Versionar todos os assets antes de lhes atribuir cache longa `immutable`; manter compressão gzip/br já demonstrada. Não instalar outra compressão para corrigir um problema inexistente.
- Cache HTML/ETag invalida publicação, retirada de licença e atualização de dados; não partilha drafts/Admin nem serve conteúdo retirado por uma política genérica `stale-while-revalidate`. Começar por assets; medir HTML antes de acrescentar cache de páginas.
- Medir bytes transferidos e TTFB em rede/ambientes identificados. ECharts já é modular; otimizar só com um ganho medido sem degradar acessibilidade, teclado ou fallback. Agrupar CSS apenas se a medição justificar, preservando módulos fonte.

Dependências: R0 antes de SEO; versionamento antes de immutable; contrato antes de alterar exportações.

## R6. Continuação, sem misturar âmbitos

- Bloco CMS de referências externas tipadas e seguras, atribuição editorial e datas da análise. Ligações do contexto não precisam de HTML arbitrário.
- Análises datadas que conservam os valores/vintages usados, separadas de páginas dinâmicas; aviso de comentário possivelmente desatualizado após novos dados.
- Rascunhos IA baseados em dados selecionados e método, editáveis e com aprovação humana; nenhuma geração/publicação automática. Não antecipar isto enquanto os rótulos e a interpretação corrente não forem fiáveis.
- Expansão de séries próprias para salários/distribuição, habitação/rendas/esforço, gás, taxas de novas operações e migrações, através do pipeline verificado. Nunca usar índices de custo do trabalho como rendimento recebido ou crédito como medida de acessibilidade.
- Direitos REN/FRED/OCDE, definições DGEG, classificação de séries antigas, ações operacionais auditadas e aceitação do worker continuam com critérios próprios. O estado atual dessas portas não foi reauditado nesta ronda.

## Portas de aceitação de cada instalação

- Testes de domínio, rotas e renderização verificam conteúdo semântico e valores reais, além do status HTTP. Adicionar regressões para os defeitos que a suite anterior não apanhou.
- Composição CMS completa na cópia isolada: criar, guardar, preview, publicar, retirar, restaurar como rascunho, conflito e recuperação de erro. Comparar esquema, dados protegidos e conteúdo alheio antes/depois.
- Teclado, foco, alto contraste, preferências de tamanho de letra e redução de movimento; axe e medições não substituem teste humano com leitor de ecrã. Usar escala relativa equivalente aos 22 px aprovados, sem voltar a ampliar o desenho.
- Gráficos: extremos e pontos interiores, lacunas, unidades, cada eixo, mistura de frequências, valores negativos; toque abaixo do gráfico e tooltip desktop mantêm o comportamento aprovado. Testes metamórficos conservam ordem temporal e valores originais e não produzem períodos sintéticos.
- Código revisto e commit exato, CI integral após congelar o runtime, prova local dos testes de browser omitidos na CI, instalação delimitada, leitura pública dos alvos e observação real dos leitores.
- Recriar apenas serviços afetados; nenhuma UI justifica reiniciar ingestão. Alterações de proxy, conteúdo publicado, schema ou direitos têm operações/autorizações identificadas separadamente.
- Roadmap e handoff distinguem proposta, implementado, aprovado e instalado. Não marcar o round concluído com base numa suite antiga ou num efeito apenas local.

## Próximo checkpoint

A implementação integrada cobre os contratos R0/R1/R2/R3 e opções CMS R4, mais os contratos de aplicação R5. A aceitação integral do candidato está em curso. A publicação factual e da nova composição inicial, a instalação, a alteração limitada do proxy e a confirmação do canónico continuam portas distintas; não foram realizadas em produção. R6 permanece fora desta entrega.
