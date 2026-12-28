# Variáveis de ambiente

Todas as variáveis que o código de `scripts/` lê. `tests/test_environment_doc.py` falha se o código passar a ler uma variável que não
esteja nesta página. As variáveis `GITHUB_*` são as do próprio GitHub Actions e não estão listadas.

**Segredos** (marcados 🔒) ficam em GitHub → Settings → Secrets and variables → Actions. Nunca em ficheiros, issues ou chats.

| Variável | Para quê | Omissão | Lida em |
|---|---|---|---|
| `PINNAPI_KEY` 🔒 | Odds Pinnacle ao vivo (pinnapi) | — (sem ela não recolhe) | `pinnapi_live` |
| `BSD_API_KEY` 🔒 | Resultados BSD | — (sem ela salta) | `pinnapi_live`, `pinnacle_drops` |
| `HIGHLIGHTLY_KEY` 🔒 | Resultados Highlightly | — (sem ela salta) | `pinnapi_live`, `pinnacle_drops` |
| `CLOUDFLARE_ACCOUNT_ID` 🔒, `MASTER_BRAIN_LLM_API_KEY` 🔒 | Modelo de linguagem que confirma nomes de equipas parecidos na liquidação (Workers AI, escalão gratuito) | — (sem elas salta) | `pinnapi_live`, `pinnacle_drops` |
| `TG_BOT_TOKEN` 🔒, `TG_CHAT_ID` 🔒 | Bot e conversa do alerta. Só o passo de envio os recebe | — (sem eles não envia) | `pinnapi_live --send-outbox` |
| `TELEGRAM_ENABLED` | Fase 1: reservar avisos sem receber o token (`true`/`false`, calculado no workflow) | — | `pinnapi_live` |
| `RUN_ID` | Identifica as reservas da execução | — | `pinnapi_live` |
| `ODDSPAPI_API_KEY` 🔒 | Histórico de odds da OddsPapi. Segredo do ambiente `oddspapi` (só o ramo `main`), nunca do repositório; só o `oddspapi-recolha.yml` o recebe | — | `oddspapi_recolha` |
| `ODDSPAPI_MONTHLY_LIMIT` | Pedidos OddsPapi por mês | `250` | `oddspapi_recolha` |
| `ODDSPAPI_RESERVE` | Pedidos guardados de reserva no mês | `10` | `oddspapi_recolha` |
| `PINNACLE_BACKFILL_FROM` | Primeiro dia do histórico | `2026-11-01` | `oddspapi_recolha` |
| `PINNACLE_MAX_DAYS` | Dias de histórico por execução | `2` | `oddspapi_recolha` |
| `PINNACLE_MAX_FIXTURES` | Jogos por dia | `250` | `oddspapi_recolha` |
| `PINNACLE_MINUTES` | Tempo máximo da recolha (minutos) | `75` | `oddspapi_recolha` |
| `PUBLISH_NAME` / `PUBLISH_EMAIL` | Autor do commit de dados | `goal-roi-data` | `publish_data_branch.sh` |
| `ESTADO_FORMATO` | Forma dos estados e do arquivo de fechos nos ramos de dados: `duplo`, `partes` ou `inteiro` ([ADR 0009](adr/0009-estados-em-partes.md)). Variável do repositório; vazia, a passagem a `partes` é automática aos 80 MiB | `duplo` | `publish_data_branch.sh` |

`GH_TOKEN`, `MODE` e `SCORES` são definidas e usadas dentro dos próprios workflows.

**Já não são lidos por nada** (podem ser apagados no GitHub): segredos `TG_API_ID`, `TG_API_HASH`, `TG_SESSION`, `TG_SCANGOAL`; variáveis
`GOAL_ROI_*`.
