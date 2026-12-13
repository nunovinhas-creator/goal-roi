"""Ensaio (só leitura): SofaScore e FotMob conseguem liquidar os jogos pendentes dos Drops Pinnacle?

Lê o estado do ramo pinnapi-dados (ficheiro passado em argumento), pede a lista de jogos de cada dia às duas fontes
e conta quantos pendentes encontram resultado final. Verifica também a concordância com jogos já liquidados.
Não grava nada no repositório: escreve só no registo do job e no resumo ($GITHUB_STEP_SUMMARY).
"""
import collections
import datetime as dt
import difflib
import gzip
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/131.0.0.0 Safari/537.36')
DAYS = 7
STOP = {'fc', 'cf', 'sc', 'ac', 'cd', 'ud', 'sd', 'ca', 'fk', 'sk', 'bk', 'if', 'afc', 'club', 'de', 'the', 'u19', 'u21',
        'u23', 'w', 'women', 'women\'s', 'fem', 'femenino', 'ii', 'b', 'reserves', 'sad', 'cp', 'calcio', '1', 'al'}


def utc(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')) if s else None


def norm(name):
    s = unicodedata.normalize('NFKD', str(name or '')).encode('ascii', 'ignore').decode().lower()
    toks = [t for t in re.split(r'[^a-z0-9]+', s) if t and t not in STOP]
    return ' '.join(toks)


def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return 0.0
    if a == b or a in b or b in a:
        return 1.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def get(url, headers=None):
    h = {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Accept-Language': 'en-US,en;q=0.9',
         'Accept-Encoding': 'gzip'}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            if r.headers.get('Content-Encoding') == 'gzip':
                raw = gzip.decompress(raw)
            return r.status, json.loads(raw.decode('utf-8'))
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:                                   # noqa: BLE001 - ensaio: regista e continua
        return type(e).__name__, None


def sofascore(day):
    out, status = [], []
    for base in ('https://api.sofascore.com', 'https://www.sofascore.com'):
        code, data = get('%s/api/v1/sport/football/scheduled-events/%s' % (base, day.isoformat()),
                         {'Referer': 'https://www.sofascore.com/', 'Origin': 'https://www.sofascore.com'})
        status.append('%s:%s' % (base.split('//')[1].split('.')[0], code))
        if data and data.get('events'):
            for e in data['events']:
                st = (e.get('status') or {}).get('type')
                hs, as_ = (e.get('homeScore') or {}), (e.get('awayScore') or {})
                ft = None
                if st == 'finished':
                    h = hs.get('normaltime', hs.get('current'))
                    a = as_.get('normaltime', as_.get('current'))
                    if h is not None and a is not None:
                        ft = (int(h), int(a))
                out.append({'home': (e.get('homeTeam') or {}).get('name'), 'away': (e.get('awayTeam') or {}).get('name'),
                            'start': dt.datetime.fromtimestamp(e.get('startTimestamp') or 0, dt.timezone.utc),
                            'league': ((e.get('tournament') or {}).get('name')), 'ft': ft})
            break
        time.sleep(1)
    return out, ' '.join(status)


def fotmob(day):
    out, status = [], []
    for url in ('https://www.fotmob.com/api/data/matches?date=%s&timezone=UTC' % day.strftime('%Y%m%d'),
                'https://www.fotmob.com/api/matches?date=%s&timezone=UTC' % day.strftime('%Y%m%d')):
        code, data = get(url, {'Referer': 'https://www.fotmob.com/'})
        status.append('%s:%s' % (url.split('/api/')[1].split('?')[0], code))
        if data and data.get('leagues'):
            for lg in data['leagues']:
                for m in lg.get('matches') or []:
                    s = m.get('status') or {}
                    ft = None
                    if s.get('finished') and not s.get('cancelled'):
                        sc = str(s.get('scoreStr') or '')
                        mm = re.match(r'\s*(\d+)\s*-\s*(\d+)', sc)
                        if mm:
                            ft = (int(mm.group(1)), int(mm.group(2)))
                        elif (m.get('home') or {}).get('score') is not None:
                            ft = (int(m['home']['score']), int(m['away']['score']))
                    start = utc(s.get('utcTime')) or utc(m.get('timeTS') and dt.datetime.fromtimestamp(m['timeTS'] / 1000, dt.timezone.utc).isoformat())
                    out.append({'home': (m.get('home') or {}).get('name'), 'away': (m.get('away') or {}).get('name'),
                                'start': start, 'league': lg.get('name'), 'ft': ft})
            break
        time.sleep(1)
    return out, ' '.join(status)


def find(game, events):
    k = utc(game['kickoff'])
    best, score = None, 0.0
    for e in events:
        if not e['start'] or abs((e['start'] - k).total_seconds()) > 3 * 3600:
            continue
        s = min(sim(game['home'], e['home']), sim(game['away'], e['away']))
        if s > score:
            best, score = e, s
    return best if score >= 0.72 else None


def main(path):
    now = dt.datetime.now(dt.timezone.utc)
    state = json.load(open(path))
    games = [g for g in state['games'].values() if g.get('status') == 'ok' and utc(g.get('kickoff'))
             and now - dt.timedelta(days=DAYS) <= utc(g['kickoff']) <= now - dt.timedelta(hours=3)]
    done = lambda g: g.get('goals') is not None or bool(g.get('ft'))
    days = sorted({utc(g['kickoff']).date() for g in games})
    sources = {'SofaScore': sofascore, 'FotMob': fotmob}
    lines = ['# Ensaio SofaScore / FotMob (%s UTC)' % now.strftime('%d/%m %H:%M'), '',
             'Jogos dos últimos %d dias: %d (%d por liquidar).' % (DAYS, len(games), sum(not done(g) for g in games)), '']
    for name, fn in sources.items():
        events, codes = [], []
        for d in days:
            ev, st = fn(d)
            events += ev
            codes.append('%s %s (%d)' % (d.strftime('%d/%m'), st, len(ev)))
            time.sleep(1.5)
        pend = [g for g in games if not done(g)]
        hit = [(g, e) for g in pend if (e := find(g, events)) and e['ft']]
        found_no_ft = sum(1 for g in pend if (e := find(g, events)) and not e['ft'])
        chk = [(g, e) for g in games if g.get('ft') and (e := find(g, events)) and e['ft']]
        agree = sum(1 for g, e in chk if list(e['ft']) == list(g['ft'])[:2])
        lines += ['## %s' % name, '', 'Respostas por dia: ' + '; '.join(codes), '',
                  '- Jogos recebidos: %d' % len(events),
                  '- **Pendentes liquidáveis: %d de %d (%.0f %%)**' % (len(hit), len(pend), 100 * len(hit) / max(1, len(pend))),
                  '- Pendentes encontrados mas sem resultado final: %d' % found_no_ft,
                  '- Concordância com jogos já liquidados: %d de %d' % (agree, len(chk)), '']
        by = collections.Counter(g['league'] for g, _ in hit)
        if by:
            lines += ['Ligas liquidáveis (top 20): ' + ', '.join('%s (%d)' % kv for kv in by.most_common(20)), '']
        miss = collections.Counter(g['league'] for g in pend if not find(g, events))
        if miss:
            lines += ['Ligas ainda sem resultado (top 12): ' + ', '.join('%s (%d)' % kv for kv in miss.most_common(12)), '']
        lines += ['Exemplos:', ''] + ['- %s – %s (%s) ↔ %s – %s: %d-%d' % (g['home'], g['away'], g['league'], e['home'], e['away'], *e['ft'])
                                      for g, e in hit[:12]] + ['']
        bad = [(g, e) for g, e in chk if list(e['ft']) != list(g['ft'])[:2]]
        if bad:
            lines += ['Discordâncias (até 8):', ''] + ['- %s – %s: guardado %s, fonte %s (%s – %s)' % (
                g['home'], g['away'], g['ft'], list(e['ft']), e['home'], e['away']) for g, e in bad[:8]] + ['']
    text = '\n'.join(lines)
    print(text)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as f:
            f.write(text + '\n')


if __name__ == '__main__':
    main(sys.argv[1])
