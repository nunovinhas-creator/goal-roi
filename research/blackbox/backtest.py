"""Fase 9: contas de apostas por ordem de tempo, à odd que existia na hora da decisão.

  python3 research/blackbox/backtest.py --base PASTA --saida PASTA

Quatro coisas:
  procedimento  a pesquisa inteira repetida só com o passado; aposta nos dias seguintes. Mede o método, não um padrão escolhido depois.
  carteira      os melhores candidatos do treino apostados na validação e no teste.
  U1            o padrão que tem hoje o alerta.
  empate        a pista de precos.py: o empate quando se esperam 2,4 golos ou menos.
Banca: 1 unidade fixa, e Kelly a um quarto com tecto de 2 % por aposta e 10 % por dia. O valor previsto é encolhido para metade.
"""
import argparse
import json
import pickle
import sys
import warnings
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomos as am  # noqa: E402
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import motor as mo  # noqa: E402
import nucleo as n  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')


def banca(b, horas, inicial=100., fracao=.25, tecto=.02, tecto_dia=.10):
    """b: apostas com t (hora da decisão), fim, odd, p (nossa), fr, dia. Liquida só depois do fim; aposta com o que já está liquidado."""
    b = sorted(b, key=lambda x: (x['t'], x['fim']))
    caixa, pend, serie, dia_exp, pico, queda = inicial, [], [], {}, inicial, 0.
    apostado = 0.
    for x in b:
        for y in sorted([y for y in pend if y[0] <= x['t']]):
            caixa += y[1]
            pico = max(pico, caixa)
            queda = max(queda, 1 - caixa / pico)
        pend = [y for y in pend if y[0] > x['t']]
        k = (x['p'] * x['odd'] - 1) / (x['odd'] - 1)
        livre = tecto_dia - dia_exp.get(x['dia'], 0)
        f = min(max(k, 0) * fracao, tecto, max(livre, 0))
        if f <= 0 or caixa <= 0:
            continue
        s = f * caixa
        dia_exp[x['dia']] = dia_exp.get(x['dia'], 0) + f
        apostado += s
        pend.append((x['fim'], s * (x['fr'] * (x['odd'] - 1) if x['fr'] > 0 else x['fr'])))
        serie.append(caixa)
    for y in sorted(pend):
        caixa += y[1]
        pico = max(pico, caixa)
        queda = max(queda, 1 - caixa / pico)
    return dict(final=float(caixa), apostado=float(apostado), apostas=len(serie), queda_max=float(queda), rendimento=float((caixa - inicial) / apostado) if apostado else None)


def contas(ap, M, A):
    """ap: lista de (jogo na mesa, alvo, valor esperado do treino em pp). Uma aposta por jogo e alvo."""
    vistos, L = set(), []
    for i, k, ef in ap:
        if (i, k) in vistos or not np.isfinite(A[k]['lucro'][i]):
            continue
        vistos.add((i, k))
        a = A[k]
        h = at.HORAS.get(M['relogio'], 0)
        L.append(dict(i=int(i), alvo=k, t=int(M['inicio'][i]) - h * 3600, fim=int(M['inicio'][i]) + 7200, odd=float(a['odd'][i]), p=float(np.clip(a['p'][i] + .5 * ef / 100, .01, .99)), fr=float(a['fr'][i]), v=float(a['v'][i]),
                      e=float(a['e'][i]), lucro=float(a['lucro'][i]), dia=str(M['dia'][i]), pj=float(a['p'][i]), p0=float(a['p0'][i]) if a['p0'] is not None else np.nan))
    L.sort(key=lambda x: (x['t'], x['i']))
    if len(L) < 5:
        return dict(apostas=len(L)), L
    g, d = np.array([x['lucro'] for x in L]), np.array([x['dia'] for x in L])
    roi, lo, hi = n.ic_dias(g, d)
    e, v = np.array([x['e'] for x in L]), np.array([x['v'] for x in L])
    clv = np.array([x['odd'] * x['p0'] - 1 for x in L])
    r = dict(apostas=len(L), jogos=len({x['i'] for x in L}), odd=float(np.mean([x['odd'] for x in L])), acerto=float(np.clip([x['fr'] for x in L], 0, None).sum() / max(np.abs([x['fr'] for x in L]).sum(), 1e-9)),
             previsto=float(np.mean([x['pj'] for x in L])), z=float(e.sum() / np.sqrt(v.sum())), roi=float(roi), roi_lo=float(lo), roi_hi=float(hi), lucro=float(g.sum()), queda_max=n.queda_maxima(g),
             factor_lucro=float(g[g > 0].sum() / max(-g[g < 0].sum(), 1e-9)), devolvidas=float(np.mean([x['fr'] == 0 for x in L])), curva=[round(float(x), 2) for x in np.cumsum(g)], dias=[x['dia'] for x in L])
    if np.isfinite(clv).any():
        c, lo, hi = n.ic_dias(clv, d)
        r.update(clv=float(c), clv_lo=float(lo), clv_hi=float(hi), clv_n=int(np.isfinite(clv).sum()))
    r['kelly'] = banca(L, None)
    return r, L


def procedimento(M, A, divisao, topo=20, ini=.45, blocos=8, nmin=80):
    """Em cada bloco de dias: gera condições, pesquisa até 3 condições e aposta os `topo` melhores, tudo só com jogos já acabados."""
    if divisao == 'duas_recolhas':
        for k in ('n_tot', 'n_ah'):
            M['V'].pop(k, None)
    nomes = list(A)
    E, V = np.stack([A[k]['e'] for k in nomes], 1), np.stack([A[k]['v'] for k in nomes], 1)
    disp = np.isfinite(E) & np.isfinite(V)
    ok = disp.any(1)
    d = np.unique(M['dia'][ok])
    cum = np.array([(ok & (M['dia'] <= x)).sum() for x in d]) / ok.sum()
    cortes = np.unique([d[min(np.searchsorted(cum, q), len(d) - 1)] for q in np.linspace(ini, 1, blocos + 1)])
    ap, reg = [], []
    h = at.HORAS.get(M['relogio'], 0)
    for a, b in zip(cortes[:-1], cortes[1:]):
        fim = (a + np.timedelta64(1, 'D')).astype('datetime64[s]').astype(np.int64) + 7200
        tr = ok & (M['dia'] <= a)
        te = ok & (M['dia'] > a) & (M['dia'] <= b) & (M['inicio'] - h * 3600 >= fim)
        X, L = am.gerar(M, tr, co.CFG['condicoes'])
        C = mo.pesquisar(X[tr], np.array([l_['var'] for l_ in L]), disp[tr], E[tr], V[tr], np.zeros((0, tr.sum(), len(nomes)), np.float32), {1: nmin, 2: nmin, 3: nmin, 4: nmin}, 2.5, 3, None, 0, lambda *x: None)
        o, k, c, nt, z = mo.juntar(C)
        s = np.where(z > 2)[0]
        esc = s[va.diversos(X[tr], k[s], c[s], z[s], topo, co.CFG['seleccao']['semelhanca_max'], disp[tr])]
        for e in esc:
            m = X[:, c[e][c[e] >= 0]].all(1)
            q = m & tr & disp[:, k[e]]
            ef = 100 * float(E[q, k[e]].mean())
            ap += [(i, nomes[k[e]], ef) for i in np.where(m & te & disp[:, k[e]])[0]]
        reg.append(dict(ate=str(a), aposta_ate=str(b), jogos_treino=int(tr.sum()), jogos_novos=int(te.sum()), combinacoes=int(sum(x.avaliadas for x in C.values())), z_treino=float(np.mean(z[esc])) if len(esc) else None))
    r, L = contas(ap, M, A)
    r['blocos'] = reg
    # referência: apostar em tudo, nos mesmos jogos e mercados
    js = sorted({x['i'] for x in L})
    r['referencia_roi'] = float(np.mean([A[k]['lucro'][i] for i in js for k in nomes if np.isfinite(A[k]['lucro'][i])])) if js else None
    return r


def por_acerto(M, A, divisao, odd_min=1.7, quantos=20, nmin=80):
    """Ordena todas as condições e pares pela taxa de acerto no treino, a odds médias de `odd_min` ou mais, e vê o que acertam depois."""
    tr, vl, te = co.periodos(M, divisao, np.isfinite(M['hg']))
    dep = vl | te
    X, L = am.gerar(M, tr, co.CFG['condicoes'])
    vi = np.unique([l_['var'] for l_ in L], return_inverse=True)[1]
    ok = np.triu(vi[:, None] != vi[None], 1) | np.eye(len(vi), dtype=bool)
    out = []
    for lado, m in (('tr', tr),):
        Q = X[m].astype(np.float32)
        for k, a in A.items():
            d = np.isfinite(a['e'][m])
            fr, od = np.where(d, a['fr'][m], 0), np.where(d, a['odd'][m], 0)
            G = lambda w: Q.T @ (Q * w.astype(np.float32)[:, None])                                     # noqa: E731
            N, O_, W, D = G(d), G(od), G(np.clip(fr, 0, None)), G(np.abs(fr))
            u = ok & (N >= nmin) & (O_ / np.maximum(N, 1) >= odd_min)
            i, j = np.where(u)
            out += [(float(W[x, y] / max(D[x, y], 1e-9)), k, int(x), int(y)) for x, y in zip(i, j)]
    out.sort(key=lambda r: -r[0])
    esc, mapas = [], {}
    for ac, k, x, y in out:
        m = X[:, x] & X[:, y] & np.isfinite(A[k]['e'])
        t = m & tr
        if any((q & t).sum() > .5 * min(q.sum(), t.sum()) for q in mapas.get(k, [])):
            continue
        mapas.setdefault(k, []).append(t)
        q = m & dep
        a = A[k]

        def ac_(z):
            return float(np.clip(a['fr'][z], 0, None).sum() / max(np.abs(a['fr'][z]).sum(), 1e-9)) if z.any() else None
        esc.append(dict(aposta=a['texto'], condicoes=[L[x]['texto']] + ([L[y]['texto']] if y != x else []), n_tr=int(t.sum()), odd=float(a['odd'][m].mean()), acerto_tr=ac, previsto_tr=float(a['p'][t].mean()),
                        n_dep=int(q.sum()), acerto_dep=ac_(q), previsto_dep=float(a['p'][q].mean()) if q.any() else None, roi_tr=float(a['lucro'][t].mean()), roi_dep=float(a['lucro'][q].mean()) if q.any() else None))
        if len(esc) >= quantos:
            break
    w = np.array([r['n_dep'] for r in esc], float)
    return dict(avaliados=len(out), odd_min=odd_min, linhas=esc, acerto_tr=float(np.mean([r['acerto_tr'] for r in esc])), acerto_dep=float(np.average([r['acerto_dep'] or 0 for r in esc], weights=w)),
                previsto_dep=float(np.average([r['previsto_dep'] or 0 for r in esc], weights=w)), roi_tr=float(np.mean([r['roi_tr'] for r in esc])), roi_dep=float(np.average([r['roi_dep'] or 0 for r in esc], weights=w)))


def exclusoes(B, M, A):
    """O universo inteiro e porque é que cada jogo fica de fora (o primeiro motivo que se aplica)."""
    r = np.isfinite(B.hg)
    taca = (~r) & np.isfinite(B.J['hg_visto'].cast(pl.Float64).to_numpy()) & B.J['taca'].to_numpy()
    t = at.INST.index(M['relogio'])
    F = B.F
    na = np.load(B.painel)['pH'].shape[0]
    N = len(B.hg)
    own = np.arange(N) < na
    falta = ~np.isfinite(F['lam'][:, t])
    out = dict(universo=N)
    if M['relogio'] == 'T0':
        out['só no histórico OddsPapi, sem fecho fiável'] = int((~own).sum())
        base = own
    else:
        base = np.ones(N, bool)
    out['sem preço provado a essa hora'] = int((base & falta).sum())
    base &= ~falta
    out['sem handicap nem 1X2 a essa hora'] = int((base & ~np.isin(np.arange(N), M['j'])).sum())
    base &= np.isin(np.arange(N), M['j'])
    out['resultado de taça posto de parte'] = int((base & taca).sum())
    base &= ~taca
    out['sem resultado verificado'] = int((base & ~r).sum())
    base &= r
    out['elegíveis'] = int(base.sum())
    return out


def empate(base, B, lim=2.4, ef=2.1):
    """A pista do empate, aposta a aposta. `ef`: vantagem medida no treino europeu, em pp (só conta para o Kelly). Na Europa, três preços: Bet365,
    Pinnacle e a melhor odd entre as casas da fonte, que na prática poucas vezes se apanha."""
    R = {}
    for rel, nm in (('T6', '6 h'), ('T2', '2 h')):
        M = at.mesa(B, rel)
        A = at.apostas(B, M)
        R['empate Goal-ROI, %s, Pinnacle' % nm] = contas([(i, 'emp', ef) for i in np.where(M['V']['lam'] <= lim)[0]], M, A)[0]
    M, A = co.ler_mesa(base, 'europa', 'PRE')
    X = np.load(Path(base) / 'europa.npz')
    a, m = A['emp'], M['lam'] <= lim
    depois = ~np.isin(M['epoca'], co.CFG['divisao']['europa']['treino'])
    for casa, c in (('Bet365', 'B365'), ('Pinnacle', 'P'), ('melhor odd', 'Max')):
        o = X['o_%s_ml0' % c][M['j'], 1].astype(float)
        a2 = dict(a, odd=o, lucro=np.where(o > 1, n.lucro(a['fr'], o), np.nan))
        for nm, q in (('todas as épocas', m), ('épocas depois do treino', m & depois)):
            x = contas([(i, 'emp', ef) for i in np.where(q & (o > 1))[0]], M, {'emp': a2})[0]
            x['curva'], x['dias'] = x['curva'][::20], x['dias'][::20]
            R['empate Europa, %s, %s' % (casa, nm)] = x
    return R


def main(base, saida, fala=print, so_empate=False):
    B = at.Base(base)
    if so_empate:
        R = json.load(open(Path(saida) / 'backtest.json', encoding='utf-8'))
        R.update(empate(base, B))
        json.dump(R, open(Path(saida) / 'backtest.json', 'w'), ensure_ascii=False, indent=1, default=float)
        return {k: r for k, r in R.items() if k.startswith('empate')}
    R = {}
    cfg = co.CFG['apostas']
    for rel, dv in (('T6', 'duas_recolhas'), ('T2', 'duas_recolhas'), ('T0', 'recolha_propria')):
        M = at.mesa(B, rel)
        A = at.apostas(B, M, **cfg)
        R['exclusoes ' + rel] = exclusoes(B, M, A)
        q = M['V'].get('q_u2.5_ab_%s' % rel[1])
        if rel != 'T6':
            tr, vl, te = co.periodos(M, dv, np.isfinite(M['hg']))
            for nm, p in (('tudo', np.ones(len(q), bool)), ('depois do treino', vl | te), ('teste', te)):
                i = np.where((q >= 12) & p)[0]
                R['U1 %s, %s' % ('2 h' if rel == 'T2' else 'início', nm)] = contas([(x, 'o2.5', 13. if rel == 'T2' else 8.) for x in i], M, A)[0]
        d = pickle.load(open(Path(saida) / ('R-%s.pkl' % rel), 'rb'))
        tr, vl, te = co.periodos(M, dv, np.isfinite(M['hg']))
        cand = sorted(d['cand'], key=lambda r: -r['z_tr'])[:20]
        ap = []
        for r in cand:
            m = np.logical_and.reduce([am.aplicar(M, d['atomos'][c]) for c in r['conds']])
            ap += [(i, r['alvo'], 100 * r['ef_tr']) for i in np.where(m & (vl | te))[0]]
        R['carteira %s' % rel] = contas(ap, M, A)[0]
        R['procedimento %s' % rel] = procedimento(M, A, dv)
        R['acerto %s' % rel] = {str(o): por_acerto(M, A, dv, o) for o in (1.3, 1.7)}
        fala(rel, {k: R['procedimento ' + rel].get(k) for k in ('apostas', 'acerto', 'previsto', 'z', 'roi', 'roi_lo', 'roi_hi', 'clv', 'referencia_roi')})
    M, A = co.ler_mesa(base, 'europa', 'FECHO')
    d = pickle.load(open(Path(saida) / 'R-EU-FECHO.pkl', 'rb'))
    ep = M['epoca']
    dv = co.CFG['divisao']['europa']
    cand = sorted(d['cand'], key=lambda r: -r['z_tr'])[:20]
    for nm, s in (('validação e teste', dv['validacao'] + dv['teste']), ('teste', dv['teste'])):
        ap = []
        for r in cand:
            m = np.logical_and.reduce([am.aplicar(M, d['atomos'][c]) for c in r['conds']])
            ap += [(i, r['alvo'], 100 * r['ef_tr']) for i in np.where(m & np.isin(ep, s))[0]]
        x = contas(ap, M, A)[0]
        x.pop('curva', None), x.pop('dias', None)
        R['carteira Europa, ' + nm] = x
    q = M['V']['q_u2.5_ab_0']
    x = contas([(i, 'o2.5', 13.) for i in np.where(q >= 12)[0]], M, A)[0]
    x['curva'], x['dias'] = x['curva'][::10], x['dias'][::10]
    R['U1 Europa, fecho'] = x
    R.update(empate(base, B))
    json.dump(R, open(Path(saida) / 'backtest.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--so-empate', action='store_true', help='junta só as contas do empate às que já existem')
    a = c.parse_args()
    R = main(a.base, a.saida, so_empate=a.so_empate)
    for k, r in R.items():
        print(k, {x: (round(v, 4) if isinstance(v, float) else v) for x, v in r.items() if x not in ('curva', 'dias', 'blocos')})
