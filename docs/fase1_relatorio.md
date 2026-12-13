# Fase 1 — veredito estatístico: relatório

Data do cálculo: 13/12/2026. Ramo `claude/fase1-veredito`, montado sobre `claude/fase0-ledger`, porque o #199 ainda não está integrado; este PR inclui os commits da Fase 0. A fonte única é `data/ledger/picks_ledger.csv`. O dashboard existente não muda: só ganha o separador **Veredito** (`docs/veredito.html` + `docs/veredito.json`).

**Resultado:** nenhuma estratégia aprovada nem promissora. Uma rejeitada (BETFAIR); todas as outras em observação.

## Parte 0 — pré-requisitos

### a) Aliases de equipas (`data/ledger/team_aliases.csv`)

Há **177 aliases** novos, todos para rever. A evidência de cada um (jogo da fonte, jogo Pinnacle, horas) está em `team_aliases_evidencia.csv`.

Um alias só é proposto quando se verifica tudo isto:

- o pick não teve correspondência exata;
- na mesma data há **um único** jogo Pinnacle que começa a ≤ 5 min do pick;
- uma das equipas é igual depois de normalizar, na mesma posição (casa com casa, fora com fora);
- os marcadores (B, II, U19, Women, Reserves…) são iguais dos dois lados.

A correspondência continua exata: o alias só troca o nome antes da comparação, e não há fuzzy matching em lado nenhum. Um conflito ficou de fora: Mainz → FSV Mainz / Mainz 05.

**Rever primeiro** (sem nenhuma palavra em comum):

- Bursa Nilufer FK → Gemlik Sumerbey Fsk
- Future SC → Modern Sport FC
- Steaua Bucharest → Fotbal Club FCSB
- Kocaeli Birlik Spor → Kocaelispor
- Los Millionarios → Millonarios FC
- Sheff Wed → Sheffield Wednesday
- Hearts → Heart of Midlothian FC
- Laval → Stade Lavallois MFC
- Rennes → Stade Rennais FC
- Ferencvaros → Ferencvarosi Budapest
- Aalesund → Aalesunds FK
- FC København → FC Copenhagen
- Stade Brestois → Brest

**Cobertura de CLV** (picks pré-jogo desde 25/11 com odd):

| Família | Picks | Correspondência antes → depois | CLV antes → depois |
|---|---|---|---|
| ScanGoal | 1 696 | 206 → 662 | 129 → **413** (7,6 % → 24,4 %) |
| Quedas P1–P5 | 436 | 32 → 88 | 31 → 87 |
| Overs favorito | 26 | 9 → 12 | 8 → 11 |

O ledger foi regenerado e a reconciliação continua com 0 falhas.

### b) Auditoria dos resultados do bot

- **Amostra:** 200 picks com marca ✅/❌ e sem resultado independente, num mercado que o marcador final liquida. Estratificada por tipo (50 por tipo), com semente 20261213. Os 4 tipos com picks elegíveis foram OPEN_GAME, POLYMARKET, STAKE_LOAD e TOTALS_FORM.
- **Consulta:** feita na GitHub Actions (`fase1-auditoria.yml`, só leitura), porque as chaves só existem lá. As regras de identidade são as da recolha: as duas equipas, a hora, a competição e um candidato único.
  - BSD: 30 pedidos, 19 jogos encontrados.
  - Highlightly: **erro 429**, quota do dia esgotada.

| Tipo | Amostra | Comparáveis | Divergências | Taxa | Limite sup. 95 % |
|---|---|---|---|---|---|
| OPEN_GAME | 50 | 0 | — | — | — |
| POLYMARKET | 50 | 13 | 0 | 0 % | 20,6 % |
| STAKE_LOAD | 50 | 16 | 0 | 0 % | 17,1 % |
| TOTALS_FORM | 50 | 0 | — | — | — |
| **Total** | 200 | 29 | 0 | 0 % | 9,8 % |

**Inconclusiva.** A divergência observada não passa os 2 %, por isso a Parte A avançou. Mas com 29 comparáveis não se consegue mostrar que fica abaixo de 2 %, e OPEN_GAME e TOTALS_FORM não têm nenhum jogo nas ligas da BSD.

Consequência: **nenhum estado usa resultados do bot**, só os independentes. A auditoria pode correr outra vez quando a quota da Highlightly renovar (workflow à mão, ou nova alteração à amostra).

## Parte A — regras R contra o controlo B0

**O CLV não serve como métrica principal destas regras.** A odd tomada é o próprio fecho, porque as regras são avaliadas no fecho. O "CLV" é então fecho ÷ fecho justo − 1: mede só a margem (cerca de −5 % em todas) e diz nada sobre vantagem. Por isso fica marcado como não aplicável e não entra em nenhum estado. Para haver CLV verdadeiro, as regras teriam de decidir com dados até um momento anterior (por exemplo −2 h) e tomar essa odd. Isso muda a definição das regras, por isso não o fiz.

Fica a métrica secundária, ROI (bootstrap por jogo, B = 10 000):

| Regra | n | ROI e IC 95 % | Diferença vs B0 e IC 95 % | Jogos |
|---|---|---|---|---|
| R1 | 370 | −0,7 % [−10,2; +9,0] | +1,6 % [−9,4; +12,7] | 522 |
| R2 | 81 | +4,6 % [−12,9; +22,3] | +6,9 % [−12,7; +26,2] | 335 |
| R3 | 134 | −6,0 % [−22,5; +10,6] | −3,7 % [−21,9; +14,8] | 370 |
| RC | 374 | −0,5 % [−10,2; +9,0] | +1,8 % [−9,1; +12,7] | 523 |
| B0 | 276 | −2,3 % [−13,0; +8,3] | — | — |

PBO das 5 regras (16 dias, de 26/11 a 11/12, S = 8): **0,86**.

## Parte B — sinais ScanGoal e estratégias eliminadas

O ROI usa só resultados independentes. O CLV aparece à parte, com a cobertura em relação a todos os picks da estratégia (os ao vivo nunca têm CLV).

| Estratégia | Dias | n | ROI e IC 95 % | n CLV | Cobertura | CLV e IC 95 % |
|---|---|---|---|---|---|---|
| BETFAIR | 33 | 327 | −8,7 % [−19,7; +2,4] | 173 | 24 % | −1,94 % [−2,7; −1,2] |
| STAKE_LOAD | 33 | 343 | +0,2 % [−11,7; +12,0] | 171 | 8 % | −2,38 % [−5,5; +0,9] |
| POLYMARKET | 32 | 134 | −4,0 % [−17,9; +10,2] | 56 | 5 % | −0,47 % [−2,1; +1,1] |
| OPEN_GAME | 33 | 153 | −3,1 % [−14,6; +8,0] | 0 | 0 % (ao vivo) | — |
| TOTALS_FORM | 33 | 35 | −14,4 % [−41,2; +11,7] | 0 | 0 % (ao vivo) | — |
| WEAKENED_LINEUP | 9 | 0 | — | 0 | — | — |
| OPEN_GAME_NO_ODDS, TOTALS_FORM_NO_ODDS, GOAL_BREWING | — | sem odd | ROI não calculável | — | — | — |
| QUEDAS_P1P5 (eliminada) | 12 | 131 | −10,6 % [−26,0; +5,2] | 87 | 20 % | −4,52 % [−6,6; −2,4] |
| OVERS_FAVORITO (eliminada) | 7 | 22 | −35,9 % [−68,3; −2,6] | 11 | 42 % | −10,4 % (sem IC) |

**PBO** da matriz dias × estratégias (as 6 com ROI + Quedas + Overs; os 3 tipos sem odd não têm retorno):

- 32 dias, de 12/11 a 13/12. Os 33 dias foram cortados no mais antigo para ficarem divisíveis por S = 8.
- Retorno diário = lucro ÷ stake dos picks liquidados do dia (data do sinal). Dia sem apostas = 0.
- Métrica: Sharpe diário. **PBO = 0,90**: escolher a melhor estratégia dentro da amostra quase sempre dá abaixo da mediana fora dela.

**Deflated Sharpe** (probabilidade de o Sharpe superar o máximo esperado por acaso):

- Com N = 24 (estratégias distintas do ledger): todas ficam abaixo de 0,28. A melhor é R2, com 0,28; no ScanGoal, BETFAIR fica em 0,05.
- Com N = 24 247 (somando 23 478 hipóteses do cérebro ScanGoal e as 745 da análise P1–P5): todas abaixo de 0,04.
- Os valores estão em `veredito.json`. Ficaram de fora as 22 133 combinações testadas pelo cérebro dos drops, que só baixariam mais o DSR.

**MinTRL** (alvo 0, 95 %): infinito em todas as estratégias com Sharpe por pick ≤ 0, ou seja, em quase todas. Exceções: R2, com 867 picks para o ROI (tem 81), e STAKE_LOAD, com cerca de 1,06 milhões. Nenhuma tem CLV médio positivo, por isso o MinTRL do CLV é infinito em todas.

## Parte C — estados (separador Veredito)

| Estado | Estratégias |
|---|---|
| Aprovada | nenhuma |
| Promissora | nenhuma |
| Rejeitada | **BETFAIR**: o IC do CLV (pré-jogo, 173 picks) fica todo abaixo de 0 |
| Em observação | todas as outras |

Nota sobre "Em observação":

- Inclui o cérebro (CLV −5,5 % [−5,8; −5,2]), o pensador (−5,8 % [−6,2; −5,5]) e a Condição A (−5,8 % [−6,8; −4,7]), por terem menos de 14 dias. Têm o CLV claramente negativo e seriam **rejeitados** pelo critério do CLV assim que chegarem aos 14 dias.
- Também inclui Overs favorito (IC do ROI abaixo de 0) e Quedas P1–P5 (IC do CLV abaixo de 0), porque têm menos de 14 dias de histórico.

Ordem das regras: menos de 14 dias / família em observação → Rejeitada → Aprovada → Promissora → Em observação. Sem IC (menos de 20 jogos) não há conclusão em nenhum sentido. A página mostra sempre n, IC, cobertura do CLV e data do cálculo.

## Decisões de método que tomei (para validar)

1. **PBO e DSR com implementação própria**, a partir dos artigos (CSCV de Bailey, Borwein, López de Prado e Zhu, 2014; DSR e MinTRL de Bailey e López de Prado). O pypbo não está no PyPI e tem licença AGPL, que obrigaria o repositório inteiro. Conferi contra o pypbo do GitHub em matrizes aleatórias: o PBO, o MinTRL e o DSR dão exatamente os mesmos valores. Só Python padrão, sem numpy, para correr igual na CI.
2. **CLV excluído quando não mede nada:** odd tomada = fecho (regras R/B0) e odd tomada já justa (cérebro em dupla hipótese / ambas marcam).
3. **IC só com ≥ 20 jogos.**
4. **Uma segunda matriz PBO para as regras R + B0**, porque a regra "Promissora" exige PBO.
5. **MinTRL em picks**, sobre a série por pick: CLV para "Aprovada", lucro como informação.
6. **N do DSR:** principal = estratégias do ledger (24); a sensibilidade com as hipóteses dos geradores (24 247) também é mostrada.

## Testes

`tests/test_veredito.py` (15 testes):

- bootstrap por jogo num caso conhecido (IC ≈ ±0,40, contra ±0,20 por pick);
- sem IC com poucos jogos;
- diferença com os mesmos jogos;
- PBO 0 e 1 em casos construídos;
- corte de T;
- MinTRL e DSR;
- regras de estado, incluindo "sem dados nunca positivo".

`tests/test_ledger.py`: +2 testes de aliases (exatidão por fonte, âncora obrigatória).
