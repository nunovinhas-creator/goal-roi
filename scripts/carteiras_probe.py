"""Sonda das APIs públicas da Polymarket para o estudo das carteiras (só leitura)."""
import json
import time
import urllib.parse
import urllib.request

H = {'User-Agent': 'goal-roi-carteiras/0.1', 'Accept': 'application/json'}


def get(url, params=None):
    if params:
        url += '?' + urllib.parse.urlencode(params)
    t = time.time()
    with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
        body = json.load(r)
    print(f'GET {url} -> {time.time() - t:.2f}s')
    return body


def short(x, n=1500):
    s = json.dumps(x, ensure_ascii=False)
    return s[:n]


ev = get('https://gamma-api.polymarket.com/events', {
    'tag_slug': 'soccer', 'closed': 'true', 'limit': 5,
    'start_date_min': '2026-10-20T00:00:00Z', 'start_date_max': '2026-10-21T00:00:00Z'})
print('n events', len(ev))
e = ev[0]
print('event keys', sorted(e.keys()))
print('event', {k: e.get(k) for k in ('id', 'title', 'startTime', 'startDate', 'endDate', 'volume', 'tags')})
ms = e.get('markets', [])
print('n markets', len(ms))
for m in ms[:8]:
    print({k: m.get(k) for k in ('question', 'sportsMarketType', 'conditionId', 'outcomes', 'outcomePrices',
                                  'clobTokenIds', 'gameStartTime', 'closed', 'volume', 'line')})
m = next((m for m in ms if m.get('sportsMarketType') == 'moneyline'), ms[0])
cid = m['conditionId']
tok = json.loads(m['clobTokenIds'])[0]
conds = ','.join(x['conditionId'] for x in ms)
tr = get('https://data-api.polymarket.com/v2/trades', {'condition': conds, 'limit': 1000,
                                                       'filter_type': 'CASH', 'filter_amount': 50})
print('trades page', len(tr['data']), tr['pagination'])
print('trades sample', short([{k: r.get(k) for k in ('proxy_wallet', 'side', 'price', 'size', 'timestamp', 'outcome_index', 'outcome', 'condition_id')} for r in tr['data'][:3]]))
print('ts range', min(r['timestamp'] for r in tr['data']), max(r['timestamp'] for r in tr['data']))
tot = len(tr['data']); cur = tr['pagination'].get('next_cursor'); pages = 1
while cur and pages < 30:
    tr = get('https://data-api.polymarket.com/v2/trades', {'condition': conds, 'cursor': cur,
                                                           'filter_type': 'CASH', 'filter_amount': 50})
    tot += len(tr['data']); cur = tr['pagination'].get('next_cursor'); pages += 1
print('total trades >=50 for event', tot, 'pages', pages)
st = None
try:
    st = int(time.mktime(time.strptime(m.get('gameStartTime', '')[:19], '%Y-%m-%d %H:%M:%S')) - time.timezone)
except Exception as exc:
    print('gst parse', exc, m.get('gameStartTime'))
if st:
    ph = get('https://clob.polymarket.com/prices-history', {'market': tok, 'startTs': st - 3 * 86400, 'endTs': st,
                                                            'fidelity': 1})
    h = ph.get('history', [])
    print('history pts', len(h), h[:2], h[-2:])
# total count of soccer events in a window
n = 0
for off in range(0, 3000, 500):
    page = get('https://gamma-api.polymarket.com/events', {
        'tag_slug': 'soccer', 'closed': 'true', 'limit': 500, 'offset': off,
        'start_date_min': '2026-08-01T00:00:00Z', 'start_date_max': '2026-08-08T00:00:00Z'})
    n += len(page)
    if len(page) < 500:
        break
print('events week 1 aug', n)

tot_ev = get('https://gamma-api.polymarket.com/events', {'tag_slug': 'soccer', 'closed': 'true', 'limit': 3,
    'start_date_min': '2026-08-01T00:00:00Z'})
print('startDate semantics check', [(x['title'], x.get('startDate'), x.get('startTime')) for x in tot_ev])
types = {}
for x in page[:200]:
    for mm in x.get('markets', []):
        types[mm.get('sportsMarketType')] = types.get(mm.get('sportsMarketType'), 0) + 1
print('market types', types)
vols = sorted(float(x.get('volume') or 0) for x in page)
print('vol quantiles', [round(vols[int(q*(len(vols)-1))]) for q in (0, .25, .5, .75, .9, 1)] if vols else None)
