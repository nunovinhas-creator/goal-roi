# Black Box: arquitectura

Laboratório à parte da produção. Lê cópias dos ramos de dados, não escreve em nenhum, não corre em nenhum workflow e nada do que está em `scripts/`, `cross_market/` ou `docs/` depende dele. A única peça visível no site é `docs/blackbox.html`, uma página estática.

- O que se descobriu: [TOP_DISCOVERIES.md](TOP_DISCOVERIES.md)
- Como repetir: [README.md](README.md)

## O que já existia

| Peça | Onde | O que faz | O que o laboratório usa |
|---|---|---|---|
| Recolha própria | `scripts/pinnapi_live.py`, `pinnapi-live.yml` | fotografa as odds pré-jogo da Pinnacle de 20 em 20 min; quando o jogo começa, guarda quatro valores por selecção | estado do ramo `pinnapi-dados` e séries recuperadas |
| Histórico OddsPapi | `oddspapi_recolha.py`, `pinnacle_drops.py`, `pinnacle_delta.py` | pede o histórico de jogos acabados, Pinnacle e 1xBet, sem horas por observação | estado do ramo `pinnacle-dados` |
| Mercados e liquidação de apostas | `scripts/markets.py` | chaves `ml`, `ah`, `tot`, `tt`; liquida linhas de quarto | a definição; a conta em vector é própria e um teste confirma que dá o mesmo em todas as chaves e resultados até 6-6 |
| Resultados | `settlement.py`, `results_extra.py`, `results_espn.py`, `results_sportscore.py` | escada de fontes (BSD, ESPN, SportScore, Highlightly, OddsPapi) com correspondência de nomes | os resultados publicados e as funções de nomes |
| Testes em curso | `drops_thinker.py`, `drops_brain.py`, `motor_*.py`, `padrao_foco.py`, `alerta_*.py` | regras fixas com apostas simuladas | nada; só a regra do alerta foi refeita para a pôr à prova |
| Cross-Market Lab | `cross_market/` | seis estratégias congeladas, teste final até 28/02/2027 | as séries de 08 a 22/12 (`cross-market-dados`). As seis estratégias não foram calculadas nos jogos do teste final, desde 24/12; esses jogos entram aqui com outras regras |
| Site | `docs/` | páginas estáticas que lêem os ramos de dados | estilos comuns |
| Arquivo | ramo `arquivo/antes-da-limpeza-2026-12-28` | sinais do bot, ledger, `results_bsd.json`, `results_hl.json` | nada: ver abaixo |

`scangoal/opportunity_results.py`, `scangoal/dropping_odds_alerts.py`, `scangoal/decision_audit_settlements.py`, `data/results_bsd.json`, `data/results_hl.json` e quase todo o `data/ledger/` saíram do `main` a 28/12 (PR #267). Foram lidos no ramo de arquivo:

- os três módulos tratam de sinais de um bot, um por mensagem, com uma só odd. Não têm séries. A ideia que vale a pena guardar é a de `opportunity_results.py`: um resultado só conta a partir da hora em que se soube, e versões diferentes ficam em conflito em vez de se escolher uma;
- o ledger tem 11 681 sinais, 3 257 ao vivo, dos quais só 301 liquidados. Cada um tem a odd do sinal e mais nada. Não chega para reconstruir movimentos.

## As nove perguntas da fase 1

| Pergunta | Resposta |
|---|---|
| 1. Que dados há? | 9 337 jogos únicos de 07/11 a 28/12/2026, 5 216 com resultado usado; 942 603 selecções seguidas em Pinnacle e 1xBet. Mais 49 146 jogos europeus de 2019/20 a 2026/27, de fonte livre |
| 2. O que falta? | odds ao vivo, ambas marcam, dupla hipótese, a abertura verdadeira, uma segunda época, uma segunda casa à mesma hora, resultados de 3 700 jogos de ligas pequenas |
| 3. Que mercados se analisam? | 1X2, handicap asiático, total de golos e golos por equipa, só do jogo inteiro |
| 4. Que instantes há? | abertura (24 h), 6 h, 2 h e última fotografia; na recolha própria, também de 20 em 20 min |
| 5. Dá para reconstruir sequências? | sim, nos 5 163 jogos da recolha própria. Na OddsPapi não: quatro valores sem hora |
| 6. Que jogos têm resultado verificado? | 921 têm-no nas duas recolhas e coincidem todos. Os outros têm uma fonte |
| 7. As fontes reconciliam-se? | sim, com um cuidado: os nomes não chegam. 306 jogos comuns às duas recolhas só se encontram pelas próprias odds |
| 8. O que se reaproveita? | liquidação, nomes de equipas, leitura dos estados em partes |
| 9. Que pressupostos dão erro? | sete, todos com a correcção usada, em [DATA_AUDIT.md](DATA_AUDIT.md) |

## Como está montado

```
ramos de dados + séries recuperadas + Europa
        │  dados.py, europa.py            uma base, um registo por jogo
        ▼
jogos · instantes · painel de 20 em 20 min · linhas · 1xBet
        │  atributos.py, europa_mesa.py, sequencias.py
        ▼
variáveis conhecidas à hora da decisão  +  25 apostas com odd real, probabilidade justa e liquidação
        │  atomos.py                      limiares tirados só do treino
        ▼
motor.py    todas as combinações de 1 a 4 condições × todas as apostas, nos jogos de treino
        │   a mesma pesquisa em mundos sorteados, onde não há nada para encontrar
        ▼
correr.py + validacao.py    candidatos diferentes entre si → validação (FDR 10 %) → teste (Holm 5 %)
        ▼
adversario.py    ataques a cada sobrevivente e classificação
        ▼
casas.py, precos.py, empate.py, backtest.py, modelos.py, hipoteses.py, relacoes.py, controlos.py
        ▼
relatorios.py    ficheiros desta pasta e página
```

| Ficheiro | Faz |
|---|---|
| `config.json` | divisões no tempo, limiares, quotas, semente. É a única coisa que se afina |
| `nucleo.py` | margem, golos esperados, matriz de golos, liquidação em vector, BH, Holm, intervalos por dias |
| `dados.py`, `europa.py` | as duas bases. `tabela_longa.py` escreve a versão com uma linha por selecção, horas e liquidação |
| `atributos.py`, `europa_mesa.py`, `sequencias.py` | variáveis e apostas ([dicionário](FEATURE_DICTIONARY.md)) |
| `atomos.py`, `motor.py`, `validacao.py`, `correr.py` | condições, pesquisa, selecção, experiência completa |
| `casas.py` | uma casa a pagar mais do que o preço justo da Pinnacle: períodos, casas, ataques, repetição no Goal-ROI |
| `precos.py`, `empate.py` | a pesquisa sem tirar o erro médio do preço, os candidatos europeus postos à prova no Goal-ROI, e a pista do empate |
| `modelos.py` | regressão, boosting, regras de árvores, perfis de percurso (k-means), anomalias |
| `hipoteses.py` | H1 a H10 e a regra do alerta em vigor |
| `perguntas.py` | interacções entre pares de condições, as três sequências do pedido, o mesmo movimento por outro caminho, assimetria |
| `relacoes.py` | mercado próprio contra todos, quem mexe primeiro, sincronia, confirmação, assimetria, 1xBet contra Pinnacle, hora do dia |
| `adversario.py`, `controlos.py` | ataques aos padrões; e ao próprio laboratório: vantagens plantadas, fugas de informação, repetidos |
| `backtest.py` | método repetido só com o passado, banca, exclusões, ordenação por acerto |
| `relatorios.py` | registos, tabelas e dados da página |

## O motor

Para uma combinação C e uma aposta, com `r` o resíduo (o que a aposta deu menos o que a odd justa previa) e `v` a sua variância se a odd estiver certa:

`z = Σ r / √Σ v`, nos jogos de treino que cumprem C.

Com as condições numa matriz de zeros e uns, `A'·diag(r)·A` dá todas as somas de pares de uma vez; fixando uma ou duas condições e repetindo, saem as ternas e as quádruplas. Cada combinação exige 80 jogos no treino (160 na Europa). É assim que cabem dezenas de milhões de combinações em minutos, em dois processadores.

O valor de um z máximo só se percebe contra o acaso. Por isso a pesquisa completa repete-se em 20 mundos em que o preço está certo: os resultados são sorteados jogo a jogo da matriz de golos do próprio mercado; nos estudos do movimento, sorteia-se o sentido de cada movimento. Em cinco deles corre também a selecção, a validação e o teste.

## Experiências

Há três tipos de pergunta, e não se misturam:

- **R**, **C** e **S-T0**: o resultado do jogo bate a odd? É a que interessa para ganhar.
- **M** e **S-T2**: a odd vai mexer, e para onde? Pode ter resposta sem dar lucro.
- **CASAS**: há uma casa a pagar mais do que o preço justo? Não é uma pesquisa: é uma regra conhecida, posta à prova.

<!-- tabela:jogos -->
| Experiência | Treino | Validação | Teste | Condições | Variáveis | Apostas | 1 condição | 2 | 3 | 4 | Sem jogos suficientes | Segundos |
|---|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|--:|
| R-T6 | 2 188 | 813 | 1 302 | 179 | 36 | 25 | 4 373 | 112 284 | 458 287 | 1 074 350 | 5 351 981 | 33 |
| R-T2 | 2 493 | 1 010 | 1 566 | 374 | 76 | 25 | 9 174 | 460 070 | 4 079 750 | 20 605 644 | 65 549 287 | 326 |
| R-T0 | 1 485 | 886 | 1 086 | 637 | 133 | 25 | 13 244 | 435 263 | 2 958 772 | 12 598 206 | 55 684 265 | 196 |
| M-T6-T2 | 4 150 | 1 194 | 1 832 | 181 | 36 | 25 | 4 463 | 201 750 | 1 663 590 | 5 844 599 | 21 948 548 | 96 |
| M-T6-T0 | 1 564 | 1 138 | 1 235 | 174 | 39 | 25 | 3 803 | 46 973 | 81 942 | 83 566 | 1 211 766 | 14 |
| M-T2-T0 | 1 939 | 1 361 | 1 662 | 330 | 75 | 25 | 7 578 | 174 894 | 718 441 | 1 708 958 | 9 331 554 | 67 |
| S-T0 | 1 485 | 886 | 1 086 | 151 | 127 | 25 | 3 354 | 46 136 | 229 238 | 687 865 | 2 595 257 | 16 |
| S-T2 | 1 939 | 1 361 | 1 662 | 94 | 70 | 25 | 2 188 | 20 052 | 51 459 | 91 559 | 508 267 | 11 |
| R-EU-PRE | 26 274 | 13 289 | 9 336 | 117 | 35 | 11 | 1 287 | 58 558 | 671 827 | 2 103 950 | 8 265 281 | 181 |
| R-EU-FECHO | 26 332 | 13 292 | 9 467 | 201 | 50 | 11 | 2 211 | 181 969 | 4 106 507 | 30 531 049 | 76 790 534 | 1053 |
| M-EU | 26 274 | 13 289 | 9 335 | 117 | 35 | 11 | 1 287 | 58 558 | 671 819 | 2 103 924 | 8 265 315 | 185 |
| C-EU-PRE | 26 274 | 13 289 | 9 336 | 117 | 35 | 11 | 1 287 | 58 558 | 671 827 | 0 | 1 122 675 | 101 |
| C-EU-FECHO | 26 332 | 13 292 | 9 467 | 201 | 50 | 11 | 2 211 | 181 969 | 4 106 507 | 0 | 6 099 110 | 290 |
<!-- fim -->

Divisão no tempo, sem sobreposição e com purga (um jogo só entra na validação ou no teste se a decisão for posterior ao fim dos jogos do período anterior):

| | Treino | Validação | Teste |
|---|---|---|---|
| Goal-ROI, as duas recolhas | até 12/12 | 13 a 18/12 | 19 a 28/12 |
| Goal-ROI, só a recolha própria | até 14/12 | 15 a 19/12 | 20 a 28/12 |
| Europa | 2019/20 a 2022/23 | 2023/24 e 2024/25 | 2025/26 e 2026/27 |

O identificador de cada experiência é um resumo da configuração, do código e dos dados de que depende. Se algum mudar, o identificador muda, e `correr.py` salta as que já estão feitas. `EXPERIMENT_LOG.csv` inclui os ensaios.

## Porque é assim

- **Fora da produção.** A produção não tem dependências e corre de 20 em 20 minutos. O laboratório precisa de seis bibliotecas e de mais de uma hora de cálculo.
- **Resíduo e não ROI.** O ROI mistura a margem, que se conhece, com a vantagem, que se procura, e varia muito mais. O ROI é medido depois, à odd real.
- **Movimento como segunda pergunta.** Prever o movimento exige muito menos jogos do que prever o resultado. Serve para ver se há estrutura; só dá dinheiro se passar a margem.
- **Europa.** O Goal-ROI tem uma época e mês e meio de jogos. A repetição noutra base é a única prova independente possível hoje.
