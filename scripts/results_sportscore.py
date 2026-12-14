"""Resultados pelo SportScore (sportscore.com): API pública, sem chave, ~10 000 pedidos/24 h por IP.

Condição de uso grátis: link visível "Powered by SportScore" nas páginas que mostram os dados (docs/pinnacle.html).

Ensaio de 14/12/2026 (ramo probe-sportscore-openligadb): por equipa liquidou 436 de 758 jogos pendentes (58 %);
concordou com 66 de 70 jogos já liquidados e os 4 diferentes eram todos de taças (o SportScore soma prolongamento e
penáltis). Por isso:
  - taças e eliminatórias ficam de fora (CUP_WORDS no nome da liga);
  - só conta o estado "finished" sem indicação de prolongamento ou penáltis.

Como funciona (por jogo, não por dia — a lista por dia corta nos 200 jogos e não tem paginação):
  1. /api/v1/search/?q=<equipa> -> slug da equipa (guardado em state['sportscore']['slugs']);
  2. /api/v1/fixtures/?date=<dia>&team=<slug> -> jogos dessa equipa nesse dia (e no seguinte, se o jogo for tarde);
  3. correspondência da produção (results_extra.settle_with): estrita, depois aproximada.
Tentativas próprias por jogo: a partir do fim do jogo, até 3, com pelo menos 12 h entre elas. Limites: PER_RUN pedidos
por execução e DAY_CAP por dia e por pipeline; pára ao primeiro 429 ou ao fim de 5 erros seguidos.
"""
import datetime as dt
import json
import time
import urllib.error
import urllib.parse
import urllib.request

import pinnacle_drops as pd
import results_extra as rx

ROOT = 'https://sportscore.com/api/v1/'
UA = 'goal-roi-pinnacle/1.0 (+https://github.com/nunovinhas-creator/goal-roi)'
PER_RUN = 220
DAY_CAP = 4500
MAX_TRIES = 3
RETRY_AFTER = dt.timedelta(hours=12)
END_AFTER = dt.timedelta(hours=2, minutes=15)
MAX_AGE = dt.timedelta(days=21)
SLUG_CACHE_MAX = 6000
PAUSE = 0.15
CUP_WORDS = ('cup', 'copa', 'coupe', 'coppa', 'pokal', 'taca', 'taça', 'beker', 'kupa', 'cupa', 'kubok', 'trophy',
             'shield', 'super', 'play-off', 'playoff', 'play off', 'knockout', 'qualif', 'friendl', 'club friendlies')
BAD_STATUS = ('aet', 'extra', 'pen', 'postp', 'cancel', 'abandon', 'interr', 'suspend', 'award', 'walkover')


class Stop(Exception):
    pass


def is_cup(g):
    s = ' %s ' % str(g.get('league') or '').lower()
    return any(w in s for w in CUP_WORDS)


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def to_event(m):
    """Jogo SportScore -> formato BSD (home_team, away_team, event_date, home_score, away_score)."""
    status = ' '.join(str(m.get(k) or '') for k in ('status', 'status_text')).lower().strip()
    hs, as_ = _int(m.get('home_score')), _int(m.get('away_score'))
    if 'finish' not in status or any(w in status for w in BAD_STATUS):
        hs = as_ = None
    name = lambda v: (v.get('name') if isinstance(v, dict) else v) or ''
    return {'home_team': name(m.get('home')), 'away_team': name(m.get('away')), 'event_date': m.get('time'),
            'home_score': hs, 'away_score': as_, 'status': status, 'league': m.get('competition')}


class SportScore:
    def __init__(self, state, now, opener=urllib.request.urlopen, sleep=time.sleep, per_run=PER_RUN, day_cap=DAY_CAP):
        self.state, self.now, self.opener, self.sleep = state, now, opener, sleep
        self.box = state.setdefault('sportscore', {})
        day = now.date().isoformat()
        if (self.box.get('quota') or {}).get('day') != day:
            self.box['quota'] = {'day': day, 'used': 0}
        self.left = min(per_run, day_cap - self.box['quota']['used'])
        self.errors_in_row = 0
        self.errors_total = 0

    def _get(self, path, **params):
        if self.left <= 0:
            raise Stop('limite de pedidos')
        self.left -= 1
        self.box['quota']['used'] += 1
        req = urllib.request.Request(ROOT + path + '?' + urllib.parse.urlencode(params),
                                     headers={'User-Agent': UA, 'Accept': 'application/json'})
        try:
            with self.opener(req, timeout=25) as r:
                data = json.loads(r.read(5_000_000).decode('utf-8'))
            self.errors_in_row = 0
            return data
        except urllib.error.HTTPError as e:
            if e.code == 429:
                raise Stop('SportScore 429') from None
            self._fail()
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            self._fail()
        finally:
            self.sleep(PAUSE)
        return None

    def _fail(self):
        self.errors_in_row += 1
        self.errors_total += 1
        if self.errors_in_row >= 5:
            raise Stop('SportScore: 5 erros seguidos')

    def slugs(self, team):
        cache = self.box.setdefault('slugs', {})
        if team in cache:
            return cache[team]
        data = self._get('search/', q=str(team)[:60], sport='football', limit=5)
        if data is None:
            return []
        found = [t.get('slug') for t in (data.get('teams') or []) if isinstance(t, dict) and t.get('slug')][:2]
        if len(cache) >= SLUG_CACHE_MAX:
            for k in list(cache)[:SLUG_CACHE_MAX // 5]:
                del cache[k]
        cache[team] = found
        return found

    def events(self, g):
        kick = pd.utc(g['kickoff'])
        days = sorted({kick.date().isoformat(), (kick + dt.timedelta(hours=3)).date().isoformat()})
        for side in ('home', 'away'):
            for slug in self.slugs(g.get(side)):
                evs = []
                for d in days:
                    data = self._get('fixtures/', sport='football', date=d, team=slug, limit=20)
                    evs += [to_event(m) for m in rows_of(data)]
                if evs:
                    return evs
        return []


def rows_of(data):
    """Lista de jogos da resposta (a chave do envelope não está documentada)."""
    if isinstance(data, list):
        return [m for m in data if isinstance(m, dict) and 'home' in m]
    if isinstance(data, dict):
        for v in data.values():
            if isinstance(v, list) and v and isinstance(v[0], dict) and 'home' in v[0]:
                return [m for m in v if isinstance(m, dict)]
    return []


def wanted(g, now):
    if g.get('status') != 'ok' or g.get('goals') is not None or g.get('ft_conflict') or is_cup(g):
        return False
    kick = pd.utc(g.get('kickoff'))
    if not kick or now < kick + END_AFTER or now - kick > MAX_AGE:
        return False
    tries = g.get('ss_tries', 0)
    if tries >= MAX_TRIES:
        return False
    last = pd.utc(g.get('ss_last'))
    return not last or now - last >= RETRY_AFTER


def settle(state, ss, games, now, log=print, deadline=None, priority=None):
    """Liquida pelo SportScore os jogos pendentes elegíveis. -> número de liquidados."""
    if ss is None:
        return 0
    todo = [g for g in games if wanted(g, now)]
    epoch = lambda g: pd.utc(g['kickoff']).timestamp()
    todo.sort(key=lambda g: (g.get('ss_tries', 0), priority(g) if priority else 0, -epoch(g)))   # mais recentes primeiro
    aliases = rx.load_aliases()
    n = seen = 0
    reason = None
    for g in todo:
        if deadline is not None and time.monotonic() > deadline:
            reason = 'tempo'
            break
        before = getattr(ss, 'errors_total', 0)
        try:
            evs = ss.events(g)
        except Stop as e:
            reason = str(e)
            break
        if getattr(ss, 'errors_total', 0) > before and not evs:
            continue                                     # erro de rede: a tentativa não conta
        g['ss_tries'] = g.get('ss_tries', 0) + 1
        g['ss_last'] = pd.iso(now)
        seen += 1
        n += rx.settle_with(state, [g], evs, 'sportscore', aliases, log)
    log('SPORTSCORE: %d resultados em %d jogos (%d elegíveis; pedidos hoje %d%s)'
        % (n, seen, len(todo), ss.box['quota']['used'], '; parou: %s' % reason if reason else ''))
    return n
