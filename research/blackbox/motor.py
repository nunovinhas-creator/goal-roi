"""Fase 4: avalia todas as combinações de 1 a 4 condições contra todas as apostas, por álgebra de matrizes.

Para cada combinação C e aposta k, nos jogos de treino:
  n = nº de jogos em C com a aposta disponível;  S = soma do resíduo;  V = soma da variância sob o acaso;  z = S / raiz(V)
O «acaso» é um mundo em que a odd justa está certa: os resultados são sorteados jogo a jogo da matriz de golos do próprio mercado
(no estudo do movimento, o sinal do movimento de cada jogo é sorteado). A mesma pesquisa corre nesse mundo e diz quanto vale o maior z
encontrado sem haver nada para encontrar.
"""
import time

import numpy as np

BORDAS = np.arange(-8, 12.01, .1)


def _prod(B, W):
    """B' diag(w) B para cada coluna w de W -> (nº de w, K, K)."""
    return np.stack([B.T @ (B * w[:, None]) for w in W.T])


class Conta:
    def __init__(self, nrep):
        self.hist = np.zeros((nrep + 1, len(BORDAS) + 1), np.int64)
        self.max = np.full(nrep + 1, -np.inf)
        self.avaliadas = 0
        self.sem_jogos = 0
        self.guardadas = []

    def junta(self, ordem, base, N, S, V, SR, ok, zmin):
        """base: condições já fixas; N, S, V: (alvos, K, K); SR: (rep, alvos, K, K); ok: máscara (K, K) dos pares a contar."""
        m = ok[None] & (N >= self.nmin)
        self.sem_jogos += int(ok.sum()) * len(N) - int(m.sum())
        c = int(m.sum())
        self.avaliadas += c
        if not c:
            return
        rv = np.sqrt(V[m])
        z = S[m] / rv
        self.hist[0] += np.bincount(np.searchsorted(BORDAS, z), minlength=self.hist.shape[1])
        self.max[0] = max(self.max[0], z.max())
        g = z >= zmin
        if g.any():
            k, a, b = (x[g] for x in np.where(m))
            q = np.zeros((len(k), 4), np.int16) - 1
            for i, t in enumerate(base):
                q[:, i] = t
            if ordem == 1:
                q[:, 0] = a
            else:
                q[:, len(base)], q[:, len(base) + 1] = a, b
            self.guardadas.append((np.full(len(k), ordem, np.int8), k.astype(np.int8), q, N[m][g].astype(np.int32), z[g].astype(np.float32)))
        for r in range(len(SR)):
            zr = SR[r][m] / rv
            self.hist[r + 1] += np.bincount(np.searchsorted(BORDAS, zr), minlength=self.hist.shape[1])
            self.max[r + 1] = max(self.max[r + 1], zr.max())


def pesquisar(X, var, disp, E, V, ER, nmin, zmin=3., ordem_max=3, atomos4=None, rep4=3, fala=print, tempo_max=None):
    """X: (jogos, K) bool; var: variável de cada condição; disp, E, V: (jogos, alvos); ER: (rep, jogos, alvos).
    -> {ordem: Conta}"""
    t0 = time.time()
    A = X.astype(np.float32)
    n_, K = A.shape
    D, E, V = disp.astype(np.float32), np.where(disp, E, 0).astype(np.float32), np.where(disp, V, 0).astype(np.float32)
    R = [np.where(disp, e, 0).astype(np.float32) for e in ER]
    vi = np.unique(var, return_inverse=True)[1]
    dif = vi[:, None] != vi[None]
    sup = np.triu(np.ones((K, K), bool), 1)
    out = {}
    N2, S2, V2 = _prod(A, D), _prod(A, E), _prod(A, V)
    SR2 = np.stack([_prod(A, r) for r in R]) if R else np.zeros((0, *S2.shape), np.float32)
    for o, ok in ((1, np.eye(K, dtype=bool)), (2, sup & dif)):
        c = out[o] = Conta(len(R))
        c.nmin = nmin[o]
        c.junta(o, (), N2, S2, V2, SR2, ok, -np.inf if o <= 2 else zmin)
    fala('ordem 1: %d avaliadas, ordem 2: %d, %.0f s' % (out[1].avaliadas, out[2].avaliadas, time.time() - t0))
    if ordem_max >= 3:
        c = out[3] = Conta(len(R))
        c.nmin = nmin[3]
        for t in range(K - 2):
            r = X[:, t]
            j = np.arange(t + 1, K)
            j = j[dif[t, j]]
            if r.sum() < nmin[3] or len(j) < 2:
                continue
            j = j[A[r][:, j].sum(0) >= nmin[3]]
            if len(j) < 2:
                continue
            B = A[np.ix_(r, j)]
            ok = (np.triu(np.ones((len(j), len(j)), bool), 1)) & dif[np.ix_(j, j)]
            sub = Conta(len(R))
            sub.nmin = nmin[3]
            sub.junta(3, (t,), _prod(B, D[r]), _prod(B, E[r]), _prod(B, V[r]), [_prod(B, q[r]) for q in R], ok, zmin)
            for o, k, q, nn, z in sub.guardadas:
                q[:, 1], q[:, 2] = j[q[:, 1]], j[q[:, 2]]
                c.guardadas.append((o, k, q, nn, z))
            c.hist += sub.hist
            c.max = np.maximum(c.max, sub.max)
            c.avaliadas += sub.avaliadas
            c.sem_jogos += sub.sem_jogos
            if t % 50 == 0:
                fala('  ordem 3: condição %d de %d, %d avaliadas, %.0f s' % (t, K, c.avaliadas, time.time() - t0))
        fala('ordem 3: %d avaliadas, %.0f s' % (c.avaliadas, time.time() - t0))
    if ordem_max >= 4 and atomos4 is not None:
        R4 = R[:rep4]
        c = out[4] = Conta(len(R4))
        c.nmin = nmin[4]
        I = np.sort(np.asarray(atomos4))
        for ia, t in enumerate(I):
            for ib in range(ia + 1, len(I)):
                a = I[ib]
                if not dif[t, a]:
                    continue
                r = X[:, t] & X[:, a]
                if r.sum() < nmin[4]:
                    continue
                j = I[ib + 1:]
                j = j[dif[t, j] & dif[a, j]]
                if len(j) < 2:
                    continue
                B = A[np.ix_(r, j)]
                s = B.sum(0) >= nmin[4]
                if s.sum() < 2:
                    continue
                j, B = j[s], B[:, s]
                ok = np.triu(np.ones((len(j), len(j)), bool), 1) & dif[np.ix_(j, j)]
                sub = Conta(len(R4))
                sub.nmin = nmin[4]
                sub.junta(4, (t, a), _prod(B, D[r]), _prod(B, E[r]), _prod(B, V[r]), [_prod(B, q[r]) for q in R4], ok, zmin)
                for o, k, q, nn, z in sub.guardadas:
                    q[:, 2], q[:, 3] = j[q[:, 2]], j[q[:, 3]]
                    c.guardadas.append((o, k, q, nn, z))
                c.hist += sub.hist
                c.max = np.maximum(c.max, sub.max)
                c.avaliadas += sub.avaliadas
                c.sem_jogos += sub.sem_jogos
            if ia % 20 == 0:
                fala('  ordem 4: condição %d de %d, %d avaliadas, %.0f s' % (ia, len(I), c.avaliadas, time.time() - t0))
            if tempo_max and time.time() - t0 > tempo_max:
                fala('  ordem 4: parada ao fim do tempo previsto, na condição %d de %d' % (ia, len(I)))
                break
        fala('ordem 4: %d avaliadas, %.0f s' % (c.avaliadas, time.time() - t0))
    return out


def juntar(C):
    """Combinações guardadas de todas as ordens: (ordem, alvo, condições (n, 4), n, z)."""
    g = [x for c in C.values() for x in c.guardadas]
    return tuple(np.concatenate([x[i] for x in g]) for i in range(5)) if g else None


# ---------------------------------------------------------------------------------------------- mundo do acaso
def sortear(rng, lam, sup, g=11):
    """Um resultado por jogo, tirado da matriz de golos do mercado."""
    import nucleo as n
    ok = np.isfinite(lam) & np.isfinite(sup) & (lam - np.abs(sup) > .03)
    s = np.where(ok, sup, 0)
    la = np.where(ok, lam, 2.6)
    M = n.matriz((la + s) / 2, (la - s) / 2).reshape(len(la), -1)
    c = M.cumsum(1)
    i = (c < rng.random(len(la))[:, None]).sum(1).clip(0, g * g - 1)
    return i // g, i % g, M


def acaso_resultado(rng, A, nomes, lam, sup, rep):
    """Resíduos num mundo em que o preço está certo. A probabilidade é a da própria matriz, para a média ser exactamente zero."""
    import nucleo as n
    G = 11
    hg, ag = (x.ravel() for x in np.meshgrid(range(G), range(G), indexing='ij'))
    J = len(lam)
    sorteios = []
    M = None
    for _ in range(rep):
        a, b, M = sortear(rng, lam, sup)
        sorteios.append(a * G + b)
    out = np.zeros((rep, J, len(nomes)), np.float32)
    for k, nome in enumerate(nomes):
        a = A[nome]
        fam, lado, L = a['fam'], a['lado'], a['L']
        for f in np.unique(fam):
            for l_ in np.unique(lado):
                u = (fam == f) & (lado == l_)
                Ls = np.unique(np.nan_to_num(L[u], nan=-99))
                for x in Ls:
                    m = u & (np.nan_to_num(L, nan=-99) == x)
                    fr = n.fraccao(f, x, l_, hg.astype(float), ag.astype(float))
                    w, d = M[m] @ np.clip(fr, 0, None), M[m] @ np.clip(-fr, 0, None)
                    p = w / np.maximum(w + d, 1e-12)
                    for r in range(rep):
                        out[r, m, k] = n.residuo(fr[sorteios[r][m]], p)
    return out
