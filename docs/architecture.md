# Arquitetura do goal-roi

Mede o retorno (ROI) dos sinais do bot de Telegram de apostas e investiga, com regras fixas e auditáveis, que táticas
têm vantagem. Corre inteiramente em GitHub Actions; os dados vivem no próprio repositório (`main` e ramos de dados).
As decisões de fundo estão em [`docs/adr/`](adr/README.md); as variáveis de ambiente em
[`environment.md`](environment.md); a recuperação de avarias em [`runbooks.md`](runbooks.md).

## Processos

| Workflow | Quando | O que faz | Escreve em |
|---|---|---|---|
| `collect.yml` | de 10 em 10 min (`:03, :13, …`), e a cadeia reinicia-se a si própria | Ciclo principal (abaixo) | `main` (`data/`, `docs/`) |
| `continuity.yml` | de 15 em 15 min e depois de cada recolha | Repõe a cadeia de recolhas se parar | — |
| `dropping-odds.yml` | depois de cada recolha | Piloto de avisos de quedas de odds (handicap) | `main` (diário próprio) |
| `pinnapi-live.yml` | de 20 em 20 min (`:09, :29, :49`) | Odds Pinnacle pré-jogo; cérebro dos drops e Over provável; registos «Overs altos» e «queda para mais golos na última hora → Mais de 2,5» (sem Telegram desde 28/12); apostas simuladas do separador «Motor de sinais» e escolhas do motor (`scripts/motor_ideias.py`, sem Telegram desde 28/12); teste da aposta em foco (`scripts/motor_foco.py`, sem Telegram); teste do padrão em foco do Pensador, com alerta por jogo (`scripts/padrao_foco.py`), o único alerta Telegram em vigor; avisos Telegram em duas fases ([ADR 0004](adr/0004-pinnapi-two-phase-telegram.md)) | `pinnapi-dados` |
| `oddspapi-recolha.yml` | 06:17 e 14:17 UTC | Pede o histórico à OddsPapi. Único com a chave; não pode escrever ([ADR 0005](adr/0005-oddspapi-recolha-separada.md)) | — (artefacto de 7 dias) |
| `pinnacle-drops.yml` | de hora a hora e quando termina uma recolha do agendamento | Junta a recolha, liquida e publica. Sem a chave OddsPapi | `pinnacle-dados` |
| `cross-market-lab.yml` | de 30 em 30 min (cadeia própria) | Painel e teste final do Cross-Market Lab, a partir do que o `pinnapi-live` publicou. Sem segredos nem pedidos de odds ([ADR 0010](adr/0010-cross-market-lab.md)) | `cross-market-painel-dados` |
| `carteiras.yml` | de hora a hora (`:23`) | Estudo das carteiras Polymarket | `carteiras-dados` |
| `tests.yml` | cada push e PR | `ruff`, `pip-audit`, testes | — |
| outros (`fase1-auditoria`, `initialize-workers-ai-budget`, `pinnapi-probe`, `polymarket-rehearsal`) | à mão | auditorias e preparação | — |

### Ciclo principal (`collect.yml`)

1. **Ler o bot** (`scangoal.reader`, só leitura): últimas mensagens da conversa com o bot de sinais → `data/messages.jsonl`.
2. **Resultados** de fornecedores independentes: Highlightly (`results_hl`, `details_hl`) e BSD (`results_bsd`), com
   limites de pedidos por execução.
3. **Relatório** (`scangoal.report`): reconstrói tudo a partir dos dados, com o relógio da execução →
   `data/report.json` (contrato: [`report-schema.md`](report-schema.md)) e `docs/report.json` (dashboard).
4. **Registo prospetivo** (`scangoal.prospective`): só acrescenta.
5. **Publicar antes de avisar**: o estado é publicado no `main` antes de qualquer aviso ([ADR 0003](adr/0003-publish-before-notify.md)).
6. **Avisos Telegram** (`scangoal.notify`, `stake_alerts`).
7. **Leituras rápidas** (`scangoal.watch`): de 2 em 2 min até à recolha seguinte, refazendo o relatório quando há mensagens novas.
8. **Commit dos dados** e arranque da recolha seguinte; aviso ao utilizador se uma recolha falhar.

## Do sinal ao resultado (`scangoal/`)

```
reader ──► messages.jsonl ──► parser (sinal → aposta) ──► report.load_bet_inputs (relógio, identidade dos jogos,
                                                            resultados com fontes independentes)
                                                         ──► report.build_bets ──► parser.payoff (liquidação: ADR 0005)
                                                         ──► brain (hipóteses, estados, certificação)
                                                         ──► insights (estatística bayesiana, sem LLM)
                                                         ──► report.json ──► dashboard · notify · certificação · llm
```

- **`parser`**: interpreta as mensagens do bot e liquida apostas (`settle`, `payoff`).
- **`chronology`, `eligibility`, `match_identity`**: o que se sabia a cada instante, que apostas contam, que mensagens são o mesmo jogo.
- **`brain`**: avalia ~24 mil hipóteses registadas (`data/hypotheses.json`) com regras fixas; estados (`em observação`,
  `promissora`, …) só mudam com evidência prospetiva; certificação com recibos científicos ([ADR 0006](adr/0006-rfc3161-receipts.md)).
- **`insights`**: probabilidades e intervalos (beta-binomial), resumos por grupo.
- **`llm` / `llm_eval`**: investigador opcional (Cloudflare Workers AI) que propõe hipóteses; nunca decide estados.
- **`notify` / `stake_alerts` / `watch`**: avisos e leituras rápidas.

## Dados

| Onde | O quê |
|---|---|
| `main` `data/` | mensagens, resultados dos fornecedores, registo de hipóteses, estado e registo dos avisos, `report.json` |
| `main` `docs/` | dashboard estático (GitHub Pages) e `report.json` para ele |
| `pinnapi-dados`, `pinnacle-dados`, `carteiras-dados` | um único commit por publicação, substituído com `--force-with-lease` ([ADR 0002](adr/0002-data-branches-orphan-lease.md)); protegidos contra apagamento; os dois da Pinnacle não publicam se fossem perder jogos ou fechos, e guardam-nos em partes por dia ([ADR 0009](adr/0009-estados-em-partes.md)) |
| cache do Actions `brain-memory-*` | memória do cérebro entre recolhas ([ADR 0007](adr/0007-brain-memory.md)) |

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
`pinnacle-dados` e `pinnapi-dados`, os aliases de `data/ledger/team_aliases.csv` e os resultados BSD/Highlightly.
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

Princípios transversais: **regras fixas e auditáveis**, **falhar fechado** (na dúvida, não certificar, não avisar,
não liquidar) e **nunca reescrever o passado** (registos só acrescentam) — [ADR 0001](adr/0001-fixed-rules-fail-closed.md).
