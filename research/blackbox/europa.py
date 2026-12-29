"""Base europeia: 18 ligas, épocas 2019/20 a 2026/27 (espelho do football-data.co.uk). Odds «pré» (sexta ou terça) e de fecho.

  python3 research/blackbox/europa.py --fonte PASTA/data/fd --saida PASTA

Serve para o que o goal-roi não pode dar: várias épocas. Só tem dois instantes e nenhum tem hora. Pinnacle até Janeiro de 2026; depois
disso só média, máximo e Betfair Exchange.
"""
import argparse
import csv
import glob
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nucleo as n  # noqa: E402

LIVROS = {'P': ('PSH PSD PSA', 'P>2.5 P<2.5', 'PAHH PAHA', 'PSCH PSCD PSCA', 'PC>2.5 PC<2.5', 'PCAHH PCAHA'),
          'Avg': ('AvgH AvgD AvgA', 'Avg>2.5 Avg<2.5', 'AvgAHH AvgAHA', 'AvgCH AvgCD AvgCA', 'AvgC>2.5 AvgC<2.5', 'AvgCAHH AvgCAHA'),
          'Max': ('MaxH MaxD MaxA', 'Max>2.5 Max<2.5', 'MaxAHH MaxAHA', 'MaxCH MaxCD MaxCA', 'MaxC>2.5 MaxC<2.5', 'MaxCAHH MaxCAHA'),
          'B365': ('B365H B365D B365A', 'B365>2.5 B365<2.5', 'B365AHH B365AHA', 'B365CH B365CD B365CA', 'B365C>2.5 B365C<2.5', 'B365CAHH B365CAHA'),
          'BFE': ('BFEH BFED BFEA', 'BFE>2.5 BFE<2.5', 'BFEAHH BFEAHA', 'BFECH BFECD BFECA', 'BFEC>2.5 BFEC<2.5', 'BFECAHH BFECAHA')}


def ler(fonte):
    L = []
    for f in sorted(glob.glob(str(Path(fonte) / '[0-9][0-9][0-9][0-9]' / '*.csv'))):
        with open(f, encoding='utf-8-sig', newline='') as h:
            r = csv.reader(h)
            c = [x.strip() for x in next(r)]
            for x in r:
                z = dict(zip(c, x))
                if z.get('HomeTeam', '').strip() and z.get('FTHG', '').strip():
                    z['epoca'] = f.split('/')[-2]
                    L.append(z)
    return L


def num(L, c):
    out = np.full(len(L), np.nan)
    for i, z in enumerate(L):
        try:
            out[i] = float(z.get(c) or 'nan')
        except ValueError:
            pass
    return out


def data(s):
    d, m, a = s.split('/')
    a = int(a)
    return np.datetime64('%04d-%02d-%02d' % (a + 2000 if a < 100 else a, int(m), int(d)))


def construir(fonte, saida):
    L = ler(fonte)
    d = np.array([data(z['Date']) for z in L])
    o = np.lexsort(([z['HomeTeam'] for z in L], [z['Div'] for z in L], d))
    L = [L[i] for i in o]
    d = d[o]
    J = pl.DataFrame({'jogo': np.arange(len(L)), 'dia': pl.Series(d.astype('datetime64[ms]')).cast(pl.Date), 'epoca': [z['epoca'] for z in L], 'liga': [z['Div'] for z in L],
                      'casa': [z['HomeTeam'] for z in L], 'fora': [z['AwayTeam'] for z in L], 'hora': [z.get('Time') or None for z in L],
                      'hg': num(L, 'FTHG'), 'ag': num(L, 'FTAG')})
    X = {'AHh': num(L, 'AHh'), 'AHCh': num(L, 'AHCh')}
    for b, cols in LIVROS.items():
        for nome, c in zip(('ml0', 'tot0', 'ah0', 'ml1', 'tot1', 'ah1'), cols):
            O = np.stack([num(L, q) for q in c.split()], 1)
            O[~(O > 1).all(1)] = np.nan
            s = (1 / O).sum(1)
            O[(s < .97) | (s > 1.25)] = np.nan                    # preços incoerentes ou de outra linha
            X['o_%s_%s' % (b, nome)] = O
            X['p_%s_%s' % (b, nome)] = n.potencia(O)
    Path(saida).mkdir(parents=True, exist_ok=True)
    J.write_parquet(Path(saida) / 'europa_jogos.parquet')
    np.savez_compressed(Path(saida) / 'europa.npz', **X)
    return J, X


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--fonte', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    J, X = construir(a.fonte, a.saida)
    e = J['epoca'].to_numpy()
    print('jogos', len(J), J['dia'].min(), J['dia'].max())
    for s in sorted(set(e)):
        m = e == s
        print(s, m.sum(), {b: [int(np.isfinite(X['p_%s_%s' % (b, k)][m, 0]).sum()) for k in ('ml0', 'ml1', 'tot0', 'tot1', 'ah0', 'ah1')] for b in LIVROS})
