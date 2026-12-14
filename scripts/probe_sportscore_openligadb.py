"""Ensaio (só leitura): SportScore e OpenLigaDB conseguem liquidar os jogos pendentes dos Drops Pinnacle?

Lê o estado do ramo pinnapi-dados (ficheiro passado em argumento). Para cada fonte:
  - pendentes liquidáveis (todos e só os que tiveram alerta: Condição A ou cérebro);
  - quantos desses nenhuma outra fonte do ensaio dá (ganho exclusivo);
  - concordância com os jogos já liquidados (BSD/ESPN/Highlightly);
  - ligas onde encontra resultados.
A correspondência é a da produção: estrita (pinnacle_drops.match_bsd) e depois aproximada (results_extra.match_loose,
com data/team_aliases.json). Não grava nada no repositório: só no registo do job e em $GITHUB_STEP_SUMMARY.

SportScore: GET https://sportscore.com/api/v1/fixtures/?sport=football&date=AAAA-MM-DD&status=finished&limit=200
  (sem chave; ~10 000 pedidos/24 h/IP; exige link "Powered by SportScore" nas páginas que usem os dados).
OpenLigaDB: GET https://api.openligadb.de/getavailableleagues e /getmatchdata/{liga}/{época} (sem chave; 60 pedidos/min).
"""
import collections
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pinnacle_drops as pd  # noqa: E402
import results_extra as rx  # noqa: E402

UA = 'goal-roi-ensaio/1.0 (+https://github.com/nunovinhas-creator/goal-roi)'
SS = 'https://sportscore.com/api/v1/fixtures/'
OL = 'https://api.openligadb.de'
BAD_STATUS = ('aet', 'extra', 'pen', 'penalt', 'postp', 'cancel', 'abandon', 'interr', 'suspend', 'award', 'walkover')
LOG = []


def say(*a):
    s = ' '.join(str(x) for x in a)
    print(s, flush=True)
    LOG.append(s)


def get(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'application/json'})
    for k in range(3):
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, json.loads(r.read(30_000_000).decode('utf-8'))
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and k < 2:
                time.sleep(3 * (k + 1))
                continue
            return e.code, None
        except Exception as e:                               # noqa: BLE001 - ensaio: regista e continua
            if k < 2:
                time.sleep(3 * (k + 1))
                continue
            return type(e).__name__, None


def match_list(data):
    """Primeira lista de objectos com equipas, onde quer que esteja na resposta."""
    if isinstance(data, list):
        if data and isinstance(data[0], dict) and ('home' in data[0] or 'home_team' in data[0]):
            return data
        for x in data:
            r = match_list(x)
            if r:
                return r
    if isinstance(data, dict):
        for v in data.values():
            r = match_list(v)
            if r:
                return r
    return []


def _name(v):
    if isinstance(v, dict):
        return v.get('name') or v.get('short_name') or v.get('slug')
    return v


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def ss_event(m):
    status = ' '.join(str(m.get(k) or '') for k in ('status', 'status_text')).lower()
    hs, as_ = _int(m.get('home_score')), _int(m.get('away_score'))
    if (hs is None or as_ is None) and isinstance(m.get('score'), str) and '-' in m['score']:
        p = m['score'].replace(' ', '').split('-')
        hs, as_ = _int(p[0]), _int(p[1])
    ok = 'finish' in status or status.strip() in ('ft', 'ended')
    if not ok or any(w in status for w in BAD_STATUS):
        hs = as_ = None
    comp = m.get('competition') or m.get('league') or m.get('tournament')
    return {'home_team': _name(m.get('home') or m.get('home_team')), 'away_team': _name(m.get('away') or m.get('away_team')),
            'event_date': m.get('time') or m.get('start_time') or m.get('date'), 'home_score': hs, 'away_score': as_,
            'status': status.strip(), 'league': _name(comp)}


def sportscore(days):
    events, codes, sample = [], [], None
    for d in days:
        base = {'sport': 'football', 'date': d, 'status': 'finished', 'limit': 200}
        code, data = get(SS + '?' + urllib.parse.urlencode(base))
        rows = match_list(data)
        sample = sample or (rows[0] if rows else None)
        got = list(rows)
        if len(rows) >= 200:                              # sem paginação documentada: experimenta offset e page
            for extra in ({'offset': 200}, {'page': 2}):
                c2, d2 = get(SS + '?' + urllib.parse.urlencode(dict(base, **extra)))
                r2 = match_list(d2)
                new = [r for r in r2 if r not in got]
                codes.append('%s %s:%s +%d novos' % (d[5:], list(extra)[0], c2, len(new)))
                got += new
                time.sleep(0.5)
        codes.append('%s %s (%d)' % (d[5:], code, len(rows)))
        events += [ss_event(m) for m in got]
        time.sleep(0.5)
    return events, codes, sample


def openligadb(days):
    code, leagues = get(OL + '/getavailableleagues')
    if not isinstance(leagues, list):
        return [], ['getavailableleagues %s' % code], None
    seasons = {str(dt.date.fromisoformat(d).year) for d in days} | {str(dt.date.fromisoformat(d).year - 1) for d in days}
    foot = [lg for lg in leagues if str(lg.get('leagueSeason')) in seasons
            and ((lg.get('sport') or {}).get('sportId') in (1, None) or 'fu' in str((lg.get('sport') or {}).get('sportName', '')).lower())]
    say('OpenLigaDB: %d ligas no total; %d de futebol nas épocas %s' % (len(leagues), len(foot), sorted(seasons)))
    lo, hi = min(days), max(days)
    events, codes, sample = [], [], None
    for lg in foot[:250]:
        c, data = get('%s/getmatchdata/%s/%s' % (OL, lg.get('leagueShortcut'), lg.get('leagueSeason')))
        n = 0
        for m in data or []:
            t = str(m.get('matchDateTimeUTC') or '')
            if not (lo <= t[:10] <= hi):
                continue
            sample = sample or m
            res = [r for r in m.get('matchResults') or [] if r.get('resultTypeID') == 2] if m.get('matchIsFinished') else []
            hs, as_ = (res[0].get('pointsTeam1'), res[0].get('pointsTeam2')) if res else (None, None)
            events.append({'home_team': (m.get('team1') or {}).get('teamName'), 'away_team': (m.get('team2') or {}).get('teamName'),
                           'event_date': t, 'home_score': hs, 'away_score': as_, 'status': 'finished' if res else '',
                           'league': lg.get('leagueName')})
            n += 1
        if n:
            codes.append('%s:%d' % (lg.get('leagueShortcut'), n))
        time.sleep(1.1)                                   # 60 pedidos/min
    return events, codes, sample


def find(g, events, aliases):
    fin = [e for e in events if isinstance(e['home_score'], int) and isinstance(e['away_score'], int)]
    r = pd.match_bsd(g, fin)
    if r:
        return r, 'estrita'
    r = rx.match_loose(g, fin, aliases)
    return (r, 'aproximada') if r else (None, None)


def league_of(g, events, aliases):
    for e in rx.near_events(g, events, aliases):
        return e.get('league')
    return None


def main(path):
    now = dt.datetime.now(dt.timezone.utc)
    state = json.load(open(path))
    games = {k: g for k, g in state['games'].items() if g.get('status') == 'ok' and pd.utc(g.get('kickoff'))
             and pd.utc(g['kickoff']) <= now - dt.timedelta(hours=3)}
    pend = {k: g for k, g in games.items() if g.get('goals') is None}
    done = {k: g for k, g in games.items() if g.get('goals') is not None and g.get('ft')}
    alerted = set((state.get('alerta_a') or {}).get('sent', {}))
    alerted |= {p.get('event_id') for p in ((state.get('brain') or {}).get('picks_hit') or {}).values()
                if p.get('telegram') == 'entregue'}
    alerted |= set((state.get('over_provavel') or {}).get('sent', {}))
    pend_alert = {k for k in pend if k.replace('pinnapi-', '') in alerted or k in alerted}
    days = sorted({g['kickoff'][:10] for g in games.values()})
    aliases = rx.load_aliases()
    say('# Ensaio SportScore / OpenLigaDB (%s UTC)' % now.strftime('%d/%m %H:%M'))
    say('')
    say('Jogos já começados há > 3 h: %d · por liquidar: %d (com alerta: %d) · liquidados: %d · dias %s a %s'
        % (len(games), len(pend), len(pend_alert), len(done), days[0], days[-1]))
    found = {}
    for name, fn in (('SportScore', sportscore), ('OpenLigaDB', openligadb)):
        t0 = time.monotonic()
        events, codes, sample = fn(days)
        hits = {k: r for k, g in pend.items() if (r := find(g, events, aliases)[0])}
        how = collections.Counter(find(g, events, aliases)[1] for k, g in pend.items() if k in hits)
        found[name] = set(hits)
        chk = [(g, find(g, events, aliases)[0]) for g in done.values()]
        chk = [(g, r) for g, r in chk if r]
        agree = [(g, r) for g, r in chk if list(r[1]) == list(g['ft'])[:2]]
        wrong = [(g, r) for g, r in chk if list(r[1]) != list(g['ft'])[:2]]
        leagues = collections.Counter(pend[k].get('league') for k in hits)
        fin = sum(1 for e in events if isinstance(e['home_score'], int))
        say('')
        say('## %s (%.0f s)' % (name, time.monotonic() - t0))
        say('')
        say('Respostas: ' + '; '.join(codes[:60]) + (' …' if len(codes) > 60 else ''))
        say('')
        say('- Jogos recebidos: %d (com resultado final de 90 min: %d)' % (len(events), fin))
        say('- **Pendentes liquidáveis: %d de %d (%.0f %%)** — estrita %d, aproximada %d'
            % (len(hits), len(pend), 100 * len(hits) / max(1, len(pend)), how['estrita'], how['aproximada']))
        say('- **Pendentes com alerta liquidáveis: %d de %d**' % (len(set(hits) & pend_alert), len(pend_alert)))
        say('- Concordância com jogos já liquidados: %d de %d iguais%s'
            % (len(agree), len(chk), (' · diferentes: ' + '; '.join('%s – %s: nosso %s, fonte %s' % (
                g['home'], g['away'], list(g['ft'])[:2], list(r[1])) for g, r in wrong[:8])) if wrong else ''))
        say('- Ligas com mais pendentes liquidáveis: ' + ', '.join('%s (%d)' % kv for kv in leagues.most_common(15)))
        if sample is not None:
            say('- Exemplo de objecto da fonte: `%s`' % json.dumps(sample, ensure_ascii=False)[:600])
    say('')
    say('## Ganho exclusivo')
    a, b = found.get('SportScore', set()), found.get('OpenLigaDB', set())
    say('- Só SportScore: %d · só OpenLigaDB: %d · as duas: %d · total sem repetir: %d de %d'
        % (len(a - b), len(b - a), len(a & b), len(a | b), len(pend)))
    left = collections.Counter(pend[k].get('league') for k in pend if k not in a | b)
    say('- Ligas que continuam por liquidar (top 20): ' + ', '.join('%s (%d)' % kv for kv in left.most_common(20)))
    out = os.environ.get('GITHUB_STEP_SUMMARY')
    if out:
        with open(out, 'a', encoding='utf-8') as f:
            f.write('\n'.join(LOG) + '\n')


if __name__ == '__main__' and os.environ.get('PROBE_MODE') != 'team':
    main(sys.argv[1])


# ------------------------------------------------------------------------------------------- v2: por equipa
SEARCH = 'https://sportscore.com/api/v1/search/'
DETAIL = 'https://sportscore.com/api/widget/match/'


def _slug_list(data):
    out = []

    def walk(x):
        if isinstance(x, dict):
            if x.get('slug') and (x.get('type') in (None, 'team') or 'team' in str(x.get('url', ''))):
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(data)
    return out


def by_team(path, max_games=None):
    now = dt.datetime.now(dt.timezone.utc)
    state = json.load(open(path))
    aliases = rx.load_aliases()
    games = {k: g for k, g in state['games'].items() if g.get('status') == 'ok' and pd.utc(g.get('kickoff'))
             and pd.utc(g['kickoff']) <= now - dt.timedelta(hours=3)}
    pend = {k: g for k, g in games.items() if g.get('goals') is None}
    done = {k: g for k, g in games.items() if g.get('goals') is not None and g.get('ft')}
    alerted = set((state.get('alerta_a') or {}).get('sent', {}))
    alerted |= {p.get('event_id') for p in ((state.get('brain') or {}).get('picks_hit') or {}).values() if p.get('telegram') == 'entregue'}
    pend_alert = {k for k in pend if k in alerted}
    say('')
    say('# SportScore por equipa (%s UTC)' % now.strftime('%d/%m %H:%M'))
    cache, reqs, sample_search, statuses = {}, [0], [None], collections.Counter()

    def team_slugs(name):
        if name in cache:
            return cache[name]
        reqs[0] += 1
        code, data = get(SEARCH + '?' + urllib.parse.urlencode({'q': name[:60], 'sport': 'football', 'limit': 5}))
        sample_search[0] = sample_search[0] or data
        cache[name] = [s.get('slug') for s in _slug_list(data)][:3]
        time.sleep(0.15)
        return cache[name]

    def events_for(g):
        evs = []
        for side in ('home', 'away'):
            for slug in team_slugs(g[side]):
                for day in sorted({g['kickoff'][:10], (pd.utc(g['kickoff']) + dt.timedelta(hours=3)).date().isoformat()}):
                    reqs[0] += 1
                    code, data = get(SS + '?' + urllib.parse.urlencode({'sport': 'football', 'date': day, 'team': slug, 'limit': 20}))
                    statuses[code] += 1
                    evs += [ss_event(m) for m in match_list(data)]
                    time.sleep(0.15)
                if evs:
                    return evs
        return evs

    hits, how = {}, collections.Counter()
    items = list(pend.items())[:max_games] if max_games else list(pend.items())
    t0 = time.monotonic()
    for i, (k, g) in enumerate(items):
        if time.monotonic() - t0 > 14 * 60:
            say('(parado aos 14 min, %d de %d jogos vistos)' % (i, len(items)))
            items = items[:i]
            break
        r, kind = find(g, events_for(g), aliases)
        if r:
            hits[k], how[kind] = r, how[kind] + 1
    seen = {k for k, _ in items}
    say('- Pedidos: %d · respostas fixtures: %s' % (reqs[0], dict(statuses)))
    say('- **Pendentes liquidáveis: %d de %d vistos (%.0f %%)** — estrita %d, aproximada %d'
        % (len(hits), len(seen), 100 * len(hits) / max(1, len(seen)), how['estrita'], how['aproximada']))
    say('- **Pendentes com alerta liquidáveis: %d de %d**' % (len(set(hits) & pend_alert), len(pend_alert & seen)))
    lg = collections.Counter(pend[k].get('league') for k in hits)
    say('- Ligas liquidáveis: ' + ', '.join('%s (%d)' % kv for kv in lg.most_common(20)))
    left = collections.Counter(pend[k].get('league') for k in seen if k not in hits)
    say('- Continuam por liquidar: ' + ', '.join('%s (%d)' % kv for kv in left.most_common(15)))
    say('- Exemplo de pesquisa: `%s`' % json.dumps(sample_search[0], ensure_ascii=False)[:500])
    # concordância numa amostra de 80 liquidados, pela mesma via
    chk = wrong = 0
    for k, g in list(done.items())[:80]:
        r, _ = find(g, events_for(g), aliases)
        if r:
            chk += 1
            if list(r[1]) != list(g['ft'])[:2]:
                wrong += 1
                say('  diferente: %s – %s (%s): nosso %s, fonte %s' % (g['home'], g['away'], g.get('league'), list(g['ft'])[:2], list(r[1])))
    say('- Concordância (amostra de 80 liquidados): %d de %d iguais' % (chk - wrong, chk))


def details(names):
    """Detalhe bruto dos jogos discordantes (procura o jogo pelo nome e pede /api/widget/match/)."""
    say('')
    say('# Detalhe dos jogos discordantes')
    for home, away, day in names:
        slugs = _slug_list(get(SEARCH + '?' + urllib.parse.urlencode({'q': home, 'sport': 'football', 'limit': 3}))[1])
        for s in slugs[:1]:
            _, data = get(SS + '?' + urllib.parse.urlencode({'sport': 'football', 'date': day, 'team': s['slug']}))
            for m in match_list(data):
                url = str(m.get('url') or '')
                mslug = url.rstrip('/').split('/')[-1]
                _, det = get(DETAIL + '?' + urllib.parse.urlencode({'sport': 'football', 'slug': mslug}))
                say('## %s – %s %s' % (home, away, day))
                say('`%s`' % json.dumps(det, ensure_ascii=False)[:2500])


if __name__ == '__main__' and os.environ.get('PROBE_MODE') == 'team':
    details([('Gamba Osaka', 'Urawa', '2026-12-13'), ('Yokohama FC', 'FC Tokyo', '2026-12-13'), ('Gornik Zabrze', 'Avia Swidnik', '2026-12-10')])
    by_team(sys.argv[1])
    out = os.environ.get('GITHUB_STEP_SUMMARY')
    if out:
        with open(out, 'a', encoding='utf-8') as f:
            f.write('\n'.join(LOG) + '\n')
