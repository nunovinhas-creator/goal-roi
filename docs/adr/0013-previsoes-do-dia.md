# ADR 0013 — Previsões do dia: a Pinnacle prevê, o perfil explica

**Estado:** proposto (29/12/2026)

**Contexto.** O Nuno pediu algo que, sabendo que uma equipa marca muito e a outra sofre pouco, diga o que costuma acontecer, em qualquer
mercado; depois pediu que isso lesse os jogos do dia e lhe mandasse a previsão. A decisão de apostar é dele.

**O que se mediu** (45 686 jogos de 18 ligas europeias, football-data, 2019/20 a 23/12/2026)
- O perfil acerta no que diz: na verificação (2025/26 e 2026/27) «Casa vence» a 64 % aconteceu 65 %, «Mais de 2,5» a 54 % aconteceu 55 %.
- A odd prevê melhor. Quando o perfil dizia mais do que a odd (27 053 apostas desde 2023/24): perfil 38,6 %, odd 29,5 %, aconteceu 29,0 %.
  ROI −12,1 % à odd média.
- Pela Pinnacle sem margem, na odd de 6 h antes, em 2 960 jogos da recolha própria já terminados (08 a 29/12/2026, todas as ligas):

  | Mercado | Sugestões | Previa | Aconteceu |
  |---|---|---|---|
  | Golos | 2 947 | 64,8 % | 65,7 % (±1,7) |
  | Handicap (sem as devolvidas) | 1 965 | 65,8 % | 65,0 % (±2,1) |
  | 1X2 | 1 116 | 58,5 % | 57,2 % (±2,9) |
  | Ambas marcam (estimada) | 2 756 | 57,1 % | 56,7 % (±1,9) |

- Ambas marcam não tem odd na recolha. P(casa marca) × P(fora marca), com os golos esperados tirados do 1X2 e do Mais de 2,5, ficava curta
  2 a 3 pontos. Com a correcção logística (0,073; 0,921), ajustada até 2022/23, acerta em 15 832 jogos posteriores: diz 54,1 %, acontece 54,5 %.
- Em 15 499 jogos europeus desde 2023/24, o perfil a confirmar a odd não acrescentou acerto.

**Decisão**
- A percentagem que se envia é a da Pinnacle sem margem. O perfil aparece ao lado, na página, com o nome dele.
- Quatro mercados: golos, handicap, ambas marcam e 1X2. No máximo uma sugestão de cada por jogo, a mais provável com odd mínima de 1,40
  (pedido do Nuno, 29/12) e com 50 % ou mais. No 1X2 só o favorito.
- As sugestões de um jogo não se contradizem: o handicap fica do lado do favorito do 1X2 e tem de haver um resultado em que todas acertam.
- Handicap só em linhas inteiras e meias até 1,5. O −0,5 é o mesmo que vencer e fica no 1X2. As linhas de quarto ficam de fora.
  O 0 e o +0,5 saem do 1X2 quando a Pinnacle não os oferece.
- Odd mínima = 1 / probabilidade. «Ambas marcam» vai sempre marcada como estimada: não se apresenta como odd da Pinnacle.
- Uma mensagem por dia, na primeira recolha depois das 09:00 de Lisboa, pelas duas fases do ADR 0004.
- Há sempre mensagem (pedido do Nuno, 31/12/2026, depois de um dia sem jogos das 18 ligas ter parecido uma avaria). Sem jogos dessas ligas
  saem os das outras, assim identificados, com o nome da liga e sem perfil; a medição acima já era de todas as ligas. O que acontece a essas
  sugestões conta-se à parte. Sem jogo nenhum, depois das 10:00 sai uma linha a dizê-lo. A página mostra sempre a data de hoje.
- Corre dentro do `pinnapi-live`: não gasta pedidos, não precisa de chaves novas, nem de workflow ou ramo novos. Os perfis vêm uma vez por dia
  dos CSV públicos do football-data.co.uk (36 ficheiros). Se falharem, ficam os anteriores; sem nenhuns, a previsão sai só com a Pinnacle.
- Conta-se o que aconteceu a cada sugestão, por mercado, para se ver se a percentagem é verdadeira.

**Rejeitado.** Usar o perfil como previsão, ou para dizer que uma odd está alta: perde dinheiro. Juntar as duas percentagens numa só: escondia
a diferença sem acertar mais.

**Consequências.** Mais cerca de 60 kB no estado. Dias com mais de 21 dias ficam só somados. No início de cada época é preciso rever
`data/perfil_equipas.json`, por causa das subidas e descidas; até lá, uma equipa sem ligação é procurada pelo nome e, se não houver uma só
candidata, fica sem perfil.
