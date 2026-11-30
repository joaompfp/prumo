# Publicação editorial e descoberta pública

A homepage compacta e as correções dos comparativos estão publicadas desde 30/11/2026 às 08:55 UTC. O endereço canónico é [joao.date/dados](https://joao.date/dados/); [cae.joao.date](https://cae.joao.date/) mantém acesso ao mesmo conteúdo. O proxy permite indexar as páginas elegíveis. Isso não confirma a inclusão em índices de terceiros.

## Publicações do CMS

O manifesto `docs/editorial/review-round-20261128.json` foi aplicado pelo serviço editorial após a pré-verificação das revisões e dos rascunhos e o ensaio numa cópia consistente. A leitura de produção confirmou os corpos, os identificadores de revisão e os eventos de gravação e publicação.

| Documento | Revisão anterior | Revisão publicada |
|---|---:|---:|
| credito-e-taxa | 9 | 45 |
| divida-publica | 15 | 46 |
| eletricidade-domestica | 13 | 47 |
| eletricidade-portugal-espanha-ue | 16 | 48 |
| euribor-e-inflacao | 8 | 49 |
| inflacao-e-desemprego | 7 | 50 |
| nascimentos-obitos-portugal | 29 | 51 |
| pib-por-habitante | 14 | 52 |
| inicio | 6 | 53 |

Só mudaram estes documentos. Mantiveram-se os 26 restantes, as 44 revisões e os 89 eventos anteriores, o esquema e os hashes das 20 tabelas fora do CMS. A operação acrescentou 18 eventos de auditoria. As 154 verificações em Chromium de homepage móvel e desktop, textos e tabelas nos dois endereços voltaram a passar depois da alteração do proxy. O aviso de Permissions-Policy para `vr` já existia; não houve erros da aplicação nem pedidos fora dos respetivos endereços.

## Serviço web e proxy

O serviço web foi recriado às 09:25:43 UTC com `bdfa2c67e7ee2dc6d8ef6d333b3c82a10ac9c73e`, imagem `a2da8430` e contentor `68de60dc`. A [CI da PR 5](https://github.com/joaompfp/prumo/actions/runs/46388099008) testou a árvore idêntica de `18d25fef`; a [CI de main](https://github.com/joaompfp/prumo/actions/runs/46390388934) testou o commit instalado. Cada uma passou 3 603 testes e ruff, com 43 omitidos e sete testes de rede excluídos. Os 38 testes focados locais e a leitura dos 231 ficheiros de runtime completaram a aceitação do código. O Admin, a ingestão, o esquema e o histórico editorial mantiveram-se.

Os dois endereços servem [o guia llms.txt](https://joao.date/dados/llms.txt) com os mesmos bytes. O ficheiro descreve o catálogo, os dados originais, a amostragem, as séries calculadas e o conteúdo editorial. O `robots.txt` do Prumo aponta para o [sitemap canónico](https://joao.date/dados/sitemap.xml), com 1 370 endereços distintos. As páginas elegíveis anunciam o guia no cabeçalho `Link`. Pesquisas e comparações filtradas, Cadernos parametrizados, erros e exportações mantêm `noindex`. A regra do Admin continua a desafiar pedidos anónimos pelo Authelia.

As 111 verificações por TLS no IP público passaram. O primeiro verificador confundia o `Link` do CSV para os seus metadados JSON com um link para o guia e exigia uma palavra do guia com capitalização diferente. Foram corrigidas as asserções, sem nova alteração ao site. A configuração no proxy corresponde ao commit local de infraestrutura `30e3b22`. O primeiro ensaio de troca da regra deixou a configuração efetiva anterior porque o observador do Traefik não vigia subpastas. O recuo repôs os bytes anteriores. O recarregamento com SIGHUP foi ensaiado no mesmo binário e ativado sem reiniciar o Traefik; os 51 outros routers e os 28 outros ficheiros de regras mantiveram-se.

O serviço web manteve-se saudável durante 900,022 segundos, sem reinícios e com 30 amostras coincidentes. O Admin e o worker mantiveram identidade, imagem, arranque e contagem de reinícios. O código instalado não aplica migrações nem altera a ingestão.

## Recuo e recibos

O recuo do web está fixado em `ce36ee8` e `prumo:rollback-public-discovery-20261130`, imagem `bcf0c9df`. O recuo do proxy usa os bytes de `edge-old.yml` e a leitura posterior à recarga seletiva. Para recuar conteúdo, usar as revisões anteriores no CMS depois de verificar os rascunhos; não restaurar uma base antiga sobre dados de ingestão posteriores. As operações de recuo pertencem a alvos independentes.

Recibos e operadores: `/home/joao/reports/prumo-publication-20261130/` e `f0nix:/home/joao/prumo-operations/public-content-20261130/`. A validação em Excel PT, a aceitação humana com leitor de ecrã, as fontes e o incidente histórico do worker têm portas próprias.
