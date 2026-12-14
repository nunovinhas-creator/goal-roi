"""Alerta Telegram "Over provável" — a odd Over 3,5 da Pinnacle cai entre 5 % e 8 %.

Regra pedida a 14/12/2026:
  - Over 3,5 cai 5–8 % na janela de 6 h (preço 6 h antes do início -> preço actual), ou
  - Over 3,5 cai 5–8 % na janela de 24 h (preço 24 h antes do início, ou o primeiro visto -> preço actual).
Uma janela só conta se acompanhámos o jogo desde o início dela (20 h para a de 24 h, 6 h para a de 6 h), como no
resto do pensador. Sem filtro de odd.

Corre dentro de scripts/pinnapi_live.py (de 20 em 20 min), sobre os jogos acompanhados que ainda não começaram.
Cada jogo é enviado uma única vez. Os enviados ficam em state['over_provavel'] para medir, depois, quantos dão
Over 2,5 e Over 3,5 (resultado lido de state['games'][id]['goals'], o total de golos).
"""
import datetime as dt
import html
from zoneinfo import ZoneInfo

import markets as mkt
import pinnacle_drops as pd

LISBOA = ZoneInfo('Europe/Lisbon')
KEY = 'tot|3.5|over'
DROP_MIN, DROP_MAX = 5.0, 8.0      # %
WINDOWS = (('d6', '6h'), ('drop', '24h'))
KEEP_DAYS = 60


def _cov(ev, kickoff):
    first = pd.utc(ev.get('first_seen'))
    return (kickoff - first).total_seconds() / 3600 if first else 0.0


def evaluate(ev, now):
    """-> dict com os números se o jogo cumpre a regra agora, senão None."""
    kickoff = pd.utc(ev.get('starts'))
    if not kickoff or kickoff <= now:
        return None
    card = mkt.close_card(ev, kickoff, _cov(ev, kickoff))
    o35 = card.get(KEY) or {}
    hits = [(label, o35[k]) for k, label in WINDOWS if o35.get(k) is not None and DROP_MIN <= o35[k] <= DROP_MAX]
    if not hits or not o35.get('c'):
        return None
    o25 = (card.get('tot|2.5|over') or {}).get('c')
    return {'kickoff': pd.iso(kickoff), 'o35_now': o35['c'], 'o35_6h': o35.get('p6'), 'o35_24h': o35.get('o'),
            'd6': o35.get('d6'), 'd24': o35.get('drop'), 'windows': [h[0] for h in hits], 'o25_now': o25}


def tally(state):
    """(liquidados, Over 2,5, Over 3,5) dos alertas já enviados."""
    n = o25 = o35 = 0
    for eid, a in (state.get('over_provavel') or {}).get('sent', {}).items():
        goals = (state.get('games', {}).get(eid) or {}).get('goals')
        if isinstance(goals, (int, float)):
            n += 1
            o25 += goals >= 3
            o35 += goals >= 4
    return n, o25, o35


def _odd(v):
    return ('%.2f' % v).replace('.', ',') if v else '—'


def _pct(v):
    return ('%.1f' % v).replace('.', ',')


def message(ev, x, state):
    ko = pd.utc(x['kickoff']).astimezone(LISBOA).strftime('%d/%m %H:%M')
    rows = ['📈 <b>Over provável</b>',
            '<b>%s – %s</b>' % (html.escape(str(ev.get('home'))), html.escape(str(ev.get('away')))),
            '%s · %s (Lisboa)' % (html.escape(str(ev.get('league') or '')), ko), '']
    if '6h' in x['windows']:
        rows.append('Over 3,5 em 6 h: %s → %s (−%s %%)' % (_odd(x['o35_6h']), _odd(x['o35_now']), _pct(x['d6'])))
    if '24h' in x['windows']:
        rows.append('Over 3,5 em 24 h: %s → %s (−%s %%)' % (_odd(x['o35_24h']), _odd(x['o35_now']), _pct(x['d24'])))
    rows.append('Pinnacle agora: Over 2,5 %s · Over 3,5 %s' % (_odd(x['o25_now']), _odd(x['o35_now'])))
    n, o25, o35 = tally(state)
    rows.append('Registo: %d/%d Over 2,5 · %d/%d Over 3,5' % (o25, n, o35, n) if n else 'Registo: ainda sem jogos liquidados')
    return '\n'.join(rows)


def notify(state, now, send):
    """Envia os jogos que passaram a cumprir a regra. -> número de alertas entregues."""
    box = state.setdefault('over_provavel', {'since': pd.iso(now), 'sent': {}})
    sent = box.setdefault('sent', {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, a in sent.items() if (pd.utc(a.get('kickoff')) or now) < limit]:
        del sent[eid]
    n = 0
    for eid, ev in sorted(state.get('events', {}).items(), key=lambda kv: str(kv[1].get('starts'))):
        if eid in sent:
            continue
        x = evaluate(ev, now)
        if not x:
            continue
        status = send(message(ev, x, state))
        if status == 'falhou':
            continue                        # tenta outra vez na próxima execução
        sent[eid] = dict(x, home=ev.get('home'), away=ev.get('away'), league=ev.get('league'),
                         sent_at=pd.iso(now), status=status)
        n += status == 'entregue'
    return n


# ------------------------------------------------------------------------------- separador "Pinnacle Overs Eye"
BETS = (('o25', 'Over 2,5', 3), ('o35', 'Over 3,5', 4))


def _roi(rows):
    """rows: [(odd, ganhou)] -> resumo com acerto e ROI a 1 unidade por aposta."""
    rows = [(o, w) for o, w in rows if o and o > 1]
    if not rows:
        return {'n': 0}
    units = sum((o - 1) if w else -1 for o, w in rows)
    wins = sum(1 for _, w in rows if w)
    return {'n': len(rows), 'wins': wins, 'hit': wins / len(rows), 'units': round(units, 2), 'roi': units / len(rows),
            'avg_odd': round(sum(o for o, _ in rows) / len(rows), 3)}


def _goals(state, eid):
    g = (state.get('games') or {}).get(eid) or {}
    return g.get('goals') if isinstance(g.get('goals'), (int, float)) else None


def history(state):
    """Referência: jogos já fechados em que a regra se cumpria no fecho (odd de fecho da Pinnacle)."""
    out = {k: [] for k, _, _ in BETS}
    n = 0
    for g in (state.get('games') or {}).values():
        if g.get('status') != 'ok' or not isinstance(g.get('goals'), (int, float)):
            continue
        card = (g.get('mk') or {}).get(KEY) or {}
        hit = [lbl for k, lbl in WINDOWS if card.get(k) is not None and DROP_MIN <= card[k] <= DROP_MAX
               and g.get('coverage_h', 0) >= (6 if lbl == '6h' else 20)]
        if not hit:
            continue
        n += 1
        for k, _, need in BETS:
            odd = ((g.get('mk') or {}).get('tot|%s|over' % ('2.5' if k == 'o25' else '3.5')) or {}).get('c')
            out[k].append((odd, g['goals'] >= need))
    return dict({k: _roi(v) for k, v in out.items()}, n=n)


def public(state, now):
    box = state.get('over_provavel') or {}
    sent = box.get('sent') or {}
    alerts, rows = [], {k: [] for k, _, _ in BETS}
    for eid, a in sent.items():
        goals = _goals(state, eid)
        r = {'kickoff': a.get('kickoff'), 'home': a.get('home'), 'away': a.get('away'), 'league': a.get('league'),
             'sent_at': a.get('sent_at'), 'windows': a.get('windows'), 'd6': a.get('d6'), 'd24': a.get('d24'),
             'o25': a.get('o25_now'), 'o35': a.get('o35_now'), 'goals': goals, 'telegram': a.get('status')}
        if goals is not None:
            for k, _, need in BETS:
                won = goals >= need
                r[k + '_won'] = won
                r[k + '_units'] = round((r[k] - 1) if won else -1, 2) if r[k] else None
                rows[k].append((r[k], won))
        alerts.append(r)
    alerts.sort(key=lambda r: str(r['kickoff']), reverse=True)
    upcoming = []
    for eid, ev in (state.get('events') or {}).items():
        kick = pd.utc(ev.get('starts'))
        if not kick or kick <= now:
            continue
        x = evaluate(ev, now)
        if x or eid in sent:
            a = x or sent[eid]
            upcoming.append({'kickoff': pd.iso(kick), 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'),
                             'windows': a.get('windows'), 'd6': a.get('d6'), 'd24': a.get('d24'),
                             'o25': a.get('o25_now'), 'o35': a.get('o35_now'), 'alerted': eid in sent,
                             'now_ok': bool(x)})
    upcoming.sort(key=lambda r: r['kickoff'])
    return {'since': box.get('since'), 'rule': 'Over 3,5 da Pinnacle cai entre 5 % e 8 % (6 h ou 24 h antes do início)',
            'roi': {k: _roi(v) for k, v in rows.items()}, 'pending': sum(1 for a in alerts if a['goals'] is None),
            'history': history(state), 'upcoming': upcoming, 'alerts': alerts[:200]}
