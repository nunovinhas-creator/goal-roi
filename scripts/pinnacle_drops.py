"""Drops Pinnacle — testa as regras de quedas de totais com o histórico de odds da Pinnacle (OddsPapi).

Regras fixadas a 07/12/2026 (análise de 42 jogos do oddsalerter, 06/12/2026; hipóteses de um só fim de semana):
  R1  Uma linha Under cai >= 8 %                                   -> Over 2.5
  R2  Quedas nos dois sentidos (um Over e um Under caem >= 4 %)    -> Over 2.5
  R3  Over 2.5 ou Over 3.5 cai entre 5 e 8 %                       -> esse Over
  RC  Combinada: R1 ou R3, sem queda no Over 3 nem queda > 10 % num Over -> Over 2.5
  B0  Controlo: amostra fixa de 25 % dos jogos (por hash)          -> Over 2.5
Queda = 1 - odd de fecho / odd de abertura, nas 24 h antes do início (abertura = preço em vigor 24 h antes).
Aposta à odd de fecho da Pinnacle (e com -2 %). Só totais de golos do tempo regulamentar.

Pedidos à OddsPapi:
  /v4/historical-odds  grátis (não gasta quota), 5 s entre chamadas, só jogos terminados
  /v4/fixtures         1 pedido por dia de jogos;  /v4/scores 1 por jogo;  /v4/markets 1 (catálogo, uma vez)
Por dia analisa uma amostra fixa de jogos (os primeiros por hash). Resultados: primeiro pela BSD (grátis, nomes iguais e
hora compatível, um só candidato); o que faltar, pela OddsPapi /scores dentro da quota mensal com reserva, só para
jogos com regra e para a amostra de controlo (25 %, por hash com sal). A escolha dos jogos nunca depende do resultado. A chave nunca é impressa.

    python3 scripts/pinnacle_drops.py --state estado.json --out pinnacle.json
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

if str(Path(__file__).resolve().parent) not in sys.path:     # settlement / results_extra ao lado deste ficheiro
    sys.path.insert(0, str(Path(__file__).resolve().parent))

BASE = 'https://api.oddspapi.io/v4'
SPORT = 10
STATE_VERSION = 2   # 2: repõe os dias marcados como feitos com 0 jogos na 1.ª versão da lista
RULES_VERSION = 'pinnacle_drops_v1_2026-12-07'
WINDOW_H = 24
MIN_DROP = 4.0          # queda mínima para contar como sinal (como no oddsalerter)
BASELINE_SHARE = 0.25   # fração dos jogos sem regra a liquidar (amostra fixa por hash)
WAIT = {'historical-odds': 5.2, 'fixtures': 2.2, 'scores': 1.1, 'markets': 1.1, 'account': 1.1}
RULES = {
    'R1': ('Under cai ≥ 8 %', 'Uma linha Under cai 8 % ou mais', 'Over 2.5'),
    'R2': ('Quedas nos dois sentidos', 'Um Over e um Under caem 4 % ou mais', 'Over 2.5'),
    'R3': ('Over 2.5/3.5 cai 5–8 %', 'Queda moderada no Over 2.5 ou 3.5', 'esse Over'),
    'RC': ('Regra combinada', 'R1 ou R3, sem queda no Over 3 nem Over a cair > 10 %', 'Over 2.5'),
    'B0': ('Controlo: amostra de jogos', 'Sem filtro, 25 % dos jogos escolhidos por sorteio fixo', 'Over 2.5'),
}
# Varrimento (registado a 07/12/2026, antes de qualquer jogo de 08/12): só os jogos a partir de SWEEP_FROM contam como
# prospetivos; os anteriores (5–6/12, que inspiraram as regras) ficam como exploratórios.
SWEEP_FROM = '2026-12-08'
SWEEP_LINES = (1.5, 2.5, 3.5)
SWEEP_WINDOWS = (('24h', 'drop'), ('6h', 'd6'), ('2h', 'd2'))
SWEEP_BANDS = ((3, 5), (5, 8), (8, 12), (12, 100))
SWEEP_CELLS = len(SWEEP_LINES) * 2 * len(SWEEP_WINDOWS) * len(SWEEP_BANDS)
CALIBRATION_BINS = ((0, .4), (.4, .5), (.5, .6), (.6, .7), (.7, 1.01))
REANALYSE_MAX = 400
SOFT_BOOK = '1xbet'                      # casa onde o Nuno aposta: mesmas fichas, para medir o atraso face à Pinnacle
HIST_BOOKS = 'pinnacle,' + SOFT_BOOK    # um só pedido /historical-odds (grátis) traz as duas casas
BUCKETS = [('< 4 %', 0, 4), ('4–6 %', 4, 6), ('6–8 %', 6, 8), ('8–10 %', 8, 10), ('≥ 10 %', 10, 1e9)]


class ApiError(RuntimeError):
    def __init__(self, status, code, message='', retry_ms=None):
        super().__init__('%s %s' % (status, code))
        self.status, self.code, self.message, self.retry_ms = status, code, message, retry_ms


def utc(s):
    if not s:
        return None
    d = dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def iso(d):
    return d.astimezone(dt.timezone.utc).isoformat().replace('+00:00', 'Z')


def hkey(fixture_id):
    return hashlib.sha256(str(fixture_id).encode()).hexdigest()


class Client:
    def __init__(self, key, state, opener=urllib.request.urlopen, sleep=time.sleep, clock=time.monotonic):
        self.key, self.state, self.opener, self.sleep, self.clock = key, state, opener, sleep, clock
        self.last = {}

    def get(self, path, **params):
        for attempt in range(4):
            try:
                return self._get(path, **params)
            except ApiError as e:
                if e.status != 429 or attempt == 3:
                    raise
                self.sleep(min(30.0, max((e.retry_ms or 0) / 1000.0, WAIT.get(path, 1.1)) + 0.5 * (attempt + 1)))

    def _get(self, path, **params):
        wait = WAIT.get(path, 1.1) - (self.clock() - self.last.get(path, -1e9))
        if wait > 0:
            self.sleep(wait)
        params['apiKey'] = self.key
        url = '%s/%s?%s' % (BASE, path, urllib.parse.urlencode(params))
        req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'goal-roi-pinnacle-drops'})
        try:
            self.last[path] = self.clock()
            with self.opener(req, timeout=60) as r:
                body = json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            try:
                err = json.loads(e.read().decode('utf-8')).get('error') or {}
            except (ValueError, AttributeError):
                err = {}
            raise ApiError(e.code, err.get('code') or 'HTTP_%s' % e.code, err.get('message') or '', err.get('retryMs')) from None
        finally:
            if path not in ('historical-odds', 'account'):
                usage = self.state.setdefault('usage', {})
                usage['used'] = usage.get('used', 0) + 1
        return body


# --------------------------------------------------------------------------------------------- análise

def totals_catalog(markets):
    """Catálogo /v4/markets -> {marketId: {'line', 'over', 'under'}} para totais de golos do tempo regulamentar."""
    out = {}
    for m in markets or []:
        if m.get('sportId') not in (None, SPORT) or m.get('playerProp'):
            continue
        if str(m.get('marketType') or '').lower() != 'totals' or str(m.get('period') or '').lower() != 'fulltime':
            continue
        name = str(m.get('marketName') or '').lower()
        if any(w in name for w in ('corner', 'card', 'booking', 'team', 'home', 'away', 'half', 'asian handicap')):
            continue
        outs = {str(o.get('outcomeName') or '').strip().lower(): o.get('outcomeId') for o in m.get('outcomes') or []}
        if 'over' in outs and 'under' in outs and m.get('handicap') is not None:
            out[str(m['marketId'])] = {'line': float(m['handicap']), 'over': str(outs['over']), 'under': str(outs['under'])}
    return out


def catalog_types(markets):
    """Resumo do catálogo de futebol por (marketType, period): quantos, nomes, linhas e resultados de exemplo."""
    out = {}
    for m in markets or []:
        if m.get('sportId') not in (None, SPORT) or m.get('playerProp'):
            continue
        k = '%s|%s' % (m.get('marketType'), m.get('period'))
        d = out.setdefault(k, {'count': 0, 'names': [], 'handicaps': [], 'outcomes': [], 'ids': []})
        d['count'] += 1
        for f, v in (('names', m.get('marketName')), ('handicaps', m.get('handicap')), ('ids', m.get('marketId')),
                     ('outcomes', '/'.join(str(o.get('outcomeName')) for o in m.get('outcomes') or []))):
            if v not in d[f] and len(d[f]) < 8:
                d[f].append(v)
    return out


MK_AH_MAX, MK_TOT, MK_TT = 2.0, (0.5, 5.5), (0.5, 3.5)


def _num(x):
    x = float(x) + 0.0
    return ('%g' % x) if x != 0 else '0'


def mk_catalog(markets):
    """Catálogo /v4/markets -> {marketId: {'prefix', 'outcomes': {outcomeId: lado}}} para o tempo regulamentar:
    1X2, handicap asiático (handicap da equipa da casa, a confirmar com o 1X2), totais e golos por equipa.
    Chaves finais iguais às da recolha ao vivo (markets.py)."""
    out = {}
    for m in markets or []:
        if m.get('sportId') not in (None, SPORT) or m.get('playerProp'):
            continue
        typ, period = str(m.get('marketType') or ''), str(m.get('period') or '').lower()
        if period != 'fulltime':
            continue
        outs = {str(o.get('outcomeName') or '').strip().lower(): str(o.get('outcomeId')) for o in m.get('outcomes') or []}
        h = m.get('handicap')
        try:
            h = float(h) if h is not None else None
        except (TypeError, ValueError):
            continue
        mid = str(m.get('marketId'))
        if typ == '1x2' and {'1', 'x', '2'} <= set(outs):
            out[mid] = {'prefix': 'ml', 'outcomes': {outs['1']: 'home', outs['x']: 'draw', outs['2']: 'away'}}
        elif typ == 'spreads' and h is not None and abs(h) <= MK_AH_MAX and {'1', '2'} <= set(outs):
            out[mid] = {'prefix': 'ah|' + _num(h), 'outcomes': {outs['1']: 'home', outs['2']: 'away'}}
        elif typ == 'totals' and h is not None and MK_TOT[0] <= h <= MK_TOT[1] and {'over', 'under'} <= set(outs):
            name = str(m.get('marketName') or '').lower()
            if any(w in name for w in ('corner', 'card', 'booking', 'team', 'half')):
                continue
            out[mid] = {'prefix': 'tot|' + _num(h), 'outcomes': {outs['over']: 'over', outs['under']: 'under'}}
        elif typ in ('teamtotals-team1', 'teamtotals-team2') and h is not None and MK_TT[0] <= h <= MK_TT[1] \
                and {'over', 'under'} <= set(outs):
            team = 'home' if typ.endswith('team1') else 'away'
            out[mid] = {'prefix': 'tt|%s|%s' % (team, _num(h)), 'outcomes': {outs['over']: 'over', outs['under']: 'under'}}
    return out


def analyse_mk(history, catalog, kickoff, ah_flip=False, book='pinnacle'):
    """Ficha {chave: {'o','p6','p2','c'}} com a série completa da casa (abertura 24 h, 6 h, 2 h, fecho).
    book='pinnacle' por omissão; SOFT_BOOK ('1xbet') dá a mesma ficha para a casa onde o Nuno aposta."""
    card = {}
    for mid, market in book_markets(history, book).items():
        meta = catalog.get(str(mid))
        if not meta:
            continue
        prefix = meta['prefix']
        if ah_flip and prefix.startswith('ah|'):
            prefix = 'ah|' + _num(-float(prefix[3:]))
        for oid, side in meta['outcomes'].items():
            rows = series((market.get('outcomes') or {}).get(oid))
            oc = open_close(rows, kickoff)
            if not oc:
                continue
            c = {'o': oc[0], 'c': oc[1]}
            for hrs in (6, 2):
                c['p%d' % hrs] = open_close(rows, kickoff, hrs)[0]
            card[prefix + '|' + side] = c
    return card


def ah_check(cards):
    """Com a casa claramente favorita no 1X2, a linha de handicap mais equilibrada deve ser negativa (casa dá golos)."""
    agree = disagree = 0
    for card in cards:
        mh, ma = (card.get('ml|home') or {}).get('c'), (card.get('ml|away') or {}).get('c')
        best, gap = None, 9e9
        for k, v in card.items():
            if k.startswith('ah|') and k.endswith('|home'):
                a = card.get(k[:-4] + 'away')
                if a and abs(v['c'] - a['c']) < gap:
                    best, gap = float(k.split('|')[1]), abs(v['c'] - a['c'])
        if not (mh and ma and best) or abs(mh - ma) < 0.5:
            continue
        if (mh < ma) == (best < 0):
            agree += 1
        else:
            disagree += 1
    return agree, disagree


def settle_ah_orientation(state, log=print):
    """Decide uma vez, com >= 30 jogos, se o handicap da OddsPapi é o da casa (ou o contrário); se a evidência for
    confusa, o handicap do histórico é posto de parte. Corrige as fichas já feitas."""
    ah = state.setdefault('ah_orientation', {})
    if ah.get('decided'):
        return ah
    cards = [g['mk'] for g in state['games'].values() if g.get('mk')]
    agree, disagree = ah_check(cards)
    ah.update(agree=agree, disagree=disagree)
    if agree + disagree < 30:
        return ah
    ah['decided'] = True
    if agree >= 0.9 * (agree + disagree):
        ah['use'], ah['flip'] = True, False
    elif disagree >= 0.9 * (agree + disagree):
        ah['use'], ah['flip'] = True, True
    else:
        ah['use'], ah['flip'] = False, False
    for g in state['games'].values():
        card = g.get('mk')
        if not card:
            continue
        if not ah['use']:
            g['mk'] = {k: v for k, v in card.items() if not k.startswith('ah|')}
        elif ah['flip']:
            g['mk'] = {('ah|%s|%s' % (_num(-float(k.split('|')[1])), k.split('|')[2]) if k.startswith('ah|') else k): v
                       for k, v in card.items()}
    log('handicap do histórico: %s (%d a favor, %d contra)' % ('invertido' if ah['flip'] else 'usado' if ah['use'] else 'posto de parte', agree, disagree))
    return ah


def book_markets(history, book='pinnacle'):
    books = (history or {}).get('bookmakers') or {}
    for slug in sorted(books):
        if slug == book or slug.startswith(book):
            return books[slug].get('markets') or {}
    return {}


def pinnacle_markets(history):
    return book_markets(history, 'pinnacle')


def series(outcome):
    rows = []
    for rows_ in ((outcome or {}).get('players') or {}).values():
        for r in rows_ or []:
            t, p = utc(r.get('createdAt')), r.get('price')
            if t and p and r.get('active', True) is not False and float(p) > 1:
                rows.append((t, float(p)))
    return sorted(rows)


def open_close(rows, kickoff, window_h=WINDOW_H):
    """(abertura, fecho) nas window_h horas antes do início; None se não houver preço antes do início."""
    before = [r for r in rows if r[0] < kickoff]
    if not before:
        return None
    start = kickoff - dt.timedelta(hours=window_h)
    prior = [r for r in before if r[0] <= start]
    opening = prior[-1] if prior else before[0]
    return opening[1], before[-1][1]


def drop_pct(o, c):
    return round((1 - c / o) * 100, 2) if o and c and c < o else 0.0


def analyse(history, catalog, kickoff):
    """-> {'lines': [{line, side, open, close, drop}], 'close_o25': odd, 'close_o35': odd} só com a Pinnacle."""
    lines = []
    for mid, market in pinnacle_markets(history).items():
        meta = catalog.get(str(mid))
        if not meta:
            continue
        outcomes = market.get('outcomes') or {}
        for side in ('over', 'under'):
            rows = series(outcomes.get(meta[side]))
            oc = open_close(rows, kickoff)
            if oc:
                x = {'line': meta['line'], 'side': side, 'open': oc[0], 'close': oc[1], 'drop': drop_pct(*oc)}
                for h, k in ((6, 'd6'), (2, 'd2')):        # quedas nas últimas 6 h e 2 h (preço em vigor nesse instante)
                    o = open_close(rows, kickoff, h)
                    x['p%d' % h], x[k] = o[0], drop_pct(*o)
                lines.append(x)
    lines.sort(key=lambda x: (x['line'], x['side']))
    close = lambda L: next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == L), None)
    return {'lines': lines, 'close_o25': close(2.5), 'close_o35': close(3.5)}


def rules(a):
    """Regras que disparam -> {regra: {'line', 'odds'}} (aposta Over à odd de fecho da Pinnacle)."""
    lines = a['lines']
    over = [x for x in lines if x['side'] == 'over']
    under = [x for x in lines if x['side'] == 'under']
    max_u = max([x['drop'] for x in under] or [0])
    max_o = max([x['drop'] for x in over] or [0])
    out = {}
    o25 = {'line': 2.5, 'odds': a['close_o25']} if a['close_o25'] else None
    r1 = max_u >= 8
    r2 = max_u >= MIN_DROP and max_o >= MIN_DROP
    r3 = next(({'line': x['line'], 'odds': x['close']} for x in sorted(over, key=lambda x: x['line'])
               if x['line'] in (2.5, 3.5) and 5 <= x['drop'] <= 8), None)
    avoid = any(x['line'] == 3.0 and x['drop'] >= MIN_DROP for x in over) or max_o > 10
    if r1 and o25:
        out['R1'] = o25
    if r2 and o25:
        out['R2'] = o25
    if r3:
        out['R3'] = r3
    if (r1 or r3) and not avoid and o25:
        out['RC'] = o25
    if o25:
        out['B0'] = o25
    return out, {'max_under': max_u, 'max_over': max_o, 'avoid': avoid}


def settle_side(side, line, odds, goals):
    """Over/Under `line` à odd `odds` -> unidades por 1 apostado."""
    if side == 'over':
        return settle(line, odds, goals)
    parts = [line - 0.25, line + 0.25] if abs(line * 4) % 2 == 1 else [line]
    res = [(odds - 1) if goals < p else 0.0 if goals == p else -1.0 for p in parts]
    return round(sum(res) / len(res), 4)


def settle(line, odds, goals):
    """Over `line` à odd `odds` com `goals` golos -> unidades por 1 apostado (linhas .25/.75 divididas)."""
    parts = [line - 0.25, line + 0.25] if abs(line * 4) % 2 == 1 else [line]
    res = [(odds - 1) if goals > p else 0.0 if goals == p else -1.0 for p in parts]
    return round(sum(res) / len(res), 4)


def final_goals(scores):
    """/v4/scores -> golos no tempo regulamentar, ou None se o formato não for claro."""
    per = (scores or {}).get('scores') or {}
    per = per.get('periods', per) if isinstance(per, dict) else {}
    for k in ('fulltime', 'result'):
        if isinstance(per.get(k), dict):
            p = per[k]
            if p.get('participant1Score') is not None and p.get('participant2Score') is not None:
                return int(p['participant1Score']) + int(p['participant2Score']), (int(p['participant1Score']), int(p['participant2Score']))
    keys = sorted(per)
    if keys == ['1', '2'] and all(isinstance(per[k], dict) for k in keys):
        h = sum(int(per[k].get('participant1Score') or 0) for k in keys)
        a = sum(int(per[k].get('participant2Score') or 0) for k in keys)
        return h + a, (h, a)
    return None


# --------------------------------------------------------------------------------------------- relatório
# B0, a taxa de referência e o mapa das quedas usam só a amostra de controlo: os jogos com regra têm sempre resultado
# e enviesariam estas contas.

def summary(games):
    def blank(r):
        return {'label': RULES[r][0], 'description': RULES[r][1], 'bet': RULES[r][2], 'bets': 0, 'settled': 0, 'wins': 0,
                'pushes': 0, 'units': 0.0, 'units_2': 0.0, 'inv_odds': 0.0}
    by = {r: blank(r) for r in RULES}
    for g in games.values():
        for r, bet in (g.get('rules') or {}).items():
            if r not in by or (r == 'B0' and not in_sample(g['fixtureId'])):
                continue
            s = by[r]
            s['bets'] += 1
            if g.get('goals') is None or not bet.get('odds'):
                continue
            u = settle(bet['line'], bet['odds'], g['goals'])
            u2 = settle(bet['line'], 1 + (bet['odds'] - 1) * 0.98, g['goals'])
            s['settled'] += 1
            s['wins'] += 1 if u > 0 else 0
            s['pushes'] += 1 if u == 0 else 0
            s['units'] = round(s['units'] + u, 4)
            s['units_2'] = round(s['units_2'] + u2, 4)
            s['inv_odds'] += 1 / bet['odds']
    for s in by.values():
        n = s.pop('inv_odds')
        s['roi'] = round(s['units'] / s['settled'], 4) if s['settled'] else None
        s['roi_2'] = round(s['units_2'] / s['settled'], 4) if s['settled'] else None
        s['hit'] = round(s['wins'] / s['settled'], 4) if s['settled'] else None
        s['need'] = round(n / s['settled'], 4) if s['settled'] else None
    return by


def buckets(games):
    out = {}
    for side, key in (('under', 'max_under'), ('over', 'max_over')):
        rows = []
        for label, lo, hi in BUCKETS:
            sel = [g for g in games.values() if g.get('goals') is not None and in_sample(g['fixtureId'])
                   and lo <= (g.get('signals') or {}).get(key, 0) < hi]
            n = len(sel)
            rows.append({'label': label, 'games': n, 'over25': sum(1 for g in sel if g['goals'] >= 3),
                         'rate': round(sum(1 for g in sel if g['goals'] >= 3) / n, 4) if n else None})
        out[side] = rows
    return out


def safe_account(acc):
    """Só o limite e a contagem de pedidos: a resposta de /v4/account traz a chave e o email e nunca é publicada."""
    acc = acc if isinstance(acc, dict) else {}
    return {'request_limit': acc.get('request_limit'), 'request_count': acc.get('request_count')}


def _stats(rows):
    """rows: [(unidades, odd)] -> resumo com teste unilateral (aproximação normal) do acerto contra o necessário."""
    n = len(rows)
    if not n:
        return {'n': 0}
    wins = sum(1 for u, _ in rows if u > 0)
    units = round(sum(u for u, _ in rows), 3)
    need = sum(1 / o for _, o in rows) / n
    hit = wins / n
    z = (hit - need) / math.sqrt(need * (1 - need) / n) if 0 < need < 1 else 0.0
    p = 0.5 * math.erfc(z / math.sqrt(2))
    return {'n': n, 'wins': wins, 'units': units, 'roi': round(units / n, 4), 'hit': round(hit, 4), 'need': round(need, 4),
            'p': round(p, 5)}


def sweep(games):
    """Grelha linha × lado × janela × faixa de queda: apostar no lado que caiu, à odd de fecho. Exploratório
    (antes de SWEEP_FROM) e prospetivo (desde SWEEP_FROM), com correção de Bonferroni sobre SWEEP_CELLS células."""
    cells = []
    settled = [g for g in games.values() if g.get('status') == 'ok' and g.get('goals') is not None]
    for L in SWEEP_LINES:
        for side in ('over', 'under'):
            for wname, key in SWEEP_WINDOWS:
                for lo, hi in SWEEP_BANDS:
                    rows = {'prospective': [], 'exploratory': []}
                    for g in settled:
                        x = next((x for x in g.get('lines') or [] if x['line'] == L and x['side'] == side), None)
                        if not x or x.get(key) is None or not (lo <= x[key] < hi):
                            continue
                        day = g.get('day') or (g.get('kickoff') or '')[:10]
                        bucket = 'prospective' if day >= SWEEP_FROM else 'exploratory'
                        rows[bucket].append((settle_side(side, L, x['close'], g['goals']), x['close']))
                    cell = {'line': L, 'side': side, 'window': wname, 'band': [lo, hi]}
                    for k, v in rows.items():
                        st = _stats(v)
                        if st['n']:
                            st['flag'] = ('promissora' if k == 'prospective' and st['n'] >= 100 and st['p'] < 0.05 / SWEEP_CELLS
                                          else None)
                        cell[k] = st
                    cells.append(cell)
    return {'from': SWEEP_FROM, 'cells_tested': SWEEP_CELLS, 'alpha': round(0.05 / SWEEP_CELLS, 6), 'cells': cells}


def calibration(games):
    """Amostra de controlo: probabilidade de Over 2.5 implícita no fecho da Pinnacle (sem margem) contra a real."""
    rows = []
    for g in games.values():
        if g.get('status') != 'ok' or g.get('goals') is None or not in_sample(g['fixtureId']):
            continue
        o = next((x['close'] for x in g.get('lines') or [] if x['line'] == 2.5 and x['side'] == 'over'), None)
        u = next((x['close'] for x in g.get('lines') or [] if x['line'] == 2.5 and x['side'] == 'under'), None)
        if o and u:
            rows.append(((1 / o) / (1 / o + 1 / u), g['goals'] >= 3))
    out = []
    for lo, hi in CALIBRATION_BINS:
        sel = [r for r in rows if lo <= r[0] < hi]
        out.append({'bin': [lo, min(hi, 1)], 'games': len(sel),
                    'implied': round(sum(r[0] for r in sel) / len(sel), 4) if sel else None,
                    'observed': round(sum(1 for r in sel if r[1]) / len(sel), 4) if sel else None})
    return {'games': len(rows), 'bins': out,
            'brier': round(sum((p - y) ** 2 for p, y in rows) / len(rows), 4) if rows else None}


def _settlement_summary(games, now):
    import settlement as st
    return st.summary(list(games.values()), now)


def _team_totals(games):
    import team_totals as tt   # import tardio: o módulo é independente deste
    return tt.public(games.values(), 'hist')


def public(state, now):
    games = state['games']
    analysed = {k: g for k, g in games.items() if g.get('status') == 'ok'}
    settled = [g for g in analysed.values() if g.get('goals') is not None]
    control = [g for g in settled if in_sample(g['fixtureId'])]
    recent = sorted(analysed.values(), key=lambda g: g['kickoff'], reverse=True)
    show = [g for g in recent if any(r != 'B0' for r in g.get('rules') or {})][:150]
    return {
        'generated_at_utc': iso(now), 'rules_version': RULES_VERSION, 'window_h': WINDOW_H,
        'quota': {'month': state['usage'].get('month'), 'used': state['usage'].get('used', 0),
                  'limit': state['usage'].get('limit'), 'account': safe_account(state.get('account')),
                  'day_allow': state['usage'].get('day_allow')},
        'counts': {'fixtures_seen': len(games), 'with_pinnacle_totals': len(analysed), 'settled': len(settled),
                   'pending_scores': sum(1 for g in analysed.values() if g.get('goals') is None and g.get('score_wanted')),
                   'days_done': len(state['days_done']), 'control_settled': len(control),
                   'over25_rate': round(sum(1 for g in control if g['goals'] >= 3) / len(control), 4) if control else None},
        'rules': summary(analysed),
        'buckets': buckets(analysed),
        'sweep': sweep(analysed),
        'catalog_types': state.get('catalog_types'),
        'calibration': calibration(analysed),
        'games': [{k: v for k, v in g.items() if k != 'mk'} for g in show],
        'mk_games': sum(1 for g in analysed.values() if g.get('mk')),
        'ah_orientation': state.get('ah_orientation'),
        'errors': state.get('errors', [])[-15:],
        'fixtures_debug': state.get('fixtures_debug'),
        'settlement': _settlement_summary(games, now),
        'team_totals': _team_totals(games),
        'note': ('Regras de um só fim de semana (06/12/2026). Menos de 300 apostas liquidadas numa regra = sem conclusão. '
                 'Odds de fecho da Pinnacle; o preço real pode ser pior. Resultados só para jogos com regra e para uma '
                 'amostra fixa dos restantes.'),
    }


# --------------------------------------------------------------------------------------------- execução

def load_state(path):
    try:
        s = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        s = {}
    s['account'] = safe_account(s.get('account')) if s else None   # estados antigos podiam ter a resposta completa
    if s.get('version') != STATE_VERSION:
        s = {'version': STATE_VERSION, 'catalog': None, 'games': {}, 'days_done': [], 'usage': {}, 'errors': []}
    return s


def account_quota(account):
    """/v4/account -> (limite, pedidos usados) da subscrição ativa, ou (None, None)."""
    subs = (account or {}).get('subscriptions') or []
    cur = (account or {}).get('current_subscription_id')
    sub = next((x for x in subs if x.get('subscription_id') == cur), None) or next((x for x in subs if x.get('is_active')), None)
    if not sub:
        return None, None
    lim, used = sub.get('request_limit'), sub.get('request_count')
    return (int(lim) if isinstance(lim, (int, float)) else None, int(used) if isinstance(used, (int, float)) else None)


# --------------------------------------------------------------------------------------------- resultados BSD
BSD_ROOT = 'https://sports.bzzoiro.com/api/v2/'
DESIG = {'fc', 'cf', 'sc', 'ac', 'afc', 'fk', 'sv', 'sk', 'cd', 'ud', 'sd', 'rc', 'ss', 'as', 'us', 'vfl', 'vfb', 'tsg',
         'bk', 'if', 'ik', 'aik', 'kv', 'krc', 'rsc', 'cs', 'ca', 'cp', 'rcd', 'club', 'de', 'calcio', '1', 'f', 'c'}
BSD_MAX_DAYS_PER_RUN = 8
BSD_TOLERANCE = dt.timedelta(hours=3)


def norm(s):
    s = str(s or '')
    for a, b in (('ø', 'o'), ('Ø', 'O'), ('æ', 'ae'), ('ß', 'ss'), ('ı', 'i'), ('ł', 'l'), ('Ł', 'L'), ('đ', 'd')):
        s = s.replace(a, b)
    s = unicodedata.normalize('NFKD', s)
    s = ''.join(c for c in s if not unicodedata.combining(c)).casefold().replace('&', 'and')
    return ' '.join(re.findall(r'[a-z0-9]+', s))


def core(s):
    w = [x for x in norm(s).split() if x not in DESIG]
    return ' '.join(w) or norm(s)


class BSD:
    """Só leitura. A chave nunca é impressa."""
    def __init__(self, token, opener=urllib.request.urlopen, sleep=time.sleep):
        self.token, self.opener, self.sleep = token, opener, sleep

    def get(self, url):
        if not url.startswith(BSD_ROOT):
            raise ValueError('URL BSD inesperado')
        req = urllib.request.Request(url, headers={'Authorization': 'Token ' + self.token, 'Accept': 'application/json',
                                                   'User-Agent': 'goal-roi-pinnacle/1.0'})
        for k in range(4):
            try:
                with self.opener(req, timeout=40) as r:
                    return json.loads(r.read().decode('utf-8'))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and k < 3:
                    self.sleep(3 * (k + 1))
                    continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if k < 3:
                    self.sleep(3 * (k + 1))
                    continue
                raise

    def finished(self, day):
        out, page = [], self.get(BSD_ROOT + 'events/?' + urllib.parse.urlencode(
            {'limit': 200, 'date_from': day.isoformat(), 'date_to': day.isoformat(), 'status': 'finished'}))
        while page:
            out += page.get('results') or []
            nxt = page.get('next')
            page = self.get(nxt) if nxt else None
        return out


def match_bsd(game, events):
    """Um único jogo BSD com os mesmos nomes (normalizados) e início a menos de 3 h -> (golos, (casa, fora))."""
    kick = utc(game.get('kickoff'))
    h, a = core(game.get('home')), core(game.get('away'))
    found = []
    for e in events:
        if core(e.get('home_team')) != h or core(e.get('away_team')) != a:
            continue
        t = utc(e.get('event_date'))
        hs, as_ = e.get('home_score'), e.get('away_score')
        if t and kick and abs(t - kick) <= BSD_TOLERANCE and isinstance(hs, int) and isinstance(as_, int):
            found.append((hs + as_, (hs, as_)))
    return found[0] if found and len(set(found)) == 1 else None   # vários candidatos só se todos tiverem o mesmo resultado


def settle_bsd(state, bsd, now, deadline, log=print, max_tries=3, tried_key='bsd_tried', everyone=False):
    pending = [g for g in state['games'].values() if g.get('status') == 'ok' and g.get('goals') is None
               and (everyone or g.get('score_wanted'))]
    tried = state.setdefault(tried_key, {})
    days = sorted({g['kickoff'][:10] for g in pending if g.get('kickoff')}, reverse=True)
    days = [d for d in days if tried.get(d, 0) < max_tries][:BSD_MAX_DAYS_PER_RUN]   # cada dia no máximo max_tries vezes
    cache, matched = {}, 0
    for d in days:
        if time.monotonic() > deadline:
            break
        day = dt.date.fromisoformat(d)
        events = []
        for x in (day - dt.timedelta(days=1), day, day + dt.timedelta(days=1)):
            if x not in cache:
                try:
                    cache[x] = bsd.finished(x)
                except (urllib.error.URLError, ValueError, TimeoutError) as e:
                    state.setdefault('errors', []).append({'at': iso(now), 'error': 'BSD %s: %s' % (x, type(e).__name__)})
                    cache[x] = []
            events += cache[x]
        tried[d] = tried.get(d, 0) + 1
        for g in pending:
            if g.get('kickoff', '')[:10] == d and g.get('goals') is None:
                res = match_bsd(g, events)
                if res:
                    g['goals'], g['ft'], g['ft_source'] = res[0], res[1], 'bsd'
                    matched += 1
    log('BSD: %d resultados em %d dias' % (matched, len(days)))
    return matched


FIXTURE_VARIANTS = (
    ('datas', lambda start: {'from': start.date().isoformat(), 'to': (start + dt.timedelta(days=1)).date().isoformat()}),
    ('iso', lambda start: {'from': iso(start), 'to': iso(start + dt.timedelta(days=1) - dt.timedelta(seconds=1))}),
)


def fetch_day(client, state, start):
    """Jogos de futebol terminados, com odds, que começaram nesse dia (UTC). Filtra do nosso lado; se a API recusar
    o formato das datas (404), tenta o outro formato uma vez e lembra-se do que funcionou."""
    order = sorted(FIXTURE_VARIANTS, key=lambda v: v[0] != state.get('fixtures_variant'))
    last = None
    for name, params in order:
        try:
            rows = client.get('fixtures', sportId=SPORT, **params(start))
        except ApiError as e:
            if e.status != 404:
                raise
            last = e
            continue
        state['fixtures_variant'] = name
        if isinstance(rows, dict):          # resposta embrulhada num objeto
            rows = next((v for k, v in rows.items() if isinstance(v, list)), None) or \
                   [v for v in rows.values() if isinstance(v, dict) and v.get('fixtureId')]
        rows = rows if isinstance(rows, list) else []
        end = start + dt.timedelta(days=1)
        out = []
        status = {}
        times = []
        for f in rows:
            if not isinstance(f, dict):
                continue
            key = '%s/%s' % (f.get('statusId'), f.get('statusName'))
            status[key] = status.get(key, 0) + 1
            if f.get('startTime'):
                times.append(str(f.get('startTime')))
            t = utc(f.get('startTime'))
            finished = f.get('statusId') == 2 or str(f.get('statusName') or '').lower() in ('finished', 'ended')
            odds = 'hasOdds=%s' % f.get('hasOdds')
            status[odds] = status.get(odds, 0) + 1
            # hasOdds refere-se às odds atuais (jogos terminados vêm com False): quem decide é o histórico da Pinnacle
            if t and start <= t < end and finished:
                out.append(f)
        state['fixtures_debug'] = {'day': start.date().isoformat(), 'variant': name, 'raw': len(rows), 'kept': len(out),
                                   'status': status, 'first_start': min(times) if times else None,
                                   'last_start': max(times) if times else None,
                                   'keys': sorted(rows[0])[:40] if rows and isinstance(rows[0], dict) else None}
        return out
    raise last


def in_sample(fixture_id):
    """Amostra fixa de controlo (por hash do id, independente das odds e do resultado)."""
    return int(hkey('controlo|%s' % fixture_id)[:8], 16) / 0xFFFFFFFF < BASELINE_SHARE


def wanted(g):
    return any(r != 'B0' for r in g.get('rules') or {}) or in_sample(g['fixtureId'])


HL_HIST_PER_RUN, HL_HIST_FLOOR = 12, 40


def spend_scores(state, client, now, n, *, reserve=10, log=print):
    """Pedido pontual do Nuno: até `n` pedidos /v4/scores já, sem o limite diário, só dentro da quota do mês (com
    reserva). Primeiro jogos com regra, depois a amostra de controlo, depois o resto pedido; os mais antigos primeiro."""
    lim, used = account_quota(client.get('account'))
    month = now.strftime('%Y-%m')
    if state['usage'].get('month') != month:
        state['usage'] = {'month': month, 'used': 0}
    if lim:
        state['usage']['limit'] = lim
        state['usage']['used'] = max(state['usage'].get('used', 0), used or 0)
    room = (state['usage'].get('limit') or 250) - reserve - state['usage']['used']
    budget = max(0, min(n, room))
    pend = [g for g in state['games'].values() if g.get('status') == 'ok' and g.get('goals') is None
            and not g.get('ft_conflict') and g.get('score_error') != 'formato_desconhecido' and g.get('score_wanted')]
    pend.sort(key=lambda g: (not any(r != 'B0' for r in g.get('rules') or {}), not in_sample(g['fixtureId']),
                             g.get('kickoff') or ''))
    asked = got = 0
    for g in pend:
        if asked >= budget:
            break
        asked += 1
        try:
            res = final_goals(client.get('scores', fixtureId=g['fixtureId']))
        except ApiError as e:
            if e.status == 429:
                break
            g['score_error'] = e.code
            continue
        if res is None:
            g['score_error'] = 'formato_desconhecido'
            continue
        g['goals'], g['ft'], g['ft_source'], g['ft_match'] = res[0], res[1], 'oddspapi', 'scores'
        got += 1
    import settlement as st
    st.stamp_settled(state['games'].values(), now)
    log('OddsPapi /scores: %d resultados em %d pedidos (quota do mês: %s de %s)' % (got, asked, state['usage']['used'],
                                                                                    state['usage'].get('limit')))
    return got


def liquidar(state, now, *, bsd=None, llm=None, other=None, hl=None, espn=None, log=print, deadline=None, ss=None):
    """Liquidação (grátis): resultados do ao vivo (só leitura), BSD dos jogos devidos pela escada, LLM."""
    import settlement as st
    for g in state['games'].values():   # o LLM só olha para jogos com score_wanted
        if g.get('status') == 'ok' and g.get('goals') is None and g.get('near_ev'):
            g['score_wanted'] = g.get('score_wanted') or 'cerebro'
    other = other or {}
    # Highlightly (quota diária do fornecedor, partilhada com o ao vivo): só depois de a BSD ter tentado; primeiro as ligas
    # principais, depois os jogos com regra, depois os restantes com resultado pedido. No máximo HL_HIST_PER_RUN pedidos
    # por hora e pára quando restarem HL_HIST_FLOOR pedidos no dia (ficam para o ao vivo).
    hl_only = lambda g: g.get('settle_tries', 0) >= 1
    prio = lambda g: (not st.top_league(g), not any(r != 'B0' for r in g.get('rules') or {}))
    return st.settle_pass(state, now, bsd=bsd, espn=espn, llm=llm, hl=hl, hl_only=hl_only, ss=ss, ss_priority=lambda g: prio(g)[0],
                          hl_opts={'max_per_run': HL_HIST_PER_RUN, 'min_remaining': HL_HIST_FLOOR, 'priority': prio},
                          other_games=list((other.get('games') or {}).values()),
                          other_label='ao vivo', other_state=other, log=log, deadline=deadline)


def settle_only(state, now, *, bsd=None, llm=None, other=None, hl=None, espn=None, log=print, ss=None):
    """Modo de hora a hora: só liquida. Nunca chama a OddsPapi (nem lista de jogos, nem catálogo, nem /scores)."""
    return liquidar(state, now, bsd=bsd, llm=llm, other=other, hl=hl, espn=espn, log=log, ss=ss)


def run(state, client, now, *, limit, reserve, backfill_from, max_days, max_fixtures, deadline, log=print, bsd=None,
        llm=None, other=None, espn=None):
    month = now.strftime('%Y-%m')
    if state['usage'].get('month') != month:
        state['usage'] = {'month': month, 'used': 0}
    state['usage']['limit'] = limit
    room = lambda: limit - reserve - state['usage']['used']
    try:
        lim, used = account_quota(client.get('account'))
    except (ApiError, urllib.error.URLError, ValueError):
        lim, used = None, None
    if lim:                       # a conta é a fonte certa: limite do plano e pedidos já gastos (inclui os de fora)
        limit = state['usage']['limit'] = lim
        state['usage']['used'] = max(state['usage']['used'], used or 0)
    state['account'] = {'request_limit': lim, 'request_count': used}
    # quota diária = o que sobra no mês a dividir pelos dias que faltam (todos os pedidos pagos de hoje contam)
    u = state['usage']
    today = now.date().isoformat()
    if u.get('day') != today:
        days_left = (dt.date(now.year + (now.month == 12), now.month % 12 + 1, 1) - now.date()).days
        u.update(day=today, day_start=u['used'], day_allow=max(0, room() // max(1, days_left)))
    day_room = lambda: min(room(), u['day_allow'] - (u['used'] - u['day_start']))
    if not (state.get('catalog') and state.get('catalog_types') and state.get('mk_catalog')) and room() > 0:
        try:
            raw = client.get('markets', sportId=SPORT)          # um só pedido para os três
            state['catalog'] = state.get('catalog') or totals_catalog(raw)
            state['catalog_types'] = catalog_types(raw)
            state['mk_catalog'] = mk_catalog(raw)              # 1X2, handicap, totais e golos por equipa
            log('catálogo: %d totais, %d tipos, %d mercados para o cérebro' % (len(state['catalog']), len(state['catalog_types']),
                                                                                len(state['mk_catalog'])))
        except (ApiError, urllib.error.URLError, ValueError) as e:
            state.setdefault('errors', []).append({'at': iso(now), 'error': 'markets: %s' % str(e)[:120]})
    # 0) liquidar primeiro (grátis e rápido), antes da recolha longa do histórico
    if bsd is not None or llm is not None or other:
        liquidar(state, now, bsd=bsd, llm=llm, other=other, espn=espn, log=log)
    catalog = state['catalog'] or {}
    mkc = state.get('mk_catalog') or {}
    ah = state.get('ah_orientation') or {}
    card_of = lambda hist, kickoff, book='pinnacle': {
        k: v for k, v in analyse_mk(hist, mkc, kickoff, ah.get('flip', False), book).items()
        if not (ah.get('decided') and not ah.get('use') and k.startswith('ah|'))}

    # 1) dias novos primeiro (ontem para trás), depois o arquivo até backfill_from
    yesterday = (now - dt.timedelta(days=1)).date()
    days = [yesterday - dt.timedelta(days=i) for i in range((yesterday - backfill_from).days + 1)]
    for day in [d for d in days if d.isoformat() not in state['days_done']][:max_days]:
        if room() <= 0 or time.monotonic() > deadline:
            break
        start = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
        try:
            fixtures = fetch_day(client, state, start)
        except ApiError as e:
            state.setdefault('errors', []).append({'at': iso(now), 'error': 'fixtures %s: %s' % (day, e)})
            log('fixtures %s: %s' % (day, e))
            break
        todo = sorted((f for f in fixtures or [] if str(f.get('fixtureId')) not in state['games']), key=lambda f: hkey(f['fixtureId']))
        target = min(max_fixtures, len(fixtures or []))      # amostra por dia: os primeiros por hash (ordem aleatória fixa)
        done = len(fixtures or []) - len(todo)
        log('%s: %d jogos terminados, %d já vistos, alvo %d | %s' % (day, len(fixtures or []), done, target,
                                                                     json.dumps(state.get('fixtures_debug'), ensure_ascii=False)))
        complete = True
        for f in todo:
            if done >= target:
                break
            if time.monotonic() > deadline:
                complete = False
                break
            done += 1
            fid = str(f['fixtureId'])
            kickoff = utc(f.get('trueStartTime')) or utc(f.get('startTime'))
            base = {'fixtureId': fid, 'day': day.isoformat(), 'kickoff': iso(kickoff) if kickoff else None, 'home': f.get('participant1Name'),
                    'away': f.get('participant2Name'), 'league': f.get('tournamentName'), 'country': f.get('categoryName')}
            try:
                hist = client.get('historical-odds', fixtureId=fid, bookmakers=HIST_BOOKS)
            except ApiError as e:
                if e.status == 429:
                    complete = False
                    break
                state['games'][fid] = dict(base, status='sem_odds' if e.status == 404 else 'erro', error=e.code,
                                           error_msg=str(e.message or '')[:120])
                continue
            a = analyse(hist, catalog, kickoff) if kickoff else {'lines': []}
            if not a['lines']:
                state['games'][fid] = dict(base, status='sem_totais')
                continue
            fired, signals = rules(a)
            g = dict(base, status='ok', lines=a['lines'], rules=fired, signals=signals, goals=None, mk=card_of(hist, kickoff),
                     added_at=iso(now), x1_tried=bool(mkc))
            if mkc:
                x1 = card_of(hist, kickoff, SOFT_BOOK)
                if x1:
                    g['x1'] = x1
            g['score_wanted'] = wanted(g)
            state['games'][fid] = g
        if complete and fixtures:          # um dia sem jogos aceites volta a ser tentado (pode ser formato inesperado)
            state['days_done'].append(day.isoformat())

    # 1b) jogos analisados antes das janelas de 6 h e 2 h: voltar a ler o histórico (grátis)
    old = [g for g in state['games'].values() if g.get('status') == 'ok' and g.get('lines')
           and ('d6' not in g['lines'][0] or ('mk' not in g and mkc) or (mkc and not g.get('x1_tried')))]
    old.sort(key=lambda g: g.get('kickoff') or '', reverse=True)
    for g in old[:REANALYSE_MAX]:
        if time.monotonic() > deadline:
            break
        try:
            hist = client.get('historical-odds', fixtureId=g['fixtureId'], bookmakers=HIST_BOOKS)
        except ApiError:
            break
        a = analyse(hist, catalog, utc(g['kickoff']))
        if a['lines']:
            g['lines'] = a['lines']
            g['rules'], g['signals'] = rules(a)
        if mkc:
            g['mk'] = card_of(hist, utc(g['kickoff']))
            x1 = card_of(hist, utc(g['kickoff']), SOFT_BOOK)
            if x1:
                g['x1'] = x1
            g['x1_tried'] = True
    settle_ah_orientation(state, log)

    for g in state['games'].values():     # a amostra de controlo pode ter mudado de versão: recalcular o que falta liquidar
        if g.get('status') == 'ok' and g.get('goals') is None and g.get('score_error') != 'formato_desconhecido':
            g['score_wanted'] = wanted(g)

    # 2) jogos novos desta execução: primeira tentativa já (todos os jogos; o cérebro aprende com todos)
    if bsd is not None or llm is not None or other:
        liquidar(state, now, bsd=bsd, llm=llm, other=other, espn=espn, log=log)

    # 3) resultados pela OddsPapi (quota), só para o que as fontes grátis não deram em 24 h (ou esgotou a escada):
    #    primeiro jogos com regra, depois a amostra de controlo. A quota é repartida pelos dias que faltam no mês.
    def stuck(g):
        first = utc(g.get('settle_first'))
        return g.get('settle_state') == 'sem_resultado' or (first is not None and now - first >= dt.timedelta(hours=24)) \
            or (bsd is None and llm is None and not other)
    pending = [g for g in state['games'].values() if g.get('status') == 'ok' and g.get('goals') is None and g.get('score_wanted')
               and not g.get('ft_conflict') and stuck(g)]
    pending.sort(key=lambda g: (not any(r != 'B0' for r in g.get('rules') or {}), g['kickoff']))
    for g in pending:
        if day_room() <= 0 or time.monotonic() > deadline:
            break
        try:
            res = final_goals(client.get('scores', fixtureId=g['fixtureId']))
        except ApiError as e:
            if e.status == 429:
                break
            g['score_error'] = e.code
            continue
        if res is None:
            g['score_error'] = 'formato_desconhecido'
            g['score_wanted'] = False
            continue
        g['goals'], g['ft'], g['ft_source'] = res[0], res[1], 'oddspapi'
    import settlement as st
    st.stamp_settled(state['games'].values(), now)
    return state


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--state', required=True)
    cli.add_argument('--out', required=True)
    cli.add_argument('--other', help='pinnapi_estado.json do ao vivo (só leitura: resultados, conflitos e limite do LLM)')
    cli.add_argument('--settle-only', action='store_true', help='só liquidar (sem pedidos à OddsPapi)')
    cli.add_argument('--scores', type=int, default=0, help='gastar já até N pedidos /scores da quota do mês')
    a = cli.parse_args()
    key = os.environ.get('ODDSPAPI_API_KEY', '').strip()
    state = load_state(a.state)
    now = dt.datetime.now(dt.timezone.utc)
    env = lambda k, d: os.environ.get(k) or d
    other = None
    if a.other:
        try:
            other = json.loads(Path(a.other).read_text(encoding='utf-8'))
        except (OSError, ValueError):
            other = None
    token = os.environ.get('BSD_API_KEY', '').strip()
    acc, lk = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip(), os.environ.get('MASTER_BRAIN_LLM_API_KEY', '').strip()
    llm = None
    if acc and lk:
        import results_extra as rx
        llm = rx.LLM(acc, lk)
    import results_espn
    import results_sportscore as rss
    espn = results_espn.ESPN(state, now)               # sem chave
    if a.scores > 0 and key:                 # pedido pontual: só /scores (e /account), nada mais
        try:
            spend_scores(state, Client(key, state), now, a.scores)
        except (ApiError, urllib.error.URLError, ValueError) as e:
            state.setdefault('errors', []).append({'at': iso(now), 'error': ('scores: %s' % e)[:200].replace(key, '***')})
            print('erro em /scores: %s' % str(e)[:200].replace(key, '***'))
    elif a.settle_only:
        try:
            hl_key = os.environ.get('HIGHLIGHTLY_KEY', '').strip()
            import results_extra as rx
            settle_only(state, now, bsd=BSD(token) if token else None, llm=llm, other=other, hl=rx.HL(hl_key) if hl_key else None,
                        espn=espn, ss=rss.SportScore(state, now, per_run=150))
        except (urllib.error.URLError, ValueError, RuntimeError, TimeoutError, OSError) as e:
            state.setdefault('errors', []).append({'at': iso(now), 'error': ('liquidação: %s' % e)[:200]})
            print('erro na liquidação: %s' % str(e)[:200])
    elif key:
        client = Client(key, state)
        try:
            run(state, client, now, bsd=BSD(token) if token else None, llm=llm, other=other, espn=espn,
                limit=int(env('ODDSPAPI_MONTHLY_LIMIT', 250)), reserve=int(env('ODDSPAPI_RESERVE', 10)),
                backfill_from=dt.date.fromisoformat(env('PINNACLE_BACKFILL_FROM', '2026-11-01')),
                max_days=int(env('PINNACLE_MAX_DAYS', 2)), max_fixtures=int(env('PINNACLE_MAX_FIXTURES', 250)),
                deadline=time.monotonic() + 60 * float(env('PINNACLE_MINUTES', 75)))
        except (ApiError, urllib.error.URLError, ValueError, RuntimeError) as e:
            state.setdefault('errors', []).append({'at': iso(now), 'error': ('%s' % e)[:200].replace(key, '***')})
            print('erro: %s' % str(e)[:200])
    else:
        state.setdefault('errors', []).append({'at': iso(now), 'error': 'ODDSPAPI_API_KEY em falta'})
        print('ODDSPAPI_API_KEY em falta: só republica o estado')
    state['errors'] = state.get('errors', [])[-50:]
    Path(a.state).write_text(json.dumps(state, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    Path(a.out).write_text(json.dumps(public(state, now), ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(public(state, now)['counts']))


if __name__ == '__main__':
    sys.exit(main())
