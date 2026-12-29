"""Mesas da base europeia, com o mesmo formato das do goal-roi.

Relógios
  PRE    sexta ou terça     só níveis e diferenças entre casas
  FECHO  odd de fecho       tudo isso mais o movimento desde a odd «pré»
Preço de referência: média das casas (existe nas oito épocas e prevê tão bem como a Pinnacle; ver DATA_AUDIT.md). A Pinnacle entra como variável
enquanto existe (até Janeiro de 2026). As apostas são medidas à odd da Bet365, uma casa real que existe em todas as épocas.
"""
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atributos as at  # noqa: E402
import nucleo as n  # noqa: E402

GRANDES = ('E0', 'SP1', 'I1', 'D1', 'F1')
CASA = 'B365'


def ler(base):
    p = Path(base)
    return pl.read_parquet(p / 'europa_jogos.parquet'), {k: v.astype(float) for k, v in np.load(p / 'europa.npz').items()}


def estado(X, b, i):
    """Quantidades de uma casa b no instante i (0 pré, 1 fecho)."""
    q = {'pH': X['p_%s_ml%d' % (b, i)][:, 0], 'pD': X['p_%s_ml%d' % (b, i)][:, 1], 'pA': X['p_%s_ml%d' % (b, i)][:, 2], 'pO': X['p_%s_tot%d' % (b, i)][:, 0],
         'pAH': X['p_%s_ah%d' % (b, i)][:, 0], 'L': X['AHh' if i == 0 else 'AHCh']}
    q['lam'] = n.lam_de(q['pO'], np.where(np.isfinite(q['pO']), 2.5, np.nan))
    q['sup_ml'] = n.vantagem_de(q['lam'], q['pH'] / (q['pH'] + q['pA']), 'ml')
    q['sup_ah'] = n.vantagem_de(q['lam'], q['pAH'], 'ah', q['L'])
    return q


def mesa(base, relogio):
    J, X = ler(base)
    i = 0 if relogio == 'PRE' else 1
    E = [estado(X, 'Avg', k) for k in (0, 1)]
    g = E[i]
    ok = np.isfinite(g['pH']) & np.isfinite(g['lam']) & np.isfinite(g['sup_ah']) & np.isfinite(J['hg'].to_numpy())
    j = np.where(ok)[0]
    J = J[j]
    X = {k: v[j] for k, v in X.items()}
    E = [{k: v[j] for k, v in e.items()} for e in E]
    g = E[i]
    P = [estado(X, 'P', k) for k in (0, 1)]
    B3 = [estado(X, CASA, k) for k in (0, 1)]
    V, D = {}, {}

    def poe(nome, v, texto, grupo, janela=None):
        V[nome] = np.asarray(v, float)
        D[nome] = dict(texto=texto, grupo=grupo, janela=janela, disponivel=relogio)
    cf = g['pH'] >= g['pA']
    s = np.where(cf, 1., -1.)
    w = lambda e, a='pH', b='pA': np.where(cf, e[a], e[b])                                              # noqa: E731
    poe('pF', 100 * w(g), 'probabilidade do favorito (%)', 'nivel')
    poe('pD', 100 * g['pD'], 'probabilidade do empate (%)', 'nivel')
    poe('lam', g['lam'], 'golos esperados', 'nivel')
    poe('sup', np.abs(g['sup_ah']), 'vantagem do favorito em golos', 'nivel')
    poe('inc_sup', s * (g['sup_ml'] - g['sup_ah']), 'favorito mais forte no 1X2 do que no handicap (golos)', 'relacao')
    M = n.matriz((g['lam'] + np.clip(g['sup_ah'], -g['lam'] + .05, g['lam'] - .05)) / 2, (g['lam'] - np.clip(g['sup_ah'], -g['lam'] + .05, g['lam'] - .05)) / 2)
    poe('inc_emp', 100 * (g['pD'] - np.einsum('ijj->i', M)), 'empate acima do que os golos e o handicap dizem (pp)', 'relacao')
    for nm, e, tx in (('pin', P[i], 'Pinnacle'), ('b365', B3[i], 'Bet365')):
        poe('dif_%s_F' % nm, 100 * (w(e) - w(g)), 'favorito na %s acima da média das casas (pp)' % tx, 'relacao')
        poe('dif_%s_D' % nm, 100 * (e['pD'] - g['pD']), 'empate na %s acima da média das casas (pp)' % tx, 'relacao')
        poe('dif_%s_O' % nm, 100 * (e['pO'] - g['pO']), 'Mais de 2,5 na %s acima da média das casas (pp)' % tx, 'relacao')
        poe('dif_%s_ah' % nm, s * (e['sup_ah'] - g['sup_ah']), 'favorito no handicap da %s acima da média (golos)' % tx, 'relacao')
    if i == 1:
        a, b = E
        tx = 'da odd pré ao fecho'
        d = {'pF': 100 * (w(b) - w(a)), 'pD': 100 * (b['pD'] - a['pD']), 'pN': 100 * (w(b, 'pA', 'pH') - w(a, 'pA', 'pH')), 'ah': s * (b['sup_ah'] - a['sup_ah']), 'lam': b['lam'] - a['lam']}
        for k, t_ in (('pF', 'favorito no 1X2 (pp) '), ('pD', 'empate (pp) '), ('pN', 'não favorito (pp) '), ('ah', 'favorito no handicap (golos) '), ('lam', 'golos esperados ')):
            poe('d_%s_ab_0' % k, d[k], t_ + tx, 'mov', 'ab_0')
        o0, o1 = X['o_%s_ml0' % CASA], X['o_%s_ml1' % CASA]
        for k, a0, a1, t_ in (('fav', np.where(cf, o0[:, 0], o0[:, 2]), np.where(cf, o1[:, 0], o1[:, 2]), 'favorito'), ('emp', o0[:, 1], o1[:, 1], 'empate'),
                              ('nfav', np.where(cf, o0[:, 2], o0[:, 0]), np.where(cf, o1[:, 2], o1[:, 0]), 'não favorito'),
                              ('o2.5', X['o_%s_tot0' % CASA][:, 0], X['o_%s_tot1' % CASA][:, 0], 'Mais de 2,5'),
                              ('u2.5', X['o_%s_tot0' % CASA][:, 1], X['o_%s_tot1' % CASA][:, 1], 'Menos de 2,5')):
            poe('q_%s_ab_0' % k, 100 * (1 - a1 / a0), 'queda da odd: %s, Bet365 (%%) ' % t_ + tx, 'odd', 'ab_0')
        dm = s * (b['sup_ml'] - a['sup_ml'])
        poe('x_res_ab_0', dm - d['ah'], '1X2 a mexer mais do que o handicap, a favor do favorito (golos) ' + tx, 'relacao', 'ab_0')
        poe('contra_res_ab_0', np.where(np.isfinite(dm + d['ah']), (dm * d['ah'] < 0) & (np.abs(dm) >= .05) & (np.abs(d['ah']) >= .05), np.nan), '1X2 e handicap em sentidos contrários ' + tx, 'marca', 'ab_0')
        poe('fav_golos_ab_0', np.where(np.isfinite(d['ah'] + d['lam']), np.sign(d['ah']) * np.sign(d['lam']) * ((np.abs(d['ah']) >= .05) & (np.abs(d['lam']) >= .05)), np.nan),
            'favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) ' + tx, 'marca3', 'ab_0')
        k = np.stack([d['pF'] / 1.5, d['ah'] / .08, d['lam'] / .08], 1)
        poe('n_mexe_ab_0', np.where(np.isfinite(k).all(1), (np.abs(k) >= 1).sum(1), np.nan), 'mercados que mexeram ' + tx, 'relacao', 'ab_0')
        poe('d_pin_F_ab_0', 100 * (w(P[1]) - w(P[0])) - d['pF'], 'favorito a mexer mais na Pinnacle do que na média (pp) ' + tx, 'relacao', 'ab_0')
        poe('d_pin_O_ab_0', 100 * ((P[1]['pO'] - P[0]['pO']) - (b['pO'] - a['pO'])), 'Mais de 2,5 a mexer mais na Pinnacle do que na média (pp) ' + tx, 'relacao', 'ab_0')
    dia = J['dia'].to_numpy().astype('datetime64[D]')
    wd = J['dia'].dt.weekday().to_numpy()
    liga = J['liga'].to_numpy()
    h = np.array([float(x[:2]) + float(x[3:5]) / 60 if x else np.nan for x in J['hora'].to_list()])
    poe('fav_casa', cf, 'favorito joga em casa', 'marca')
    poe('grande', np.isin(liga, GRANDES), 'cinco grandes ligas', 'marca')
    for x in np.unique(liga):
        poe('liga_' + x, liga == x, 'liga ' + x, 'marca')
    poe('fds', wd >= 6, 'sábado ou domingo', 'marca')
    poe('hora', h, 'hora do início (Reino Unido)', 'nivel')
    poe('mes', (J['dia'].dt.month().to_numpy() - 8) % 12, 'meses desde Agosto', 'nivel')
    M_ = dict(relogio=relogio, t=i, j=j, J=J, V=V, D=D, s=s, casa_fav=cf, g=g, sup=g['sup_ah'], lam=g['lam'], sup_t=g['sup_ah'], dia=dia,
              inicio=dia.astype('datetime64[s]').astype(np.int64), hg=J['hg'].to_numpy(), ag=J['ag'].to_numpy(), liga=liga, epoca=J['epoca'].to_numpy(),
              fonte=np.full(len(j), 'europa'))
    return M_, apostas(M_, X, E, i)


def apostas(M, X, E, i, casa=CASA):
    """p: média das casas sem margem; odd: a da `casa`. p0: probabilidade da média no fecho, na mesma linha (só na mesa PRE)."""
    cf, g = M['casa_fav'], M['g']
    N = len(cf)
    A = {}

    def junta(nome, texto, fam, lado, L, p, o, p0):
        lado, L = np.broadcast_to(np.asarray(lado), (N,)), np.broadcast_to(np.asarray(L, float), (N,)).copy()
        ok = np.isfinite(p) & np.isfinite(o)
        fr, v = np.full(N, np.nan), np.full(N, np.nan)
        for l_ in np.unique(lado):
            m = ok & (lado == l_)
            fr[m] = n.fraccao(fam, L[m], l_, M['hg'][m], M['ag'][m])
            v[m] = at.variancia_nula(fam, L[m], l_, p[m], M['lam'][m], M['sup_t'][m])
        A[nome] = dict(texto=texto, fam=np.full(N, fam), lado=lado, L=L, p=np.where(ok, p, np.nan), odd=np.where(ok, o, np.nan), fr=fr, v=v,
                       e=n.residuo(fr, p), lucro=n.lucro(fr, o), p2=np.full(N, np.nan), p0=p0)
    ml, tot, ah = (X['o_%s_%s%d' % (casa, k, i)] for k in ('ml', 'tot', 'ah'))
    w = lambda a, b: np.where(cf, a, b)                                                                # noqa: E731
    f = E[1] if i == 0 else {k: np.full(N, np.nan) for k in E[1]}
    fav, nf = w('home', 'away'), w('away', 'home')
    junta('fav', 'vence o favorito', 'ml', fav, np.nan, w(g['pH'], g['pA']), w(ml[:, 0], ml[:, 2]), w(f['pH'], f['pA']))
    junta('emp', 'empate', 'ml', 'draw', np.nan, g['pD'], ml[:, 1], f['pD'])
    junta('nfav', 'vence o não favorito', 'ml', nf, np.nan, w(g['pA'], g['pH']), w(ml[:, 2], ml[:, 0]), w(f['pA'], f['pH']))
    junta('casa', 'vence a casa', 'ml', 'home', np.nan, g['pH'], ml[:, 0], f['pH'])
    junta('fora', 'vence o visitante', 'ml', 'away', np.nan, g['pA'], ml[:, 2], f['pA'])
    junta('o2.5', 'Mais de 2,5', 'tot', 'over', 2.5, g['pO'], tot[:, 0], f['pO'])
    junta('u2.5', 'Menos de 2,5', 'tot', 'under', 2.5, 1 - g['pO'], tot[:, 1], 1 - f['pO'])
    L = g['L']
    ph0 = at.p_handicap(L, f['lam'], f['sup_ah']) if i == 0 else np.full(N, np.nan)
    if i == 0:
        ph0 = np.where(f['L'] == L, f['pAH'], ph0)
    p = g['pAH']
    junta('ah_fav', 'favorito no handicap principal', 'ah', fav, L, w(p, 1 - p), w(ah[:, 0], ah[:, 1]), w(ph0, 1 - ph0))
    junta('ah_nfav', 'não favorito no handicap principal', 'ah', nf, L, w(1 - p, p), w(ah[:, 1], ah[:, 0]), w(1 - ph0, ph0))
    junta('ah_casa', 'casa no handicap principal', 'ah', 'home', L, p, ah[:, 0], ph0)
    junta('ah_fora', 'visitante no handicap principal', 'ah', 'away', L, 1 - p, ah[:, 1], 1 - ph0)
    return A


if __name__ == '__main__':
    for r in ('PRE', 'FECHO'):
        M, A = mesa(sys.argv[1], r)
        print(r, len(M['j']), 'variáveis', len(M['V']))
        for k, a in A.items():
            m = np.isfinite(a['e'])
            u = np.isfinite(a['p0']) & np.isfinite(a['p'])
            print('  %-8s n %5d odd %.2f resíduo %+.2f pp (z %+.1f) ROI %+.1f%% razão var %.3f | mov %+.2f pp (dp %.2f) n %d' % (
                k, m.sum(), np.median(a['odd'][m]), 100 * a['e'][m].mean(), a['e'][m].sum() / np.sqrt(a['v'][m].sum()), 100 * a['lucro'][m].mean(),
                (a['e'][m] ** 2).sum() / a['v'][m].sum(), 100 * np.mean(a['p0'][u] - a['p'][u]) if u.any() else np.nan, 100 * np.std(a['p0'][u] - a['p'][u]) if u.any() else np.nan, u.sum()))
