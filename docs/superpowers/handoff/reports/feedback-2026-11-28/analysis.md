# Prumo: síntese dos pareceres externos

Data: 28/11/2026. Código confrontado: main `406d1a7`.
Estado: análise e proposta de roadmap; aplicação e produção não alteradas.
Plano resultante: `../../../plans/2026-11-28-review-driven-roadmap.md`.

## Pareceres considerados

| Referência | Origem e alcance declarado | Como foi utilizada |
|---|---|---|
| G | Gemini: leitura semântica da homepage; sem execução interativa nem inspeção integral do código | Hipóteses sobre apresentação, navegação, rigor e infraestrutura; não aceitar observações de CSS como factos |
| GPT | ChatGPT: páginas públicas e leitura de ficheiros do GitHub; sem suite local, headers ou backoffice | Organização de produto, interpretação editorial, unidades e documentação |
| CCP | Claude Code público: homepage, série IHPC, pesquisa, índices, Caderno e 404 em 1280/390; sem código e sem comparação individual | Priorização da descoberta, ergonomia do gráfico e medição da entrega web |
| CCB | Claude Code backoffice: fixtures sintéticas e código; sem CMS povoado nem sessão Authelia | Contratos de tradução, edição e documentação; revalidar propostas estruturais |
| CW | Claude Web: afirma ter percorrido páginas, pesquisas, URLs-limite, browser e fontes externas; sem confirmação INE | Hipóteses concretas de routing, rótulos e proveniência a reproduzir |

Os números de páginas/testes referidos por cada reviewer são auto-relatos, não resultados reproduzidos integralmente nesta ronda. A repetição de uma recomendação por modelos não a transforma num defeito demonstrado.

## Evidência desta ronda

- Main holder: `/home/joao/docker/stacks/web/images/prumo`, limpo em `406d1a72e13d595fd4f7293a945c29d963312e02`, alinhado com origin/main no início da revisão.
- Auditoria pública auxiliar: `/home/joao/reports/prumo-feedback-20261128/public-audit.md` e `public-audit.json`.
- Auditoria de código/backoffice auxiliar: `/home/joao/reports/prumo-feedback-20261128/backoffice-audit.md`. Inclui 39 testes focados e capturas locais com base sintética; não equivale a teste de produção.
- Verificação direta do controlador: `controller-live-probes.json`, `controller-discovery-probes.json` e `controller-additional-verdicts.json`, no mesmo diretório de reports. Pedidos HTTP reais, parsing do HTML e reprodução Jinja isolada. Sem pedidos de escrita a produção.
- Browser da homepage instalada: árvore de acessibilidade com um único nome `Comparações`, alternativa `Comparar` com `display:none`, SVG `.spark` nos cartões, corpo 22 px. Não foi feita nesta ronda uma auditoria completa de leitor de ecrã ou CSS em todos os tamanhos.

## Decisões principais

A próxima ronda corrige primeiro rótulos, endereços e afirmações da aplicação. Depois melhora apresentação, descoberta e edição. Não é proposta outra migração de biblioteca nem uma nova área temática.

Quatro algarismos significativos é a regra explícita mais recente do João. A crítica útil é distinguir visualização arredondada, valor original e escala. A solução não é impor um decimal a todo o site. A mesma precisão tem de ser apresentada honestamente, sobretudo quando a tabela é copiada para outro trabalho.

O Admin permanece no rodapé e protegido pelo Authelia. Foi pedido explicitamente. Retirar o link não corrige autenticação e não constitui prioridade de segurança demonstrada. A URL pública central do Admin pode ser deliberada para os dois endereços; não é defeito só por ser absoluta.

A pré-visualização CMS continua estática, privada e identificada como tal, com SVG. Abrir execução de scripts por suposta falta de interatividade contrariaria o contrato aprovado.

## Matriz de tratamento

Legenda: confirmado = reproduzido em leitura/código; parcial = parte do relato é correta; verificar = falta prova suficiente; decisão = mudança de produto/metodologia a aprovar; refutado = não é uma lacuna atual. A coluna fase aponta para o novo roadmap.

| ID | Origens | Alegação/recomendação | Veredicto e tratamento | Fase |
|---|---|---|---|---|
| V01 | CW | Rótulos, summary, cabeçalho e licença vazios em comparativos | Confirmado na comparação inflação/desemprego e amostra de eletricidade; causa em `_cms_analysis.html:38`, `page.copy` resolve `dict.copy`. Corrigir contrato e render real | R0.1 |
| V02 | CW | Barra final perde `/dados` e HTTPS | Confirmado: `/dados/pesquisa/` devolve `307 Location: http://joao.date/pesquisa`. Corrigir montagem/redirect sem aceitar proxy não confiável | R0.2 |
| V03 | CW | `/dados` e `/dados/` duplicam | Confirmado; forma canónica única mantendo ambos os domínios úteis | R0.2, R5.1 |
| V04 | GPT | Generalização inflação/desemprego não demonstrada | Confirmado na revisão publicada. Alteração deve ser nova revisão CMS, não apenas texto no código | R0.3 |
| V05 | G, GPT, CW | Promessa de fidelidade individual não distingue arredondamento/amostragem | Confirmado no texto da homepage e ajuda do gráfico. Manter dados intactos e explicitar os limites | R0.3, R1.1 |
| V06 | G, GPT, CCP, CW | Variações precisam sempre de 1-2 casas decimais | Preferência que contraria a regra aprovada. Não adotar unilateralmente; melhorar escalas e acesso ao original, preservando até quatro significativos | R1.1 |
| V07 | G, GPT, CCP, CW | Exportações em euros, crédito em milhões e contagens como `número` | Confirmado. Preparação contextual com escala explícita, sem mudar token/unidade guardada nem fazer dupla multiplicação | R1.1, R1.2 |
| V08 | CW | Tabela arredondada permite copiar um valor como se fosse exato | Confirmado na população; tabela mostra `11 420 000` e não oferece aí o token original. Reforçar indicação e acesso à precisão original | R1.1 |
| V09 | G, GPT, CCP, CW | Badge Calculado parece qualificar o valor principal | Confirmado pela posição no grupo de estado; colocar junto da variação. Há nomes separados na árvore semântica, mas `innerText` dos badges cola palavras | R1.2 |
| V10 | CW | Atribuição INE contém placeholder | Confirmado em `/series/ine.population.PT` e `registry/core.yaml:67`. Completar texto de apresentação sem alterar recibos ou inventar autorização | R1.3 |
| V11 | CW | Eletricidade não identifica banda/impostos; dívida a 10 anos é juro | Rótulo curto insuficiente confirmado. Definições completas são mantidas; melhorar título/contexto compacto. Fonte da dívida já identifica taxa no detalhe | R1.2 |
| V12 | CW | Confianças de fontes/unidades diferentes devem passar a iguais | Diferença confirmada, substituição automática rejeitada. Verificar conceito e base primária antes de uniformizar; saldo e percentagem não são sempre intercambiáveis | R1.2 |
| V13 | CW | Recolha antiga parece dado desatualizado apesar de confirmação recente | Modelo já separa retenção e confirmação; UI esconde essa diferença. Corrigir textos e campos, sem inventar uma recolha ou amostragem | R1.3, R3.1 |
| V14 | GPT, CCP, CW | Portugal não tem prioridade na pesquisa | Confirmado: `desemprego` começa na Alemanha. Ranking por relevância e preferência nacional apenas sem geografia explícita | R2.1 |
| V15 | GPT, CW | Agrupar catálogo por indicador/geografia | Proposta aceite no plano, com equivalência demonstrada por definição, frequência e ajustes. Não agrupar só pelo nome | R2.2 |
| V16 | CW | Falta vocabulário/grafias e ordenação portuguesa | `electricidade` e `inflation` com zero resultados confirmados; collation deve ter teste de países com acentos. Aliases revistos, não pesquisa externa nem embeddings por defeito | R2.1 |
| V17 | G, GPT, CCP | Pesquisa escondida; nomes Catálogo/Pesquisa variam | Parcial: Catálogo já é destino principal e abre a pesquisa. Uniformizar linguagem e entrada, sem campo global duplicado em páginas com pesquisa própria | R2.1, R4 |
| V18 | G, GPT | `Comparações Comparar` é lido duas vezes | Refutado no browser desktop: alternativa está `display:none`, árvore acessível tem só `Comparações`. Testar responsivo, não acrescentar aria-hidden permanente às duas variantes | Porta de acessibilidade |
| V19 | GPT, CCP | Caderno precisa de exemplos e melhor primeiro uso | Proposta de produto. Exemplos devem vir de composições existentes/CMS, com limites e avisos úteis | R2.3 |
| V20 | G | Contador de Caderno ativo em sessão | Não há sessão nem cookies por escolha. Preservar seleção explícita na URL/formulário; não criar estado oculto só para mudar rótulos | R2.3 |
| V21 | CW | Parâmetro inválido não deve dar 404 | Confirmado: `janela=foo` dá 404 genérico. Propor 400 e recuperação do pedido; não confundir com conteúdo reservado/retirado que mantém 404 | R0.2 |
| V22 | CW | Caderno corta observações recentes | Confirmado para frequências iguais: IHPC/desemprego exclui o mês recente do IHPC e declara-o. Frequências mistas já usam calendário esparso. União esparsa é alteração de produto explícita, não interpolação | R2.3 |
| V23 | CW | Base 100 recusa população | Refutado com `frequencia=anual&transformacao=base100&base=2015`, que desenha a população. Omissão de `frequencia=anual` recusa com explicação. Melhorar percurso e termo `revistas` | R2.3 |
| V24 | CCP | Tooltip começa aberta e encobre a série | Verificar separadamente entrada neutra, pointer que já está sobre o canvas e foco. Mobile já tem leitura inferior aprovada; não perder o efeito desktop pedido | R4/porta gráfico |
| V25 | CCP, CW | Controlo temporal estreito, rótulos que colidem e legendas repetidas | Requer medições no contexto real e testes dos estados. Ajustes locais depois dos rótulos recuperados; não nova troca de biblioteca ou fonte | R4/porta gráfico |
| V26 | G | Adicionar sparklines nos cartões | Já existem em SVG. Aproveitar e melhorar composição, não apresentar como funcionalidade em falta | R4 |
| V27 | G, GPT, CCP, CW | Homepage longa, ações repetidas e parágrafos vazios | Confirmada repetição/elementos vazios no HTML; altura reportada não foi recontada nesta ronda. Compactar com conteúdo CMS real e aceitação visual; título clicável semanticamente seguro | R4 |
| V28 | CCP | Fontes no rodapé deveriam ter links | Proposta útil; nomes podem levar à fonte correspondente. Melhorar componentes existentes sem nova página institucional | R4 |
| V29 | CCB | Inglês e códigos internos no backoffice | Confirmado no código e render local; separar código/etiqueta e apresentar PT-PT. CLI técnico pode ficar num detalhe identificado | R3.1 |
| V30 | CCB | Barra lateral não preenche altura; cartões cortam palavras | Altura refutada por medição local. Há largura/escala e métricas desiguais confirmadas. Corrigir a causa, não aplicar mais `height:100vh` | R3.2 |
| V31 | CCB | Nomes ambíguos, abas aparentes e criar duplicado | Confirmado no código/render local. Desambiguar e usar links de secção ou abas reais apenas se precisas; uma ação de criação | R3.2 |
| V32 | CCB | Dividir cms_routes por pages/charts/comparisons/home e centralizar ações | Ações já centralizadas em `mutate`. Fronteira mais útil: parsing de formulários separado de HTTP, extração pequena do editorial legado; não refactor cosmético | R3.1 |
| V33 | CCB | Preview deve executar ECharts | Rejeitado: preview estático seguro é decisão explícita. Testar SVG correto e nomear a limitação | Manter contrato |
| V34 | CCB | Há pyc/branch por enviar | Refutado para main atual: árvore limpa, `__pycache__` ignorado e main alinhado. Estado de outro ramo não é defeito da release | Sem tarefa |
| V35 | GPT, CCB | README e documentação read-only desatualizados | Confirmado. README ainda descreve manutenção; CMS já tem escrita restrita. Instruções protegidas requerem autorização específica | R3.3 |
| V36 | CW, CCP | Robots impede Google; faltam sitemap/canonical/OG/Dataset | Confirmado nos headers e templates. Caderno/erros/Admin precisam de noindex próprio; escolher host canónico, não mudar regra global privada | R5.1 |
| V37 | CW | CSV tem formato e rodapé problemáticos | Retangularidade quebrada confirmada; impacto Excel não executado. Contrato próprio para análise/metadados e opção Excel, compatibilidade explícita | R5.2 |
| V38 | CCP, CW | JS/CSS não têm compressão | Refutado: gzip e br servidos. Sem política Cache-Control explícita confirmado; CSS/fontes ainda sem versão de URL | R5.3 |
| V39 | CCP, CW | ECharts de 513 KB é completo e devia ser modular | Refutado: build já limitado aos módulos usados. 513 KB é tamanho sem compressão. Medir antes de otimizar de novo | R5.3 |
| V40 | G, GPT, CW | Cache de páginas e concatenação CSS resolvem performance | Propostas condicionadas a medições, invalidação de dados/licença/publicação e estado privado. Não cachear Admin nem servir conteúdo retirado por SWR genérico | R5.3 |
| V41 | G, CCP, CW | Remover Admin por segurança | Não aceite. Link foi pedido pelo João e proteção já existe; não é uma falha de autorização demonstrada | Manter contrato |
| V42 | GPT, CCP, CW | Acessibilidade, contraste e tamanho relativo | Cobertura automática existe, mas não fecha leitura humana. Verificar contraste de controlos, alvos reais e `font-size` relativo equivalente à escala aprovada. Não repetir asserções só de presença | Portas de todas as fases |
| V43 | CW | Página de calculados diz valores publicados, pontuação e formato bruto | Texto genérico é inadequado e entra em R0.3. Fórmula explícita/valores originais localizados pertencem à apresentação, sem inventar precisão de cálculo; restantes exemplos precisam de reprodução delimitada | R0.3, R1 |
| V44 | CW | Blog promete comentário automático e app nega-o | Verificar a página externa e propor alinhamento documental. Não editar o blog por arrasto nem anunciar IA ainda não implementada | R3.3, R6 |
| V45 | CW | Cabeçalhos obsoletos/contraditórios e avisos vr | O aviso vr já é conhecido. XFO/CSP podem ser defesas cumulativas, não vulnerabilidade por divergência textual; rever efetividade e âmbito Prumo sem enfraquecer cabeçalhos globais | R5.1 |
| V46 | CW | Data `selecionado em 27/11` pode ser gerada no dia da visita | Refutado quanto à hipótese em amostra: em 28/11 o conteúdo continua 27/11 e a data está no documento CMS. Melhorar separação editorial/estatística, sem acusar data falsa | R1.3, R6 |
| V47 | G | FastAPI + DuckDB precisa de otimização de queries DuckDB | Premissa incorreta: runtime atual é SQLite. Nenhuma tarefa DuckDB é criada | Sem tarefa |
| V48 | GPT | Reescrita SPA não é necessária; separar domínio/apresentação | Concordância com arquitetura atual. Consolidar fronteiras onde existe duplicação demonstrada, preservar testes e contratos | Todas as fases |
| V49 | GPT | API limitada, exportação gráficos e análises futuras | Evolução posterior, não correção urgente. Primeiro CSV previsível e conteúdo legível; IA só como rascunho aprovado | R5.2, R6 |

## Consequência para a aceitação

A regressão dos rótulos demonstra uma lacuna dos testes atuais: nomes de template, HTTP 200 e milhares de asserções não provam uma página compreensível. As próximas entregas têm de publicar/renderizar documentos reais na cópia isolada e exigir texto, unidade, período, fonte e licença, inclusive sem JavaScript. Header/redirect requer teste através do proxy público. Aceitação visual do João e leitura humana por tecnologia assistiva continuam distintas da suite automática.

Não houve implementação, commit/push, operação de conteúdo, migração, nova recolha, mudança de proxy, autenticação ou deploy nesta ronda. Apenas esta síntese, o plano e o índice do roadmap foram preparados.
