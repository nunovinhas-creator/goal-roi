"""Fase 8: onde é que o próprio preço se engana.

  python3 research/blackbox/precos.py --base PASTA --saida PASTA

As experiências R-EU tiram primeiro o erro médio de cada aposta em função da probabilidade, aprendido no treino: procuram o que o movimento
acrescenta. Isso esconde um erro do próprio preço. Aqui a mesma pesquisa corre sem essa correcção (C-EU-PRE e C-EU-FECHO) e os melhores
candidatos do treino europeu são postos à prova em duas amostras que não os escolheram: as épocas seguintes e o Goal-ROI.
Depois desmonta-se o que sobrar: o empate em jogos de poucos golos.
"""
import argparse
import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adversario as ad  # noqa: E402
import atomos as am  # noqa: E402
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import motor as mo  # noqa: E402
import nucleo as n  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')
EXP = {'C-EU-PRE': ('europa sem corrigir', 'PRE', 'resultado', 'europa', None, 'Europa: erro do próprio preço, odd de sexta ou terça'),
       'C-EU-FECHO': ('europa sem corrigir', 'FECHO', 'resultado', 'europa', None, 'Europa: erro do próprio preço, odd de fecho')}
RAIZ = {'C-EU-PRE': 'R-EU-PRE', 'C-EU-FECHO': 'R-EU-FECHO'}
COMUNS = ('pF', 'pD', 'lam', 'sup', 'fav_casa', 'fds', 'inc_sup', 'inc_emp')                 # variáveis com a mesma definição nas duas bases
EQUIV = {'fav': 'fav', 'emp': 'emp', 'nfav': 'nfav', 'casa': 'casa', 'fora': 'fora', 'ah_fav': 'ah_fav', 'ah_nfav': 'ah_nfav', 'ah_casa': 'ah_casa', 'ah_fora': 'ah_fora', 'o2.5': 'o2.5', 'u2.5': 'u2.5'}
LAM = 2.4


def pesquisar(base, saida, fala=print):
    """As duas experiências, pelo mesmo percurso das outras. A R-EU-FECHO mostrou que a ordem 4 não acrescenta: aqui pára na 3."""
    ler, ident, nm = co.ler_mesa, co.identidade, dict(co.CFG['motor']['n_min'])
    co.EXP.update(EXP)
    co.ler_mesa = lambda b, o, r: ler(b, 'europa' if o.startswith('europa') else o, r)
    co.identidade = lambda nome, b: 'BB-%s-%s' % (nome, hashlib.sha256((ident(RAIZ[nome], b)).encode() + Path(__file__).read_bytes()).hexdigest()[:10])
    co.CFG['motor']['n_min'] = {k: v * co.CFG['motor']['n_min_europa'] for k, v in nm.items()}
    try:
        for nome in EXP:
            co.correr(nome, base, saida, ordem=3, fala=fala)
    finally:
        co.ler_mesa, co.identidade = ler, ident
        co.CFG['motor']['n_min'] = nm


def z_(a, m):
    q = m & np.isfinite(a['e'])
    s = a['v'][q].sum()
    return (float(a['e'][q].sum() / np.sqrt(s)) if s > 0 else np.nan), int(q.sum()), (float(100 * a['e'][q].mean()) if q.any() else np.nan), (float(a['lucro'][q].mean()) if q.any() else np.nan)


def replica(base, B, quantos=40):
    """Escolhe no treino europeu, só com variáveis que existem nas duas bases, e confirma nas épocas seguintes e no Goal-ROI (2 h antes)."""
    M, A = co.ler_mesa(base, 'europa', 'PRE')
    tr, vl, te = co.periodos(M, 'europa', np.isfinite(M['hg']))
    dep = vl | te
    V = M['V']
    M = dict(M, V={k: V[k] for k in COMUNS}, D={k: M['D'][k] for k in COMUNS})
    X, L = am.gerar(M, tr, co.CFG['condicoes'])
    nomes = [k for k in A if k in EQUIV]
    E, W = np.stack([A[k]['e'] for k in nomes], 1), np.stack([A[k]['v'] for k in nomes], 1)
    d = np.isfinite(E) & np.isfinite(W)
    f = co.CFG['motor']['n_min_europa']
    C = mo.pesquisar(X[tr], np.array([l_['var'] for l_ in L]), d[tr], E[tr], W[tr], np.zeros((0, tr.sum(), len(nomes)), np.float32), {k: 80 * f for k in (1, 2, 3, 4)}, 2., 2, None, 0, lambda *x: None)
    o, k, c, nt, z = mo.juntar(C)
    s = np.where(z > 1.645)[0]
    esc = s[va.diversos(X[tr], k[s], c[s], z[s], quantos, co.CFG['seleccao']['semelhanca_max'], d[tr])]
    M2 = at.mesa(B, 'T2')
    A2 = at.apostas(B, M2)
    out = []
    for e in esc:
        ats = [L[x] for x in c[e] if x >= 0]
        nm = nomes[k[e]]
        m = np.logical_and.reduce([am.aplicar(M, a) for a in ats])
        m2 = np.logical_and.reduce([am.aplicar(M2, a) for a in ats])
        a1, a2, a3 = z_(A[nm], m & tr), z_(A[nm], m & dep), z_(A2[EQUIV[nm]], m2)
        # soma dos resíduos das duas amostras que não escolheram o padrão
        s1, s2 = (np.nansum(a['v'][q & np.isfinite(a['e'])]) for a, q in ((A[nm], m & dep), (A2[EQUIV[nm]], m2)))
        zc = (a2[0] * np.sqrt(s1) + (a3[0] if np.isfinite(a3[0]) else 0) * np.sqrt(s2)) / np.sqrt(s1 + s2)
        out.append(dict(aposta=A[nm]['texto'], alvo=nm, condicoes=[a['texto'] for a in ats], z_treino=a1[0], n_treino=a1[1], pp_treino=a1[2], z_depois=a2[0], n_depois=a2[1], pp_depois=a2[2], roi_depois=a2[3],
                        z_goalroi=a3[0], n_goalroi=a3[1], pp_goalroi=a3[2], roi_goalroi=a3[3], z_junto=float(zc), p_junto=float(n.p_unilateral(zc))))
    for r, a in zip(out, n.bh([r['p_junto'] for r in out])[1]):
        r['p_corrigido'] = float(a)
    zt, zd, zg = (np.array([r[q] for r in out], float) for q in ('z_treino', 'z_depois', 'z_goalroi'))
    g = np.isfinite(zg)
    return dict(avaliadas=int(sum(x.avaliadas for x in C.values())), candidatos=len(out), corr_depois=float(np.corrcoef(zt, zd)[0, 1]), corr_goalroi=float(np.corrcoef(zd[g], zg[g])[0, 1]),
                z_medio_depois=float(zd.mean()), z_medio_goalroi=float(zg[g].mean()), linhas=sorted(out, key=lambda r: r['p_junto']))


# ------------------------------------------------------------------------------------------ o empate em jogos de poucos golos
def conta(y, odd, dia, m):
    q = m & np.isfinite(odd) & (odd > 1)
    if q.sum() < 20:
        return dict(n=int(q.sum()))
    r = n.ic_dias(np.where(y[q], odd[q] - 1, -1.), dia[q])
    return dict(n=int(q.sum()), roi=float(r[0]), lo=float(r[1]), hi=float(r[2]), odd=float(odd[q].mean()))


def empate(base, B):
    X = np.load(Path(base) / 'europa.npz')
    R = dict(limiar=LAM, europa={}, goalroi={}, faixas=[], limiares=[], ligas=[], epocas=[])
    casas = {'Bet365': 'B365', 'média das casas': 'Avg', 'melhor odd': 'Max', 'Pinnacle': 'P', 'Betfair Exchange': 'BFE'}
    for rel in ('PRE', 'FECHO'):
        M, A = co.ler_mesa(base, 'europa', rel)
        a, lam, i, j, ep, dia = A['emp'], M['lam'], M['t'], M['j'], M['epoca'], M['dia']
        y = M['hg'] == M['ag']
        ok = np.isfinite(a['e']) & np.isfinite(lam)
        od = {k: X['o_%s_ml%d' % (c, i)][j] for k, c in casas.items()}
        m = ok & (lam <= LAM)
        # três maneiras de tirar a margem
        o3 = X['o_Avg_ml%d' % i][j]
        q = 1 / o3
        s_ = q.sum(1, keepdims=True)
        adit = (q - (s_ - 1) / 3)[:, 1]
        z1, k1, pp, _ = z_(a, m)
        r = dict(n=k1, empates=float(y[m].mean()), previsto=float(a['p'][m].mean()), z=z1, excesso_pp=pp, previsto_proporcional=float(np.nanmean(n.proporcional(o3)[m, 1])), previsto_aditivo=float(np.nanmean(adit[m])),
                 casas={k: conta(y, o[:, 1], dia, m) for k, o in od.items()}, todos_os_empates={k: conta(y, o[:, 1], dia, ok) for k, o in od.items()})
        tr = np.isin(ep, co.CFG['divisao']['europa']['treino'])
        r['periodos'] = {nm: dict(zip(('z', 'n', 'pp', 'roi'), z_(a, m & t))) for nm, t in (('treino', tr), ('depois', ~tr))}
        R['europa'][rel] = r
        if rel == 'PRE':
            R['clv'] = dict(movimento_pp=float(100 * np.nanmean((a['p0'] - a['p'])[m])), bet365=[float(x) for x in n.ic_dias((od['Bet365'][:, 1] * a['p0'] - 1)[m], dia[m])], melhor=[float(x) for x in n.ic_dias((od['melhor odd'][:, 1] * a['p0'] - 1)[m], dia[m])])
            for s in np.unique(ep):
                t = m & (ep == s)
                z2 = z_(a, t)
                R['epocas'].append(dict(epoca=str(s), n=z2[1], empates=float(y[t].mean()), previsto=float(a['p'][t].mean()), z=z2[0], **{k: conta(y, od[c][:, 1], dia, t).get('roi') for k, c in (('roi_bet365', 'Bet365'), ('roi_melhor', 'melhor odd'), ('roi_pinnacle', 'Pinnacle'))}))
            for s in np.unique(M['liga']):
                t = m & (M['liga'] == s)
                if t.sum() >= 100:
                    z2 = z_(a, t)
                    R['ligas'].append(dict(liga=str(s), n=z2[1], empates=float(y[t].mean()), previsto=float(a['p'][t].mean()), z=z2[0], roi_melhor=conta(y, od['melhor odd'][:, 1], dia, t).get('roi'), roi_bet365=conta(y, od['Bet365'][:, 1], dia, t).get('roi')))
            Me, Ae, ye, oe = M, a, y, od
    G = {}
    x = np.load(Path(base) / 'casas.npz')
    mx = x['x_viva'] & (x['x_f'] == 0)
    kx = x['jogo'][x['x_j'][mx]].astype(np.int64) * 4 + x['x_g'][mx]
    o_ = np.argsort(kx)
    kx, ox = kx[o_], x['x_o'][mx][o_, 1]
    for rel in ('T6', 'T2', 'T0'):
        M = at.mesa(B, rel)
        a = at.apostas(B, M)['emp']
        lam = M['V']['lam']
        m = np.isfinite(a['e']) & (lam <= LAM)
        y = a['fr'] > 0
        z1, k1, pp, roi = z_(a, m)
        r = dict(n=k1, empates=float(y[m].mean()), previsto=float(a['p'][m].mean()), z=z1, p=float(n.p_unilateral(z1)), excesso_pp=pp, pinnacle=conta(y, a['odd'], M['dia'], m))
        if rel != 'T0':
            kk = M['j'].astype(np.int64) * 4 + (1 if rel == 'T6' else 2)
            i = np.clip(np.searchsorted(kx, kk), 0, len(kx) - 1)
            o1 = np.where(kx[i] == kk, ox[i], np.nan)
            r['xbet'] = conta(y, o1, M['dia'], m)
        else:
            r['fecho'] = True
        r['fora_do_limiar'] = dict(zip(('z', 'n', 'pp', 'roi'), z_(a, np.isfinite(a['e']) & (lam > LAM))))
        G[rel] = (M, a, y, lam)
        R['goalroi'][rel] = r
    b = [0, 2.0, 2.2, 2.3, 2.4, 2.5, 2.6, 2.8, 3.0, 3.4, 9]
    M2, a2, _, l2 = G['T2']
    tr = np.isin(Me['epoca'], co.CFG['divisao']['europa']['treino'])
    for c, d in zip(b[:-1], b[1:]):
        r = dict(de=c, ate=d)
        for nm, aa, q in (('treino', Ae, (Me['lam'] > c) & (Me['lam'] <= d) & tr), ('depois', Ae, (Me['lam'] > c) & (Me['lam'] <= d) & ~tr), ('goalroi', a2, (l2 > c) & (l2 <= d))):
            z2 = z_(aa, q)
            r[nm] = dict(z=z2[0], n=z2[1], pp=z2[2], roi=z2[3])
        R['faixas'].append(r)
    for t in (2.0, 2.1, 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8):
        z1, z2 = z_(Ae, Me['lam'] <= t), z_(a2, l2 <= t)
        R['limiares'].append(dict(ate=t, europa=dict(zip(('z', 'n', 'pp', 'roi'), z1)), melhor=conta(ye, oe['melhor odd'][:, 1], Me['dia'], np.isfinite(Ae['e']) & (Me['lam'] <= t)).get('roi'), goalroi=dict(zip(('z', 'n', 'pp', 'roi'), z2))))
    # ataques, com o mesmo código dos outros padrões
    at_ = [dict(var='lam', op='<=', lim=LAM)]
    C1, C2 = ad.Contexto('R-EU-PRE', base), ad.Contexto('R-T2', base)
    R['ataques_europa'] = ad.atacar(C1, 'emp', at_, B)
    R['ataques_goalroi'] = ad.atacar(C2, 'emp', at_, B)
    # e se o goal-roi não tiver nada a ver? junta as duas amostras que não escolheram o limiar
    pe, pg = R['europa']['PRE']['periodos']['depois'], R['goalroi']['T2']
    dv = 1 - np.isin(Me['epoca'], co.CFG['divisao']['europa']['treino'])
    s1 = np.nansum(Ae['v'][(Me['lam'] <= LAM) & (dv > 0) & np.isfinite(Ae['e'])])
    s2 = np.nansum(a2['v'][(l2 <= LAM) & np.isfinite(a2['e'])])
    z = (pe['z'] * np.sqrt(s1) + pg['z'] * np.sqrt(s2)) / np.sqrt(s1 + s2)
    R['junto'] = dict(z=float(z), p=float(n.p_unilateral(z)), n=pe['n'] + pg['n'])
    ef, dp = .03, .46
    R['prova'] = dict(efeito_pp=100 * ef, jogos=int(np.ceil(((1.96 + .84) * dp / ef) ** 2)))
    return R


def main(base, saida, fala=print, so=None):
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    if so != 'empate':
        pesquisar(base, saida, fala)
    B = at.Base(base)
    R = dict(replica=replica(base, B), empate=empate(base, B))
    json.dump(R, open(saida / 'precos.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--so', choices=['empate'], help='salta a pesquisa e refaz só a réplica e o estudo do empate')
    a = c.parse_args()
    R = main(a.base, a.saida, lambda *x: print(*x, flush=True), a.so)
    r = R['replica']
    print('réplica', {k: v for k, v in r.items() if k != 'linhas'})
    for x in r['linhas'][:15]:
        print('  %-28s %-90s treino z%.1f n%d %+.1fpp | depois z%.1f n%d %+.1fpp ROI %+.1f%% | goal-roi z%.1f n%d %+.1fpp ROI %+.1f%% | junto z%.2f p%.4f corr %.3f' % (
            x['aposta'], ' E '.join(x['condicoes']), x['z_treino'], x['n_treino'], x['pp_treino'], x['z_depois'], x['n_depois'], x['pp_depois'], 100 * x['roi_depois'], x['z_goalroi'], x['n_goalroi'], x['pp_goalroi'], 100 * x['roi_goalroi'], x['z_junto'], x['p_junto'], x['p_corrigido']))
    print(json.dumps(R['empate'], ensure_ascii=False, default=float)[:9000])
