# 0001 — Regras fixas, falhar fechado, registos só acrescentam

**Contexto.** O objetivo é saber se as táticas do bot têm vantagem real. Com milhares de hipóteses e dados que chegam aos
poucos, qualquer liberdade de escolha depois de ver os resultados (mudar regras, reavaliar com dados futuros, apagar
evidência incómoda) produz vantagens falsas.

**Decisão.**
- As regras de elegibilidade, liquidação e estados são fixas e estão no código; mudam só por PR, com teste.
- O relatório é reconstruído de raiz a cada execução, com o relógio dessa execução: só conta o que se sabia nesse instante.
- **Falhar fechado**: dado em falta, ambíguo ou corrompido nunca vira resultado, certificação ou aviso. Exemplos: um
  `hypotheses.json` corrompido pára o job (`RegistryError`) em vez de recomeçar vazio; um estado de avisos incoerente
  bloqueia o canal em vez de arriscar repetir avisos.
- Registos (mensagens, intenções de aviso, registo prospetivo, hipóteses) só acrescentam.

**Rejeitado.** Afinar regras ou limiares olhando para os resultados; "recuperar" dados em falta com suposições.

**Consequências.** Avarias param o sistema de forma visível em vez de o corromper em silêncio; por isso há
[`runbooks.md`](../runbooks.md). Alterar uma regra exige justificar a mudança de resultados (testes de referência,
p. ex. `tests/test_brain_golden.py`).
