"""A pista do empate posta contra duas escolhas que podiam criá-la: a maneira de tirar a margem e o limiar de golos.

  python3 research/blackbox/empate.py --base PASTA --saida PASTA

A pergunta não é só «o empate sai mais do que a odd diz quando se esperam poucos golos?», é «sai mais do que nos outros jogos?».
"""
import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import nucleo as n  # noqa: E402

warnings.filterwarnings('ignore')
LAM = 2.4


def shin(o):
    """Probabilidades de Shin (1993), que atribui a margem a apostadores com informação."""
    q = 1 / o
    s = q.sum(1)[:, None]
    lo, hi = np.zeros((len(o), 1)), np.full((len(o), 1), .4)
    for _ in range(60):
        z = (lo + hi) / 2
        p = (np.sqrt(z ** 2 + 4 * (1 - z) * q ** 2 / s) - z) / (2 * (1 - z))
        g = p.sum(1)[:, None] > 1
        lo, hi = np.where(g, z, lo), np.where(g, hi, z)
    return p


def conta(y, p, m):
    k = int(m.sum())
    v = float((p * (1 - p))[m].sum())
    return dict(n=k, pp=float(100 * (y - p)[m].mean()), z=float((y - p)[m].sum() / np.sqrt(v)), var=v / k ** 2)


def compara(y, p, lam, lim):
    a, b = conta(y, p, lam <= lim), conta(y, p, lam > lim)
    d = a['pp'] - b['pp']
    return dict(limiar=lim, poucos=a, resto=b, diferenca=d, z_diferenca=float(d / (100 * np.sqrt(a['var'] + b['var']))))


def main(base, saida):
    out = []
    B = at.Base(base)
    X = np.load(Path(base) / 'europa.npz')
    M, A = co.ler_mesa(base, 'europa', 'PRE')
    y, lam = (M['hg'] == M['ag']).astype(float), M['lam']
    o = X['o_Avg_ml%d' % M['t']][M['j']].astype(float)
    tr = np.isin(M['epoca'], co.CFG['divisao']['europa']['treino'])
    ok = np.isfinite(A['emp']['e']) & np.isfinite(lam) & np.isfinite(o).all(1)
    am = [('Europa, épocas depois do treino', ok & ~tr, y, lam, A['emp']['p'], o)]
    for rel, nm in (('T6', 'Goal-ROI, 6 h antes'), ('T2', 'Goal-ROI, 2 h antes')):
        M = at.mesa(B, rel)
        a = at.apostas(B, M)['emp']
        o = B.ler(M['j'], at.INST.index(rel), at.FID['ml'], np.full(len(M['j']), np.nan))[1][:, :3].astype(float)
        am.append((nm, np.isfinite(a['e']) & np.isfinite(M['V']['lam']) & np.isfinite(o).all(1), (a['fr'] > 0).astype(float), M['V']['lam'], a['p'], o))
    for onde, q, y, lam, pot, o in am:
        for metodo, p in (('potência', pot[q]), ('proporção', n.proporcional(o[q])[:, 1]), ('Shin', shin(o[q])[:, 1])):
            for lim in (2.3, LAM, 2.5):
                out.append(dict(onde=onde, metodo=metodo, **compara(y[q], p, lam[q], lim)))
    json.dump(out, open(Path(saida) / 'empate.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return out


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    for r in main(a.base, a.saida):
        print('%-34s %-10s até %.1f: %5d jogos %+.2f pp (z %+.2f) | resto %+.2f pp (z %+.2f) | diferença %+.2f pp (z %+.2f)' % (
            r['onde'], r['metodo'], r['limiar'], r['poucos']['n'], r['poucos']['pp'], r['poucos']['z'], r['resto']['pp'], r['resto']['z'], r['diferenca'], r['z_diferenca']))
