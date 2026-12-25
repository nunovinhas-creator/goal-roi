"""Walk-forward, medidas e veredicto dos portões P1 e P2. Usa numpy, que fica limitado a este ficheiro.

    python3 -m team_stats.backtest afinar  --dados PASTA        # só lê as épocas de desenvolvimento -> parametros.json
    python3 -m team_stats.backtest p1      --dados PASTA        # teste histórico, uma vez -> resultados/p1.json
    python3 -m team_stats.backtest p2      --dados PASTA        # xG contra remates, uma vez -> resultados/p2.json

PASTA tem <época>/<divisão>.csv do Football-Data. Os dados não entram no repositório; os resultados são só agregados.
Cada jogo é previsto apenas com jogos até ao seu corte (provider.corte). Se protocol.json mudar, nada corre.
"""
import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path

import numpy as np

from . import compare, model, probabilidades, provider

AQUI = Path(__file__).resolve().parent
PROTOCOLO_SHA = '33743461bb52c5c0b3d9da398d89c49fe15379aaa3e56b0e9d8d8c66888b3fb9'
FORMAS = ('t10', 't5', 'v10')                 # últimos 10, últimos 5, últimos 10 em casa (casa) ou fora (fora)


class Parar(Exception):
    pass


def protocolo(verificar=True):
    b = (AQUI / 'protocol.json').read_bytes()
    if verificar and hashlib.sha256(b).hexdigest() != PROTOCOLO_SHA:
        raise Parar('protocol.json mudou: um protocolo novo exige jogos novos')
    return json.loads(b)


# ------------------------------------------------------------------------------------------------ força das equipas

def ajustar_np(ci, fi, gc, gf, w, a0, d0, kappa, ini=None, voltas=50, tol=1e-9):
    """A mesma conta de model.ajustar, por Newton. Equipas em índices. -> (m, h, a, d)."""
    n = len(a0)
    m, h, a, d = ini if ini is not None else (0.2, model.H0, a0.copy(), d0.copy())
    bc = lambda i, v: np.bincount(i, v, n)
    for _ in range(voltas):
        lc, lf = w * np.exp(m + h + a[ci] - d[fi]), w * np.exp(m + a[fi] - d[ci])
        rc, rf = w * gc - lc, w * gf - lf
        g = np.concatenate(([rc.sum() + rf.sum(), rc.sum() - model.KH * (h - model.H0)],
                            bc(ci, rc) + bc(fi, rf) - kappa * (a - a0), -bc(fi, rc) - bc(ci, rf) - kappa * (d - d0)))
        H = np.zeros((2 + 2 * n, 2 + 2 * n))
        A, D = slice(2, 2 + n), slice(2 + n, 2 + 2 * n)
        ac, df = bc(ci, lc), bc(fi, lc)
        at, de = ac + bc(fi, lf), df + bc(ci, lf)
        H[0, 0], H[0, 1], H[1, 1] = lc.sum() + lf.sum(), lc.sum(), lc.sum() + model.KH
        H[0, A], H[0, D], H[1, A], H[1, D] = at, -de, ac, -df
        H[A, D] = -(np.bincount(ci * n + fi, lc, n * n) + np.bincount(fi * n + ci, lf, n * n)).reshape(n, n)
        H = np.triu(H, 1) + np.triu(H, 1).T + np.diag(np.concatenate(([H[0, 0], H[1, 1]], at + kappa, de + kappa)))
        p = np.linalg.solve(H, g)
        maior = np.abs(p).max()
        if maior > 1:
            p /= maior
        m, h, a, d = m + p[0], h + p[1], a + p[A], d + p[D]
        if maior < tol:
            break
    return m, h, a, d


def origem(div, equipa, anterior):
    """De onde vem uma equipa que não estava na divisão na época passada: 'cima', 'baixo' ou None se não há época passada."""
    if not anterior.get(div):
        return None
    alto = provider.ACIMA.get(div)
    return 'cima' if alto and equipa in anterior.get(alto, ()) else 'baixo'


def prever(dados, epocas, w, kappa, delta, indicador='enquadrados'):
    """Percorre as épocas por ordem e devolve, por jogo, o que se sabia no corte.

    base = (log λ da época, casa e fora); media = o mesmo só com o nível da liga; soma[f] = (prod, esp) para ataque e defesa das duas
    equipas em cada janela de FORMAS; soma0[f] = o mesmo com o esperado da média da liga (versões B e C)."""
    divisoes = sorted({d for d, _ in dados})
    novos = {'cima': [], 'baixo': []}
    anterior, out = {}, []
    for k, e in enumerate(epocas):
        partida = {o: tuple(np.mean(v, 0)) if v else (0.0, 0.0) for o, v in novos.items()}
        juntar, agora = {'cima': [], 'baixo': []}, {}
        for div in divisoes:
            J = dados[(div, e)]
            P = dados.get((div, epocas[k - 1]), []) if k else []
            equipas = {q for j in J for q in (j['casa'], j['fora'])}
            agora[div] = equipas
            todas = sorted(equipas | {q for j in P for q in (j['casa'], j['fora'])})
            ix = {q: i for i, q in enumerate(todas)}
            org = {q: origem(div, q, anterior) if q not in anterior.get(div, ()) else None for q in equipas}
            a0, d0 = np.zeros(len(todas)), np.zeros(len(todas))
            for q, o in org.items():
                if o:
                    a0[ix[q]], d0[ix[q]] = partida[o]
            T = P + J
            ci, fi = np.array([ix[j['casa']] for j in T]), np.array([ix[j['fora']] for j in T])
            G = np.array([j['golos'] for j in T], float)
            S = np.array([j['enquadrados'] or (np.nan, np.nan) for j in T], float)
            X = np.array([j['xg'] or (np.nan, np.nan) for j in T], float) if indicador == 'xg' else np.full_like(G, np.nan)
            ps = np.where(np.arange(len(T)) < len(P), delta, 1.0)
            tem = np.isfinite(S[:, 0])
            datas = np.array([j['data'].toordinal() for j in T])

            def ef(ate):
                c = ps[:ate][tem[:ate]]
                conv = (c * G[:ate][tem[:ate]].sum(1)).sum() / max((c * S[:ate][tem[:ate]].sum(1)).sum(), 1e-9)
                u = np.where(np.isfinite(X[:ate]), X[:ate], conv * S[:ate])
                return np.where(np.isfinite(u), (1 - w) * G[:ate] + w * u, G[:ate]) if w else G[:ate]

            jogos_de = {q: [] for q in equipas}
            ini, feito, pos = None, None, len(P)
            for n, j in enumerate(J):
                c = j['corte'].toordinal()
                if c != feito:
                    feito = c
                    ate = len(P) + int(np.searchsorted(datas[len(P):], c, 'right'))
                    while pos < ate:
                        jogos_de[T[pos]['casa']].append((pos, 0))
                        jogos_de[T[pos]['fora']].append((pos, 1))
                        pos += 1
                    if ate:
                        g = ef(ate)
                        ini = ajustar_np(ci[:ate], fi[:ate], g[:, 0], g[:, 1], ps[:ate], a0, d0, kappa, ini)
                        m, h, a, d = ini
                        E = np.stack([np.exp(m + h + a[ci[:ate]] - d[fi[:ate]]), np.exp(m + a[fi[:ate]] - d[ci[:ate]])], 1)
                        M0 = (math.exp(m + h), math.exp(m))
                if not ate:
                    continue
                hc, hf = jogos_de[j['casa']], jogos_de[j['fora']]
                som, som0 = {}, {}
                for f, L in (('t10', (hc[-10:], hf[-10:])), ('t5', (hc[-5:], hf[-5:])),
                             ('v10', ([x for x in hc if x[1] == 0][-10:], [x for x in hf if x[1] == 1][-10:]))):
                    v, v0 = [], []
                    for lado in L:
                        for quem in (0, 1):                      # 0 = produzido (ataque), 1 = sofrido (defesa)
                            v.append((sum(g[i, s ^ quem] for i, s in lado), sum(E[i, s ^ quem] for i, s in lado)))
                            v0.append((v[-1][0], sum(M0[s ^ quem] for _, s in lado)))
                    som[f], som0[f] = v, v0
                i, q = ix[j['casa']], ix[j['fora']]
                out.append({'j': j, 'n': min(len(hc), len(hf)), 'base': (m + h + a[i] - d[q], m + a[q] - d[i]), 'media': (m + h, m), 'soma': som, 'soma0': som0})
            if len(T):                                            # força final, para o ponto de partida das equipas novas na época seguinte
                g = ef(len(T))
                _, _, a, d = ajustar_np(ci, fi, g[:, 0], g[:, 1], ps, a0, d0, kappa, ini)
                for q, o in org.items():
                    if o:
                        juntar[o].append((a[ix[q]], d[ix[q]]))
        for o in novos:
            novos[o] += juntar[o]
        anterior = agora
    return Linhas(out)


class Linhas:
    """As previsões em colunas."""
    def __init__(self, L):
        self.j = [x['j'] for x in L]
        self.n = np.array([x['n'] for x in L])
        self.epoca = np.array([j['epoca'] for j in self.j])
        self.div = np.array([j['div'] for j in self.j])
        self.golos = np.array([j['golos'] for j in self.j], float)
        self.semana = np.array(['%d-%02d' % j['data'].isocalendar()[:2] for j in self.j])
        self.base, self.media = np.array([x['base'] for x in L]), np.array([x['media'] for x in L])
        self.soma = {f: np.array([x['soma'][f] for x in L]) for f in FORMAS}
        self.soma0 = {f: np.array([x['soma0'][f] for x in L]) for f in FORMAS}

    def forma(self, f, k, zero=False):
        """(efeito em log λ_casa, efeito em log λ_fora): ataque de um lado + o que o outro lado sofre a mais."""
        s = (self.soma0 if zero else self.soma)[f]              # ordem: casa ataque, casa defesa, fora ataque, fora defesa
        z = np.log((k + s[:, :, 0]) / (k + s[:, :, 1]))
        return np.stack([z[:, 0] + z[:, 3], z[:, 2] + z[:, 1]], 1)

    def lam(self, v, par):
        """Golos esperados (n×2) na versão v."""
        if v == 'A':
            return np.exp(self.base)
        p = par[v]
        f = 't%d' % p['n']
        if v in 'BC':
            return np.exp(self.media + p['beta'] * self.forma(f, p['k'], True))
        z = self.base + p['beta'] * self.forma(f, p['k'])
        return np.exp(z + p['beta_v'] * self.forma('v10', p['k_v'])) if v == 'F' else np.exp(z)

    def odds(self, fonte, mercado):
        n = {'1x2': 3, '1x2_f': 3}.get(mercado, 2)
        return np.array([j['odds'][fonte].get(mercado) or (np.nan,) * n for j in self.j], float)


def verosimilhanca(lam, golos):
    """Log-verosimilhança de Poisson por jogo, sem a constante log(g!)."""
    return (golos * np.log(lam) - lam).sum(1)


# --------------------------------------------------------------------------------------------- matriz de resultados

def _tau(lam, rho):
    lc, lf = lam[:, 0], lam[:, 1]
    r = np.clip(rho, np.maximum(model.RHO[0], -0.999 / np.maximum(lc, lf)), np.minimum(model.RHO[1], 0.999 / np.maximum(1.0, lc * lf)))
    return 1 - lc * lf * r, 1 + lc * r, 1 + lf * r, 1 - r          # 0-0, 0-1, 1-0, 1-1


def matrizes(lam, rho):
    n = model.MAX_GOLOS + 1
    fact = np.cumprod(np.concatenate(([1.0], np.arange(1, n))))
    p = np.exp(-lam[:, :, None]) * lam[:, :, None] ** np.arange(n) / fact
    M = p[:, 0, :, None] * p[:, 1, None, :]
    for (x, y), t in zip(((0, 0), (0, 1), (1, 0), (1, 1)), _tau(lam, rho)):
        M[:, x, y] *= t
    return M / M.sum((1, 2), keepdims=True)


def mercados(lam, rho):
    """{'1x2': n×3, 'ou': n×2 (mais, menos de 2,5)} da mesma matriz."""
    M = matrizes(lam, rho)
    x, y = np.indices(M.shape[1:])
    s = lambda c: M[:, c].sum(1)
    return {'1x2': np.stack([s(x > y), s(x == y), s(x < y)], 1), 'ou': np.stack([s(x + y > 2), s(x + y < 3)], 1)}


def estimar_rho(lam, golos):
    """ρ de máxima verosimilhança, por secção dourada."""
    x, y = golos[:, 0], golos[:, 1]
    casos = [(x == 0) & (y == 0), (x == 0) & (y == 1), (x == 1) & (y == 0), (x == 1) & (y == 1)]
    f = lambda r: -sum(np.log(t[c]).sum() for t, c in zip([np.broadcast_to(t, len(x)) for t in _tau(lam, r)], casos))
    a, b = model.RHO
    g = (math.sqrt(5) - 1) / 2
    for _ in range(60):
        u, v = b - g * (b - a), a + g * (b - a)
        a, b = (a, v) if f(u) < f(v) else (u, b)
    return (a + b) / 2


# ------------------------------------------------------------------------------------------ combinação com o mercado

def desenho(p_pin, p_mod=None):
    """Utilidades lineares: colunas α (todas menos a de referência), b·log p_pin e, com modelo, c·(log p_mod - log p_pin)."""
    n, k = p_pin.shape
    lp = np.log(np.clip(p_pin, compare.EPS, 1))
    ref = 1                                                       # empate no 1X2; «menos» no mais/menos
    al = [np.tile(np.eye(k)[i], (n, 1)) for i in range(k) if i != ref]
    cols = al + [lp] + ([np.log(np.clip(p_mod, compare.EPS, 1)) - lp] if p_mod is not None else [])
    return np.stack(cols, 2)


def ajustar_escolha(X, y, voltas=50):
    """Logit multinomial por Newton; X = n×k×p, y = índice do que aconteceu. -> coeficientes."""
    b = np.zeros(X.shape[2])
    b[X.shape[1] - 1] = 1.0
    for _ in range(voltas):
        P = aplicar(X, b)
        m = np.einsum('nkp,nk->np', X, P)
        g = (X[np.arange(len(y)), y] - m).sum(0)
        H = np.einsum('nkp,nk,nkq->pq', X, P, X) - m.T @ m
        s = np.linalg.solve(H + 1e-10 * np.eye(len(b)), g)
        b = b + s
        if np.abs(s).max() < 1e-10:
            break
    return b


def aplicar(X, b):
    z = X @ b
    e = np.exp(z - z.max(1, keepdims=True))
    return e / e.sum(1, keepdims=True)


def perda(P, y):
    return -np.log(np.clip(P[np.arange(len(y)), y], 1e-12, 1))


# --------------------------------------------------------------------------------------------------------- incerteza

def t_critico(gl, p=0.975):
    """Quantil da t de Student (Cornish-Fisher), suficiente para gl >= 8."""
    z = statistics.NormalDist().inv_cdf(p)
    return z + (z**3 + z) / (4 * gl) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * gl**2) + (3 * z**7 + 19 * z**5 + 17 * z**3 - 15 * z) / (384 * gl**3)


def por_semana(v, semana, reps, semente, alfa=0.025):
    """Média e limite inferior unilateral por reamostragem de semanas inteiras; p = fracção de reamostras com média <= 0."""
    v = np.asarray(v, float)
    if not len(v):
        return {'n': 0, 'media': None, 'inferior': None, 'superior': None, 'p': None}
    _, i = np.unique(semana, return_inverse=True)
    s, c = np.bincount(i, v), np.bincount(i).astype(float)
    r = np.random.default_rng(semente)
    med = []
    for a in range(0, reps, 1000):
        k = r.integers(0, len(s), (min(1000, reps - a), len(s)))
        med.append(s[k].sum(1) / c[k].sum(1))
    med = np.concatenate(med)
    return {'n': int(len(v)), 'semanas': int(len(s)), 'media': float(v.mean()), 'inferior': float(np.quantile(med, alfa)),
            'superior': float(np.quantile(med, 1 - alfa)), 'p': float((1 + (med <= 0).sum()) / (reps + 1))}


def regressao(y, X, semana):
    """Mínimos quadrados com constante e erros agrupados por semana. -> [(coef, inferior, superior, t)] sem a constante."""
    X = np.column_stack([np.ones(len(y)), X])
    B = np.linalg.inv(X.T @ X)
    b = B @ X.T @ y
    _, i = np.unique(semana, return_inverse=True)
    G = i.max() + 1
    S = np.zeros((G, X.shape[1]))
    np.add.at(S, i, X * (y - X @ b)[:, None])
    V = B @ S.T @ S @ B * G / (G - 1) * (len(y) - 1) / (len(y) - X.shape[1])
    e, q = np.sqrt(np.diag(V)), t_critico(G - 1)
    return [(float(c), float(c - q * s), float(c + q * s), float(c / s)) for c, s in zip(b[1:], e[1:])]


def direccao(P):
    """Uma medida por mercado: logit do «mais» ou log(casa/fora)."""
    return np.log(P[:, 0]) - np.log(P[:, -1])


# --------------------------------------------------------------------------------------------------------------- P1

def quem(golos, mercado):
    d = golos[:, 0] - golos[:, 1]
    return np.where(d > 0, 0, np.where(d == 0, 1, 2)) if mercado == '1x2' else np.where(golos.sum(1) > 2, 0, 1)


def justas(o):
    inv = 1 / o
    return inv / inv.sum(1, keepdims=True)


def walk(L, lam_treino, mercado, fonte, treino, teste, valido):
    """Combinação época a época, só com épocas anteriores. lam_treino(época) -> probabilidades do modelo com o ρ dessa época."""
    pin = justas(L.odds(fonte, mercado))
    y = quem(L.golos, mercado)
    R = {'ref': np.full(pin.shape, np.nan), 'comb': np.full(pin.shape, np.nan), 'mod': np.full(pin.shape, np.nan), 'pin': pin, 'y': y, 'coef': {}}
    mod = np.full(pin.shape, np.nan)
    for e in treino + teste:
        k = L.epoca == e
        mod[k] = lam_treino(e)[mercado][k]
    R['mod'] = mod
    for e in teste:
        antes = [x for x in treino + teste if x < e]
        tr, te = valido & np.isin(L.epoca, antes), valido & (L.epoca == e)
        for nome, X in (('ref', desenho(pin)), ('comb', desenho(pin, mod))):
            b = ajustar_escolha(X[tr], y[tr])
            R[nome][te] = aplicar(X[te], b)
            R['coef'].setdefault(nome, {})[e] = [round(float(v), 4) for v in b]
    return R


def apostas(P, odds, fecho, y, ev_min, odd_min):
    """Uma selecção por jogo: a de maior EV que cumpra os mínimos. -> (índices dos jogos, selecção, lucro, CLV líquido)."""
    E = np.where(odds >= odd_min, P * odds - 1, -np.inf)
    E = np.where(np.isfinite(odds), E, -np.inf)
    s = E.argmax(1)
    i = np.where(E.max(1) >= ev_min)[0]
    s = s[i]
    o = odds[i, s]
    return i, s, np.where(y[i] == s, o - 1, -1.0), o * fecho[i, s] - 1


def drawdown(lucro):
    c = np.concatenate(([0.0], np.cumsum(lucro)))
    return float((np.maximum.accumulate(c) - c).max())


def economia(nome, P, odds, fecho, y, L, idx, pr):
    ec = pr['p1']['economia']
    i, s, luc, clv = apostas(P, odds, fecho, y, ec['ev_min'], ec['odd_min'])
    sem = L.semana[idx][i]
    ordem = np.argsort([L.j[k]['data'].toordinal() for k in idx[i]], kind='stable')
    c = por_semana(clv, sem, pr['reamostras'], pr['semente'], 0.05)
    return {'nome': nome, 'apostas': int(len(i)), 'por_seleccao': np.bincount(s, minlength=odds.shape[1]).tolist() if len(i) else [],
            'odd_media': float(odds[i, s].mean()) if len(i) else None, 'clv_liquido': c, 'roi': por_semana(luc, sem, pr['reamostras'], pr['semente'], 0.025),
            'drawdown_unidades': drawdown(luc[ordem]) if len(i) else None,
            'positivo': bool(len(i) >= ec['minimo_apostas'] and c['inferior'] > 0)}


def calibracao(P, y):
    p, a = P.ravel(), (np.arange(P.shape[1])[None] == y[:, None]).ravel()
    out = []
    for x in np.arange(0, 1, .1):
        k = (p >= x) & (p < x + .1)
        if k.sum() >= 50:
            out.append({'faixa': '%d-%d' % (100 * x + .5, 100 * x + 10.5), 'n': int(k.sum()), 'prevista': float(p[k].mean()), 'observada': float(a[k].mean())})
    return out


def rhos(L, lam, epocas, minimo):
    """ρ de cada época, estimado só com as anteriores."""
    out = {}
    for e in epocas:
        k = (L.epoca < e) & (L.n >= minimo)
        out[e] = estimar_rho(lam[k], L.golos[k])
    return out


def avaliar_versao(L, v, par, pr, mercado, valido, fonte='pin'):
    lam = L.lam(v, par)
    tr, te = pr['epocas']['desenvolvimento'], pr['epocas']['teste_p1']
    rh = rhos(L, lam, tr + te, pr['minimo_jogos'])
    cache = {e: mercados(lam, r) for e, r in rh.items()}
    R = walk(L, lambda e: cache[e], mercado, fonte, tr, te, valido)
    R['rho'] = {e: round(r, 4) for e, r in rh.items()}
    return R


def p1_mercado(L, v, par, pr, mercado, completo=True):
    te = pr['epocas']['teste_p1']
    o, of = L.odds('pin', mercado), L.odds('pin', mercado + '_f')
    valido = (L.n >= pr['minimo_jogos']) & np.isfinite(o).all(1) & np.isfinite(of).all(1)
    R = avaliar_versao(L, v, par, pr, mercado, valido)
    k = np.where(valido & np.isin(L.epoca, te))[0]
    y, g = R['y'][k], perda(R['ref'][k], R['y'][k]) - perda(R['comb'][k], R['y'][k])
    b = lambda m: por_semana(g[m], L.semana[k][m], pr['reamostras'], pr['semente'])
    todos = np.ones(len(k), bool)
    out = {'versao': v, 'mercado': mercado, 'ganho': b(todos)}
    if not completo:
        return out
    ep = L.epoca[k]
    fecho = justas(of)[k]
    D, Z = direccao(R['mod'][k]) - direccao(R['pin'][k]), direccao(R['pin'][k])
    mv = direccao(fecho) - Z
    mov = regressao(mv, np.column_stack([D, Z]), L.semana[k])[0]
    por_epoca = {e: b(ep == e) for e in te}
    sem = b(ep != pr['p1']['epoca_a_parte'])
    crit = {'1_ganho': out['ganho']['inferior'] > 0, '2_epocas': sum(x['media'] > 0 for x in por_epoca.values()) >= 2,
            '3_sem_epoca_a_parte': sem['media'] > 0, '4_movimento': mov[1] > 0}
    out.update(por_epoca=por_epoca, sem_epoca_a_parte=sem, movimento={'coef': mov[0], 'inferior': mov[1], 'superior': mov[2], 't': mov[3]},
               criterios={c: bool(x) for c, x in crit.items()}, passa=bool(all(crit.values())), coeficientes=R['coef'], rho=R['rho'],
               log_loss={n: float(perda(P, y).mean()) for n, P in (('pinnacle', R['pin'][k]), ('referencia', R['ref'][k]), ('combinacao', R['comb'][k]),
                                                                    ('modelo_so', R['mod'][k]), ('pinnacle_fecho', fecho))},
               brier={n: float(((P - np.eye(P.shape[1])[y]) ** 2).sum(1).mean()) for n, P in (('pinnacle', R['pin'][k]), ('combinacao', R['comb'][k]), ('modelo_so', R['mod'][k]))},
               calibracao=calibracao(R['comb'][k], y),
               por_liga={d: {'n': int((L.div[k] == d).sum()), 'ganho': float(g[L.div[k] == d].mean())} for d in sorted(set(L.div[k]))},
               economia=[economia('combinação, odd Pinnacle', R['comb'][k], o[k], fecho, y, L, k, pr),
                         economia('referência sem modelo, odd Pinnacle', R['ref'][k], o[k], fecho, y, L, k, pr),
                         economia('só modelo, odd Pinnacle', R['mod'][k], o[k], fecho, y, L, k, pr)])
    if mercado == '1x2':
        x = L.odds('x1', '1x2')[k]
        q = (ep == '2425') & np.isfinite(x).all(1)
        out['economia'].append(economia('combinação, odd 1xBet 2024/25', R['comb'][k][q], x[q], fecho[q], y[q], L, k[q], pr))
        out['economia'].append(economia('referência sem modelo, odd 1xBet 2024/25', R['ref'][k][q], x[q], fecho[q], y[q], L, k[q], pr))
    return out


def handicap(L, par, pr):
    """Só descritivo: handicap principal, probabilidade do modelo sozinho, liquidação de scripts/markets.py."""
    te = pr['epocas']['teste_p1']
    o = L.odds('pin', 'ah')
    lam = L.lam('F', par)
    rh = rhos(L, lam, te, pr['minimo_jogos'])
    luc, sem = [], []
    for i in np.where((L.n >= pr['minimo_jogos']) & np.isfinite(o).all(1) & np.isin(L.epoca, te))[0]:
        h = L.j[i]['linha_ah']
        if h is None or abs(h) > 4:
            continue
        M = model.matriz(lam[i, 0], lam[i, 1], rh[L.epoca[i]])
        ks = ['ah|%g|home' % h, 'ah|%g|away' % h]
        e, s = max((probabilidades.ev(M, q, x), n) for n, (q, x) in enumerate(zip(ks, o[i])))
        if e >= pr['p1']['economia']['ev_min'] and o[i, s] >= pr['p1']['economia']['odd_min']:
            luc.append(probabilidades.markets.settle(ks[s], o[i, s], *map(int, L.golos[i])))
            sem.append(L.semana[i])
    return {'apostas': len(luc), 'roi': por_semana(luc, np.array(sem), pr['reamostras'], pr['semente'])}


def holm(ps):
    """p ajustados de Holm, pela ordem de entrada."""
    o = sorted(range(len(ps)), key=lambda i: ps[i])
    out, m = [0.0] * len(ps), 0.0
    for r, i in enumerate(o):
        m = max(m, min(1.0, (len(ps) - r) * ps[i]))
        out[i] = m
    return out


def p1(dados, par, pr):
    ep = pr['epocas']['arranque'] + pr['epocas']['desenvolvimento'] + pr['epocas']['teste_p1']
    L = prever(dados, ep, par['w'], par['kappa'], par['delta'])
    M = {m: p1_mercado(L, 'F', par, pr, m) for m in ('ou', '1x2')}
    sec = [p1_mercado(L, v, par, pr, m, False) for v in 'ABCDE' for m in ('ou', '1x2')]
    for s, p in zip(sec, holm([s['ganho']['p'] for s in sec])):
        s['p_holm'] = p
    k = (L.n >= pr['minimo_jogos']) & np.isin(L.epoca, pr['epocas']['teste_p1'])
    ver = {v: float(verosimilhanca(L.lam(v, par)[k], L.golos[k]).mean()) for v in 'ABCDEF'}
    passa = [m for m, r in M.items() if r['passa']]
    lucro = [m for m in passa if r_positivo(M[m])]
    return {'portao': 'P1', 'veredicto': 'PASSA' if lucro else 'INFORMATIVO' if passa else 'FALHA', 'mercados_que_passam': passa, 'mercados_com_clv_positivo': lucro,
            'principal': M, 'secundarias': sec, 'verosimilhanca_golos': ver, 'handicap_descritivo': handicap(L, par, pr), 'jogos_previstos': len(L.j)}


def r_positivo(r):
    return r['economia'][0]['positivo']


# --------------------------------------------------------------------------------------------------------------- P2

def p2(dados, par, pr):
    """xG contra remates, com os parâmetros de P1 e a Betfair Exchange como referência."""
    ep, alvo = pr['p2']['epocas'], pr['p2']['epocas'][-1]
    w = par['w'] or pr['p2']['w_se_zero']
    Ls = prever(dados, ep, par['w'], par['kappa'], par['delta'])
    Lx = prever(dados, ep, w, par['kappa'], par['delta'], 'xg')
    lam = {'remates': Ls.lam('F', par), 'xg': Lx.lam('F', par)}
    out = {'portao': 'P2', 'mercados': {}}
    base = (Ls.epoca == alvo) & (Ls.n >= pr['minimo_jogos'])
    for m in ('ou', '1x2'):
        o, of = Ls.odds('bfe', m), Ls.odds('bfe', m + '_f')
        k = np.where(base & np.isfinite(o).all(1) & np.isfinite(of).all(1))[0]
        P, F = justas(o)[k], justas(of)[k]
        Z, mv = direccao(P), direccao(F) - direccao(P)
        D = {n: direccao(mercados(v[k], par['rho_p2'])[m]) - Z for n, v in lam.items()}
        so = {n: regressao(mv, np.column_stack([d, Z]), Ls.semana[k])[0] for n, d in D.items()}
        ju = regressao(mv, np.column_stack([D['xg'], D['remates'], Z]), Ls.semana[k])
        y = quem(Ls.golos[k], m)
        ll = {n: perda(mercados(v[k], par['rho_p2'])[m], y) for n, v in lam.items()}
        c = lambda r: {'coef': r[0], 'inferior': r[1], 'superior': r[2], 't': r[3]}
        out['mercados'][m] = {'n': int(len(k)), 'semanas': int(len(set(Ls.semana[k]))), 'sozinho': {n: c(r) for n, r in so.items()},
                              'juntos': {'xg': c(ju[0]), 'remates': c(ju[1])},
                              'log_loss': {'betfair': float(perda(P, y).mean()), 'betfair_fecho': float(perda(F, y).mean()), **{n: float(v.mean()) for n, v in ll.items()}},
                              'ganho_xg_sobre_remates': por_semana(ll['remates'] - ll['xg'], Ls.semana[k], pr['reamostras'], pr['semente']),
                              'passa': bool(so['xg'][1] > 0 and ju[0][1] > 0)}
    k = base
    g = verosimilhanca(lam['xg'][k], Ls.golos[k]) - verosimilhanca(lam['remates'][k], Ls.golos[k])
    out['verosimilhanca_golos_xg_menos_remates'] = por_semana(g, Ls.semana[k], pr['reamostras'], pr['semente'])
    out['w_xg'] = w
    out['veredicto'] = 'PASSA' if any(x['passa'] for x in out['mercados'].values()) else 'FALHA'
    return out


# --------------------------------------------------------------------------------------------------------- afinação

def _passo1(a):
    dados, ep, dev, minimo, w, kappa, delta = a
    L = prever(dados, ep, w, kappa, delta)
    k = (L.n >= minimo) & np.isin(L.epoca, dev)
    return float(verosimilhanca(L.lam('A', {})[k], L.golos[k]).mean()), w, kappa, delta


def afinar(dados, pr, mapa=map):
    """Escolhe os parâmetros pela verosimilhança dos golos nas épocas de desenvolvimento. Nunca vê odds nem épocas de teste."""
    g, dev = pr['grelha'], pr['epocas']['desenvolvimento']
    ep = pr['epocas']['arranque'] + dev
    T = sorted(mapa(_passo1, [(dados, ep, dev, pr['minimo_jogos'], w, q, d) for w in g['w'] for q in g['kappa'] for d in g['delta']]), reverse=True)
    v, w, kappa, delta = T[0]
    par = {'w': w, 'kappa': kappa, 'delta': delta}
    L = prever(dados, ep, w, kappa, delta)
    k = (L.n >= pr['minimo_jogos']) & np.isin(L.epoca, dev)
    ver = {'A': v}

    def melhor(v, opcoes):
        r = max(((float(verosimilhanca(L.lam(v, {v: o})[k], L.golos[k]).mean()), -i, o) for i, o in enumerate(opcoes)), key=lambda x: x[:2])
        par[v], ver[v] = r[2], r[0]
    for q, n in (('B', 10), ('C', 5), ('D', 10), ('E', 5)):
        melhor(q, [{'n': n, 'beta': b, 'k': c} for b in g['beta'] for c in g['k']])
    b = par['D'] if ver['D'] >= ver['E'] else par['E']
    melhor('F', [{**b, 'beta_v': x, 'k_v': c} for x in g['beta'] for c in g['k']])
    par['rho_p2'] = round(estimar_rho(L.lam('F', par)[k], L.golos[k]), 4)
    return {'parametros': par, 'verosimilhanca': ver, 'jogos': int(k.sum()), 'grelha_passo1': [{'w': a[1], 'kappa': a[2], 'delta': a[3], 'v': round(a[0], 6)} for a in T]}


# --------------------------------------------------------------------------------------------------------------- CLI

def gravar(p, x):
    Path(p).parent.mkdir(exist_ok=True)
    Path(p).write_text(json.dumps(arredondar(x), ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')


def arredondar(x):
    if isinstance(x, dict):
        return {k: arredondar(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [arredondar(v) for v in x]
    return float('%.6g' % x) if isinstance(x, float) else x


def main(argv=None):
    a = argparse.ArgumentParser()
    a.add_argument('fase', choices=('afinar', 'p1', 'p2'))
    a.add_argument('--dados', required=True)
    a = a.parse_args(argv)
    pr = protocolo()
    saida = AQUI / ('parametros.json' if a.fase == 'afinar' else 'resultados/%s.json' % a.fase)
    if saida.exists():
        raise Parar('%s já existe: cada fase corre uma vez' % saida.name)
    E = pr['epocas']
    ep = {'afinar': E['arranque'] + E['desenvolvimento'], 'p1': E['arranque'] + E['desenvolvimento'] + E['teste_p1'], 'p2': pr['p2']['epocas']}[a.fase]
    man = provider.manifesto(a.dados, ep)
    if man != pr['manifesto'][a.fase]:
        raise Parar('os ficheiros de dados não são os do protocolo (%s)' % man)
    dados = provider.ler(a.dados, ep)
    if a.fase == 'afinar':
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor() as ex:
            r = afinar(dados, pr, ex.map)
    else:
        par = json.loads((AQUI / 'parametros.json').read_text(encoding='utf-8'))['parametros']
        r = {'p1': p1, 'p2': p2}[a.fase](dados, par, pr)
    r['protocolo_sha'] = PROTOCOLO_SHA
    gravar(saida, r)
    print(json.dumps({k: r[k] for k in ('veredicto', 'parametros', 'mercados_que_passam') if k in r}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
