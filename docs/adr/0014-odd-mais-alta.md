# ADR 0014 — Melhorar a previsão: a IA não bate a Pinnacle, a odd mais alta ajuda

**Estado:** proposto (29/12/2026)

**Contexto.** O Nuno pediu para afinar o predictor ao máximo, com IA e computação, e para procurar sempre a odd mais alta.

**IA, medida época a época** (`research/predictor/ia.py`; treina com as épocas anteriores, mede em 2022/23 a 2024/25, 19 916 jogos; no
handicap, só linhas de meio golo, 4 696)
124 medidas por jogo (golos, remates, cantos, cartões, Elo, ataque e defesa, descanso, árbitro, confrontos) e as odds de várias casas.
Ganho sobre a Pinnacle da mesma tarde, em log loss × 10 000:

| | Casa vence | Empate | Fora vence | Mais de 2,5 | Handicap |
|---|---|---|---|---|---|
| Árvores com tudo | −0,4 (−3,1 a +2,1) | 0,0 (−2,1 a +2,2) | +1,9 (−0,1 a +3,9) | +1,1 (−1,0 a +3,1) | −4,9 (−15,8 a +7,0) |
| Conjunto de 6 modelos | −5,7 | +1,1 | −7,4 | −4,9 | −3,8 |
| Rede neuronal | −154 | −50 | −144 | −106 | −24 |
| Odd de fecho da Pinnacle | +27,3 | +7,9 | +24,4 | +21,5 | +5,6 |

- Nenhum modelo passa o critério escrito antes: limite inferior acima de zero. O que melhora mesmo a previsão é uma odd mais recente.
- Um ganho enorme no handicap (+57) era falso: vinha de tirar do alvo as devolvidas e as meias apostas. Só com linhas de meio golo
  desaparece.
- Matriz de resultados exactos que respeita ao mesmo tempo todas as linhas da Pinnacle (máxima entropia, 23 linhas por jogo): escolhida
  até 07/12, ganhou +1,2 (−1,1 a +3,6) de 08 a 29/12. Não passa.
- Métodos quânticos simulados já tinham empatado com os clássicos a 25/12, e o GitHub não tem computadores quânticos.

**Odd mais alta** (`research/predictor/melhor_odd.py`; por jogo, a sugestão que mais paga acima da mínima)

| Épocas | Apostas | Acerto | À odd mais alta | À odd média das casas | Contra o fecho |
|---|---|---|---|---|---|
| 2019/20 a 2022/23 | 13 570 | 55,5 % | +2,5 % (+1,0 a +3,8) | −1,7 % (−3,1 a −0,4) | +1,2 % |
| 2023/24 a 2025/26 | 4 959 | 56,6 % | +2,7 % (+0,2 a +5,3) | −1,4 % (−3,8 a +1,1) | +0,8 % |
| 2026/27, só pela média do mercado | 121 | 62,8 % | +2,7 % (−8,3 a +14,0) | −2,0 % (−12,4 a +8,5) | +1,0 % |

**Decisão**
- A percentagem continua a ser a da Pinnacle sem margem, relida de 20 em 20 minutos até ao jogo. Nenhum modelo de IA entra.
- `melhores_odds.py` lê o `fixtures.csv` do football-data.co.uk (sem chave) e procura as odds acima da mínima. Quando as há, uma mensagem
  no Telegram, no máximo duas por dia, com 12 sugestões no máximo. A mensagem da manhã mostra também a odd mais alta que se conhece.
- Só contam odds vistas há menos de três horas, para se comparar com a Pinnacle da mesma hora.
- A mínima é a da Pinnacle. Nos jogos que a recolha ainda não segue (mais de 26 h) é a da média do mercado, e a mensagem di-lo.
- Tudo o que sai fica registado à odd vista e é liquidado: acertos e lucro ficam na página.

**Limites**
- O ganho é pequeno, e o valor contra o fecho (+0,8 a +1,2 %) aponta para menos do que o ROI medido. Os dados destas épocas já tinham sido
  vistos noutras análises: a prova é o registo daqui para a frente.
- A odd mais alta pode ser de uma casa que o Nuno não usa. Numa múltipla, as odds têm de estar todas acima da mínima na mesma casa.
- O ficheiro sai à terça (até às 13h00) e à sexta (até às 17h00) e só traz o 1X2, o Mais/Menos de 2,5 e um handicap. Não traz a 1xBet.
