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
tr = get('https://data-api.polymarket.com/trades', {'market': cid, 'limit': 5, 'takerOnly': 'true',
                                                    'filterType': 'CASH', 'filterAmount': 50})
print('trades sample', short(tr[:2]))
tr_all = get('https://data-api.polymarket.com/trades', {'market': cid, 'limit': 500, 'offset': 0, 'takerOnly': 'true',
                                                        'filterType': 'CASH', 'filterAmount': 50})
print('trades >=50 first page', len(tr_all))
st = None
try:
    st = int(time.mktime(time.strptime(m.get('gameStartTime', '')[:19], '%Y-%m-%d %H:%M:%S')))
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
