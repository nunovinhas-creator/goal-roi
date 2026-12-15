# Phase 1: Code Quality & Architecture Review

## Code Quality Findings

### Alta
- A1. `brain.load_registry` (brain.py:1336-1340) devolve `{}` se `hypotheses.json` estiver corrompido; `report.build` (report.py:960-963) reescreve-o com `write_text` não atómico → perda do registo de hipóteses (também llm.py:433/514; locks diferentes entre llm e report).
- A2. Regra de liquidação duplicada em 5 sítios (report.py:259-267, 433-441; betfair_audit.py:124-127; scientific_commitments.py:27; parser.settle) com normalização de mercado diferente (strip/lower vs casefold).
- A3. `betfair_audit.snapshot` (l.109-112) copia `report.load_bet_inputs` e omite `external_matches` na aceitação do resultado Highlightly aos 90' → pode aceitar resultado de outro jogo.
- A4. `stake_alerts.persist` (l.80-83, 184-194) escreve log e estado em duas substituições sem atomicidade conjunta nem fsync; falha entre ambas → `StakeStateError` permanente (canal Stake bloqueado).
### Média
- M1. Funções longas/complexas: report.build_bets (160 linhas, ~107 ramos), llm_eval._evaluate (233/91), brain.evaluate (108/63), brain.confirmation (147/54), notify.deliver (117), report.load (114/61); tuplos de 7 posições (resolve_score), closures em dicts, código repetido.
- M2. Apostas/hipóteses como dicts de ~50 chaves com chaves `_privadas` implícitas; sugerir TypedDict.
- M3. `report.LAST` global (report.py:19, 964-967; notify:1673, watch:153, stake_alerts:226, certification:366).
- M4. Dependências circulares contornadas com imports locais (report↔results_bsd, details_hl, prospective, notify↔stake_alerts, chronology↔opportunity_results).
- M5. ~11 implementações de escrita atómica com garantias distintas (várias sem fsync/tmp fixo; report.json, hypotheses.json, prospective.py escritos diretamente). Criar `atomic_io.py`.
- M6. Quatro máquinas de entrega Telegram "at-most-once" com vocabulários e políticas de falha diferentes (notify, stake_alerts, dropping_odds_alerts, authorization_alerts).
- M7. polymarket_observer: `JournalCursor.read` marca linhas como vistas antes do processamento → perda de sinais se `consider()` falhar a meio (l.166-203, 497-509, 611-614).
- M8. Ficheiros de estado corrompidos tratados como vazios sem sinal (report.py:872-875, 915-918, 978-981; results_bsd.load_json; polymarket_observer existing_keys).
- M9. Parâmetro `chronology` sombreia o módulo `chronology` (report.py:31, 303/309).
### Baixa
- B1. `notify.failure` (l.1544-1579): NOTIFY_DURABLE só com espaços → AttributeError; notify_health.json corrompido sem tratamento; mutação externa de `publish.paths`.
- B2. `notify.main`: try/except repetidos, parsing manual de argv.
- B3. Config lida no import (results_bsd.py:22-23; int() inválido rebenta import).
- B4. Lógica baseada em texto/índices (llm.py:483-486 `str(exc) in ('HTTP 402','HTTP 429')`; llm_eval.py:640, 651-660).
- B5. 9 variantes de `iso()` com formatos diferentes (algumas sem conversão UTC: notify.iso, polymarket_close._iso).
- B6. Estilo inconsistente (betfair_audit, shadow, shadow_ops); sem ruff.
- B7. URLs repetidos (notify.py:60, 1578; authorization_alerts.py:263).

## Architecture Findings

### Alta
1. Dependências circulares entre camadas (17 ciclos; ~35 imports dentro de funções): report↔results_bsd, chronology↔opportunity_results, brain↔certification↔report, details_hl↔report, notify↔stake_alerts. Recomendação: mover `pending_targets` para módulo de aplicação, separar CLI de `certification`, teste de camadas (import-linter) no CI.
2. `results_bsd` é biblioteca partilhada de facto (`load_json`, `norm_team`, `time_ok`, `match_events`, estado de resultados usados por notify, llm, details_hl, betfair_audit, report, results_hl…). Recomendação: `jsonio.py`, mover identidade de equipas para `match_identity`, `result_archive.py`.
3. Global `report.LAST` como canal entre módulos (stake_alerts, notify, watch, certification; KeyError se `build` não correu; notify reconstrói relatório de ~15 MB). Recomendação: `build()` devolve `ReportRun`.
4. Dois caminhos de alertas Telegram com garantias diferentes: pacote `notify` (outbox rigoroso, quase inativo) vs `scripts/pinnapi_live.py`→`drops_brain.notify` (estado só em memória antes do envio, push -f em ramo órfão, risco de reenvio). Recomendação: `telegram_outbox` comum ou ADR a aceitar "pelo menos uma vez".
### Média
5. `notify.py` (1 683 LOC) concentra transporte, formatação, regex de alegações, migração, saúde, outbox, GitPublisher, CLI. Dividir em telegram/outbox/notice_policy/notify_cli.
6. Cinco implementações de "transação via git" (publication.Publisher, notify.GitPublisher, llm_budget.GitBudget, dropping_odds_journal.GitJournal, shadow_ops.Publisher) + três workflows com push -f. Criar `gitstore.py`.
7. Escrita atómica inconsistente: temp fixo sem fsync (results_bsd.save_result_state l.410, shadow.py l.342/349, stake_alerts._atomic_json, watch l.131); escrita direta (report.main report.json l.1016, report.build hypotheses.json l.963, prospective.py l.399, betfair_audit l.328-329). Função única `jsonio.write_atomic`.
8. Contratos de dados implícitos; 4 convenções de versão; `report.json` (15 MB) sem schema; dicts em vez de TypedDict/dataclass.
9. API de leitura duplicada (`report.load` tuplo de 5 + parâmetro de saída vs `load_bet_inputs()`/`BetInputs`); observador reimplementa leitura.
10. Variáveis de ambiente como injeção de dependências (`SCANGOAL_DATA_DIR`, mutação temporária de os.environ, 13 constantes lidas no import).
11. Recalcular tudo a cada execução: data/ 97 MB; `store.append_versions` reescreve messages.jsonl inteiro; JSON grandes reescritos e enviados ao git.
### Baixa
12. `report.build` com efeitos secundários (hypotheses.json, CSV, LAST); importa 13 módulos.
13. Convenções inconsistentes (linhas com `;` em betfair_audit/shadow/shadow_ops; helpers de tempo duplicados em 10 módulos; estados de hipótese como strings; sem ruff no CI).
14. Configuração LLM fixa no módulo; criar interface `LLMClient`.
### Pontos fortes
Núcleo sem I/O, fail-closed, journals atómicos com lock, pontos de injeção para testes.

## Critical Issues for Phase 2 Context

- Integridade de dados: escritas não atómicas de `hypotheses.json`/`report.json`/`prospective`; `load_registry` devolve `{}` em corrupção (A1, M5, M8).
- Entrega Telegram: caminho de produção (`scripts/pinnapi_live.py` → `drops_brain.notify`) sem outbox, risco de reenvio; `stake_alerts` pode bloquear (A4, M6, Arq.4); `push -f` em ramos órfãos apaga histórico.
- Divergência de regras de liquidação/identidade entre produção e auditoria (A2, A3) — risco de integridade científica/ROI.
- Superfícies de segurança a rever: chamadas HTTP (Telegram, Cloudflare Workers AI, BSD, Highlightly, Polymarket), tokens/segredos em env, `git push` com identidade, workflows, regex de alegações em notify.
- Performance: data/ 97 MB; `store.append_versions` reescreve `messages.jsonl` inteiro; `report.build` relê tudo a cada 10 min; `notify` reconstrói relatório de ~15 MB; lock `flock` em /tmp (llm) vs nenhum (report).
