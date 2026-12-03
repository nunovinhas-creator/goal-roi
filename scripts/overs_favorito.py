"""Overs — favorito forte. Lista os jogos que cumprem a condição e mede o resultado real.

Condição (achado histórico de 03/12/2026, ver protocol/overs-favorito-2026-12-03.md):
  |Elo casa − Elo fora| > 150  e  odd de consenso Over 2,5 entre 1,70 e 1,90.

Elo: ratings do clubelo (instantâneo de 01/09/2026 via xgabora/Club-Football-Match-Data-2000-2025), atualizados
com os resultados da BSD pela fórmula do clubelo (K = 20, margem de golos, vantagem de casa estimada).
Odds e resultados: BSD (consenso grátis). Só leitura. A chave BSD nunca é impressa.
"""
import argparse
import csv
import datetime as dt
import io
import json
import math
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = 'https://sports.bzzoiro.com/api/v2/'
ELO_URL = 'https://raw.githubusercontent.com/xgabora/Club-Football-Match-Data-2000-2025/main/data/EloRatings.csv'
SEED_DATE = '2026-09-01'
ELO_MIN_DIFF = 150
ODD_LO, ODD_HI = 1.70, 1.90
ODD_MIN = 1.74          # 1 / 0,576 (acerto no teste histórico)
HIST_HIT = 57.6
K, HFA = 20.0, 65.0
# Ligas domésticas BSD -> país no clubelo
LEAGUES = {1: ('ENG', 'Premier League'), 12: ('ENG', 'Championship'), 86: ('ENG', 'League One'),
           87: ('ENG', 'League Two'), 2: ('POR', 'Liga Portugal'), 88: ('POR', 'Liga Portugal 2'),
           3: ('ESP', 'La Liga'), 38: ('ESP', 'Segunda División'), 4: ('ITA', 'Serie A'), 100: ('ITA', 'Serie B'),
           5: ('GER', 'Bundesliga'), 94: ('GER', '2. Bundesliga'), 6: ('FRA', 'Ligue 1'), 10: ('NED', 'Eredivisie'),
           11: ('TUR', 'Süper Lig'), 13: ('SCO', 'Premiership'), 14: ('BEL', 'Pro League'), 15: ('SUI', 'Super League'),
           23: ('ROM', 'Liga 1'), 24: ('GRE', 'Super League'), 25: ('POL', 'Ekstraklasa'), 26: ('SWE', 'Allsvenskan'),
           54: ('NOR', 'Eliteserien'), 84: ('DEN', 'Superliga'), 96: ('AUT', 'Bundesliga'), 99: ('CZE', 'First League')}
ALIAS = {  # nome BSD normalizado -> nome clubelo normalizado (só quando a regra automática falha)
    'manchester city': 'man city', 'manchester united': 'man united', 'nottingham forest': 'forest',
    'wolverhampton': 'wolves', 'wolverhampton wanderers': 'wolves', 'sheffield united': 'sheffield united',
    'paris saint germain': 'paris sg', 'internazionale': 'inter', 'inter milan': 'inter', 'ac milan': 'milan',
    'atletico madrid': 'atletico', 'atletico de madrid': 'atletico', 'real betis': 'betis', 'real sociedad': 'sociedad',
    'borussia monchengladbach': 'gladbach', 'bayer leverkusen': 'leverkusen', 'eintracht frankfurt': 'frankfurt',
    'bayern munich': 'bayern', 'bayern munchen': 'bayern', 'borussia dortmund': 'dortmund', 'rb leipzig': 'rb leipzig',
    'sporting cp': 'sporting', 'sporting lisbon': 'sporting', 'sport lisboa e benfica': 'benfica', 'sl benfica': 'benfica',
    'fc porto': 'porto', 'sc braga': 'braga', 'vitoria guimaraes': 'guimaraes', 'vitoria sc': 'guimaraes',
    'psv eindhoven': 'psv', 'ajax amsterdam': 'ajax', 'az alkmaar': 'alkmaar', 'feyenoord rotterdam': 'feyenoord',
    'olympique marseille': 'marseille', 'olympique lyonnais': 'lyon', 'olympique lyon': 'lyon', 'as monaco': 'monaco',
    'tottenham hotspur': 'tottenham', 'brighton and hove albion': 'brighton', 'west ham united': 'west ham',
    'newcastle united': 'newcastle', 'leeds united': 'leeds', 'leicester city': 'leicester', 'ipswich town': 'ipswich',
    'celtic glasgow': 'celtic', 'glasgow rangers': 'rangers', 'galatasaray sk': 'galatasaray',
    'fenerbahce sk': 'fenerbahce', 'besiktas jk': 'besiktas', 'club brugge kv': 'brugge', 'club brugge': 'brugge',
    'rsc anderlecht': 'anderlecht', 'red bull salzburg': 'salzburg', 'fc salzburg': 'salzburg',
    'fc copenhagen': 'fc kobenhavn', 'kobenhavn': 'fc kobenhavn', 'olympiacos piraeus': 'olympiakos',
    'olympiacos': 'olympiakos', 'paok thessaloniki': 'paok', 'panathinaikos athens': 'panathinaikos',
}
UNMATCHED = {}
DESIG = {'fc', 'cf', 'sc', 'ac', 'afc', 'fk', 'sv', 'sk', 'cd', 'ud', 'sd', 'rc', 'ss', 'as', 'us', 'vfl', 'vfb', 'tsg',
         'bk', 'if', 'ik', 'aik', 'kv', 'krc', 'rsc', 'cs', 'ca', 'cp', 'rcd', 'club', 'de', 'calcio', '1', 'f', 'c'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or ''))
    s = ''.join(c for c in s if not unicodedata.combining(c)).casefold().replace('&', 'and')
    return ' '.join(re.findall(r'[a-z0-9]+', s))


def core(s):
    w = [x for x in norm(s).split() if x not in DESIG]
    return ' '.join(w) or norm(s)


class BSD:
    def __init__(self, token):
        self.token, self.n = token, 0

    def get(self, path_or_url, **params):
        url = path_or_url if path_or_url.startswith(ROOT) else ROOT + path_or_url + '?' + urllib.parse.urlencode(params)
        if not url.startswith(ROOT):
            raise RuntimeError('URL inesperado')
        req = urllib.request.Request(url, headers={'Authorization': 'Token ' + self.token, 'Accept': 'application/json',
                                                   'User-Agent': 'goal-roi-overs/1.0'})
        for k in range(4):
            try:
                self.n += 1
                with urllib.request.urlopen(req, timeout=40) as r:
                    return json.load(r)
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and k < 3:
                    time.sleep(3 * (k + 1)); continue
                print('BSD HTTP', e.code, path_or_url.split('?')[0][-40:])
                return None
            except Exception as e:
                if k < 3:
                    time.sleep(3 * (k + 1)); continue
                print('BSD erro', type(e).__name__)
                return None

    def events(self, **params):
        out, page = [], self.get('events/', limit=200, **params)
        while page:
            out += page.get('results', [])
            nxt = page.get('next')
            page = self.get(nxt) if nxt else None
        return out


def load_seed(cache):
    f = Path(cache) / 'elo_seed.csv'
    if not f.exists():
        with urllib.request.urlopen(urllib.request.Request(ELO_URL, headers={'User-Agent': 'goal-roi-overs/1.0'}), timeout=120) as r:
            txt = r.read().decode()
        rows = [x for x in csv.DictReader(io.StringIO(txt)) if x['date'] == SEED_DATE]
        f.parent.mkdir(parents=True, exist_ok=True)
        with f.open('w', newline='') as fh:
            w = csv.DictWriter(fh, fieldnames=['club', 'country', 'elo'])
            w.writeheader()
            for x in rows:
                w.writerow({'club': x['club'], 'country': x['country'], 'elo': x['elo']})
    with f.open() as fh:
        return [dict(x, elo=float(x['elo'])) for x in csv.DictReader(fh)]


def matcher(seed):
    by_country = {}
    for x in seed:
        by_country.setdefault(x['country'], {})[norm(x['club'])] = x['club']

    def find(team, country):
        names = by_country.get(country, {})
        n = norm(team)
        cands = [ALIAS.get(n), n, core(team)]
        for c in cands:
            if c and c in names:
                return names[c]
        c = core(team)
        hits = [v for k, v in names.items() if core(k) == c]
        if len(hits) == 1:
            return hits[0]
        toks = set(c.split())
        best = [v for k, v in names.items() if toks and (set(core(k).split()) <= toks or toks <= set(core(k).split()))]
        if len(best) == 1:
            return best[0]
        return None
    return find


def expected(dr):
    return 1 / (10 ** (-dr / 400) + 1)


def update_elo(state, finished, find):
    elo, done = state['elo'], set(state['eventos_processados'])
    for e in sorted(finished, key=lambda e: e.get('event_date') or ''):
        if e.get('id') in done or e.get('league_id') not in LEAGUES:
            continue
        h, a = e.get('home_score'), e.get('away_score')
        if not (isinstance(h, int) and isinstance(a, int)):
            continue
        cty = LEAGUES[e['league_id']][0]
        ch, ca = find(e.get('home_team'), cty), find(e.get('away_team'), cty)
        done.add(e['id'])
        if not ch or not ca or ch not in elo or ca not in elo:
            for t, c in ((e.get('home_team'), ch), (e.get('away_team'), ca)):
                if not c:
                    UNMATCHED[cty + ':' + str(t)] = UNMATCHED.get(cty + ':' + str(t), 0) + 1
            continue
        we = expected(elo[ch] - elo[ca] + HFA)
        w = 1.0 if h > a else 0.5 if h == a else 0.0
        delta = K * math.sqrt(max(1, abs(h - a))) * (w - we)
        elo[ch] += delta
        elo[ca] -= delta
    state['eventos_processados'] = sorted(done)


def over_odds(bsd, event_id):
    r = bsd.get('odds/', event_id=event_id, market='over_under_25', bookmaker_slug='consensus')
    for x in (r or {}).get('results', []):
        if x.get('outcome') == 'over' and x.get('is_live') in (None, False):
            return x
    return None


def stats(rows):
    s = [r for r in rows if r.get('resultado') in ('ganha', 'perde')]
    n = len(s)
    if not n:
        return {'jogos': 0}
    win = sum(r['resultado'] == 'ganha' for r in s)
    pnl = [(r['odd_lista'] - 1) if r['resultado'] == 'ganha' else -1.0 for r in s]
    m = sum(pnl) / n
    sd = (sum((p - m) ** 2 for p in pnl) / (n - 1)) ** .5 if n > 1 else 0
    clv = [r['odd_lista'] / r['odd_fecho'] - 1 for r in s if r.get('odd_fecho')]
    return {'jogos': n, 'ganhas': win, 'acerto': round(100 * win / n, 1),
            'roi': round(100 * m, 1), 'roi_ic95': [round(100 * (m - 1.96 * sd / n ** .5), 1), round(100 * (m + 1.96 * sd / n ** .5), 1)],
            'clv_medio': round(100 * sum(clv) / len(clv), 2) if clv else None, 'lucro_unidades': round(sum(pnl), 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--state', required=True, help='overs_estado.json (persistido no ramo overs-dados)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--cache', default='.cache/overs')
    a = ap.parse_args()
    token = os.environ.get('BSD_API_KEY', '').strip()
    if not token:
        raise SystemExit('sem BSD_API_KEY')
    bsd = BSD(token)
    now = dt.datetime.now(dt.timezone.utc)
    seed = load_seed(a.cache)
    find = matcher(seed)
    sp = Path(a.state)
    state = json.loads(sp.read_text()) if sp.exists() else {}
    if not state.get('elo'):
        state = {'elo': {x['club']: x['elo'] for x in seed}, 'eventos_processados': [], 'ate': SEED_DATE, 'registo': []}
    # 1) atualizar Elo com resultados desde o último dia processado (com 2 dias de sobreposição)
    start = dt.date.fromisoformat(state['ate']) - dt.timedelta(days=2)
    day = start
    while day <= now.date():
        fin = bsd.events(date_from=day.isoformat(), date_to=day.isoformat(), status='finished')
        update_elo(state, fin, find)
        day += dt.timedelta(days=1)
    state['ate'] = now.date().isoformat()
    elo = state['elo']
    # 2) jogos das próximas 48 h nas ligas cobertas
    upcoming = bsd.events(date_from=now.date().isoformat(), date_to=(now + dt.timedelta(days=2)).date().isoformat())
    lista, sem_elo, candidatos = [], 0, 0
    reg = {r['event_id']: r for r in state['registo']}
    for e in upcoming:
        if e.get('league_id') not in LEAGUES or e.get('status') not in ('notstarted', None):
            continue
        try:
            ko = dt.datetime.fromisoformat(str(e['event_date']).replace('Z', '+00:00'))
        except Exception:
            continue
        if ko <= now or ko > now + dt.timedelta(hours=48):
            continue
        cty, lname = LEAGUES[e['league_id']]
        ch, ca = find(e.get('home_team'), cty), find(e.get('away_team'), cty)
        if not ch or not ca or ch not in elo or ca not in elo:
            sem_elo += 1
            continue
        diff = elo[ch] - elo[ca]
        if abs(diff) <= ELO_MIN_DIFF:
            continue
        candidatos += 1
        o = over_odds(bsd, e['id'])
        odd = o and o.get('decimal_odds')
        row = {'event_id': e['id'], 'jogo': f"{e.get('home_team')} — {e.get('away_team')}", 'liga': lname, 'pais': cty,
               'inicio': ko.strftime('%Y-%m-%dT%H:%MZ'), 'elo_casa': round(elo[ch]), 'elo_fora': round(elo[ca]),
               'dif_elo': round(diff), 'favorito': e.get('home_team') if diff > 0 else e.get('away_team'),
               'odd_over25': odd, 'casas': o and o.get('bookmaker_count'), 'movimento': o and o.get('movement'),
               'abertura': o and o.get('opening_decimal_odds')}
        row['cumpre'] = bool(odd and ODD_LO <= odd <= ODD_HI)
        row['acima_minimo'] = bool(odd and odd >= ODD_MIN)
        lista.append(row)
        if row['cumpre'] and e['id'] not in reg:
            reg[e['id']] = {k: row[k] for k in ('event_id', 'jogo', 'liga', 'inicio', 'dif_elo', 'favorito')}
            reg[e['id']].update(odd_lista=odd, visto_em=now.strftime('%Y-%m-%dT%H:%MZ'))
        if e['id'] in reg and odd:
            reg[e['id']]['odd_ultima'] = odd
    # 3) liquidar o registo
    pend = [r for r in reg.values() if not r.get('resultado')]
    days = sorted({r['inicio'][:10] for r in pend if r['inicio'] < now.strftime('%Y-%m-%dT%H:%MZ')})
    fin_by_id = {}
    for d in days:
        for e in bsd.events(date_from=d, date_to=d):
            fin_by_id[e.get('id')] = e
    for r in pend:
        e = fin_by_id.get(r['event_id'])
        if not e:
            continue
        if e.get('status') == 'finished' and isinstance(e.get('home_score'), int) and isinstance(e.get('away_score'), int):
            g = e['home_score'] + e['away_score']
            r['golos'] = g
            r['resultado'] = 'ganha' if g > 2.5 else 'perde'
            o = over_odds(bsd, r['event_id'])
            r['odd_fecho'] = (o and o.get('closing_decimal_odds')) or r.get('odd_ultima')
        elif e.get('status') in ('postponed', 'cancelled', 'abandoned'):
            r['resultado'] = 'anulado'
    state['registo'] = sorted(reg.values(), key=lambda r: r['inicio'])
    sp.write_text(json.dumps(state, ensure_ascii=False))
    lista.sort(key=lambda r: (not r['cumpre'], r['inicio']))
    out = {'gerado_em': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'condicao': {
        'dif_elo_min': ELO_MIN_DIFF, 'odd_min': ODD_LO, 'odd_max': ODD_HI, 'odd_minima_lucro': ODD_MIN,
        'acerto_historico': HIST_HIT, 'roi_historico_teste': 5.4, 'jogos_historico_teste': 1240},
        'proximas_48h': lista, 'jogos_sem_elo': sem_elo, 'candidatos_elo': candidatos,
        'registo': state['registo'][-200:], 'resultado': stats(state['registo']), 'pedidos_bsd': bsd.n}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ('jogos_sem_elo', 'candidatos_elo', 'resultado', 'pedidos_bsd')}, ensure_ascii=False))
    um = sorted(UNMATCHED.items(), key=lambda x: -x[1])
    out_diag = {'equipas_sem_correspondencia': len(um), 'exemplos': um[:40]}
    print('diagnostico', json.dumps(out_diag, ensure_ascii=False))
    print('cumprem:', [(r['jogo'], r['odd_over25'], r['dif_elo']) for r in lista if r['cumpre']])
    print('outros favoritos fortes:', [(r['jogo'], r['odd_over25']) for r in lista if not r['cumpre']][:15])


if __name__ == '__main__':
    main()
