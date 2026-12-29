"""Fase 5: a ordem dos movimentos diz alguma coisa que o ponto de chegada não diga?

Acontecimento = um mercado afastou-se pelo menos um passo do nível do acontecimento anterior do mesmo mercado:
  F  favorito no 1X2 (1,5 pp)   H  favorito no handicap (0,08 golos)   E  empate (0,8 pp)   G  golos esperados (0,08)
  + ficou mais provável, - ficou menos provável.
Dois acontecimentos na mesma fotografia (20 min) são simultâneos: não há ordem entre eles. Só recolha própria.
"""
import itertools
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atributos as at  # noqa: E402

PASSO = {'F': 1.5, 'H': .08, 'E': .8, 'G': .08}
NOME = {'F': 'favorito no 1X2', 'H': 'favorito no handicap', 'E': 'empate', 'G': 'golos'}


def eventos(B, M, ate):
    """Por jogo, lista de (ponto da grelha, código), até ao ponto `ate` da grelha inclusive."""
    z = np.load(B.painel)
    j, s = M['j'], M['s']
    x = {'F': 100 * np.where((s > 0)[:, None], z['pH'][j], z['pA'][j]), 'H': s[:, None] * z['sup_ah'][j], 'E': 100 * z['pD'][j], 'G': z['lam'][j]}
    out = [[] for _ in j]
    for f, q in x.items():
        q = q[:, :ate + 1].astype(float)
        ref = np.full(len(j), np.nan)
        for c in range(q.shape[1]):
            v = q[:, c]
            novo = np.isnan(ref) & np.isfinite(v)
            ref[novo] = v[novo]
            d = v - ref
            for i in np.where(np.abs(d) >= PASSO[f] - 1e-9)[0]:
                out[i].append((c, f + ('+' if d[i] > 0 else '-')))
                ref[i] = v[i]
    return [sorted(e) for e in out]


def contem(ev, pad):
    """O jogo tem os acontecimentos de `pad` por esta ordem, em fotografias diferentes?"""
    t = -1
    for p in pad:
        t = next((c for c, k in ev if k == p and c > t), None)
        if t is None:
            return False
    return True


def padroes(EV, treino, smin, comp=3):
    """Todas as sequências até `comp` acontecimentos com suporte mínimo no treino (procura em profundidade: uma sequência só cresce se
    a anterior tiver suporte)."""
    cod = [a + b for a in PASSO for b in '+-']
    idx = np.where(treino)[0]
    out, fila, vistas = {}, [((), idx)], 0
    while fila:
        p, i = fila.pop()
        if len(p) == comp:
            continue
        for c in cod:
            q = p + (c,)
            vistas += 1
            k = np.array([x for x in i if contem(EV[x], q)], int)
            if len(k) >= smin:
                out[q] = k
                fila.append((q, k))
    return out, vistas


def mesa(B, relogio, treino_ate, smin=80):
    """Mesa em que as variáveis são sequências (mais o contexto), para o mesmo motor das combinações."""
    M = at.mesa(B, relogio)
    j = M['j']
    own = np.where(j < np.load(B.painel)['pH'].shape[0])[0]
    if len(own) < len(j):                                             # só recolha própria
        for k in ('j', 's', 'casa_fav', 'lam', 'sup_t', 'sup', 'dia', 'inicio', 'hg', 'ag', 'liga', 'fonte'):
            M[k] = M[k][own]
        M['J'] = M['J'][own]
        M['g'] = {k: v[own] for k, v in M['g'].items()}
        M['V'] = {k: v[own] for k, v in M['V'].items()}
    ate = {'T2': 66, 'T0': 72}[relogio]
    EV = eventos(B, M, ate)
    tr = (M['dia'] <= np.datetime64(treino_ate)) & np.isfinite(M['hg'])
    P, vistas = padroes(EV, tr, smin)
    ctx = {k: (M['V'][k], M['D'][k]) for k in ('pF', 'lam', 'sup', 'mrg_ml', 'fav_casa', 'fds', 'topo')}
    V, D = {}, {}
    for q in sorted(P):
        nome = ' > '.join(q)
        V[nome] = np.array([contem(e, q) for e in EV], float)
        D[nome] = dict(texto='sequência: ' + ', depois '.join('%s %s' % (NOME[c[0]], 'sobe' if c[1] == '+' else 'desce') for c in q), grupo='marca', janela=None,
                       disponivel=relogio)
    nev = np.array([len(e) for e in EV], float)
    V['n_ev'], D['n_ev'] = nev, dict(texto='acontecimentos até à hora da decisão', grupo='nivel', janela=None, disponivel=relogio)
    for k, (v, d) in ctx.items():
        V[k], D[k] = v, d
    M['V'], M['D'], M['EV'] = V, D, EV
    M['sequencias'] = dict(com_suporte=len(P), vistas=vistas)
    return M


def teste_ordem(EV, Y, W, dias, rng, B=2000, minimo=25):
    """Mesmo par de acontecimentos, ordem diferente. Para cada par {a, b} de mercados diferentes compara a -> b, b -> a e simultâneos.
    Y: (jogos, alvos) resíduo; W: variância. -> tabela e p global por permutação dos rótulos dentro de cada par."""
    prim = []
    for e in EV:
        d = {}
        for c, k in e:
            d.setdefault(k, c)
        prim.append(d)
    cod = [a + b for a in PASSO for b in '+-']
    T = []
    for a, b in itertools.combinations(cod, 2):
        if a[0] == b[0]:
            continue
        r = np.array([(-1 if not (a in d and b in d) else 0 if d[a] < d[b] else 1 if d[b] < d[a] else 2) for d in prim])
        i = np.where(r >= 0)[0]
        if min((r[i] == 0).sum(), (r[i] == 1).sum()) < minimo:
            continue
        T.append((a, b, i, r[i]))

    def chi(y, w, r):
        q = 0.
        s = np.nansum(y) / max(np.nansum(np.where(np.isfinite(y), w, 0)), 1e-9)
        for g in (0, 1):
            m = (r == g) & np.isfinite(y)
            if m.any():
                v = w[m].sum()
                q += (y[m].sum() - s * v) ** 2 / v
        return q
    tab, obs, nul = [], np.zeros(Y.shape[1]), np.zeros((B, Y.shape[1]))
    for a, b, i, r in T:
        for k in range(Y.shape[1]):
            y, w = Y[i, k], W[i, k]
            q = chi(y, w, r)
            obs[k] += q
            m0, m1 = (r == 0) & np.isfinite(y), (r == 1) & np.isfinite(y)
            if m0.sum() >= minimo and m1.sum() >= minimo:
                d = y[m0].mean() - y[m1].mean()
                ep = np.sqrt(w[m0].sum() / m0.sum() ** 2 + w[m1].sum() / m1.sum() ** 2)
                tab.append(dict(a=a, b=b, alvo=k, n_ab=int(m0.sum()), n_ba=int(m1.sum()), dif=float(d), z=float(d / ep)))
    for t in range(B):
        for a, b, i, r in T:
            p = rng.permutation(r)
            for k in range(Y.shape[1]):
                nul[t, k] += chi(Y[i, k], W[i, k], p)
    return dict(pares=len(T), chi=obs.tolist(), p=[float((nul[:, k] >= obs[k]).mean()) for k in range(Y.shape[1])],
                p_global=float((nul.sum(1) >= obs.sum()).mean()), tabela=tab)
