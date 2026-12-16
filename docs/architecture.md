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
| `pinnapi-live.yml` | de 20 em 20 min (`:09, :29, :49`) | Odds Pinnacle pré-jogo; cérebro dos drops e Over provável; avisos Telegram em duas fases ([ADR 0004](adr/0004-pinnapi-two-phase-telegram.md)) | `pinnapi-dados` |
| `pinnacle-drops.yml` | 06:17 e 14:17 UTC | Teste das regras de quedas Pinnacle (OddsPapi) | `pinnacle-dados` |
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
| `pinnapi-dados`, `pinnacle-dados`, `carteiras-dados` | um único commit por publicação, substituído com `--force-with-lease` ([ADR 0002](adr/0002-data-branches-orphan-lease.md)); protegidos contra apagamento |
| cache do Actions `brain-memory-*` | memória do cérebro entre recolhas ([ADR 0007](adr/0007-brain-memory.md)) |

Princípios transversais: **regras fixas e auditáveis**, **falhar fechado** (na dúvida, não certificar, não avisar,
não liquidar) e **nunca reescrever o passado** (registos só acrescentam) — [ADR 0001](adr/0001-fixed-rules-fail-closed.md).
