# Validação

Como se separou o que é real do que é sorte. As conclusões estão em [TOP_DISCOVERIES.md](TOP_DISCOVERIES.md); as contas de apostas, em [BACKTEST_REPORT.md](BACKTEST_REPORT.md).

## O percurso de cada padrão

1. **Pesquisa no treino.** Todas as combinações de 1 a 4 condições, com todas as apostas. Guarda-se o z e não o valor p: com dezenas de milhões de tentativas, um p isolado não prova nada.
2. **Mundos sorteados.** A mesma pesquisa em 20 mundos onde o preço está certo e não há nada para encontrar. Cinco fazem o percurso completo.
3. **Candidatos.** Até 300 por experiência, diferentes entre si: dois da mesma aposta não partilham mais de 60 % dos jogos.
4. **Validação.** Jogos posteriores, com a correcção de Benjamini-Hochberg a 10 % sobre todos os candidatos. Mínimo de 25 jogos.
5. **Teste.** Jogos ainda posteriores, com a correcção de Holm a 5 %.
6. **Ataques.** Os da secção «Tentativas de destruição».

| Classe | Exige |
|---|---|
| REJECTED | não passou a validação, ou mudou de sinal no teste |
| EXPLORATORY | passou a validação; no teste, p acima de 0,05 |
| PROMISING | validação e teste a p < 0,05, mas falhou a correcção de Holm ou algum ataque |
| VALIDATED | validação, teste com Holm e todos os ataques |
| ROBUST | o mesmo, e repetiu-se noutra base independente com p < 0,01 |

## O que saiu

<!-- tabela:experiencias -->
| Experiência | O que mede | Combinações | Maior z | Persistência | Candidatos | Passam a validação | Confirmados no teste |
|---|---|--:|---|---|--:|---|---|
| R-T6 | resultado, decisão 6 h antes | 1 649 294 | 5,1 (acaso 3,9 a 5,0) | −0,04 (acaso −0,19 a +0,17) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| R-T2 | resultado, decisão 2 h antes | 25 154 638 | 5,0 (acaso 4,2 a 5,3) | −0,04 (acaso −0,20 a +0,09) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| R-T0 | resultado, última fotografia, com o percurso completo | 16 005 485 | 3,6 (acaso 3,4 a 4,3) | +0,02 (acaso −0,17 a +0,13) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| M-T6-T2 | movimento da odd das 6 h às 2 h | 7 714 402 | 4,7 (acaso 2,6 a 3,8) | +0,23 (acaso −0,12 a +0,11) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| M-T6-T0 | movimento da odd das 6 h ao início | 216 284 | 3,9 (acaso 3,2 a 4,2) | +0,19 (acaso −0,17 a +0,24) | 288 | 0 (acaso 0,6) | 0 (acaso 0,0) |
| M-T2-T0 | movimento da odd das 2 h ao início | 2 609 871 | 4,6 (acaso 2,8 a 4,3) | +0,46 (acaso −0,12 a +0,18) | 300 | 71 (acaso 0,0) | 27 (acaso 0,0) |
| S-T0 | resultado, última fotografia, pela ordem dos movimentos | 966 593 | 4,1 (acaso 3,3 a 4,5) | −0,11 (acaso −0,32 a +0,33) | 169 | 0 (acaso 1,6) | 0 (acaso 0,0) |
| S-T2 | movimento das 2 h ao início, pela ordem dos movimentos até às 2 h | 165 258 | 4,3 (acaso 2,4 a 3,9) | +0,61 (acaso −0,31 a +0,29) | 234 | 78 (acaso 0,0) | 22 (acaso 0,0) |
| R-EU-PRE | Europa: resultado, odd de sexta ou terça | 2 835 622 | 4,0 (acaso 2,7 a 4,0) | +0,06 (acaso −0,11 a +0,07) | 284 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| R-EU-FECHO | Europa: resultado, odd de fecho, com o movimento até ao fecho | 34 821 736 | 3,0 (acaso 2,7 a 3,5) | +0,08 (acaso −0,08 a +0,10) | 289 | 3 (acaso 0,0) | 0 (acaso 0,0) |
| M-EU | Europa: movimento da odd até ao fecho | 2 835 588 | 25,4 (acaso 2,5 a 4,2) | +0,71 (acaso −0,08 a +0,08) | 300 | 286 (acaso 0,6) | 159 (acaso 0,0) |
| C-EU-PRE | Europa: erro do próprio preço, odd de sexta ou terça | 731 672 | 3,9 (acaso 2,7 a 4,0) | +0,13 (acaso −0,11 a +0,07) | 208 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| C-EU-FECHO | Europa: erro do próprio preço, odd de fecho | 4 290 687 | 5,0 (acaso 4,7 a 5,8) | +0,15 (acaso −0,08 a +0,10) | 218 | 8 (acaso 0,0) | 0 (acaso 0,0) |
<!-- fim -->

As letras: **R** e **C** são estudos do resultado do jogo; **M** e **S**, do movimento da odd (só o S-T0 é de resultado). Nos R europeus tira-se primeiro o erro médio do preço; nos C não, e por isso apanham também o que está mal em todos os jogos com uma dada odd.

**Persistência** é a correlação entre o z de cada condição e par no treino e o z nos jogos seguintes. Se os padrões fossem reais, quem se destacou no treino continuava a destacar-se. É a medida mais segura do conjunto: usa centenas de milhares de combinações de uma vez e não depende de escolher nenhuma.

- No **resultado**, a persistência do Goal-ROI é zero e o maior z do treino é o que o acaso dá. Os melhores padrões do passado não dizem nada sobre os jogos seguintes.
- No **movimento**, é alta nas últimas 2 h (+0,46 e +0,61) e na Europa (+0,71): o laboratório encontra estrutura quando ela existe. A partir das 6 h é fraca (+0,23 e +0,19) e nenhum padrão passa.
- Na **Europa sem correcção** (C) é pequena, mas acima do acaso. Vem sobretudo do empate: ver abaixo.

## Comparar casas

Esta regra não saiu da pesquisa. É conhecida ([Kaunitz, Zhong e Kreiner, 2017](https://arxiv.org/abs/1710.02824)): apostar quando a melhor odd do mercado paga mais do que o preço justo. Aqui o preço justo é o da Pinnacle, recolhido na mesma tarde. O projecto já a tinha medido a 23 e a 25/12, com os mesmos dados; o que há de novo são os períodos separados, os ataques e a repetição no Goal-ROI. Mostram-se todos os limiares calculados, com odds até 15.

<!-- tabela:casas_periodos -->
| Paga acima do justo | Período | Apostas | Odd média | Valor previsto | Valor no fecho da Pinnacle (95 %) | Valor no fecho da média das casas (95 %) | ROI (95 %) | Lucro (u) | Maior queda (u) |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|
| mais de 0 % | treino | 47 267 | 2,50 | +1,5 % | +1,1 % (+1,0 % a +1,2 %) | +0,9 % (+0,8 % a +0,9 %) | +1,1 % (0,0 % a +2,2 %) | +510 | 177 |
| mais de 0 % | validação | 14 231 | 2,57 | +1,4 % | +0,9 % (+0,7 % a +1,0 %) | +0,4 % (+0,3 % a +0,6 %) | +2,6 % (+0,5 % a +4,6 %) | +366 | 111 |
| mais de 0 % | teste | 1 473 | 2,89 | +2,0 % | +0,7 % (+0,2 % a +1,1 %) | −0,8 % (−1,2 % a −0,3 %) | +0,8 % (−6,3 % a +7,6 %) | +11 | 51 |
| mais de 0 % | tudo | 62 971 | 2,52 | +1,5 % | +1,0 % (+1,0 % a +1,1 %) | +0,7 % (+0,7 % a +0,8 %) | +1,4 % (+0,5 % a +2,4 %) | +887 | 177 |
| mais de 2 % | treino | 12 257 | 2,98 | +3,5 % | +2,6 % (+2,5 % a +2,8 %) | +2,2 % (+2,0 % a +2,3 %) | +2,4 % (−0,2 % a +4,9 %) | +292 | 126 |
| mais de 2 % | validação | 2 986 | 3,37 | +3,7 % | +2,0 % (+1,6 % a +2,3 %) | +1,1 % (+0,8 % a +1,5 %) | +3,7 % (−2,0 % a +9,2 %) | +109 | 41 |
| mais de 2 % | teste | 476 | 3,55 | +4,5 % | +1,9 % (+0,7 % a +3,0 %) | −0,8 % (−1,8 % a +0,3 %) | −3,5 % (−16,3 % a +8,1 %) | −17 | 35 |
| mais de 2 % | tudo | 15 719 | 3,07 | +3,6 % | +2,5 % (+2,3 % a +2,6 %) | +1,9 % (+1,7 % a +2,0 %) | +2,4 % (+0,2 % a +4,7 %) | +384 | 126 |
| mais de 3 % | treino | 6 100 | 3,38 | +4,7 % | +3,3 % (+3,1 % a +3,6 %) | +2,7 % (+2,4 % a +2,9 %) | +2,2 % (−1,9 % a +6,1 %) | +134 | 77 |
| mais de 3 % | validação | 1 477 | 3,86 | +5,0 % | +2,4 % (+1,9 % a +2,9 %) | +1,3 % (+0,7 % a +1,8 %) | +5,8 % (−2,8 % a +15,4 %) | +85 | 39 |
| mais de 3 % | teste | 291 | 3,85 | +5,7 % | +2,5 % (+0,9 % a +4,0 %) | −0,8 % (−2,3 % a +0,8 %) | −9,1 % (−25,2 % a +5,5 %) | −26 | 31 |
| mais de 3 % | tudo | 7 868 | 3,48 | +4,8 % | +3,1 % (+2,9 % a +3,4 %) | +2,3 % (+2,1 % a +2,5 %) | +2,4 % (−1,1 % a +5,9 %) | +193 | 77 |
| mais de 5 % | treino | 1 676 | 4,31 | +7,0 % | +4,1 % (+3,5 % a +4,7 %) | +3,1 % (+2,6 % a +3,7 %) | +0,6 % (−7,5 % a +8,9 %) | +11 | 91 |
| mais de 5 % | validação | 488 | 4,78 | +7,6 % | +3,0 % (+1,9 % a +4,1 %) | +1,6 % (+0,5 % a +2,7 %) | +8,1 % (−8,7 % a +27,0 %) | +40 | 50 |
| mais de 5 % | teste | 121 | 4,50 | +8,5 % | +4,8 % (+2,3 % a +7,3 %) | −0,8 % (−3,4 % a +2,0 %) | −27,1 % (−55,9 % a −0,1 %) | −33 | 34 |
| mais de 5 % | tudo | 2 285 | 4,42 | +7,2 % | +3,9 % (+3,4 % a +4,4 %) | +2,6 % (+2,1 % a +3,1 %) | +0,8 % (−6,5 % a +8,3 %) | +18 | 91 |
<!-- fim -->

Dois juízes, porque a Pinnacle pode errar à sexta e manter o erro até ao fecho. O segundo usa a média das casas. A melhor odd não conta com a bolsa da Betfair: nas épocas em que há as duas, a bolsa aparece muitas vezes acima dela.

Os ataques, só com as épocas depois do treino e o limiar de 2 %:

<!-- tabela:casas_ataques -->
| Ataque | O que sobra |  |
|---|--:|---|
| sem a melhor liga | +1,8 % (+1,5 % a +2,2 %) | resiste |
| sem o melhor dia | +1,9 % (+1,6 % a +2,2 %) | resiste |
| sem o 1 % de maior valor | +1,6 % (+1,3 % a +1,9 %) | resiste |
| odds até 5 | +2,3 % (+1,9 % a +2,6 %) | resiste |
| valor previsto até 5 % (sem preços suspeitos) | +1,7 % (+1,3 % a +2,0 %) | resiste |
| margem tirada por proporção | +2,7 % (+2,3 % a +3,0 %) | resiste |
| margem tirada por Shin | +2,1 % (+1,7 % a +2,4 %) | resiste |
| preço 1 % pior do que o publicado | +0,9 % (+0,6 % a +1,3 %) | resiste |
| preço 2 % pior do que o publicado | −0,1 % (−0,4 % a +0,3 %) | **falha** |
| outro juiz: fecho da média das casas | +0,9 % (+0,5 % a +1,2 %) | resiste |
| outro juiz e preço 1 % pior | −0,1 % (−0,5 % a +0,2 %) | **falha** |
| ligas com valor positivo | 17 de 18 | resiste |
| épocas com valor positivo | 7 de 7 | resiste |
| lucro nos resultados, com margem | +2,7 % (−2,3 % a +7,7 %) | **falha** |
<!-- fim -->

- Resiste a quase tudo. Falha com um preço 2 % pior, ou com 1 % pior e o juiz mais exigente.
- O valor desce de época para época, e o número de oportunidades também.
- 2025/26 não serve para julgar a regra. A Pinnacle desta fonte ficou em parte parada, como mostra a tabela abaixo, e uma odd parada inventa oportunidades: é por isso que o segundo juiz as dá como negativas. Só com 2023/24 e 2024/25 o valor é +2,0 % por um juiz e +1,1 % pelo outro.
- A lição é prática: a regra só vale com uma odd da Pinnacle actual e com hora.
- Os resultados confirmam o sentido, sem o provarem depois do treino.

<!-- tabela:casas_epocas -->
| Época | Apostas | Odd média | Valor previsto | Valor no fecho da Pinnacle (95 %) | Valor no fecho da média das casas (95 %) | ROI (95 %) | Lucro (u) | Maior queda (u) |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 2019/20 | 2 872 | 3,02 | +3,6 % | +2,9 % (+2,6 % a +3,3 %) | +2,5 % (+2,1 % a +2,8 %) | −0,4 % (−5,4 % a +4,5 %) | −13 | 126 |
| 2020/21 | 3 472 | 2,80 | +3,4 % | +2,4 % (+2,1 % a +2,7 %) | +2,0 % (+1,8 % a +2,3 %) | +2,9 % (−1,9 % a +7,9 %) | +100 | 69 |
| 2021/22 | 3 666 | 2,96 | +3,5 % | +2,6 % (+2,3 % a +2,9 %) | +2,2 % (+1,9 % a +2,4 %) | +4,9 % (+0,3 % a +9,6 %) | +179 | 39 |
| 2022/23 | 2 247 | 3,24 | +3,6 % | +2,8 % (+2,4 % a +3,2 %) | +2,0 % (+1,6 % a +2,4 %) | +1,1 % (−4,8 % a +7,0 %) | +25 | 62 |
| 2023/24 | 1 646 | 3,34 | +3,6 % | +2,2 % (+1,7 % a +2,6 %) | +1,4 % (+0,9 % a +1,8 %) | +3,9 % (−3,0 % a +11,2 %) | +65 | 39 |
| 2024/25 | 1 340 | 3,40 | +3,9 % | +1,7 % (+1,2 % a +2,3 %) | +0,9 % (+0,3 % a +1,4 %) | +3,3 % (−4,8 % a +11,9 %) | +44 | 41 |
| 2025/26 | 476 | 3,55 | +4,5 % | +1,9 % (+0,7 % a +3,0 %) | −0,8 % (−1,8 % a +0,3 %) | −3,5 % (−16,3 % a +8,1 %) | −17 | 35 |
<!-- fim -->

A Pinnacle desta fonte está actual?

<!-- tabela:casas_frescura -->
| Época | Pinnacle: jogos com a mesma odd à sexta e no fecho | Média das casas: o mesmo | Distância entre as duas à sexta | Distância no fecho |
|---|--:|--:|--:|--:|
| 2019/20 | 0,1 % | 0,1 % | 0,43 pp | 0,47 pp |
| 2020/21 | 0,3 % | 0,3 % | 0,39 pp | 0,46 pp |
| 2021/22 | 0,1 % | 0,1 % | 0,47 pp | 0,55 pp |
| 2022/23 | 0,0 % | 0,0 % | 0,44 pp | 0,53 pp |
| 2023/24 | 0,0 % | 0,0 % | 0,42 pp | 0,53 pp |
| 2024/25 | 0,0 % | 0,0 % | 0,40 pp | 0,49 pp |
| 2025/26 | 5,4 % | 0,0 % | 0,62 pp | 0,92 pp |
<!-- fim -->

O tecto de 15 nas odds não escolhe o resultado:

<!-- tabela:casas_tectos -->
| Odds até | Apostas | Valor no fecho da Pinnacle (95 %) | ROI (95 %) | Depois do treino: apostas | valor (95 %) | ROI (95 %) |
|---|--:|--:|--:|--:|--:|--:|
| 5 | 14 405 | +2,5 % (+2,4 % a +2,6 %) | +3,2 % (+1,1 % a +5,5 %) | 3 060 | +2,3 % (+1,9 % a +2,6 %) | +5,2 % (+0,5 % a +10,0 %) |
| 10 | 15 464 | +2,5 % (+2,3 % a +2,6 %) | +2,9 % (+0,7 % a +5,1 %) | 3 377 | +2,0 % (+1,7 % a +2,3 %) | +3,1 % (−1,7 % a +7,7 %) |
| 15 | 15 719 | +2,5 % (+2,3 % a +2,6 %) | +2,4 % (+0,2 % a +4,7 %) | 3 462 | +2,0 % (+1,6 % a +2,3 %) | +2,7 % (−2,3 % a +7,7 %) |
| 30 | 15 847 | +2,5 % (+2,4 % a +2,7 %) | +2,6 % (+0,3 % a +5,0 %) | 3 492 | +2,0 % (+1,7 % a +2,4 %) | +1,8 % (−3,1 % a +6,9 %) |
| sem limite | 15 870 | +2,5 % (+2,4 % a +2,7 %) | +2,5 % (+0,2 % a +4,9 %) | 3 500 | +2,1 % (+1,8 % a +2,4 %) | +1,6 % (−3,3 % a +6,7 %) |
<!-- fim -->

A repetição no Goal-ROI usa a 1xBet contra a Pinnacle da recolha própria, que tem hora:

<!-- tabela:casas_goalroi -->
| Hora | A 1xBet paga acima do justo da Pinnacle | Apostas | Jogos com oportunidade | Jogos vistos | Valor previsto | Valor no fecho, mesma linha (95 %) | ROI (95 %) |
|---|---|--:|--:|--:|--:|--:|--:|
| 6 h | abaixo do justo | 23 084 | 860 | 860 | −9,9 % | −9,6 % (−9,8 % a −9,2 %) | −8,7 % (−9,6 % a −7,8 %) |
| 6 h | 0 a 2 % | 254 | 138 | 860 | +0,7 % | −0,3 % (−2,2 % a +1,2 %) | −3,6 % (−20,2 % a +9,4 %) |
| 6 h | 2 a 10 % | 119 | 48 | 860 | +4,1 % | +1,8 % (+0,2 % a +3,6 %) | +21,0 % (−24,0 % a +33,8 %) |
| 6 h | mais de 10 % (preço suspeito) | 37 | 9 | 860 | +23,1 % | +16,8 % (−7,1 % a +37,8 %) | — |
| 6 h | 2 a 10 %, uma por jogo | 48 | 48 | 860 | +4,6 % | +1,1 % (−2,0 % a +3,3 %) | −2,9 % (−34,6 % a +18,6 %) |
| 2 h | abaixo do justo | 31 775 | 1 136 | 1 136 | −10,0 % | −9,7 % (−9,9 % a −9,5 %) | −8,8 % (−9,6 % a −8,0 %) |
| 2 h | 0 a 2 % | 381 | 194 | 1 136 | +0,8 % | −1,1 % (−3,0 % a 0,0 %) | +2,5 % (−8,4 % a +15,1 %) |
| 2 h | 2 a 10 % | 178 | 77 | 1 136 | +4,1 % | +1,5 % (−1,2 % a +4,5 %) | +9,5 % (−32,6 % a +23,4 %) |
| 2 h | mais de 10 % (preço suspeito) | 28 | 10 | 1 136 | +46,4 % | — | — |
| 2 h | 2 a 10 %, uma por jogo | 77 | 77 | 1 136 | +4,1 % | +2,6 % (−0,7 % a +4,7 %) | −3,4 % (−30,8 % a +10,0 %) |
<!-- fim -->

O sentido é o mesmo, com poucas dezenas de jogos. Não chega para p < 0,01, e por isso a classe fica em PROMISING.

## Tentativas de destruição

Cada padrão que passou a validação foi atacado só com jogos que não o escolheram.

<!-- tabela:ataques -->
| Ataque | Falham em C-EU-FECHO | Falham em M-EU | Falham em M-T2-T0 | Falham em R-EU-FECHO | Falham em S-T2 |
|---|--:|--:|--:|--:|--:|
| sem a melhor liga | 1 de 8 | 6 de 286 | 5 de 71 | 0 de 3 | 2 de 78 |
| sem o melhor dia | 0 de 8 | 0 de 286 | 5 de 71 | 0 de 3 | 3 de 78 |
| um dia, um caso | 0 de 8 | 1 de 286 | 8 de 71 | 0 de 3 | 3 de 78 |
| a maioria das ligas no mesmo sentido | 0 de 8 | 0 de 282 | 12 de 58 | 0 de 3 | 9 de 60 |
| épocas ou semanas no mesmo sentido | 1 de 8 | 0 de 286 | 1 de 71 | 0 de 3 | 0 de 78 |
| sem o 1 % de maiores lucros | 4 de 8 | — | — | 2 de 3 | — |
| limiares × 0.8 | 1 de 8 | 75 de 286 | 3 de 71 | 1 de 3 | 2 de 78 |
| limiares × 1.2 | 0 de 8 | 53 de 286 | 0 de 71 | 0 de 3 | 3 de 78 |
| acima dos outros jogos | 0 de 8 | 14 de 286 | 10 de 71 | 0 de 3 | 9 de 78 |
| duas metades do tempo | 1 de 8 | 7 de 286 | 5 de 71 | 1 de 3 | 1 de 78 |
| etiquetas baralhadas | 2 de 8 | 73 de 286 | 17 de 71 | 1 de 3 | 28 de 78 |
| lucro sem a melhor liga e com margem | 7 de 8 | — | — | 3 de 3 | — |
| sem os 5 % maiores | — | 19 de 286 | 14 de 71 | — | 17 de 78 |
| margem tirada na proporção, só linhas que ficaram | — | — | 6 de 71 | — | 4 de 78 |
| margem igual nos dois momentos | — | — | 19 de 71 | — | 20 de 77 |
<!-- fim -->

<!-- tabela:classes -->
| Classe | C-EU-FECHO | C-EU-PRE | CASAS | M-EU | M-T2-T0 | R-EU-FECHO | S-T2 | Total |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| ROBUST | 0 | 0 | 0 | 0 | 0 | 0 | 1 | 1 |
| VALIDATED | 0 | 0 | 0 | 81 | 15 | 0 | 6 | 102 |
| PROMISING | 0 | 0 | 1 | 145 | 43 | 0 | 61 | 250 |
| EXPLORATORY | 6 | 1 | 0 | 51 | 10 | 2 | 10 | 80 |
| REJECTED | 2 | 0 | 0 | 9 | 3 | 1 | 0 | 15 |
<!-- fim -->

«Validado», nos estudos M e S, quer dizer que a odd se mexe mesmo assim. Não quer dizer lucro: o valor à odd da hora é negativo em todos.

**A ordem na lista** é a da classe. Dentro da classe, conta a média dos lugares em oito critérios, quase todos medidos depois do treino: z, tamanho do efeito, número de jogos, número de competições, p no teste, valor à odd da hora, parte dos ataques a que resistiu e semelhança entre treino, validação e teste. O ROI e a maior queda estão nas colunas mas não contam para o lugar: com estas amostras são quase só sorte. O desempenho de cada padrão por competição e por época ou semana está em `PATTERNS_BY_GROUP.csv`.

### Os que falam do resultado

<!-- tabela:padroes_resultado -->
| Classe | Experiência | Quando | Aposta | Treino | Validação | Teste | p corrigido na validação | p no teste | ROI de todos os jogos, Bet365 |
|---|---|---|---|--:|--:|--:|--:|--:|---|
| EXPLORATORY | C-EU-PRE | golos esperados: até 2,4 | empate | +2,1 pp em 7 007 | +1,8 pp em 2 590 | +2,0 pp em 1 375 | 0,46 | 0,05 | +0,6 % (−2,1 % a +3,2 %) |
| EXPLORATORY | C-EU-FECHO | empate na Bet365 acima da média das casas (pp): -0,86 ou menos E Mais de 2,5 na Bet365 acima da média das casas (pp): +0,59 ou mais | Mais de 2,5 | +4,8 pp em 1 282 | +5,8 pp em 553 | +2,0 pp em 524 | 0,09 | 0,18 | +0,6 % (−3,2 % a +4,7 %) |
| EXPLORATORY | C-EU-FECHO | queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho: +4,8 ou mais | Mais de 2,5 | +1,4 pp em 4 404 | +3,0 pp em 2 018 | +1,2 pp em 1 593 | 0,09 | 0,16 | −2,7 % (−4,7 % a −0,7 %) |
| EXPLORATORY | C-EU-FECHO | empate na Bet365 acima da média das casas (pp): -0,86 ou menos E queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho: +4,8 ou mais | Mais de 2,5 | +5,6 pp em 785 | +9,9 pp em 347 | +1,4 pp em 386 | 0,02 | 0,28 | +3,2 % (−1,4 % a +7,8 %) |
| EXPLORATORY | C-EU-FECHO | empate na Pinnacle acima da média das casas (pp): +0,8 ou mais E hora do início (Reino Unido): 16 a 19 | empate | +4,7 pp em 1 099 | +5,0 pp em 606 | +2,7 pp em 191 | 0,09 | 0,20 | +10,3 % (+3,2 % a +17,6 %) |
| EXPLORATORY | R-EU-FECHO | queda da odd: empate, Bet365 (%) da odd pré ao fecho: -6,2 ou menos | Mais de 2,5 | +2,6 pp em 2 909 | +4,3 pp em 1 382 | +1,9 pp em 999 | 0,04 | 0,11 | 0,0 % (−2,3 % a +2,3 %) |
| EXPLORATORY | C-EU-FECHO | queda da odd: empate, Bet365 (%) da odd pré ao fecho: -6,2 ou menos | Mais de 2,5 | +2,5 pp em 2 909 | +4,2 pp em 1 382 | +1,8 pp em 999 | 0,04 | 0,12 | 0,0 % (−2,3 % a +2,3 %) |
| EXPLORATORY | C-EU-FECHO | golos esperados da odd pré ao fecho: parado (até 0,028) E queda da odd: favorito, Bet365 (%) da odd pré ao fecho: +5,2 ou mais E hora do início (Reino Unido): 16 a 19 | Menos de 2,5 | +11,1 pp em 411 | +10,2 pp em 178 | +5,8 pp em 122 | 0,09 | 0,10 | +12,6 % (+6,1 % a +19,1 %) |
| EXPLORATORY | R-EU-FECHO | empate na Bet365 acima da média das casas (pp): -0,86 ou menos E queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho: +4,8 ou mais | Mais de 2,5 | +5,7 pp em 785 | +10,0 pp em 347 | +1,5 pp em 386 | 0,02 | 0,27 | +3,2 % (−1,4 % a +7,8 %) |
| REJECTED | R-EU-FECHO | empate na Bet365 acima da média das casas (pp): -0,86 ou menos E Mais de 2,5 na Bet365 acima da média das casas (pp): +0,59 ou mais E queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho: +4,8 ou mais | Mais de 2,5 | +9,0 pp em 443 | +11,6 pp em 198 | −0,2 pp em 264 | 0,04 | 0,53 | +3,8 % (−2,1 % a +9,7 %) |
| REJECTED | C-EU-FECHO | empate na Bet365 acima da média das casas (pp): -0,86 ou menos E Mais de 2,5 na Bet365 acima da média das casas (pp): +0,59 ou mais E queda da odd: Mais de 2,5, Bet365 (%) da odd pré ao fecho: +4,8 ou mais | Mais de 2,5 | +8,9 pp em 443 | +11,5 pp em 198 | −0,3 pp em 264 | 0,04 | 0,54 | +3,8 % (−2,1 % a +9,7 %) |
| REJECTED | C-EU-FECHO | empate na Pinnacle acima da média das casas (pp): +0,36 ou mais E Mais de 2,5 a mexer mais na Pinnacle do que na média (pp) da odd pré ao fecho: -0,56 ou menos E hora do início (Reino Unido): 16 a 19 | empate | +5,7 pp em 1 015 | +6,1 pp em 393 | −1,5 pp em 145 | 0,09 | 0,66 | +10,4 % (+2,0 % a +18,8 %) |
<!-- fim -->

Passaram a validação e falharam no teste, ou mudaram de sinal. Nenhum chega a prometedor. A última coluna inclui os jogos do treino, que escolheram o padrão: está inflacionada. O do empate vem de fora do percurso: ver mais abaixo.

### Movimento, Goal-ROI: os 25 primeiros

<!-- tabela:padroes_goalroi -->
| N.º | Classe | Quando | A odd que encurta | Jogos depois do treino | Movimento a favor | Valor à odd da hora | Acerto | Previsto pela odd |
|--:|---|---|---|--:|--:|---|--:|--:|
| 1 | ROBUST | vantagem do favorito em golos: acima de 0,99 | Mais golos, linha principal | 875 | +1,13 pp | −4,4 % (−5,1 a −3,7) | 51,2 % | 50,0 % |
| 10 | VALIDATED | sequência: golos desce | Mais golos, linha principal | 801 | +0,78 pp | −4,9 % (−5,7 a −4,3) | 52,3 % | 50,0 % |
| 49 | VALIDATED | vantagem do favorito em golos: acima de 0,99 | Mais de 3.5 | 675 | +1,20 pp | −6,6 % (−7,3 a −5,6) | 44,1 % | 43,4 % |
| 50 | VALIDATED | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E golos esperados da abertura às 2 h: -0,029 ou menos E golos do favorito da abertura às 2 h: -0,048 ou menos E sábado ou domingo | Mais golos, linha principal | 194 | +1,09 pp | −4,1 % (−4,5 a −3,5) | 56,3 % | 49,9 % |
| 52 | VALIDATED | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos | Mais golos, linha principal | 679 | +0,67 pp | −5,0 % (−5,5 a −4,6) | 48,5 % | 49,9 % |
| 55 | VALIDATED | empate (pp) das 6 h às 2 h: +0,41 ou mais E golos esperados das 6 h às 2 h: -0,022 ou menos E mercados que mexeram das 6 h às 2 h: 1 ou mais E golos esperados da abertura às 2 h: -0,029 ou menos | favorito no handicap principal | 208 | +1,30 pp | −3,6 % (−4,7 a −2,4) | 51,7 % | 50,0 % |
| 58 | VALIDATED | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E golos do favorito da abertura às 2 h: -0,048 ou menos E golos do não favorito da abertura às 2 h: +0,037 ou mais | favorito no handicap principal | 227 | +1,77 pp | −3,2 % (−4,6 a −2,0) | 48,2 % | 49,9 % |
| 59 | VALIDATED | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E golos do favorito da abertura às 2 h: -0,048 ou menos E golos do não favorito da abertura às 2 h: +0,037 ou mais E mercados que mexeram da abertura às 2 h: 1 ou mais | favorito no handicap principal | 226 | +1,77 pp | −3,2 % (−4,6 a −2,0) | 48,2 % | 49,9 % |
| 63 | VALIDATED | sequência: favorito no handicap sobe, depois favorito no handicap desce E acontecimentos até à hora da decisão: acima de 4 | Mais de 3.5 | 209 | +1,45 pp | −6,2 % (−7,6 a −4,8) | 44,2 % | 40,9 % |
| 67 | VALIDATED | golos do favorito das 6 h às 2 h: -0,035 ou menos E golos esperados da abertura às 2 h: -0,029 ou menos | favorito no handicap principal | 253 | +1,16 pp | −3,7 % (−4,6 a −2,4) | 51,2 % | 50,1 % |
| 71 | VALIDATED | golos do favorito das 6 h às 2 h: -0,035 ou menos E favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E golos do favorito da abertura às 2 h: -0,048 ou menos E mercados que mexeram da abertura às 2 h: 1 ou mais | favorito no handicap principal | 186 | +1,48 pp | −3,3 % (−4,3 a −2,3) | 50,7 % | 50,0 % |
| 72 | VALIDATED | sequência: favorito no handicap desce | Mais de 3.5 | 576 | +0,98 pp | −7,8 % (−8,7 a −6,8) | 41,3 % | 39,2 % |
| 77 | VALIDATED | golos do favorito da abertura às 2 h: -0,048 ou menos | golos do favorito: Mais, linha principal | 595 | +0,80 pp | −6,2 % (−6,8 a −5,6) | 47,7 % | 46,6 % |
| 81 | VALIDATED | sequência: favorito no handicap sobe E sequência: favorito no handicap sobe, depois favorito no handicap desce E sequência: favorito no handicap desce E acontecimentos até à hora da decisão: acima de 4 | Mais de 3.5 | 209 | +1,45 pp | −6,2 % (−7,6 a −4,8) | 44,2 % | 40,9 % |
| 82 | VALIDATED | mercados que mexeram das 6 h às 2 h: 1 ou mais E favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos | favorito no handicap principal | 279 | +1,10 pp | −3,9 % (−4,9 a −2,9) | 47,7 % | 49,7 % |
| 83 | VALIDATED | sequência: favorito no handicap sobe E sequência: favorito no handicap sobe, depois favorito no handicap desce E acontecimentos até à hora da decisão: acima de 4 | Mais de 3.5 | 209 | +1,45 pp | −6,2 % (−7,6 a −4,8) | 44,2 % | 40,9 % |
| 85 | VALIDATED | mercados que mexeram das 6 h às 2 h: 1 ou mais E favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E mercados que mexeram da abertura às 2 h: 1 ou mais | favorito no handicap principal | 267 | +1,09 pp | −3,8 % (−4,8 a −2,9) | 48,0 % | 49,8 % |
| 92 | VALIDATED | golos do favorito das 6 h às 2 h: -0,035 ou menos E favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E golos do favorito da abertura às 2 h: -0,048 ou menos E mercados que mexeram da abertura às 2 h: 1 ou mais | golos do favorito: Mais, linha principal | 186 | +1,16 pp | −4,9 % (−5,7 a −4,1) | 47,9 % | 47,8 % |
| 94 | VALIDATED | margem dos totais (%): acima de 7,8 E queda da odd de Menos de 2.5 (%) da abertura às 2 h: +1,4 ou mais | golos do favorito: Mais, linha principal | 203 | +1,41 pp | −6,0 % (−6,8 a −5,2) | 49,0 % | 47,6 % |
| 96 | VALIDATED | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos | Mais de 2.5 | 548 | +0,51 pp | −5,7 % (−6,5 a −5,1) | 52,5 % | 52,7 % |
| 100 | VALIDATED | golos do favorito das 6 h às 2 h: -0,035 ou menos E mercados que mexeram das 6 h às 2 h: 1 ou mais E golos esperados da abertura às 2 h: -0,029 ou menos E queda da odd de Menos de 2.5 (%) da abertura às 2 h: +1,4 ou mais | golos do favorito: Mais, linha principal | 179 | +0,99 pp | −5,1 % (−6,1 a −4,0) | 51,1 % | 47,9 % |
| 102 | VALIDATED | golos do favorito das 6 h às 2 h: -0,035 ou menos E favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E mercados que mexeram da abertura às 2 h: 1 ou mais | golos do favorito: Mais, linha principal | 208 | +0,96 pp | −5,4 % (−6,5 a −4,3) | 47,1 % | 47,5 % |
| 106 | PROMISING | favorito no handicap (golos) da abertura às 2 h: -0,036 ou menos E queda da odd de Menos de 2.5 (%) da abertura às 2 h: +1,4 ou mais | favorito no handicap principal | 315 | +1,30 pp | −4,1 % (−5,2 a −3,4) | 49,8 % | 49,5 % |
| 107 | PROMISING | sequência: golos desce E sequência: golos desce, depois golos desce | Mais golos, linha principal | 242 | +1,59 pp | −4,1 % (−5,7 a −2,8) | 51,4 % | 49,5 % |
| 114 | PROMISING | sequência: favorito no handicap sobe, depois favorito no handicap desce E acontecimentos até à hora da decisão: acima de 4 | Mais golos, linha principal | 293 | +1,23 pp | −3,8 % (−5,0 a −2,4) | 50,7 % | 50,2 % |
<!-- fim -->

### Movimento, Europa: os 25 primeiros

<!-- tabela:padroes_europa -->
| N.º | Classe | Quando | A odd que encurta | Jogos depois do treino | Movimento a favor | Valor à odd da hora | Acerto | Previsto pela odd |
|--:|---|---|---|--:|--:|---|--:|--:|
| 2 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E meses desde Agosto: 5 ou menos | Menos de 2,5 | 2 919 | +0,87 pp | −4,6 % (−4,9 a −4,3) | 50,5 % | 50,1 % |
| 3 | VALIDATED | golos esperados: 2,4 a 2,6 E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 901 | +0,91 pp | −3,4 % (−3,8 a −3,1) | 55,9 % | 54,5 % |
| 4 | VALIDATED | probabilidade do empate (%): 27 a 29 E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 957 | +0,92 pp | −3,2 % (−3,6 a −2,9) | 55,4 % | 53,9 % |
| 5 | VALIDATED | meses desde Agosto: 8 ou mais | Mais de 2,5 | 3 863 | +0,69 pp | −3,5 % (−3,9 a −3,2) | 53,2 % | 51,1 % |
| 6 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 4 538 | +0,61 pp | −5,2 % (−5,5 a −4,9) | 50,7 % | 50,3 % |
| 7 | VALIDATED | favorito no handicap da Pinnacle acima da média (golos): -0,013 ou menos | não favorito no handicap principal | 3 841 | +0,49 pp | −3,2 % (−3,5 a −3,0) | 52,0 % | 50,5 % |
| 8 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 2 372 | +0,73 pp | −4,5 % (−4,8 a −4,2) | 52,4 % | 52,7 % |
| 9 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | empate | 2 372 | +0,41 pp | −5,5 % (−5,8 a −5,2) | 27,6 % | 27,2 % |
| 11 | VALIDATED | probabilidade do empate (%): 27 a 29 E empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 671 | +0,97 pp | −3,2 % (−3,6 a −2,8) | 54,1 % | 53,6 % |
| 12 | VALIDATED | golos esperados: até 2,4 | empate | 3 961 | +0,46 pp | −5,0 % (−5,2 a −4,8) | 31,8 % | 29,8 % |
| 13 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E não: favorito joga em casa | Menos de 2,5 | 1 445 | +0,74 pp | −5,0 % (−5,4 a −4,6) | 50,2 % | 49,3 % |
| 14 | VALIDATED | favorito no handicap da Bet365 acima da média (golos): +0,01 ou mais | favorito no handicap principal | 7 143 | +0,43 pp | −4,2 % (−4,4 a −4,0) | 50,6 % | 50,0 % |
| 15 | VALIDATED | favorito no handicap da Pinnacle acima da média (golos): +0,013 ou mais | favorito no handicap principal | 4 003 | +0,46 pp | −3,2 % (−3,5 a −3,0) | 51,7 % | 50,3 % |
| 16 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E Mais de 2,5 na Bet365 acima da média das casas (pp): -0,47 ou menos | Menos de 2,5 | 1 711 | +0,74 pp | −6,4 % (−6,8 a −6,0) | 51,7 % | 50,1 % |
| 17 | VALIDATED | probabilidade do favorito (%): 40 a 47 E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 1 319 | +0,79 pp | −4,4 % (−4,9 a −4,1) | 54,3 % | 52,9 % |
| 18 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E meses desde Agosto: 5 ou menos | empate | 2 919 | +0,42 pp | −6,9 % (−7,2 a −6,7) | 27,1 % | 25,8 % |
| 19 | VALIDATED | favorito na Pinnacle acima da média das casas (pp): -0,36 ou menos E favorito no handicap da Pinnacle acima da média (golos): -0,013 ou menos | empate | 2 590 | +0,40 pp | −6,5 % (−6,8 a −6,2) | 27,9 % | 26,3 % |
| 20 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,53 ou mais | Menos de 2,5 | 3 889 | +0,52 pp | −4,3 % (−4,5 a −4,1) | 53,7 % | 53,8 % |
| 21 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E meses desde Agosto: 5 ou menos | Menos de 2,5 | 1 523 | +0,95 pp | −4,0 % (−4,4 a −3,7) | 51,8 % | 52,4 % |
| 22 | VALIDATED | favorito na Pinnacle acima da média das casas (pp): +0,36 ou mais E favorito no handicap da Pinnacle acima da média (golos): +0,013 ou mais | favorito no handicap principal | 2 599 | +0,48 pp | −3,2 % (−3,5 a −2,9) | 51,4 % | 50,1 % |
| 23 | VALIDATED | golos esperados: acima de 2,9 E favorito mais forte no 1X2 do que no handicap (golos): +0,017 ou mais E meses desde Agosto: 7 ou mais | Mais de 2,5 | 1 577 | +0,80 pp | −2,3 % (−2,7 a −2,0) | 64,8 % | 62,8 % |
| 24 | VALIDATED | favorito mais forte no 1X2 do que no handicap (golos): +0,017 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): +0,41 ou mais | Mais de 2,5 | 1 158 | +0,62 pp | −3,5 % (−3,8 a −3,2) | 55,9 % | 54,5 % |
| 25 | VALIDATED | favorito mais forte no 1X2 do que no handicap (golos): +0,017 ou mais E favorito no handicap da Pinnacle acima da média (golos): +0,013 ou mais | favorito no handicap principal | 2 249 | +0,56 pp | −3,0 % (−3,4 a −2,7) | 51,5 % | 49,7 % |
| 26 | VALIDATED | favorito na Pinnacle acima da média das casas (pp): -0,36 ou menos E empate na Pinnacle acima da média das casas (pp): +0,34 ou mais | Menos de 2,5 | 2 604 | +0,57 pp | −4,4 % (−4,6 a −4,1) | 52,8 % | 52,0 % |
| 27 | VALIDATED | favorito na Pinnacle acima da média das casas (pp): +0,36 ou mais E favorito no handicap da Pinnacle acima da média (golos): +0,013 ou mais | vence o favorito | 2 600 | +0,45 pp | −3,4 % (−3,7 a −3,1) | 51,9 % | 50,7 % |
<!-- fim -->

Quase todos dizem a mesma coisa: quando a Pinnacle discorda da média das casas, a média acaba por ir ao encontro dela. É a outra face de «comparar casas».

A lista completa está em `DISCOVERED_PATTERNS.csv`. Os que falharam, com o motivo, em `REJECTED_PATTERNS.csv`.

### Os padrões repetem-se uns aos outros

Um só ajuste, com os factores ao mesmo tempo e só com jogos depois do treino, mostra quais contam por si no Goal-ROI:

<!-- tabela:o_que_conta -->
| Aposta | Factor | Jogos | Movimento médio | Efeito próprio, com os outros no ajuste | t |
|---|---|--:|--:|--:|--:|
| Mais golos, linha principal | favorito com mais de 1 golo | 875 | +1,13 pp | +0,82 pp | +4,3 |
| Mais golos, linha principal | mais de 3,2 golos esperados | 889 | +0,91 pp | +0,39 pp | +2,0 |
| Mais golos, linha principal | golos tinham descido (0,03 ou mais) | 740 | +0,61 pp | +0,19 pp | +1,0 |
| Mais golos, linha principal | golos tinham subido (0,03 ou mais) | 895 | +0,37 pp | −0,12 pp | −0,6 |
| Mais golos, linha principal | favorito tinha descido (0,04 ou mais) | 660 | +0,65 pp | +0,18 pp | +1,8 |
| Mais golos, linha principal | favorito tinha subido (0,04 ou mais) | 911 | +0,38 pp | −0,04 pp | −0,4 |
| Mais golos, linha principal | margem dos totais acima de 7,8 % | 1 034 | +0,78 pp | +0,42 pp | +2,3 |
| Mais golos, linha principal | dia de semana | 1 304 | +0,50 pp | +0,03 pp | +0,3 |
| Mais golos, linha principal | liga principal | 94 | −0,22 pp | −0,39 pp | −1,7 |
| Mais golos, linha principal | começa até às 12 h UTC | 719 | +0,77 pp | +0,37 pp | +1,8 |
| favorito no handicap principal | favorito com mais de 1 golo | 868 | +0,62 pp | +0,14 pp | +0,5 |
| favorito no handicap principal | mais de 3,2 golos esperados | 882 | +0,74 pp | +0,50 pp | +1,6 |
| favorito no handicap principal | golos tinham descido (0,03 ou mais) | 738 | +0,53 pp | +0,01 pp | +0,1 |
| favorito no handicap principal | golos tinham subido (0,03 ou mais) | 892 | +0,13 pp | −0,33 pp | −0,9 |
| favorito no handicap principal | favorito tinha descido (0,04 ou mais) | 660 | +0,64 pp | +0,14 pp | +0,4 |
| favorito no handicap principal | favorito tinha subido (0,04 ou mais) | 911 | +0,08 pp | −0,33 pp | −1,1 |
| favorito no handicap principal | margem dos totais acima de 7,8 % | 1 030 | +0,83 pp | +0,55 pp | +3,7 |
| favorito no handicap principal | dia de semana | 1 301 | +0,43 pp | 0,00 pp | 0,0 |
| favorito no handicap principal | liga principal | 94 | −0,20 pp | −0,27 pp | −1,7 |
| favorito no handicap principal | começa até às 12 h UTC | 719 | +0,81 pp | +0,44 pp | +1,8 |
<!-- fim -->

A força do favorito é o que mais pesa em Mais golos. A recuperação dos golos depois de uma descida, que parecia um padrão à parte, desaparece quando se junta o resto.

## O empate em jogos de poucos golos

Apareceu fora do percurso, ao estudar porque é que as experiências R não viam erros no próprio preço. O limiar de 2,4 golos saiu dos dados europeus. **Não passa a porta normal**: na validação europeia o p corrigido é de 0,46, porque concorre com 208 candidatos.

<!-- tabela:empate -->
| Onde | Jogos | Empates | Previstos pela odd | Diferença | z | ROI na Pinnacle (95 %) | ROI noutras odds (95 %) |
|---|--:|--:|--:|--:|--:|---|---|
| Europa, odd de sexta ou terça | 10 972 | 31,8 % | 29,8 % | +2,0 pp | +4,6 | +0,9 % (−2,0 % a +3,7 %) | Bet365 +0,6 % (−2,1 % a +3,2 %); melhor odd +4,4 % (+1,6 % a +7,1 %) |
| Europa, fecho | 12 288 | 31,4 % | 30,2 % | +1,2 pp | +2,9 | −1,3 % (−4,0 % a +1,4 %) | Bet365 −1,5 % (−4,1 % a +1,2 %); melhor odd +1,9 % (−0,9 % a +4,6 %) |
| Goal-ROI, 6 h antes | 626 | 35,9 % | 31,0 % | +5,0 pp | +2,7 | +7,1 % (−4,2 % a +19,6 %) | 1xBet +5,0 % (−11,9 % a +23,9 %) |
| Goal-ROI, 2 h antes | 692 | 34,8 % | 31,1 % | +3,8 pp | +2,1 | +3,4 % (−9,7 % a +15,9 %) | 1xBet −0,6 % (−18,5 % a +17,9 %) |
| Goal-ROI, início | 519 | 35,5 % | 31,2 % | +4,2 pp | +2,1 | +4,5 % (−8,5 % a +18,7 %) | — |
<!-- fim -->

A favor: as épocas europeias depois do treino e o Goal-ROI não serviram para escolher o limiar, e os dois apontam para o mesmo lado. Juntos dão z 3,2 (p 0,0006, sem correcção).

Contra:

<!-- tabela:empate_ataques -->
| Ataque | Europa, épocas seguintes | Goal-ROI, validação e teste |
|---|---|---|
| sem a melhor liga | **falha** | resiste |
| sem o melhor dia | **falha** | **falha** |
| um dia, um caso | **falha** | **falha** |
| a maioria das ligas no mesmo sentido | resiste | resiste |
| épocas ou semanas no mesmo sentido | resiste | resiste |
| sem o 1 % de maiores lucros | **falha** | resiste |
| limiares × 0.8 | **falha** | **falha** |
| limiares × 1.2 | resiste | resiste |
| acima dos outros jogos | **falha** | resiste |
| duas metades do tempo | resiste | resiste |
| etiquetas baralhadas | **falha** | **falha** |
| lucro sem a melhor liga e com margem | **falha** | **falha** |
<!-- fim -->

<!-- tabela:empate_margem -->
| Onde | Margem tirada por | Limiar | Jogos | Empates a mais nesses jogos | Empates a mais nos outros | Diferença | z da diferença |
|---|---|--:|--:|--:|--:|--:|--:|
| Europa, épocas depois do treino | potência | 2,3 | 2 239 | +1,6 pp | +1,2 pp | +0,4 pp | +0,4 |
| Europa, épocas depois do treino | potência | 2,4 | 3 965 | +1,9 pp | +1,1 pp | +0,8 pp | +1,0 |
| Europa, épocas depois do treino | potência | 2,5 | 6 151 | +2,0 pp | +0,9 pp | +1,1 pp | +1,7 |
| Europa, épocas depois do treino | proporção | 2,4 | 3 965 | +1,6 pp | +0,4 pp | +1,2 pp | +1,5 |
| Europa, épocas depois do treino | Shin | 2,4 | 3 965 | +1,8 pp | +0,8 pp | +1,0 pp | +1,2 |
| Goal-ROI, 6 h antes | potência | 2,3 | 442 | +2,4 pp | +1,1 pp | +1,4 pp | +0,6 |
| Goal-ROI, 6 h antes | potência | 2,4 | 626 | +5,0 pp | +0,6 pp | +4,4 pp | +2,2 |
| Goal-ROI, 6 h antes | potência | 2,5 | 868 | +3,4 pp | +0,7 pp | +2,8 pp | +1,6 |
| Goal-ROI, 6 h antes | proporção | 2,4 | 626 | +4,7 pp | −0,2 pp | +4,9 pp | +2,5 |
| Goal-ROI, 6 h antes | Shin | 2,4 | 626 | +4,9 pp | +0,3 pp | +4,6 pp | +2,3 |
| Goal-ROI, 2 h antes | potência | 2,3 | 505 | +1,1 pp | +1,1 pp | 0,0 pp | 0,0 |
| Goal-ROI, 2 h antes | potência | 2,4 | 692 | +3,8 pp | +0,6 pp | +3,2 pp | +1,7 |
| Goal-ROI, 2 h antes | potência | 2,5 | 977 | +2,2 pp | +0,8 pp | +1,4 pp | +0,8 |
| Goal-ROI, 2 h antes | proporção | 2,4 | 692 | +3,5 pp | −0,2 pp | +3,7 pp | +2,0 |
| Goal-ROI, 2 h antes | Shin | 2,4 | 692 | +3,6 pp | +0,3 pp | +3,3 pp | +1,8 |
<!-- fim -->

<!-- tabela:empate_faixas -->
| Golos esperados | Europa, treino | Europa, épocas seguintes | Goal-ROI, 2 h antes |
|---|--:|--:|--:|
| 0,0 a 2,0 | +1,3 pp em 305 | +2,3 pp em 157 | +4,0 pp em 133 |
| 2,0 a 2,2 | +0,6 pp em 1 890 | +0,5 pp em 1 014 | −1,1 pp em 214 |
| 2,2 a 2,3 | +2,1 pp em 2 083 | +2,4 pp em 1 068 | +1,5 pp em 158 |
| 2,3 a 2,4 | +3,2 pp em 2 729 | +2,3 pp em 1 726 | +11,0 pp em 187 |
| 2,4 a 2,5 | 0,0 pp em 3 193 | +2,3 pp em 2 186 | −1,7 pp em 285 |
| 2,5 a 2,6 | −0,3 pp em 3 169 | +0,1 pp em 2 357 | +1,0 pp em 336 |
| 2,6 a 2,8 | 0,0 pp em 4 812 | +1,1 pp em 4 716 | +2,3 pp em 746 |
| 2,8 a 3,0 | +0,2 pp em 3 506 | +0,9 pp em 3 760 | +0,2 pp em 741 |
| 3,0 a 3,4 | −0,3 pp em 3 469 | +0,9 pp em 3 999 | +1,0 pp em 1 037 |
| mais de 3,4 | −0,4 pp em 1 106 | +1,3 pp em 1 642 | −0,8 pp em 620 |
<!-- fim -->

- Depende do limiar. No Goal-ROI, às 2 h, com 2,3 golos em vez de 2,4 o efeito desce de 3,8 para 1,1 pontos.
- Não cresce à medida que os golos esperados descem. No Goal-ROI está quase todo entre 2,3 e 2,4, o que não tem explicação no jogo.
- Desde 2023 os outros jogos europeus também têm empates a mais. A diferença entre uns e outros não é clara (z entre 0,4 e 1,7).
- A ideia foi vista depois de todos os jogos terem sido lidos. O valor p não conta com isso.

Fica como EXPLORATORY.

Os melhores 40 padrões do treino europeu, só com variáveis que existem nas duas bases, foram também testados nas duas amostras seguintes. Nenhum resiste à correcção. Os 15 primeiros:

<!-- tabela:replica -->
| Aposta | Quando | Europa, treino | Europa, épocas seguintes | Goal-ROI, 2 h antes | p das duas juntas | p corrigido |
|---|---|--:|--:|--:|--:|--:|
| empate | probabilidade do favorito (%): até 37 E vantagem do favorito em golos: até 0,085 | +3,4 pp em 1 895 | +3,5 pp em 1 144 | −0,5 pp em 194 | 0,009 | 0,36 |
| empate | vantagem do favorito em golos: até 0,19 E não: sábado ou domingo | +2,7 pp em 1 983 | +2,5 pp em 1 324 | +1,6 pp em 387 | 0,018 | 0,37 |
| empate | probabilidade do favorito (%): até 40 E golos esperados: até 2,4 | +3,5 pp em 2 778 | +1,9 pp em 1 393 | +3,4 pp em 269 | 0,028 | 0,38 |
| vence a casa | golos esperados: 2,4 a 2,6 E favorito mais forte no 1X2 do que no handicap (golos): +0,056 ou mais | +6,0 pp em 270 | +3,8 pp em 86 | +14,4 pp em 42 | 0,042 | 0,42 |
| não favorito no handicap principal | golos esperados: acima de 3,2 E favorito mais forte no 1X2 do que no handicap (golos): +0,093 ou mais | +3,6 pp em 847 | +1,1 pp em 851 | +16,2 pp em 75 | 0,062 | 0,49 |
| visitante no handicap principal | golos esperados: 2,4 a 2,6 E vantagem do favorito em golos: até 0,085 | +4,4 pp em 738 | +2,5 pp em 562 | +0,7 pp em 79 | 0,088 | 0,56 |
| empate | probabilidade do empate (%): acima de 29 E empate acima do que os golos e o handicap dizem (pp): +0,91 ou mais | +2,8 pp em 2 731 | +1,7 pp em 815 | +1,4 pp em 665 | 0,098 | 0,56 |
| Menos de 2,5 | probabilidade do favorito (%): até 37 E probabilidade do empate (%): acima de 31 | +4,1 pp em 791 | +2,2 pp em 259 | +3,7 pp em 126 | 0,132 | 0,66 |
| vence o favorito | golos esperados: 2,4 a 2,6 E favorito mais forte no 1X2 do que no handicap (golos): +0,056 ou mais | +6,4 pp em 270 | +0,7 pp em 86 | +10,8 pp em 42 | 0,179 | 0,74 |
| vence o não favorito | golos esperados: acima de 2,9 E empate acima do que os golos e o handicap dizem (pp): +0,91 ou mais | +3,9 pp em 1 033 | +1,4 pp em 661 | +0,9 pp em 364 | 0,199 | 0,74 |
| não favorito no handicap principal | não: sábado ou domingo E favorito mais forte no 1X2 do que no handicap (golos): +0,056 ou mais | +3,1 pp em 1 090 | −0,2 pp em 775 | +5,5 pp em 254 | 0,203 | 0,74 |
| não favorito no handicap principal | golos esperados: acima de 2,9 E empate acima do que os golos e o handicap dizem (pp): +0,91 ou mais | +4,0 pp em 1 032 | +1,1 pp em 661 | 0,0 pp em 364 | 0,309 | 0,87 |
| vence o favorito | golos esperados: 2,4 a 2,6 E não: favorito joga em casa | +3,8 pp em 1 983 | +0,9 pp em 1 369 | −2,1 pp em 216 | 0,337 | 0,87 |
| vence o visitante | golos esperados: 2,4 a 2,6 E não: favorito joga em casa | +3,8 pp em 1 983 | +0,9 pp em 1 369 | −2,1 pp em 216 | 0,337 | 0,87 |
| vence o favorito | probabilidade do empate (%): 27 a 29 E não: favorito joga em casa | +2,5 pp em 2 324 | +1,0 pp em 1 733 | −4,4 pp em 230 | 0,383 | 0,87 |
<!-- fim -->

## As dez hipóteses

A melhor aposta de cada uma. A última coluna corrige por todas as apostas das dez hipóteses e do alerta em vigor. Abaixo de 0,05 seria um sinal.

<!-- tabela:hipoteses -->
| Hipótese | O que diz | Onde | Melhor aposta entre as testadas | Jogos | Acerto | Previsto | ROI (95 %) | p | p corrigido na hipótese | p corrigido em todas |
|---|---|---|---|--:|--:|--:|---|--:|--:|--:|
| H1 | odd do favorito sobe, a do empate desce e o handicap fica parado | Goal-ROI 2 h | golos da equipa da casa: Mais, linha principal | 31 | 58,1 % | 47,4 % | +24,0 % (−14,7 % a +62,8 %) | 0,110 | 1,00 | 0,78 |
| H1 | odd do favorito sobe, a do empate desce e o handicap fica parado | Goal-ROI início | golos do não favorito: Menos, linha principal | 29 | 55,2 % | 44,8 % | +12,7 % (−30,4 % a +62,0 %) | 0,124 | 1,00 | 0,80 |
| H1 | odd do favorito sobe, a do empate desce e o handicap fica parado | Europa, fecho | empate | 482 | 31,3 % | 29,2 % | +0,4 % (−13,1 % a +14,5 %) | 0,156 | 1,00 | 0,86 |
| H2 | odd do favorito desce e a de Mais golos sobe | Goal-ROI 2 h | Mais de 2.5 | 190 | 54,7 % | 50,3 % | +1,4 % (−9,1 % a +12,2 %) | 0,105 | 1,00 | 0,78 |
| H2 | odd do favorito desce e a de Mais golos sobe | Goal-ROI início | Menos de 1.5 | 81 | 42,0 % | 28,6 % | +25,9 % (−3,8 % a +51,4 %) | 0,003 | 0,08 | 0,44 |
| H2 | odd do favorito desce e a de Mais golos sobe | Europa, fecho | visitante no handicap principal | 3 589 | 51,9 % | 49,9 % | +0,7 % (−2,3 % a +3,5 %) | 0,012 | 0,13 | 0,54 |
| H3 | handicap encurta para o favorito e a odd dele no 1X2 sobe | Goal-ROI 2 h | golos da equipa visitante: Menos, linha principal | 33 | 72,7 % | 52,1 % | +33,0 % (+3,9 % a +63,0 %) | 0,008 | 0,16 | 0,44 |
| H3 | handicap encurta para o favorito e a odd dele no 1X2 sobe | Europa, fecho | favorito no handicap principal | 184 | 57,0 % | 51,2 % | +6,4 % (−5,2 % a +17,5 %) | 0,070 | 0,77 | 0,66 |
| H5 | favorito perde força e recupera perto do início | Goal-ROI 2 h | Menos golos, linha principal | 214 | 56,5 % | 49,8 % | +6,4 % (−4,1 % a +17,1 %) | 0,028 | 0,71 | 0,58 |
| H5 | favorito perde força e recupera perto do início | Goal-ROI início | favorito no handicap principal | 132 | 60,0 % | 49,8 % | +12,3 % (−5,4 % a +24,2 %) | 0,013 | 0,33 | 0,54 |
| H6 | odd da casa parada e a do visitante sobe muito | Goal-ROI 2 h | casa no handicap principal | 111 | 60,4 % | 50,1 % | +13,7 % (−3,3 % a +32,6 %) | 0,022 | 0,55 | 0,55 |
| H6 | odd da casa parada e a do visitante sobe muito | Goal-ROI início | não favorito no handicap principal | 83 | 60,5 % | 50,8 % | +13,0 % (−5,0 % a +28,0 %) | 0,044 | 1,00 | 0,58 |
| H6 | odd da casa parada e a do visitante sobe muito | Europa, fecho | visitante no handicap principal | 1 614 | 51,6 % | 50,0 % | 0,0 % (−4,4 % a +4,2 %) | 0,108 | 1,00 | 0,78 |
| H7 | três mercados no mesmo sentido, a velocidades diferentes | Goal-ROI início | Menos de 1.5 | 164 | 28,7 % | 24,0 % | +12,6 % (−5,4 % a +32,2 %) | 0,078 | 1,00 | 0,70 |
| H8 | um mercado contraria os outros dois | Goal-ROI 2 h | Menos de 1.5 | 187 | 31,0 % | 25,6 % | +10,5 % (−12,1 % a +33,9 %) | 0,043 | 1,00 | 0,58 |
| H8 | um mercado contraria os outros dois | Goal-ROI início | Menos de 1.5 | 139 | 36,7 % | 26,3 % | +19,7 % (−11,2 % a +45,7 %) | 0,002 | 0,06 | 0,44 |
| H8 | um mercado contraria os outros dois | Europa, fecho | empate | 6 320 | 27,9 % | 26,6 % | −2,0 % (−5,8 % a +1,7 %) | 0,008 | 0,09 | 0,44 |
<!-- fim -->

- **H4** não se pode testar: não há odds de ambas marcam.
- **H9** (o tamanho conta mais do que o sentido): nenhuma das 12 apostas a apoia.
- **H10** (a ordem conta mais do que o ponto de chegada): dado o ponto de chegada, a ordem não acrescenta nada, nem no resultado (p 1,00) nem no movimento seguinte (p 0,78).

## As três sequências do pedido

Um acontecimento é um afastamento de 1,5 pp no favorito, 0,8 pp no empate ou 0,08 golos no handicap e no total. A ordem só conta entre fotografias diferentes. Mostra-se a melhor de sete apostas; a correcção conta com todas.

<!-- tabela:sequencias_pedido -->
| Sequência | Decisão | Jogos por esta ordem | Mesmos movimentos por outra ordem | Melhor aposta | Acerto contra previsto | ROI (95 %) | p corrigido | Mais golos a seguir, em pp: esta ordem contra a outra |
|---|---|--:|--:|---|--:|--:|--:|--:|
| A: a odd do favorito desce, depois a do empate sobe, depois o handicap encurta para o favorito | 2 h | 167 | 681 | Menos golos, linha principal | 52,6 % contra 49,4 % | +1,7 % (−21,7 % a +21,9 %) | 0,84 | +0,68 contra +0,34 (t +1,4) |
| B: a odd do favorito sobe, depois a de Mais golos desce, depois a do favorito volta a descer | 2 h | 103 | 202 | Menos golos, linha principal | 58,3 % contra 49,8 % | +9,5 % (−11,5 % a +34,2 %) | 0,79 | +0,76 contra +0,38 (t +0,7) |
| C: o handicap mexe primeiro, o 1X2 segue-o no mesmo sentido e os golos não mexem, a favor do favorito | 2 h | 10 | 455 (404 ao mesmo tempo) | poucos jogos | — | — | — | — |
| C: o handicap mexe primeiro, o 1X2 segue-o no mesmo sentido e os golos não mexem, contra o favorito | 2 h | 5 | 358 (307 ao mesmo tempo) | poucos jogos | — | — | — | — |
| A: a odd do favorito desce, depois a do empate sobe, depois o handicap encurta para o favorito | início | 345 | 1050 | vence o favorito | 64,0 % contra 61,4 % | +0,7 % (−9,0 % a +10,2 %) | 0,84 | — |
| B: a odd do favorito sobe, depois a de Mais golos desce, depois a do favorito volta a descer | início | 230 | 398 | Menos golos, linha principal | 58,0 % contra 49,6 % | +10,4 % (−3,7 % a +26,0 %) | 0,56 | — |
| C: o handicap mexe primeiro, o 1X2 segue-o no mesmo sentido e os golos não mexem, a favor do favorito | início | 16 | 614 (545 ao mesmo tempo) | poucos jogos | — | — | — | — |
| C: o handicap mexe primeiro, o 1X2 segue-o no mesmo sentido e os golos não mexem, contra o favorito | início | 12 | 441 (384 ao mesmo tempo) | poucos jogos | — | — | — | — |
<!-- fim -->

Nenhuma bate a odd e a ordem não muda de forma clara o que a odd faz a seguir. A C quase não existe: o 1X2 e o handicap mexem quase sempre na mesma fotografia e, quando não, é o 1X2 que vai à frente.

## O mesmo movimento por outro caminho

Jogos em que a odd andou pelo menos 1,5 pp ou 0,08 golos até ao início. Depressa ou devagar, cedo ou tarde, com ou sem recuos, o resultado foge à odd de maneira diferente?

<!-- tabela:caminhos -->
| Movimento | Este caminho | O outro | Jogos | Resultado a favor do movimento, em pp | Diferença, ao mesmo tamanho (t) | p corrigido |
|---|---|---|--:|--:|--:|--:|
| favorito no 1X2 | repentino: uma só hora fez 106 % ou mais do total | gradual: nenhuma hora fez mais de 81 % | 515 / 515 | +1,1 / −0,3 | +1,8 (+0,8) | 0,91 |
| favorito no 1X2 | metade ou mais nas últimas 2 h | quase tudo antes das 2 h | 777 / 507 | +0,7 / +1,7 | −1,1 (−0,4) | 0,91 |
| favorito no 1X2 | com inversões pelo meio | sempre no mesmo sentido | 761 / 784 | +1,8 / −1,8 | +3,6 (+1,6) | 0,52 |
| favorito no handicap | repentino: uma só hora fez 104 % ou mais do total | gradual: nenhuma hora fez mais de 82 % | 546 / 546 | −0,4 / −1,3 | +0,9 (+0,4) | 0,91 |
| favorito no handicap | metade ou mais nas últimas 2 h | quase tudo antes das 2 h | 856 / 500 | −0,9 / 0,0 | −0,9 (−0,4) | 0,91 |
| favorito no handicap | com inversões pelo meio | sempre no mesmo sentido | 813 / 826 | −0,7 / −1,2 | +0,5 (+0,2) | 0,95 |
| golos esperados | repentino: uma só hora fez 103 % ou mais do total | gradual: nenhuma hora fez mais de 77 % | 448 / 448 | −2,2 / −3,3 | +0,2 (+0,1) | 0,95 |
| golos esperados | metade ou mais nas últimas 2 h | quase tudo antes das 2 h | 553 / 494 | −0,9 / −5,3 | +4,7 (+1,8) | 0,52 |
| golos esperados | com inversões pelo meio | sempre no mesmo sentido | 637 / 709 | −1,7 / −2,4 | +1,1 (+0,5) | 0,91 |
<!-- fim -->

Nove comparações e nenhuma resiste. Saber como o mercado chegou à odd não acrescenta nada a saber que odd é.

## Interacções

Pode uma condição não dizer nada sozinha e dizer muito ao pé de outra? Em cada par compararam-se os jogos que cumprem as duas, só uma e nenhuma. Se as duas juntas dão mais do que a soma, há interacção.

<!-- tabela:interaccoes -->
| Estudo | Pares × apostas | Maior z, em valor absoluto | Persistência | Candidatos | Passam a validação | Confirmados no teste |
|---|--:|---|---|--:|---|---|
| resultado, 6 h antes | 75 750 | 4,3 (acaso 3,9 a 5,5) | +0,02 (acaso −0,04 a +0,05) | 300 | 2 (acaso 0,0) | 0 (acaso 0,0) |
| resultado, 2 h antes | 351 588 | 4,8 (acaso 4,3 a 5,5) | +0,02 (acaso −0,04 a +0,03) | 300 | 0 (acaso 0,6) | 0 (acaso 0,0) |
| resultado, no início | 458 567 | 4,7 (acaso 4,3 a 5,1) | +0,01 (acaso −0,04 a +0,04) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| Europa: resultado, sexta ou terça | 29 266 | 4,0 (acaso 3,8 a 5,2) | +0,03 (acaso −0,03 a +0,04) | 300 | 0 (acaso 0,8) | 0 (acaso 0,0) |
| Europa: resultado, fecho | 90 225 | 4,5 (acaso 4,1 a 5,5) | +0,02 (acaso −0,04 a +0,05) | 300 | 0 (acaso 0,0) | 0 (acaso 0,0) |
| movimento das 2 h ao início | 166 333 | 4,6 (acaso 3,9 a 4,5) | +0,12 (acaso −0,06 a +0,08) | 300 | 5 (acaso 0,0) | 0 (acaso 0,0) |
| Europa: movimento até ao fecho | 29 266 | 12,7 (acaso 3,5 a 4,7) | +0,28 (acaso −0,07 a +0,03) | 300 | 88 (acaso 0,0) | 4 (acaso 0,0) |
<!-- fim -->

- **No resultado não há.** A persistência fica dentro do que dá o acaso nos cinco estudos: o que parece interacção no passado não volta a aparecer.
- **No movimento há, na Europa.** Quatro confirmam-se, entre 0,2 e 0,8 pp. O mercado tem estrutura que não é a soma das partes, mas muito abaixo da margem.

As apostas «casa» e «visitante» ficaram de fora: as condições falam do favorito, e cruzá-las com «favorito joga em casa» dá interacções que são só definição.

## Relações entre mercados

Um mercado prevê-se melhor com os outros? Previsão do movimento até ao fecho, sempre com jogos posteriores:

<!-- tabela:proprio -->
| Onde | Aposta | Modelo | Só o próprio mercado (R²) | Todos os mercados (R²) | Ganho (95 %) |
|---|---|---|--:|--:|--:|
| Goal-ROI, 2 h ao início | Mais golos | regressão | +3,5 % | +3,5 % | +0,1 (−0,9 a +1,2) |
| Goal-ROI, 2 h ao início | Mais golos | boosting | +5,1 % | +5,9 % | +0,8 (−0,4 a +2,1) |
| Goal-ROI, 2 h ao início | favorito no handicap | regressão | +1,4 % | +1,5 % | +0,2 (−0,6 a +1,1) |
| Goal-ROI, 2 h ao início | favorito no handicap | boosting | +1,4 % | +1,2 % | −0,2 (−1,5 a +1,1) |
| Goal-ROI, 2 h ao início | vence o favorito | regressão | +0,3 % | +0,4 % | 0,0 (−1,1 a +1,7) |
| Goal-ROI, 2 h ao início | vence o favorito | boosting | 0,0 % | −0,5 % | −0,5 (−1,7 a +0,6) |
| Goal-ROI, 2 h ao início | empate | regressão | +0,3 % | +0,5 % | +0,1 (−0,5 a +0,7) |
| Goal-ROI, 2 h ao início | empate | boosting | −0,1 % | −0,1 % | 0,0 (−1,1 a +1,1) |
| Goal-ROI, 2 h ao início | golos do favorito: Mais | regressão | +1,7 % | +2,3 % | +0,6 (−0,1 a +1,5) |
| Goal-ROI, 2 h ao início | golos do favorito: Mais | boosting | +2,0 % | +3,2 % | +1,2 (−0,4 a +2,6) |
| Goal-ROI, 2 h ao início | golos do não favorito: Mais | regressão | +1,5 % | +1,1 % | −0,5 (−1,5 a +0,4) |
| Goal-ROI, 2 h ao início | golos do não favorito: Mais | boosting | +1,2 % | +0,2 % | −1,0 (−2,5 a +0,3) |
| Goal-ROI, 6 h ao início | Mais golos | regressão | +1,2 % | +1,9 % | +0,7 (+0,3 a +1,3) |
| Goal-ROI, 6 h ao início | Mais golos | boosting | +0,8 % | +2,1 % | +1,3 (+0,2 a +2,2) |
| Goal-ROI, 6 h ao início | favorito no handicap | regressão | +0,2 % | +0,2 % | 0,0 (−0,1 a +0,2) |
| Goal-ROI, 6 h ao início | favorito no handicap | boosting | −0,6 % | −0,4 % | +0,2 (−0,9 a +1,3) |
| Goal-ROI, 6 h ao início | vence o favorito | regressão | +0,2 % | +0,3 % | +0,1 (−0,1 a +0,2) |
| Goal-ROI, 6 h ao início | vence o favorito | boosting | −0,4 % | −0,2 % | +0,2 (−1,2 a +1,4) |
| Goal-ROI, 6 h ao início | empate | regressão | +0,1 % | +0,3 % | +0,3 (0,0 a +0,8) |
| Goal-ROI, 6 h ao início | empate | boosting | 0,0 % | +0,5 % | +0,5 (−0,6 a +1,8) |
| Goal-ROI, 6 h ao início | golos do favorito: Mais | regressão | +0,4 % | +0,6 % | +0,2 (0,0 a +0,5) |
| Goal-ROI, 6 h ao início | golos do favorito: Mais | boosting | −0,8 % | +0,6 % | +1,4 (+0,2 a +2,5) |
| Goal-ROI, 6 h ao início | golos do não favorito: Mais | regressão | +1,0 % | +1,0 % | 0,0 (−0,7 a +0,4) |
| Goal-ROI, 6 h ao início | golos do não favorito: Mais | boosting | +0,7 % | +0,7 % | 0,0 (−2,2 a +1,5) |
| Europa, pré ao fecho | empate | boosting | +3,4 % | +7,1 % | +3,8 (+3,2 a +4,3) |
| Europa, pré ao fecho | vence o favorito | boosting | −0,2 % | 0,0 % | +0,2 (−0,1 a +0,4) |
| Europa, pré ao fecho | favorito no handicap | boosting | −0,1 % | −0,1 % | 0,0 (−0,3 a +0,2) |
| Europa, pré ao fecho | Mais de 2,5 | boosting | +0,8 % | +4,3 % | +3,4 (+2,9 a +4,0) |
<!-- fim -->

No Goal-ROI os outros mercados acrescentam pouco. Na Europa acrescentam nos golos e no empate, e nada no favorito.

Quem mexe primeiro, de uma fotografia para a seguinte (20 minutos):

<!-- tabela:lideranca -->
| Quem mexe | Quem segue | Treino (t) | Validação (t) | Teste (t) |
|---|---|--:|--:|--:|
| 1X2 | handicap | +0,26 (+4,3) | +0,14 (+1,7) | +0,25 (+4,6) |
| 1X2 | golos | 0,00 (−0,1) | −0,03 (−1,4) | +0,06 (+2,4) |
| 1X2 | golos casa | +0,02 (+0,9) | +0,02 (+1,3) | −0,03 (−0,9) |
| 1X2 | golos fora | −0,01 (−0,9) | −0,02 (−1,3) | +0,07 (+2,8) |
| 1X2 | empate | −0,03 (−1,1) | +0,04 (+1,5) | 0,00 (0,0) |
| handicap | 1X2 | −0,08 (−1,7) | +0,06 (+1,3) | +0,01 (+0,1) |
| handicap | golos | −0,02 (−0,9) | −0,03 (−1,8) | +0,07 (+2,1) |
| handicap | golos casa | −0,02 (−0,4) | +0,03 (+1,8) | 0,00 (−0,2) |
| handicap | golos fora | −0,01 (−0,5) | −0,01 (−1,6) | +0,05 (+2,5) |
| handicap | empate | −0,03 (−1,1) | +0,04 (+1,1) | +0,01 (+0,2) |
| golos | 1X2 | 0,00 (0,0) | −0,04 (−2,0) | −0,06 (−1,5) |
| golos | handicap | −0,06 (−1,0) | +0,01 (+0,4) | 0,00 (+0,1) |
| golos | golos casa | +0,02 (+1,0) | +0,06 (+2,4) | 0,00 (−0,1) |
| golos | golos fora | 0,00 (+0,1) | 0,00 (0,0) | 0,00 (0,0) |
| golos | empate | −0,04 (−2,0) | +0,02 (+0,9) | +0,02 (+0,8) |
| golos casa | 1X2 | −0,01 (−0,1) | −0,01 (−0,6) | −0,19 (−2,1) |
| golos casa | handicap | −0,09 (−0,9) | +0,03 (+1,1) | −0,10 (−1,3) |
| golos casa | golos | +0,02 (+0,5) | −0,08 (−2,9) | +0,02 (+0,3) |
| golos casa | golos fora | −0,01 (−0,1) | −0,03 (−2,5) | −0,06 (−2,8) |
| golos casa | empate | −0,01 (−0,5) | +0,04 (+2,5) | +0,02 (+0,5) |
| golos fora | 1X2 | +0,02 (+0,5) | 0,00 (−0,2) | +0,15 (+1,7) |
| golos fora | handicap | −0,01 (−0,1) | +0,04 (+1,0) | +0,11 (+2,2) |
| golos fora | golos | +0,10 (+1,8) | +0,09 (+2,2) | +0,03 (+0,6) |
| golos fora | golos casa | −0,04 (−1,5) | +0,03 (+1,4) | −0,07 (−2,0) |
| golos fora | empate | −0,06 (−1,7) | −0,05 (−2,6) | −0,01 (−0,2) |
| empate | 1X2 | +0,12 (+0,9) | +0,14 (+2,1) | +0,11 (+0,9) |
| empate | handicap | +0,02 (+0,1) | +0,10 (+2,0) | +0,03 (+0,2) |
| empate | golos | +0,05 (+0,8) | −0,04 (−1,8) | −0,12 (−2,1) |
| empate | golos casa | +0,01 (+0,3) | −0,02 (−1,6) | +0,01 (+0,2) |
| empate | golos fora | 0,00 (−0,1) | −0,03 (−1,2) | −0,08 (−1,6) |
<!-- fim -->

Só uma ligação aparece nos três períodos: o 1X2 mexe e o handicap acaba o movimento a seguir (t 4,3, 1,7 e 4,6). É um atraso de cerca de um quarto do movimento, menor do que a margem.

Mexem juntos? Quase sempre mais do que um. Quando o 1X2 ou o handicap mudam, mudam os dois na mesma fotografia em 56 % dos casos; o 1X2 e o total de golos, em 40 %. Das fotografias com mudanças, 25 % têm os cinco mercados a mexer e só 16 % têm um sozinho.

Um movimento vale mais quando outro mercado o confirma?

<!-- tabela:confirmacao -->
| Da abertura às 2 h | Jogos | Favorito no handicap: movimento a seguir (t) | resultado face à odd (z) | Mais golos: movimento a seguir (t) | resultado face à odd (z) |
|---|--:|--:|--:|--:|--:|
| favorito ganha força, golos sobem | 383 | +0,10 (+0,3) | −3,5 (−1,7) | +0,67 (+2,0) | −0,7 (−0,3) |
| favorito ganha força, golos parados | 271 | +0,29 (+1,2) | −1,9 (−0,7) | −0,01 (−0,1) | +0,1 (0,0) |
| favorito ganha força, golos descem | 109 | +0,47 (+0,9) | 0,0 (0,0) | +1,21 (+3,2) | +1,0 (+0,3) |
| favorito perde força, golos sobem | 70 | +1,21 (+2,7) | −3,8 (−0,7) | +0,49 (+1,0) | −13,3 (−2,5) |
| favorito perde força, golos parados | 161 | +0,88 (+2,1) | −3,8 (−1,1) | +0,40 (+2,1) | +4,7 (+1,3) |
| favorito perde força, golos descem | 285 | +1,34 (+4,0) | +0,4 (+0,2) | +1,26 (+8,5) | −2,4 (−0,9) |
| favorito parado, golos sobem | 162 | +0,94 (+1,3) | −1,0 (−0,3) | +0,63 (+1,6) | −1,9 (−0,5) |
| favorito parado, golos descem | 170 | +0,09 (+0,3) | +3,4 (+1,1) | +0,11 (+0,4) | +1,5 (+0,5) |
| tudo parado | 1 725 | +0,36 (+3,2) | −1,1 (−0,9) | +0,20 (+2,0) | +1,7 (+1,4) |
<!-- fim -->

Para o resultado, não: nenhuma combinação foge à odd de forma clara. Para o que a odd faz a seguir, depende. O favorito que perdeu força recupera parte, com ou sem os golos a acompanhar. Os golos que desceram só recuperam quando o favorito também mexeu; quando desceram sozinhos, ficam onde estão. É uma pista tirada de 18 contas, não uma prova.

O mercado reage da mesma maneira a subidas e descidas? Parte do movimento das 6 h às 2 h que continua (+) ou se desfaz (−) até ao início, em pp, por cada ponto no 1X2 ou décima de golo nos outros:

<!-- tabela:assimetria -->
| Aposta | Depois de subir: treino (t) | jogos seguintes (t) | Depois de descer: treino (t) | validação (t) | teste (t) | Descer menos subir, todos (t) | Jogos |
|---|--:|--:|--:|--:|--:|--:|--:|
| vence o favorito | −0,03 (−0,2) | −0,06 (−0,7) | −0,28 (−4,0) | −0,16 (−1,8) | −0,33 (−3,0) | −0,19 (−1,9) | 3 819 |
| favorito no handicap | −0,04 (−0,1) | −0,12 (−0,6) | −0,84 (−3,5) | −0,63 (−2,4) | −0,78 (−2,6) | −0,62 (−2,2) | 3 935 |
| Mais golos | −0,26 (−1,1) | −0,07 (−0,3) | −0,37 (−1,8) | −0,42 (−2,2) | −0,18 (−1,2) | −0,21 (−1,3) | 3 947 |
| golos do favorito: Mais | −0,06 (−0,2) | −0,12 (−0,6) | −0,61 (−4,1) | −0,63 (−3,9) | −0,57 (−2,1) | −0,48 (−2,0) | 3 887 |
| golos do não favorito: Mais | −1,09 (−3,6) | −0,40 (−0,8) | −0,14 (−0,5) | +0,01 (0,0) | 0,00 (0,0) | +0,58 (+1,4) | 3 832 |
<!-- fim -->

Quando o favorito perde força, parte desfaz-se até ao início, no treino, na validação e no teste; no 1X2, cerca de um quarto. Quando ganha força, não se vê o mesmo. A diferença entre os dois lados, por si, está no limite (t perto de 2).

Movimento das 2 h ao início por tipo de jogo:

<!-- tabela:grupos -->
| Tipo de jogo | Jogos | Mais golos: movimento das 2 h ao início | t | Favorito no handicap | t |
|---|--:|--:|--:|--:|--:|
| margem 1X2 baixa | 1 297 | −0,06 pp | −0,9 | +0,01 pp | +0,1 |
| margem 1X2 média | 1 382 | +0,12 pp | +2,2 | +0,20 pp | +2,1 |
| margem 1X2 alta | 1 390 | +0,30 pp | +3,9 | +0,38 pp | +3,2 |
| liga principal | 183 | −0,15 pp | −1,0 | −0,15 pp | −1,2 |
| feminino | 384 | −0,12 pp | −0,5 | +0,88 pp | +4,2 |
| jovem ou equipa B | 587 | +0,82 pp | +4,2 | +0,58 pp | +2,1 |
| favorito fraco (até 0,35 golos) | 1 593 | −0,04 pp | −0,6 | +0,24 pp | +2,1 |
| favorito médio | 2 029 | +0,20 pp | +3,1 | +0,32 pp | +4,0 |
| favorito forte (mais de 1 golo) | 1 350 | +0,89 pp | +6,0 | +0,61 pp | +3,8 |
| até 2,5 golos | 1 097 | +0,13 pp | +1,5 | +0,08 pp | +0,8 |
| 2,5 a 3,2 golos | 2 448 | +0,17 pp | +2,4 | +0,33 pp | +4,5 |
| mais de 3,2 golos | 1 427 | +0,69 pp | +4,1 | +0,66 pp | +3,6 |
| dia de semana | 2 084 | +0,48 pp | +5,2 | +0,49 pp | +4,1 |
| fim de semana | 2 888 | +0,18 pp | +2,9 | +0,28 pp | +5,9 |
<!-- fim -->

Quando a 1xBet e a Pinnacle discordam às 6 h, quem corrige até às 2 h?

<!-- tabela:casas_corrige -->
| Mercado | Pares | Jogos | A 1xBet corrige (t) | A Pinnacle corrige (t) |
|---|--:|--:|--:|--:|
| 1X2 | 3 110 | 3 110 | −0,13 (−2) | +0,39 (+2) |
| handicap | 19 049 | 3 212 | −0,13 (−6) | +0,02 (+1) |
| total | 23 503 | 3 299 | −0,19 (−6) | +0,03 (+2) |
| golos por equipa | 8 436 | 3 330 | −0,18 (−12) | +0,03 (+4) |
<!-- fim -->

A 1xBet aproxima-se da Pinnacle em 13 a 19 % da diferença. A Pinnacle quase não se mexe. É por isso que a Pinnacle serve de referência.

## O mercado fica mais certo com o tempo?

Quanto se engana o preço justo da Pinnacle em cada momento, nos mesmos jogos. Mais baixo é melhor:

<!-- tabela:instantes -->
| Jogos | Mercado | N.º | Abertura | 6 h | 2 h | Início | Da abertura às 6 h, em milésimas (95 %) | Das 6 h às 2 h | Das 2 h ao início |
|---|---|--:|--:|--:|--:|--:|--:|--:|--:|
| as duas recolhas | 1X2 | 4 273 | 0,9758 | 0,9727 | 0,9733 | — | −3,1 (−6,0 a −0,7) | +0,6 (−0,8 a +2,2) | — |
| as duas recolhas | golos | 4 378 | 0,6139 | 0,6133 | 0,6129 | — | −0,6 (−3,2 a +1,3) | −0,4 (−1,7 a +0,7) | — |
| recolha própria | 1X2 | 2 836 | 0,9892 | 0,9869 | 0,9879 | 0,9851 | −2,2 (−5,2 a 0,0) | +1,0 (−0,7 a +3,5) | −2,8 (−5,3 a −0,4) |
| recolha própria | golos | 2 886 | 0,6118 | 0,6134 | 0,6132 | 0,6120 | +1,5 (−0,1 a +3,4) | −0,1 (−2,0 a +1,2) | −1,2 (−2,9 a +0,5) |
<!-- fim -->

No 1X2 a previsão melhora da abertura às 6 h e outra vez nas últimas 2 h. Das 6 h às 2 h não melhora. Nos golos, com estes jogos, não se distingue melhoria nenhuma. O valor no fecho é por isso um bom juiz no 1X2 e um juiz por provar nos golos destas ligas.

O movimento foi do tamanho certo? Zero é sim; −1 quer dizer que era todo ruído; acima de zero, que ficou aquém:

<!-- tabela:excesso -->
| Mercado | Abertura às 6 h (t) | 6 h às 2 h (t) | 2 h ao início (t) | Abertura ao início (t) | Europa, até ao fecho (t) |
|---|--:|--:|--:|--:|--:|
| 1X2, favorito | +0,08 (+0,3) | −0,83 (−2,1) | +0,22 (+1,0) | +0,12 (+0,4) | +0,08 (+1,1) |
| empate | +0,42 (+0,8) | −0,53 (−0,7) | +0,22 (+0,5) | +0,09 (+0,2) | +0,05 (+0,3) |
| handicap | +0,07 (+0,4) | −0,42 (−2,0) | +0,06 (+0,4) | −0,09 (−0,8) | +0,02 (+0,5) |
| total de golos | −0,26 (−1,5) | −0,29 (−1,2) | −0,01 (0,0) | −0,23 (−2,3) | +0,13 (+2,8) |
| golos da casa | −0,08 (−0,5) | −0,70 (−3,2) | +0,01 (+0,1) | −0,23 (−1,5) | — |
| golos do visitante | −0,04 (−0,2) | −0,22 (−0,9) | −0,10 (−0,5) | −0,08 (−0,6) | — |
<!-- fim -->

O movimento das 6 h às 2 h é exagerado em todos os mercados, e é o que se desfaz a seguir. Com tantos testes, só o dos golos da casa fica no limite de ser claro. No resto, o preço anda o que deve.

## Modelos

Regressão logística e boosting, treinados só com o passado e avaliados nos dias (ou épocas) seguintes. R² negativo é pior do que usar a odd.

<!-- tabela:modelos_resultado -->
| Decisão | Aposta | Modelo | Jogos previstos | R² fora do treino | Apostas com valor previsto | ROI delas (95 %) | ROI de todas |
|---|---|---|--:|---|--:|---|--:|
| 6 h antes | vence o favorito | regressão | 2 506 | −0,08 % (−0,24 a +0,07) | 202 | −10,0 % (−15,6 % a +9,1 %) | −8,4 % |
| 6 h antes | vence o favorito | boosting | 2 506 | −0,58 % (−1,08 a −0,06) | 682 | −6,5 % (−13,2 % a +1,4 %) | −8,4 % |
| 6 h antes | empate | regressão | 2 527 | −0,08 % (−0,57 a +0,30) | 562 | −9,0 % (−16,7 % a +1,6 %) | −3,5 % |
| 6 h antes | empate | boosting | 2 527 | −0,26 % (−1,03 a +0,24) | 809 | −1,3 % (−12,8 % a +7,0 %) | −3,5 % |
| 6 h antes | vence o não favorito | regressão | 2 487 | −0,31 % (−0,78 a +0,36) | 53 | +6,6 % (−40,8 % a +50,3 %) | −13,7 % |
| 6 h antes | vence o não favorito | boosting | 2 487 | −0,38 % (−0,95 a +0,13) | 108 | −4,1 % (−18,8 % a +14,6 %) | −13,7 % |
| 6 h antes | favorito no handicap | regressão | 2 549 | −0,03 % (−0,24 a +0,14) | 123 | −16,1 % (−100,0 % a −14,3 %) | −7,9 % |
| 6 h antes | favorito no handicap | boosting | 2 549 | −0,67 % (−1,04 a −0,27) | 585 | −9,1 % (−15,3 % a −1,8 %) | −7,9 % |
| 6 h antes | não favorito no handicap | regressão | 2 549 | −0,03 % (−0,24 a +0,14) | 92 | +16,3 % (+1,2 % a +27,9 %) | −1,0 % |
| 6 h antes | não favorito no handicap | boosting | 2 549 | −0,67 % (−1,04 a −0,27) | 317 | −8,0 % (−17,6 % a −0,6 %) | −1,0 % |
| 6 h antes | Mais golos | regressão | 2 555 | −0,10 % (−0,47 a +0,21) | 205 | +1,5 % (−25,4 % a +11,3 %) | −5,4 % |
| 6 h antes | Mais golos | boosting | 2 555 | −0,25 % (−0,68 a +0,18) | 223 | −6,1 % (−21,8 % a +8,3 %) | −5,4 % |
| 6 h antes | Menos golos | regressão | 2 555 | −0,10 % (−0,47 a +0,21) | 567 | −3,5 % (−11,7 % a +2,7 %) | −3,9 % |
| 6 h antes | Menos golos | boosting | 2 555 | −0,25 % (−0,68 a +0,18) | 655 | −3,5 % (−11,1 % a +9,8 %) | −3,9 % |
| 6 h antes | golos do favorito: Mais | regressão | 2 522 | −0,09 % (−0,27 a +0,15) | 82 | −21,9 % (−39,5 % a −13,0 %) | −7,1 % |
| 6 h antes | golos do favorito: Mais | boosting | 2 522 | −0,35 % (−0,65 a 0,00) | 306 | −10,2 % (−19,9 % a +1,1 %) | −7,1 % |
| 6 h antes | golos do não favorito: Mais | regressão | 2 492 | −0,23 % (−0,51 a 0,00) | 119 | −4,4 % (−26,4 % a +9,7 %) | −3,8 % |
| 6 h antes | golos do não favorito: Mais | boosting | 2 492 | −0,48 % (−0,93 a −0,15) | 175 | −4,4 % (−17,5 % a +6,2 %) | −3,8 % |
| 2 h antes | vence o favorito | regressão | 2 556 | +0,08 % (−0,03 a +0,22) | 56 | −2,1 % (−18,4 % a +40,3 %) | −8,9 % |
| 2 h antes | vence o favorito | boosting | 2 556 | −0,59 % (−0,95 a −0,19) | 643 | −7,4 % (−15,4 % a +0,2 %) | −8,9 % |
| 2 h antes | empate | regressão | 2 581 | +0,01 % (−0,32 a +0,24) | 225 | +2,4 % (−17,8 % a +25,4 %) | −4,2 % |
| 2 h antes | empate | boosting | 2 581 | −0,19 % (−0,97 a +0,35) | 733 | −2,3 % (−15,1 % a +8,3 %) | −4,2 % |
| 2 h antes | vence o não favorito | regressão | 2 539 | −0,06 % (−0,27 a +0,16) | 3 | — (poucas) | −12,1 % |
| 2 h antes | vence o não favorito | boosting | 2 539 | −0,27 % (−0,67 a +0,17) | 156 | −5,8 % (−29,9 % a +27,5 %) | −12,1 % |
| 2 h antes | favorito no handicap | regressão | 2 995 | 0,00 % (−0,24 a +0,22) | 64 | −10,9 % (−87,5 % a −5,8 %) | −8,1 % |
| 2 h antes | favorito no handicap | boosting | 2 995 | −0,56 % (−0,88 a −0,16) | 490 | −8,9 % (−19,3 % a −2,6 %) | −8,1 % |
| 2 h antes | não favorito no handicap | regressão | 2 995 | 0,00 % (−0,24 a +0,22) | 188 | −5,0 % (−12,5 % a +4,4 %) | −1,4 % |
| 2 h antes | não favorito no handicap | boosting | 2 995 | −0,56 % (−0,88 a −0,16) | 464 | −2,7 % (−8,5 % a +3,3 %) | −1,4 % |
| 2 h antes | Mais golos | regressão | 3 001 | −0,16 % (−0,34 a +0,07) | 37 | −16,6 % (−79,4 % a −7,8 %) | −5,1 % |
| 2 h antes | Mais golos | boosting | 3 001 | −0,16 % (−0,73 a +0,51) | 442 | −4,5 % (−13,8 % a +4,5 %) | −5,1 % |
| 2 h antes | Menos golos | regressão | 3 001 | −0,16 % (−0,34 a +0,07) | 190 | −9,5 % (−24,0 % a +4,1 %) | −4,8 % |
| 2 h antes | Menos golos | boosting | 3 001 | −0,16 % (−0,73 a +0,51) | 730 | −3,7 % (−11,8 % a +8,9 %) | −4,8 % |
| 2 h antes | golos do favorito: Mais | regressão | 2 946 | −0,04 % (−0,36 a +0,24) | 4 | — (poucas) | −8,2 % |
| 2 h antes | golos do favorito: Mais | boosting | 2 946 | −0,45 % (−0,86 a −0,03) | 364 | −12,0 % (−19,4 % a −5,8 %) | −8,2 % |
| 2 h antes | golos do não favorito: Mais | regressão | 2 932 | −0,09 % (−0,27 a +0,11) | 208 | −3,9 % (−15,1 % a +0,2 %) | −3,2 % |
| 2 h antes | golos do não favorito: Mais | boosting | 2 932 | −0,41 % (−0,86 a 0,00) | 361 | −5,2 % (−13,2 % a +4,7 %) | −3,2 % |
| início | vence o favorito | regressão | 1 707 | +0,18 % (−0,08 a +0,48) | 0 | — (poucas) | −10,3 % |
| início | vence o favorito | boosting | 1 707 | −0,02 % (−0,50 a +0,55) | 178 | −3,3 % (−14,3 % a +11,7 %) | −10,3 % |
| início | empate | regressão | 1 726 | −0,12 % (−0,85 a +0,47) | 876 | −7,8 % (−19,1 % a +3,3 %) | −6,2 % |
| início | empate | boosting | 1 726 | −0,17 % (−1,06 a +0,47) | 710 | −5,8 % (−17,8 % a +6,6 %) | −6,2 % |
| início | vence o não favorito | regressão | 1 697 | −0,63 % (−0,95 a −0,26) | 17 | — (poucas) | −5,9 % |
| início | vence o não favorito | boosting | 1 697 | −1,13 % (−1,63 a −0,56) | 91 | −19,8 % (−51,4 % a +17,8 %) | −5,9 % |
| início | favorito no handicap | regressão | 2 062 | +0,17 % (−0,02 a +0,40) | 8 | — (poucas) | −9,7 % |
| início | favorito no handicap | boosting | 2 062 | −0,25 % (−0,73 a +0,14) | 205 | −8,8 % (−23,9 % a +0,5 %) | −9,7 % |
| início | não favorito no handicap | regressão | 2 062 | +0,17 % (−0,02 a +0,40) | 248 | +1,3 % (−9,5 % a +15,6 %) | +0,5 % |
| início | não favorito no handicap | boosting | 2 062 | −0,25 % (−0,73 a +0,14) | 483 | +1,8 % (−6,3 % a +9,6 %) | +0,5 % |
| início | Mais golos | regressão | 2 068 | −0,04 % (−0,17 a +0,13) | 29 | — (poucas) | −6,0 % |
| início | Mais golos | boosting | 2 068 | −0,02 % (−0,63 a +0,50) | 280 | −6,3 % (−22,9 % a +4,7 %) | −6,0 % |
| início | Menos golos | regressão | 2 068 | −0,04 % (−0,17 a +0,13) | 68 | −18,4 % (−39,9 % a −0,2 %) | −3,0 % |
| início | Menos golos | boosting | 2 068 | −0,02 % (−0,63 a +0,50) | 436 | +3,5 % (−3,2 % a +8,7 %) | −3,0 % |
| início | golos do favorito: Mais | regressão | 2 042 | +0,09 % (−0,06 a +0,25) | 25 | — (poucas) | −9,8 % |
| início | golos do favorito: Mais | boosting | 2 042 | −0,32 % (−0,56 a +0,01) | 232 | −4,8 % (−19,4 % a +6,7 %) | −9,8 % |
| início | golos do não favorito: Mais | regressão | 2 043 | −0,11 % (−0,41 a +0,10) | 91 | −10,0 % (−25,6 % a +9,8 %) | −4,1 % |
| início | golos do não favorito: Mais | boosting | 2 043 | −0,22 % (−0,86 a +0,16) | 328 | −7,7 % (−19,6 % a +1,4 %) | −4,1 % |
| Europa, sexta ou terça | vence o favorito | regressão | 36 087 | +0,03 % (−0,01 a +0,06) | 1 663 | −2,3 % (−6,1 % a +1,5 %) | −4,3 % |
| Europa, sexta ou terça | vence o favorito | boosting | 36 087 | −0,13 % (−0,22 a −0,04) | 5 862 | −1,7 % (−3,9 % a +0,6 %) | −4,3 % |
| Europa, sexta ou terça | empate | regressão | 36 087 | +0,04 % (−0,01 a +0,09) | 4 264 | +4,2 % (−0,9 % a +8,9 %) | −5,5 % |
| Europa, sexta ou terça | empate | boosting | 36 087 | −0,10 % (−0,20 a 0,00) | 10 137 | −1,5 % (−4,4 % a +1,4 %) | −5,5 % |
| Europa, sexta ou terça | vence o não favorito | regressão | 36 087 | +0,08 % (+0,04 a +0,12) | 578 | +24,1 % (+4,5 % a +42,8 %) | −13,3 % |
| Europa, sexta ou terça | vence o não favorito | boosting | 36 087 | −0,09 % (−0,18 a −0,01) | 4 177 | −5,6 % (−11,3 % a +0,1 %) | −13,3 % |
| Europa, sexta ou terça | favorito no handicap | regressão | 36 011 | +0,03 % (0,00 a +0,07) | 1 113 | +0,6 % (−4,6 % a +5,8 %) | −2,9 % |
| Europa, sexta ou terça | favorito no handicap | boosting | 36 011 | −0,04 % (−0,13 a +0,04) | 7 861 | 0,0 % (−1,9 % a +1,9 %) | −2,9 % |
| Europa, sexta ou terça | não favorito no handicap | regressão | 36 011 | +0,03 % (0,00 a +0,07) | 1 092 | 0,0 % (−5,4 % a +5,6 %) | −3,5 % |
| Europa, sexta ou terça | não favorito no handicap | boosting | 36 011 | −0,04 % (−0,13 a +0,04) | 7 038 | −1,2 % (−3,2 % a +0,9 %) | −3,5 % |
| Europa, sexta ou terça | Mais de 2,5 | regressão | 36 084 | −0,01 % (−0,05 a +0,02) | 222 | −14,6 % (−25,8 % a −4,3 %) | −4,3 % |
| Europa, sexta ou terça | Mais de 2,5 | boosting | 36 084 | −0,27 % (−0,39 a −0,14) | 4 420 | −2,5 % (−4,9 % a 0,0 %) | −4,3 % |
| Europa, sexta ou terça | Menos de 2,5 | regressão | 36 084 | −0,01 % (−0,05 a +0,02) | 175 | −2,5 % (−16,6 % a +10,7 %) | −6,6 % |
| Europa, sexta ou terça | Menos de 2,5 | boosting | 36 084 | −0,27 % (−0,39 a −0,14) | 6 527 | −6,0 % (−8,6 % a −3,4 %) | −6,6 % |
| Europa, fecho | vence o favorito | regressão | 36 243 | +0,01 % (−0,02 a +0,04) | 1 745 | −1,6 % (−5,3 % a +1,9 %) | −4,1 % |
| Europa, fecho | vence o favorito | boosting | 36 243 | −0,18 % (−0,27 a −0,09) | 5 317 | −3,6 % (−6,2 % a −1,2 %) | −4,1 % |
| Europa, fecho | empate | regressão | 36 243 | +0,03 % (−0,01 a +0,07) | 3 968 | +4,3 % (−0,7 % a +9,5 %) | −5,7 % |
| Europa, fecho | empate | boosting | 36 243 | −0,08 % (−0,16 a 0,00) | 7 694 | −1,8 % (−5,4 % a +1,6 %) | −5,7 % |
| Europa, fecho | vence o não favorito | regressão | 36 239 | +0,06 % (+0,02 a +0,10) | 538 | −6,7 % (−21,9 % a +10,0 %) | −13,7 % |
| Europa, fecho | vence o não favorito | boosting | 36 239 | −0,17 % (−0,26 a −0,09) | 3 888 | −11,4 % (−16,7 % a −6,3 %) | −13,7 % |
| Europa, fecho | favorito no handicap | regressão | 36 223 | 0,00 % (−0,02 a +0,03) | 1 257 | +3,9 % (−1,1 % a +8,9 %) | −2,9 % |
| Europa, fecho | favorito no handicap | boosting | 36 223 | −0,17 % (−0,27 a −0,08) | 6 998 | −2,6 % (−4,6 % a −0,6 %) | −2,9 % |
| Europa, fecho | não favorito no handicap | regressão | 36 223 | 0,00 % (−0,02 a +0,03) | 2 042 | +1,4 % (−2,5 % a +5,3 %) | −3,4 % |
| Europa, fecho | não favorito no handicap | boosting | 36 223 | −0,17 % (−0,27 a −0,08) | 9 623 | −2,0 % (−3,8 % a −0,2 %) | −3,4 % |
| Europa, fecho | Mais de 2,5 | regressão | 36 235 | −0,01 % (−0,05 a +0,03) | 337 | +1,2 % (−8,1 % a +10,4 %) | −3,9 % |
| Europa, fecho | Mais de 2,5 | boosting | 36 235 | −0,22 % (−0,31 a −0,12) | 3 249 | −2,1 % (−5,3 % a +1,1 %) | −3,9 % |
| Europa, fecho | Menos de 2,5 | regressão | 36 235 | −0,01 % (−0,05 a +0,03) | 248 | +5,4 % (−6,7 % a +16,7 %) | −7,0 % |
| Europa, fecho | Menos de 2,5 | boosting | 36 235 | −0,22 % (−0,31 a −0,12) | 4 896 | −6,1 % (−8,8 % a −3,4 %) | −7,0 % |
<!-- fim -->

Nenhum modelo prevê o resultado melhor do que a odd de forma clara. São muitas linhas: duas ou três com intervalo positivo é o que o acaso dá.

<!-- tabela:modelos_movimento -->
| Decisão | Até | Aposta | Modelo | Jogos previstos | R² fora do treino | 10 % com maior previsão: movimento | valor à odd da hora (95 %) | valor de todas |
|---|---|---|---|--:|---|--:|---|--:|
| 6 h antes | 2 h antes | vence o favorito | regressão | 4 136 | +0,2 % (−0,3 a +0,6) | +0,07 pp | −4,6 % (−5,1 a −4,2) | −4,8 % |
| 6 h antes | 2 h antes | vence o favorito | boosting | 4 136 | −0,6 % (−1,8 a +0,5) | +0,09 pp | −4,8 % (−5,3 a −4,4) | −4,8 % |
| 6 h antes | 2 h antes | empate | regressão | 4 185 | +0,1 % (−0,5 a +0,6) | +0,04 pp | −9,8 % (−11,7 a −8,6) | −11,3 % |
| 6 h antes | 2 h antes | empate | boosting | 4 185 | −0,7 % (−1,7 a +0,3) | +0,15 pp | −12,8 % (−14,2 a −11,3) | −11,3 % |
| 6 h antes | 2 h antes | vence o não favorito | regressão | 4 109 | +0,1 % (−0,3 a +0,6) | +0,17 pp | −21,2 % (−22,4 a −19,5) | −11,7 % |
| 6 h antes | 2 h antes | vence o não favorito | boosting | 4 109 | −0,9 % (−2,1 a +0,3) | +0,08 pp | −16,7 % (−19,4 a −14,8) | −11,7 % |
| 6 h antes | 2 h antes | favorito no handicap | regressão | 4 274 | −0,1 % (−0,4 a +0,3) | +0,07 pp | −5,8 % (−6,2 a −5,2) | −5,4 % |
| 6 h antes | 2 h antes | favorito no handicap | boosting | 4 274 | −1,2 % (−2,4 a +0,1) | −0,19 pp | −6,2 % (−6,7 a −5,6) | −5,4 % |
| 6 h antes | 2 h antes | não favorito no handicap | regressão | 4 274 | −0,1 % (−0,4 a +0,3) | +0,07 pp | −5,8 % (−6,8 a −4,8) | −5,6 % |
| 6 h antes | 2 h antes | não favorito no handicap | boosting | 4 274 | −1,2 % (−2,4 a +0,1) | +0,05 pp | −7,0 % (−8,0 a −6,1) | −5,6 % |
| 6 h antes | 2 h antes | Mais golos | regressão | 4 285 | −0,1 % (−0,6 a +0,4) | +0,01 pp | −6,0 % (−6,5 a −5,3) | −5,6 % |
| 6 h antes | 2 h antes | Mais golos | boosting | 4 285 | −0,8 % (−1,7 a +0,1) | +0,17 pp | −5,9 % (−6,5 a −5,3) | −5,6 % |
| 6 h antes | 2 h antes | Menos golos | regressão | 4 285 | −0,1 % (−0,6 a +0,4) | +0,10 pp | −5,3 % (−6,1 a −4,7) | −5,6 % |
| 6 h antes | 2 h antes | Menos golos | boosting | 4 285 | −0,8 % (−1,7 a +0,1) | +0,06 pp | −6,3 % (−6,7 a −5,7) | −5,6 % |
| 6 h antes | 2 h antes | golos do favorito: Mais | regressão | 4 206 | +0,1 % (−0,5 a +0,8) | +0,12 pp | −6,7 % (−7,2 a −6,2) | −6,6 % |
| 6 h antes | 2 h antes | golos do favorito: Mais | boosting | 4 206 | −1,1 % (−2,1 a +0,2) | +0,09 pp | −7,1 % (−7,7 a −6,7) | −6,6 % |
| 6 h antes | 2 h antes | golos do não favorito: Mais | regressão | 4 134 | +0,4 % (+0,1 a +0,8) | +0,12 pp | −6,0 % (−6,8 a −5,6) | −6,6 % |
| 6 h antes | 2 h antes | golos do não favorito: Mais | boosting | 4 134 | +0,4 % (−0,7 a +1,5) | +0,26 pp | −6,7 % (−7,3 a −6,2) | −6,6 % |
| 6 h antes | início | vence o favorito | regressão | 2 190 | +0,3 % (+0,1 a +0,5) | +0,52 pp | −3,2 % (−3,9 a −2,6) | −4,6 % |
| 6 h antes | início | vence o favorito | boosting | 2 190 | −0,2 % (−1,4 a +1,4) | +1,06 pp | −2,9 % (−3,8 a −0,9) | −4,6 % |
| 6 h antes | início | empate | regressão | 2 218 | +0,3 % (−0,1 a +0,9) | +0,19 pp | −13,3 % (−15,4 a −10,2) | −11,7 % |
| 6 h antes | início | empate | boosting | 2 218 | +0,5 % (−0,7 a +1,8) | +0,03 pp | −14,8 % (−16,6 a −12,1) | −11,7 % |
| 6 h antes | início | vence o não favorito | regressão | 2 179 | +0,4 % (+0,2 a +0,7) | −0,02 pp | −12,9 % (−15,0 a −9,4) | −12,9 % |
| 6 h antes | início | vence o não favorito | boosting | 2 179 | −0,4 % (−1,3 a +0,9) | −0,03 pp | −12,9 % (−14,2 a −10,8) | −12,9 % |
| 6 h antes | início | favorito no handicap | regressão | 2 252 | +0,2 % (0,0 a +0,6) | +0,53 pp | −4,3 % (−5,0 a −2,9) | −5,1 % |
| 6 h antes | início | favorito no handicap | boosting | 2 252 | −0,4 % (−1,8 a +1,7) | +0,87 pp | −3,9 % (−5,4 a −1,4) | −5,1 % |
| 6 h antes | início | não favorito no handicap | regressão | 2 252 | +0,2 % (0,0 a +0,6) | +0,09 pp | −6,0 % (−7,5 a −4,7) | −6,2 % |
| 6 h antes | início | não favorito no handicap | boosting | 2 252 | −0,4 % (−1,8 a +1,7) | +0,02 pp | −7,0 % (−8,1 a −5,9) | −6,2 % |
| 6 h antes | início | Mais golos | regressão | 2 260 | +1,9 % (+1,1 a +3,3) | +0,92 pp | −4,4 % (−5,0 a −3,4) | −5,4 % |
| 6 h antes | início | Mais golos | boosting | 2 260 | +2,1 % (+0,8 a +4,1) | +1,96 pp | −2,6 % (−3,4 a −1,1) | −5,4 % |
| 6 h antes | início | Menos golos | regressão | 2 260 | +1,9 % (+1,1 a +3,3) | +0,63 pp | −4,1 % (−4,5 a −3,4) | −6,0 % |
| 6 h antes | início | Menos golos | boosting | 2 260 | +2,1 % (+0,8 a +4,1) | −0,06 pp | −6,2 % (−7,0 a −5,6) | −6,0 % |
| 6 h antes | início | golos do favorito: Mais | regressão | 2 229 | +0,6 % (+0,3 a +1,1) | +0,82 pp | −5,4 % (−6,3 a −4,4) | −6,2 % |
| 6 h antes | início | golos do favorito: Mais | boosting | 2 229 | +0,6 % (−0,6 a +2,3) | +1,46 pp | −4,2 % (−5,8 a −2,5) | −6,2 % |
| 6 h antes | início | golos do não favorito: Mais | regressão | 2 200 | +1,0 % (+0,3 a +2,1) | +0,35 pp | −5,9 % (−6,4 a −5,1) | −6,8 % |
| 6 h antes | início | golos do não favorito: Mais | boosting | 2 200 | +0,7 % (−0,7 a +2,8) | +0,25 pp | −6,7 % (−7,4 a −5,9) | −6,8 % |
| 2 h antes | início | vence o favorito | regressão | 2 389 | +0,4 % (−0,3 a +1,0) | +0,49 pp | −4,4 % (−5,2 a −3,7) | −4,9 % |
| 2 h antes | início | vence o favorito | boosting | 2 389 | −0,5 % (−2,6 a +1,1) | +0,63 pp | −4,4 % (−5,6 a −3,1) | −4,9 % |
| 2 h antes | início | empate | regressão | 2 431 | +0,5 % (−0,1 a +1,1) | +0,06 pp | −10,3 % (−12,5 a −8,9) | −12,1 % |
| 2 h antes | início | empate | boosting | 2 431 | −0,1 % (−1,3 a +1,0) | +0,10 pp | −11,2 % (−12,6 a −9,9) | −12,1 % |
| 2 h antes | início | vence o não favorito | regressão | 2 382 | +0,4 % (−0,3 a +1,1) | −0,09 pp | −12,7 % (−15,5 a −10,3) | −13,0 % |
| 2 h antes | início | vence o não favorito | boosting | 2 382 | −0,4 % (−2,4 a +1,0) | −0,13 pp | −13,2 % (−15,5 a −11,4) | −13,0 % |
| 2 h antes | início | favorito no handicap | regressão | 2 883 | +1,5 % (+0,6 a +2,6) | +1,13 pp | −4,9 % (−6,6 a −3,4) | −5,3 % |
| 2 h antes | início | favorito no handicap | boosting | 2 883 | +1,2 % (−1,0 a +3,3) | +1,34 pp | −4,8 % (−6,7 a −2,9) | −5,3 % |
| 2 h antes | início | não favorito no handicap | regressão | 2 883 | +1,5 % (+0,6 a +2,6) | +0,33 pp | −4,5 % (−5,8 a −3,9) | −7,0 % |
| 2 h antes | início | não favorito no handicap | boosting | 2 883 | +1,2 % (−1,0 a +3,3) | −0,20 pp | −7,0 % (−8,4 a −6,0) | −7,0 % |
| 2 h antes | início | Mais golos | regressão | 2 890 | +3,5 % (+1,2 a +5,9) | +1,73 pp | −4,2 % (−5,5 a −3,1) | −5,6 % |
| 2 h antes | início | Mais golos | boosting | 2 890 | +5,9 % (+2,9 a +8,6) | +2,21 pp | −3,5 % (−4,7 a −2,3) | −5,6 % |
| 2 h antes | início | Menos golos | regressão | 2 890 | +3,5 % (+1,2 a +5,9) | +0,29 pp | −4,8 % (−5,4 a −3,5) | −7,0 % |
| 2 h antes | início | Menos golos | boosting | 2 890 | +5,9 % (+2,9 a +8,6) | +0,08 pp | −6,2 % (−7,4 a −5,3) | −7,0 % |
| 2 h antes | início | golos do favorito: Mais | regressão | 2 831 | +2,3 % (+1,2 a +3,4) | +1,18 pp | −6,2 % (−7,4 a −5,1) | −6,4 % |
| 2 h antes | início | golos do favorito: Mais | boosting | 2 831 | +3,2 % (−0,2 a +6,0) | +1,90 pp | −5,0 % (−6,7 a −3,3) | −6,4 % |
| 2 h antes | início | golos do não favorito: Mais | regressão | 2 820 | +1,1 % (+0,1 a +2,3) | +0,53 pp | −6,2 % (−6,8 a −5,5) | −7,1 % |
| 2 h antes | início | golos do não favorito: Mais | boosting | 2 820 | +0,2 % (−1,5 a +2,3) | +0,33 pp | −7,6 % (−8,5 a −6,5) | −7,1 % |
| Europa, sexta ou terça | fecho | vence o favorito | regressão | 36 077 | +0,9 % (+0,5 a +1,3) | +0,60 pp | −3,2 % (−3,5 a −3,0) | −4,6 % |
| Europa, sexta ou terça | fecho | vence o favorito | boosting | 36 077 | +1,4 % (+1,0 a +1,7) | +0,62 pp | −3,1 % (−3,4 a −2,9) | −4,6 % |
| Europa, sexta ou terça | fecho | empate | regressão | 36 077 | +8,2 % (+7,3 a +9,0) | +0,69 pp | −4,5 % (−4,7 a −4,2) | −7,7 % |
| Europa, sexta ou terça | fecho | empate | boosting | 36 077 | +8,3 % (+7,5 a +9,0) | +0,69 pp | −4,2 % (−4,5 a −4,0) | −7,7 % |
| Europa, sexta ou terça | fecho | vence o não favorito | regressão | 36 077 | +1,3 % (+0,9 a +1,8) | +0,26 pp | −9,8 % (−10,3 a −9,2) | −8,8 % |
| Europa, sexta ou terça | fecho | vence o não favorito | boosting | 36 077 | +1,9 % (+1,5 a +2,3) | +0,32 pp | −7,4 % (−7,8 a −6,9) | −8,8 % |
| Europa, sexta ou terça | fecho | favorito no handicap | regressão | 36 007 | +0,6 % (+0,2 a +1,0) | +0,68 pp | −3,0 % (−3,3 a −2,7) | −3,6 % |
| Europa, sexta ou terça | fecho | favorito no handicap | boosting | 36 007 | +1,1 % (+0,7 a +1,5) | +0,71 pp | −2,8 % (−3,1 a −2,5) | −3,6 % |
| Europa, sexta ou terça | fecho | não favorito no handicap | regressão | 36 007 | +0,6 % (+0,2 a +1,0) | +0,64 pp | −3,1 % (−3,3 a −2,8) | −3,7 % |
| Europa, sexta ou terça | fecho | não favorito no handicap | boosting | 36 007 | +1,1 % (+0,7 a +1,5) | +0,77 pp | −2,6 % (−2,8 a −2,3) | −3,7 % |
| Europa, sexta ou terça | fecho | Mais de 2,5 | regressão | 36 078 | +3,9 % (+3,3 a +4,5) | +0,94 pp | −3,1 % (−3,3 a −2,9) | −5,5 % |
| Europa, sexta ou terça | fecho | Mais de 2,5 | boosting | 36 078 | +5,8 % (+5,1 a +6,6) | +1,20 pp | −2,5 % (−2,8 a −2,3) | −5,5 % |
| Europa, sexta ou terça | fecho | Menos de 2,5 | regressão | 36 078 | +3,9 % (+3,3 a +4,5) | +0,99 pp | −3,7 % (−3,9 a −3,4) | −5,5 % |
| Europa, sexta ou terça | fecho | Menos de 2,5 | boosting | 36 078 | +5,8 % (+5,1 a +6,6) | +1,05 pp | −3,3 % (−3,6 a −3,1) | −5,5 % |
<!-- fim -->

O movimento prevê-se um pouco. Mesmo nos 10 % de jogos com maior previsão, não cobre a margem.

Outros métodos, sobre o resultado:

<!-- tabela:outros_metodos -->
| Método | Testes | No treino | Depois do treino | Menor p corrigido |
|---|--:|---|---|--:|
| melhor folha de cada árvore de decisão (2 a 4 níveis) | 81 | z médio +4,2 | z médio +0,1 | 0,41 |
| perfis de percurso, 6, 10 e 16 grupos | 18 | — | correlação com o treino −0,05 | 0,85 |
| jogos anómalos, o resultado foge à odd? | 15 | — | z entre −1,7 e +1,9 | 0,87 |
| 18 variáveis do percurso, sabido o ponto de chegada | 6 | — | uma só amostra | 0,49 |
<!-- fim -->

As regras das árvores tinham z médio de 4 no treino e zero depois: é o retrato do sobreajuste.

As regras de associação são a própria pesquisa: cada combinação é uma regra «se isto, então esta aposta ganha», com suporte (os jogos), confiança (o acerto) e ganho (o acerto face ao previsto). A ordenação por confiança está em [BACKTEST_REPORT.md](BACKTEST_REPORT.md), em «Escolher pela taxa de acerto».

## O laboratório vê o suficiente?

Plantou-se uma vantagem verdadeira num mundo sorteado e contou-se quantas vezes o percurso completo a encontrou:

<!-- tabela:poder -->
| Estudo | Vantagem verdadeira plantada | ROI verdadeiro | Jogos do padrão no treino | Encontrada na validação | Confirmada no teste |
|---|--:|--:|--:|--:|--:|
| Europa, sexta ou terça | +2 pp | 0 % | 2293 | 0 % | 0 % |
| Europa, sexta ou terça | +3 pp | +3 % | 2133 | 5 % | 5 % |
| Europa, sexta ou terça | +4 pp | +7 % | 2016 | 30 % | 20 % |
| Europa, sexta ou terça | +6 pp | +10 % | 2066 | 55 % | 40 % |
| Europa, sexta ou terça | +2 pp | 0 % | 4108 | 0 % | 0 % |
| Europa, sexta ou terça | +3 pp | +2 % | 4000 | 10 % | 5 % |
| Europa, sexta ou terça | +4 pp | +5 % | 4105 | 45 % | 35 % |
| Europa, sexta ou terça | +6 pp | +13 % | 3766 | 90 % | 75 % |
| Goal-ROI, 2 h antes | +4 pp | +3 % | 181 | 0 % | 0 % |
| Goal-ROI, 2 h antes | +6 pp | +8 % | 167 | 0 % | 0 % |
| Goal-ROI, 2 h antes | +8 pp | +11 % | 179 | 0 % | 0 % |
| Goal-ROI, 2 h antes | +10 pp | +15 % | 187 | 2 % | 0 % |
| Goal-ROI, 2 h antes | +14 pp | +26 % | 177 | 8 % | 5 % |
| Goal-ROI, 2 h antes | +4 pp | +2 % | 367 | 0 % | 0 % |
| Goal-ROI, 2 h antes | +6 pp | +7 % | 319 | 0 % | 0 % |
| Goal-ROI, 2 h antes | +8 pp | +13 % | 316 | 8 % | 5 % |
| Goal-ROI, 2 h antes | +10 pp | +16 % | 338 | 12 % | 12 % |
| Goal-ROI, 2 h antes | +14 pp | +29 % | 345 | 38 % | 35 % |
<!-- fim -->

É o limite mais importante de tudo isto.

- **Com os jogos do Goal-ROI, a pesquisa quase não vê.** Uma vantagem real de 6 pontos nunca foi encontrada, e uma de 14 só em 8 a 38 % das vezes. Não encontrar não prova que não exista.
- **Na Europa vê melhor.** Apanha 45 % das vantagens de 4 pontos e 90 % das de 6, quando o grupo tem 12 a 30 % dos jogos.

O que cada tamanho de amostra deixa ver, numa só hipótese escrita antes, a odd 1,90:

<!-- tabela:detectavel -->
| Apostas | Vantagem mínima que se vê | ROI correspondente |
|--:|--:|--:|
| 100 | +16,7 pp | +26,7 % |
| 250 | +10,6 pp | +15,1 % |
| 500 | +7,5 pp | +9,2 % |
| 1 000 | +5,3 pp | +5,0 % |
| 2 500 | +3,3 pp | +1,3 % |
| 5 000 | +2,4 pp | −0,5 % |
| 10 000 | +1,7 pp | −1,8 % |
<!-- fim -->

É por isso que vale mais escrever uma hipótese antes e esperar por jogos novos do que procurar em mais combinações.

Outros controlos:

- **Fugas de informação.** Baralhou-se tudo o que é posterior à hora da decisão e refizeram-se as variáveis. Nenhuma mudou, às 6 h nem às 2 h.
- **Jogos repetidos.** Zero pares com a mesma hora e os mesmos preços em três mercados.
- **Repetição.** A base foi refeita do zero, a partir do GitHub, e saiu igual valor a valor. Quatro experiências e a comparação de casas, corridas outra vez sobre ela, deram os mesmos números em todos os campos.
- **Segunda via.** Os resultados principais foram refeitos com outro código, a partir dos ficheiros em bruto: ver o fim de [BACKTEST_REPORT.md](BACKTEST_REPORT.md).

## Limites

- A validação e o teste já tinham sido abertos nos ensaios (`EXPERIMENT_LOG.csv`). Os limiares não mudaram depois, mas a prova limpa só existe em jogos a partir de 29/12/2026.
- O Goal-ROI tem mês e meio de uma época, quase só ligas pequenas. A Europa tem outras ligas e só dois instantes sem hora.
- Os z do movimento tratam os jogos como independentes; o ataque «um dia, um caso» corrige-o.
- Combinações com menos de 80 jogos no treino (160 na Europa) não foram avaliadas. São contadas no registo, não testadas.
