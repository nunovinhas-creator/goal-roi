# Auditoria dos dados

Nada foi estimado nem preenchido. O que não foi observado fica vazio e é contado. Nenhuma competição foi retirada: [COVERAGE.csv](COVERAGE.csv) tem as 686, com o que há e o que falta em cada uma.

## Fontes

| Fonte | Versão | O que dá | Casa |
|---|---|---|---|
| pinnapi, recolha própria | ramo `pinnapi-dados`, `3bcb152d` (28/12, 22:55 UTC) | quatro valores por selecção nos jogos acabados, e resultados | Pinnacle |
| pinnapi, séries | `cross-market-dados`, `c1702aab` (08 a 22/12); 22 a 28/12 recuperadas de 91 versões antigas de `pinnapi-dados` | a odd de 20 em 20 min, com hora | Pinnacle |
| OddsPapi | ramo `pinnacle-dados`, `2706ecb4` | primeiro preço, 6 h, 2 h e último, sem hora | Pinnacle e 1xBet |
| football-data.co.uk | espelho `maparan1903-bit/futbol-veri-deposu`, `27fc089d` | odd de sexta ou terça e de fecho, 18 ligas, oito épocas | média e máxima do mercado, Bet365, Pinnacle até Janeiro de 2026, e outras dez casas em parte das épocas |

As séries de 22 a 28/12 não estavam guardadas em lado nenhum: a produção só mantém as dos jogos em aberto. Bateram certo com os valores publicados em 197 482 de 197 549 casos.

Na fonte europeia, segundo as notas dela, as odds são recolhidas à sexta à tarde para os jogos do fim-de-semana e à terça à tarde para os do meio da semana. É a mesma tarde, não o mesmo minuto. Conta quando se comparam casas.

## Amostra

<!-- tabela:amostra -->
| Recolha | Jogos | Com resultado usado | De | A |
|---|--:|--:|---|---|
| nas duas recolhas | 1 317 | 945 | 2026-12-08 | 2026-12-17 |
| só na recolha própria (pinnapi) | 3 846 | 2 540 | 2026-12-08 | 2026-12-28 |
| só na OddsPapi | 4 174 | 1 731 | 2026-11-07 | 2026-12-16 |
| **total** | 9 337 | 5 216 | 2026-11-07 | 2026-12-28 |
<!-- fim -->

686 competições de 157 países, só 299 jogos de ligas principais, 1 318 de escalões jovens ou equipas B e 688 femininos. É uma amostra de ligas pequenas: as conclusões valem para elas.

<!-- tabela:fontes_resultado -->
| Fonte do resultado | Jogos |
|---|--:|
| sportscore | 2 851 |
| bsd | 1 779 |
| espn | 364 |
| oddspapi | 146 |
| highlightly | 63 |
| ? | 13 |
<!-- fim -->

Os 921 jogos com resultado nas duas recolhas coincidem todos. A diferença de golos segue a vantagem que as odds davam com um declive de 0,97 (± 0,05), em todos os escalões e fontes: não há sinal de resultados trocados.

## Mercados e instantes

<!-- tabela:mercados -->
| Casa | Recolha | Mercado | Jogos | Selecções | Linhas | Com odd às 6 h (confirmadas) | Com odd às 2 h (confirmadas) | Com fecho limpo | Com hora da observação | Liquidadas |
|---|---|---|--:|--:|--:|--:|--:|--:|--:|--:|
| Pinnacle | pinnapi | total de golos | 5 163 | 80 664 | 21 | 60 256 (53 800) | 76 936 (67 696) | 80 664 | 80 664 | 54 496 |
| Pinnacle | pinnapi | handicap asiático | 5 072 | 77 428 | 17 | 58 568 (53 554) | 73 584 (66 358) | 77 428 | 77 428 | 53 740 |
| Pinnacle | pinnapi | golos da casa | 5 032 | 13 688 | 4 | 10 496 (9 824) | 12 846 (11 856) | 13 688 | 13 688 | 9 736 |
| Pinnacle | pinnapi | golos do visitante | 5 030 | 13 218 | 4 | 10 122 (9 610) | 12 490 (11 636) | 13 218 | 13 218 | 9 356 |
| Pinnacle | pinnapi | 1X2 | 4 138 | 12 414 | — | 11 664 (11 664) | 12 207 (12 207) | 12 414 | 12 414 | 8 922 |
| Pinnacle | oddspapi | total de golos | 5 491 | 97 176 | 21 | 97 176 (68 810) | 97 176 (83 610) | 0 | 0 | 49 094 |
| Pinnacle | oddspapi | golos da casa | 5 430 | 18 642 | 4 | 18 642 (11 982) | 18 642 (14 040) | 0 | 0 | 10 398 |
| Pinnacle | oddspapi | handicap asiático | 5 430 | 90 872 | 17 | 90 872 (65 538) | 90 872 (78 832) | 0 | 0 | 46 098 |
| Pinnacle | oddspapi | golos do visitante | 5 417 | 17 642 | 4 | 17 642 (11 266) | 17 642 (13 092) | 0 | 0 | 9 612 |
| Pinnacle | oddspapi | 1X2 | 4 803 | 14 409 | — | 14 409 (12 726) | 14 409 (13 767) | 0 | 0 | 7 293 |
| 1xBet | oddspapi | total de golos | 5 059 | 179 334 | 21 | 179 334 (108 156) | 179 334 (134 800) | 0 | 0 | 94 085 |
| 1xBet | oddspapi | 1X2 | 5 059 | 15 177 | — | 15 177 (10 791) | 15 177 (12 912) | 0 | 0 | 7 815 |
| 1xBet | oddspapi | handicap asiático | 5 050 | 119 086 | 15 | 119 086 (74 598) | 119 086 (91 568) | 0 | 0 | 62 950 |
| 1xBet | oddspapi | golos do visitante | 5 047 | 92 491 | 13 | 92 491 (45 160) | 92 491 (55 181) | 0 | 0 | 49 311 |
| 1xBet | oddspapi | golos da casa | 5 045 | 100 362 | 13 | 100 362 (48 266) | 100 362 (59 250) | 0 | 0 | 54 393 |
<!-- fim -->

«Confirmadas» são as que provam que existiam a essa hora (pontos 3 e 4, abaixo). As outras não entram em nenhuma conta.

Não existem, e por isso não foram estudados:

- odds ao vivo em série. O arquivo tem 3 257 sinais ao vivo, um preço cada, 301 liquidados;
- ambas marcam e dupla hipótese da Pinnacle ou da 1xBet. O espelho europeu tem fotografias de uma casa turca com margens perto de 17 %, em 285 jogos: não serve para a hipótese 4;
- a abertura verdadeira. O primeiro valor é o de 24 h antes, ou o primeiro visto;
- segunda época no Goal-ROI. As diferenças entre épocas só se vêem na Europa;
- a odd de outra casa à mesma hora, com hora certa. A 1xBet só chega depois do jogo, pela OddsPapi.

As quinze competições com mais jogos e a cobertura em cada hora:

<!-- tabela:ligas -->
| Competição | Jogos | Com resultado | 1X2 às 2 h | Handicap às 2 h | Total às 2 h | Total no fecho | 1xBet |
|---|--:|--:|--:|--:|--:|--:|--:|
| Spain - Tercera Division | 187 | 138 | 182 | 181 | 181 | 157 | 33 |
| Spain - Tercera División RFEF | 182 | 114 | 176 | 173 | 172 | 90 | 101 |
| Italy - Serie D | 169 | 128 | 164 | 165 | 164 | 123 | 66 |
| Spain - Segunda Federacion | 140 | 82 | 135 | 135 | 134 | 88 | 58 |
| Spain - U19 League | 97 | 17 | 84 | 88 | 95 | 74 | 51 |
| Israel - Liga Alef | 88 | 69 | 82 | 87 | 88 | 66 | 51 |
| England - National League | 73 | 71 | 72 | 72 | 72 | 46 | 39 |
| England - National League North | 73 | 48 | 71 | 71 | 71 | 48 | 35 |
| England - National League South | 73 | 47 | 72 | 72 | 72 | 50 | 33 |
| England - Championship | 70 | 70 | 70 | 70 | 70 | 48 | 41 |
| Spain - Primera Federacion | 68 | 49 | 67 | 67 | 67 | 41 | 35 |
| 2. Division A | 64 | 30 | 64 | 64 | 64 | 30 | 41 |
| England - League 1 | 64 | 64 | 64 | 64 | 64 | 40 | 31 |
| Saudi Arabia - Division 2 | 63 | 39 | 63 | 63 | 63 | 44 | 33 |
| Algeria - Ligue 2 | 61 | 48 | 59 | 59 | 60 | 41 | 29 |
<!-- fim -->

## Pressupostos que dão erro

**1. O nome das equipas chega para saber que dois registos são o mesmo jogo.** Não chega. As duas recolhas têm 1 317 jogos em comum; 306 têm nomes que nenhuma regra ligava (`KuPS` e `Kuopion Palloseura`). Encontraram-se pelas odds: as duas lêem a mesma casa, e o mesmo jogo tem os mesmos números. Antes desta correcção contavam duas vezes. Foi o ataque dos repetidos que os apanhou; tudo voltou a correr depois.

**2. Um resultado em falta falta por acaso.** Nas taças não. A liquidação só aceita jogos acabados aos 90 minutos, e bem, mas isso esconde os empates que foram a prolongamento ou a penáltis:

<!-- tabela:tacas -->
| Tipo | Jogos com resultado | Empates previstos pela odd | Empates vistos | z |
|---|--:|--:|--:|--:|
| jogos de taça | 369 | 73,8 | 58 | −2,1 |
| campeonatos | 4 464 | 1083,0 | 1132 | +1,7 |
<!-- fim -->

Os 408 resultados de taça ficaram de fora dos estudos do resultado. Os jogos continuam nos estudos do movimento.

**3. O último valor da OddsPapi é o fecho.** Traz minutos de jogo: é tirado à hora real do início, que em 49 % dos jogos comuns se afasta mais de meio minuto da marcada. O empate aparece 0,4 a 1,25 pp acima do fecho verdadeiro. Nunca foi usado. Só a recolha própria dá fecho.

**4. Uma odd registada às 6 h existia às 6 h.** Na OddsPapi, quando não há preço a essa hora, o campo leva o primeiro que apareceu depois. Só conta uma odd que seja diferente de uma anterior. Passam a prova 76 a 88 % das famílias às 6 h e 89 a 96 % às 2 h.

**5. Uma linha publicada está aberta.** Uma linha retirada fica com a última odd. Só conta a que mudou na última fotografia em que a família mexeu. A regra apanha 94,8 % das retiradas e perde 3,8 % das boas.

**6. Uma odd que desce é uma probabilidade que sobe.** A margem também mexe. Nos totais passa de cerca de 5,9 % às 6 h para 6,1 % às 2 h e 5,5 % no início. Por isso os movimentos medem-se em probabilidade justa, e as odds em bruto são outra variável.

**7. A Pinnacle do football-data é a do momento.** Até 2024/25, sim. Em 2025/26 está em parte parada: 5,4 % dos jogos têm a mesma odd à sexta e no fecho, quando antes eram 0,0 a 0,3 %, e no fecho fica a 0,92 pp da média das casas, quando antes ficava a 0,46 a 0,55. Os estudos europeus usam a média das casas como preço justo e a Bet365 como odd; a Pinnacle só entra nas variáveis que a comparam com a média e em «comparar casas», onde essa época é posta de lado no juízo final.

Três jogos de sub-19 tinham o resultado do jogo sénior do mesmo dia; ficaram sem resultado. Nove registos repetidos saíram ([lista](EXCLUDED.csv)).

## O que isto implica na produção

Não alterei nada. São três coisas a decidir à parte:

- **Alerta «Menos de 2,5 a cair».** A página mostra o que se sabia antes do teste: 43 jogos, +41 % de ROI. Esse registo largava o padrão quando o rendimento descia. A regra exacta, aplicada a todos os jogos da recolha própria, dá valores mais baixos: ver [BACKTEST_REPORT.md](BACKTEST_REPORT.md).
- **Separador Backtest.** Exige que a competição tenha o mesmo nome nas duas fontes, e quase nunca tem. Dos 1 024 jogos comuns liquidados, 892 aparecem duas vezes com a fonte «As duas», que é a que vem escolhida. Com os parâmetros de origem são pelo menos 980 apostas repetidas em 11 302.
- **Taças.** Qualquer taxa de acerto que misture taças tem empates a menos, o que favorece Mais golos e vitórias.
