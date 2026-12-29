# ADR 0013 — Previsões do dia: a Pinnacle prevê, o perfil explica

**Estado:** proposto (29/12/2026)

**Contexto.** O Nuno pediu algo que, sabendo que uma equipa marca muito e a outra sofre pouco, diga o que costuma acontecer, em qualquer
mercado; depois pediu que isso lesse os jogos do dia e lhe mandasse a previsão. A decisão de apostar é dele.

**O que se mediu** (45 686 jogos de 18 ligas europeias, football-data, 2019/20 a 23/12/2026)
- O perfil acerta no que diz: na verificação (2025/26 e 2026/27) «Casa vence» a 64 % aconteceu 65 %, «Mais de 2,5» a 54 % aconteceu 55 %.
- A odd prevê melhor. Quando o perfil dizia mais do que a odd (27 053 apostas desde 2023/24): perfil 38,6 %, odd 29,5 %, aconteceu 29,0 %.
  ROI −12,1 % à odd média.
- Pela Pinnacle sem margem, desde 2023/24 (15 499 jogos), as três escolhas por jogo previam 71,5 %, 76,3 % e 73,5 % e aconteceu 72,4 %, 76,5 %
  e 74,7 %. O perfil a confirmar não acrescentou acerto.
- Quádrupla com os quatro Mais de 2,5 mais prováveis do dia: acertou 15 % até 2022/23 e 21 % depois, contra 6 a 7 % ao acaso. ROI à odd média:
  −17 % (−33 a −2) e −1 % (−20 a +20). Não é lucro provado.

**Decisão**
- A percentagem que se envia é a da Pinnacle sem margem. O perfil aparece ao lado, na página, com o nome dele.
- Três mercados por jogo, um por família (resultado, golos, golos de uma equipa), o mais provável com odd mínima de 1,20.
- Odd mínima = 1 / probabilidade da Pinnacle.
- Uma mensagem por dia, na primeira recolha depois das 09:00 de Lisboa, pelas duas fases do ADR 0004. Sem jogos das 18 ligas não há mensagem.
- Corre dentro do `pinnapi-live`: não gasta pedidos, não precisa de chaves novas, nem de workflow ou ramo novos. Os perfis vêm uma vez por dia
  dos CSV públicos do football-data.co.uk (36 ficheiros). Se falharem, ficam os anteriores; sem nenhuns, a previsão sai só com a Pinnacle.
- Conta-se o que aconteceu a cada previsão, para se ver se a percentagem é verdadeira.

**Rejeitado.** Usar o perfil como previsão, ou para dizer que uma odd está alta: perde dinheiro. Juntar as duas percentagens numa só: escondia
a diferença sem acertar mais.

**Consequências.** Mais cerca de 60 kB no estado. Dias com mais de 21 dias ficam só somados. No início de cada época é preciso rever
`data/perfil_equipas.json`, por causa das subidas e descidas; até lá, uma equipa sem ligação é procurada pelo nome e, se não houver uma só
candidata, fica sem perfil.
