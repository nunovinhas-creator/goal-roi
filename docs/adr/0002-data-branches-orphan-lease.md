# 0002 — Ramos de dados com um commit, publicados com `--force-with-lease`

**Contexto.** `pinnapi-dados`, `pinnacle-dados` e `carteiras-dados` são reescritos a cada execução (de 20 em 20 min,
2×/dia, de hora a hora). Guardar o histórico faria crescer o repositório sem necessidade. Até 15/12/2026 eram publicados com
`checkout --orphan` + `git push -f`: uma execução atrasada, ou que não conseguiu ler o ramo, apagava dados mais recentes
sem aviso (achado D8 da revisão).

**Decisão.** `scripts/publish_data_branch.sh` cria o mesmo commit único a partir de um índice temporário (sem mexer na
pasta de trabalho) e faz push com `--force-with-lease` contra o SHA lido no início da execução. Se o ramo mudou entretanto,
o push é recusado. Os três ramos estão protegidos contra apagamento (ruleset "ramos de dados", só *Restrict deletions*).

**Rejeitado.** Histórico completo nos ramos de dados (crescimento); bloquear *force push* no ruleset (impediria a
substituição do commit único).

**Consequências.** Uma corrida entre execuções falha em vez de perder dados. Duas publicações na mesma execução
encadeiam o lease ([0004](0004-pinnapi-two-phase-telegram.md)).

**Atualização (22/12/2026).** O lease protege contra corridas, mas não olha para o conteúdo: com o ficheiro de estado vazio
ou ilegível, `load_state` recomeça do zero sem erro, e publicá-lo apagava todos os jogos sem versão anterior no ramo.
Antes do commit, `scripts/estado_partes.py verificar` compara com o SHA do lease: `pinnapi_estado.json` e
`pinnacle_estado.json` não podem perder jogos já publicados, e `closes_archive.jsonl` só pode crescer. Se falhar, não se
publica nada. Uma poda de jogos feita de propósito tem de alterar essa regra na mesma PR
([runbook 1](../runbooks.md#1-publicação-bloqueada)). Os três ficheiros passaram a ir em partes por dia: [0009](0009-estados-em-partes.md).

**Atualização (28/12/2026).** O estudo das carteiras saiu ([0011](0011-limpeza-2026-12-28.md)). O ramo `carteiras-dados` deixou de ser escrito.
