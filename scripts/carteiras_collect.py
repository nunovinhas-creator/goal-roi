"""Estudo das carteiras afiadas na Polymarket (futebol) — recolha.

Só leitura de APIs públicas (Gamma, Data API v2, CLOB prices-history). Grava um ficheiro
jsonl.gz por dia de jogo em --cache. Protocolo: protocol/carteiras-2026-12-03.md.
"""
import argparse
import bisect
import datetime as dt
import gzip
import json
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

H = {'User-Agent': 'goal-roi-carteiras/0.1', 'Accept': 'application/json', 'Accept-Encoding': 'gzip'}
GAMMA = 'https://gamma-api.polymarket.com/events'
TRADES = 'https://data-api.polymarket.com/v2/trades'
HIST = 'https://clob.polymarket.com/prices-history'
TYPES = ('moneyline', 'totals')
MIN_EVENT_VOL = 5000
MIN_TRADE = 50
LOOKBACK = 14 * 86400
STATS = {'req': 0, 'err': 0}


def get(url, params, tries=5):
    u = url + '?' + urllib.parse.urlencode(params)
    for k in range(tries):
        try:
            STATS['req'] += 1
            with urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=40) as r:
                raw = r.read()
            return json.loads(gzip.decompress(raw) if raw[:2] == b'\x1f\x8b' else raw)
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504) and k < tries - 1:
                time.sleep(2 ** k + random.random()); continue
            STATS['err'] += 1
            print('HTTP', e.code, u[:200], file=sys.stderr)
            return None
        except Exception as e:  # rede
            if k < tries - 1:
                time.sleep(2 ** k + random.random()); continue
            STATS['err'] += 1
            print('ERR', e, u[:200], file=sys.stderr)
            return None


def ts(s):
    s = str(s).replace(' ', 'T').replace('+00:00', 'Z').replace('+00', 'Z')
    if not s.endswith('Z'):
        s += 'Z'
    return int(dt.datetime.strptime(s[:19], '%Y-%m-%dT%H:%M:%S').replace(tzinfo=dt.timezone.utc).timestamp())


def events_for_day(day):
    a = f'{day}T00:00:00Z'
    b = (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat() + 'T00:00:00Z'
    out, off = {}, 0
    while off < 5000:
        page = get(GAMMA, {'tag_slug': 'soccer', 'closed': 'true', 'end_date_min': a, 'end_date_max': b,
                           'limit': 100, 'offset': off})
        if not page:
            break
        for e in page:
            out[str(e['id'])] = e
        if len(page) < 100:
            break
        off += 100
    return list(out.values())


def resolved(m):
    try:
        p = [float(x) for x in json.loads(m['outcomePrices'])]
    except Exception:
        return None
    if p == [1.0, 0.0]:
        return 1
    if p == [0.0, 1.0]:
        return 0
    return None


def mid_at(hist_t, hist_p, x, maxgap=1800):
    i = bisect.bisect_right(hist_t, x) - 1
    if i < 0 or x - hist_t[i] > maxgap:
        return None
    return hist_p[i]


def process_event(e):
    try:
        start = ts(e.get('startTime'))
    except Exception:
        return []
    if float(e.get('volume') or 0) < MIN_EVENT_VOL:
        return []
    mk = {}
    for m in e.get('markets', []) or []:
        if m.get('sportsMarketType') not in TYPES or not m.get('conditionId'):
            continue
        r = resolved(m)
        if r is None:
            continue
        try:
            tok0 = json.loads(m['clobTokenIds'])[0]
        except Exception:
            continue
        mk[m['conditionId']] = {'type': m['sportsMarketType'], 'line': m.get('line'), 'res0': r, 'tok0': tok0,
                                'q': m.get('question')}
    if not mk:
        return []
    trades = []
    conds = list(mk)
    for i in range(0, len(conds), 20):
        cur, pages = None, 0
        while pages < 50:
            p = {'condition': ','.join(conds[i:i + 20]), 'filter_type': 'CASH', 'filter_amount': MIN_TRADE}
            if cur:
                p['cursor'] = cur
            else:
                p['limit'] = 1000
            r = get(TRADES, p)
            if not r:
                break
            trades += r.get('data', [])
            pages += 1
            cur = (r.get('pagination') or {}).get('next_cursor')
            if not cur:
                break
    trades = [t for t in trades if start - LOOKBACK <= int(t['timestamp']) < start and t.get('condition_id') in mk
              and t.get('outcome_index') in (0, 1)]
    if not trades:
        return []
    rows = []
    by_cond = {}
    for t in trades:
        by_cond.setdefault(t['condition_id'], []).append(t)
    for cid, ts_list in by_cond.items():
        m = mk[cid]
        t0 = min(int(t['timestamp']) for t in ts_list) - 1800
        h = get(HIST, {'market': m['tok0'], 'startTs': t0, 'endTs': start, 'fidelity': 1})
        hist = sorted((int(x['t']), float(x['p'])) for x in (h or {}).get('history', []))
        if not hist:
            continue
        ht = [x[0] for x in hist]
        hp = [x[1] for x in hist]
        close = mid_at(ht, hp, start)
        if close is None:
            continue
        for t in ts_list:
            x = int(t['timestamp'])
            idx = t['outcome_index']
            price = float(t['price'])
            p0 = price if idx == 0 else 1 - price
            d = 1 if (t['side'] == 'BUY') == (idx == 0) else -1
            row = {'w': t['proxy_wallet'], 'ev': str(e['id']), 'c': cid, 'mt': m['type'], 'ln': m['line'],
                   'st': start, 't': x, 'd': d, 'p': round(p0, 4), 'usd': round(price * float(t['size']), 2),
                   'cl': close, 'r0': m['res0'], 'm0': mid_at(ht, hp, x)}
            for L in (2, 10):
                row[f'm{L}'] = mid_at(ht, hp, x + 60 * L) if x + 60 * L < start else None
            rows.append(row)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', required=True)
    ap.add_argument('--start', default='2026-08-01')
    ap.add_argument('--end', default=None, help='último dia (inclusive); por omissão ontem')
    ap.add_argument('--refresh-days', type=int, default=3)
    ap.add_argument('--workers', type=int, default=8)
    ap.add_argument('--max-days', type=int, default=400)
    a = ap.parse_args()
    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    end = dt.date.fromisoformat(a.end) if a.end else dt.date.today() - dt.timedelta(days=1)
    day = dt.date.fromisoformat(a.start)
    done = 0
    t_all = time.time()
    while day <= end and done < a.max_days:
        f = cache / f'{day}.jsonl.gz'
        if f.exists() and (end - day).days >= a.refresh_days:
            day += dt.timedelta(days=1)
            continue
        t0 = time.time()
        evs = events_for_day(day.isoformat())
        with ThreadPoolExecutor(a.workers) as ex:
            rows = [r for rs in ex.map(process_event, evs) for r in rs]
        tmp = f.with_suffix('.tmp')
        with gzip.open(tmp, 'wt') as fh:
            for r in rows:
                fh.write(json.dumps(r, separators=(',', ':')) + '\n')
        tmp.replace(f)
        print(f'{day} eventos={len(evs)} trades={len(rows)} {time.time() - t0:.0f}s pedidos={STATS["req"]} erros={STATS["err"]}',
              flush=True)
        done += 1
        day += dt.timedelta(days=1)
    print(f'fim: {done} dias em {time.time() - t_all:.0f}s, pedidos={STATS["req"]}, erros={STATS["err"]}')


if __name__ == '__main__':
    main()
