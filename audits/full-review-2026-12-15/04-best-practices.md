# Phase 4: Best Practices & Standards

## Framework & Language Findings

Aspetos positivos: zero `utcnow()`/`utcfromtimestamp()`/`distutils`/`shell=True`/`assert`/`global`/`except:` nu; todos os `urlopen` com `timeout`; escrita atómica com `tempfile`+`os.replace` (34 ocorrências); 25 `dataclass`; `Popen`+`killpg` em `shadow_ops.py:78-95`; erros sem segredos.
### Alta
- BP1. Zero anotações de tipo (925 funções, 1853 parâmetros), sem `from __future__ import annotations`. Anotar fronteiras públicas (`store`, `chronology`, `brain`, `notify`), mypy gradual; `TypedDict`/`dataclass(frozen=True, slots=True)`.
- BP2. Sem `pyproject.toml`/`python_requires`/lint/type-check em CI (só unittest; `tests/test_collector_install.py:225-226` fixa o conteúdo de `requirements.txt`). Criar `pyproject.toml` com ruff (E,F,I,UP,B,DTZ,S,PTH,T20) e mypy, primeiro informativo.
### Média
- BP3. `subprocess` sem `timeout` (`betfair_audit.py:37`, `certification.py:136`, `decision_audit_provenance.py:67`, `llm_eval.py:55`); ≥6 reimplementações de chamada a git → helper `run_git`.
- BP4. Config lida no import: 15 `int(os.environ…)` (`llm.py:21-22`, `results_bsd.py:22-23`, `watch.py:18-31`); `ValueError` no import. Dataclass de config com `from_env`.
- BP5. 127 `print`, só `telegram_diagnostics.py` usa `logging`; nenhum `print` para stderr. `logging` com redação de segredos, `basicConfig` só em `main()`.
- BP6. Zero `Enum`/`TypedDict`; estados string (`strategy_board.py:202,233,249`). `StrEnum` incremental (compatível com JSON).
- BP7. Funções de tempo duplicadas (`iso` em 9 módulos, `utc`/`utc_now` em 6, alias `UTC = timezone.utc` em 5); usar `datetime.UTC`/`chronology.iso` após testes de caracterização.
- BP8. `open`/`read_text`/`write_text` sem `encoding` em ≥21 sítios (`betfair_audit.py:204,307,328,332`, `shadow_ops.py:101,153`).
### Baixa
- BP9. 28 `except Exception` (notify, polymarket_observer, session_guard, watch, stake_alerts), na maioria justificados; sem hierarquia comum de exceções; confirmar `reader.py:23`, `results_bsd.py:64,514`, `authorization_alerts.py:263`, `dropping_odds_alerts.py:520`.
- BP10. Imports tardios (`session_guard.py:342`, `shadow.py:338`, `reader.py:32-33`, `telegram_diagnostics.py:20,32,51`, `llm.py:116` que importa de `scripts/` — inversão de dependência); sem `__all__`.
- BP11. Estilo denso com `;` (`betfair_audit.py` 36, `shadow.py` 48, `shadow_ops.py` 39 linhas) → `ruff format` em commit isolado.
- BP12. Dependências: pins exatos mas sem hashes nem Dependabot; `requirements-dev.txt` quando entrarem ruff/mypy.
- BP13. HTTP: 6 chamadores usam `urlopen` simples que segue redirects (`llm.py:50` com Bearer); reutilizar `NoRedirect` de `polymarket_shadow.py:95-125` num módulo comum `get_json`.
- BP14. (Informativo) Contra a recomendação de scipy da Fase 2: preferir beta incompleta regularizada em stdlib (`math.lgamma` + fração contínua) validada contra referência, ou aceitar scipy só se o CI tolerar ≈100 MB.

## CI/CD & DevOps Findings

Estado: gates de CI parciais; permissões/segredos fracos; estado em ramos órfãos frágil; deploy/rollback implícitos; IaC parcial; observabilidade fraca. Limite: definições reais do repositório e a instalação do Worker não foram observáveis (403 em consultas administrativas, `audits/recovery-n01-n07/README.md:25`).

### Alta
- D1. Workflows de escrita com permissões largas e `persist-credentials: true` (`collect.yml:11-15` contents/actions/id-token write ao nível do workflow; `pinnapi-live.yml:8-10`; `pinnacle-drops.yml:22-23`; `carteiras.yml:11-12,21-23`; `dropping-odds.yml:18-19`; `initialize-workers-ai-budget.yml:4-5`). Dividir em jobs recolha (read) / publicação (write), `id-token` só na cauda BSD.
- D2. Passos com 7 e 5 segredos em simultâneo e `TG_SESSION` (conta completa) em CI (`pinnapi-live.yml:34-42`, `pinnacle-drops.yml:46-50`, `collect.yml:89-92,151-154`). Separar decisão/LLM de envio, conta Telegram dedicada, Environments com revisores, data de rotação.
- D3. `actions/cache@v4` por tag e `pip install numpy pandas` sem versões (`carteiras.yml:25,31`), com `restore-keys` e token de escrita.
- D4. `requirements.txt` sem hashes/lock, sem dependabot, sem pip-audit; Playwright sem lockfile (`tests.yml:17,21`).
- D8. `git push -f` para ramos de dados sem proteção (`carteiras.yml:44-50`, `pinnapi-live.yml:51-57`, `pinnacle-drops.yml:66-72`): única cópia do estado; `touch closes_archive.jsonl` (`pinnapi-live.yml:47`) pode substituir o arquivo "append-only" por vazio; estado de um workflow lido por outro sem validação. Commits fast-forward, rulesets `non_fast_forward`/`deletion`, validação de esquema e verificação de superconjunto.
- D9. Produção Telegram sem outbox/intenção: envia (`pinnapi-live.yml:42`) e só depois publica estado (l.43-57) → reenvio se o job morrer; contraste com `collect.yml:129,139` (`NOTIFY_DURABLE: git`). Aplicar intenção em git antes do envio.
- D14. Watchdog Cloudflare só faz `console.log` (`ops/continuity/watchdog.mjs:64-76`), modo `observe` por omissão, sem pipeline de deploy nem rollback (`wrangler.toml:10-12`), só vigia `collect.yml` (não `pinnapi-live`), sem heartbeat externo, token `GITHUB_ACTIONS_TOKEN` não documentado.
### Média
- D5. Gates em falta: lint/format, cobertura com limiar, tipos, SAST/CodeQL, `actionlint` completo (só em `polymarket-rehearsal.yml:23-24`), `timeout-minutes` no job de testes (omissão 360 min), cache pip.
- D6. Sem CODEOWNERS; proteção de `main` não verificável; `ops/authorization-alert/ruleset.json` cobre só 2 ramos.
- D10. Concorrência `scangoal-write`: 1 running + 1 pending descarta sucessores da cadeia; `sleep 1140` em timeout 30 min (`pinnapi-live.yml:17,79-80`); cron de reserva pode substituir o sucessor.
- D11. Cadeia autoreferencial por `workflow_dispatch` pára silenciosamente se o workflow for desativado; minutos pagos a dormir (`collect.yml:208-215` 480 s, `pinnapi-live.yml` 1140 s).
- D12. `Report (fixed rules)` sem timeout próprio (`collect.yml:119-121`), soma dos limites ≈ 15 min vs 18 min de job (`collect.yml:26,95,156,215`); cortes classificados como `cancelled`.
- D13. Sem alertas nem métricas desde que a recolha deixou de enviar Telegram (14/12/2026); perda de autorização só em `::warning` (`collect.yml:189-195`). Definir 4 sinais mínimos (idade de `data/state.json`, taxa de sucesso, quota por API, atraso do `pinnapi-live`) e canal independente do GitHub.
- D15. IaC parcial; variáveis de comportamento fora do Git (`GOAL_ROI_BRAIN_GENERATOR`, `GOAL_ROI_POLYMARKET_SHADOW`, `GOAL_ROI_DROPPING_ODDS`, `ODDSPAPI_MONTHLY_LIMIT`, `PINNACLE_BACKFILL_FROM`); nenhuma ferramenta aplica `ruleset.json`.
- D16. Pages publicado por commit em `main` a cada ~10 min sem gate; vistas ≈80 % do pack Git; `fetch-depth: 0` (`collect.yml:44`). Validar `report.json` antes do commit; executar o plano em `ops/reports-out-of-git/README.md`.
- D18. Sem runbooks operacionais nem ADRs (só runbooks de cutover em `audits/`).
- D19. Sem cópia de segurança do estado (push -f; artefacto com 7 dias só para publicação pendente).
### Baixa
- D7. Interpolação `${{ steps.X.outcome }}` em `run:` (`collect.yml:179,186,214`) — enumerações, mas frágil.
- D17. Sem tags/releases; qualquer merge em `main` entra em produção em ≤10 min.
- D20. Ensaio Polymarket depende de endpoints públicos; `go install …@v1.7.9` sem checksum; `ubuntu-latest` misturado com `ubuntu-24.04`; `fase1-auditoria` publica JSON da consulta no log.
- D21. Workflows de dados sem `setup-python` (Python 3.11 só nos testes); sem `--dry-run` obrigatório em `pinnapi_live.py`.
