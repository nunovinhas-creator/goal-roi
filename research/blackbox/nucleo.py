"""Contas comuns do Black Box: margem, golos esperados, liquidação em vector e estatística. Só numpy/scipy.

Convenções
  odd         odd decimal tal como foi recolhida
  p           probabilidade justa (sem margem) do lado apostado; com devoluções, p = P(ganha) / (P(ganha) + P(perde))
  fracção     resultado da aposta: 1 ganha, 0,5 meia ganha, 0 devolvida, -0,5 meia perdida, -1 perdida
  resíduo     fracção ganha × (1 - p) - fracção perdida × p. Média zero se a odd justa estiver certa.
"""
import numpy as np
from scipy.stats import norm

EPS = 1e-12


# ------------------------------------------------------------------------------------------------ margem
def potencia(odds):
    """Probabilidades sem margem pelo método da potência: soma(r^k) = 1, r = 1/odd. odds: (n, k); nan se faltar algum lado."""
    o = np.asarray(odds, float)
    r = 1 / np.where(o > 1, o, np.nan)
    ok = np.isfinite(r).all(1)
    p = np.full(o.shape, np.nan)
    if ok.any():
        x = r[ok]
        lr = np.log(x)
        k = np.ones(len(x))
        for _ in range(60):
            q = np.exp(k[:, None] * lr)
            f, g = q.sum(1) - 1, (q * lr).sum(1)
            k = np.clip(k - f / g, .2, 10)
        q = np.exp(k[:, None] * lr)
        p[ok] = q / q.sum(1, keepdims=True)
    return p


def proporcional(odds):
    r = 1 / np.asarray(odds, float)
    return r / r.sum(1, keepdims=True)


def margem(odds):
    return (1 / np.asarray(odds, float)).sum(1) - 1


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def expit(x):
    return 1 / (1 + np.exp(-x))


# ------------------------------------------------------------------------------------------- golos (Poisson)
MAXG = 15
_K = np.arange(MAXG + 1)
_LF = np.cumsum(np.r_[0, np.log(np.arange(1, MAXG + 1))])
LAM = np.linspace(.02, 10, 4000)
_PM = np.exp(_K[None] * np.log(LAM)[:, None] - LAM[:, None] - _LF[None])


def partes(linha):
    q = round(float(linha) * 4)
    return (linha - .25, linha + .25) if q % 2 else (float(linha),)


def _tab_over(linha):
    w = np.mean([(_PM * (_K > x)).sum(1) for x in partes(linha)], 0)
    d = np.mean([(_PM * (_K < x)).sum(1) for x in partes(linha)], 0)
    return w / (w + d)


_TAB = {}


def lam_de(p, linha):
    """Golos esperados (Poisson) que dão a probabilidade justa `p` de Over na linha. Vectorial em p e linha."""
    p, linha = np.broadcast_arrays(np.asarray(p, float), np.asarray(linha, float))
    out = np.full(p.shape, np.nan)
    for L in np.unique(linha[np.isfinite(linha) & np.isfinite(p)]):
        t = _TAB.setdefault(float(L), _tab_over(float(L)))
        m = (linha == L) & np.isfinite(p)
        out[m] = np.interp(p[m], t, LAM)
    return out


def p_over(lam, linha):
    t = _TAB.setdefault(float(linha), _tab_over(float(linha)))
    return np.interp(lam, LAM, t)


RHO = -.05


def matriz(lh, la, rho=RHO, g=11):
    """P(golos casa = i, golos fora = j), (n, g, g), Dixon-Coles."""
    k = np.arange(g)
    a = np.exp(k[None] * np.log(lh)[:, None] - lh[:, None] - _LF[None, :g])
    b = np.exp(k[None] * np.log(la)[:, None] - la[:, None] - _LF[None, :g])
    M = a[:, :, None] * b[:, None, :]
    M[:, 0, 0] *= 1 - lh * la * rho
    M[:, 0, 1] *= 1 + lh * rho
    M[:, 1, 0] *= 1 + la * rho
    M[:, 1, 1] *= 1 - rho
    M = np.clip(M, 0, None)
    return M / M.sum((1, 2), keepdims=True)


_D = np.subtract.outer(np.arange(11), np.arange(11))
_S = np.add.outer(np.arange(11), np.arange(11))


def vantagem_de(total, alvo, tipo, linha=None, it=26):
    """Vantagem da casa em golos que reproduz `alvo` com `total` golos esperados.
    tipo 'ml': alvo = P(casa) / (P(casa) + P(fora));  tipo 'ah': alvo = probabilidade justa da casa na linha (handicap da casa)."""
    total, alvo = np.asarray(total, float), np.asarray(alvo, float)
    out = np.full(total.shape, np.nan)
    ok = np.isfinite(total) & np.isfinite(alvo) & (alvo > 0) & (alvo < 1)
    if tipo == 'ah':
        linha = np.asarray(linha, float)
        ok &= np.isfinite(linha)
    if not ok.any():
        return out
    t, y = total[ok], alvo[ok]
    a, b = -t + .04, t - .04
    if tipo == 'ah':
        L = linha[ok]
        q = np.round(L * 4).astype(int) % 2 != 0
        L1, L2 = np.where(q, L - .25, L), np.where(q, L + .25, L)
    for _ in range(it):
        m = (a + b) / 2
        M = matriz((t + m) / 2, (t - m) / 2)
        if tipo == 'ml':
            w, d = (M * (_D > 0)).sum((1, 2)), (M * (_D < 0)).sum((1, 2))
        else:
            w = d = 0
            for x in (L1, L2):
                z = _D[None] + x[:, None, None]
                w, d = w + (M * (z > 1e-9)).sum((1, 2)), d + (M * (z < -1e-9)).sum((1, 2))
        v = w / (w + d)
        a, b = np.where(v < y, m, a), np.where(v < y, b, m)
    out[ok] = (a + b) / 2
    return out


# ---------------------------------------------------------------------------------------------- liquidação
def fraccao(fam, linha, lado, hg, ag):
    """Fracção ganha/perdida de uma aposta, em vector. Igual a scripts/markets.settle (ver testes)."""
    hg, ag = np.asarray(hg, float), np.asarray(ag, float)
    if fam == 'ml':
        w = {'home': hg > ag, 'draw': hg == ag, 'away': ag > hg}[lado]
        return np.where(np.isfinite(hg) & np.isfinite(ag), np.where(w, 1., -1.), np.nan)
    linha = np.broadcast_to(np.asarray(linha, float), hg.shape)
    if fam == 'ah':
        d = hg - ag + linha if lado == 'home' else ag - hg - linha
    else:
        g = hg + ag if fam == 'tot' else hg if fam in ('tt_home',) else ag
        d = g - linha if lado == 'over' else linha - g
    q = np.round(np.nan_to_num(linha) * 4).astype(int) % 2 != 0
    f = np.where(q, (np.sign(d - .25) + np.sign(d + .25)) / 2, np.sign(d))
    return np.where(np.isfinite(d), f, np.nan)


def lucro(fr, odd):
    return np.where(fr > 0, fr * (odd - 1), fr)


def residuo(fr, p):
    return np.where(fr > 0, fr * (1 - p), fr * p)


# --------------------------------------------------------------------------------------------- estatística
def bh(p, q=.1):
    """Benjamini-Hochberg: máscara dos rejeitados e valores p ajustados."""
    p = np.asarray(p, float)
    n = len(p)
    if not n:
        return np.zeros(0, bool), p
    i = np.argsort(p)
    a = p[i] * n / np.arange(1, n + 1)
    a = np.minimum.accumulate(a[::-1])[::-1]
    out = np.empty(n)
    out[i] = np.clip(a, 0, 1)
    return out <= q, out


def holm(p, a=.05):
    p = np.asarray(p, float)
    n = len(p)
    if not n:
        return np.zeros(0, bool), p
    i = np.argsort(p)
    x = np.maximum.accumulate(p[i] * (n - np.arange(n)))
    out = np.empty(n)
    out[i] = np.clip(x, 0, 1)
    return out <= a, out


def ic_dias(v, dia, B=4000, nivel=.95, semente=11, peso=None):
    """Média e intervalo por reamostragem de dias inteiros (os jogos do mesmo dia não são independentes)."""
    v = np.asarray(v, float)
    m = np.isfinite(v)
    v, d = v[m], np.asarray(dia)[m]
    if not len(v):
        return np.nan, np.nan, np.nan
    w = np.ones(len(v)) if peso is None else np.asarray(peso, float)[m]
    _, g = np.unique(d, return_inverse=True)
    k = g.max() + 1
    s, n = np.bincount(g, v * w, k), np.bincount(g, w, k)
    r = np.random.default_rng(semente)
    c = r.multinomial(k, np.ones(k) / k, B)
    x = (c @ s) / np.maximum(c @ n, EPS)
    a = (1 - nivel) / 2 * 100
    return s.sum() / n.sum(), *np.percentile(x, [a, 100 - a])


def ep_dias(v, dia):
    """Erro-padrão da média com agrupamento por dia."""
    v = np.asarray(v, float)
    m = np.isfinite(v)
    v, d = v[m], np.asarray(dia)[m]
    if len(v) < 2:
        return np.nan
    _, g = np.unique(d, return_inverse=True)
    s = np.bincount(g, v - v.mean())
    return np.sqrt((s ** 2).sum()) / len(v)


def p_unilateral(z):
    return norm.sf(z)


def queda_maxima(lucros):
    b = np.cumsum(lucros)
    pico = np.maximum.accumulate(np.r_[0, b])
    return float((pico - np.r_[0, b]).max()) if len(b) else 0.
