# Carteiras — cortes exploratórios (04/12/2026)

Pedido do Nuno: "o que acerta mais? várias carteiras no mesmo sentido? os overs? os unders?"

São **descritivos**. Não alteram as 6 variantes pré-registadas em `carteiras-diario-2026-12-03.md`,
não entram na correção de testes múltiplos nem no estado (passa/rejeitada) e não são sinal de aposta.

Mesmas carteiras escolhidas por dia (75 dias anteriores) e mesma liquidação do seguidor
(entrada 10 min depois, meio spread). Período: 16/10/2026 em diante. IC 95 % por bootstrap agrupado por jogo.

| Id | Corte |
|---|---|
| C1 / C2 / C3 | entrada da 1.ª / 2.ª / 3.ª carteira escolhida distinta no mesmo mercado e direção (sem limite de tempo) |
| O1 / U1 | golos, Over / Under, 1.ª carteira |
| O2 / U2 | golos, Over / Under, 2.ª carteira |
| M1 / M2 | 1X2 (moneyline), 1.ª / 2.ª carteira |

Over = resultado 0 do mercado de golos da Polymarket. Com 9 cortes, uma diferença isolada pode ser acaso;
qualquer corte promissor terá de ser pré-registado e medido só com jogos futuros.
