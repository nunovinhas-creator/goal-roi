"""Registo "Quedas múltiplas" — várias quedas no mesmo jogo, no mesmo sentido (pedido de 20/12/2026).

Foi o alerta do Telegram a 20 e 21/12. Desde 21/12 só regista (send = `silent`), para a regra pré-registada e o
laboratório de múltiplas continuarem a ser medidos; os alertas em vigor estão em alerta_overs_altos.py e
alerta_ultima_hora.py (este lê os registos daqui).

Grupos (cada um precisa de pelo menos MIN_MARKETS mercados a cair, cada queda >= DROP_MIN %):
  - Golos Over:  linhas Over dos totais (ex.: Over 2,5 e Over 3,25)
  - Golos Under: linhas Under dos totais
  - Casa:        1X2 casa e handicaps da casa (todas as linhas) — o mesmo sentido: a casa
  - Fora:        1X2 fora e handicaps de fora
Queda = a maior das janelas de 24 h e de 6 h até agora (uma janela só conta se a acompanhámos desde o início, como no
resto da recolha). Só jogos de hoje (hora de Lisboa) que ainda não começaram.

Corre dentro de scripts/pinnapi_live.py (de 20 em 20 min). Cada grupo de cada jogo é enviado uma única vez; se mais
tarde aparecer outro grupo no mesmo jogo, sai uma mensagem só com o novo. Os enviados ficam em state['quedas_multiplas'].
"""
import datetime as dt
import html
from zoneinfo import ZoneInfo

import markets as mkt
import pinnacle_drops as pd

LISBOA = ZoneInfo('Europe/Lisbon')
BOX = 'quedas_multiplas'
DROP_MIN = 10.0         # % por mercado (escolhido a 20/12: ~76 jogos num domingo com 5 % eram 165)
MIN_MARKETS = 2         # mercados a cair no mesmo sentido
KEEP_DAYS = 30
GROUPS = ('over', 'under', 'home', 'away')
SILENT = 'registado'     # estado dos grupos registados sem mensagem

# Apostas medidas em cada grupo (odd da Pinnacle no momento do alerta; linha de handicap = linha da casa).
BETS = {
    'over': (('o15', 'Over 1,5', 'tot|1.5|over'), ('o25', 'Over 2,5', 'tot|2.5|over')),
    'under': (('u35', 'Under 3,5', 'tot|3.5|under'), ('u25', 'Under 2,5', 'tot|2.5|under')),
    'home': (('dc', '1X', 'ah|0.5|home'), ('dnb', 'Casa (empate anula)', 'ah|0|home'), ('win', 'Casa vence', 'ml|home')),
    'away': (('dc', 'X2', 'ah|-0.5|away'), ('dnb', 'Fora (empate anula)', 'ah|0|away'), ('win', 'Fora vence', 'ml|away')),
}
# Regra pré-registada a 20/12/2026 (escolhida depois de ver o 1.º dia; só conta daqui para a frente):
# queda do lado da casa -> 1X; quedas no Over -> Over 1,5; uma perna por jogo; quádruplas por ordem de início.
PREREG = {'since': '2026-12-20T19:00:00Z', 'legs': {'home': 'dc', 'over': 'o15'}, 'size': 4,
          'label': 'Casa 1X + Over 1,5 em quádruplas'}


def _cov(ev, kickoff):
    first = pd.utc(ev.get('first_seen'))
    return (kickoff - first).total_seconds() / 3600 if first else 0.0


def _num(x):
    return ('%g' % x).replace('.', ',')


def label(key):
    m = mkt.parse(key)
    if m['type'] == 'tot':
        return '%s %s' % ('Over' if m['side'] == 'over' else 'Under', _num(m['line']))
    if m['type'] == 'ml':
        return '1X2 %s' % ('casa' if m['side'] == 'home' else 'fora')
    # a linha guardada é a da casa; o lado fora joga com a oposta
    line = m['line'] if m['side'] == 'home' else -m['line']
    line = line or 0.0                           # sem «-0»
    return 'Handicap %s %s%s' % ('casa' if m['side'] == 'home' else 'fora', '+' if line > 0 else '', _num(line))


def group_of(key):
    try:
        m = mkt.parse(key)
    except ValueError:
        return None
    if m['type'] == 'tot':
        return m['side']
    if m['type'] in ('ml', 'ah') and m['side'] in ('home', 'away'):
        return m['side']
    return None


def drops(card):
    """{grupo: [(chave, queda %)]} só com os mercados que caíram >= DROP_MIN."""
    out = {g: [] for g in GROUPS}
    for key, c in card.items():
        g = group_of(key)
        vals = [c.get(k) for k in ('drop', 'd6') if c.get(k) is not None]
        if g and vals and max(vals) >= DROP_MIN:
            out[g].append((key, max(vals)))
    return out


def _sort_key(item):
    m = mkt.parse(item[0])
    line = m.get('line', 0)
    return (0 if m['type'] == 'ml' else 1, -line if m['type'] == 'ah' and m['side'] == 'away' else line)


def evaluate(ev, now):
    """-> {grupo: [(chave, queda)]} com os grupos que cumprem a regra agora (jogo de hoje por começar), senão {}."""
    kickoff = pd.utc(ev.get('starts'))
    if not kickoff or kickoff <= now:
        return {}
    if kickoff.astimezone(LISBOA).date() != now.astimezone(LISBOA).date():
        return {}
    card = mkt.close_card(ev, kickoff, _cov(ev, kickoff))
    return {g: sorted(rows, key=_sort_key) for g, rows in drops(card).items() if len(rows) >= MIN_MARKETS}


def message(ev, groups):
    ko = pd.utc(ev.get('starts')).astimezone(LISBOA).strftime('%H:%M')
    rows = ['<b>%s – %s</b> · %s' % (html.escape(str(ev.get('home'))), html.escape(str(ev.get('away'))), ko)]
    for g in GROUPS:
        if g in groups:
            rows.append('Queda: ' + ', '.join(label(k) for k, _ in groups[g]))
    return '\n'.join(rows)


def silent(text):
    """'send' sem Telegram: o grupo fica registado com a odd do momento."""
    return SILENT


def notify(state, now, send):
    """Envia os grupos que passaram a cumprir a regra. -> número de mensagens entregues."""
    box = state.setdefault(BOX, {'since': pd.iso(now), 'sent': {}})
    sent = box.setdefault('sent', {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, a in sent.items() if (pd.utc(a.get('kickoff')) or now) < limit]:
        del sent[eid]
    n = 0
    for eid, ev in sorted(state.get('events', {}).items(), key=lambda kv: str(kv[1].get('starts'))):
        groups = evaluate(ev, now)
        done = set((sent.get(eid) or {}).get('groups') or [])
        new = {g: rows for g, rows in groups.items() if g not in done}
        if not new:
            continue
        card = mkt.close_card(ev, pd.utc(ev.get('starts')), _cov(ev, pd.utc(ev.get('starts'))))
        odds = {g: {b: (card.get(key) or {}).get('c') for b, _, key in BETS[g]} for g in new}
        status = send(message(ev, new))
        if status == 'falhou':
            continue                        # tenta outra vez na próxima execução
        rec = sent.setdefault(eid, {'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'),
                                    'league': ev.get('league'), 'groups': [], 'sends': []})
        rec['groups'] = sorted(done | set(new))
        rec['sends'].append({'at': pd.iso(now), 'status': status, 'odds': odds,
                             'groups': {g: [[k, round(d, 2)] for k, d in rows] for g, rows in new.items()}})
        n += status == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real."""
    sent = (state.get(BOX) or {}).get('sent') or {}
    for eid, rec in list(sent.items()):
        for s in rec.get('sends') or []:
            if s.get('status') != mark:
                continue
            if result == 'falhou':          # volta a tentar: tira os grupos desse envio
                rec['groups'] = sorted(set(rec.get('groups') or []) - set(s.get('groups') or {}))
                rec['sends'].remove(s)
                if not rec['sends']:
                    del sent[eid]
            else:
                s['status'] = result
            return


# ------------------------------------------------------------------ página (separador «Quedas múltiplas»)
def _quarter(diff, line):
    parts = [line] if float(line * 2).is_integer() else [line - 0.25, line + 0.25]
    return sum((1 if diff + p > 0 else -1 if diff + p < 0 else 0) for p in parts) / len(parts)


def outcome(key, h, a):
    """1 ganha, 0,5 meia, 0 nula, −0,5 meia perdida, −1 perdida."""
    m = mkt.parse(key)
    if m['type'] == 'ml':
        act = 'home' if h > a else 'away' if a > h else 'draw'
        return 1 if m['side'] == act else -1
    if m['type'] == 'tot':
        return _quarter(h + a, -m['line']) if m['side'] == 'over' else _quarter(-(h + a), m['line'])
    if m['type'] == 'ah':
        return _quarter(h - a, m['line']) if m['side'] == 'home' else _quarter(a - h, -m['line'])
    return None


def profit(r, odd):
    if r is None or not odd:
        return None
    return r * (odd - 1) if r > 0 else r


def _score(g):
    ft = (g or {}).get('ft')
    if isinstance(ft, list) and len(ft) == 2 and all(isinstance(v, int) for v in ft):
        return ft
    return None


def rows(state):
    """Uma linha por grupo alertado, com as apostas liquidadas quando há resultado."""
    sent = (state.get(BOX) or {}).get('sent') or {}
    games = state.get('games') or {}
    out = []
    for eid, rec in sent.items():
        g = games.get(eid) or {}
        ft = _score(g)
        mk = g.get('mk') or {}
        for snd in rec.get('sends') or []:
            if snd.get('status') not in ('entregue', SILENT):
                continue
            lead = None
            ko, at = pd.utc(rec.get('kickoff')), pd.utc(snd.get('at'))
            if ko and at:
                lead = round((ko - at).total_seconds() / 3600, 2)
            for grp, drops_ in (snd.get('groups') or {}).items():
                bets = {}
                for b, lbl, key in BETS.get(grp, ()):
                    odd = ((snd.get('odds') or {}).get(grp) or {}).get(b)
                    src = 'alerta'
                    if not odd:                                   # envios de 20/12 antes de guardarmos a odd
                        odd, src = (mk.get(key) or {}).get('c'), 'fecho'
                    r = outcome(key, *ft) if ft and odd else None
                    pl = profit(r, odd)
                    bets[b] = {'odd': odd, 'src': src, 'r': r, 'pl': None if pl is None else round(pl, 4)}
                out.append({'eid': eid, 'kickoff': rec.get('kickoff'), 'home': rec.get('home'), 'away': rec.get('away'),
                            'league': rec.get('league'), 'at': snd.get('at'), 'lead_h': lead, 'group': grp,
                            'markets': [k for k, _ in drops_], 'n': len(drops_),
                            'max_drop': max(d for _, d in drops_) if drops_ else None, 'ft': ft, 'bets': bets})
    out.sort(key=lambda r: (r['kickoff'] or '', r['eid'], r['at'] or ''))
    return out


def prereg(all_rows, now):
    """Quádruplas da regra pré-registada, por ordem de início; uma perna por jogo (o 1.º grupo que encaixa)."""
    since = pd.utc(PREREG['since'])
    legs, seen = [], set()
    for r in all_rows:
        if r['eid'] in seen or r['group'] not in PREREG['legs'] or (pd.utc(r['at']) or since) < since:
            continue
        bet = r['bets'].get(PREREG['legs'][r['group']]) or {}
        if not bet.get('odd'):
            continue
        seen.add(r['eid'])
        legs.append({'eid': r['eid'], 'kickoff': r['kickoff'], 'home': r['home'], 'away': r['away'], 'group': r['group'],
                     'bet': PREREG['legs'][r['group']], 'odd': bet['odd'], 'r': bet['r'], 'ft': r['ft']})
    size, multis = PREREG['size'], []
    for i in range(0, len(legs) - size + 1, size):
        m = legs[i:i + size]
        rs = [x['r'] for x in m]
        # retorno por perna: ganha = odd, meia ganha = (odd+1)/2, nula = 1, meia perdida = 1/2, perdida = 0
        ret = 1.0
        for x in m:
            if x['r'] is not None:
                ret *= {1: x['odd'], 0.5: (x['odd'] + 1) / 2, 0: 1.0, -0.5: 0.5, -1: 0.0}[x['r']]
        if -1 in rs:
            state_, ret = 'perdida', 0.0
        elif None in rs:
            state_, ret = 'por liquidar', None
        else:
            state_ = 'ganha' if ret > 1 + 1e-9 else 'perdida' if ret < 1 - 1e-9 else 'devolvida'
        odd = 1.0
        for x in m:
            odd *= x['odd']
        multis.append({'legs': [x['eid'] for x in m], 'odd': round(odd, 3), 'state': state_,
                       'pl': None if state_ == 'por liquidar' else round(ret - 1, 3)})
    return dict(PREREG, legs_list=legs, multiples=multis, open_legs=len(legs) % size)


def public(state, now):
    all_rows = rows(state)
    return {'since': (state.get(BOX) or {}).get('since'), 'drop_min': DROP_MIN, 'min_markets': MIN_MARKETS,
            'bets': {g: [[b, lbl, key] for b, lbl, key in v] for g, v in BETS.items()},
            'rows': all_rows, 'prereg': prereg(all_rows, now)}
