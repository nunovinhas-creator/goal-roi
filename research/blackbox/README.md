# Black Box

Procura sistemática de padrões nos movimentos das odds de futebol e tentativa de os destruir. Começar por [TOP_DISCOVERIES.md](TOP_DISCOVERIES.md).

| Ficheiro | O que tem |
|---|---|
| [TOP_DISCOVERIES.md](TOP_DISCOVERIES.md) | o que se descobriu, a prova e os limites |
| [VALIDATION_REPORT.md](VALIDATION_REPORT.md) | validação estatística completa |
| [BACKTEST_REPORT.md](BACKTEST_REPORT.md) | contas de apostas, incluindo o alerta em vigor |
| [DATA_AUDIT.md](DATA_AUDIT.md) | integridade, cobertura e limites dos dados |
| [FEATURE_DICTIONARY.md](FEATURE_DICTIONARY.md) | cada variável, a definição e a hora a que se conhece |
| [RESEARCH_ARCHITECTURE.md](RESEARCH_ARCHITECTURE.md) | mapa do repositório e como está montado o laboratório |
| `DISCOVERED_PATTERNS.csv`, `REJECTED_PATTERNS.csv` | os padrões que passaram a validação, por ordem; os que falharam, com o motivo |
| `PATTERNS_BY_GROUP.csv` | cada padrão por competição e por época ou semana |
| `HYPOTHESIS_REGISTRY.csv`, `EXPERIMENT_LOG.csv` | hipóteses e experiências, ensaios incluídos |
| `COVERAGE.csv`, `EXCLUDED.csv` | cobertura por competição; registos retirados |

A página está em `docs/blackbox.html`.

## Repetir

Precisa de Python 3.13, cerca de 3 GB de memória e uma hora e meia em dois processadores. Não usa chaves nem gasta quotas.

```bash
pip install -r research/blackbox/requirements.txt
P=/tmp/blackbox; BB=research/blackbox
bash $BB/obter_dados.sh $P                                   # só lê
python3 $BB/dados.py  --fontes $P/fontes --saida $P/base
python3 $BB/europa.py --fonte $P/europa/fvd/data/fd --saida $P/base
python3 $BB/tabela_longa.py --fontes $P/fontes --base $P/base

export OMP_NUM_THREADS=1                                     # duas corridas ao mesmo tempo, uma por processador
python3 $BB/correr.py --base $P/base --saida $P/final M-T6-T0 S-T0 S-T2 M-T2-T0 M-T6-T2 R-T6 R-T0 R-T2 &
python3 $BB/correr.py --base $P/base --saida $P/final M-EU R-EU-PRE R-EU-FECHO & wait

python3 $BB/casas.py --fonte $P/europa/fvd/data/fd --base $P/base --saida $P/final
for m in precos empate hipoteses modelos relacoes perguntas adversario backtest controlos relatorios; do
  python3 $BB/$m.py --base $P/base --saida $P/final
done
python3 -m unittest discover -s $BB/testes
```

`correr.py` salta as experiências já feitas com o mesmo código, configuração e dados: um lote interrompido retoma-se com o mesmo comando.

Os ramos de dados são reescritos a cada recolha. O guião pede as versões exactas usadas aqui; quando o GitHub as apagar, usa as actuais e avisa, e os números deixam de ser estes.

## Regras

- Um padrão novo é uma experiência nova. Mudar um limiar em `config.json` muda o identificador.
- A validação e o teste já foram vistos. Qualquer ideia tirada daqui só se confirma em jogos a partir de 29/12/2026.
- Os dados em bruto não entram no repositório. Fonte e casa de apostas aparecem sempre à parte: pinnapi ou OddsPapi; Pinnacle ou 1xBet.
