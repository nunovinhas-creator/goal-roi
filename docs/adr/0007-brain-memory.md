# 0007 — Memória do cérebro por impressão digital do conteúdo

**Contexto.** O relatório demorava ~4 min, quase todo em `brain.evaluate` sobre ~24 mil hipóteses, perto do limite do job.
Medição de 15/12/2026: entre dois relatórios, 86 % das hipóteses têm os mesmos sinais, mas 27 % dessas mudam o
`prob_adds`, que depende de todos os sinais da família. Uma cache "por hipótese" daria resultados errados em silêncio.

**Decisão.**
- Só se guardam cálculos cuja chave inclui **tudo** o que leem: `game_steps` e `summarize` (impressão digital SHA-256 do
  conteúdo e da ordem dos sinais da hipótese, mais a data de registo) e `prob_adds` (também a impressão da família).
  O que depende do relógio (`committed_fixtures`, `prospective_summary`) é sempre calculado.
- Valor sem impressão digital fiável → calculado sem memória. Devolvem-se sempre cópias.
- Desligada por omissão; o `watch` e o passo "Report" ligam-na. Entre execuções fica na cache do Actions
  (`GOAL_ROI_BRAIN_MEMORY`): JSON gzip (nunca pickle), com o SHA-256 de todo o `scangoal/*.py` — qualquer alteração de
  código, ficheiro estragado ou de outro formato faz ignorá-la. Só se grava o que foi usado, e um processo que não avaliou
  nada não toca no ficheiro.

**Rejeitado.** Cache por hipótese só com os sinais da própria hipótese (errada em 27 % dos casos); pickle (executaria
código de um ficheiro adulterado); trocar métodos numéricos por outros mais rápidos que mudam valores publicados.

**Consequências.** Relatórios iguais byte a byte aos calculados de raiz (verificado com dados reais). Recolha seguinte
~2 min em vez de ~4. Testes: `tests/test_brain_steps_memory.py` (inclui uma mudança na família fora da hipótese) e
`tests/test_brain_memory_file.py`.
