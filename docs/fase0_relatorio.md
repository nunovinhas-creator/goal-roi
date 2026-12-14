# Fase 0 — registo único de picks (ledger): relatório

Data: 13/12/2026. Ramo `claude/fase0-ledger`. O dashboard e a lógica dos separadores não mudam.

Ficheiros:

- `scripts/build_ledger.py` → `data/ledger/picks_ledger.csv` (uma linha por pick), `data/ledger/reconciliacao.csv`, `data/ledger/fontes_manifest.json` (origem e SHA-256 de cada fonte).
- `scripts/ledger_freeze_eliminated.py` → `data/ledger/fontes/quedas_p1p5.json` e `overs_favorito.json` (estratégias eliminadas, congeladas para não dependerem do histórico do Git).
- `tests/test_ledger.py` (6 testes).

Correr: `git fetch origin pinnacle-dados pinnapi-dados && python3 scripts/build_ledger.py`. Duas execuções seguidas sobre as mesmas fontes dão ficheiros iguais byte a byte (verificado). Reconciliação: **178 linhas, 0 falhas** (código de saída 0).

## 1. Fontes encontradas

| Família | Fonte | Odd tomada | Resultado |
|---|---|---|---|
| Sinais ScanGoal (9 tipos) | `data/messages.jsonl` através de `scangoal.report.build_bets`, com o relógio de `data/report.json` (o mesmo código do dashboard) | odd **anunciada** no primeiro sinal (nunca `odds_last`) | só BSD/Highlightly; o do dashboard e a marca ✅/❌ ficam em colunas à parte |
| Regras R1, R2, R3, RC, controlo B0 | `origin/pinnacle-dados:pinnacle_estado.json` (`games[].rules`; o B0 só na amostra fixa, como no dashboard) | odd das regras (= fecho Pinnacle) | BSD / ESPN / OddsPapi / Highlightly |
| Pensador | `origin/pinnapi-dados:pinnapi_estado.json` `thinker.picks` | odd Pinnacle na decisão | idem |
| Cérebro, modo acerto | `pinnapi_estado.json` `brain.picks_hit` | odd Pinnacle na decisão | idem |
| Condição A | `pinnapi_estado.json` `alerta_a.sent` | `over_c` no envio | idem |
| Quedas P1–P5 (eliminada) | módulo de `4a76a6e^` sobre `messages.jsonl` e `4a76a6e^:data/drop_results.json` | anunciada (seguir) ou **estimada com margem de 5,5 %** (contra, flag `odd_estimada`) | BSD/Highlightly |
| Overs — favorito forte (eliminada) | `origin/overs-dados:overs.json` (`registo`) | `odd_lista` (BSD) | BSD |

Fora do ledger, como decidido: Carteiras e Sombra Polymarket, `team_totals`, hipóteses do LLM, avisos de indício. O registo prospetivo H1/H2 não foi tocado.

## 2. Picks por estratégia

| Estado | Estratégia | Picks | Com resultado (ledger) | Em métricas | Com CLV | % CLV |
|---|---|---|---|---|---|---|
| ativa | BETFAIR/pre/mkt>=10K | 449 | 287 | 284 | 63 | 14,0 % |
| ativa | BETFAIR/pre/mkt<10K | 123 | 43 | 43 | 10 | 8,1 % |
| ativa | BETFAIR/live/mkt>=10K | 77 | 0 | 0 | 0 | 0 % |
| ativa | BETFAIR/live/mkt<10K | 81 | 0 | 0 | 0 | 0 % |
| ativa | STAKE_LOAD/pre | 1 245 | 289 | 285 | 38 | 3,1 % |
| ativa | STAKE_LOAD/live | 871 | 60 | 58 | 0 | 0 % |
| ativa | POLYMARKET/pre | 934 | 113 | 112 | 18 | 1,9 % |
| ativa | POLYMARKET/live | 245 | 22 | 22 | 0 | 0 % |
| ativa | OPEN_GAME | 963 | 158 | 153 | 0 | 0 % |
| ativa | TOTALS_FORM | 369 | 36 | 35 | 0 | 0 % |
| ativa | WEAKENED_LINEUP | 16 | 0 | 0 | 0 | 0 % |
| ativa | OPEN_GAME_NO_ODDS | 28 | 0 | 0 | 0 | 0 % |
| ativa | TOTALS_FORM_NO_ODDS | 441 | 19 | 0 | 0 | 0 % |
| ativa | GOAL_BREWING | 182 | 6 | 0 | 0 | 0 % |
| ativa | PIN_R1 | 779 | 370 | 370 | 779 | 100 % |
| ativa | PIN_R2 | 184 | 81 | 81 | 184 | 100 % |
| ativa | PIN_R3 | 298 | 134 | 134 | 298 | 100 % |
| ativa | PIN_RC | 791 | 374 | 374 | 791 | 100 % |
| ativa | PIN_B0 (controlo) | 593 | 276 | 276 | 593 | 100 % |
| ativa | PENSADOR | 614 | 190 | 190 | 591 | 96,3 % |
| ativa | CEREBRO_ACERTO | 1 877 | 799 | 799 | 1 735 | 92,4 % |
| ativa | CONDICAO_A | 59 | 13 | 13 | 54 | 91,5 % |
| eliminada | QUEDAS_P1P5 | 436 | 131 | 131 | 31 | 7,1 % |
| eliminada | OVERS_FAVORITO | 26 | 22 | 22 | 8 | 30,8 % |
| | **Total** | **11 681** | | | | |

Notas:

- Os grupos ScanGoal do ledger incluem as linhas fora do ROI do dashboard (flag `fora_do_roi_dashboard`, 861). Por isso têm mais picks do que o dashboard; entram em métricas só as que o dashboard conta.
- "Com resultado (ledger)" no ScanGoal conta só resultados independentes: o dashboard tem 3 471 destes picks liquidados só pelo marcador do bot (2 046), pela marca do bot (1 004) ou pela regra "mais um golo" com o marcador do bot (421). No ledger ficam `pendente` + `sem_resultado_independente`.
- Sinais ScanGoal pré-jogo desde 25/11 e com odd: 1 696. Correspondência exata com a Pinnacle: 206 (12 %). CLV calculável: 129 (7,6 %). Os outros 77 ficam sem CLV porque o mercado não tem par na Pinnacle (59, sobretudo "Polymarket", 1.ª parte e cantos) ou porque falta um dos lados do fecho.
- Ao vivo (3 257 sinais): o CLV contra o fecho pré-jogo não se aplica. Vazio + flag `ao_vivo`.
- Antes de 25/11 (1 071 sinais pré-jogo): vazio + flag `sem_pinnacle`.
- Regras R/B0: a odd tomada é o próprio fecho, por isso o CLV mede só a margem (média de −5 % a −6 %). Flags `odd_tomada_e_fecho` e `ts_sinal_e_inicio`.
- Dupla hipótese: odd justa derivada do 1X2 completo (flag `justa_derivada_1x2`). Picks do cérebro em dupla hipótese e "ambas marcam": a odd tomada já era uma odd justa calculada (flag `odd_tomada_justa_calculada`). "Ambas marcam" fica sem CLV.

Histórico (dias com picks): as famílias Pinnacle ao vivo têm 3 a 5 dias (CEREBRO_ACERTO 5, PENSADOR 4, CONDICAO_A 3). Pela regra da Fase 1, ficam "Em observação", sem PBO. OVERS_FAVORITO tem 6 dias, QUEDAS_P1P5 tem 12 e as regras R/B0 têm 17. Os grupos ScanGoal têm 7 a 29 dias.

## 3. Snapshots de odds

| Fonte | O que existe | Período | Cobertura |
|---|---|---|---|
| `pinnacle-dados` (OddsPapi) | 4 pontos por linha: abertura, −6 h, −2 h e fecho. Sem hora do fecho (`fecho_tipo = real`, `min_antes_ko` vazio + `sem_hora_fecho`) | jogos de 25/11 a 11/12 | 2 511 de 3 498 jogos com totais (72 %) |
| `pinnapi-dados` (ao vivo) | séries com hora (totais, 1X2, handicap, golos por equipa). Intervalo mediano ~80 min (p90 ~7 h). Mediana de 4 pontos por linha. Cobertura antes do início: mediana 22,9 h, 78 % ≥ 6 h | desde 08/12 17:06 | jogos seguidos pela pinnapi |
| `closes_archive.jsonl` | **ainda não existe**: PR #198 (arquivo append-only do fecho de todos os resultados, com hora) | — | — |

Hoje a hora da última fotografia só se conhece para os jogos ainda abertos no estado (`events`). São 522 picks com `min_antes_ko`. Os jogos já fechados guardam só o fecho sem hora (4 675 picks com `sem_hora_fecho`). Depois do merge do PR #198, os fechos novos passam a ter hora.

Correção ao inventário: os picks Pinnacle que não estavam em `games` não tinham sido apagados. Eram jogos ainda abertos em `events`, que fecham 3 h depois do início. Nenhum pick perdeu o jogo. O que a poda larga hoje é a série de fotografias, incluindo a hora do fecho, e os eventos sem linhas de totais. É isso que o PR #198 guarda.

## 4. Discrepâncias

- **Reconciliação com o dashboard:** 0 falhas. n e vitórias exatos em todas as estratégias com valores no dashboard. ROI dentro de ±0,01; a maior diferença é 0,0003, de arredondamentos do dashboard. Ver `data/ledger/reconciliacao.csv`.
- **Explicadas:**
  - CLV médio: o dashboard não mostra CLV de nenhuma destas famílias, por isso não há termo de comparação.
  - Condição A: o dashboard não mostra métricas.
  - Overs favorito: o CLV do dashboard (−0,72 %) era contra o fecho da BSD, não da Pinnacle (Pinnacle: −12,3 %, 8 picks).
  - ScanGoal com resultado independente: a diferença para o dashboard explica-se, linha a linha, pelos picks só liquidados com dados do bot.
- **Resultado independente vs dashboard:** nos 1 033 picks ScanGoal com os dois, 0 divergências. Marca ✅/❌ vs resultado independente: 0 divergências em 528.
- **Viés a ter em conta na Fase 1:** a BSD/Highlightly só é consultada quando o bot não publica o resultado. Os resultados independentes do ScanGoal (1 033 de cerca de 4 500) não são uma amostra aleatória. Por exemplo, OPEN_GAME tem 153 de 880.
- **Correspondência Pinnacle ambígua** (dois jogos Pinnacle com a mesma data e equipas, 13/12): Goztepe — Konyaspor e Caykur Rizespor — Istanbul Basaksehir. Ficam sem CLV.
- **Fonte de resultado desconhecida:** 24 picks R/B0 liquidados sem `ft_source` no estado (flag `fonte_resultado_desconhecida`).
- **Pinnacle sem BSD/Highlightly:** os jogos Pinnacle também se liquidam por ESPN e pelos resultados da OddsPapi. São independentes do sinal, mas não são BSD/Highlightly. A fonte fica em `fonte_resultado`.
