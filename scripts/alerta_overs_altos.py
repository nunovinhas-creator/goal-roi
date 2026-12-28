"""Registo "Overs altos" (pedido do Nuno de 21/12/2026). Foi alerta do Telegram de 21 a 28/12; desde aí só regista e mede.

Regra: no mesmo jogo caem >= DROP_MIN % pelo menos MIN_LINES linhas Over do total de golos e a mais baixa das que caem é
>= LOWEST. Uma queda em Over 2,5 ou menos deixa o jogo de fora, e duas linhas soltas não chegam.
Queda, janelas (24 h e 6 h) e âmbito (só jogos de hoje por começar) são os de alerta_quedas_multiplas.evaluate.

De onde vem: comparação de 8 alertas de 20–21/12, testada depois só com jogos até 19/12, no primeiro momento medido em
que a regra se cumpre (6 h, 2 h ou última foto): 385 jogos, Over 2,5 em 68 % (IC 95 %: 63–72); com 2 ou mais linhas
quaisquer, 61 %. Nos jogos com preço, 66 % contra 66 % que a Pinnacle dava: acerta mais, mas não bate a odd (ROI −4 %).

Corre dentro de scripts/pinnapi_live.py. Cada jogo entra uma única vez; os registos ficam em state['overs_altos'].
"""
import datetime as dt

import alerta_quedas_multiplas as quedas
import drops_brain as br
import markets as mkt
import pinnacle_drops as pd

BOX = 'overs_altos'
MIN_LINES = 3
LOWEST = 2.75
KEEP_DAYS = 90
KEY = 'tot|2.5|over'          # aposta medida: Over 2,5 à odd da Pinnacle no momento do alerta


def evaluate(ev, now):
    """-> [(chave, queda %)] das linhas Over que cumprem a regra agora, ou []."""
    lines = quedas.evaluate(ev, now).get('over') or []
    if len(lines) < MIN_LINES or min(mkt.parse(k)['line'] for k, _ in lines) < LOWEST:
        return []
    return lines


def notify(state, now, send):
    """Envia os jogos que passaram a cumprir a regra. -> número de mensagens entregues."""
    box = state.setdefault(BOX, {'since': pd.iso(now), 'sent': {}})
    sent = box.setdefault('sent', {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, a in sent.items() if (pd.utc(a.get('kickoff')) or now) < limit]:
        del sent[eid]
    n = 0
    for eid, ev in sorted(state.get('events', {}).items(), key=lambda kv: str(kv[1].get('starts'))):
        if eid in sent:
            continue
        lines = evaluate(ev, now)
        if not lines:
            continue
        kickoff = pd.utc(ev.get('starts'))
        card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))
        status = send(quedas.message(ev, {'over': lines}))
        if status == 'falhou':
            continue                        # tenta outra vez na próxima execução
        fair = br.fair(card, KEY, 'c')
        sent[eid] = {'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'),
                     'at': pd.iso(now), 'status': status, 'lines': [[k, round(d, 2)] for k, d in lines],
                     'odd': br.price(card, KEY, 'c'), 'fair': round(fair, 4) if fair else None}
        n += status == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real; um envio falhado volta a tentar."""
    sent = (state.get(BOX) or {}).get('sent') or {}
    for eid, rec in list(sent.items()):
        if rec.get('status') == mark:
            if result == 'falhou':
                del sent[eid]
            else:
                rec['status'] = result
            return


def public(state, now):
    """Jogos registados (com ou sem mensagem) com o resultado, e o acerto do Over 2,5 contra a probabilidade que a Pinnacle dava."""
    box, games, rows = state.get(BOX) or {}, state.get('games') or {}, []
    for eid, a in (box.get('sent') or {}).items():
        if a.get('status') not in ('entregue', quedas.SILENT):
            continue
        ft = quedas._score(games.get(eid))
        rows.append(dict({k: a.get(k) for k in ('kickoff', 'home', 'away', 'league', 'at', 'odd', 'fair')}, eid=eid,
                         telegram=a['status'] == 'entregue', lines=[mkt.parse(k)['line'] for k, _ in a.get('lines') or []], ft=ft,
                         hit=None if ft is None else sum(ft) > 2.5))
    rows.sort(key=lambda r: (r['kickoff'] or '', r['eid']), reverse=True)
    done = [r for r in rows if r['hit'] is not None]
    priced = [r for r in done if r['odd'] and r['fair']]
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
    return {'since': box.get('since'), 'min_lines': MIN_LINES, 'lowest': LOWEST, 'drop_min': quedas.DROP_MIN, 'rows': rows,
            'summary': {'alerts': len(rows), 'settled': len(done), 'hits': sum(r['hit'] for r in done), 'hit': mean([r['hit'] for r in done]),
                        'priced': len(priced), 'hit_priced': mean([r['hit'] for r in priced]), 'fair': mean([r['fair'] for r in priced]),
                        'roi': mean([r['odd'] - 1 if r['hit'] else -1 for r in priced])}}
