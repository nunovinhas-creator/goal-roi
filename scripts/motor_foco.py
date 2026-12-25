"""«Motor de sinais», aposta em foco: Confirmado 2/3 para fora → a casa marca pelo menos um golo (25/12/2026).

Uma só hipótese, escolhida no histórico de 08 a 25/12 entre 196 comparações: por isso o histórico não a prova e só contam
jogos novos, com início a partir de 26/12/2026. O sinal, a odd e a probabilidade da Pinnacle são os que
scripts/motor_ideias.py guarda no primeiro sinal de cada jogo, a mesma definição do histórico. Se nessa recolha a
Pinnacle não tiver a linha «Casa mais de 0,5», o jogo não conta. Uma aposta simulada de 1 unidade por jogo; o registo não
muda, só se vai guardando o último preço antes do início.

Regra fixada antes do teste: aos TARGET jogos com resultado, passa se tiver lucro e acertar pelo menos MARGIN acima do que
a Pinnacle dava. O veredito fica gravado e não volta a ser calculado. Se não passar, deixa de registar jogos.

Corre dentro de scripts/pinnapi_live.py, depois de motor_ideias. Não envia Telegram nem aposta dinheiro.
"""
import datetime as dt

import alerta_quedas_multiplas as quedas
import markets as mkt
import motor_ideias as ideias
import motor_sinais as motor
import odds_signal_engine as engine
import pinnacle_drops as pd

BOX = 'motor_foco'
GROUP = '%s|%s' % (engine.CONFIRMED_2_3, engine.AWAY)
IDEA = 'b_mais_0.5'                     # num sinal para fora, «b» é a casa
START = dt.datetime(2026, 12, 26, tzinfo=dt.timezone.utc)
TARGET, MARGIN = 300, 0.054             # 5,4 pontos: 1,96 erros-padrão em 300 jogos com a Pinnacle a dar 66 %
PAGE_OPEN, PAGE_PAST = 100, 50


def _rows(state, now):
    """Jogos do teste com resultado, lucro e CLV, por hora de início."""
    box, games, rows = state.get(BOX) or {}, state.get('games') or {}, []
    for bet in (box.get('bets') or {}).values():
        started = pd.utc(bet['kickoff']) <= now
        ft, close = quedas._score(games.get(bet['eid'])) if started else None, bet['close_fair']
        rows.append(dict(bet, started=started, ft=ft, units=round(mkt.settle(bet['key'], bet['odd'], *ft), 4) if ft else None,
                         clv=round(bet['odd'] * close - 1, 4) if started and close else None))
    return sorted(rows, key=lambda r: (r['kickoff'], r['eid']))


def verdict(rows, now):
    """Aplica a regra aos primeiros TARGET jogos com resultado; None enquanto não os houver."""
    done = [r for r in rows if r['units'] is not None][:TARGET]
    if len(done) < TARGET:
        return None
    units, above = sum(r['units'] for r in done), sum((r['units'] > 0) - r['fair'] for r in done) / TARGET
    return {'at': pd.iso(now), 'passed': units > 0 and above >= MARGIN, 'roi': round(units / TARGET, 4), 'above': round(above, 4)}


def register(state, now):
    """Em cada recolha: guarda os jogos novos com o sinal, atualiza o preço dos que não começaram e aplica a regra no fim."""
    box = state.setdefault(BOX, {})
    box.setdefault('since', pd.iso(now))
    bets, events = box.setdefault('bets', {}), state.get('events') or {}
    if (box.get('verdict') or {}).get('passed') is not False:
        for ident, sig in ((state.get(ideias.BOX) or {}).get('pending') or {}).items():
            eid, group = ident.split('|', 1)
            ev, kickoff = events.get(eid), pd.utc(sig['kickoff'])
            # só jogos por começar: os que já acabaram saíram de `pending`, e juntar só os outros enviesava a conta
            if group != GROUP or eid in bets or not ev or IDEA not in sig['menu'] or not kickoff or kickoff < START or kickoff <= now:
                continue
            key, odd, fair = sig['menu'][IDEA]
            bets[eid] = {'eid': eid, 'key': key, 'odd': odd, 'fair': fair, 'close_odd': odd, 'close_fair': fair, 'at': sig['at'],
                         'kickoff': sig['kickoff'], 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league')}
    for eid, bet in bets.items():
        ev = events.get(eid) or {}
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('last_seen'))
        if not kickoff or kickoff <= now:
            continue
        bet['kickoff'] = ev['starts']                       # a hora pode mudar
        if seen and now - seen <= motor.FRESH:
            bet['close_odd'], bet['close_fair'] = ideias._quoter(ev, kickoff)[1](bet['key'])
    if not box.get('verdict'):
        box['verdict'] = verdict(_rows(state, now), now)
    return box


def bet_games(state):
    """Jogos do teste (a liquidação procura-os logo a seguir aos jogos com alerta)."""
    return set((state.get(BOX) or {}).get('bets') or {})


def _history():
    past = ideias.history()
    n, hits, fair, _, units, odds = past['counts'][GROUP][IDEA]
    return {'from': past['from'], 'to': past['to'], 'n': n, 'hit': round(hits / n, 4), 'fair': round(fair / n, 4),
            'odd': round(odds / n, 2), 'roi': round(units / n, 4)}


def public(state, now):
    box, rows = state.get(BOX) or {}, _rows(state, now)
    waiting, gone = [r for r in rows if not r['started']], [r for r in rows if r['started']][::-1]
    since = pd.utc(box.get('since'))
    return {'start': pd.iso(max(START, since) if since else START), 'target': TARGET, 'margin': MARGIN, 'history': _history(),
            'score': ideias._score(rows), 'verdict': box.get('verdict'), 'open_total': len(waiting), 'open': waiting[:PAGE_OPEN],
            'past_total': len(gone), 'past': gone[:PAGE_PAST]}
