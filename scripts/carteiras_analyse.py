"""Estudo das carteiras afiadas na Polymarket — análise pré-registada.

Lê os jsonl.gz da recolha e escreve um JSON para o painel. Protocolo: protocol/carteiras-2026-12-03.md.
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

FORM = ('2026-08-01', '2026-10-16')
EVAL = ('2026-10-16', '2026-12-03')
MIN_MK, MIN_TR, TOPK, TMIN = 15, 30, 50, 2.0
rng = np.random.default_rng(20261203)


def load(cache):
    rows = []
    for f in sorted(Path(cache).glob('*.jsonl.gz')):
        with gzip.open(f, 'rt') as fh:
            rows += [json.loads(x) for x in fh]
    d = pd.DataFrame(rows)
    d['day'] = pd.to_datetime(d.st, unit='s', utc=True).dt.strftime('%Y-%m-%d')
    d['clv'] = d.d * (d.cl - d.p)
    d['hs'] = (d.p - d.m0).abs()
    for L in (2, 10):
        d[f'f{L}'] = d.d * (d.cl - d[f'm{L}'])
        d[f'f{L}n'] = d[f'f{L}'] - d.hs
    return d


def boot(df, col, n=1000):
    """Média de `col` sobre pares (carteira, mercado), IC 95 % por bootstrap agrupado por jogo."""
    x = df.dropna(subset=[col])
    if x.empty:
        return None
    wm = x.groupby(['w', 'c', 'ev'], as_index=False)[col].mean()
    g = wm.groupby('ev')[col].agg(['sum', 'size'])
    s, k = g['sum'].values, g['size'].values
    idx = rng.integers(0, len(g), (n, len(g)))
    r = s[idx].sum(1) / k[idx].sum(1)
    lo, hi = np.percentile(r, [2.5, 97.5])
    return {'media_pp': round(100 * s.sum() / k.sum(), 3), 'ic95_pp': [round(100 * lo, 3), round(100 * hi, 3)],
            'pares': int(k.sum()), 'jogos': int(len(g)), 'trades': int(len(x))}


def wallet_stats(df):
    wm = df.groupby(['w', 'c'], as_index=False).agg(clv=('clv', 'mean'), n=('clv', 'size'))
    g = wm.groupby('w').agg(mk=('clv', 'size'), tr=('n', 'sum'), mean=('clv', 'mean'), sd=('clv', 'std'))
    g['t'] = g['mean'] / (g['sd'] / np.sqrt(g['mk']))
    return g


def roi_follow(df, L=10):
    x = df.dropna(subset=[f'm{L}']).copy()
    if x.empty:
        return None
    m = x[f'm{L}']
    q = np.where(x.d > 0, m, 1 - m) + x.hs
    x = x[(q > 0.02) & (q < 0.98)]
    q = q[(q > 0.02) & (q < 0.98)]
    win = np.where(x.d > 0, x.r0 == 1, x.r0 == 0)
    x['roi'] = np.where(win, 1 / q - 1, -1.0)
    return boot(x.assign(_r=x['roi']), '_r')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--protocol', default='protocol/carteiras-2026-12-03.md')
    a = ap.parse_args()
    d = load(a.cache)
    form = d[(d.day >= FORM[0]) & (d.day < FORM[1])]
    ev = d[(d.day >= EVAL[0]) & (d.day < EVAL[1])]
    ws = wallet_stats(form)
    elig = ws[(ws.mk >= MIN_MK) & (ws.tr >= MIN_TR)]
    sel = elig[elig.t > TMIN].sort_values('t', ascending=False).head(TOPK)
    S = set(sel.index)
    ev_sel, ev_rest = ev[ev.w.isin(S)], ev[~ev.w.isin(S)]

    res = {
        'gerado_em': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'protocolo_sha256': hashlib.sha256(Path(a.protocol).read_bytes()).hexdigest(),
        'janelas': {'formacao': FORM, 'avaliacao': EVAL},
        'dados': {'trades': int(len(d)), 'jogos': int(d.ev.nunique()), 'mercados': int(d.c.nunique()),
                  'carteiras': int(d.w.nunique()), 'primeiro_dia': str(d.day.min()), 'ultimo_dia': str(d.day.max()),
                  'trades_formacao': int(len(form)), 'trades_avaliacao': int(len(ev))},
        'formacao': {'elegiveis': int(len(elig)), 'escolhidas': int(len(sel)),
                     'clv_escolhidas': boot(form[form.w.isin(S)], 'clv'),
                     'clv_todas': boot(form, 'clv')},
        'avaliacao': {
            'clv_escolhidas': boot(ev_sel, 'clv'),
            'clv_restantes': boot(ev_rest, 'clv'),
            'seguidor_2min_bruto': boot(ev_sel, 'f2'),
            'seguidor_2min_liquido': boot(ev_sel, 'f2n'),
            'seguidor_10min_bruto': boot(ev_sel, 'f10'),
            'seguidor_10min_liquido': boot(ev_sel, 'f10n'),
            'roi_seguidor_10min_info': roi_follow(ev_sel, 10),
            'meio_spread_medio_pp': round(100 * float(ev_sel.hs.mean()), 3) if len(ev_sel) else None,
        },
    }
    # Linha de base: 200 sorteios de 50 carteiras elegíveis
    base = []
    pool = elig.index.to_numpy()
    if len(pool) >= TOPK:
        for _ in range(200):
            pick = set(rng.choice(pool, TOPK, replace=False))
            x = ev[ev.w.isin(pick)]
            if len(x):
                wm = x.groupby(['w', 'c'])['clv'].mean()
                base.append(float(wm.mean()))
    if base and res['avaliacao']['clv_escolhidas']:
        v = res['avaliacao']['clv_escolhidas']['media_pp'] / 100
        res['avaliacao']['sorteios'] = {'n': len(base), 'media_pp': round(100 * float(np.mean(base)), 3),
                                        'percentil_escolhidas': round(100 * float(np.mean(np.array(base) < v)), 1)}
    f10 = res['avaliacao']['seguidor_10min_liquido']
    cs, cr = res['avaliacao']['clv_escolhidas'], res['avaliacao']['clv_restantes']
    c1 = bool(f10 and f10['media_pp'] > 0 and f10['ic95_pp'][0] > 0)
    c2 = bool(cs and cr and cs['media_pp'] > cr['media_pp'])
    res['decisao'] = {'criterio1_seguidor_10min_liquido_ic_acima_de_zero': c1,
                      'criterio2_escolhidas_melhor_que_restantes': c2,
                      'passa': c1 and c2}
    # Tabela das carteiras escolhidas
    evs = wallet_stats(ev) if len(ev) else pd.DataFrame()
    tab = []
    for w, r in sel.iterrows():
        e = evs.loc[w] if len(evs) and w in evs.index else None
        tab.append({'carteira': w[:6] + '…' + w[-4:], 'url': f'https://polymarket.com/profile/{w}',
                    'form_mercados': int(r.mk), 'form_clv_pp': round(100 * r['mean'], 2), 'form_t': round(float(r.t), 2),
                    'aval_mercados': int(e.mk) if e is not None else 0,
                    'aval_clv_pp': round(100 * e['mean'], 2) if e is not None else None})
    res['carteiras'] = tab
    # Por tipo de mercado (avaliação, escolhidas)
    res['por_tipo'] = {k: boot(ev_sel[ev_sel.mt == k], 'clv') for k in ('moneyline', 'totals')}
    # Série semanal do CLV das escolhidas e do seguidor
    wk = []
    if len(ev_sel):
        e2 = ev_sel.assign(sem=pd.to_datetime(ev_sel.day).dt.to_period('W-SUN').astype(str))
        for s, x in e2.groupby('sem'):
            wk.append({'semana': s.split('/')[0], 'clv_pp': round(100 * x.groupby(['w', 'c']).clv.mean().mean(), 3),
                       'seguidor10_liq_pp': round(100 * x.dropna(subset=['f10n']).groupby(['w', 'c']).f10n.mean().mean(), 3)
                       if x.f10n.notna().any() else None, 'trades': int(len(x))})
    res['semanas'] = wk
    Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps({k: res[k] for k in ('dados', 'formacao', 'avaliacao', 'decisao')}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
