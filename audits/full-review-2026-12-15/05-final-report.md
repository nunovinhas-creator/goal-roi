# Relatório de Revisão Completa

## Alvo

`scangoal/` (47 módulos Python, 17,6 mil linhas, mais `trust/` e `prospective_protocol.json`), com contexto de `scripts/`, `.github/workflows/`, `ops/`, `tests/` e `docs/`. Detalhe em `00-scope.md`.

## Resumo executivo

O código tem muitas salvaguardas de integridade (recusa por omissão, journals atómicos com lock, 1504 testes, 85 % de cobertura). Os riscos principais estão à volta disso:
- regras críticas duplicadas que já divergem (liquidação, escrita atómica, entrega Telegram);
- uma falha de verificação criptográfica nos recibos RFC 3161;
- o caminho Telegram em produção (`scripts/pinnapi_live.py`) sem as garantias do pacote `notify`;
- workflows com permissões e segredos em excesso, e estado em ramos órfãos reescritos com `git push -f`;
- `report.build` com ≈276 s, quase todo em `brain.evaluate`.

Contagens: 4 críticos, 35 altos, 56 médios, 35 baixos (≈130 achados). Há sobreposição entre fases (por exemplo `report.LAST`, escrita atómica, `guard_claims`, `load_registry`); a lista abaixo agrupa-os.

## Achados por prioridade

### Crítico (P0)

1. **Recibo RFC 3161 antedatável** (Segurança S1, Testes F1): `scangoal/scientific_receipts.py:91-103` obtém a hora por análise de texto da saída do `openssl`, incluindo campos não assinados (prova de conceito omitida). Já corrigido noutra sessão (PR #205); este relatório não propõe alterar `scientific_receipts.py`. Invalida a cronologia independente usada em `certification.py:247`, `scientific_commitments.py:73`, `llm_eval.py:139`. Correção em curso no PR #205; falta cobrir com testes hostis (F1).
2. **`brain.evaluate` O(hipóteses × sinais), 2× por build** (Desempenho P1): `brain.py:735-815,1066,1075`; `report.build()` ≈276 s, perto do limite de 18 min do job. Memoizar, anotar `match_identity` uma vez, índice invertido, evitar o duplo evaluate.
3. **`report.json` sem contrato nem versão** (Docs C1): 15 MB, 29 chaves, vários consumidores (notify, certification, watch, dashboard, externos); cinco convenções de versão incompatíveis.
4. **Sem runbooks de recuperação** (Docs C2): `StakeStateError`, `hypotheses.json` corrompido, `NOTIFY_STATE_MISSING`, sessão Telegram perdida.

### Alto (P1)

Integridade de dados e entrega
- `brain.load_registry` devolve `{}` se `hypotheses.json` estiver corrompido e `report.build` reescreve-o sem atomicidade (A1; `brain.py:1336-1340`, `report.py:960-963`, `llm.py:433,514`); sem teste (F3).
- Escritas não atómicas de `report.json`, `hypotheses.json`, `prospective.py:399`; ≈11 implementações de escrita atómica com garantias diferentes (M5, Arq.7, P7).
- `stake_alerts.persist` (`:80-83,184-194`) pode bloquear o canal Stake para sempre (A4, F4).
- Produção Telegram (`pinnapi-live`) envia antes de publicar estado → reenvio possível; caminho do pacote `notify` praticamente inativo (Arq.4, D9, H1, H2).
- `polymarket_observer.JournalCursor` perde linhas se falhar a meio do lote (M7, F5).
- `git push -f` para ramos de dados sem proteção; `closes_archive.jsonl` "append-only" só por convenção (D8, H3).

Consistência de regras
- Liquidação escrita em 5 sítios com normalização diferente (A2, F6).
- `betfair_audit.snapshot` copia `report.load_bet_inputs` e omite a verificação `external_matches` (A3, F7).

Arquitetura
- 17 ciclos de importação escondidos por ≈35 imports em funções (Arq.1); `results_bsd` como biblioteca partilhada (Arq.2); `report.LAST` global (Arq.3).

Desempenho
- `beta_cdf/beta_ppf` por bisseção (P2); `walk_forward`, `llm_eval`, `equivalence.Index.games` quadrático (P3); relatório reconstruído várias vezes por run, incluindo `notify` só para sinais Stake (P4); `report.json` com `game_ids` ≈9,5 MB e duplicado em `data/` e `docs/` (P5).
- Nota: a Fase 4 desaconselha `scipy` (≈100 MB) para duas funções; preferir implementação stdlib validada contra referência.

CI/CD e segurança operacional
- Permissões largas e `persist-credentials: true` (D1); passos com 7 segredos e `TG_SESSION` em CI (D2, S3); `actions/cache@v4` por tag e `pip install` sem versão (D3); dependências sem hashes/dependabot/pip-audit (D4, S2); watchdog Cloudflare sem alerta, deploy nem cobertura de `pinnapi-live` (D14).
- `guard_claims` contornável por ofuscação Unicode e ausente no caminho de produção (S4, F2).

Testes, documentação e padrões
- Testes em falta para `guard_claims` (F2), registo corrompido (F3), falha entre escritas (F4), cursor Polymarket (F5), paridade de liquidação (F6), Betfair 34-38 % (F7).
- README apresenta o `notify` como produção (H1); semântica de entrega só em prosa (H2); sem arquitetura/ADR para git como base de dados (H3); 28 de 44 variáveis de ambiente sem documentação e lista de segredos incompleta (H4); sem setup/CI/deploy (H5); orçamentos de tempo dispersos (H6); procedimento RFC 3161 isolado (H7).
- Zero anotações de tipo (925 funções) e sem `pyproject.toml`/lint/mypy em CI (BP1, BP2).

### Médio (P2)

- Qualidade: funções longas (`build_bets` 160 linhas, `llm_eval._evaluate` 233, `brain.evaluate`, `notify.deliver`); dicts de ~50 chaves; quatro máquinas de entrega Telegram com vocabulários diferentes; estado corrompido tratado como vazio (`report.py:872-875,915-918,978-981`); parâmetro `chronology` sombreia o módulo; `notify.py` com 1 683 LOC; cinco implementações de "transação git"; contratos de dados implícitos; variáveis de ambiente como injeção de dependências (M1-M9, Arq.5-11).
- Segurança: cadeia de fornecimento, privilégios de workflows, redirects com cabeçalhos de autenticação (S2, S3, S5).
- Desempenho: `store.append_versions` reescreve `messages.jsonl`; concorrência `scangoal-write` descarta execuções; timeouts desfasados do custo real; registo cresce sem limite e recalcula tudo (P6-P10).
- Testes: golden de `brain.evaluate`, `notify.failure`, HTTP 402/429 do LLM, módulos com um só ficheiro de teste, concorrência multi-processo, segurança, testes de arquitetura/camadas, regressão de complexidade (F8-F15).
- Documentação: números do README desatualizados, ficheiros inexistentes, módulos/workflows sem menção, CLI e códigos de saída, docstrings desiguais, sem ADRs/CHANGELOG, sem notas de migração (M1-M8).
- Boas práticas: `subprocess` sem timeout em 4 sítios, configuração lida no import, `print` em vez de `logging`, strings de estado sem Enum, funções de tempo duplicadas, `open` sem `encoding` (BP3-BP8).
- CI/CD: gates em falta, sem CODEOWNERS, cadeia autoreferencial, `Report` sem timeout, sem alertas/métricas, IaC parcial, Pages sem gate, sem runbooks/backup do estado (D5, D6, D10-D13, D15, D16, D18, D19).

### Baixo (P3)

- Defeitos em `notify.failure`, parsing manual de argv, config no import, decisão por texto (`str(exc) in ('HTTP 402','HTTP 429')`), 9 variantes de `iso()`, estilo denso, URLs repetidas (B1-B7).
- Lock em `/tmp` sem verificar dono, `gzip.decompress` sem limite, leitor sem verificação do remetente, erros sem redação (S6-S9).
- Estilo/`__all__`/dependências/redirects HTTP (BP9-BP14); testes por data, README mistura camadas, `docs/` e `audits/` sem índice, língua mista (F16, L1-L4); interpolação `${{ }}` em `run:`, sem tags/releases, runners e Python não fixados (D7, D17, D20, D21).

## Achados por categoria

| Categoria | Crítico | Alto | Médio | Baixo |
|---|---|---|---|---|
| Qualidade de código | 0 | 4 | 9 | 7 |
| Arquitetura | 0 | 4 | 7 | 3 |
| Segurança | 0 | 1 | 3 | 5 |
| Desempenho | 1 | 4 | 5 | 5 |
| Testes | 1 | 6 | 8 | 1 |
| Documentação | 2 | 7 | 8 | 4 |
| Boas práticas | 0 | 2 | 6 | 6 |
| CI/CD e DevOps | 0 | 7 | 10 | 4 |
| **Total** | **4** | **35** | **56** | **35** |

## Plano de ação recomendado

1. **Já (esforço pequeno)**
   - S1 já está a ser tratado no PR #205; acrescentar depois testes hostis (F1) sem alterar `scientific_receipts.py` nesta revisão.
   - Fazer `load_registry` falhar em vez de devolver `{}`, e criar `atomic_io.write_json` para `hypotheses.json`, `report.json`, `prospective` (A1, M5).
   - `notify.main`/`stake_alerts.main`: calcular sinais Stake sem `brain.build` (poupa ≈270 s por run, P4); fixar `actions/cache` por SHA e versões de `pip` (D3).
2. **Curto prazo (pequeno a médio)**
   - Persistir intenção antes do envio no `pinnapi-live` (D9) e reconciliar `stake_alerts.persist` a partir do log (A4).
   - Proteger os ramos de dados com rulesets e substituir `push -f` por fast-forward (D8).
   - Reduzir permissões e separar segredos por job (D1, D2); alerta e heartbeat no watchdog (D14).
   - Aplicar `guard_claims` robusto (NFKC, categorias Cf, alfabetos não latinos) e usá-lo no caminho de produção (S4/F2).
   - Escrever runbooks (Stake, registo, notify_state, sessão Telegram) e o quadro de estado do Telegram no README (C2, H1).
3. **Médio prazo (médio)**
   - Uma só política de liquidação em `parser.payoff`, com teste de paridade; auditoria a reutilizar `load_bet_inputs` (A2, A3, F6, F7).
   - Golden test de `brain.evaluate` e depois otimizações P1-P3 (F8).
   - Schema e versão de `report.json`, `docs/report-schema.md`, teste de CI (C1).
   - `pyproject.toml` com ruff/mypy/coverage/pip-audit/CodeQL em CI; hashes e dependabot (BP2, D4, D5).
4. **Longo prazo (grande)**
   - Cortar ciclos de importação, extrair `fixture_match`, `jsonio`, `gitstore`, `telegram_outbox`; dividir `notify.py` (Arq.1, 2, 5, 6).
   - `TypedDict`/`StrEnum`/anotações graduais (BP1, BP6).
   - Avaliação incremental e particionamento do registo; retirar `game_ids` de `report.json` (P5, P10).
   - ADRs, configuração e arquitetura documentadas (H3, H4, M7).

## Metadados

- Data da revisão: 2026-12-15
- Fases concluídas: 1 a 5 (Checkpoint 1 aprovado: "Continuar")
- Flags: nenhuma (`security_focus`, `performance_critical` e `strict_mode` desligadas)
- Limitações: definições reais do repositório e instalação do Worker não observáveis; CVEs das versões fixadas não verificados; os 10 erros de teste medidos (`telethon` em falta) são artefactos do ambiente; tempos medidos numa máquina de análise; nenhum ficheiro do código foi alterado. As verificações de segurança que exigiram execução correram só em ambiente isolado e não estão incluídas.
