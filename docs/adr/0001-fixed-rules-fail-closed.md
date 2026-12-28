# 0001 — Regras fixas, falhar fechado, registos só acrescentam

**Contexto.** O objetivo é saber se alguma tática tem vantagem real. Com milhares de hipóteses e dados que chegam aos
poucos, qualquer liberdade de escolha depois de ver os resultados (mudar regras, reavaliar com dados futuros, apagar
evidência incómoda) produz vantagens falsas.

**Decisão.**
- As regras de elegibilidade, liquidação e estados são fixas e estão no código; mudam só por PR, com teste.
- O relatório é reconstruído de raiz a cada execução, com o relógio dessa execução: só conta o que se sabia nesse instante.
- **Falhar fechado**: dado em falta, ambíguo ou corrompido nunca vira resultado, certificação ou aviso. Exemplos: um
  estado publicado ilegível pára a recolha em vez de recomeçar vazio; um aviso de resultado desconhecido fica «incerto» e não se repete.
- Registos (apostas simuladas, intenções de aviso, hipóteses, fechos) só acrescentam. Os padrões rejeitados do cérebro ficam no registo,
  porque contam para a correcção de comparações múltiplas.

**Rejeitado.** Afinar regras ou limiares olhando para os resultados; "recuperar" dados em falta com suposições.

**Consequências.** Avarias param o sistema de forma visível em vez de o corromper em silêncio; por isso há
[`runbooks.md`](../runbooks.md). Alterar uma regra exige justificar a mudança de resultados (testes de referência).
