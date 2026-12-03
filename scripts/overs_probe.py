"""Sonda: formato de eventos e odds BSD (consenso) e ratings clubelo. Não imprime a chave."""
import csv, io, json, os, datetime as dt, urllib.parse, urllib.request
T = os.environ.get('BSD_API_KEY', '').strip()
def bsd(path, **p):
    u = 'https://sports.bzzoiro.com/api/v2/' + path + '?' + urllib.parse.urlencode(p)
    r = urllib.request.Request(u, headers={'Authorization': 'Token ' + T, 'Accept': 'application/json', 'User-Agent': 'goal-roi/1.0'})
    try:
        with urllib.request.urlopen(r, timeout=30) as f: return json.load(f)
    except Exception as e: print('ERR', path, p, type(e).__name__, getattr(e, 'code', '')); return None
today = dt.date.today()
ev = bsd('events/', date_from=today.isoformat(), date_to=(today + dt.timedelta(days=1)).isoformat(), league_id=1, limit=5)
print('events keys', list(ev)[:6] if isinstance(ev, dict) else type(ev))
rs = (ev or {}).get('results', [])
print('n', (ev or {}).get('count'), 'sample', json.dumps(rs[:1], ensure_ascii=False)[:1500])
ev2 = bsd('events/', date_from=today.isoformat(), date_to=(today + dt.timedelta(days=2)).isoformat(), limit=200)
print('all leagues count', (ev2 or {}).get('count'), 'league ids', sorted({e.get('league_id') for e in (ev2 or {}).get('results', [])})[:60])
if rs:
    o = bsd('odds/', event_id=rs[0]['id'], market='over_under_25', bookmaker_slug='consensus')
    print('odds by event', json.dumps(o, ensure_ascii=False)[:1500])
o2 = bsd('odds/', league_id=1, market='over_under_25', bookmaker_slug='consensus', limit=5)
print('odds by league', json.dumps(o2, ensure_ascii=False)[:1200])
try:
    with urllib.request.urlopen(urllib.request.Request('http://api.clubelo.com/' + today.isoformat(), headers={'User-Agent': 'goal-roi/1.0'}), timeout=30) as f:
        txt = f.read().decode()
    rows = list(csv.DictReader(io.StringIO(txt)))
    print('clubelo rows', len(rows), rows[:3], sorted({r['Country'] for r in rows})[:60])
    print([r['Club'] for r in rows if r['Country'] in ('ENG', 'POR')][:60])
except Exception as e:
    print('clubelo ERR', e)
