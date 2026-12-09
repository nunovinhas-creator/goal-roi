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
HL_MAX_PER_RUN, HL_EVERY_MIN, HL_MIN_REMAINING, HL_TRIES = 20, 60, 5, 3   # a quota é toda nossa desde que o ScanGoal parou
LLM_URL = 'https://api.cloudflare.com/client/v4/accounts/%s/ai/v1/chat/completions'
LLM_MODEL = '@cf/meta/llama-3.3-70b-instruct-fp8-fast'
LLM_MAX_PER_RUN, LLM_MAX_PER_DAY = 25, 200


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
    return found[0] if found and len(set(found)) == 1 else None   # vários candidatos só se todos tiverem o mesmo resultado


def near_events(game, events, aliases=None):
    """Jogos do fornecedor à mesma hora com pelo menos uma equipa parecida."""
    kick = pd.utc(game.get('kickoff'))
    out = []
    for e in events:
        t = pd.utc(e.get('event_date'))
        if not (t and kick and abs(t - kick) <= LOOSE_TOL):
            continue
        if same_team(game.get('home'), e.get('home_team'), aliases) or same_team(game.get('away'), e.get('away_team'), aliases):
            out.append(e)
    return out[:3]


def near(game, events, aliases=None):
    """Só nomes, para diagnóstico."""
    return ['%s – %s (%s)' % (e.get('home_team'), e.get('away_team'), e.get('status') or '?')
            for e in near_events(game, events, aliases)]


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
            g.pop('near_ev', None)
            n += 1
        else:
            evs = near_events(g, events, aliases)
            if evs:
                g.setdefault('near', {})[source] = near(g, evs, aliases)
                g.setdefault('near_ev', {})[source] = [
                    {'home': e.get('home_team'), 'away': e.get('away_team'), 'date': e.get('event_date'),
                     'hs': e.get('home_score'), 'as': e.get('away_score'), 'status': e.get('status')} for e in evs]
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


def settle_hl(state, hl, now, aliases, log=print, only=None, max_per_run=HL_MAX_PER_RUN, min_remaining=HL_MIN_REMAINING,
              priority=None):
    if hl is None:
        return 0
    last = pd.utc(state.get('hl_last'))
    if last and now - last < dt.timedelta(minutes=HL_EVERY_MIN):
        return 0
    pending = sorted((g for g in state['games'].values() if g.get('goals') is None and g.get('score_wanted')
                      and g.get('hl_tries', 0) < HL_TRIES and not g.get('ft_conflict')
                      and (only is None or only(g))), key=lambda g: g.get('kickoff') or '', reverse=True)
    if priority is not None:                      # ordem estável: primeiro a prioridade, depois o mais recente
        pending.sort(key=priority)
    if not pending:
        return 0
    state['hl_last'] = pd.iso(now)
    used, n = 0, 0
    for g in pending:
        if used >= max_per_run or (hl.remaining is not None and hl.remaining < min_remaining):
            break
        g['hl_tries'] = g.get('hl_tries', 0) + 1
        events = []
        for q in hl_queries(g):
            if used >= max_per_run:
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


# ------------------------------------------------------------------------- identificação pelo LLM (Workers AI)

class LLM:
    """Cloudflare Workers AI (segredos CLOUDFLARE_ACCOUNT_ID e MASTER_BRAIN_LLM_API_KEY; nunca impressos).
    Só responde se dois jogos são o mesmo; o resultado vem sempre do fornecedor, nunca do modelo."""
    def __init__(self, account, key, opener=urllib.request.urlopen):
        self.account, self.key, self.opener = account, key, opener

    def same(self, a, b):
        prompt = ('Fixture A (bookmaker): "%s" vs "%s", kickoff %s UTC, competition "%s".\n'
                  'Fixture B (results provider): "%s" vs "%s", kickoff %s UTC.\n'
                  'Are A and B the same football match: the same two clubs, home and away in the same order, and the '
                  'same team category (senior, U21/U23/U19, B team, women)? Different spellings or languages of a '
                  'club name count as the same club. Reply only with JSON {"same": true} or {"same": false}.'
                  % (a['home'], a['away'], a['kickoff'], a.get('league') or '?', b['home'], b['away'], b['date']))
        body = json.dumps({'model': LLM_MODEL, 'temperature': 0, 'max_tokens': 20, 'messages': [
            {'role': 'system', 'content': 'You identify football fixtures. Answer only with the requested JSON.'},
            {'role': 'user', 'content': prompt}]}).encode('utf-8')
        req = urllib.request.Request(LLM_URL % self.account, data=body, headers={
            'Authorization': 'Bearer ' + self.key, 'Content-Type': 'application/json', 'User-Agent': 'goal-roi-pinnacle/1.0'})
        try:
            with self.opener(req, timeout=60) as r:
                text = json.loads(r.read(200_000).decode('utf-8'))['choices'][0]['message']['content']
        except urllib.error.HTTPError as e:
            raise RuntimeError('LLM HTTP %d' % e.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError, IndexError, TypeError):
            raise RuntimeError('LLM indisponível') from None
        m = re.search(r'"same"\s*:\s*(true|false)', str(text))
        return None if not m else m.group(1) == 'true'


def settle_llm(state, llm, now, log=print, cap=None):
    """Jogos por liquidar com candidatos parecidos e terminados: o modelo diz se é o mesmo jogo.
    Só liquida se os candidatos confirmados (um por fonte, no máximo) tiverem o mesmo resultado; a decisão fica gravada para não perguntar duas vezes."""
    if llm is None:
        return 0
    day = now.date().isoformat()
    q = state.setdefault('llm_quota', {})
    if q.get('day') != day:
        q.clear()
        q.update(day=day, used=0)
    asked = state.setdefault('llm_pairs', {})
    day_cap = LLM_MAX_PER_DAY if cap is None else min(LLM_MAX_PER_DAY, cap)   # cap: o que sobra do limite único
    n = used = 0
    for g in state['games'].values():
        if g.get('goals') is not None or not g.get('score_wanted') or not g.get('near_ev'):
            continue
        yes = []
        for src, evs in g['near_ev'].items():
            for e in evs:
                if not (isinstance(e.get('hs'), int) and isinstance(e.get('as'), int)):
                    continue
                key = '%s|%s|%s|%s|%s' % (g.get('home'), g.get('away'), e['home'], e['away'], (g.get('kickoff') or '')[:10])
                if key not in asked:
                    if used >= LLM_MAX_PER_RUN or q['used'] >= day_cap:
                        continue
                    try:
                        verdict = llm.same({'home': g['home'], 'away': g['away'], 'kickoff': g['kickoff'], 'league': g.get('league')}, e)
                    except RuntimeError as err:
                        state.setdefault('errors', []).append({'at': pd.iso(now), 'error': str(err)})
                        log('LLM: %d resultados (%d perguntas)' % (n, used))
                        return n
                    used += 1
                    q['used'] += 1
                    asked[key] = verdict
                if asked[key] is True:
                    yes.append((src, e))
        if yes and len({(e['hs'], e['as']) for _, e in yes}) == 1:   # o mesmo jogo pode vir das duas fontes
            src, e = yes[0]
            g['goals'], g['ft'], g['ft_source'], g['ft_match'] = e['hs'] + e['as'], (e['hs'], e['as']), src, 'llm'
            g.pop('near_ev', None)
            n += 1
    log('LLM: %d resultados (%d perguntas)' % (n, used))
    return n


# ----------------------------------------------------------------------------- BSD (estrita + aproximada)

def settle_bsd_days(state, bsd, games, now, tried_key, max_tries, log=print):
    """Lê os jogos terminados da BSD (dia anterior, o próprio e o seguinte) e liquida estrita/aproximada."""
    import urllib.error as _ue
    aliases = load_aliases()
    tried = state.setdefault(tried_key, {})
    days = sorted({g['kickoff'][:10] for g in games if g.get('kickoff')}, reverse=True)
    days = [d for d in days if tried.get(d, 0) < max_tries][:pd.BSD_MAX_DAYS_PER_RUN]
    cache, n = {}, 0
    for d in days:
        day = dt.date.fromisoformat(d)
        events = []
        for x in (day - dt.timedelta(days=1), day, day + dt.timedelta(days=1)):
            if x not in cache:
                try:
                    cache[x] = bsd.finished(x)
                except (_ue.URLError, ValueError, TimeoutError, OSError) as e:
                    state.setdefault('errors', []).append({'at': pd.iso(now), 'error': 'BSD %s: %s' % (x, type(e).__name__)})
                    cache[x] = []
            events += cache[x]
        tried[d] = tried.get(d, 0) + 1
        n += settle_with(state, [g for g in games if g['kickoff'][:10] == d], events, 'bsd', aliases, log)
    log('BSD: %d resultados em %d dias' % (n, len(days)))
    return n
