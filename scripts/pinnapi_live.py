"""Pinnacle pré-jogo ao vivo (pinnapi) — guarda as odds de golos do futebol de 20 em 20 minutos e mede as quedas.

Cada execução (workflow de 20 em 20 min):
  1. /kit/v1/markets?sport_id=1&event_type=prematch  (1 pedido): todas as linhas de golos do jogo inteiro (num_0) dos
     jogos que começam nas próximas HORIZON_H horas; guarda só as mudanças de preço.
  2. a cada 85 min, /api/drops (1 pedido): as quedas que a própria pinnapi calcula, para comparação.
  3. jogos que já começaram: fecha a ficha com abertura (24 h), 6 h, 2 h e fecho, aplica as regras e o varrimento de
     scripts/pinnacle_drops.py e passa a esperar resultado.
  4. resultados (scripts/settlement.py): tentativas por jogo numa escada de tempo (fim do jogo, +1, 2, 4, 8, 16, 24, 48,
     72 h, 7 dias); BSD estrita e aproximada, Highlightly, LLM; lê (nunca escreve) os resultados do histórico OddsPapi;
     uma vez por dia (09:00 Lisboa) avisa no Telegram os jogos das ligas principais sem resultado há mais de 12 h.
Limite: DAILY_CAP pedidos por dia (o plano grátis dá 100). A chave nunca é impressa nem guardada.

    PINNAPI_KEY=... BSD_API_KEY=... python3 scripts/pinnapi_live.py --state estado.json --out pinnapi.json
"""
import argparse
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pinnacle_drops as pd  # noqa: E402
import fontes  # noqa: E402
import drops_thinker as th  # noqa: E402
import drops_brain as br  # noqa: E402
import markets as mkt  # noqa: E402
import results_extra as rx  # noqa: E402
import settlement as st  # noqa: E402
import results_espn  # noqa: E402
import results_sportscore as rss  # noqa: E402
import team_totals as tt  # noqa: E402
import alerta_over_provavel as over_prov  # noqa: E402
import alerta_quedas_multiplas as quedas  # noqa: E402
import alerta_overs_altos as overs_altos  # noqa: E402
import alerta_ultima_hora as ultima_hora  # noqa: E402
import motor_foco as foco  # noqa: E402
import padrao_foco as padrao  # noqa: E402
import motor_ideias as ideias  # noqa: E402
import motor_sinais as motor  # noqa: E402

BASE = 'https://pinnapi.com'
STATE_VERSION = 1
HORIZON_H = 26            # acompanha jogos que começam nas próximas 26 h (janela de 24 h + folga)
KEEP_AFTER_START_H = 3    # ficha fechada 3 h depois do início (atrasos do GitHub)
ARCHIVE_DAYS = 7          # arquivo das quedas da pinnapi e lista de jogos começados: últimos 7 dias
FINISHED_MAX = 300        # jogos começados publicados (os mais recentes)
FINISHED_MAX_MOVES = 10   # quedas por jogo na lista de jogos começados
DAILY_CAP = 95
LINE_RANGE = (1.5, 4.5)
SKIP_LEAGUE_WORDS = ('corners', 'bookings', 'cards', 'specials')
CLOSE_MARKETS = {'ml': ('home', 'draw', 'away'), 'ah': ('home', 'away'), 'tot': ('over', 'under')}
MIN_COVERAGE_H = {'drop': 20, 'd6': 6, 'd2': 2, 'dobs': 1.5}   # só conta uma janela se a vimos desde o início dela
# 'dobs' (exploratória): queda desde a nossa primeira fotografia (no máximo 24 h) até ao fecho, com >= 1,5 h vistas.


class Api:
    def __init__(self, key, state, opener=urllib.request.urlopen):
        self.key, self.state, self.opener = key, state, opener

    def get(self, path, **params):
        q = self.state['quota']
        if q['used'] >= DAILY_CAP:
            raise RuntimeError('limite diário atingido')
        req = urllib.request.Request(BASE + path + '?' + urllib.parse.urlencode(params),
                                     headers={'x-portal-apikey': self.key, 'Accept': 'application/json',
                                              'User-Agent': 'goal-roi-pinnapi/1.0'})
        q['used'] += 1
        try:
            with self.opener(req, timeout=60) as r:
                return json.loads(r.read().decode('utf-8'))
        except urllib.error.HTTPError as e:
            raise RuntimeError('HTTP %s em %s' % (e.code, path)) from None


def load_state(path):
    try:
        s = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        s = {}
    if s.get('version') != STATE_VERSION:
        s = {'version': STATE_VERSION, 'events': {}, 'games': {}, 'quota': {}, 'drops_api': None, 'errors': [], 'runs': 0}
    return s


def tracked(e, now):
    if e.get('parent_id') or any(w in str(e.get('league_name') or '').lower() for w in SKIP_LEAGUE_WORDS):
        return False
    t = pd.utc(e.get('starts'))
    return bool(t and now < t <= now + dt.timedelta(hours=HORIZON_H))


def record(state, events, now):
    """Guarda as mudanças de preço das linhas de golos (jogo inteiro) dos jogos acompanhados."""
    ts = pd.iso(now)
    n = 0
    for e in events or []:
        if not tracked(e, now):
            continue
        totals = ((e.get('periods') or {}).get('num_0') or {}).get('totals') or {}
        if not totals:
            continue
        eid = str(e['event_id'])
        ev = state['events'].setdefault(eid, {'event_id': eid, 'home': e.get('home'), 'away': e.get('away'),
                                              'league': e.get('league_name'), 'first_seen': ts, 'lines': {}})
        ev['starts'] = e.get('starts')              # a hora pode mudar
        for t in totals.values():
            try:
                L, o, u = float(t['points']), float(t['over']), float(t['under'])
            except (KeyError, TypeError, ValueError):
                continue
            if not (LINE_RANGE[0] <= L <= LINE_RANGE[1]) or o <= 1 or u <= 1:
                continue
            rows = ev['lines'].setdefault(repr(L), [])
            if not rows or rows[-1][1] != o or rows[-1][2] != u:
                rows.append([ts, o, u])
        mkt.record(ev, mkt.snapshot(e), ts)          # todos os mercados do jogo inteiro (1X2, handicap, totais, equipas)
        n += 1
    return n


def lines_of(ev, kickoff):
    """Ficha no formato de pinnacle_drops: abertura (24 h), 6 h, 2 h e fecho por linha e lado."""
    out = []
    for L, rows in ev['lines'].items():
        for side, k in (('over', 1), ('under', 2)):
            ser = sorted((pd.utc(r[0]), r[k]) for r in rows)
            oc = pd.open_close(ser, kickoff)
            if not oc:
                continue
            x = {'line': float(L), 'side': side, 'open': oc[0], 'close': oc[1], 'drop': pd.drop_pct(*oc)}
            x['dobs'] = x['drop']
            for h, key in ((6, 'd6'), (2, 'd2')):
                o = pd.open_close(ser, kickoff, h)
                x['p%d' % h], x[key] = o[0], pd.drop_pct(*o)
            out.append(x)
    return sorted(out, key=lambda x: (x['line'], x['side']))


def coverage_h(ev, kickoff):
    first = pd.utc(ev.get('first_seen'))
    return round((kickoff - first).total_seconds() / 3600, 1) if first else 0.0


def trim_windows(lines, cov):
    """Janelas que não vimos desde o início ficam sem queda (None), para não entrarem no varrimento."""
    for x in lines:
        for key, need in MIN_COVERAGE_H.items():
            if cov < need:
                x[key] = None
    return lines


def close_records(ev, kickoff, now):
    """Última fotografia antes do início de TODOS os resultados de cada mercado (1X2, handicap, totais), com a hora.

    Uma linha por evento+mercado+linha. complete=False quando falta algum resultado do mercado antes do início.
    Duas horas diferentes: `ts_photo`/`min_before_ko` = última vez que a odd MUDOU; `last_seen`/`seen_before_ko` = última
    fotografia em que todos os resultados do mercado ainda vinham (None = não se sabe). Um fecho com `min_before_ko` alto
    e `seen_before_ko` baixo é uma odd parada; com os dois altos, a linha foi retirada ou deixou de ser recolhida."""
    groups, seen = {}, {}
    for k, rows in (ev.get('mk') or {}).items():
        p = k.split('|')
        if p[0] not in CLOSE_MARKETS:
            continue
        line, side = (None, p[1]) if p[0] == 'ml' else (p[1], p[2])
        if side not in CLOSE_MARKETS[p[0]]:
            continue
        before = sorted((r for r in rows if pd.utc(r[0]) and pd.utc(r[0]) < kickoff), key=lambda r: pd.utc(r[0]))
        if before:
            groups.setdefault((p[0], line), {})[side] = before[-1]
            seen.setdefault((p[0], line), []).append(pd.utc(mkt.seen_at(ev, k)))
    out = []
    for (market, line), sides in sorted(groups.items(), key=lambda x: (x[0][0], str(x[0][1]))):
        ts = max(pd.utc(r[0]) for r in sides.values())
        last = None if None in seen[(market, line)] else min(seen[(market, line)])
        out.append({'key': '%s|%s|%s' % (ev['event_id'], market, '' if line is None else line),
                    'event_id': str(ev['event_id']), 'market': market, 'line': None if line is None else float(line),
                    'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'),
                    'kickoff': pd.iso(kickoff),
                    'outcomes': {s: sides[s][1] for s in CLOSE_MARKETS[market] if s in sides},
                    'ts_by_outcome': {s: sides[s][0] for s in CLOSE_MARKETS[market] if s in sides},
                    'ts_photo': pd.iso(ts), 'min_before_ko': round((kickoff - ts).total_seconds() / 60, 1),
                    'last_seen': last and pd.iso(last),
                    'seen_before_ko': last and round((kickoff - last).total_seconds() / 60, 1),
                    'complete': all(s in sides for s in CLOSE_MARKETS[market]), 'archived_at': pd.iso(now)})
    return out


def close_finished(state, now, closes=None):
    """Jogos que já começaram há KEEP_AFTER_START_H: ficha fechada e passa a esperar resultado.

    Antes de largar a série de fotografias, junta a `closes` (se dado) o fecho de todos os resultados de cada mercado."""
    closed = 0
    for eid in list(state['events']):
        ev = state['events'][eid]
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or now < kickoff + dt.timedelta(hours=KEEP_AFTER_START_H):
            continue
        state['events'].pop(eid)
        if closes is not None:
            closes.extend(close_records(ev, kickoff, now))
        cov = coverage_h(ev, kickoff)
        lines = lines_of(ev, kickoff)
        if not lines:
            continue
        a = {'lines': lines,
             'close_o25': next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == 2.5), None),
             'close_o35': next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == 3.5), None)}
        fired, signals = pd.rules(a) if cov >= MIN_COVERAGE_H['drop'] else ({}, {})
        state['games'][eid] = {'fixtureId': 'pinnapi-' + eid, 'source': 'pinnapi', 'status': 'ok',
                               'day': kickoff.date().isoformat(), 'kickoff': pd.iso(kickoff), 'home': ev['home'],
                               'away': ev['away'], 'league': ev['league'], 'coverage_h': cov,
                               'lines': trim_windows(lines, cov), 'rules': fired, 'signals': signals,
                               'mk': mkt.close_card(ev, kickoff, cov, MIN_COVERAGE_H),
                               'goals': None, 'score_wanted': True, 'obs_done': True, 'added_at': pd.iso(now),
                               'last_seen': ev.get('last_seen')}
        if ev.get('gone'):                          # odds de `mk` que já não eram oferecidas na última fotografia
            state['games'][eid]['gone'] = ev['gone']
        closed += 1
    return closed


def backfill_obs(state):
    """Fichas fechadas antes de existir a janela exploratória: abertura = primeira fotografia, por isso dá para a calcular."""
    for g in state['games'].values():
        if g.get('source') != 'pinnapi' or g.get('obs_done'):
            continue
        ok = (g.get('coverage_h') or 0) >= MIN_COVERAGE_H['dobs']
        for x in g.get('lines') or []:
            x['dobs'] = pd.drop_pct(x.get('open'), x.get('close')) if ok else None
        g['obs_done'] = True


def settle_now(state, bsd, now, hl=None, llm=None, log=print, other=None, espn=None, ss=None):
    """Resultados pela escada de tentativas por jogo (settlement.py); `other` = estado do histórico, só leitura."""
    other = other or {}
    alerted = set((state.get('alerta_a') or {}).get('sent', {})) | set((state.get('over_provavel') or {}).get('sent', {}))
    alerted |= {p.get('event_id') for p in ((state.get('brain') or {}).get('picks_hit') or {}).values() if p.get('telegram') == 'entregue'}
    apostados = motor.bet_games(state) | ideias.bet_games(state) | foco.bet_games(state) | padrao.bet_games(state)

    def prio(g):                                  # jogos com alerta primeiro, depois os apostados no motor de sinais
        eid = str(g.get('fixtureId') or '').replace('pinnapi-', '')
        return 0 if eid in alerted else 1 if eid in apostados else 2
    return st.settle_pass(state, now, bsd=bsd, espn=espn, hl=hl, llm=llm, ss=ss, ss_priority=prio,
                          other_games=list((other.get('games') or {}).values()),
                          other_label='histórico', other_state=other, eligible=lambda g: bool(g.get('score_wanted')), log=log)


def live_signals(state, now):
    """Jogos ainda por começar com quedas >= 4 % numa linha de golos (até agora) e regras que já disparariam."""
    out = []
    for ev in state['events'].values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or kickoff <= now:
            continue
        lines = lines_of(ev, now + dt.timedelta(seconds=1))      # "fecho" = preço atual
        moved = [x for x in lines if x['drop'] >= pd.MIN_DROP or (x.get('d2') or 0) >= pd.MIN_DROP]
        if not moved:
            continue
        a = {'lines': lines,
             'close_o25': next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == 2.5), None),
             'close_o35': None}
        fired, _ = pd.rules(a)
        cov = coverage_h(ev, kickoff)
        out.append({'event_id': ev['event_id'], 'home': ev['home'], 'away': ev['away'], 'league': ev['league'],
                    'kickoff': pd.iso(kickoff), 'coverage_h': cov,
                    'lines': [{k: x[k] for k in ('line', 'side', 'open', 'close', 'drop')} for x in moved],
                    'rules': sorted(r for r in fired if r != 'B0')})
    return sorted(out, key=lambda s: s['kickoff'])


UPCOMING_MIN_DROP = 3.0
UPCOMING_MAX_EVENTS = 300
UPCOMING_MAX_MOVES = 14


def upcoming(state, now):
    """Jogos por começar com alguma seleção (qualquer mercado) a cair >= 3 % em 24 h, 6 h ou 2 h até agora."""
    picks = {}
    for p in (state.get('thinker') or {}).get('picks', {}).values():
        picks.setdefault(str(p['event_id']), []).append({'k': p.get('cell'), 'level': p['level'], 'line': p['line'],
                                                          'side': p['side'], 'odds': p['odds']})
    out = []
    for ev in state['events'].values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or kickoff <= now:
            continue
        seen = pd.utc(ev.get('first_seen'))
        cov = round((now - seen).total_seconds() / 3600, 1) if seen else 0.0
        card = mkt.close_card(ev, now + dt.timedelta(seconds=1), cov, MIN_COVERAGE_H)
        moves = []
        for k, c in card.items():
            best = max((c.get(w) or 0) for w in ('drop', 'd6', 'd2'))
            if best >= UPCOMING_MIN_DROP:
                moves.append({'k': k, 'o': c['o'], 'c': c['c'], 'drop': c.get('drop'), 'd6': c.get('d6'), 'd2': c.get('d2'),
                              'max': round(best, 2)})
        if not moves:
            continue
        moves.sort(key=lambda m: -m['max'])
        rules_now = rules_preview(ev, now, kickoff)
        ml = {s: (card.get('ml|' + s) or {}).get('c') for s in ('home', 'draw', 'away')}
        tl = mkt.main_line(card, 'tot', ('over', 'under'))
        out.append({'event_id': ev['event_id'], 'home': ev['home'], 'away': ev['away'], 'league': ev['league'],
                    'kickoff': pd.iso(kickoff), 'watched_h': cov, 'max': moves[0]['max'], 'n_moves': len(moves),
                    'moves': moves[:UPCOMING_MAX_MOVES], 'ml': ml,
                    'total': {'line': tl, 'over': (card.get('tot|%s|over' % tl) or {}).get('c'),
                              'under': (card.get('tot|%s|under' % tl) or {}).get('c')} if tl else None,
                    'picks': picks.get(str(ev['event_id']), []), 'rules_now': rules_now})
    out.sort(key=lambda e: e['kickoff'])
    return out[:UPCOMING_MAX_EVENTS]


def tt_upcoming(state, now):
    """Jogos por começar com queda >= 3 % nos golos por equipa (maior queda até agora em 24 h, 6 h ou 2 h)."""
    out = []
    for ev in state['events'].values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or kickoff <= now:
            continue
        seen = pd.utc(ev.get('first_seen'))
        cov = round((now - seen).total_seconds() / 3600, 1) if seen else 0.0
        card = mkt.close_card(ev, now + dt.timedelta(seconds=1), cov, MIN_COVERAGE_H)
        mk = {}
        for k, c in card.items():
            if k.startswith('tt|'):
                best = max((c.get(w) or 0) for w in ('drop', 'd6', 'd2'))
                mk[k] = {'o': c.get('o'), 'c': c.get('c'), 'drop': best}
            elif k.startswith('ml|'):
                mk[k] = c
        r = tt.row({'fixtureId': 'pinnapi-%s' % ev['event_id'], 'status': 'ok', 'kickoff': pd.iso(kickoff),
                    'home': ev['home'], 'away': ev['away'], 'league': ev['league'], 'mk': mk}, 'live')
        if r:
            r['up'] = True
            r['wh'] = cov
            out.append(r)
    out.sort(key=lambda r: r['k'])
    return out


def rules_preview(ev, now, kickoff):
    """Regras R1/R2/R3/RC com as odds de agora, como se o jogo começasse já (só indicação: decide o preço antes do início).
    'counts' = o jogo vai estar acompanhado >= 20 h no início, por isso a regra pode contar."""
    if not ev.get('lines'):
        return None
    lines = lines_of(ev, now + dt.timedelta(seconds=1))
    if not lines:
        return None
    a = {'lines': lines,
         'close_o25': next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == 2.5), None),
         'close_o35': next((x['close'] for x in lines if x['side'] == 'over' and x['line'] == 3.5), None)}
    fired, _ = pd.rules(a)
    fired = {k: v for k, v in fired.items() if k != 'B0'}
    if not fired:
        return None
    return {'rules': {k: {'line': v['line'], 'odds': v['odds']} for k, v in sorted(fired.items())},
            'counts': coverage_h(ev, kickoff) >= MIN_COVERAGE_H['drop']}


def drop_category(r):
    """'golos' (jogo principal), 'cartoes', 'cantos' ou None (outros eventos-filho e especiais)."""
    text = ('%s %s %s' % (r.get('league'), r.get('home'), r.get('away'))).lower()
    if 'booking' in text or 'cards' in text:
        return 'cartoes'
    if 'corner' in text:
        return 'cantos'
    if r.get('parent_id') or 'special' in text:
        return None
    return 'golos'


def pinnapi_drops(state, now):
    """Quedas calculadas pela própria pinnapi (última consulta), só de jogos por começar."""
    d = state.get('drops_api') or {}
    rows = []
    for r in d.get('rows') or d.get('sample') or []:
        t = pd.utc(r.get('starts'))
        cat = drop_category(r)
        if cat is None:
            continue                                       # especiais e outros eventos-filho ficam de fora
        r = dict(r, category=cat)                          # cartões e cantos: só para ver, o pensador não os usa
        if t and t > now and not r.get('is_live'):
            rows.append(r)
    return {'at': d.get('at'), 'total': d.get('total'), 'keys': d.get('keys'), 'rows': rows}


def archive_drops(state, rows, now):
    """Guarda cada queda da pinnapi (maior queda vista por jogo/mercado/seleção) para não se perder na consulta seguinte."""
    arc = state.setdefault('drops_archive', {})
    for r in rows:
        if drop_category(r) is None:
            continue
        key = '%s|%s|%s|%s' % (r.get('event_id'), r.get('market_key'), r.get('designation'), r.get('side'))
        old = arc.get(key)
        row = {k: r.get(k) for k in ('event_id', 'parent_id', 'league', 'home', 'away', 'starts', 'market', 'market_key',
                                     'designation', 'side', 'points', 'from', 'to', 'drop_pct', 'ts', 'is_live')}
        row['category'] = drop_category(r)
        row['seen'] = (old or {}).get('seen') or pd.iso(now)
        if not old or (r.get('drop_pct') or 0) >= (old.get('drop_pct') or 0):
            arc[key] = row
    cut = now - dt.timedelta(days=ARCHIVE_DAYS)
    for key in [k for k, r in arc.items() if (pd.utc(r.get('starts')) or now) < cut]:
        arc.pop(key)


def _moves(card):
    """Quedas de uma ficha: da abertura (24 h antes, ou 1.ª fotografia) ao fecho, e a maior janela."""
    out = []
    for k, c in (card or {}).items():
        whole = pd.drop_pct(c.get('o'), c.get('c'))
        best = max([whole] + [(c.get(w) or 0) for w in ('drop', 'd6', 'd2')])
        if best >= UPCOMING_MIN_DROP:
            out.append({'k': k, 'o': c.get('o'), 'c': c.get('c'), 'drop': c.get('drop'), 'd6': c.get('d6'),
                        'd2': c.get('d2'), 'max': round(best, 2)})
    out.sort(key=lambda m: -m['max'])
    return out


def finished(state, now):
    """Jogos já começados (em curso e com ficha fechada) dos últimos ARCHIVE_DAYS dias, com as quedas até ao início."""
    cut = now - dt.timedelta(days=ARCHIVE_DAYS)
    by_parent = {}
    for r in (state.get('drops_archive') or {}).values():
        by_parent.setdefault(str(r.get('parent_id') or r.get('event_id')), []).append(r)
    out = []
    for ev in state['events'].values():                       # já começou, ficha ainda aberta (até 3 h depois)
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or kickoff > now:
            continue
        out.append({'event_id': str(ev['event_id']), 'home': ev['home'], 'away': ev['away'], 'league': ev['league'],
                    'kickoff': pd.iso(kickoff), 'status': 'em curso', 'coverage_h': coverage_h(ev, kickoff),
                    'mk': mkt.close_card(ev, kickoff, coverage_h(ev, kickoff), MIN_COVERAGE_H)})
    for eid, g in state['games'].items():
        if g.get('source') != 'pinnapi' or g.get('status') != 'ok':
            continue
        if (pd.utc(g.get('kickoff')) or now) < cut:
            continue
        out.append({'event_id': str(eid), 'home': g['home'], 'away': g['away'], 'league': g['league'],
                    'kickoff': g['kickoff'], 'status': 'terminado' if g.get('ft') else 'à espera de resultado',
                    'coverage_h': g.get('coverage_h'), 'mk': g.get('mk'), 'ft': g.get('ft'), 'rules': g.get('rules')})
    res = []
    for g in out:
        mv = _moves(g.pop('mk'))
        api = sorted(by_parent.get(g['event_id'], []), key=lambda r: -(r.get('drop_pct') or 0))
        res.append(dict(g, max=mv[0]['max'] if mv else 0, n_moves=len(mv), moves=mv[:FINISHED_MAX_MOVES],
                        api=[{k: r.get(k) for k in ('category', 'market', 'designation', 'side', 'points', 'from', 'to',
                                                    'drop_pct', 'ts', 'is_live')} for r in api[:FINISHED_MAX_MOVES]],
                        n_api=len(api)))
    res.sort(key=lambda g: g['kickoff'], reverse=True)
    return res[:FINISHED_MAX]


def public(state, now):
    games = state['games']
    ok = {k: g for k, g in games.items() if g.get('status') == 'ok'}
    settled = [g for g in ok.values() if g.get('goals') is not None]
    return {
        'generated_at_utc': pd.iso(now), 'rules_version': pd.RULES_VERSION, 'fonte': fontes.meta('pinnapi'),
        'quota': {'day': state['quota'].get('day'), 'used': state['quota'].get('used', 0), 'cap': DAILY_CAP},
        'counts': {'tracking': len(state['events']), 'closed': len(ok), 'settled': len(settled),
                   'full_coverage': sum(1 for g in ok.values() if g.get('coverage_h', 0) >= MIN_COVERAGE_H['drop']),
                   'runs': state.get('runs', 0)},
        'live': live_signals(state, now)[:120],
        'upcoming': upcoming(state, now),
        'rules': pd.summary(ok),
        'sweep': pd.sweep(ok),
        'drops_api': pinnapi_drops(state, now),
        'finished': finished(state, now),
        'games': sorted(ok.values(), key=lambda g: g['kickoff'], reverse=True)[:120],
        'errors': state.get('errors', [])[-15:],
        'settlement': st.summary(list(games.values()), now),
        'team_totals': dict(tt.public(games.values(), 'live'), upcoming=tt_upcoming(state, now)),
        'thinker': th.public(state),
        'brain': br.public(state),
        'overs_eye': over_prov.public(state, now),
        'quedas_multiplas': quedas.public(state, now),
        'overs_altos': overs_altos.public(state, now),
        'ultima_hora': ultima_hora.public(state, now),
        'motor_sinais': motor.public(state, now),
        'motor_ideias': ideias.public(state, now),
        'motor_foco': foco.public(state, now),
        'padrao_foco': padrao.public(state, now, lines_of),
        'markets': {'closed_with_cards': sum(1 for g in ok.values() if g.get('mk')),
                    'keys_per_game': round(sum(len(g.get('mk') or {}) for g in ok.values()) / max(1, len(ok)), 1),
                    'ah_sign_check': mkt.check_ah_sign([g['mk'] for g in ok.values() if g.get('mk')])},
        'note': 'Recolha ao vivo desde %s. Quedas medidas por nós a partir de fotografias de 20 em 20 minutos; '
                'uma janela só conta se a acompanhámos desde o início.' % (state.get('started') or '—'),
    }


def run(state, api, now, *, bsd=None, hl=None, llm=None, history=(), other=None, espn=None, log=print, closes=None, ss=None):
    day = now.date().isoformat()
    if state['quota'].get('day') != day:
        state['quota'] = {'day': day, 'used': 0}
    state.setdefault('started', pd.iso(now))
    state['runs'] = state.get('runs', 0) + 1
    m = api.get('/kit/v1/markets', sport_id=1, event_type='prematch')
    n = record(state, (m or {}).get('events') if isinstance(m, dict) else m, now)
    log('jogos acompanhados nesta fotografia: %d (no estado: %d)' % (n, len(state['events'])))
    last = pd.utc((state.get('drops_api') or {}).get('at'))
    if not last or now - last >= dt.timedelta(minutes=85):    # a cada 85 min: quedas calculadas pela pinnapi
        d = api.get('/api/drops', mode='prematch', sport_id=1, markets='moneyline,spread,total,team_total', periods='0',
                    min_drop_pct=3, limit=500)
        rows = [r for r in (d or {}).get('drops') or [] if isinstance(r, dict)]
        keys = sorted({k for r in rows for k in r})
        state['drops_api'] = {'at': pd.iso(now), 'total': (d or {}).get('total'), 'keys': keys, 'rows': rows[:500]}
        archive_drops(state, rows, now)
    closed = close_finished(state, now, closes)
    log('fichas fechadas: %d' % closed)
    backfill_obs(state)
    settle_now(state, bsd, now, hl=hl, llm=llm, log=log, other=other, espn=espn, ss=ss)
    th.step(state, now, history, lines_of, log=log)            # pensador simples (só para a página; já não envia)
    br.step(state, now, history, log=log)                      # cérebro: aprende, decide, mede contra o fecho
    return state


def append_closes(path, records):
    """Arquivo append-only: só acrescenta chaves que ainda não estão no ficheiro; nunca reescreve linhas antigas."""
    path = Path(path)
    seen = set()
    if path.exists():
        for ln in path.read_text(encoding='utf-8').splitlines():
            if ln.strip():
                seen.add(json.loads(ln)['key'])
    new = []
    for r in records:
        if r['key'] not in seen:
            seen.add(r['key'])
            new.append(json.dumps(r, ensure_ascii=False, sort_keys=True, separators=(',', ':')))
    if new:
        with path.open('a', encoding='utf-8') as f:
            f.write('\n'.join(new) + '\n')
    return len(new)


def llm_client():
    acc = os.environ.get('CLOUDFLARE_ACCOUNT_ID', '').strip()
    key = os.environ.get('MASTER_BRAIN_LLM_API_KEY', '').strip()
    return rx.LLM(acc, key) if acc and key else None


# ------------------------------------------------------------------------------- Telegram em duas fases (D9)
# Antes: escolher, enviar e só depois publicar o estado. Uma execução que morresse entre o envio e a publicação deixava
# a seguinte sem saber do envio, e o aviso repetia-se. Agora: a fase 1 (--claim-only) decide e guarda os textos numa
# caixa de saída, marcados com a execução; o workflow publica; a fase 2 (--send-outbox) envia só o que essa execução
# reservou e o workflow publica outra vez. Uma reserva de outra execução já publicada pode ter saído ou não: fica
# 'incerta' e nunca é reenviada (no máximo uma vez).
OUTBOX = 'telegram_outbox'


def claimer(state, run_id):
    """Um 'send' para a fase 1: não contacta o Telegram; devolve a marca que o chamador grava como estado do aviso."""
    box = state.setdefault(OUTBOX, [])

    def send(text):
        mark = 'a_enviar:%s:%d' % (run_id, len(box))
        box.append({'mark': mark, 'run': run_id, 'text': text})
        return mark
    return send


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída pelo resultado real, onde quer que o aviso a tenha gravado."""
    b = state.get('brain') or {}
    for name in ('picks', 'picks_hit'):
        for p in (b.get(name) or {}).values():
            if p.get('telegram') == mark:
                p['telegram'] = result
    quedas.settle_mark(state, mark, result)
    overs_altos.settle_mark(state, mark, result)
    ultima_hora.settle_mark(state, mark, result)
    ideias.settle_mark(state, mark, result)
    over = (state.get('over_provavel') or {}).get('sent') or {}
    for eid, x in list(over.items()):
        if x.get('status') == mark:
            if result == 'falhou':
                del over[eid]                   # como antes: o Over provável volta a tentar na execução seguinte
            else:
                x['status'] = result


def expire_stale(state, run_id):
    """Reservas de execuções anteriores: nunca reenviadas."""
    keep, stale = [], 0
    for item in state.get(OUTBOX) or []:
        if item.get('run') == run_id:
            keep.append(item)
        else:
            settle_mark(state, item['mark'], 'incerta')
            stale += 1
    state[OUTBOX] = keep
    return stale


def send_outbox(state, run_id, send, log=print):
    """Fase 2: envia as reservas desta execução (já publicadas) e grava o resultado de cada uma."""
    stale = expire_stale(state, run_id)
    if stale:
        log('telegram: %d reservas de uma execução anterior ficam incertas (não reenviadas)' % stale)
    delivered = 0
    for item in state.get(OUTBOX) or []:
        result = send(item['text'])
        settle_mark(state, item['mark'], result)
        delivered += result == 'entregue'
    state[OUTBOX] = []
    log('telegram: %d entregues' % delivered)
    return delivered


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--state', required=True)
    cli.add_argument('--out', required=True)
    cli.add_argument('--history', help='pinnacle_estado.json do histórico OddsPapi (aprendizagem do pensador)')
    cli.add_argument('--closes', help='closes_archive.jsonl (append-only): fecho de todos os resultados por mercado')
    cli.add_argument('--claim-only', action='store_true',
                     help='fase 1: escolher e reservar os avisos Telegram sem os enviar (requer TELEGRAM_ENABLED=true)')
    cli.add_argument('--send-outbox', action='store_true',
                     help='fase 2: só enviar as reservas desta execução (depois de o estado da fase 1 estar publicado)')
    cli.add_argument('--run-id', default=os.environ.get('RUN_ID', ''), help='identifica as reservas desta execução')
    a = cli.parse_args()
    if (a.claim_only or a.send_outbox) and not a.run_id:
        print('erro: --claim-only/--send-outbox precisam de --run-id (ou RUN_ID)')
        return 2
    if a.send_outbox:
        state = load_state(a.state)
        now = dt.datetime.now(dt.timezone.utc)
        tg_token, tg_chat = os.environ.get('TG_BOT_TOKEN', '').strip(), os.environ.get('TG_CHAT_ID', '').strip()
        if tg_token and tg_chat:
            send_outbox(state, a.run_id, lambda text: th.send(tg_token, tg_chat, text))
        else:
            send_outbox(state, a.run_id, lambda text: 'falhou')   # nada saiu: falha confirmada, não incerta
            print('telegram: sem credenciais, nada enviado')
        Path(a.state).write_text(json.dumps(state, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
        Path(a.out).write_text(json.dumps(public(state, now), ensure_ascii=False, indent=1), encoding='utf-8')
        return 0
    history, other = [], {}
    if a.history:
        try:
            other = json.loads(Path(a.history).read_text(encoding='utf-8'))
            history = list(other.get('games', {}).values())
        except (OSError, ValueError):
            history, other = [], {}
    key = os.environ.get('PINNAPI_KEY', '').strip()
    state = load_state(a.state)
    now = dt.datetime.now(dt.timezone.utc)
    closes = [] if a.closes else None
    if a.closes and state.get('closes_archive_since') and not Path(a.closes).exists():
        # o estado diz que o arquivo já existia: sem ele, publicar apagava o arquivo (o ramo é reescrito)
        print('erro: closes_archive.jsonl em falta mas o estado diz que existe desde %s' % state['closes_archive_since'])
        return 2
    if key:
        token = os.environ.get('BSD_API_KEY', '').strip()
        try:
            hl_key = os.environ.get('HIGHLIGHTLY_KEY', '').strip()
            run(state, Api(key, state), now, bsd=pd.BSD(token) if token else None,
                hl=rx.HL(hl_key) if hl_key else None, llm=llm_client(), history=history, other=other,
                espn=results_espn.ESPN(state, now), closes=closes, ss=rss.SportScore(state, now))
        except (RuntimeError, urllib.error.URLError, ValueError, TimeoutError) as e:
            state['errors'].append({'at': pd.iso(now), 'error': str(e)[:200].replace(key, '***')})
            print('erro: %s' % str(e)[:200].replace(key, '***'))
    else:
        state['errors'].append({'at': pd.iso(now), 'error': 'PINNAPI_KEY em falta'})
    if closes is not None:
        n_new = append_closes(a.closes, closes)
        state.setdefault('closes_archive_since', pd.iso(now))
        print('fechos arquivados: %d novos' % n_new)
    state['errors'] = state['errors'][-50:]
    state['fonte'] = fontes.meta('pinnapi')
    save = lambda: Path(a.state).write_text(json.dumps(state, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    save()                                                     # escolhas gravadas antes de qualquer envio
    tg_token, tg_chat = os.environ.get('TG_BOT_TOKEN', '').strip(), os.environ.get('TG_CHAT_ID', '').strip()
    if a.claim_only:
        expire_stale(state, a.run_id)
        enabled = os.environ.get('TELEGRAM_ENABLED', '').strip().lower() == 'true'
        send = claimer(state, a.run_id)
    else:
        enabled = bool(tg_token and tg_chat)
        send = lambda text: th.send(tg_token, tg_chat, text)  # noqa: E731
    # Alertas no Telegram: "Overs altos" (21/12/2026) e "queda para mais golos na última hora → Mais de 2,5" (23/12/2026,
    # depois das quedas múltiplas, de onde lê os registos). As quedas múltiplas continuam registadas para a página, sem
    # mensagem; o cérebro, o Over provável, a Condição A e o aviso de liquidação já não enviavam.
    alerts = [('quedas múltiplas', quedas, quedas.silent)] + ([('overs altos', overs_altos, send)] if enabled else [])
    alerts.append(('última hora', ultima_hora, send if enabled else quedas.silent))   # sem Telegram, mede na mesma
    alerts.append(('escolhas do motor', ideias, send if enabled else quedas.silent))   # só avisa com vantagem demonstrada
    for name, module, how in alerts:
        try:
            module.notify(state, now, how)
        except Exception as e:                                 # um erro num alerta nunca estraga a recolha
            state['errors'].append({'at': pd.iso(now), 'error': '%s: %s' % (name, type(e).__name__)})
    try:
        motor.register(state, now)                             # apostas simuladas do «Motor de sinais»: não envia
    except Exception as e:                                     # um erro aqui nunca estraga a recolha
        state['errors'].append({'at': pd.iso(now), 'error': 'motor de sinais: %s' % type(e).__name__})
    try:
        foco.register(state, now)                              # aposta em foco: lê os sinais guardados por `ideias`; não envia
    except Exception as e:
        state['errors'].append({'at': pd.iso(now), 'error': 'aposta em foco: %s' % type(e).__name__})
    try:
        padrao.register(state, now, lines_of)                  # padrão em foco do Pensador: registo próprio; não envia
    except Exception as e:
        state['errors'].append({'at': pd.iso(now), 'error': 'padrão em foco: %s' % type(e).__name__})
    save()
    Path(a.out).write_text(json.dumps(public(state, now), ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps(public(state, now)['counts']))


if __name__ == '__main__':
    sys.exit(main())
