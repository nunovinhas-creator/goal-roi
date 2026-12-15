# Phase 3: Testing & Documentation Review

## Test Coverage Findings

Medido: 1504 testes em ≈753 s (≈12,5 min); 10 erros por `telethon` não instalado no ambiente de avaliação (dependência de `requirements.txt`), 1 skipped. Cobertura 85 % (linhas+ramos, 12 382 instruções, 4 948 ramos), sem mínimo exigido em CI. Baixa: `betfair_audit` 34 %, `betfair_reconcile` 38 %, `reader` 54 %, `watch` 71 %, `shadow_ops` 75 %, `scientific_receipts` 75 %, `publication` 78 %, `stake_alerts` 80 %, `shadow` 81 %. (`authorization_alerts`/`authorization_status` 0 % são artefactos da falta de telethon.) Pontos fortes: testes de equivalência (`test_brain_speed_equivalence`), adversariais, estado real com git/TemporaryDirectory, relógio fixo, fixtures de incidentes reais. Base unitária forte em módulos puros; topo lento (`report.build` ≈115 s).

### Crítica
- F1. `scientific_receipts.verify` (l.85-110) sempre mockada em `test_scientific_settlements`; só `test_temporal_audit.py:110-121` usa `.tsr` real; sem testes de saída hostil/ambígua do openssl, hora posterior a `as_of`, digest errado, openssl ausente/timeout. Testes com `subprocess.run` mockado + `.tsr` adulterado.
### Alta
- F2. `notify.guard_claims` (`notify.py:252-300`) sem testes de ofuscação Unicode; quase só `assertTrue` do caso feliz. Teste parametrizado de ofuscações.
- F3. `brain.load_registry` (`brain.py:1336`) sem teste por nome; sem teste de registo truncado nem de escrita atómica de `hypotheses.json`/`report.json`.
- F4. `stake_alerts.persist` (l.80-83, 184-194) sem teste de falha entre as duas escritas (80 % cobertura).
- F5. `polymarket_observer.JournalCursor` (l.166-203, 497-509) sem teste de falha a meio do lote (at-least-once), linha parcial, rotação, truncamento.
- F6. Regra de liquidação duplicada em 4 módulos sem teste de paridade (report, betfair_audit, scientific_commitments, parser); teste de contrato partilhado.
- F7. `betfair_audit` 34 %/`betfair_reconcile` 38 %; sem teste de equivalência `snapshot` vs `report.load_bet_inputs`.
### Média
- F8. `brain.evaluate` sem golden de ponta a ponta (equivalência só cobre `Votes.totals`/`eligibility`); `verify_report_invariance.py` é script, não teste — necessário antes das otimizações de desempenho.
- F9. `notify.failure`: `NOTIFY_DURABLE` com espaços/maiúsculas/vazio e ficheiro de saúde corrompido sem testes.
- F10. `llm.py`: HTTP 402 nunca testado; deteção por texto sem teste com `HTTPError` real.
- F11. `authorization_alerts`, `dropping_odds_alerts`, `shadow_ops`, `event_audit`, `event_intelligence` com um único ficheiro de teste.
- F12. Sem testes multi-processo de escritores concorrentes sobre o mesmo estado.
- F13. Testes de segurança em falta: escape HTML/Markdown no Telegram, path traversal em nomes derivados de dados, segredo sentinela em logs, `telegram_diagnostics` 27 %.
- F14. Sem testes de arquitetura/camadas/ciclos; CI só unittest/node/Playwright — sem ruff, pip-audit, `coverage --fail-under`, mypy.
- F15. Suite ≈12,5 min sequencial; sem testes de regressão de complexidade para `brain.evaluate`/`Votes` (usar contagem de chamadas).
### Baixa
- F16. Testes nomeados por data (`..._2026_11_30`), `sys.path` manipulado para `scripts/`, `assertTrue` opaco, sem helpers/fixtures partilhados.

## Documentation Findings

Resumo: 2 críticos, 7 altos, 8 médios, 4 baixos. Documentação abundante mas dispersa e orientada ao histórico; faltam contrato de dados, mapa de arquitetura, runbooks, inventário de variáveis/segredos, ADRs e notas de migração.

### Critical
- C1. `report.json` (15 MB, 29 chaves de topo) sem contrato nem versão (`report.py:1-5`); consumidores: notify, certification, watch, `docs/dashboard.js`, `docs/v6/*.js`, scripts de cutover e consumidores externos (`ops/reports-out-of-git/README.md`). Cinco convenções de versão incompatíveis (`_vN` em strings, `'version': 1`, `CRITERIA['version']`, `PRESENTATION`, `version==2` em shadow.py:277). Criar `docs/report-schema.md`/JSON Schema, campo `report_format`, teste de CI, política única.
- C2. Sem runbooks de recuperação: `StakeStateError` (8 pontos em `stake_alerts.py`, docstring "fail closed" sem desbloqueio); `load_registry` engole erros e devolve `{}` (`brain.py:1336-1340`) contra a promessa "o registo só cresce"; `NOTIFY_STATE_MISSING` (`notify.py:1519`) e `--init-state` (`notify.py:1642`) fora do README. Criar `ops/runbooks/` (Stake bloqueado, registo corrompido, notify_state em falta, pending.json abandonado, sessão Telegram perdida (exit 4), cadeia de recolha parada).
### High
- H1. README apresenta o `notify` como produção, mas `collect.yml:19-22` (14/12/2026) já não envia; o único envio é `scripts/pinnapi_live.py:559`, sem documentação das suas garantias. Acrescentar quadro de estado e tabela de caminhos.
- H2. Semântica de entrega (at-most-once vs at-least-once) só em prosa para o `notify`/`stake_alerts`; falta ADR com tabela por canal.
- H3. Git como base de dados/mutex, 5 publicadores no código + 3 inline em workflows; `pinnapi-live.yml` com `git push -f` a ramo órfão; ramos `pinnapi-dados`/`pinnacle-dados` não mencionados no README. Criar `docs/architecture.md` com diagrama.
- H4. Sem inventário de env vars/segredos: 44 variáveis, 28 fora do README; secção "Segredos" lista só `TG_API_ID/HASH/SESSION/SCANGOAL`; `vars.*` sem documentação. Criar `docs/configuration.md` e matriz workflow × permissões × segredos.
- H5. README sem setup/dev/CI/deploy (Python 3.11, Node/Playwright; README cita `scripts/test_offline.py` mas CI corre `python -m unittest discover -s tests -v` e `node --test ops/continuity/watchdog.test.mjs`); sem lint config.
- H6. Orçamentos de tempo dispersos (`collect.yml` 18 min, reader 220 s, watch 540 s; `watch.py:18-31` quatro limites; `pinnapi-live.yml` sleep 1140 em timeout 30 min; `carteiras.yml` 340 min). Tabela por workflow.
- H7. Procedimento RFC 3161 isolado em `audits/scientific-receipts.md`, sem rotação da raiz FreeTSA, códigos de saída nem referência no README; `scientific_receipts.py` sem docstring de uso.
### Medium
- M1. Números do README desatualizados/contraditórios (Highlightly "4 em 4 horas" vs 90 min em `results_hl.py:21`; BSD "uma vez por hora" vs 50 min em `results_bsd.py:23`; cron descrito como não dispara vs cron de reserva ativo; "Não faz apostas").
- M2. README referencia ficheiros inexistentes (`claude/drops-pinnacle-liquidacao-plano-2026-12-09.md`, `data/certification_ledger.json`, `data/manual_results.json`).
- M3. Sete workflows e ~16 módulos sem menção no README; `protocol/` e `ops/` sem índice.
- M4. CLI `python -m scangoal.X` sem doc consolidada (22 módulos com `__main__`, 9 com argparse; `notify.py:1617-1679` manual).
- M5. Códigos de saída operacionais não documentados (reader 4, convenção 3, `FAILED_EXIT`).
- M6. Docstrings desiguais (`publication.py` 1/22, `dropping_odds_alerts.py` 1/31, `authorization_alerts.py` 2/25, `prospective.py` 2/16, `betfair_reconcile.py` 0/7, `shadow_ops.py` 6/30, `results_bsd.py` 7/23, `notify.py` 54/103).
- M7. Sem ADRs nem CHANGELOG.
- M8. Alterações de formato sem notas de migração (`--migrate-*`); criar `docs/data-formats.md`.
### Low
- L1. README mistura produto, histórico de PR e regras (281 linhas). L2. `docs/` mistura relatórios históricos com ficheiros do Pages. L3. Língua PT/EN misturada. L4. `audits/` sem índice de estado.
