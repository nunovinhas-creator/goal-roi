"""Mercados de jogo inteiro (futebol): chaves, leitura das odds da pinnapi, fichas de fecho e liquidação.

Chaves (uma por seleção):
  ml|home  ml|draw  ml|away                    1X2
  ah|<h>|home  ah|<h>|away                     handicap asiático; <h> = handicap da equipa da casa (ex.: -0.75)
  tot|<L>|over  tot|<L>|under                  total de golos
  tt|home|<L>|over  tt|away|<L>|under ...      golos de cada equipa
  dc|1x  dc|x2  dc|12  btts|yes  btts|no        dupla hipótese e ambas marcam (sem odd própria na recolha;
                                               o cérebro usa a odd justa calculada a partir do 1X2 / golos por equipa)
Linhas .25/.75 são divididas em duas meias apostas. Só tempo regulamentar.
"""

import pinnacle_drops as pd

AH_MAX = 2.0
TOT_RANGE = (0.5, 5.5)
TT_RANGE = (0.5, 3.5)
WINDOWS = (('drop', 24), ('d6', 6), ('d2', 2))


def num(x):
    """Formato estável da linha na chave: 2.5 -> '2.5', -0.0 -> '0', 1.0 -> '1'."""
    x = float(x) + 0.0
    return ('%g' % x) if x != 0 else '0'


def _price(x):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return x if x > 1 else None


def snapshot(event):
    """Evento da pinnapi -> {chave: odd} do jogo inteiro (num_0)."""
    p = ((event.get('periods') or {}).get('num_0') or {})
    out = {}
    ml = p.get('money_line') or {}
    for side in ('home', 'draw', 'away'):
        v = _price(ml.get(side))
        if v:
            out['ml|' + side] = v
    for s in (p.get('spreads') or {}).values():
        try:
            h = float(s.get('hdp'))
        except (TypeError, ValueError):
            continue
        if abs(h) > AH_MAX:
            continue
        for side in ('home', 'away'):
            v = _price(s.get(side))
            if v:
                out['ah|%s|%s' % (num(h), side)] = v
    for t in (p.get('totals') or {}).values():
        try:
            L = float(t.get('points'))
        except (TypeError, ValueError):
            continue
        if not (TOT_RANGE[0] <= L <= TOT_RANGE[1]):
            continue
        for side in ('over', 'under'):
            v = _price(t.get(side))
            if v:
                out['tot|%s|%s' % (num(L), side)] = v
    tts = p.get('team_totals') or {}
    if not tts:                                   # só a linha principal de cada equipa
        tts = {k: {'x': v} for k, v in (p.get('team_total') or {}).items() if isinstance(v, dict)}
    for team in ('home', 'away'):
        block = tts.get(team) or {}
        for t in block.values() if isinstance(block, dict) else []:
            if not isinstance(t, dict):
                continue
            try:
                L = float(t.get('points'))
            except (TypeError, ValueError):
                continue
            if not (TT_RANGE[0] <= L <= TT_RANGE[1]):
                continue
            for side in ('over', 'under'):
                v = _price(t.get(side))
                if v:
                    out['tt|%s|%s|%s' % (team, num(L), side)] = v
    return out


def record(ev, snap, ts):
    """Guarda só as mudanças: ev['mk'][chave] = [[ts, odd], ...]."""
    mk = ev.setdefault('mk', {})
    for k, v in snap.items():
        rows = mk.setdefault(k, [])
        if not rows or rows[-1][1] != v:
            rows.append([ts, v])
    mark_seen(ev, snap, ts)


def mark_seen(ev, snap, ts):
    """Hora em que cada odd foi vista pela última vez, mudasse ou não: a série `mk` só diz quando mudou.

    ev['last_seen'] = última fotografia com o jogo. ev['gone'] = {chave: hora}, só para as seleções que já não vinham
    nessa fotografia (a Pinnacle retira linhas e mantém o jogo), com a última em que vinham; None = não se sabe (retirada
    antes de 22/12/2026, quando isto não se gravava). Uma linha que volta sai de `gone`."""
    gone = ev.setdefault('gone', {})
    for k in ev.get('mk') or {}:
        if k in snap:
            gone.pop(k, None)
        elif k not in gone:
            gone[k] = ev.get('last_seen')
    ev['last_seen'] = ts


def seen_at(ev, key):
    """Hora (ISO) da última fotografia em que a seleção `key` vinha, ou None se não se sabe."""
    gone = ev.get('gone') or {}
    return gone[key] if key in gone else ev.get('last_seen')


def close_card(ev, kickoff, coverage_h, min_cov=None):
    """Ficha de fecho: {chave: {'o','p6','p2','c','drop','d6','d2'}}; janela não acompanhada inteira -> None."""
    min_cov = min_cov or {'drop': 20, 'd6': 6, 'd2': 2}
    card = {}
    for k, rows in (ev.get('mk') or {}).items():
        ser = sorted((pd.utc(r[0]), r[1]) for r in rows)
        oc = pd.open_close(ser, kickoff)
        if not oc:
            continue
        c = {'o': oc[0], 'c': oc[1]}
        for key, h in WINDOWS:
            o = pd.open_close(ser, kickoff, h)
            c['p%d' % h if h != 24 else 'o'] = o[0]
            c[key] = pd.drop_pct(o[0], o[1]) if coverage_h >= min_cov[key] else None
        card[k] = c
    return card


def parse(key):
    p = key.split('|')
    if p[0] == 'ml':
        return {'type': 'ml', 'side': p[1]}
    if p[0] == 'ah':
        return {'type': 'ah', 'line': float(p[1]), 'side': p[2]}
    if p[0] == 'tot':
        return {'type': 'tot', 'line': float(p[1]), 'side': p[2]}
    if p[0] == 'tt':
        return {'type': 'tt', 'team': p[1], 'line': float(p[2]), 'side': p[3]}
    if p[0] == 'dc' and p[1] in ('1x', 'x2', '12'):
        return {'type': 'dc', 'side': p[1]}
    if p[0] == 'btts' and p[1] in ('yes', 'no'):
        return {'type': 'btts', 'side': p[1]}
    raise ValueError(key)


def _parts(line):
    return [line - 0.25, line + 0.25] if abs(line * 4) % 2 == 1 else [line]


def settle(key, odds, hg, ag):
    """Unidades por 1 apostado na seleção `key` à odd `odds`, com hg-ag golos no tempo regulamentar."""
    m = parse(key)
    if m['type'] == 'ml':
        won = {'home': hg > ag, 'draw': hg == ag, 'away': ag > hg}[m['side']]
        return round(odds - 1, 4) if won else -1.0
    if m['type'] == 'dc':
        won = {'1x': hg >= ag, 'x2': ag >= hg, '12': hg != ag}[m['side']]
        return round(odds - 1, 4) if won else -1.0
    if m['type'] == 'btts':
        won = (hg > 0 and ag > 0) == (m['side'] == 'yes')
        return round(odds - 1, 4) if won else -1.0
    res = []
    for part in _parts(m['line']):
        if m['type'] == 'ah':
            diff = (hg - ag + part) if m['side'] == 'home' else (ag - hg - part)
        elif m['type'] == 'tot':
            diff = (hg + ag - part) if m['side'] == 'over' else (part - hg - ag)
        else:
            g = hg if m['team'] == 'home' else ag
            diff = (g - part) if m['side'] == 'over' else (part - g)
        res.append((odds - 1) if diff > 0 else 0.0 if diff == 0 else -1.0)
    return round(sum(res) / len(res), 4)


def opposite(key):
    """Seleção contrária no mesmo mercado e linha (1X2 não tem uma só contrária -> None)."""
    m = parse(key)
    if m['type'] in ('ml', 'dc'):
        return None
    if m['type'] == 'btts':
        return 'btts|' + ('no' if m['side'] == 'yes' else 'yes')
    if m['type'] == 'ah':
        return 'ah|%s|%s' % (num(m['line']), 'away' if m['side'] == 'home' else 'home')
    if m['type'] == 'tot':
        return 'tot|%s|%s' % (num(m['line']), 'under' if m['side'] == 'over' else 'over')
    return 'tt|%s|%s|%s' % (m['team'], num(m['line']), 'under' if m['side'] == 'over' else 'over')


def main_line(card, prefix, sides):
    """Linha mais equilibrada (odds dos dois lados mais próximas) de um mercado com linhas: 'ah' ou 'tot' ou 'tt|home'."""
    best, gap = None, 9e9
    lines = {}
    for k in card:
        if k.startswith(prefix + '|'):
            lines.setdefault(k[len(prefix) + 1:].rsplit('|', 1)[0], {})[k.rsplit('|', 1)[1]] = card[k]['c']
    for L, d in lines.items():
        if all(s in d for s in sides) and abs(d[sides[0]] - d[sides[1]]) < gap:
            best, gap = L, abs(d[sides[0]] - d[sides[1]])
    return best


def check_ah_sign(cards):
    """Diagnóstico: em jogos com a casa favorita no 1X2, a linha principal do handicap deve ser negativa."""
    agree = disagree = 0
    for card in cards:
        mh, ma = (card.get('ml|home') or {}).get('c'), (card.get('ml|away') or {}).get('c')
        L = main_line(card, 'ah', ('home', 'away'))
        if not (mh and ma and L) or abs(mh - ma) < 0.5 or float(L) == 0:
            continue
        if (mh < ma) == (float(L) < 0):
            agree += 1
        else:
            disagree += 1
    return {'agree': agree, 'disagree': disagree}
