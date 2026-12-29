"""Fase 2: a base unificada em formato longo. Uma linha por jogo, casa de apostas, mercado, linha e selecção.

  python3 research/blackbox/tabela_longa.py --fontes PASTA --base PASTA

Escreve PASTA/observacoes.parquet (fora do repositório) e cobertura_mercados.csv. O que não foi observado fica vazio.
  odd_abertura, odd_6h, odd_2h, odd_fecho   a odd em vigor em cada instante
  hora_*                                    quando essa odd foi vista pela primeira vez (só a recolha própria tem horas)
  confirmada_*                              linha viva (recolha própria) ou com prova de que já existia (OddsPapi)
  odd_fim_oddspapi                          o último valor da OddsPapi; traz minutos de jogo e não é usado em conta nenhuma
  ganho                                     fracção ganha: 1, 0,5, 0, -0,5 ou -1
"""
import argparse
import collections
import datetime as dt
import sys
from pathlib import Path

import duckdb
import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dados as da  # noqa: E402
import nucleo as n  # noqa: E402

INST = ('abertura', '6h', '2h', 'fecho')
MERCADO = {'ml': '1X2', 'ah': 'handicap asiático', 'tot': 'total de golos', 'tt_home': 'golos da casa', 'tt_away': 'golos do visitante'}


def proprias(S, ids):
    """Recolha própria: a odd e a hora da última mudança em cada instante."""
    col = [int(np.where(da.GRELHA == m)[0][0]) for m in da.INST.values()]
    R = []
    for j, k in ids:
        X, _ = da.painel_jogo(S[k])
        ult = {f: np.max([t for (q, _), (_, t) in X.items() if q == f], 0) for f in {q for q, _ in X}}
        for (f, L), (o, t) in X.items():
            v = np.isfinite(o).all(1)
            if not v.any():
                continue
            c = [col[0] if v[col[0]] else int(v.argmax())] + col[1:]
            for i, s in enumerate(da.LADOS[f]):
                r = [j, 'pinnapi', 'Pinnacle', f, L, s]
                for x in c:
                    r += [float(o[x, i]), dt.datetime.fromtimestamp(float(t[x]), dt.timezone.utc), bool(t[x] >= ult[f][x] - da.TOL_FAMILIA)] if v[x] else [None, None, None]
                R.append(r + [None])
    return R


def fichas(B, ids, campo, casa):
    """OddsPapi: quatro valores sem hora. Nada se inventa: as horas ficam vazias."""
    R = []
    for j, k in ids:
        X = collections.defaultdict(dict)
        for q, v in (B[k].get(campo) or {}).items():
            f, L, s = da.fam_linha(q)
            X[f, L][s] = v
        for (f, L), d in X.items():
            v = list(d.values())
            prova = (True, any(x['o'] != x['p6'] for x in v), any(x['o'] != x['p2'] or x['p6'] != x['p2'] for x in v))
            for s, x in d.items():
                r = [j, 'oddspapi', casa, f, L, s]
                for i, c in enumerate(('o', 'p6', 'p2')):
                    r += [float(x[c]) if x[c] > 1 else None, None, prova[i]]
                R.append(r + [None, None, None, float(x['c']) if x['c'] > 1 else None])
    return R


def construir(fontes, base):
    J = pl.read_parquet(Path(base) / 'jogos.parquet')
    _, B, _ = da.ler_estados(fontes)
    S = da.ler_series(fontes)
    a = [(r['jogo'], r['id_pinnapi']) for r in J.iter_rows(named=True) if r['id_pinnapi']]
    b = [(r['jogo'], r['id_oddspapi']) for r in J.iter_rows(named=True) if r['id_oddspapi']]
    R = proprias(S, a) + fichas(B, b, 'mk', 'Pinnacle') + fichas(B, b, 'x1', '1xBet')
    nomes = ['jogo', 'recolha', 'casa_de_apostas', 'familia', 'linha', 'seleccao'] + [x for i in INST for x in ('odd_' + i, 'hora_' + i, 'confirmada_' + i)] + ['odd_fim_oddspapi']
    esq = {'jogo': pl.Int32, 'recolha': pl.String, 'casa_de_apostas': pl.String, 'familia': pl.String, 'linha': pl.Float64, 'seleccao': pl.String, 'odd_fim_oddspapi': pl.Float64}
    for i in INST:
        esq.update({'odd_' + i: pl.Float64, 'hora_' + i: pl.Datetime('ms', 'UTC'), 'confirmada_' + i: pl.Boolean})
    T = pl.DataFrame(R, schema={k: esq[k] for k in nomes}, orient='row')
    T = T.join(J.select('jogo', pais='pais', competicao='liga_nome', epoca='epoca', dia='dia', inicio='inicio', casa='casa', fora='fora', hg='hg', ag='ag', fonte_do_resultado='res_fonte'), on='jogo', how='left')
    fr = np.full(len(T), np.nan)
    f, s, L, h, g = (T[c].to_numpy() for c in ('familia', 'seleccao', 'linha', 'hg', 'ag'))
    h, g = h.astype(float), g.astype(float)
    for x in np.unique(f):
        for y in np.unique(s[f == x]):
            m = (f == x) & (s == y) & np.isfinite(h)
            fr[m] = n.fraccao(x, L[m], y, h[m], g[m])
    T = T.with_columns(mercado=pl.col('familia').replace_strict(MERCADO), fase=pl.lit('pré-jogo'), ganho=pl.Series(fr).fill_nan(None))
    p = Path(base) / 'observacoes.parquet'
    T.write_parquet(p)
    q = duckdb.sql("""
        select casa_de_apostas, recolha, mercado, count(distinct jogo) jogos, count(*) seleccoes, count(distinct linha) linhas,
               count(odd_abertura) com_abertura, count(odd_6h) com_6h, count(*) filter (where confirmada_6h) confirmadas_6h, count(odd_2h) com_2h, count(*) filter (where confirmada_2h) confirmadas_2h,
               count(odd_fecho) com_fecho, count(hora_abertura) com_hora, count(ganho) liquidadas, round(median(odd_2h), 2) odd_mediana
        from '%s' group by all order by casa_de_apostas desc, recolha desc, jogos desc""" % p).pl()
    q.write_csv(Path(base) / 'cobertura_mercados.csv')
    return T, q


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--fontes', required=True)
    c.add_argument('--base', required=True)
    a = c.parse_args()
    T, q = construir(a.fontes, a.base)
    print(T.shape, round((Path(a.base) / 'observacoes.parquet').stat().st_size / 1e6, 1), 'MB')
    with pl.Config(tbl_rows=30, tbl_cols=20, tbl_width_chars=260):
        print(q)
