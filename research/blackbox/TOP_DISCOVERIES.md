# O que se descobriu

Corrida de 29/12/2026. 9 337 jogos do Goal-ROI, 49 146 jogos europeus, 99 997 130 combinações avaliadas.

- **Nenhum movimento das odds dá lucro sozinho.** Nenhuma combinação que prevê o resultado se confirmou nos jogos seguintes.
- **O único caminho com valor medido não usa movimentos: comparar casas.** Quando a melhor odd do mercado paga mais 2 % do que o preço justo da Pinnacle da mesma tarde, a odd apanhada vale mais 2,5 % do que o preço justo no fecho.
- **As odds mexem-se de forma previsível nas últimas 2 horas**, mas cerca de 1 ponto, e a margem custa mais do que isso.
- **O alerta do Telegram não está provado.** No Goal-ROI corre bem em 55 jogos; na Europa a mesma ideia perde 9 % em 1 239.

## Por ordem de interesse

| | Descoberta | Classe | Prova | Dá lucro? |
|---|---|---|---|---|
| 1 | Apostar na casa que paga acima do preço justo da Pinnacle | PROMISING | 15 719 apostas em sete épocas; valor no fecho +2,5 % (+2,3 a +2,6), positivo em todas; resiste a 11 de 14 ataques | ROI +2,4 % (+0,2 a +4,7) com a melhor odd do mercado; numa só casa, por provar |
| 2 | Com favorito forte, Mais golos encurta nas últimas 2 h | ROBUST | +1,1 pp em 875 jogos novos; repete-se na Europa, +0,5 pp em 8 929 | não: o valor à odd das 2 h é −4,4 % |
| 3 | Quando a Pinnacle discorda da média das casas, a média vai ao encontro dela | VALIDATED | +0,6 pp em 4 538 jogos europeus novos; no Goal-ROI a 1xBet corrige 13 a 19 % da diferença | não por si; é o que faz funcionar o n.º 1 |
| 4 | A margem da Pinnacle desce meio ponto cerca de 1 h 40 antes do início | medido | 3 998 jogos seguidos de 20 em 20 min | poupa, não ganha |
| 5 | O empate sai mais do que a odd diz quando se esperam 2,4 golos ou menos | EXPLORATORY | Europa 31,8 % contra 29,8 % em 10 972 jogos; Goal-ROI 34,8 % contra 31,1 % em 692 | numa só casa, à volta de zero |

Classe é o que o percurso de validação permite dizer ([definições](VALIDATION_REPORT.md)). «Robusto» no n.º 2 fala do movimento da odd, não de dinheiro.

### 1. Comparar casas

A regra é conhecida e não saiu desta pesquisa. O projecto já a tinha medido a 23 e a 25/12; aqui foi posta à prova por períodos, atacada e repetida no Goal-ROI.

- **A favor.** O valor no fecho é positivo no treino, na validação e no teste, nos três mercados e em 17 de 18 ligas depois do treino.
- **Contra.** Está a encolher: +2,9 % em 2019/20, +1,7 % em 2024/25. Em 2025/26 a Pinnacle desta fonte ficou em parte parada e a época não serve para julgar. Um preço 2 % pior do que o publicado apaga tudo. E os resultados depois do treino não chegam para prova: ROI +2,7 % (−2,3 a +7,7).
- **Na prática.** A melhor odd exige conta em dezenas de casas, e as casas limitam quem ganha.
- **Com o que o projecto já recolhe.** A 1xBet paga 2 a 10 % acima do justo da Pinnacle em 6 a 7 % dos jogos. O valor no fecho é positivo, +1,1 % e +2,6 %, mas são 48 e 77 jogos: ainda pode ser zero.

O que torna isto interessante é a rapidez com que se prova. O valor no fecho varia pouco: para confirmar 2 % chegam cerca de 160 apostas. Pelos resultados seriam perto de 40 000.

### 2 e 3. Movimentos que existem

São reais e repetem-se. Nenhum chega para pagar a margem da Pinnacle, que nestas ligas anda entre 5 e 8 %.

A regularidade mais simples de todas: quando o favorito perde força entre as 6 h e as 2 h, cerca de um quarto dessa queda no 1X2 desfaz-se até ao início. Acontece no treino, na validação e no teste. Quando ganha força, não se vê o mesmo.

Os dez primeiros da lista:

<!-- tabela:padroes -->
| N.º | Classe | Quando | A odd que encurta | Jogos depois do treino | Movimento a favor | Valor à odd da hora | Acerto | Previsto pela odd |
|--:|---|---|---|--:|--:|---|--:|--:|
| 1 | ROBUST | vantagem do favorito em golos: acima de 0,99 | Mais golos, linha principal | 875 | +1,13 pp | −4,4 % (−5,1 a −3,7) | 51,2 % | 50,0 % |
| 2 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos E meses desde Agosto: 5 ou menos | Menos de 2,5 | 2 919 | +0,87 pp | −4,6 % (−4,9 a −4,3) | 50,5 % | 50,1 % |
| 3 | VALIDATED | golos esperados: 2,4 a 2,6 E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 901 | +0,91 pp | −3,4 % (−3,8 a −3,1) | 55,9 % | 54,5 % |
| 4 | VALIDATED | probabilidade do empate (%): 27 a 29 E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 957 | +0,92 pp | −3,2 % (−3,6 a −2,9) | 55,4 % | 53,9 % |
| 5 | VALIDATED | meses desde Agosto: 8 ou mais | Mais de 2,5 | 3 863 | +0,69 pp | −3,5 % (−3,9 a −3,2) | 53,2 % | 51,1 % |
| 6 | VALIDATED | Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 4 538 | +0,61 pp | −5,2 % (−5,5 a −4,9) | 50,7 % | 50,3 % |
| 7 | VALIDATED | favorito no handicap da Pinnacle acima da média (golos): -0,013 ou menos | não favorito no handicap principal | 3 841 | +0,49 pp | −3,2 % (−3,5 a −3,0) | 52,0 % | 50,5 % |
| 8 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | Menos de 2,5 | 2 372 | +0,73 pp | −4,5 % (−4,8 a −4,2) | 52,4 % | 52,7 % |
| 9 | VALIDATED | empate na Pinnacle acima da média das casas (pp): +0,34 ou mais E Mais de 2,5 na Pinnacle acima da média das casas (pp): -0,41 ou menos | empate | 2 372 | +0,41 pp | −5,5 % (−5,8 a −5,2) | 27,6 % | 27,2 % |
| 10 | VALIDATED | sequência: golos desce | Mais golos, linha principal | 801 | +0,78 pp | −4,9 % (−5,7 a −4,3) | 52,3 % | 50,0 % |
<!-- fim -->

### 4. A que horas apostar

Para quem já vai apostar por outro motivo:

- não apostar entre as 4 h e as 2 h antes do início, quando a margem está mais alta;
- Mais golos com favorito forte: até 1 h 20 antes. Esperar pelo início custa 0,7 pontos;
- Menos golos com favorito forte: mesmo no início. São 1,5 pontos a mais do que às 2 h.

### 5. O empate em jogos de poucos golos

É uma pista fraca. Não passou a validação normal, falha metade dos ataques e depende do limiar: com 2,3 golos em vez de 2,4, o efeito no Goal-ROI desce de 3,8 para 1,1 pontos. Para confirmar 3 pontos são precisos cerca de 1 844 jogos novos, perto de três meses.

## O que não resultou

| Ideia | O que aconteceu |
|---|---|
| Alerta: Menos de 2,5 cai 12 %, apostar em Mais de 2,5 | Goal-ROI: 55 jogos, 67 % de acerto, ROI +24 % (−12 a +55). Europa: ROI −9 % (−15 a −4), negativo em sete de oito épocas |
| Escolher as condições com mais acerto | os 20 melhores às 2 h, a odds de 1,70 ou mais: 73 % no treino, 58 % depois, quando a odd previa 57 % |
| Repetir a pesquisa e apostar nos melhores padrões | ROI entre −5 e −9 %, parecido com apostar em tudo |
| As dez hipóteses do pedido | nenhuma passa a correcção. H4 não se pode testar: não há odds de ambas marcam |
| A ordem, a velocidade e os recuos do movimento | não acrescentam nada ao ponto de chegada. As três sequências do pedido não batem a odd |
| Duas condições que só juntas dizem alguma coisa | 1 200 995 contrastes. No resultado, nenhuma se confirma. No movimento da odd europeia, quatro, abaixo da margem |
| Regressão, boosting, árvores, perfis de percurso, anomalias | nenhum prevê o resultado melhor do que a odd |

## O que fazer com isto

1. **Guardar, à mesma hora, a odd da Pinnacle e a de uma segunda casa.** É a peça que falta para provar o n.º 1 com as casas que se usam mesmo. Mede-se pelo valor no fecho.
2. **Deixar correr o teste de 100 jogos do alerta** sem subir a aposta.
3. **Escrever antes, contar depois.** Uma ideia nova entra com a regra fechada e só conta em jogos a partir de 29/12/2026. Procurar mais combinações nos mesmos jogos não dá mais prova.
4. **Corrigir a contagem dupla do separador Backtest** e a falta de empates nas taças: ver [DATA_AUDIT.md](DATA_AUDIT.md).

## Limites

- **O laboratório vê mal com esta amostra.** Com os jogos do Goal-ROI, uma vantagem real de 6 pontos num tipo de jogo nunca foi encontrada nas simulações. Não encontrar não prova que não exista.
- Mês e meio de jogos, uma época, quase só ligas pequenas. Só odds antes do jogo.
- A validação e o teste já tinham sido vistos em ensaios. A prova limpa começa a 29/12/2026.
- Na Europa, as odds das várias casas são da mesma tarde, não do mesmo minuto.
