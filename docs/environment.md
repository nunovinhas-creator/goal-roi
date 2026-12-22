# Variáveis de ambiente

Todas as variáveis que o código de `scangoal/` e `scripts/` lê. `tests/test_environment_doc.py` falha se o código passar a
ler uma variável que não esteja nesta página. As variáveis `GITHUB_*` são as do próprio GitHub Actions e não estão listadas.

**Segredos** (marcados 🔒) ficam em GitHub → Settings → Secrets and variables → Actions. Nunca em ficheiros, issues ou
chats. Os outros valores, quando não são os de omissão, estão escritos nos workflows (`.github/workflows/`).

## Telegram

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `TG_API_ID` 🔒 | Aplicação Telegram da conta que lê o bot | — (sem ela não lê) | `reader`, `watch`, `scripts/authorize*.py` |
| `TG_API_HASH` 🔒 | Idem | — | idem |
| `TG_SESSION` 🔒 | Sessão da conta (StringSession; acesso total à conta). Renovar: `docs/runbooks.md` §4 | — | `reader`, `watch`, `session_guard` |
| `TG_SCANGOAL` 🔒 | Conversa do bot de sinais a ler | — | `reader`, `watch` |
| `TG_BOT_TOKEN` 🔒 | Bot que envia os avisos | — (sem ele não envia) | `notify`, `stake_alerts`, `pinnapi_live --send-outbox`, `authorization_alerts` |
| `TG_CHAT_ID` 🔒 | Conversa onde os avisos chegam | — | idem |
| `TELEGRAM_ENABLED` | Fase 1 do `pinnapi-live`: reservar avisos sem receber o token (`true`/`false`, calculado no workflow a partir da existência dos segredos) | — | `scripts/pinnapi_live.py` |
| `RUN_ID` | Identifica as reservas da execução do `pinnapi-live` (`run_id-run_attempt`); também usado por `scripts/cancelled_by_timeout.py` | — | `scripts/pinnapi_live.py`, `scripts/cancelled_by_timeout.py` |
| `GOAL_ROI_TELEGRAM_AUTH_ALERTS` | `on` liga o aviso de sessão Telegram invalidada | desligado | `authorization_events` |
| `SCANGOAL_AUTH_ALERT_DIR` | Pasta do trabalhador de avisos de autorização | — | `authorization_events` |
| `NOTIFY_DURABLE` | `git`: um aviso só sai depois de a intenção estar publicada no `main` (obrigatório para os avisos Stake) | — | `notify`, `stake_alerts` |
| `GOAL_ROI_HINTS` | `off` desliga os avisos de "indício" | — | `notify` |

## Fontes de dados

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `HIGHLIGHTLY_KEY` 🔒 | Resultados e minutos dos golos (Highlightly) | — (sem ela salta) | `results_hl`, `details_hl` |
| `HL_MAX_REQUESTS` | Pedidos de resultados por execução | `8` | `results_hl` |
| `HL_MIN_INTERVAL_MIN` | Minutos mínimos entre recolhas de resultados | `90` | `results_hl` |
| `HL_DETAILS_MAX` | Jogos com minutos dos golos por execução | `5` | `details_hl` |
| `HL_DETAILS_INTERVAL_MIN` | Minutos mínimos entre recolhas de minutos | `120` | `details_hl` |
| `BSD_API_KEY` 🔒 | Resultados BSD (só no cabeçalho `Authorization`, nunca impressa) | — (sem ela salta) | `results_bsd`, `scripts/pinnapi_live.py` |
| `BSD_MAX_REQUESTS` | Pedidos BSD por execução | `12` | `results_bsd` |
| `BSD_MIN_INTERVAL_MIN` | Minutos mínimos entre recolhas BSD | `50` | `results_bsd` |
| `PINNAPI_KEY` 🔒 | Odds Pinnacle ao vivo (pinnapi) | — | `scripts/pinnapi_live.py` |
| `ODDSPAPI_API_KEY` 🔒 | Histórico de odds da OddsPapi. Segredo do ambiente `oddspapi` (só o ramo `main`), nunca do repositório; só o `oddspapi-recolha.yml` o recebe | — | `scripts/oddspapi_recolha.py` |
| `ODDSPAPI_MONTHLY_LIMIT` | Pedidos OddsPapi por mês | `250` | `scripts/oddspapi_recolha.py` |
| `ODDSPAPI_RESERVE` | Pedidos guardados de reserva no mês | `10` | `scripts/oddspapi_recolha.py` |
| `PINNACLE_BACKFILL_FROM` | Primeiro dia do histórico Pinnacle | `2026-11-01` | `scripts/oddspapi_recolha.py` |
| `PINNACLE_MAX_DAYS` | Dias de histórico recolhidos por execução | `2` | `scripts/oddspapi_recolha.py` |
| `PINNACLE_MAX_FIXTURES` | Jogos por execução | `250` | `scripts/oddspapi_recolha.py` |
| `PINNACLE_MINUTES` | Tempo máximo da recolha (minutos) | `75` | `scripts/oddspapi_recolha.py` |
| `SCANGOAL_RECENT` | Mensagens do bot relidas por execução | `400` | `reader` |

## Cérebro, investigador e relatório

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `GOAL_ROI_BRAIN_GENERATOR` | `off` congela o gerador de hipóteses (as existentes continuam a ser avaliadas) | `on` | `report` |
| `GOAL_ROI_BRAIN_MEMORY` | Ficheiro da memória do cérebro entre execuções (`docs/adr/0007`). Sem ela, sem memória em disco | — | `report`, `watch` |
| `MASTER_BRAIN_LLM_API_KEY` 🔒 | Investigador (LLM, Cloudflare Workers AI) | — (sem ela não corre) | `llm`, `scripts/results_extra.py` |
| `CLOUDFLARE_ACCOUNT_ID` 🔒 | Conta Cloudflare do investigador | — | `llm`, `scripts/results_extra.py` |
| `LLM_MIN_INTERVAL_MIN` | Minutos mínimos entre execuções do investigador | `55` | `llm` |
| `LLM_MODEL` | Modelo preferido do investigador; os de reserva vêm a seguir (`llama-3.3-70b-instruct-fp8-fast`, `llama-3.1-8b-instruct-fast`) | — | `llm` |
| `GOAL_ROI_LLM_FREE_CONFIRMED` | Tem de ser `true` para o investigador correr (confirma que o uso fica no escalão gratuito) | — (não corre) | `llm` |
| `LLM_BUDGET_MODE` | `git`: o orçamento diário do investigador é contado e publicado no git (só no `main`) | — | `llm` |
| `GOAL_ROI_PUBLICATION_DIR` | Pasta onde fica a publicação pendente (manifesto e bundle git) para ser retomada | `.git/goal-roi-publication` | `publication` |
| `SCANGOAL_DATA_DIR` | Pasta de dados (testes e auditorias); a produção usa `data/` | `data/` | `store`, auditorias |

## Leituras rápidas (`watch`)

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `GOAL_ROI_JOB_STARTED_UTC` | Hora de início do job (primeiro passo do `collect.yml`); o `watch` mede o prazo a partir dela | — | `watch` |
| `WATCH_SECONDS` | Duração das leituras rápidas | `480` | `watch` |
| `WATCH_INTERVAL` | Segundos entre leituras | `120` | `watch` |
| `WATCH_RECENT` | Mensagens relidas em cada leitura rápida | `40` | `watch` |
| `WATCH_HARD_SECONDS` | Limite duro das leituras | `525` | `watch` |
| `WATCH_JOB_DEADLINE_SECONDS` | Prazo do job medido desde o início | `810` | `watch` |
| `WATCH_REFRESH_ESTIMATE` | Segundos que um relatório pode demorar (para não começar um sem tempo) | `240` | `watch` |

## Quedas de odds (`dropping-odds`)

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `GOAL_ROI_DROPPING_ODDS` | Modo do piloto de avisos de quedas: `off`, `shadow` (calcula sem enviar) ou `on` | `off` (qualquer outro valor também) | `dropping_odds_alerts` |
| `GOAL_ROI_DROPPING_ODDS_MAX_AGE_MIN` | Idade máxima de uma queda para avisar no piloto (`5`, `10` ou `15`) | — (outro valor: o piloto recusa arrancar) | `dropping_odds_alerts` |
| `GOAL_ROI_DROPPING_ODDS_ON_SINCE`, `GOAL_ROI_DROPPING_ODDS_ON_UNTIL` | Janela autorizada do piloto (ISO UTC), dentro do dia de hoje em Lisboa | — (sem janela válida: recusa) | `dropping_odds_alerts` |

## Polymarket

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `GOAL_ROI_POLYMARKET_SHADOW` | `on` (com a variável de repositório no workflow) liga o observador-sombra Polymarket | desligado | `polymarket_observer` |

## Publicação dos ramos de dados (`scripts/publish_data_branch.sh`)

| Variável | Para quê | Omissão |
|---|---|---|
| `PUBLISH_NAME` / `PUBLISH_EMAIL` | Autor do commit de dados | `goal-roi-data` |
| `ESTADO_FORMATO` | Forma dos estados e do arquivo de fechos nos ramos de dados: `duplo`, `partes` ou `inteiro` ([ADR 0009](adr/0009-estados-em-partes.md)). Variável do repositório; vazia, a passagem a `partes` é automática aos 80 MiB | `duplo` |

## Workflows (só lidas por passos de shell ou scripts de CI)

`GH_TOKEN` (token do próprio Actions para `gh`/API), `COLLECTOR_RUN_ID`, `ANCHOR_CHECKPOINT`, `NEXT_COLLECTION_FAILED`,
`TG_AUTHORIZATION_LOST`, `INITIALIZE`, `MODE`, `SCORES`: definidas e usadas dentro dos próprios workflows (`continuity.yml`,
`collect.yml`, `initialize-workers-ai-budget.yml`, `fase1-auditoria.yml`); ver os comentários junto de cada passo.
