# Phase 2: Security & Performance Review

## Security Findings

### Alta
- S1. Recibo RFC 3161 antedatável (CWE-347/CWE-20) — `scientific_receipts.py:91-103`: `verify()` obtém a hora e o número de série por análise de texto da saída do `openssl`, incluindo campos não cobertos pela assinatura, o que permite antedatar recibos (confirmado com uma prova de conceito, omitida aqui). Corrigido noutra sessão (PR #205, ramo fix/s1-rfc3161-signed-time). Invalida a cronologia independente usada em `certification.py:247`, `scientific_commitments.py:73`, `llm_eval.py:139`. Correção: analisar e verificar apenas o token assinado, exigir uma única ocorrência de cada campo; não usar como hora de verificação a hora alegada; considerar um parser ASN.1.
### Média
- S2. Cadeia de fornecimento (CWE-1357/829/494): `requirements.txt:1-2` sem hashes e transitivas não fixadas; `carteiras.yml:25` `actions/cache@v4` por tag; `carteiras.yml:31` `pip install numpy pandas` sem versão; `tests.yml:21` playwright; sem dependabot/pip-audit. CVEs das versões fixadas não verificados.
- S3. Privilégios excessivos nos workflows (CWE-250/269/522): `collect.yml:11-15` com contents/actions/id-token write ao nível do workflow; `pinnapi-live.yml:34-42` um passo com 7 segredos + persist-credentials; `pinnacle-drops.yml:34,46-50` idem; `TG_SESSION` (conta de utilizador, acesso total) em CI; ramos de dados reescritos com `git push -f` sem proteção (`carteiras.yml:50`, `pinnapi-live.yml:57`, `pinnacle-drops.yml:72`) e usados como estado de confiança.
- S4. `guard_claims` contornável (CWE-184/176) — `notify.py:252-300`: ofuscação Unicode (caracteres visualmente equivalentes ou invisíveis) e sinónimos de afirmações passam (confirmado com prova de conceito, omitida aqui); o caminho de produção (`scripts/drops_brain.py:956`, `drops_thinker.py:173`, `alerta_over_provavel.py:67`) não usa o guarda.
### Baixa
- S5. `urllib` reencaminha cabeçalhos de auth em redirects cross-domain; chave OddsPapi na query string (`results_bsd.py:53`, `details_hl.py:34`, `llm.py:50`, `scripts/pinnapi_live.py:62-64`, `scripts/pinnacle_drops.py:116-118`). Usar opener sem redirects.
- S6. Erros sem redação gravados em ramo publicado (`scripts/pinnacle_drops.py:841,1008,1019`).
- S7. `reader.py:46-51,128` não confirma que o remetente é o bot.
- S8. Lock dir em /tmp sem verificar dono (`llm.py:384-386`).
- S9. `gzip.decompress` sem limite (`scripts/carteiras_collect.py:36-37`).
- Info: `scripts/authorize.py:9`/`authorize_qr.py:39` imprimem a StringSession; commits com `gpgsign=false` e identidades noreply; pin `ROOT_SHA256` no mesmo repositório do PEM.
### Verificado sem problemas
Sem shell=True/eval/pickle/yaml.load; chamadas git com listas e SHAs validados; gatilhos `workflow_run` filtrados; sem expressões não confiáveis em `run:`; IDs externos validados; token Telegram não aparece em erros; sem parse_mode em notify.send e escape HTML nos scripts; sem verify=False.

## Performance Findings

Medições em cópia de `data/` (16 690 mensagens, 24 127 hipóteses). Conclusão central: o gargalo não é I/O/parsing JSON (≈6 s) mas CPU em `brain` — `report.build()` completo ≈ 276 s (≈4,6 min), ~270 s em `brain.build`/`walk_forward`/`llm_eval`.

### Crítico
- P1. `brain.evaluate` O(hipóteses × sinais), corre 2× por build (`brain.py:735-815`, chamadas em 1066 e 1075; `insights.summarize` l.753, `committed_fixtures` l.750, `prospective_summary` l.777, `game_steps` l.804). ≈200 s de 276 s. Otimizar: memoizar por conjunto de sinais, anotar `match_identity` uma vez, índice invertido por bitmask, evitar o duplo evaluate, paralelizar por família. Meta <60 s.
### Alto
- P2. `beta_cdf`/`beta_ppf` por bisseção (40 iterações) sem vetorização, cache ineficaz (`insights.py:35-47, 88-93, 108`). Usar `scipy.special.betainc/betaincinv` e validar a 1e-9.
- P3. `walk_forward` (`brain.py:1240-1275`), `llm_eval` (`483-560`, `Redundancy` por hipótese LLM) e `equivalence.Index.games` quadrático (`equivalence.py:45-55`, `m >>= 1`): ≈25–50 s. Iterar só bits ligados.
- P4. Relatório reconstruído várias vezes por run: `notify.py:1670-1676`, `stake_alerts.py:222-225`, `watch.py:134-156`, `llm.py:431`, `prospective.py:145-149`, `results_bsd.py:415-423`, `details_hl.py:218`. Stake só precisa de `load_bet_inputs`+`build_bets` (≈4 s): poupa ≈270 s por run.
- P5. `report.json` 15 MB, ~75% `brain.presentation`; `game_ids` ≈9,5 MB (`brain.py:1040-1047`); duplicado em `data/` e `docs/`; dashboard usa `cache:'no-store'` (`docs/dashboard.js:1147`). Mover `game_ids` para ficheiro à parte, `no-cache` com ETag, não duplicar. Manter `indent=1` (bons deltas git).
### Médio
- P6. `store.append_versions` reescreve `messages.jsonl` (15,8 MB) com fsync a cada anexo (`store.py:63-95`); custo atual baixo (≈0,2–0,5 s), cresce linearmente. Anexar com `O_APPEND`, ler só a cauda.
- P7. Escritas não atómicas de `hypotheses.json`, `report.json`, `prospective.py:399` (`report.py:963, 1016`).
- P8. Concorrência: grupo `scangoal-write` com 1 running + 1 pending descarta execuções agendadas silenciosamente; `flock` em /tmp só protege no mesmo runner; `report` sem lock (`collect.yml:16-18`, `continuity.yml:52-54`, `llm.py:381-388`, `store.py:76-77`).
- P9. Timeouts fixos desfasados do custo real (`collect.yml:26` 18 min; Report 276 s sem timeout próprio; watch 540 s). Se o registo crescer 2×, Report >9 min e o job estoira. Instrumentar tempo por fase.
- P10. Registo cresce sem limite e tudo é recalculado (`brain.py:735`, `report.py:960-963`; ~24 k hipóteses em ~4 semanas → crescimento super-linear). Avaliação incremental por família, arquivo de hipóteses inativas, particionar `hypotheses.json`.
### Baixo
- P11. `llm_eval` observation_proof/registry_history leem histórico git inteiro (`llm_eval.py:58-72, 158-230`), só offline.
- P12. I/O repetido (102 ocorrências de load JSON; ≈5–10 s/run); `lru_cache` em `norm_team` (`results_bsd.py:34`).
- P13. HTTP sequencial sem retry/backoff em 5xx/429; BSD `read(3_000_000)` pode truncar JSON (`results_bsd.py:50-70`, `results_hl.py:30-45`, `details_hl.py:30-42`).
- P14. Crescimento git: `report.json` duplicado; `results_*.json` reescritos inteiros (`results_bsd.py:408-412`); candidatos a JSONL/partição mensal.
- P15. Pico de memória ≈436 MB RSS no `report.build`; `splitlines` em 16 MB.

## Critical Issues for Phase 3 Context

- Testes necessários: `scientific_receipts.verify` com saída hostil do openssl (S1); `guard_claims` com texto ofuscado (S4); `load_registry` com ficheiro corrompido; escritas atómicas sob interrupção; equivalência numérica de `beta_*` (scipy) e de `brain.evaluate` memoizado/paralelo (resultados idênticos); `persist` do Stake com falha entre as duas escritas; observador Polymarket com falha a meio do lote; testes de camadas (import-linter).
- Documentação: ADR para git como base de dados e caminho Telegram oficial (`pinnapi-live` vs `notify`); contrato/schema de `report.json`; runbook de recuperação (Stake bloqueado, registo corrompido); documentação de timeouts/orçamentos de tempo e das permissões/segredos dos workflows.
