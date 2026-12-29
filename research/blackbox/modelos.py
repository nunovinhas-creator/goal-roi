"""Fases 4 e 6 por modelos: boosting, regressão, regras de árvores, perfis de movimento e anomalias. Tudo com o passado a prever o futuro.

  python3 research/blackbox/modelos.py --base PASTA --saida PASTA
"""
import argparse
import json
import os
import sys
import warnings
from pathlib import Path

import numpy as np
from scipy.stats import chi2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import correr as co  # noqa: E402
import nucleo as n  # noqa: E402

warnings.filterwarnings('ignore')
SEM = co.CFG['semente']
CPU = int(os.environ.get('OMP_NUM_THREADS') or 2)


def matriz_x(M, fora=()):
    k = [v for v in M['V'] if v not in fora]
    return np.stack([M['V'][v] for v in k], 1).astype(np.float32), k


def lgb(objectivo='regression', **kw):
    import lightgbm as L
    p = dict(objective=objectivo, n_estimators=150, learning_rate=.03, num_leaves=8, min_child_samples=60, subsample=.7, subsample_freq=1, colsample_bytree=.5,
             reg_lambda=20., random_state=SEM, n_jobs=CPU, deterministic=True, force_row_wise=True, verbose=-1)
    p.update(kw)
    return L.LGBMRegressor(**p)


class Cumeeira:
    """Regressão ridge com normalização e falta de dados = média; penalização escolhida dentro do treino, por blocos de tempo."""
    def fit(s, X, y, sample_weight=None):
        w = np.ones(len(y)) if sample_weight is None else sample_weight
        s.m = np.nanmean(X, 0)
        s.m = np.where(np.isfinite(s.m), s.m, 0)
        s.d = np.nanstd(X, 0) + 1e-9
        Z = s.z(X)
        k = np.linspace(0, len(y), 5).astype(int)
        err = []
        L = (30., 100., 300., 1000., 3000., 10000.)
        for lam in L:
            e = 0
            for a, b in zip(k[1:-1], k[2:]):
                c = s.res(Z[:a], y[:a], w[:a], lam)
                e += (w[a:b] * (y[a:b] - Z[a:b] @ c) ** 2).sum()
            err.append(e)
        s.lam = L[int(np.argmin(err))]
        s.c = s.res(Z, y, w, s.lam)
        return s

    def z(s, X):
        Z = np.clip((np.where(np.isfinite(X), X, s.m) - s.m) / s.d, -4, 4)
        return np.c_[np.ones(len(X)), Z]

    @staticmethod
    def res(Z, y, w, lam):
        A = (Z * w[:, None]).T @ Z + lam * np.diag(np.r_[1e-6, np.ones(Z.shape[1] - 1)])
        return np.linalg.solve(A, (Z * w[:, None]).T @ y)

    def predict(s, X):
        return s.z(X) @ s.c


def passo_a_passo(X, y, dia, novo, w=None, ini=.4, blocos=10):
    """Previsão de cada bloco de dias só com os dias anteriores. -> previsões (nan no primeiro troço)."""
    out = np.full(len(y), np.nan)
    ok = np.isfinite(y)
    d = np.unique(dia[ok])
    cum = np.array([(ok & (dia <= x)).sum() for x in d]) / ok.sum()
    cortes = np.unique([d[min(np.searchsorted(cum, q), len(d) - 1)] for q in np.linspace(ini, 1, blocos + 1)])
    for a, b in zip(cortes[:-1], cortes[1:]):
        tr, te = ok & (dia <= a), ok & (dia > a) & (dia <= b)
        if te.any() and tr.sum() > 200:
            out[te] = novo().fit(X[tr], y[tr], sample_weight=None if w is None else w[tr]).predict(X[te])
    return out


def r2_ic(y, p, dia, w=None, B=3000):
    m = np.isfinite(p) & np.isfinite(y)
    w = np.ones(len(y)) if w is None else w
    a, b = w[m] * (y[m] ** 2 - (y[m] - p[m]) ** 2), w[m] * y[m] ** 2
    _, g = np.unique(dia[m], return_inverse=True)
    A, B_ = np.bincount(g, a), np.bincount(g, b)
    c = np.random.default_rng(SEM).multinomial(len(A), np.ones(len(A)) / len(A), B)
    x = 100 * (c @ A) / (c @ B_)
    return dict(n=int(m.sum()), r2=float(100 * A.sum() / B_.sum()), lo=float(np.percentile(x, 2.5)), hi=float(np.percentile(x, 97.5)))


def previsao_movimento(M, A, campo, alvos, saida):
    X, nomes = matriz_x(M)
    for k in alvos:
        a = A[k]
        y = 100 * (a[campo] - a['p'])
        for nm, novo in (('regressão', Cumeeira), ('boosting', lgb)):
            p = passo_a_passo(X, y, M['dia'], novo)
            r = r2_ic(y, p, M['dia'])
            m = np.isfinite(p) & np.isfinite(y)
            liq = 100 * (a['odd'] * a[campo] - 1)
            q = np.nanquantile(p, .9)
            t = m & (p >= q)
            v, lo, hi = n.ic_dias(liq[t], M['dia'][t])
            v0 = np.nanmean(liq[m])
            s = 100 * (a['odd'] * np.clip(a['p'] + p / 100, 0, 1) - 1)                 # valor previsto à odd da hora
            u = m & (s > 0)
            r.update(alvo=k, modelo=nm, dec_topo_mov=float(np.mean(y[t])), dec_topo_liquido=float(v), dec_topo_lo=float(lo), dec_topo_hi=float(hi), liquido_todos=float(v0),
                     n_topo=int(t.sum()), n_valor_previsto=int(u.sum()), liquido_valor=float(np.mean(liq[u])) if u.any() else None, dp=float(np.nanstd(y[m])))
            saida.append(r)


def previsao_resultado(M, A, alvos, saida):
    X, nomes = matriz_x(M)
    for k in alvos:
        a = A[k]
        ok = np.isfinite(a['e']) & (a['v'] > .01)
        y = np.where(ok, a['e'] / np.where(ok, a['v'], 1), np.nan)                       # deslocação em log-odds, ponderada pela variância
        w = np.where(ok, a['v'], 0)
        for nm, novo in (('regressão', Cumeeira), ('boosting', lambda: lgb(reg_lambda=100., n_estimators=80))):
            p = passo_a_passo(X, y, M['dia'], novo, w)
            m = np.isfinite(p) & ok
            r = r2_ic(y, p, M['dia'], w)
            z = float((a['e'][m] * p[m]).sum() / np.sqrt((a['v'][m] * p[m] ** 2).sum()))
            pn = n.expit(n.logit(a['p']) + p)
            val = a['odd'] * pn - 1
            u = m & (val > 0)
            roi = n.ic_dias(a['lucro'][u], M['dia'][u]) if u.sum() > 10 else (np.nan,) * 3
            r.update(alvo=k, modelo=nm, z=z, apostas=int(u.sum()), roi=float(roi[0]), roi_lo=float(roi[1]), roi_hi=float(roi[2]), roi_todas=float(np.mean(a['lucro'][m])))
            saida.append(r)


def regras_arvore(M, A, per, alvos, saida):
    from sklearn.tree import DecisionTreeRegressor
    X, nomes = matriz_x(M)
    X = np.where(np.isfinite(X), X, -999)
    tr, va, te = per
    for k in alvos:
        a = A[k]
        ok = np.isfinite(a['e']) & (a['v'] > .01)
        for prof in (2, 3, 4):
            t = DecisionTreeRegressor(max_depth=prof, min_samples_leaf=max(80, int(.03 * (tr & ok).sum())), random_state=SEM)
            t.fit(X[tr & ok], (a['e'] / np.sqrt(np.where(ok, a['v'], 1)))[tr & ok])
            f = t.apply(X)
            T = t.tree_

            def caminho(folha):
                pai = {}
                for i in range(T.node_count):
                    if T.children_left[i] >= 0:
                        pai[T.children_left[i]] = (i, '<=')
                        pai[T.children_right[i]] = (i, '>')
                c = []
                while folha in pai:
                    i, o = pai[folha]
                    c.append('%s %s %.4g' % (nomes[T.feature[i]], o, T.threshold[i]))
                    folha = i
                return ' & '.join(c[::-1])
            zs = []
            for l_ in np.unique(f[tr & ok]):
                m = ok & (f == l_)
                q = {s: (float(a['e'][m & p].sum() / np.sqrt(a['v'][m & p].sum())) if (m & p).any() else np.nan, int((m & p).sum())) for s, p in zip(('tr', 'va', 'te'), per)}
                zs.append((q, l_))
            q, l_ = max(zs, key=lambda x: x[0]['tr'][0])
            m = ok & (f == l_)
            saida.append(dict(alvo=k, prof=prof, folhas=len(zs), regra=caminho(l_), **{'z_' + s: q[s][0] for s in q}, **{'n_' + s: q[s][1] for s in q},
                              roi_va_te=float(np.mean(a['lucro'][m & (va | te)])) if (m & (va | te)).any() else None))


def perfis(B, M, A, per, saida, ate, campo=None):
    """Agrupa os percursos (favorito, handicap, golos) e pergunta se algum grupo acerta mais ou mexe mais do que o previsto."""
    from sklearn.cluster import KMeans
    z = np.load(B.painel)
    j, s = M['j'], M['s']
    pts = [c for c in range(18, ate + 1, 6)] + [ate]
    qs = [100 * np.where((s > 0)[:, None], z['pH'][j], z['pA'][j]) / 1.5, s[:, None] * z['sup_ah'][j] / .08, z['lam'][j] / .08]
    F = np.concatenate([(q[:, pts] - q[:, [ate]]).astype(float) for q in qs], 1)
    ok = np.isfinite(F).all(1)
    tr, va, te = per
    F = np.clip(F, -8, 8)
    out = []
    for k in (6, 10, 16):
        km = KMeans(k, n_init=10, random_state=SEM).fit(F[ok & tr])
        g = np.full(len(F), -1)
        g[ok] = km.predict(F[ok])
        for alvo in ('ah_fav', 'mais', 'fav', 'emp', 'gcasa_mais', 'gvisi_mais'):
            a = A[alvo]
            y, v = (a['e'], a['v']) if campo is None else (100 * (a[campo] - a['p']), None)
            if v is None:
                v = np.full(len(y), np.nanvar(y[tr]))
            r = dict(k=k, alvo=alvo, estudo='resultado' if campo is None else 'movimento')
            zc = {}
            for nm, p in zip(('treino', 'depois'), (tr, va | te)):
                q, gl, zz = 0., 0, []
                for c in range(k):
                    m = p & (g == c) & np.isfinite(y)
                    t = y[m].sum() / np.sqrt(v[m].sum()) if m.sum() >= 15 else np.nan
                    zz.append(t)
                    if np.isfinite(t):
                        q, gl = q + t * t, gl + 1
                r['chi_' + nm], r['gl_' + nm], r['p_' + nm] = float(q), gl, float(chi2.sf(q, gl)) if gl else None
                zc[nm] = np.array(zz)
            m = np.isfinite(zc['treino']) & np.isfinite(zc['depois'])
            r['corr'] = float(np.corrcoef(zc['treino'][m], zc['depois'][m])[0, 1]) if m.sum() > 3 else None
            out.append(r)
    saida += out
    return int(ok.sum())


def anomalias(M, A, per, saida, campo=None):
    from sklearn.ensemble import IsolationForest
    X, nomes = matriz_x(M)
    mov = [i for i, k in enumerate(nomes) if k.startswith(('d_', 'q_', 'x_', 'ult', 'pico', 'ampl', 'inv', 'recuo'))]
    Z = X[:, mov].astype(float)
    med, dp = np.nanmedian(Z, 0), np.nanstd(Z, 0) + 1e-9
    Z = np.where(np.isfinite(Z), (Z - med) / dp, 0)
    tr, va, te = per
    f = IsolationForest(n_estimators=300, random_state=SEM, n_jobs=CPU).fit(Z[tr])
    s = -f.score_samples(Z)
    c = np.quantile(s[tr], .95)
    for alvo in ('ah_fav', 'ah_nfav', 'fav', 'emp', 'nfav', 'mais', 'menos'):
        a = A[alvo]
        y, v = (a['e'], a['v']) if campo is None else (100 * (a[campo] - a['p']), (100 * (a[campo] - a['p'])) ** 2)
        r = dict(alvo=alvo, estudo='resultado' if campo is None else 'movimento')
        for nm, p in zip(('tr', 'va', 'te'), per):
            m = p & (s >= c) & np.isfinite(y)
            r['n_' + nm], r['z_' + nm], r['ef_' + nm] = int(m.sum()), float(y[m].sum() / np.sqrt(np.nansum(v[m]))) if m.any() else None, float(np.mean(y[m])) if m.any() else None
        saida.append(r)


def caminho_acrescenta(M, A, alvos, saida):
    """Regressão do resíduo do resultado: depois de se saber a odd final e o movimento total, o percurso ainda diz alguma coisa? (Wald, por dia)"""
    V = M['V']
    base = ['d_pF_ab_0', 'd_ah_ab_0', 'd_lam_ab_0', 'd_pD_ab_0']
    cam = ['ult60_F', 'ult60_gol', 'ult180_ah', 'ult180_gol', 'inv_n_F', 'inv_n_gol', 'inv_n_ah', 'efic_F', 'efic_gol', 'ampl_F', 'ampl_gol', 'pico_F', 'pico_gol', 'recuo_F', 'recuo_gol',
           'ordem', 'corr_F', 'corr_gol']
    for alvo in alvos:
        a = A[alvo]
        ok = np.isfinite(a['e']) & (a['v'] > .01) & np.isfinite(V['d_lam_ab_0'])
        y, v = a['e'][ok], a['v'][ok]
        Q = np.stack([V[k][ok] for k in base + cam], 1)
        m, d = np.nanmean(Q, 0), np.nanstd(Q, 0) + 1e-9
        Q = np.c_[np.ones(len(y)), np.clip(np.where(np.isfinite(Q), (Q - m) / d, 0), -4, 4)]
        Z = Q * v[:, None]                                                              # e = v * (deslocação em log-odds)
        W = 1 / v
        XtX = np.linalg.inv((Z * W[:, None]).T @ Z)
        b = XtX @ (Z * W[:, None]).T @ y
        u = (y - Z @ b)[:, None] * Z * W[:, None]
        _, g = np.unique(M['dia'][ok], return_inverse=True)
        S = np.zeros((g.max() + 1, Q.shape[1]))
        np.add.at(S, g, u)
        nd = g.max() + 1
        # com 21 dias e 18 variáveis a variância por dia não é invertível: usa-se a do modelo (independência entre jogos), que o acaso confirma
        i = np.arange(len(base) + 1, Q.shape[1])
        w = b[i] @ np.linalg.solve(XtX[np.ix_(i, i)], b[i])
        i0 = np.arange(1, len(base) + 1)
        w0 = b[i0] @ np.linalg.solve(XtX[np.ix_(i0, i0)], b[i0])
        saida.append(dict(alvo=alvo, n=int(ok.sum()), dias=int(nd), chi_percurso=float(w), gl=len(i), p_percurso=float(chi2.sf(w, len(i))), chi_total=float(w0), p_total=float(chi2.sf(w0, len(i0)))))


def main(base, saida):
    import atributos as at
    R = {k: [] for k in ('movimento', 'resultado', 'arvores', 'perfis', 'anomalias', 'percurso')}
    B = at.Base(base)
    al = ['fav', 'emp', 'nfav', 'ah_fav', 'ah_nfav', 'mais', 'menos', 'gfav_mais', 'gnfav_mais']
    for rel, campo in (('T6', 'p2'), ('T6', 'p0'), ('T2', 'p0')):
        M = at.mesa(B, rel)
        A = at.apostas(B, M, **co.CFG['apostas'])
        q = []
        previsao_movimento(M, A, campo, al, q)
        R['movimento'] += [dict(r, relogio=rel, ate='T2' if campo == 'p2' else 'T0') for r in q]
    for rel in ('T6', 'T2', 'T0'):
        M = at.mesa(B, rel)
        A = at.apostas(B, M, **co.CFG['apostas'])
        per = co.periodos(M, 'recolha_propria' if rel == 'T0' else 'duas_recolhas', np.isfinite(M['hg']))
        for nome, fn in (('resultado', lambda q: previsao_resultado(M, A, al, q)), ('arvores', lambda q: regras_arvore(M, A, per, al, q)), ('anomalias', lambda q: anomalias(M, A, per, q))):
            q = []
            fn(q)
            R[nome] += [dict(r, relogio=rel) for r in q]
        if rel == 'T0':
            q = []
            k = perfis(B, M, A, per, q, 72)
            R['perfis'] += [dict(r, relogio=rel, jogos=k) for r in q]
            caminho_acrescenta(M, A, ['fav', 'emp', 'ah_fav', 'mais', 'gcasa_mais', 'gvisi_mais'], R['percurso'])
        if rel == 'T2':
            pm = co.periodos(M, 'recolha_propria', np.isfinite(A['mais']['p0']))
            q = []
            anomalias(M, A, pm, q, 'p0')
            R['anomalias'] += [dict(r, relogio=rel) for r in q]
    # Europa: épocas seguidas
    for rel in ('PRE', 'FECHO'):
        M, A = co.ler_mesa(base, 'europa', rel)
        ep = M['epoca']
        X, nomes = matriz_x(M)
        for k in ('fav', 'emp', 'nfav', 'ah_fav', 'ah_nfav', 'o2.5', 'u2.5'):
            a = A[k]
            for estudo in (('resultado', 'movimento') if rel == 'PRE' else ('resultado',)):
                ok = np.isfinite(a['e']) & (a['v'] > .01) if estudo == 'resultado' else np.isfinite(a['p0']) & np.isfinite(a['p'])
                y = np.where(ok, a['e'] / np.where(ok, a['v'], 1), np.nan) if estudo == 'resultado' else 100 * (a['p0'] - a['p'])
                w = np.where(ok, a['v'], 0) if estudo == 'resultado' else ok * 1.
                for nm, novo in (('regressão', Cumeeira), ('boosting', lambda: lgb(reg_lambda=200., n_estimators=200, min_child_samples=300))):
                    p = np.full(len(y), np.nan)
                    es = sorted(set(ep))
                    for i, s in enumerate(es[2:], 2):
                        t, q = ok & np.isin(ep, es[:i]), ok & (ep == s)
                        p[q] = novo().fit(X[t], y[t], sample_weight=w[t]).predict(X[q])
                    m = np.isfinite(p) & ok
                    r = r2_ic(y, p, M['dia'], w)
                    r.update(alvo=k, modelo=nm, relogio='Europa ' + rel)
                    if estudo == 'resultado':
                        val = a['odd'] * n.expit(n.logit(a['p']) + p) - 1
                        u = m & (val > .0)
                        roi = n.ic_dias(a['lucro'][u], M['dia'][u]) if u.sum() > 10 else (np.nan,) * 3
                        r.update(z=float((a['e'][m] * p[m]).sum() / np.sqrt((a['v'][m] * p[m] ** 2).sum())), apostas=int(u.sum()), roi=float(roi[0]), roi_lo=float(roi[1]), roi_hi=float(roi[2]),
                                 roi_todas=float(np.nanmean(a['lucro'][m])))
                        R['resultado'].append(r)
                    else:
                        liq = 100 * (a['odd'] * a['p0'] - 1)
                        t = m & (p >= np.nanquantile(p, .9))
                        v, lo, hi = n.ic_dias(liq[t], M['dia'][t])
                        u = m & (100 * (a['odd'] * (a['p'] + p / 100) - 1) > 0)
                        r.update(ate='fecho', dec_topo_mov=float(np.mean(y[t])), dec_topo_liquido=float(v), dec_topo_lo=float(lo), dec_topo_hi=float(hi), liquido_todos=float(np.nanmean(liq[m])), n_topo=int(t.sum()),
                                 n_valor_previsto=int(u.sum()), liquido_valor=float(np.nanmean(liq[u])) if u.any() else None, dp=float(np.nanstd(y[m])))
                        R['movimento'].append(r)
    Path(saida).mkdir(parents=True, exist_ok=True)
    json.dump(R, open(Path(saida) / 'modelos.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    R = main(a.base, a.saida)
    for r in R['movimento']:
        print('MOV %-12s %-3s %-10s %-9s n %5d R² %+.2f%% (%+.2f a %+.2f) | 10 %% de cima: mexe %+.2f pp, líquido à odd da hora %+.2f%% (%+.2f a %+.2f); todos %+.2f%% | valor previsto > 0: %d, líquido %s' % (
            r['relogio'], r['ate'], r['alvo'], r['modelo'], r['n'], r['r2'], r['lo'], r['hi'], r['dec_topo_mov'], r['dec_topo_liquido'], r['dec_topo_lo'], r['dec_topo_hi'], r['liquido_todos'], r['n_valor_previsto'], r['liquido_valor']))
    for r in R['resultado']:
        print('RES %-12s %-10s %-9s n %5d R² %+.3f%% (%+.3f a %+.3f) z %+.1f | apostas %d ROI %+.1f%% (%+.1f a %+.1f) | todas %+.1f%%' % (
            r['relogio'], r['alvo'], r['modelo'], r['n'], r['r2'], r['lo'], r['hi'], r['z'], r['apostas'], 100 * r['roi'], 100 * r['roi_lo'], 100 * r['roi_hi'], 100 * r['roi_todas']))
    for r in R['arvores']:
        print('ARV %s %-10s prof %d z %.2f/%.2f/%.2f n %d/%d/%d %s' % (r['relogio'], r['alvo'], r['prof'], r['z_tr'], r['z_va'], r['z_te'], r['n_tr'], r['n_va'], r['n_te'], r['regra']))
    for k in ('perfis', 'anomalias', 'percurso'):
        for r in R[k]:
            print(k, r)
