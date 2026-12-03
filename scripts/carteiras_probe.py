"""Sonda Gamma: paginação e filtros por data de fim (só leitura)."""
import json, time, urllib.parse, urllib.request, urllib.error
H = {'User-Agent': 'goal-roi-carteiras/0.1', 'Accept': 'application/json', 'Accept-Encoding': 'gzip'}
import gzip
def get(url, params):
    u = url + '?' + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=30) as r:
            raw = r.read(); b = json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)
        print('OK', u, '->', len(b) if isinstance(b, list) else list(b)[:5]); return b
    except urllib.error.HTTPError as e:
        print('ERR', e.code, u, e.read()[:300]); return None
G = 'https://gamma-api.polymarket.com/events'
base = {'tag_slug': 'soccer', 'closed': 'true', 'end_date_min': '2026-10-25T00:00:00Z', 'end_date_max': '2026-10-26T00:00:00Z'}
for lim, off in [(500, 0), (500, 500)]:
    b = get(G, dict(base, limit=lim, offset=off))
    if b: print('endDate range', min(x.get('endDate','') for x in b), max(x.get('endDate','') for x in b), 'startTime range', min(str(x.get('startTime')) for x in b), max(str(x.get('startTime')) for x in b))
b = get(G, dict(base, limit=500))
if b:
    b = [x for x in b if str(x.get('startTime',''))[:10] == '2026-10-25']
if b:
    print('day events', len(b), [ (x['title'], x.get('startTime'), x.get('endDate'), round(float(x.get('volume') or 0))) for x in b[:5]])
    types = {}
    for x in b:
        for m in x.get('markets', []):
            types[m.get('sportsMarketType')] = types.get(m.get('sportsMarketType'), 0) + 1
    print('types', types)
    tm = [m for x in b for m in x.get('markets', []) if m.get('sportsMarketType') == 'totals'][:3]
    print('totals sample', [{k: m.get(k) for k in ('question', 'line', 'outcomes', 'outcomePrices', 'gameStartTime')} for m in tm])
    vols = sorted(float(x.get('volume') or 0) for x in b)
    print('vol q', [round(vols[int(q * (len(vols) - 1))]) for q in (0, .25, .5, .75, .9, 1)])
k = get('https://gamma-api.polymarket.com/events/keyset', dict(base, limit=100))
if k: print('keyset keys', list(k)[:6] if isinstance(k, dict) else 'list', str(k)[:300])
# trades completeness check: no amount filter, paginate
ev = max(b, key=lambda x: float(x.get('volume') or 0)) if b else None
if ev:
    conds = ','.join(m['conditionId'] for m in ev['markets'][:20])
    for amt in (50, 0):
        n = 0; cur = None; pages = 0; ts = []
        while pages < 40:
            p = {'condition': conds, 'filter_type': 'CASH', 'filter_amount': amt}
            if cur: p['cursor'] = cur
            else: p['limit'] = 1000
            r = get('https://data-api.polymarket.com/v2/trades', p)
            if not r: break
            n += len(r['data']); ts += [x['timestamp'] for x in r['data']]; pages += 1
            cur = r['pagination'].get('next_cursor')
            if not cur: break
        print('amt', amt, 'trades', n, 'pages', pages, 'ts', min(ts) if ts else None, max(ts) if ts else None, 'vol', ev.get('volume'), 'start', ev.get('startTime'))
