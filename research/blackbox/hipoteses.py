"""As hipóteses H1 a H10 do pedido, com definições fixas, e o padrão que tem hoje o alerta (U1). Todas contra todas as apostas.

  python3 research/blackbox/hipoteses.py --base PASTA --saida PASTA
"""
import argparse
import json
import sys
import warnings
from pathlib import Path

import numpy as np
from scipy.stats import chi2

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import nucleo as n  # noqa: E402
import sequencias as sq  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')
TEXTO = {
    'H1': 'odd do favorito sobe, a do empate desce e o handicap fica parado',
    'H2': 'odd do favorito desce e a de Mais golos sobe',
    'H3': 'handicap encurta para o favorito e a odd dele no 1X2 sobe',
    'H4': 'Mais de 2,5 encurta e ambas marcam sobe',
    'H5': 'favorito perde força e recupera perto do início',
    'H6': 'odd da casa parada e a do visitante sobe muito',
    'H7': 'três mercados no mesmo sentido, a velocidades diferentes',
    'H8': 'um mercado contraria os outros dois',
    'H9': 'o tamanho do movimento conta mais do que o sentido',
    'H10': 'a ordem dos movimentos conta mais do que o ponto de chegada',
    'U1': 'Menos de 2,5 cai 12 % ou mais em 24 h (alerta em vigor: apostar em Mais de 2,5)',
}
DEFINICAO = {
    'H1': 'favorito −1,5 pp ou menos; empate +0,5 pp ou mais; handicap até 0,05 golos', 'H2': 'favorito +1,5 pp ou mais; golos esperados −0,05 ou menos',
    'H3': 'handicap +0,02 golos ou mais para o favorito; favorito no 1X2 −0,1 pp ou menos (com limiares maiores quase não há jogos)', 'H4': 'não há odds de ambas marcam',
    'H5': 'favorito −1 pp ou menos na primeira janela e +1 pp ou mais na seguinte', 'H6': 'casa até 0,75 pp; visitante −1 pp ou menos',
    'H7': '1X2, handicap e golos com o mesmo sinal (1 pp; 0,05; 0,05) e primeiros movimentos fortes com 1 h ou mais entre si', 'H8': 'dois mercados num sentido e o terceiro no contrário (1 pp; 0,05; 0,05)',
    'U1': 'queda da odd de Menos de 2,5 de 12 % ou mais desde a abertura (24 h)',
}


def marcas(M, w):
    """Máscaras das hipóteses com os movimentos da janela w (abertura até à decisão)."""
    V = M['V']
    F, D, H, G = (V['d_%s_%s' % (k, w)] for k in ('pF', 'pD', 'ah', 'lam'))
    s = M['s']
    # movimento da casa e do visitante, a partir do favorito e do não favorito
    N = V['d_pN_' + w]
    casa, fora = np.where(s > 0, F, N), np.where(s > 0, N, F)
    sg = lambda x, t: np.where(x >= t, 1, np.where(x <= -t, -1, 0))                                    # noqa: E731
    a, b, c = sg(F, 1.), sg(H, .05), sg(G, .05)
    X = {'H1': (F <= -1.5) & (D >= .5) & (np.abs(H) <= .05), 'H2': (F >= 1.5) & (G <= -.05), 'H3': (H >= .02) & (F <= -.1),
         'H6': (np.abs(casa) <= .75) & (fora <= -1.), 'H8': (np.abs(a) + np.abs(b) + np.abs(c) == 3) & (np.abs(a + b + c) == 1)}
    if 'inv_F' in V:
        X['H5'] = V['inv_F'] == 1
    if 'h1_F' in V:
        h = np.stack([V['h1_F'], V['h1_ah'], V['h1_gol']], 1)
        X['H7'] = (np.abs(a + b + c) == 3) & (np.nanmax(h, 1) - np.nanmin(h, 1) >= 1)
    q = V.get('q_u2.5_' + w)
    if q is not None:
        X['U1'] = q >= 12
    return X


def linha(h, onde, M, A, k, m, per, extra=None):
    a = A[k]
    r = dict(hipotese=h, onde=onde, alvo=k, aposta=a['texto'], **va.metricas(a, m, M['dia'], M['liga']))
    for nm, p in per.items():
        r['z_' + nm], r['n_' + nm] = va.z_de(a['e'], a['v'], m & p)
        q = m & p & np.isfinite(a['lucro'])
        r['roi_' + nm] = float(a['lucro'][q].mean()) if q.any() else None
    r.update(extra or {})
    return r


def tamanho_ou_sentido(M, A, w, alvos):
    """H9: resíduo do resultado contra o movimento com sinal e contra o tamanho, no mesmo ajuste."""
    out = []
    for k, x in alvos.items():
        a, x = A[k], M['V'][x + '_' + w]
        ok = np.isfinite(a['e']) & np.isfinite(x) & (a['v'] > .01)
        e, v, x = a['e'][ok], a['v'][ok], np.clip(x[ok] / np.nanstd(x[ok]), -4, 4)
        Q = np.stack([np.ones(len(x)), x, np.abs(x) - np.abs(x).mean()], 1)
        Z = Q * np.sqrt(v)[:, None]
        C = np.linalg.inv(Z.T @ Z)
        b = C @ (Q.T @ e)
        t = b / np.sqrt(np.diag(C))
        out.append(dict(alvo=k, n=int(ok.sum()), t_sentido=float(t[1]), t_tamanho=float(t[2]), p_sentido=float(chi2.sf(t[1] ** 2, 1)), p_tamanho=float(chi2.sf(t[2] ** 2, 1))))
    return out


def main(base, saida, fala=print):
    R = dict(texto=TEXTO, definicao=DEFINICAO, linhas=[], h9=[], h10=[])
    B = at.Base(base)
    cfg = co.CFG['apostas']
    for rel, w, dv in (('T2', 'ab_2', 'duas_recolhas'), ('T0', 'ab_0', 'recolha_propria')):
        M = at.mesa(B, rel)
        A = at.apostas(B, M, **cfg)
        tr, vl, te = co.periodos(M, dv, np.isfinite(M['hg']))
        per = dict(treino=tr, validacao=vl, teste=te)
        for h, m in marcas(M, w).items():
            for k in A:
                R['linhas'].append(linha(h, 'goal-roi ' + ('2 h' if rel == 'T2' else 'início'), M, A, k, m, per))
        R['h9'] += [dict(r, onde='goal-roi ' + ('2 h' if rel == 'T2' else 'início')) for r in tamanho_ou_sentido(M, A, w, {'fav': 'd_pF', 'emp': 'd_pD', 'ah_fav': 'd_ah', 'mais': 'd_lam'})]
        if rel == 'T0':
            # limiares à volta do padrão com alerta
            q = M['V']['q_u2.5_ab_0']
            R['u1_limiares'] = [linha('U1', 'goal-roi início', M, A, 'o2.5', (q >= a) & (q < b), per, dict(de=a, ate=b)) for a, b in ((0, 4), (4, 8), (8, 10), (10, 12), (12, 15), (15, 99), (12, 99), (10, 99), (8, 99))]
            q6 = M['V'].get('q_u2.5_ab_6')
            R['u1_fontes'] = {f: va.metricas(A['o2.5'], (q >= 12) & (M['fonte'] == f), M['dia']) for f in np.unique(M['fonte'])}
            R['u1_semanas'] = [dict(ate=str(b), **va.metricas(A['o2.5'], (q >= 12) & (M['dia'] > a) & (M['dia'] <= b), M['dia'])) for a, b in zip(*[iter(np.array(
                ['2026-12-07', '2026-12-13', '2026-12-13', '2026-12-19', '2026-12-19', '2026-12-28'], 'datetime64[D]'))] * 2)]
            del q6
            # H10
            ev = sq.eventos(B, M, 72)
            al = ['fav', 'emp', 'nfav', 'ah_fav', 'mais', 'gcasa_mais', 'gvisi_mais']
            Y, W = np.stack([A[k]['e'] for k in al], 1), np.stack([A[k]['v'] for k in al], 1)
            t = sq.teste_ordem(ev, Y, W, M['dia'], np.random.default_rng(co.CFG['semente']))
            t['alvos'] = al
            for r in t['tabela']:
                r['alvo'] = al[r['alvo']]
            R['h10'].append(dict(estudo='resultado', onde='goal-roi início', **t))
        else:
            own = np.where(M['j'] < np.load(B.painel)['pH'].shape[0])[0]
            M2 = {k: (v[own] if isinstance(v, np.ndarray) and len(v) == len(M['j']) else v) for k, v in M.items()}
            ev = sq.eventos(B, M2, 66)
            al = ['fav', 'emp', 'nfav', 'ah_fav', 'mais', 'gcasa_mais', 'gvisi_mais']
            Y = np.stack([100 * (A[k]['p0'] - A[k]['p'])[own] for k in al], 1)
            W = np.tile(np.nanvar(Y, 0), (len(Y), 1))
            t = sq.teste_ordem(ev, Y, W, M2['dia'], np.random.default_rng(co.CFG['semente'] + 1))
            for r in t['tabela']:
                r['alvo'] = al[r['alvo']]
            R['h10'].append(dict(estudo='movimento das 2 h ao início', onde='goal-roi', alvos=al, **t))
    # Europa
    M, A = co.ler_mesa(base, 'europa', 'FECHO')
    M['V']['q_u2.5_ab_0'] = M['V']['q_u2.5_ab_0']
    ep = M['epoca']
    d = co.CFG['divisao']['europa']
    per = {k: np.isin(ep, d[k]) for k in ('treino', 'validacao', 'teste')}
    X = marcas(M, 'ab_0')
    for h, m in X.items():
        for k in A:
            r = linha(h, 'Europa, fecho', M, A, k, m, per)
            r['epocas'] = {s: float(np.nanmean(A[k]['lucro'][m & (ep == s)])) for s in np.unique(ep) if (m & (ep == s)).sum() >= 20}
            R['linhas'].append(r)
    R['h9'] += [dict(r, onde='Europa, fecho') for r in tamanho_ou_sentido(M, A, 'ab_0', {'fav': 'd_pF', 'emp': 'd_pD', 'ah_fav': 'd_ah', 'o2.5': 'd_lam'})]
    q = M['V']['q_u2.5_ab_0']
    R['u1_europa'] = [linha('U1', 'Europa, fecho', M, A, 'o2.5', (q >= a) & (q < b), per, dict(de=a, ate=b)) for a, b in ((4, 8), (8, 12), (12, 15), (15, 99), (12, 99))]
    # correcção: Holm sobre as apostas distintas dentro de cada hipótese e lugar, e BH sobre tudo
    L = [r for r in R['linhas'] if r.get('jogos', 0) >= 20]
    for h in {(r['hipotese'], r['onde']) for r in L}:
        g = [r for r in L if (r['hipotese'], r['onde']) == h]
        for r, a in zip(g, n.holm([r['p'] for r in g])[1]):
            r['p_holm'] = float(a)
    for r, a in zip(L, n.bh([r['p'] for r in L])[1]):
        r['p_bh_todas'] = float(a)
    Path(saida).mkdir(parents=True, exist_ok=True)
    json.dump(R, open(Path(saida) / 'hipoteses.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    R = main(a.base, a.saida)
    for h, onde in sorted({(r['hipotese'], r['onde']) for r in R['linhas']}):
        g = sorted((r for r in R['linhas'] if (r['hipotese'], r['onde']) == (h, onde) and r.get('jogos', 0) >= 20), key=lambda r: r['p'])
        print('\n', h, onde, TEXTO[h], '| apostas testadas', len(g))
        for r in g[:3]:
            print('   %-11s n %4d acerto %.1f%% previsto %.1f%% z %+.2f ROI %+.1f%% (%+.1f a %+.1f) | z treino/val/teste %.2f/%.2f/%.2f | p %.4f Holm %.3f BH %.3f' % (
                r['alvo'], r['jogos'], 100 * r['acerto'], 100 * r['prevista'], r['z'], 100 * r['roi'], 100 * r['roi_lo'], 100 * r['roi_hi'], r['z_treino'], r['z_validacao'], r['z_teste'], r['p'], r['p_holm'], r['p_bh_todas']))
    print('\nH9')
    for r in R['h9']:
        print('  ', r)
    print('\nH10')
    for r in R['h10']:
        print('  ', {k: v for k, v in r.items() if k != 'tabela'}, sorted(r['tabela'], key=lambda x: -abs(x['z']))[:3])
    print('\nU1 por limiar')
    for r in R['u1_limiares'] + R['u1_europa']:
        print('   %s %s-%s n %s acerto %s previsto %s z %s ROI %s (%s a %s) | n/ROI treino %s %s val %s %s teste %s %s' % (r['onde'], r['de'], r['ate'], r['jogos'], *(('%.1f' % (100 * r[k]) if k != 'z' else '%.2f' % r[k]) if r.get(k) is not None else '-' for k in ('acerto', 'prevista', 'z', 'roi', 'roi_lo', 'roi_hi')),
              r['n_treino'], r['roi_treino'], r['n_validacao'], r['roi_validacao'], r['n_teste'], r['roi_teste']))
    print(R['u1_fontes'], R['u1_semanas'])
