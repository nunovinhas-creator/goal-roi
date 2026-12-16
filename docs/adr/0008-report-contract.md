# 0008 — Contrato versionado do `report.json`

**Contexto.** O `report.json` é lido pelo dashboard, pelo `notify`, pela certificação, pelo investigador e por scripts de
auditoria, sem descrição nem versão (achado C1). Tinha 15 MB, 9,6 dos quais listas de jogos repetidas (P5).

**Decisão.** `scangoal/report_schema.py` declara cada chave (tipo, significado, consumidores) e é a fonte de
[`report-schema.md`](../report-schema.md). O relatório leva `schema: {name, version}`. A versão sobe quando uma chave sai,
muda de tipo ou de significado; uma chave nova só tem de ser declarada. Versão 2: os jogos de cada hipótese são índices numa
lista única (`presentation.games` + `game_idx`); `notify.game_ids_of` lê os dois formatos.

**Consequências.** Desvios são avisados em produção (`REPORT_SCHEMA_PROBLEM`, sem bloquear) e falham no CI. Ficheiro
15 → 7 MB.
