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
HORIZON_H = 96      # janela de jogos mostrados (horas)
ODD_MIN = 1.74          # 1 / 0,576 (acerto no teste histórico)
HIST_HIT = 57.6
K, HFA = 20.0, 65.0
STATE_VERSION = 4  # muda quando a correspondência de nomes muda: recalcula o Elo desde o instantâneo
# Ligas domésticas BSD -> país no clubelo
LEAGUES = {1: ('ENG', 'Premier League'), 12: ('ENG', 'Championship'), 86: ('ENG', 'League One'),
           87: ('ENG', 'League Two'), 2: ('POR', 'Liga Portugal'), 88: ('POR', 'Liga Portugal 2'),
           3: ('ESP', 'La Liga'), 38: ('ESP', 'Segunda División'), 4: ('ITA', 'Serie A'), 100: ('ITA', 'Serie B'),
           5: ('GER', 'Bundesliga'), 94: ('GER', '2. Bundesliga'), 6: ('FRA', 'Ligue 1'), 10: ('NED', 'Eredivisie'),
           11: ('TUR', 'Süper Lig'), 13: ('SCO', 'Premiership'), 14: ('BEL', 'Pro League'), 23: ('ROM', 'Liga 1'), 24: ('GRE', 'Super League'), 25: ('POL', 'Ekstraklasa'), 26: ('SWE', 'Allsvenskan'),
           54: ('NOR', 'Eliteserien'), 84: ('DEN', 'Superliga'), 96: ('AUT', 'Bundesliga')}
ALIAS = {  # nome BSD normalizado -> nome no ficheiro de ratings (estilo football-data)
    'manchester city': 'Man City', 'manchester united': 'Man United', 'nottingham forest': "Nott'm Forest",
    'wolverhampton wanderers': 'Wolves', 'wolverhampton': 'Wolves', 'queens park rangers': 'QPR',
    'west bromwich albion': 'West Brom', 'sheffield wednesday': 'Sheffield Weds', 'peterborough united': 'Peterboro',
    'bristol rovers': 'Bristol Rvs', 'mk dons': 'Milton Keynes Dons', 'milton keynes dons': 'Milton Keynes Dons',
    'atletico madrid': 'Ath Madrid', 'atletico de madrid': 'Ath Madrid', 'athletic club': 'Ath Bilbao',
    'athletic bilbao': 'Ath Bilbao', 'sporting gijon': 'Sp Gijon', 'deportivo de la coruna': 'La Coruna',
    'deportivo la coruna': 'La Coruna', 'deportivo de a coruna': 'La Coruna', 'rcd espanyol': 'Espanol', 'espanyol': 'Espanol', 'rayo vallecano': 'Vallecano',
    'real sociedad': 'Sociedad', 'real sociedad b': 'Sociedad B', 'real betis': 'Betis', 'celta vigo': 'Celta',
    'racing santander': 'Santander', 'real racing club': 'Santander', 'real valladolid': 'Valladolid',
    'sporting cp': 'Sp Lisbon', 'sporting clube de portugal': 'Sp Lisbon', 'sc braga': 'Sp Braga', 'braga': 'Sp Braga',
    'estrela da amadora': 'Est Amadora', 'vitoria sc': 'Guimaraes', 'vitoria guimaraes': 'Guimaraes',
    'fc porto': 'Porto', 'sl benfica': 'Benfica', 'pacos de ferreira': 'Pacos Ferreira', 'cd nacional': 'Nacional',
    'heart of midlothian': 'Hearts', 'queen of the south': 'Queen of Sth', 'raith rovers': 'Raith Rvs',
    'sint truidense vv': 'St Truiden', 'royale union saint gilloise': 'St. Gilloise', 'union saint gilloise': 'St. Gilloise',
    'kaa gent': 'Gent', 'krc genk': 'Genk', 'royal antwerp': 'Antwerp', 'standard liege': 'Standard',
    'zulte waregem': 'Waregem', 'oud heverlee leuven': 'Oud-Heverlee Leuven',
    'eintracht frankfurt': 'Ein Frankfurt', 'borussia monchengladbach': "M'gladbach", "borussia m gladbach": "M'gladbach",
    'bayer 04 leverkusen': 'Leverkusen', 'bayer leverkusen': 'Leverkusen', 'borussia dortmund': 'Dortmund',
    'fc bayern munchen': 'Bayern Munich', 'bayern munchen': 'Bayern Munich', '1 fc koln': 'FC Koln', 'fc koln': 'FC Koln',
    '1 fc heidenheim 1846': 'Heidenheim', 'tsg hoffenheim': 'Hoffenheim', '1 fsv mainz 05': 'Mainz',
    'sv werder bremen': 'Werder Bremen', 'vfb stuttgart': 'Stuttgart', 'vfl wolfsburg': 'Wolfsburg',
    'fc st pauli': 'St Pauli', 'hamburger sv': 'Hamburg', 'hertha bsc': 'Hertha', 'fc schalke 04': 'Schalke 04',
    'sv darmstadt 98': 'Darmstadt', 'spvgg greuther furth': 'Greuther Furth', 'sv elversberg': 'Elversberg',
    '1 fc nurnberg': 'Nurnberg', '1 fc kaiserslautern': 'Kaiserslautern', 'karlsruher sc': 'Karlsruhe',
    'paris saint germain': 'Paris SG', 'stade rennais': 'Rennes', 'stade brestois 29': 'Brest', 'stade de reims': 'Reims',
    'olympique de marseille': 'Marseille', 'olympique marseille': 'Marseille', 'olympique lyonnais': 'Lyon',
    'as saint etienne': 'St Etienne', 'saint etienne': 'St Etienne', 'rc strasbourg alsace': 'Strasbourg',
    'ogc nice': 'Nice', 'rc lens': 'Lens', 'losc lille': 'Lille', 'as monaco': 'Monaco', 'le havre ac': 'Le Havre',
    'internazionale': 'Inter', 'inter milan': 'Inter', 'ac milan': 'Milan', 'as roma': 'Roma', 'ss lazio': 'Lazio',
    'hellas verona': 'Verona', 'ssc napoli': 'Napoli',
    'bodo glimt': 'Bodoe Glimt', 'bod glimt': 'Bodoe Glimt', 'tromso': 'Tromso', 'troms il': 'Tromso', 'troms': 'Tromso',
    'preston north end': 'Preston', 'sporting braga': 'Sp Braga', 'basaksehir fk': 'Buyuksehyr',
    'asteras aktor': 'Asteras Tripolis', 'asteras tripolis': 'Asteras Tripolis', 'apo levadiakos': 'Levadeiakos',
    'levadiakos': 'Levadeiakos', 'wsg tirol': 'Wattens', 'nps volos': 'Volos NFC', 'volos': 'Volos NFC',
    'aps atromitos athinon': 'Atromitos', 'sv zulte waregem': 'Waregem', 'ofi crete': 'OFI Crete', 'ofi': 'OFI Crete',
    'celta fortuna': 'Celta B', 'stade brestois': 'Brest', 'avs futebol sad': 'AVS', 'grazer ak 1902': 'GAK',
    'odds bk': 'Odd Grenland', 'wisla plock': 'Plock', 'psv': 'PSV Eindhoven', 'az': 'AZ Alkmaar', 'fortuna sittard': 'For Sittard',
    'nec': 'Nijmegen', 'nec nijmegen': 'Nijmegen', 'rkc waalwijk': 'Waalwijk', 'pec zwolle': 'Zwolle', 'fc utrecht': 'Utrecht',
    'sc heerenveen': 'Heerenveen', 'fc groningen': 'Groningen', 'heracles almelo': 'Heracles', 'fc volendam': 'Volendam',
    'sparta rotterdam': 'Sparta Rotterdam', 'go ahead eagles': 'Go Ahead Eagles', 'nac breda': 'NAC Breda',
    'lech poznan': 'Lech', 'legia warszawa': 'Legia', 'legia warsaw': 'Legia', 'rakow czestochowa': 'Rakow',
    'jagiellonia bialystok': 'Jagiellonia', 'pogon szczecin': 'Pogon', 'gornik zabrze': 'Gornik', 'slask wroclaw': 'Slask',
    'zaglebie lubin': 'Lubin', 'wisla krakow': 'Wisla', 'widzew lodz': 'Widzew', 'lechia gdansk': 'Lechia',
    'gks katowice': 'Katowice', 'korona kielce': 'Korona', 'cracovia': 'Cracovia', 'piast gliwice': 'Piast Gliwice',
    'fcsb': 'Steaua', 'fc fcsb': 'Steaua', 'cfr cluj': 'CFR Cluj', 'universitatea craiova': 'Craiova',
    'cs universitatea craiova': 'Craiova', 'fc rapid bucuresti': 'Rapid Bucuresti', 'rapid bucuresti': 'Rapid Bucuresti',
    'dinamo bucuresti': 'Dinamo Bucuresti', 'farul constanta': 'Farul', 'sepsi osk': 'Sepsi', 'u cluj': 'Universitatea Cluj',
    'fc botosani': 'Botosani', 'petrolul ploiesti': 'Petrolul Ploiesti', 'uta arad': 'UTA Arad', 'otelul galati': 'Otelul Galati',
    'hermannstadt': 'Hermannstadt', 'fc hermannstadt': 'Hermannstadt', 'hamkam': 'Ham-Kam', 'tromso il': 'Tromso', 'lillestrom sk': 'Lillestrom',
    'aalesunds fk': 'Aalesund', 'sarpsborg 08': 'Sarpsborg', 'stromsgodset': 'Stromsgodset', 'valerenga': 'Valerenga',
    'ifk goteborg': 'Goeteborg', 'malmo ff': 'Malmoe', 'mjallby aif': 'Mjaellby', 'djurgardens if': 'Djurgarden',
    'bk hacken': 'Haecken', 'ifk norrkoping': 'Norrkoeping', 'orgryte is': 'Oergryte', 'orebro sk': 'Oerebro',
    'osters if': 'Oester', 'ik sirius': 'IK Sirius', 'if elfsborg': 'Elfsborg', 'hammarby if': 'Hammarby',
    'degerfors if': 'Degerfors', 'halmstads bk': 'Halmstad', 'ifk varnamo': 'Varnamo', 'gais': 'GAIS',
    'fc kobenhavn': 'FC Kobenhavn', 'fc copenhagen': 'FC Kobenhavn', 'fc nordsjaelland': 'Nordsjaelland',
    'brondby if': 'Brondby', 'agf': 'Aarhus', 'aarhus gf': 'Aarhus', 'fc midtjylland': 'Midtjylland',
    'randers fc': 'Randers', 'silkeborg if': 'Silkeborg', 'vejle boldklub': 'Vejle', 'odense boldklub': 'Odense',
    'red bull salzburg': 'Salzburg', 'fc red bull salzburg': 'Salzburg', 'sk rapid': 'Rapid Wien', 'rapid wien': 'Rapid Wien',
    'fk austria wien': 'Austria Wien', 'sk sturm graz': 'Sturm Graz', 'scr altach': 'Altach', 'wolfsberger ac': 'Wolfsberg',
    'tsv hartberg': 'Hartberg', 'sv ried': 'Ried', 'grazer ak': 'GAK', 'fc blau weiss linz': 'BW Linz', 'lask': 'LASK',
    'olympiacos': 'Olympiakos', 'olympiacos piraeus': 'Olympiakos', 'aek athens': 'AEK', 'paok': 'PAOK',
    'caykur rizespor': 'Rizespor', 'goztepe': 'Goztep', 'istanbul basaksehir': 'Buyuksehyr', 'basaksehir': 'Buyuksehyr',
    'fatih karagumruk': 'Karagumruk', 'genclerbirligi': 'Genclerbirligi', 'gaziantep fk': 'Gaziantep',
}
SUFFIX = {'united', 'hotspur', 'county', 'city', 'albion', 'town', 'athletic', 'rovers', 'wanderers', 'and', 'hove',
          'coimbra', 'il', 'sk', 'if', 'aif', 'fk', 'bk', 'de', 'la', 'a', 'del', 'calcio', 'football', 'fc'}
RESERVE = {'b', 'ii', 'u19', 'u21', 'u23', '2', 'reserves', 'women', 'w', 'castilla', 'fortuna', 'jong', 'promesas',
           'mestalla', 'madrileno', 'atletic', 'primavera'}
UNMATCHED = {}
CUPS = []
DESIG = {'fc', 'cf', 'sc', 'ac', 'afc', 'fk', 'sv', 'sk', 'cd', 'ud', 'sd', 'rc', 'ss', 'as', 'us', 'vfl', 'vfb', 'tsg',
         'bk', 'if', 'ik', 'aik', 'kv', 'krc', 'rsc', 'cs', 'ca', 'cp', 'rcd', 'club', 'de', 'calcio', '1', 'f', 'c'}


def norm(s):
    s = str(s or '').replace('ø', 'o').replace('Ø', 'O').replace('æ', 'ae').replace('ß', 'ss').replace('ı', 'i').replace('ł', 'l').replace('Ł', 'L').replace('đ', 'd')
    s = unicodedata.normalize('NFKD', s)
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


def translit(s):
    t = str(s or '')
    for a, b in (('ö', 'oe'), ('ø', 'oe'), ('ä', 'ae'), ('æ', 'ae'), ('ü', 'ue'), ('å', 'aa'),
                 ('Ö', 'Oe'), ('Ø', 'Oe'), ('Ä', 'Ae'), ('Ü', 'Ue'), ('Å', 'Aa')):
        t = t.replace(a, b)
    return t


def matcher(seed):
    import difflib
    by_country = {}
    for x in seed:
        by_country.setdefault(x['country'], []).append(x['club'])
    cache = {}

    def find(team, country):
        key = (team, country)
        if key in cache:
            return cache[key]
        clubs = by_country.get(country, [])
        res = None
        a = ALIAS.get(norm(team))
        if a in clubs:
            res = a
        if res is None:
            exact = {}
            for c in clubs:
                for v in (norm(c), core(c)):
                    exact.setdefault(v, set()).add(c)
            for v in (norm(team), core(team), norm(translit(team)), core(translit(team))):
                if v in exact and len(exact[v]) == 1:
                    res = next(iter(exact[v])); break
        if res is None:
            hits = set()
            for v in (core(team), core(translit(team)), norm(team), norm(translit(team))):
                tt = set(v.split())
                for c in clubs:
                    cc = set(core(c).split())
                    if cc and cc <= tt and (set(norm(c).split()) & RESERVE) == (tt & RESERVE) and len(''.join(cc)) >= 4:
                        hits.add(c)
            if len(hits) == 1:
                res = hits.pop()
        if res is None:
            tres = set(norm(team).split()) & RESERVE
            pool = [c for c in clubs if (set(norm(c).split()) & RESERVE) == tres]
            best, score = None, 0.0
            for v in {core(team), core(translit(team))}:
                for c in pool:
                    r = difflib.SequenceMatcher(None, v, core(c)).ratio()
                    if r > score:
                        best, score = c, r
            if score >= 0.82:
                res = best
        cache[key] = res
        return res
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
    if not state.get('elo') or state.get('versao') != STATE_VERSION:
        state = {'versao': STATE_VERSION, 'elo': {x['club']: x['elo'] for x in seed}, 'eventos_processados': [],
                 'ate': SEED_DATE, 'registo': state.get('registo', [])}
    # 1) atualizar Elo com resultados desde o último dia processado (com 2 dias de sobreposição)
    start = dt.date.fromisoformat(state['ate']) - dt.timedelta(days=2)
    day = start
    while day <= now.date():
        fin = bsd.events(date_from=day.isoformat(), date_to=day.isoformat(), status='finished')
        update_elo(state, fin, find)
        day += dt.timedelta(days=1)
    state['ate'] = now.date().isoformat()
    elo = state['elo']
    # 2) jogos das próximas HORIZON_H horas nas ligas cobertas
    upcoming = bsd.events(date_from=now.date().isoformat(), date_to=(now + dt.timedelta(hours=HORIZON_H)).date().isoformat())
    lista, sem_elo, candidatos = [], 0, 0
    reg = {r['event_id']: r for r in state['registo']}
    for e in upcoming:
        if e.get('league_id') not in LEAGUES or e.get('status') not in ('notstarted', None):
            continue
        if str(e.get('stage') or 'regular-season') != 'regular-season':
            CUPS.append((e.get('league_id'), e.get('stage'), e.get('home_team'), e.get('away_team')))
            continue
        try:
            ko = dt.datetime.fromisoformat(str(e['event_date']).replace('Z', '+00:00'))
        except Exception:
            continue
        if ko <= now or ko > now + dt.timedelta(hours=HORIZON_H):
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
        row = {'event_id': e['id'], 'league_id': e.get('league_id'), 'fase': e.get('stage'), 'jogo': f"{e.get('home_team')} — {e.get('away_team')}", 'liga': lname, 'pais': cty,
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
        'proximas_48h': lista, 'janela_horas': HORIZON_H, 'jogos_sem_elo': sem_elo, 'candidatos_elo': candidatos,
        'registo': state['registo'][-200:], 'resultado': stats(state['registo']), 'pedidos_bsd': bsd.n}
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps({k: out[k] for k in ('jogos_sem_elo', 'candidatos_elo', 'resultado', 'pedidos_bsd')}, ensure_ascii=False))
    um = sorted(UNMATCHED.items(), key=lambda x: -x[1])
    out_diag = {'equipas_sem_correspondencia': len(um), 'exemplos': um[:40]}
    print('fora (não é fase regular):', CUPS[:20])
    print('diagnostico', json.dumps(out_diag, ensure_ascii=False))
    print('cumprem:', [(r['jogo'], r['odd_over25'], r['dif_elo']) for r in lista if r['cumpre']])
    print('outros favoritos fortes:', [(r['jogo'], r['odd_over25']) for r in lista if not r['cumpre']][:15])


if __name__ == '__main__':
    main()
