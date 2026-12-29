"""Refaz docs/perfil-jogos.csv e docs/perfil-modelo.json, usados pelo separador Previsões e por scripts/previsoes.py.

  bash research/blackbox/obter_dados.sh PASTA                      # traz os CSV do football-data
  pip install -r research/blackbox/requirements.txt
  python3 research/perfil/modelo.py PASTA/europa/fvd/data/fd docs

Perfil de uma equipa: golos marcados e sofridos nos últimos 20 jogos de campeonato (mínimo 8), a dividir pela média da liga e puxados três
jogos para essa média; só dias anteriores. Cantos e cartões: o mesmo, juntos no que se espera de cada equipa.
Correcção: os 800 vizinhos são procurados até 2022/23 e a regressão logística é ajustada nos jogos seguintes. Antes de a fixar, mediu-se com
ajuste em 2023/24 e 2024/25 e verificação em 2025/26 e 2026/27.
"""
import json
import sys
from collections import defaultdict, deque
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'blackbox'))
import casas  # noqa: E402
import europa as eu  # noqa: E402

VIZINHOS, ULTIMOS, MINIMO, ENCOLHE, LIGA = 800, 20, 8, 3, 400


def memoria(C, H, W, pais, casa, fora):
    """-> (log-índices feito/sofrido da casa e do visitante e log da média da liga, médias da liga em casa e fora)"""
    n = len(H)
    eq, ligas = defaultdict(lambda: deque(maxlen=ULTIMOS)), defaultdict(lambda: deque(maxlen=LIGA))
    X, hv, espera, dia = np.full((n, 5), np.nan), np.full((n, 2), np.nan), [], None
    for k in np.argsort(C.dia, kind='stable'):
        if C.dia[k] != dia:
            for z in espera:
                m = ligas[C.liga[z]]
                if len(m) >= 60:
                    mu = np.mean([a + b for a, b in m]) / 2
                    eq[pais[z], H[z]].append((casa[z] / mu, fora[z] / mu))
                    eq[pais[z], W[z]].append((fora[z] / mu, casa[z] / mu))
                m.append((casa[z], fora[z]))
            espera, dia = [], C.dia[k]
        m, r = ligas[C.liga[k]], []
        for t in (H[k], W[k]):
            v = eq[pais[k], t]
            if len(v) >= MINIMO:
                r += list((np.sum(v, 0) + ENCOLHE) / (len(v) + ENCOLHE))
        if len(r) == 4 and len(m) >= 60:
            e = np.array(m)
            X[k], hv[k] = [*np.log(r), np.log(e.mean())], e.mean(0)
        if np.isfinite(casa[k] + fora[k]):
            espera.append(k)
    return X, hv


def mercados(g, h, a1, b1, cc, cf, kc, kf):
    t, i, s, c, k = g + h, a1 + b1, g + h - a1 - b1, cc + cf, kc + kf
    gol = {'Casa marca': g > 0, 'Fora marca': h > 0, 'Casa marca 2+': g > 1, 'Fora marca 2+': h > 1, 'Mais de 1,5': t > 1, 'Mais de 2,5': t > 2, 'Mais de 3,5': t > 3,
           'Menos de 1,5': t < 2, 'Menos de 2,5': t < 3, 'Menos de 3,5': t < 4, 'Ambas marcam': (g > 0) & (h > 0), 'Ambas não marcam': ~((g > 0) & (h > 0)),
           'Casa vence': g > h, 'Empate': g == h, 'Fora vence': g < h, '1X': g >= h, 'X2': g <= h, '12': g != h, 'Casa vence por 2+': g - h > 1, 'Fora vence por 2+': h - g > 1,
           'Casa vence sem sofrer': (g > h) & (h == 0), 'Fora vence sem sofrer': (h > g) & (g == 0), '1X e Mais de 1,5': (g >= h) & (t > 1), 'X2 e Mais de 1,5': (g <= h) & (t > 1),
           'Casa vence e Mais de 2,5': (g > h) & (t > 2), 'Fora vence e Mais de 2,5': (g < h) & (t > 2),
           '1.ª parte Mais de 0,5': i > 0, '1.ª parte Mais de 1,5': i > 1, '2.ª parte Mais de 0,5': s > 0, '2.ª parte Mais de 1,5': s > 1, 'Golo nas duas partes': (i > 0) & (s > 0),
           'Casa vence ao intervalo': a1 > b1, 'Empate ao intervalo': a1 == b1, 'Fora vence ao intervalo': a1 < b1}
    can = {'Mais de 8,5 cantos': c > 8, 'Mais de 9,5 cantos': c > 9, 'Mais de 10,5 cantos': c > 10, 'Menos de 9,5 cantos': c < 10, 'Menos de 10,5 cantos': c < 11,
           'Casa com mais cantos': cc > cf, 'Fora com mais cantos': cc < cf}
    car = {'Mais de 2,5 cartões': k > 2, 'Mais de 3,5 cartões': k > 3, 'Mais de 4,5 cartões': k > 4, 'Menos de 3,5 cartões': k < 4, 'Menos de 4,5 cartões': k < 5,
           'Casa com mais cartões': kc > kf, 'Fora com mais cartões': kc < kf}
    return gol, can, car


def logistica(p, y):
    p = np.clip(p, .01, .99)
    x, s = np.log(p / (1 - p)), np.where(y, -1, 1)
    return minimize(lambda w: np.mean(np.logaddexp(0, s * (w[0] + w[1] * x))), [0, 1.]).x


def main(fonte, destino):
    C = casas.Casas(fonte)
    num = lambda c: eu.num(C.L, c)  # noqa: E731
    H, W = (np.array([z[c] for z in C.L]) for c in ('HomeTeam', 'AwayTeam'))
    pais = np.array([''.join(c for c in str(x) if c.isalpha()) for x in C.liga])
    gc, gf, a1, b1, cc, cf = (num(c) for c in ('FTHG', 'FTAG', 'HTHG', 'HTAG', 'HC', 'AC'))
    kc, kf = num('HY') + num('HR'), num('AY') + num('AR')
    X = memoria(C, H, W, pais, gc, gf)[0]
    juntas = lambda c, f: (lambda x, hv: np.c_[x[:, 0] + x[:, 3] + np.log(hv[:, 0]), x[:, 2] + x[:, 1] + np.log(hv[:, 1])])(*memoria(C, H, W, pais, c, f))  # noqa: E731
    Zc, Zk = juntas(cc, cf), juntas(kc, kf)
    ok, treino = np.isfinite(X).all(1) & np.isfinite(gc + gf), C.per['treino']
    cal = {}
    for F, g, q in zip((X, Zc, Zk), mercados(gc, gf, a1, b1, cc, cf, kc, kf), (ok & np.isfinite(a1 + b1), np.isfinite(cc + cf), np.isfinite(kc + kf))):
        q = q & np.isfinite(F).all(1)
        tr, dep = q & treino, q & ~treino
        s = F[tr].std(0)
        viz = cKDTree(F[tr] / s).query(F[dep] / s, k=VIZINHOS)[1]
        cal.update({k: [round(float(v), 4) for v in logistica(y[tr][viz].mean(1), y[dep])] for k, y in g.items()})
    cent = lambda v: '%d' % round(100 * v) if np.isfinite(v) else ''  # noqa: E731
    inteiro = lambda v: '%d' % v if np.isfinite(v) else ''  # noqa: E731
    with open(Path(destino) / 'perfil-jogos.csv', 'w', encoding='utf-8') as fh:
        fh.write('casa_marca,casa_sofre,fora_marca,fora_sofre,liga,cantos_casa,cantos_fora,cartoes_casa,cartoes_fora,gc,gf,gc1,gf1,cc,cf,kc,kf\n')
        for f, y in zip(np.c_[X, Zc, Zk][ok], np.c_[gc, gf, a1, b1, cc, cf, kc, kf][ok]):
            fh.write(','.join([cent(v) for v in f] + [inteiro(v) for v in y]) + '\n')
    tercos = lambda *c: [round(float(v), 6) for v in np.quantile(np.concatenate([X[ok][:, i] for i in c]), [1 / 3, 2 / 3])]  # noqa: E731
    modelo = {'nota': 'Modelo do separador Previsões. Refaz-se com research/perfil/modelo.py. dp = desvios-padrão (centésimos de logaritmo); cortes = terços de «marca» e «sofre»; '
                      'cal = correcção logística por mercado [a, b].',
              'jogos': int(ok.sum()), 'ate': str(C.dia[ok].max()), 'vizinhos': VIZINHOS,
              'dp': [[round(float(v) * 100, 3) for v in np.nanstd(F[ok], 0)] for F in (X, Zc, Zk)], 'cortes': [tercos(0, 2), tercos(1, 3)], 'cal': cal}
    (Path(destino) / 'perfil-modelo.json').write_text(json.dumps(modelo, ensure_ascii=False, indent=1), encoding='utf-8')
    print('%d jogos até %s' % (modelo['jogos'], modelo['ate']))


if __name__ == '__main__':
    main(*sys.argv[1:3])
