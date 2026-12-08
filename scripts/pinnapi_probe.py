"""Sonda única à pinnapi (Pinnacle pré-jogo): 2 pedidos, imprime só o formato e contagens, nunca a chave.

    PINNAPI_KEY=... python3 scripts/pinnapi_probe.py
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://pinnapi.com'


def get(path, key, **params):
    req = urllib.request.Request(BASE + path + '?' + urllib.parse.urlencode(params),
                                 headers={'x-portal-apikey': key, 'Accept': 'application/json', 'User-Agent': 'goal-roi-probe'})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8', 'replace')[:300]
        return e.code, {'_erro': body.replace(key, '***')}


def shape(x, depth=0):
    """Esqueleto do JSON: chaves e tipos, listas resumidas ao 1.º elemento."""
    if depth > 6:
        return '…'
    if isinstance(x, dict):
        items = list(x.items())
        out = {k: shape(v, depth + 1) for k, v in items[:12]}
        if len(items) > 12:
            out['…'] = '%d chaves' % len(items)
        return out
    if isinstance(x, list):
        return ['%d itens' % len(x)] + ([shape(x[0], depth + 1)] if x else [])
    return type(x).__name__ if not isinstance(x, (int, float)) or depth > 3 else x


def main():
    key = os.environ.get('PINNAPI_KEY', '').strip()
    if not key:
        print('PINNAPI_KEY em falta')
        return 1
    st, m = get('/kit/v1/markets', key, sport_id=1, event_type='prematch')
    print('== /kit/v1/markets prematch: HTTP', st)
    events = m.get('events') if isinstance(m, dict) else m if isinstance(m, list) else None
    if isinstance(events, list):
        with_tot = [e for e in events if ((e.get('periods') or {}).get('num_0') or {}).get('totals')]
        print('eventos:', len(events), '| com totais no jogo inteiro:', len(with_tot))
        starts = sorted(str(e.get('starts')) for e in events if e.get('starts'))
        print('início mais cedo / mais tarde:', starts[:1], starts[-1:])
        print('ligas (amostra):', sorted({str(e.get('league_name')) for e in events})[:15])
        if with_tot:
            e = with_tot[0]
            print('exemplo:', e.get('home'), '-', e.get('away'), e.get('starts'))
            print('totais:', json.dumps(e['periods']['num_0']['totals'], ensure_ascii=False)[:400])
    print('formato:', json.dumps(shape(m), ensure_ascii=False)[:1500])

    st, d = get('/api/drops', key, mode='prematch', sport_id=1, markets='total', periods='0', min_drop_pct=4, limit=50)
    print('== /api/drops prematch: HTTP', st)
    print('formato:', json.dumps(shape(d), ensure_ascii=False)[:1500])
    rows = d if isinstance(d, list) else next((v for v in (d or {}).values() if isinstance(v, list)), []) if isinstance(d, dict) else []
    for r in rows[:5]:
        print('queda:', json.dumps(r, ensure_ascii=False)[:300])
    return 0


if __name__ == '__main__':
    sys.exit(main())
