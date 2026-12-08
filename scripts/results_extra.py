"""Resultados para as fichas ao vivo da pinnapi: correspondência aproximada (segura) e Highlightly como reserva.

Correspondência (sempre as DUAS equipas, um único candidato):
  1. estrita (pinnacle_drops.match_bsd): nomes normalizados iguais, hora a menos de 3 h;
  2. aproximada: formas do mesmo nome (FC/SC/AC, acentos, "U-21"/"U21"/"Under 21", "II"/"B", aliases revistos em
     data/team_aliases.json) ou um nome contido no outro com uma palavra distintiva em comum; hora a menos de 60 min;
     a categoria (sub-21, sub-23, sub-19, B, feminino) tem de coincidir.
Diagnóstico: para os jogos que ficam por liquidar, guarda até 3 jogos do fornecedor à mesma hora (±60 min) com uma das
equipas parecida — só nomes, para se ver porque não bateu certo.

Highlightly (plano grátis, 100 pedidos/dia, partilhado): um pedido por jogo (data + nome da equipa da casa), no máximo
12 por execução, de 60 em 60 min, até 3 tentativas por jogo; pára se restarem menos de 10 pedidos no dia.
Só conta o estado "Finished" (90 minutos). Segredo HIGHLIGHTLY_KEY (só no cabeçalho; nunca impresso).
"""
import datetime as dt
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pinnacle_drops as pd

ROOT = Path(__file__).resolve().parents[1]
HL_ROOT = 'https://sports.highlightly.net/football/matches'
LOOSE_TOL = dt.timedelta(minutes=60)
GENERIC = {'united', 'city', 'town', 'athletic', 'athletico', 'atletico', 'rovers', 'wanderers', 'county', 'real',
           'sporting', 'olympic', 'olympique', 'racing', 'deportivo', 'dynamo', 'dinamo', 'albion', 'borough', 'sport',
           'sports', 'football', 'saint', 'st', 'new', 'north', 'south', 'east', 'west', 'al', 'el', 'la', 'le', 'los',
           'and', 'women', 'ladies', 'w', 'reserves', 'youth', 'academy', 'fc'}
CATS = {'u17', 'u18', 'u19', 'u20', 'u21', 'u22', 'u23', 'b', 'women'}
HL_MAX_PER_RUN, HL_EVERY_MIN, HL_MIN_REMAINING, HL_TRIES = 12, 60, 10, 3


def load_aliases(path=ROOT / 'data' / 'team_aliases.json'):
    try:
        raw = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    out = {}
    for k, v in raw.items():
        if k.startswith('_') or not isinstance(v, list):
            continue
        names = {loose(k)} | {loose(x) for x in v}
        for n in names:
            out.setdefault(n, set()).update(names)
    return out


def loose(name):
    s = ' ' + pd.norm(name) + ' '
    s = re.sub(r' (?:u|sub|under) ?(\d\d) ', r' u\1 ', s)
    s = re.sub(r' u(\d\d)s ', r' u\1 ', s)
    s = re.sub(r' (?:ii|2) ', ' b ', s)
    s = re.sub(r' (?:women|womens|woman|ladies|w|fem|feminino|femenino|frauen) ', ' women ', s)
    words = [w for w in s.split() if w not in pd.DESIG]
    return ' '.join(words)


def same_team(a, b, aliases=None):
    la, lb = loose(a), loose(b)
    if not la or not lb:
        return False
    if la == lb or lb in (aliases or {}).get(la, ()):
        return True
    ta, tb = set(la.split()), set(lb.split())
    if (ta & CATS) != (tb & CATS):
        return False                                   # sub-21 nunca é a equipa principal
    small, big = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    distinct = {w for w in small - CATS if len(w) >= 4 and w not in GENERIC}
    return bool(distinct) and small <= big


def match_loose(game, events, aliases=None):
    kick = pd.utc(game.get('kickoff'))
    found = []
    for e in events:
        t = pd.utc(e.get('event_date'))
        hs, as_ = e.get('home_score'), e.get('away_score')
        if not (t and kick and abs(t - kick) <= LOOSE_TOL and isinstance(hs, int) and isinstance(as_, int)):
            continue
        if same_team(game.get('home'), e.get('home_team'), aliases) and same_team(game.get('away'), e.get('away_team'), aliases):
            found.append((hs + as_, (hs, as_)))
    return found[0] if len(found) == 1 else None


def near(game, events, aliases=None):
    """Jogos do fornecedor à mesma hora com pelo menos uma equipa parecida (só nomes, para diagnóstico)."""
    kick = pd.utc(game.get('kickoff'))
    out = []
    for e in events:
        t = pd.utc(e.get('event_date'))
        if not (t and kick and abs(t - kick) <= LOOSE_TOL):
            continue
        if same_team(game.get('home'), e.get('home_team'), aliases) or same_team(game.get('away'), e.get('away_team'), aliases):
            out.append('%s – %s (%s)' % (e.get('home_team'), e.get('away_team'), e.get('status') or '?'))
    return out[:3]


def settle_with(state, games, events, source, aliases, log=print):
    """Liquida com a lista de jogos de um fornecedor: estrita, depois aproximada; regista o diagnóstico do resto."""
    n = 0
    for g in games:
        if g.get('goals') is not None:
            continue
        res, how = pd.match_bsd(g, events), 'estrita'
        if not res:
            res, how = match_loose(g, events, aliases), 'aproximada'
        if res:
            g['goals'], g['ft'], g['ft_source'], g['ft_match'] = res[0], res[1], source, how
            g.pop('near', None)
            n += 1
        else:
            cands = near(g, events, aliases)
            if cands:
                g.setdefault('near', {})[source] = cands
    return n


# ------------------------------------------------------------------------------------------------- Highlightly

class HL:
    """Só leitura. A chave vai só no cabeçalho e nunca é impressa."""
    def __init__(self, token, opener=urllib.request.urlopen):
        self.token, self.opener, self.remaining = token, opener, None

    def get(self, **params):
        req = urllib.request.Request(HL_ROOT + '?' + urllib.parse.urlencode(params),
                                     headers={'x-rapidapi-key': self.token, 'Accept': 'application/json',
                                              'User-Agent': 'goal-roi-pinnacle/1.0'})
        try:
            with self.opener(req, timeout=25) as r:
                rem = r.headers.get('x-ratelimit-requests-remaining') if getattr(r, 'headers', None) else None
                self.remaining = int(rem) if rem and str(rem).isdigit() else self.remaining
                return json.loads(r.read(5_000_000).decode('utf-8'))
        except urllib.error.HTTPError as e:
            raise RuntimeError('Highlightly HTTP %d' % e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise RuntimeError('Highlightly indisponível') from None

    def by_home(self, day, home):
        page = self.get(date=day, homeTeamName=home, limit=100)
        rows = page.get('data') if isinstance(page, dict) else None
        return [to_event(m) for m in rows or [] if isinstance(m, dict)]


def to_event(m):
    state = m.get('state') or {}
    sc = re.match(r'^\s*(\d+)\s*-\s*(\d+)\s*$', str((state.get('score') or {}).get('current') or ''))
    done = state.get('description') == 'Finished' and sc is not None
    return {'id': m.get('id'), 'status': state.get('description'), 'event_date': m.get('date'),
            'home_team': (m.get('homeTeam') or {}).get('name') or '', 'away_team': (m.get('awayTeam') or {}).get('name') or '',
            'home_score': int(sc[1]) if done else None, 'away_score': int(sc[2]) if done else None}


def hl_queries(game):
    """Nome completo e, se for diferente, a palavra mais distintiva (a pesquisa por nome pode ser exata)."""
    full = str(game.get('home') or '').strip()
    words = [w for w in re.findall(r"[^\W\d_]+", full) if len(w) >= 4 and w.casefold() not in GENERIC]
    out = [full] if full else []
    if words and words[0] != full:
        out.append(words[0])
    return out


def settle_hl(state, hl, now, aliases, log=print):
    if hl is None:
        return 0
    last = pd.utc(state.get('hl_last'))
    if last and now - last < dt.timedelta(minutes=HL_EVERY_MIN):
        return 0
    pending = sorted((g for g in state['games'].values() if g.get('goals') is None and g.get('score_wanted')
                      and g.get('hl_tries', 0) < HL_TRIES), key=lambda g: g.get('kickoff') or '', reverse=True)
    if not pending:
        return 0
    state['hl_last'] = pd.iso(now)
    used, n = 0, 0
    for g in pending:
        if used >= HL_MAX_PER_RUN or (hl.remaining is not None and hl.remaining < HL_MIN_REMAINING):
            break
        g['hl_tries'] = g.get('hl_tries', 0) + 1
        events = []
        for q in hl_queries(g):
            if used >= HL_MAX_PER_RUN:
                break
            try:
                events = hl.by_home(g['kickoff'][:10], q)
            except RuntimeError as e:
                state.setdefault('errors', []).append({'at': pd.iso(now), 'error': str(e)})
                return n
            used += 1
            if events:
                break
        n += settle_with(state, [g], events, 'highlightly', aliases, log)
    log('Highlightly: %d resultados com %d pedidos' % (n, used))
    return n
