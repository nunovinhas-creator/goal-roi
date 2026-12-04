# Pré-registo — Over 2,5 com favorito forte

Registado a 03/12/2026, antes de qualquer jogo prospetivo estar liquidado.

## Origem
Teste histórico (`claude/overs-condicoes-2026-12-03.md` no projeto): 354 condições; "diferença Elo > 150 e odd Over 2,5 entre 1,70 e 1,90" foi positiva nos três períodos à melhor odd (treino +1,1 %, validação +1,5 %, teste 2022–26 +5,4 % em 1 240 jogos; acerto no teste ~57,6 % → odd mínima ≈ 1,74). É um achado exploratório: foi escolhido entre muitas condições.

## Regra (fixa)
- Ligas domésticas cobertas pela BSD e pelos ratings Elo (lista em `scripts/overs_favorito.py`).
- |Elo casa − Elo fora| > 150 (Elo do clubelo a 01/09/2026, atualizado com resultados BSD pela fórmula do clubelo: K = 20, margem de golos, vantagem de casa 65).
- Odd de consenso BSD do Over 2,5 entre 1,70 e 1,90 no momento em que o jogo entra na lista (até 96 h antes; janela alargada de 48 h a 03/12/2026 15:30, antes de qualquer jogo liquidado).
- Um registo por jogo, com a odd do momento em que entra; a odd de fecho é guardada para o CLV.

## Medida e decisão
- Unidade: 1 por jogo, à odd de consenso registada.
- Aos **300 jogos liquidados** ou a **31/05/2027** (o que vier primeiro):
  - **Confirmada** se ROI > 0 com o limite inferior do IC 95 % > 0 **e** CLV médio ≥ 0.
  - **Rejeitada** caso contrário. Corte antecipado aos 150 jogos se o ROI < −10 %.
- A odd de consenso é uma média; numa casa concreta pode ser pior. Uma confirmação ainda exige verificar odds reais da casa usada.
