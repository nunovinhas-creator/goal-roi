# Registo de decisões de método

A mais recente em cima. Uma decisão tomada depois de ver um resultado diz isso mesmo.

## 25/12/2026, depois de P1 e P2

- **P1 falhou.** Em 17 307 jogos de mais/menos 2,5 e 17 359 de 1X2, juntar o modelo à Pinnacle não melhora a previsão. O modelo de golos e
  remates fica fechado. Nenhuma das versões A a E mostrou ganho.
- **P2 passou pelo critério escrito, no 1X2, mas o resultado não se aguenta.** Visto depois: em 27 % dos jogos a Betfair tinha uma margem
  anormal antes do fecho. Sem esses jogos, ou com a média das casas como referência, o efeito do xG desaparece
  (`resultados/diagnostico_p2.json`). O veredicto registado não se altera; a leitura é que P2 não dá razão para avançar.
- **Falha do protocolo.** A qualidade dos preços da Betfair devia ter sido medida antes de congelar P2, como se fez com os da Pinnacle. O
  próprio registo de decisões já avisava que um preço de entrada com ruído faz passar um teste de movimento.
- **O que fica de útil:** o xG prevê os golos um pouco melhor do que os remates. Mesmo assim, o modelo sozinho continua pior do que o mercado.

## 25/12/2026, depois da afinação e antes de P1

- **Parâmetros no limite da grelha.** A penalização (5) e o peso da forma em B e C (1) ficaram no extremo das opções. A grelha não se
  alarga: estava congelada. Se P1 passar, é um ponto a rever com jogos novos.
- **O que a afinação mostrou, só sobre golos:** misturar remates enquadrados é melhor do que usar só golos; a época inteira prevê melhor
  do que os últimos 10, e os últimos 10 melhor do que os últimos 5; a forma e a separação casa/fora acrescentam muito pouco à época.

## 25/12/2026, antes de qualquer resultado

- **Odds históricas.** Só 2019/20 a 2024/25. O Football-Data avisa que a Pinnacle deixou de ser fiável em 23/07/2025.
- **Épocas de teste já vistas.** A 23/12 um modelo parecido foi medido em 2020/21 a 2025/26. Passar P1 só autoriza continuar; não é prova.
- **Corte temporal.** As odds são de sexta e de terça. Um jogo de domingo não vê os resultados de sábado.
- **A referência é a Pinnacle recalibrada** (c = 0), não a odd em bruto. Sem isto, corrigir a margem parecia mérito do modelo.
- **Afinação pelos golos,** nunca pelas odds nem pelo lucro.
- **A forma é um desvio** face à força da época, encolhido para o neutro. Os últimos 5 e 10 jogos não contam duas vezes.
- **Equipas novas numa divisão** partem da média das que chegaram antes, separadas em «de cima» e «de baixo».
- **Critério 4 não chega sozinho.** Se o preço antes do fecho tiver ruído, qualquer modelo razoável prevê parte da correcção. Viu-se nos
  mundos inventados sem sinal: o critério 4 passava e o critério 1 não. Por isso são precisos os quatro.
- **Mundo inventado corrigido.** Na primeira versão dos testes o mercado conhecia uma fracção fixa da força das equipas, e a referência
  recuperava tudo ao recalibrar. O sinal plantado passou a ser independente do que o mercado sabe. O código do módulo não mudou.
- **Handicap, BTTS e dupla hipótese** não decidem. O handicap é descritivo; os outros dois não têm odd Pinnacle recolhida.
- **P2 decide pelo movimento dos preços,** porque 2 000 jogos não chegam para ver o log loss.
