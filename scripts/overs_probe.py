"""Sonda clubelo (vários URLs, timeout longo)."""
import urllib.request, datetime as dt, time
d = dt.date.today().isoformat()
for u in ['http://api.clubelo.com/' + d, 'https://api.clubelo.com/' + d, 'http://api.clubelo.com/Fixtures', 'http://clubelo.com/API']:
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 goal-roi'}), timeout=90) as f:
            b = f.read(); print('OK', u, len(b), round(time.time() - t, 1), b[:200])
    except Exception as e:
        print('ERR', u, type(e).__name__, e, round(time.time() - t, 1))
