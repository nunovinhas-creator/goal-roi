# Pré-registo — Medição diária das carteiras afiadas (Polymarket, futebol)

Registado a 03/12/2026 às ~13:00 Lisboa, antes de calcular qualquer resultado destas variantes.
Base: estudo `carteiras-2026-12-03.md` (as carteiras escolhidas mantêm CLV +0,67 pp fora da amostra, mas copiá-las 10 min depois dá −0,71 pp líquido). Mesmos dados e definições (CLV, meio spread, fecho).

## Seleção diária (walk-forward)
Para cada dia de jogos D: formação = trades de jogos dos 75 dias anteriores a D (D excluído). Carteiras com ≥ 15 mercados e ≥ 30 trades; as 50 com maior t do CLV médio por mercado, e t > 2. Nada do dia D entra na escolha.

## Sinal e seguidor
Num jogo do dia D, um sinal é a primeira entrada (trade ≥ 50 USDC, antes do início) de uma carteira escolhida, por mercado e direção, que cumpra a variante. O seguidor entra 10 min depois (preço do histórico em t + 10 min), só se for antes do início, e paga meio spread estimado (|preço executado − preço do histórico em t|).
Resultado do sinal = direção × (fecho − preço em t + 10 min) − meio spread, em pontos percentuais. Unidade: um sinal por (mercado, direção). IC agrupado por jogo.

## Variantes (fixas; não se acrescentam outras nesta família)
- V0 Base: qualquer entrada.
- V1 Consenso: 3 ou mais carteiras escolhidas diferentes na mesma direção do mesmo mercado em 60 min; o sinal é a 3.ª entrada.
- V2 Grande: entrada ≥ 1 000 USDC.
- V3 Preço parado: em t + 10 min o preço ainda não andou mais de 0,5 pp a favor da direção.
- V4 Antecedência: entrada ≥ 6 h antes do início.
- V5 Totais: só mercados de golos (totals).

## População de decisão
Só jogos a partir de **04/12/2026** (prospetivo). O período de 16/10 a 03/12 é mostrado como histórico exploratório e não decide nada.

## Regra de decisão (por variante, correção para 6 variantes)
- **Passa:** ≥ 300 jogos prospetivos com sinal **e** limite inferior do IC 99,17 % (= 95 % com Bonferroni para 6) do resultado líquido > 0.
- **Rejeitada:** ≥ 300 jogos e não passa; ou, mais cedo, ≥ 100 jogos com média < −0,5 pp.
- Caso contrário: **a acumular.**
- Prazo: decisão final de todas a 31/03/2027; o que não tiver passado fica rejeitado.

## Avisos
Avisos Telegram só para variantes no estado "passa". A lista diária de jogos com entradas de carteiras escolhidas é só observação, não recomendação.

## Limites
Mede o preço da Polymarket (bloqueada em Portugal; só fonte de informação). Uma variante que passe tem ainda de ser confirmada contra odds de casas licenciadas antes de qualquer aposta.
