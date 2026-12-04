"""Medição diária das carteiras afiadas — walk-forward por variante.

Protocolo: protocol/carteiras-diario-2026-12-03.md. Lê os jsonl.gz da recolha
(scripts/carteiras_collect.py) e, opcionalmente, os jogos ainda por começar.
"""
import argparse
import datetime as dt
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from carteiras_analyse import load  # noqa: E402
import carteiras_collect as cc  # noqa: E402

RETRO_START = '2026-10-16'
PROSP_START = '2026-12-04'
DEADLINE = '2027-03-31'
FORM_DAYS = 75
MIN_MK, MIN_TR, TOPK, TMIN = 15, 30, 50, 2.0
N_VAR = 6
Q = 100 * 0.05 / N_VAR / 2  # 0,4167 -> IC 99,17 %
VARIANTS = {
    'V0': 'Base: qualquer entrada',
    'V1': 'Consenso: 3+ carteiras na mesma direção em 60 min',
    'V2': 'Grande: entrada ≥ 1 000 USDC',
    'V3': 'Preço parado: não andou > 0,5 pp a favor em 10 min',
    'V4': 'Antecedência: ≥ 6 h antes do início',
    'V5': 'Totais: só mercados de golos',
}
# Cortes exploratórios (descritivos, pedidos a 04/12): não entram nas decisões nem na correção de N_VAR.
# Ver protocol/carteiras-cortes-2026-12-04.md. Nos mercados de golos, o resultado 0 da Polymarket é "Over".
CUTS = {
    'C1': 'Ao entrar a 1.ª carteira escolhida (mercado + direção)',
    'C2': 'Ao entrar a 2.ª carteira escolhida diferente',
    'C3': 'Ao entrar a 3.ª carteira escolhida diferente (sem limite de tempo)',
    'O1': 'Golos: Over, 1.ª carteira',
    'U1': 'Golos: Under, 1.ª carteira',
    'O2': 'Golos: Over, 2.ª carteira',
    'U2': 'Golos: Under, 2.ª carteira',
    'M1': '1X2 (moneyline), 1.ª carteira',
    'M2': '1X2 (moneyline), 2.ª carteira',
}
rng = np.random.default_rng(20261204)


def select(form):
    wm = form.groupby(['w', 'c'], as_index=False).agg(clv=('clv', 'mean'), n=('clv', 'size'))
    g = wm.groupby('w').agg(mk=('clv', 'size'), tr=('n', 'sum'), mean=('clv', 'mean'), sd=('clv', 'std'))
    g['t'] = g['mean'] / (g['sd'] / np.sqrt(g['mk']))
    g = g[(g.mk >= MIN_MK) & (g.tr >= MIN_TR) & (g.t > TMIN)]
    return g.sort_values('t', ascending=False).head(TOPK)


def first_per_md(x):
    """Primeira entrada por (mercado, direção)."""
    return x.sort_values('t').groupby(['c', 'd'], as_index=False).head(1)


def consensus(x):
    """3.ª carteira distinta na mesma direção do mesmo mercado em 60 min."""
    out = []
    for (c, d), g in x.sort_values('t').groupby(['c', 'd']):
        ts, ws = g.t.to_numpy(), g.w.to_numpy()
        for i in range(len(g)):
            seen = {ws[j] for j in range(i + 1) if ts[i] - ts[j] <= 3600}
            if len(seen) >= 3:
                out.append(g.iloc[i]); break
    return pd.DataFrame(out) if out else x.iloc[0:0]


def kth_wallet(x, k):
    """Entrada da k-ésima carteira distinta por (mercado, direção) — o momento em que um seguidor a veria."""
    u = x.sort_values('t').drop_duplicates(['c', 'd', 'w'])
    return u.groupby(['c', 'd'], as_index=False).nth(k - 1)


def score(sig):
    for k, s in sig.items():
        s = s[s.m10.notna() & s.m0.notna()].copy()
        s['res'] = s.d * (s.cl - s.m10) - (s.p - s.m0).abs()
        s['res_bruto'] = s.d * (s.cl - s.m10)
        q = np.where(s.d > 0, s.m10, 1 - s.m10) + (s.p - s.m0).abs()
        ok = (q > 0.02) & (q < 0.98)
        win = np.where(s.d > 0, s.r0 == 1, s.r0 == 0)
        s['roi'] = np.where(ok, np.where(win, 1 / np.clip(q, 0.02, 1) - 1, -1.0), np.nan)
        s['acerto'] = np.where(ok, win.astype(float), np.nan)
        s['var'] = k
        sig[k] = s
    return pd.concat(sig.values(), ignore_index=True)


def cuts(day_trades):
    x = day_trades
    tot, ml = x[x.mt == 'totals'], x[x.mt == 'moneyline']
    return score({
        'C1': kth_wallet(x, 1), 'C2': kth_wallet(x, 2), 'C3': kth_wallet(x, 3),
        'O1': kth_wallet(tot[tot.d > 0], 1), 'U1': kth_wallet(tot[tot.d < 0], 1),
        'O2': kth_wallet(tot[tot.d > 0], 2), 'U2': kth_wallet(tot[tot.d < 0], 2),
        'M1': kth_wallet(ml, 1), 'M2': kth_wallet(ml, 2),
    })


def signals(day_trades):
    x = day_trades
    sig = {
        'V0': first_per_md(x),
        'V1': consensus(x),
        'V2': first_per_md(x[x.usd >= 1000]),
        'V3': first_per_md(x[(x.d * (x.m10 - x.m0)) <= 0.005]),
        'V4': first_per_md(x[(x.st - x.t) >= 6 * 3600]),
        'V5': first_per_md(x[x.mt == 'totals']),
    }
    return score(sig)


def stats(s, col='res', lo_q=Q):
    s = s.dropna(subset=[col])
    if s.empty:
        return {'sinais': 0, 'jogos': 0}
    g = s.groupby('ev')[col].agg(['sum', 'size'])
    sm, k = g['sum'].to_numpy(), g['size'].to_numpy()
    out = {'sinais': int(k.sum()), 'jogos': int(len(g)), 'media_pp': round(100 * sm.sum() / k.sum(), 3)}
    if len(g) >= 10:
        idx = rng.integers(0, len(g), (1000, len(g)))
        r = sm[idx].sum(1) / k[idx].sum(1)
        out['ic_pp'] = [round(100 * float(np.percentile(r, lo_q)), 3), round(100 * float(np.percentile(r, 100 - lo_q)), 3)]
    return out


def status(st):
    n, m = st.get('jogos', 0), st.get('media_pp')
    if n >= 300 and st.get('ic_pp') and st['ic_pp'][0] > 0:
        return 'passa'
    if n >= 300 or (n >= 100 and m is not None and m < -0.5):
        return 'rejeitada'
    if dt.date.today().isoformat() > DEADLINE:
        return 'rejeitada'
    return 'a acumular'


def upcoming(selected, hours=36):
    """Jogos por começar com entradas de carteiras escolhidas nas últimas 36 h (só observação)."""
    now = int(time.time())
    a = dt.datetime.fromtimestamp(now, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    b = dt.datetime.fromtimestamp(now + hours * 3600, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    evs, off = {}, 0
    while off < 3000:
        page = cc.get(cc.GAMMA, {'tag_slug': 'soccer', 'closed': 'false', 'end_date_min': a, 'end_date_max': b,
                                 'limit': 100, 'offset': off})
        if not page:
            break
        for e in page:
            evs[str(e['id'])] = e
        if len(page) < 100:
            break
        off += 100
    rows = []
    sel = set(selected)
    for e in evs.values():
        try:
            start = cc.ts(e.get('startTime'))
        except Exception:
            continue
        if start <= now or float(e.get('volume') or 0) < cc.MIN_EVENT_VOL:
            continue
        mk = {m['conditionId']: m for m in (e.get('markets') or [])
              if m.get('sportsMarketType') in cc.TYPES and m.get('conditionId')}
        if not mk:
            continue
        conds = list(mk)
        trades = []
        for i in range(0, len(conds), 20):
            r = cc.get(cc.TRADES, {'condition': ','.join(conds[i:i + 20]), 'limit': 1000, 'filter_type': 'CASH',
                                   'filter_amount': cc.MIN_TRADE})
            trades += (r or {}).get('data', [])
        for t in trades:
            if t.get('proxy_wallet') not in sel or t.get('condition_id') not in mk or t.get('outcome_index') not in (0, 1):
                continue
            if int(t['timestamp']) < now - hours * 3600:
                continue
            m = mk[t['condition_id']]
            try:
                outs = json.loads(m.get('outcomes') or '[]')
            except Exception:
                outs = []
            idx = t['outcome_index']
            d = 1 if (t['side'] == 'BUY') == (idx == 0) else -1
            side_name = (outs[0] if d > 0 else outs[1]) if len(outs) == 2 else ('resultado 0' if d > 0 else 'resultado 1')
            p0 = float(t['price']) if idx == 0 else 1 - float(t['price'])
            rows.append({'jogo': e.get('title'), 'inicio': dt.datetime.fromtimestamp(start, dt.timezone.utc).strftime('%Y-%m-%dT%H:%MZ'),
                         'mercado': m.get('question'), 'tipo': m.get('sportsMarketType'), 'lado': side_name,
                         'preco': round(p0 if d > 0 else 1 - p0, 3), 'usd': round(float(t['price']) * float(t['size'])),
                         'w': t['proxy_wallet'], 't': int(t['timestamp'])})
    if not rows:
        return []
    df = pd.DataFrame(rows)
    agg = df.groupby(['jogo', 'inicio', 'mercado', 'tipo', 'lado'], as_index=False).agg(
        carteiras=('w', 'nunique'), usd=('usd', 'sum'), preco_medio=('preco', 'mean'), ultima=('t', 'max'))
    agg['preco_medio'] = agg.preco_medio.round(3)
    agg['ultima'] = pd.to_datetime(agg.ultima, unit='s', utc=True).dt.strftime('%Y-%m-%dT%H:%MZ')
    agg = agg.sort_values(['carteiras', 'usd'], ascending=False).head(60)
    return agg.to_dict('records')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--cache', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--protocol', default='protocol/carteiras-diario-2026-12-03.md')
    ap.add_argument('--no-upcoming', action='store_true')
    a = ap.parse_args()
    d = load(a.cache)
    days = sorted(x for x in d.day.unique() if x >= RETRO_START)
    allsig, allcut, daily_sel = [], [], {}
    for D in days:
        lo = (dt.date.fromisoformat(D) - dt.timedelta(days=FORM_DAYS)).isoformat()
        form = d[(d.day >= lo) & (d.day < D)]
        sel = select(form)
        daily_sel[D] = len(sel)
        x = d[(d.day == D) & d.w.isin(set(sel.index))]
        if len(x):
            s = signals(x)
            s['dia'] = D
            allsig.append(s)
            c = cuts(x)
            c['dia'] = D
            allcut.append(c)
    S = pd.concat(allsig, ignore_index=True) if allsig else pd.DataFrame(columns=['var', 'dia', 'ev', 'res'])
    out = {'gerado_em': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
           'protocolo_sha256': hashlib.sha256(Path(a.protocol).read_bytes()).hexdigest(),
           'inicio_prospetivo': PROSP_START, 'prazo': DEADLINE, 'ultimo_dia_com_dados': days[-1] if days else None,
           'variantes': []}
    for k, desc in VARIANTS.items():
        sk = S[S['var'] == k]
        retro = sk[(sk.dia < PROSP_START)]
        pro = sk[(sk.dia >= PROSP_START)]
        sp = stats(pro)
        serie = []
        for D, g in sk.groupby('dia'):
            serie.append({'dia': D, 'sinais': int(len(g)), 'media_pp': round(100 * float(g.res.mean()), 3)})
        out['variantes'].append({
            'id': k, 'descricao': desc,
            'prospetivo': sp, 'estado': status(sp),
            'prospetivo_bruto': stats(pro, 'res_bruto'),
            'prospetivo_roi_info': stats(pro, 'roi'),
            'historico_exploratorio': stats(retro), 'historico_bruto': stats(retro, 'res_bruto'),
            'historico_roi_info': stats(retro, 'roi'),
            'serie': serie[-120:],
        })
    C = pd.concat(allcut, ignore_index=True) if allcut else pd.DataFrame(columns=['var', 'dia', 'ev', 'res'])
    out['cortes_exploratorios'] = []
    for k, desc in CUTS.items():
        ck = C[C['var'] == k]
        out['cortes_exploratorios'].append({
            'id': k, 'descricao': desc,
            'liquido': stats(ck, lo_q=2.5), 'bruto': stats(ck, 'res_bruto', lo_q=2.5),
            'roi': stats(ck, 'roi', lo_q=2.5), 'acerto': stats(ck, 'acerto', lo_q=2.5),
            'preco_medio': round(float(np.where(ck.d > 0, ck.m10, 1 - ck.m10).mean()), 3) if len(ck) else None,
        })
    last_day = (dt.date.today()).isoformat()
    lo = (dt.date.today() - dt.timedelta(days=FORM_DAYS)).isoformat()
    sel_now = select(d[(d.day >= lo) & (d.day < last_day)])
    out['carteiras_escolhidas_hoje'] = int(len(sel_now))
    out['hoje'] = [] if a.no_upcoming else upcoming(sel_now.index)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print(json.dumps([{k: v[k] for k in ('id', 'estado', 'prospetivo', 'historico_exploratorio', 'historico_bruto')}
                      for v in out['variantes']], ensure_ascii=False, indent=1))
    for c in out['cortes_exploratorios']:
        print(c['id'], c['descricao'], '| roi', c['roi'], '| acerto', c['acerto'].get('media_pp'), '| preço', c['preco_medio'])
    print('hoje:', len(out['hoje']), 'escolhidas hoje:', out['carteiras_escolhidas_hoje'])


if __name__ == '__main__':
    main()
