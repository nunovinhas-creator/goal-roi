# Pré-registo — Carteiras afiadas na Polymarket (futebol)

Registado a 03/12/2026, antes de recolher ou ver qualquer dado deste estudo.

## Pergunta
As carteiras que, num período, entram em mercados de futebol da Polymarket a preços melhores do que o fecho (antes do início do jogo) continuam a fazê-lo no período seguinte? E quem as seguir com atraso ainda apanha preço melhor do que o fecho?

## Dados (públicos, sem chave, 0 €)
- Gamma API: eventos de futebol fechados (`tag_slug=soccer`), mercados `moneyline` e `totals`, hora de início (`gameStartTime`/`startTime`).
- Data API: trades do tomador (`takerOnly`), só ≥ 50 USDC, antes do início do jogo.
- CLOB `prices-history` (1 minuto) do token 0: preço de fecho e preço do seguidor.

## Definições
- p0 = preço do resultado 0 (0–1). Direção: comprar resultado 0 ou vender resultado 1 = +1; o contrário = −1.
- Fecho = último preço do histórico até ao início do jogo (máx. 30 min antes; sem isso o mercado sai).
- CLV de um trade = direção × (fecho − p0 no trade), em pontos de probabilidade.
- Seguidor com atraso L: p0 do histórico em t + L (L = 2 e 10 min), só se t + L for antes do início. CLV do seguidor = direção × (fecho − p0(t+L)).
- Unidade de inferência: par (carteira, mercado), média dos seus trades. IC 95 % por bootstrap agrupado por mercado (1 000).

## Janelas
- Formação: jogos de 01/08/2026 a 15/10/2026.
- Avaliação: jogos de 16/10/2026 a 02/12/2026.

## Seleção (só com a formação)
Carteiras com ≥ 15 mercados e ≥ 30 trades. Estatística t do CLV médio por mercado. Escolhidas: as 50 com maior t (e t > 2).

## Critério de passagem (avaliação)
1. CLV do seguidor com L = 10 min > 0, com o limite inferior do IC 95 % > 0; e
2. CLV das carteiras escolhidas > CLV das restantes carteiras na mesma janela.
Se falhar: a hipótese fica rejeitada e não se reajusta a seleção para salvar o resultado.

## Emenda 1 (03/12/2026, antes de recolher dados do estudo; só a sonda das APIs foi corrida)
- Recolha: só eventos com volume ≥ 5 000 USDC; mercados `moneyline` e `totals` resolvidos; trades até 14 dias antes do início.
- O IC passa a ser agrupado por jogo (evento), não por mercado: os 3 mercados `moneyline` do mesmo jogo estão correlacionados (mais conservador).
- A decisão usa o CLV do seguidor **líquido**: direção × (fecho − p0(t+L)) − |p0 executado − p0 do histórico em t|, ou seja, desconta meio spread estimado no próprio trade. O CLV bruto também é publicado.
- Linha de base adicional: 200 sorteios de 50 carteiras elegíveis ao acaso; publica-se o percentil das escolhidas.

## Limites conhecidos
- Mede informação no preço da Polymarket, não lucro numa casa portuguesa (a Polymarket está bloqueada em Portugal e não é onde se aposta). Se passar, o passo seguinte é medir a mesma direção contra as odds das casas (BSD).
- Resultado económico (ganho/perda real) é reportado só como informação; a decisão é pelo CLV.
