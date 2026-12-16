# 0005 — Uma só regra de liquidação (`parser.payoff`)

**Contexto.** A regra "um handicap asiático ao vivo não se liquida pelo resultado final" estava escrita em cinco sítios
com normalizações diferentes e faltava noutros três (achado A2). Uma aposta podia ser liquidada pela auditoria e recusada
pela produção.

**Decisão.** `parser.live_handicap()` e `parser.payoff()` (= `settle()` + essa regra) são a única fonte, usada pela
produção, pelas auditorias (Betfair, decisões), pelo `shadow`, pelo registo prospetivo e pelos compromissos científicos.
A auditoria Betfair lê os mesmos dados que a produção (`report.load_bet_inputs`).

**Consequências.** `tests/test_settlement_parity.py` compara os caminhos em centenas de casos e falha se algum módulo
voltar a escrever a regra à mão.
