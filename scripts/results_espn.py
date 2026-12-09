"""Resultados pela API pública do site da ESPN (sem chave, sem quota publicada; API não documentada).

Ensaio de 09/12/2026 (workflow results-probe, jogos de 02 a 08/12): 220 ligas de futebol; liquidaria 53 dos 517 jogos
por liquidar no histórico (Taça da Holanda, EFL Trophy, AFC Champions League, Bolívia, Paraguai, Índia…) e, nos 165
jogos já liquidados por outra fonte que encontrou, deu sempre o mesmo resultado (165/165).

Só conta o tempo regulamentar: apenas o estado STATUS_FULL_TIME (prolongamento, penáltis e adiados ficam de fora).
Devolve os jogos no formato da BSD (home_team, away_team, event_date, home_score, away_score), para usar a mesma
correspondência estrita/aproximada. A lista de ligas é guardada no estado e relida uma vez por semana.
"""
import datetime as dt
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

LEAGUES_URL = 'https://sports.core.api.espn.com/v2/sports/soccer/leagues?limit=1000'
BOARD_URL = 'https://site.api.espn.com/apis/site/v2/sports/soccer/%s/scoreboard?dates=%s&limit=400'
ROOTS = ('https://sports.core.api.espn.com/', 'https://site.api.espn.com/')
LEAGUES_EVERY = dt.timedelta(days=7)
WORKERS = 6


class ESPN:
    def __init__(self, state, now, opener=urllib.request.urlopen, sleep=time.sleep):
        self.state, self.now, self.opener, self.sleep = state, now, opener, sleep
        self.errors = 0

    def _get(self, url):
        if not url.startswith(ROOTS):
            raise ValueError('URL ESPN inesperado')
        req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'goal-roi-pinnacle/1.0'})
        for k in range(3):
            try:
                with self.opener(req, timeout=30) as r:
                    return json.loads(r.read(20_000_000).decode('utf-8'))
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and k < 2:
                    self.sleep(2 * (k + 1))
                    continue
                if e.code == 400:                         # liga sem jogos nesse formato: nada
                    return {}
                raise
            except (urllib.error.URLError, TimeoutError, OSError):
                if k < 2:
                    self.sleep(2 * (k + 1))
                    continue
                raise

    def slugs(self):
        c = self.state.setdefault('espn', {})
        at = c.get('leagues_at')
        fresh = False
        if at:
            try:
                fresh = self.now - dt.datetime.fromisoformat(at.replace('Z', '+00:00')) < LEAGUES_EVERY
            except ValueError:
                fresh = False
        if c.get('leagues') and fresh:
            return c['leagues']
        data = self._get(LEAGUES_URL) or {}
        out = []
        for item in data.get('items') or []:
            ref = str(item.get('$ref') or '')
            if '/leagues/' in ref:
                out.append(ref.split('/leagues/')[-1].split('?')[0])
        if out:
            c['leagues'], c['leagues_at'] = sorted(set(out)), self.now.strftime('%Y-%m-%dT%H:%M:%SZ')
        return c.get('leagues') or []

    def _board(self, slug, day):
        try:
            return parse(self._get(BOARD_URL % (slug, day.strftime('%Y%m%d'))) or {}, slug)
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            self.errors += 1
            return None

    def finished(self, day):
        """Todos os jogos terminados (90 min) desse dia nas ligas da ESPN. Erro se mais de metade das ligas falhar."""
        slugs = self.slugs()
        if not slugs:
            raise OSError('ESPN sem lista de ligas')
        with ThreadPoolExecutor(WORKERS) as pool:
            parts = list(pool.map(lambda s: self._board(s, day), slugs))
        bad = sum(1 for p in parts if p is None)
        if bad * 2 > len(slugs):
            raise OSError('ESPN: %d de %d ligas falharam' % (bad, len(slugs)))
        return [e for p in parts if p for e in p]


def parse(data, slug=None):
    out = []
    for e in data.get('events') or []:
        comp = (e.get('competitions') or [{}])[0]
        st = ((comp.get('status') or e.get('status') or {}).get('type') or {})
        if not st.get('completed') or st.get('name') != 'STATUS_FULL_TIME':
            continue
        teams = {c.get('homeAway'): c for c in comp.get('competitors') or []}
        h, a = teams.get('home') or {}, teams.get('away') or {}
        try:
            hs, as_ = int(h.get('score')), int(a.get('score'))
        except (TypeError, ValueError):
            continue
        out.append({'home_team': (h.get('team') or {}).get('displayName') or '',
                    'away_team': (a.get('team') or {}).get('displayName') or '',
                    'event_date': e.get('date'), 'home_score': hs, 'away_score': as_, 'league': slug, 'status': 'FT'})
    return out
