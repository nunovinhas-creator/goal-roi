"""Fase 7: escolher candidatos no treino, confirmá-los em jogos seguintes e medir tudo o que o pedido exige."""
import numpy as np

import nucleo as n


def z_de(e, v, m):
    q = m & np.isfinite(e) & np.isfinite(v)
    s = v[q].sum()
    return (e[q].sum() / np.sqrt(s) if s > 0 else np.nan), int(q.sum())


def diversos(X, alvo, conds, z, quantos, semelhanca, disp, ordem=None, olhar=60000):
    """Do maior z para o menor, deixa de fora quem partilha mais de `semelhanca` dos jogos com um já escolhido da mesma aposta."""
    i = np.argsort(-z, kind='stable')[:olhar]
    esc, mapas = [], {}
    for a in i:
        k = int(alvo[a])
        c = conds[a][conds[a] >= 0]
        m = X[:, c].all(1) & disp[:, k]
        s = m.sum()
        ms = mapas.setdefault(k, [])
        if any((q & m).sum() > semelhanca * min(s, t) for q, t in ms):
            continue
        ms.append((m, s))
        esc.append(a)
        if len(esc) >= quantos:
            break
    return np.array(esc, int)


def metricas(a, m, dia, liga=None, clv=None):
    """Tudo sobre uma aposta `a` nos jogos `m` (só os que têm resultado contam para acerto e lucro)."""
    q = m & np.isfinite(a['e'])
    k = int(q.sum())
    out = dict(jogos=k)
    if not k:
        return out
    fr, o, p, e, g = a['fr'][q], a['odd'][q], a['p'][q], a['e'][q], a['lucro'][q]
    z = e.sum() / np.sqrt(a['v'][q].sum())
    roi, lo, hi = n.ic_dias(g, dia[q])
    gan, per = g[g > 0].sum(), -g[g < 0].sum()
    out.update(ganhas=float((fr > 0).mean()), perdidas=float((fr < 0).mean()), devolvidas=float((fr == 0).mean()), odd=float(o.mean()),
               prevista=float(p.mean()), acerto=float((np.clip(fr, 0, None).sum()) / max(np.abs(fr).sum(), 1e-9)), efeito_pp=float(100 * e.mean()),
               z=float(z), p=float(n.p_unilateral(z)), roi=float(roi), roi_lo=float(lo), roi_hi=float(hi),
               yield_=float(g.sum() / max((fr != 0).sum(), 1)), lucro=float(g.sum()), queda_max=n.queda_maxima(g),
               factor_lucro=float(gan / per) if per > 0 else np.inf, dias=int(len(np.unique(dia[q]))))
    if liga is not None:
        out['ligas'] = int(len(np.unique(liga[q])))
    if clv is not None:
        c = clv[q]
        c = c[np.isfinite(c)]
        if len(c):
            x, lo, hi = n.ic_dias(clv[q], dia[q])
            out.update(clv=float(x), clv_lo=float(lo), clv_hi=float(hi), clv_n=int(len(c)))
    return out


def persistencia(X, E, V, disp, tr, fut, var, nmin=80, nmin_f=40):
    """Correlação entre o z no treino e o z nos jogos seguintes, em todas as condições simples e pares."""
    vi = np.unique(var, return_inverse=True)[1]
    ok = np.triu(vi[:, None] != vi[None], 1) | np.eye(len(vi), dtype=bool)
    A, B = X[tr].astype(np.float32), X[fut].astype(np.float32)
    zs = [[], []]
    for k in range(E.shape[1]):
        d = [disp[s, k].astype(np.float32) for s in (tr, fut)]
        e = [np.where(disp[s, k], E[s, k], 0).astype(np.float32) for s in (tr, fut)]
        v = [np.where(disp[s, k], V[s, k], 0).astype(np.float32) for s in (tr, fut)]
        N = [Q.T @ (Q * w[:, None]) for Q, w in zip((A, B), d)]
        m = ok & (N[0] >= nmin) & (N[1] >= nmin_f)
        if m.any():
            for i, Q in enumerate((A, B)):
                zs[i].append((Q.T @ (Q * e[i][:, None]))[m] / np.sqrt((Q.T @ (Q * v[i][:, None]))[m]))
    a, b = (np.concatenate(x) for x in zs)
    return float(np.corrcoef(a, b)[0, 1]), len(a), a, b
