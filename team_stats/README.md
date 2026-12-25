# Team Stats × Pinnacle

Módulo de investigação, separado do resto do goal-roi. Pergunta: as estatísticas das equipas dizem alguma coisa que o preço da
Pinnacle ainda não diz? Não avisa, não aposta, não tem chaves e não altera nenhum workflow.

**Rentabilidade não demonstrada.**

| Portão | Pergunta | Veredicto (25/12/2026) |
|---|---|---|
| P1 | Golos e remates acrescentam algo à Pinnacle? | **FALHA** em mais/menos 2,5 e em 1X2 |
| P2 | O xG acrescenta algo aos remates? | PASSA pelo critério escrito, só no 1X2; não se aguenta com preços limpos (`resultados/diagnostico_p2.json`) |
| P3 e P4 | Recolha BSD e jogos futuros | não iniciados |

| Ficheiro | O que faz |
|---|---|
| `provider.py` | lê os CSV do Football-Data e calcula o corte temporal de cada jogo |
| `features.py` | golos efectivos, forma recente, estatísticas descritivas e a previsão de um jogo |
| `model.py` | força das equipas (Poisson penalizado) e matriz de resultados (Dixon-Coles) |
| `probabilidades.py` | da matriz para os mercados, com as chaves e a liquidação de `scripts/markets.py` |
| `compare.py` | probabilidade sem margem, combinação com a Pinnacle, EDGE, EV e odd mínima |
| `backtest.py` | walk-forward, medidas e veredicto (única peça com numpy) |
| `protocol.json` | regras congeladas; se mudar, nada corre |
| `parametros.json` | parâmetros escolhidos só nas épocas de desenvolvimento |
| `DECISOES.md` | registo das decisões de método |

```
python3 -m team_stats.backtest afinar --dados PASTA     # épocas de desenvolvimento
python3 -m team_stats.backtest p1 --dados PASTA         # teste histórico, uma vez
python3 -m team_stats.backtest p2 --dados PASTA         # xG contra remates, uma vez
python3 -m unittest tests.test_team_stats               # só dados inventados
```

`PASTA` tem `<época>/<divisão>.csv`. Os dados são do Football-Data.co.uk e não entram neste repositório: aqui ficam só o código, as
regras e resultados agregados.
