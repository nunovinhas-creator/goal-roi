"""Força das equipas (Poisson penalizado) e matriz de resultados (Dixon-Coles). Só biblioteca padrão.

    log λ_casa = m + h + a[casa] - d[fora]        log λ_fora = m + a[fora] - d[casa]

`ajustar` maximiza a verosimilhança de Poisson dos golos efectivos, com cada equipa puxada para o seu ponto de partida (κ) e a
vantagem de casa puxada para 0,2. backtest.py tem a mesma conta em numpy, por rapidez; os testes exigem que dêem o mesmo.
"""
import math

MAX_GOLOS = 12
H0, KH = 0.2, 20.0          # vantagem de casa de partida e o peso dela, em golos esperados
RHO = (-0.25, 0.25)


def ajustar(jogos, partida, kappa, inicio=None, voltas=400, tol=1e-9):
    """jogos = [(casa, fora, g*casa, g*fora, peso)]; partida = {equipa: (a0, d0)}. -> {'m','h','a','d'}."""
    eq = sorted(partida)
    s = inicio or {}
    a = {e: (s.get('a') or {}).get(e, partida[e][0]) for e in eq}
    d = {e: (s.get('d') or {}).get(e, partida[e][1]) for e in eq}
    m, h = s.get('m', 0.2), s.get('h', H0)
    for _ in range(voltas):
        maior = 0.0
        lc = [w * math.exp(m + h + a[c] - d[f]) for c, f, _, _, w in jogos]
        lf = [w * math.exp(m + a[f] - d[c]) for c, f, _, _, w in jogos]
        soma, obs = sum(lc) + sum(lf), sum(w * (x + y) for _, _, x, y, w in jogos)
        x = math.log(obs / soma) if obs > 0 and soma > 0 else 0.0
        m += x
        maior = max(maior, abs(x))
        r = math.exp(x)
        lc, lf = [v * r for v in lc], [v * r for v in lf]
        x = (sum(j[4] * j[2] for j in jogos) - sum(lc) - KH * (h - H0)) / (sum(lc) + KH)
        h += x
        maior = max(maior, abs(x))
        lc = [v * math.exp(x) for v in lc]
        for alvo, zero, sinal in ((a, 0, 1), (d, 1, -1)):
            num, den = dict.fromkeys(eq, 0.0), dict.fromkeys(eq, 0.0)
            for (c, f, x, y, w), u, v in zip(jogos, lc, lf):
                i, k = (c, f) if sinal > 0 else (f, c)          # quem ataca (a) ou quem defende (d) nos golos da casa e nos de fora
                num[i] += w * x - u
                den[i] += u
                num[k] += w * y - v
                den[k] += v
            passo = {e: (sinal * num[e] - kappa * (alvo[e] - partida[e][zero])) / (den[e] + kappa) for e in eq}
            for e in eq:
                alvo[e] += passo[e]
                maior = max(maior, abs(passo[e]))
            for n, (c, f, _, _, _) in enumerate(jogos):
                i, k = (c, f) if sinal > 0 else (f, c)
                lc[n] *= math.exp(sinal * passo[i])
                lf[n] *= math.exp(sinal * passo[k])
        if maior < tol:
            break
    return {'m': m, 'h': h, 'a': a, 'd': d}


def tau(x, y, lc, lf, rho):
    """Correcção de Dixon-Coles nos resultados baixos."""
    if x == 0 and y == 0:
        return 1 - lc * lf * rho
    if x == 0 and y == 1:
        return 1 + lc * rho
    if x == 1 and y == 0:
        return 1 + lf * rho
    if x == 1 and y == 1:
        return 1 - rho
    return 1.0


def limites_rho(lc, lf):
    """Valores de ρ que deixam as quatro probabilidades corrigidas positivas."""
    return max(RHO[0], -0.999 / max(lc, lf)), min(RHO[1], 0.999 / max(1.0, lc * lf))


def matriz(lc, lf, rho=0.0, n=MAX_GOLOS):
    """P[x][y] = probabilidade de x golos da casa e y de fora; soma 1."""
    lo, hi = limites_rho(lc, lf)
    rho = min(max(rho, lo), hi)
    pc, pf = [math.exp(-lc)], [math.exp(-lf)]
    for k in range(1, n + 1):
        pc.append(pc[-1] * lc / k)
        pf.append(pf[-1] * lf / k)
    M = [[pc[x] * pf[y] * tau(x, y, lc, lf, rho) for y in range(n + 1)] for x in range(n + 1)]
    s = sum(map(sum, M))
    return [[v / s for v in linha] for linha in M]
