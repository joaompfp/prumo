# Código da ronda de novembro em produção

O site e o Admin do Prumo correm o commit `08172c8a460c6d3ee81e8cc04ddf49086fa9ccda` desde 29/11/2026 às 22:30:54 UTC. O [site em /dados](https://joao.date/dados/) e o [domínio alternativo](https://cae.joao.date/) foram verificados em produção.

Os rótulos e as tabelas dos gráficos mostram a evidência e o valor original. A pesquisa distingue famílias por definição e cobertura; o Caderno pode mostrar todos os períodos disponíveis sem interpolação. O Admin tem etiquetas de estado e recuperação de formulários revistas. A página inicial mantém a revisão publicada. Os controlos da composição compacta estão disponíveis no editor. Os novos CSV retangulares têm metadados separados e o endereço CSV legado mantém o seu contrato.

## Código e verificações

A [CI da PR 4](https://github.com/joaompfp/prumo/actions/runs/46317092541) passou no commit de teste `2a33c934700ebb70e3cac1d4bef87e9757f59a36`, com a mesma árvore Git do commit instalado. A [CI de main](https://github.com/joaompfp/prumo/actions/runs/46318157430) voltou a passar no SHA instalado: 3 599 testes e ruff, com 43 testes saltados, sete de rede excluídos e três avisos. Os testes locais do candidato `1a2e13a` passaram 3 642 casos e 216 verificações em navegador numa cópia isolada. [Evidência local](closeout.md). Os testes omitidos pela CI não são contados como verificações GitHub em navegador.

Em produção passaram 135 verificações Chromium nos dois endereços em móvel e desktop, incluindo seleção do primeiro e do último período por teclado, valores, SVG e tabela sem JavaScript. Os 69 testes via IP público com TLS confirmaram redirecionamentos com prefixo e pesquisa intactos, metadados, sitemap, bytes e versão dos assets, CSV e desafio do Admin pelo Authelia. O CSV de população, em ambos os endereços, conservou todos os registos legados da amostra imediatamente anterior. As opções decimal com ponto e decimal com vírgula coincidiram com os tokens da amostra em cada formato.

Passaram 31 verificações dos editores preenchidos e das pré-visualizações estáticas do Admin, além de 39 de estado e acesso. As leituras privadas usaram a fronteira técnica do proxy. A sessão humana pelo Authelia não foi exercitada. Os primeiros verificadores de cabeçalhos exigiam uma diretiva `script-src` literal em páginas sem execução. A resposta real bloqueia scripts por `default-src 'none'`; a releitura verificou a política efetiva e não alterou código nem proxy. O aviso de Permissions-Policy para `vr` já constava da amostra anterior. Sem erros de consola ou pedidos fora dos domínios do Prumo nas páginas ensaiadas.

## Estado e recuo

Web `10fd5af1` corre imagem `bcf0c9df`; Admin `9c6cec82` corre `48b0310a`. Os dois arrancaram saudáveis sem reinícios. Foram comparados os bytes dos 230 ficheiros de runtime em cada serviço com o checkout aprovado. As importações correram com os utilizadores reais, incluindo uid 1000 no Admin.

O worker `fd1f7b57`, imagem `8679a19d`, mantém o arranque de 27/11 às 09:51:41 UTC e os dois reinícios anteriores. Migrações até `0019_statistics_cms`, esquema, os 35 documentos, 44 revisões e 89 eventos do CMS mantiveram os hashes. A verificação rápida de integridade não detetou erros nem violações de chaves estrangeiras. Os outros containers web, as alterações prévias de infraestrutura, Traefik, Authelia e a regra de Admin ficaram intactos. O `X-Robots-Tag` público continua a excluir indexação nos dois endereços. A aplicação serve metadados próprios sem alteração das regras do proxy.

A observação terminou às 22:45:54 UTC após 900,036 segundos e 30 amostras sem alteração de identidade, imagem, arranque ou reinícios. Às 22:46 UTC passaram de novo as 39 verificações de estado/acesso e as 69 públicas. O esquema e CMS, o worker, os outros containers e a fronteira do Admin mantiveram-se. Recibos `observation.json`, `final.json` e `public-final.json`.

Recuo: checkout anterior `391d12ba43a465c03a5b2577f781adfb2e61244a` e imagens anteriores `774d2bde` e `81edb4e1`, fixadas nas tags `prumo:rollback-review-round-20261129` e `prumo-backoffice:rollback-review-round-20261129`. Parar o leitor web que usa os ficheiros montados antes de repor o checkout local. Recriar só web e Admin com as imagens antigas, sem restaurar a base, sem mover main para trás e sem operar o worker. Os scripts datados são recibos e exigem confirmação do estado antes de reutilização.

Recibos e scripts operacionais privados: `f0nix:/home/joao/prumo-operations/review-round-20261129`. Cópia de trabalho das verificações: `/home/joao/reports/prumo-review-round-20261129/release-r0-r5/`.

A homepage compacta, os exemplos e as oito correções editoriais aguardam aprovação do pacote CMS e nova leitura dos rascunhos. A ativação da indexação tem aprovação separada. Excel PT, leitor de ecrã humano, aceitação do worker e R6 continuam pendentes.
