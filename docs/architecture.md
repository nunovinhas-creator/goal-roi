# Arquitetura do goal-roi

Recolhe odds da Pinnacle, liquida os jogos e mede, com regras fixas e apostas simuladas, se algum movimento de odds dá vantagem. Corre
inteiramente em GitHub Actions, só com a biblioteca padrão do Python. As decisões de fundo estão em [`adr/`](adr/README.md); as variáveis em
[`environment.md`](environment.md); as avarias em [`runbooks.md`](runbooks.md).

## Processos

| Workflow | Quando | O que faz | Escreve em |
|---|---|---|---|
| `pinnapi-live.yml` | de 20 em 20 min (cadeia própria) | Odds pré-jogo, liquidação, Pensador, cérebro, testes em curso, previsões do dia e as mensagens do Telegram, em duas fases ([ADR 0004](adr/0004-pinnapi-two-phase-telegram.md)) | `pinnapi-dados` |
| `oddspapi-recolha.yml` | 06:17 e 14:17 UTC | Pede o histórico à OddsPapi. Único com a chave; não pode escrever ([ADR 0005](adr/0005-oddspapi-recolha-separada.md)) | — (artefacto de 7 dias) |
| `pinnacle-drops.yml` | de hora a hora e no fim de cada recolha | Junta a recolha, liquida e publica. Sem a chave OddsPapi | `pinnacle-dados` |
| `cross-market-lab.yml` | de 30 em 30 min (cadeia própria) | Painel e teste final do Cross-Market Lab. Sem segredos nem pedidos de odds ([ADR 0010](adr/0010-cross-market-lab.md)) | `cross-market-painel-dados` |
| `tests.yml` | cada push e PR | `ruff` e testes | — |

O site (`docs/`) é estático, publicado pelo GitHub Pages a partir do `main`, e lê os JSON dos ramos de dados.

## Código

| Ficheiro (`scripts/`) | O que faz |
|---|---|
| `pinnapi_live.py` | A recolha ao vivo: fotografa as odds, fecha as fichas, chama tudo o resto e publica o resumo |
| `pinnacle_drops.py`, `oddspapi_recolha.py`, `pinnacle_delta.py`, `pinnacle_dispatch.py` | O histórico OddsPapi: pedir, entregar, juntar e decidir quando correr. Os três primeiros, e `estado_partes.py`, correm ao lado da chave com o SHA-256 fixado no workflow |
| `settlement.py`, `results_extra.py`, `results_espn.py`, `results_sportscore.py` | Resultados: escada de tentativas por jogo e fontes (BSD, ESPN, SportScore, Highlightly, LLM só para confirmar nomes) |
| `markets.py` | Mercados e linhas: ficha de cada jogo, liquidação de uma aposta |
| `estado_partes.py`, `publish_data_branch.sh` | Ler e publicar os ramos de dados sem perder jogos |
| `fontes.py`, `backtest_hist.py` | Atribuição das fontes; extracto para o Backtest |
| `previsoes.py` | Previsões do dia: lê os jogos das 18 ligas (ou, sem eles, os das outras), escolhe os mercados mais prováveis e envia uma mensagem por manhã ([ADR 0013](adr/0013-previsoes-do-dia.md)) |
| `melhores_odds.py` | Odds acima da mínima: lê a odd mais alta entre várias casas (football-data), compara com a Pinnacle, avisa e regista ([ADR 0014](adr/0014-odd-mais-alta.md)) |

Fora da produção: `research/blackbox/` é um laboratório de investigação com dependências próprias. Nenhum workflow o corre e nada o importa
([ADR 0012](adr/0012-blackbox.md)). Só a página `docs/blackbox.html` vem de lá.
`research/perfil/modelo.py` refaz os dois ficheiros do perfil que o separador Previsões usa.

### O que está em teste

Tudo são apostas simuladas de 1 unidade à odd da Pinnacle. Só o padrão em foco avisa jogo a jogo. As previsões do dia não são um teste nem
uma aposta simulada: dizem o que é mais provável e contam se aconteceu.

| Teste | Ficheiro | Quando se decide |
|---|---|---|
| Padrão em foco: Under 2,5 cai ≥ 12 % em 24 h → Mais de 2,5 (alerta do Telegram) | `padrao_foco.py` | 100 jogos com resultado desde 28/12 |
| Pensador: 144 padrões nas linhas de golos | `drops_thinker.py` | contínuo |
| Padrões de acerto do cérebro | `drops_brain.py` | 60 jogos por padrão, uma vez |
| Motor de sinais: seguir o sinal | `odds_signal_engine.py`, `motor_sinais.py` | 300 apostas por estado |
| Motor de sinais: comparar cerca de 25 apostas por sinal | `motor_ideias.py` | 100 apostas com fecho |
| Aposta em foco: sinal 2/3 para fora → a casa marca | `motor_foco.py` | 300 jogos desde 26/12 |
| Quedas múltiplas: 1X + Over 1,5 em quádruplas | `alerta_quedas_multiplas.py` | sem data fixada |
| Queda para mais golos na última hora → Mais de 2,5 | `alerta_ultima_hora.py` | 50 jogos desde 24/12 |
| Overs altos: 3 ou mais linhas Over a cair | `alerta_overs_altos.py` | sem data fixada |
| Cross-Market Lab: seis estratégias | `cross_market/` | 300 sinais por estratégia ou 28/02/2027 |

Ligações a respeitar: a última hora e os Overs altos usam os registos e as funções das Quedas múltiplas; a aposta em foco lê os sinais que o
`motor_ideias` guarda; o padrão em foco usa a definição e a janela do Pensador.

## Dados

| Onde | O quê |
|---|---|
| `main` `data/` | `team_aliases.json` (nomes de equipas, lido pela liquidação), `perfil_equipas.json` (344 equipas: nome na Pinnacle e no football-data) e `ledger/team_aliases.csv` (lido pelo Backtest) |
| `pinnapi-dados`, `pinnacle-dados`, `cross-market-painel-dados` | um único commit por publicação, substituído com `--force-with-lease` ([ADR 0002](adr/0002-data-branches-orphan-lease.md)). Os dois da Pinnacle não publicam se fossem perder jogos ou fechos, e guardam-nos em partes por dia ([ADR 0009](adr/0009-estados-em-partes.md)) |
| `cross-market-dados` | séries de odds ao longo do dia, recuperadas a 22/12 para o Cross-Market Lab; arquivo de estudo |
| `main` `docs/perfil-*` | 45 686 jogos sem nomes nem datas e as constantes do perfil; lidos pela página e por `previsoes.py` |
| `ledger-fonte-*`, `arquivo/antes-da-limpeza-2026-12-28` | arquivo; nada os lê ([ADR 0011](adr/0011-limpeza-2026-12-28.md)) |

### Horas do fecho Pinnacle (`pinnapi-dados`)

As odds só são gravadas quando mudam. Por isso há duas horas em cada linha de `closes_archive.jsonl`:

| Campo | Significado |
|---|---|
| `ts_photo`, `min_before_ko` | última vez que a odd **mudou** antes do início |
| `last_seen`, `seen_before_ko` | última fotografia em que a linha ainda era **oferecida** (`null` = não se sabe) |

`min_before_ko` alto com `seen_before_ko` baixo é uma odd parada, e o fecho é bom. Com os dois altos, a linha foi retirada
ou deixou de ser recolhida, e não serve de fecho para a CLV. No estado, cada jogo tem `last_seen` e, se houver, `gone`
(seleções de `mk` já retiradas e a última hora em que foram vistas). Só existe em jogos fechados depois de 22/12/2026.

### Visão do Olimpo (`docs/olimpo.html`)

Grafo animado do que o projeto está a fazer. É só uma leitura: não pede odds, não escreve e não tem chaves.

| O que mostra | De onde vem | Atraso |
|---|---|---|
| jogos, quedas, decisões, alertas, resultados | `pinnapi.json` (`pinnapi-dados`) | até 20 min |
| séries de cada mercado e sinais do Lab | `cross_market.json` (`cross-market-painel-dados`) | até 30 min |
| robôs a trabalhar, falhas e PR | API pública do GitHub, sem chave | cerca de 2,5 min |

- `docs/olimpo-core.js` faz as contas (jogos, acontecimentos com hora, estado dos robôs) e corre também em node. `docs/olimpo.js` trata da
  câmara, dos nomes e do painel. `docs/olimpo-cena.js` desenha a cena em WebGL2 (céu, montanha, disco, ligações, jogos, máquinas,
  partículas). Sem bibliotecas. Num aparelho sem WebGL2, `olimpo.js` desenha tudo em 2D.
- Cada cometa, onda ou legenda é um acontecimento de um destes ficheiros. O céu, a poeira, os varrimentos e a câmara são cenário, e a
  página diz isso em «Como ler».
- «Filme» é a câmara automática: os planos estão em `PLANOS` e a ordem em `GUIAO` (`olimpo.js`). Está desligada para quem pede menos
  movimento no aparelho.
- A imagem tem sempre a resolução do ecrã. Se o aparelho não acompanha, a página desce em `NIVEIS` (e, sem placa gráfica à altura, em
  `NIVEIS_2D`): tira partículas, brilho e imagens por segundo, nunca nitidez. Só a cena, e só em ecrãs muito densos ou maiores do que
  1920 × 1080, pode levar menos píxeis. Os textos e os ícones assentam sempre em píxeis inteiros (`poe`, `carimba`), e um teste conta
  as falhas. O nível a que se chegou fica guardado no navegador (`olimpo-detalhe`) durante três dias.
- Um robô, uma fonte ou um cérebro novo entra na lista `MAQUINA` de `olimpo-core.js`, com as ligações em `CIRCUITO` e uma frase em `FAZ`
  (`olimpo.js`). Os testes falham se a lista tiver um workflow que já não existe.
- O GitHub aceita 60 pedidos por hora por ligação sem chave, e a página faz cerca de 28. Se o limite for atingido, a página avisa e o
  resto continua.
- A letra é a Jura (SIL OFL 1.1, `docs/jura-OFL.txt`), só com os caracteres latinos.

### Backtest Pinnacle (`docs/pinnacle.html`)

O separador **Backtest** usa o motor independente `docs/backtest-core.js`. Normaliza os feeds publicados nas branches
`pinnacle-dados` e `pinnapi-dados` e os aliases de `data/ledger/team_aliases.csv`; os resultados vêm já nesses feeds.
Identidade de jogo exige equipas, competição e início compatíveis (até 15 minutos); IDs iguais só são aceites quando
os dados de equipa/competição/hora disponíveis não entram em conflito. Casos que não passam esta regra não são
fundidos.

- **Cronologia:** pré-jogo entra seis horas antes do início, pelo snapshot timestampado mais recente até ao corte,
  com idade máxima de 120 minutos. Snapshots posteriores ou antigos ficam na auditoria, não geram entradas.
  Ao vivo usa a primeira queda elegível timestampada depois do início e antes de o resultado ficar disponível;
  sem hora verificável do resultado, a entrada ao vivo é excluída. Handicap ao vivo requer o marcador no instante
  do sinal e liquida apenas a diferença posterior. Nos resumos agregados, `generated_at_utc` pode identificar
  a hora do snapshot publicado quando não existe timestamp de mercado; não é tratado como hora individual de cada
  movimento. Na janela futura, esse snapshot pode ser usado como estado actual se tiver no máximo 120 minutos.
  No backtest, continua obrigado a ser anterior ao corte de seis horas. Sem timestamp do snapshot, o registo fica
  excluído e é explicado na auditoria.
- **Mercados/liquidação:** 1X2, totais, handicaps asiáticos, cantos e cartões. Linhas de quarto dividem a stake em
  duas linhas adjacentes; resultados sem score/estatística ficam pendentes. Push e void não são derrotas.
- **Métricas:** P&L aplica retorno de odds decimais: vitória `stake × (odd − 1)`, derrota `−stake`, meia vitória/
  derrota `±0,5` do respetivo retorno/perda e push/void `0`. ROI usa lucro líquido sobre toda a stake colocada
  (incluindo exposição pendente); Yield usa a stake das apostas resolvidas. Kelly fracionada usa apenas resultados
  cuja disponibilidade é anterior à decisão e é limitada pela probabilidade/amostra mínima e stake máxima configuradas.
- **Universo/auditoria:** são contados os jogos presentes nos feeds consultados, não todos os jogos disputados.
  A janela futura apresenta os motivos de exclusão por mercado (timestamp em falta/antigo, histórico de abertura,
  queda mínima, intervalo de odds, fonte/mercado e consenso) e exemplos de jogos sem sinal. Um jogo sem snapshot
  suficiente é separado de um jogo avaliado sem sinal; ausência de resultado permanece pendente.

Os cinco exemplos do pedido estão preservados em `tests/fixtures/backtest-pinnapi-samples.json`, com os registos
publicados na branch `pinnapi-dados` no commit `9446446e359eca6180b75a41d1b2363eaef4f063`. Nos resultados locais,
CSKA Sofia–Thun (4–1) e Crvena Zvezda–Trabzonspor (2–1) têm resultado reconciliado; não foi encontrado resultado
para Braga–Egnatia, Inter Escaldes–AGF ou Jablonec–Iberia 1999. Nenhum dos cinco snapshots passa a política
pré-jogo de seis horas/idade máxima: um é posterior ao corte e quatro são demasiado antigos. Por isso, esses
exemplos validam a reconciliação e a auditoria, não uma rentabilidade histórica.

Executar os testes do motor com `node --test tests/backtest-core.test.cjs`. Para abrir a página no checkout,
servir a raiz do repositório, por exemplo com `python -m http.server 8000`, e visitar
`http://localhost:8000/docs/pinnacle.html`; o motor é carregado relativamente à página e os dados em `main` usam
os URLs públicos `raw.githubusercontent.com`, compatíveis com o site estático. A página continua a usar o processo
normal de publicação do dashboard em GitHub Pages.

Princípios: **regras fixas e auditáveis**, **falhar fechado** (na dúvida, não avisar e não liquidar) e **nunca reescrever o passado** (os
registos só acrescentam) — [ADR 0001](adr/0001-fixed-rules-fail-closed.md).
