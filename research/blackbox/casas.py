"""Fases 6 e 8: comparar casas. Apostar quando uma casa paga mais do que o preço justo da Pinnacle à mesma hora.

  python3 research/blackbox/casas.py --fonte PASTA/data/fd --base PASTA --saida PASTA

A regra não saiu da pesquisa: é a de Kaunitz, Zhong e Kreiner (arXiv 1710.02824), com a Pinnacle no lugar do consenso.
  aposta se  odd da casa × probabilidade justa da Pinnacle − 1 > limiar          limiares 0, 2, 3 e 5 %, todos mostrados

Juízes
  fecho da Pinnacle   valor da odd apanhada face ao preço justo da Pinnacle no fecho
  fecho da média      o mesmo com a média das casas: apanha um erro que a Pinnacle tenha tido à sexta e mantido até ao fecho
  resultado           ROI

Europa: 1X2, Mais/Menos 2,5 e handicap, odds de sexta ou terça à tarde. No handicap só se julga pelo fecho quando a linha não mudou.
Goal-ROI: 1xBet (OddsPapi, odd em vigor às 6 h e às 2 h) contra a Pinnacle da recolha própria, que tem hora.
"""
import argparse
import hashlib
import json
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atributos as at  # noqa: E402
import backtest as bt  # noqa: E402
import correr as co  # noqa: E402
import empate as em  # noqa: E402
import europa as eu  # noqa: E402
import nucleo as n  # noqa: E402

warnings.filterwarnings('ignore')
MERC = {'1x2': '1X2', 'ou': 'Mais/Menos de 2,5', 'ah': 'handicap'}
CASAS = {'Max': 'melhor odd', 'B365': 'Bet365', 'BW': 'bwin', 'IW': 'Interwetten', 'WH': 'William Hill', 'VC': 'VC Bet', 'BF': 'Betfair', '1XB': '1xBet', 'BFE': 'Betfair Exchange', 'BMGM': 'BetMGM'}
TRES = ('Max', 'B365', 'BFE')                                                                # as únicas com os três mercados
COMISSAO = {'BFE': (.02, .05)}                                                                # a bolsa cobra sobre o que se ganha: conta a odd já descontada
LIM, CAP = .02, 15.
METODOS = {'potência': n.potencia, 'proporção': n.proporcional, 'Shin': em.shin}


class Casas:
    def __init__(self, fonte):
        L = self.L = eu.ler(fonte)
        self.dia = np.array([eu.data(z['Date']) for z in L])
        self.ep, self.liga = np.array([z['epoca'] for z in L]), np.array([z['Div'] for z in L])
        hg, ag, h0, h1 = (eu.num(L, c) for c in ('FTHG', 'FTAG', 'AHh', 'AHCh'))
        u = lambda *x: np.stack(x, 1).astype(float) * 2 - 1                                              # noqa: E731
        self.fr = {'1x2': u(hg > ag, hg == ag, hg < ag), 'ou': u(hg + ag > 2.5, hg + ag < 2.5), 'ah': np.stack([n.fraccao('ah', h0, 'home', hg, ag), n.fraccao('ah', h0, 'away', hg, ag)], 1)}
        self.mesma = {'1x2': np.ones(len(L), bool), 'ou': np.ones(len(L), bool), 'ah': h0 == h1}
        self.cache = {}
        d = co.CFG['divisao']['europa']
        self.per = {k: np.isin(self.ep, d[k]) for k in ('treino', 'validacao', 'teste')}

    def odds(self, m, b, fim=False):
        k = (m, b, fim)
        if k not in self.cache:
            c = 'C' if fim else ''
            p = 'P' if b == 'PS' and m != '1x2' else b
            cols = [b + c + x for x in 'HDA'] if m == '1x2' else [p + c + '>2.5', p + c + '<2.5'] if m == 'ou' else [p + c + 'AHH', p + c + 'AHA']
            O = np.stack([eu.num(self.L, x) for x in cols], 1)
            O[~(O > 1).all(1)] = np.nan
            s = (1 / O).sum(1)
            O[(s < .97) | (s > 1.25)] = np.nan
            self.cache[k] = O
        return self.cache[k]

    def justa(self, m, b, fim, metodo):
        k = (m, b, fim, metodo)
        if k not in self.cache:
            O = self.odds(m, b, fim)
            P = np.full(O.shape, np.nan)
            q = np.isfinite(O).all(1)
            P[q] = METODOS[metodo](O[q])
            self.cache[k] = P
        return self.cache[k]

    def apostas(self, casa='Max', lim=LIM, mercados=tuple(MERC), cap=CAP, tecto=9., desconto=0., comissao=0., ref='PS', metodo='potência'):
        """Uma linha por aposta: jogo, odd apanhada, valor previsto, valor pelos dois fechos, lucro, probabilidade justa, mercado."""
        R = []
        for im, m in enumerate(mercados):
            O, f = 1 + (self.odds(m, casa) - 1) * (1 - comissao), self.justa(m, ref, False, metodo)
            v = O * f - 1
            i, c = np.where((v > lim) & (v <= tecto) & (O <= cap) & np.isfinite(self.fr[m]))
            o = O[i, c] * (1 - desconto)
            ok = np.where(self.mesma[m][i], 1., np.nan)
            R.append(np.c_[i, o, o * f[i, c] - 1, o * self.justa(m, 'PS', True, metodo)[i, c] * ok - 1, o * self.justa(m, 'Avg', True, metodo)[i, c] * ok - 1, n.lucro(self.fr[m][i, c], o), f[i, c], np.full(len(i), im), self.fr[m][i, c]])
        return np.concatenate(R)


def ic(x, d):
    q = np.isfinite(x)
    if q.sum() < 30:
        return dict(n=int(q.sum()))
    m, lo, hi = n.ic_dias(x[q], d[q])
    i = np.unique(d[q], return_inverse=True)[1]
    s = np.bincount(i, x[q])
    z = float(s.sum() / np.sqrt((s ** 2).sum()))
    return dict(n=int(q.sum()), media=float(m), lo=float(lo), hi=float(hi), z=z, p=float(n.p_unilateral(z)), dias=int(len(s)))


def resumo(R, dia):
    if not len(R):
        return dict(n=0)
    d = dia[R[:, 0].astype(int)]
    g = R[np.lexsort((R[:, 0], d.astype(int))), 5]
    return dict(n=int(len(R)), jogos=int(len(np.unique(R[:, 0]))), odd=float(R[:, 1].mean()), previsto=float(R[:, 2].mean()), pinnacle=ic(R[:, 3], d), media=ic(R[:, 4], d), roi=ic(R[:, 5], d),
                lucro=float(g.sum()), queda_max=n.queda_maxima(g), factor=float(g[g > 0].sum() / max(-g[g < 0].sum(), 1e-9)))


def banca(R, dia):
    """Kelly a um quarto, 2 % por aposta e 10 % por dia. Só há o dia, sem hora: tudo o que é do mesmo dia é apostado antes de saber resultados."""
    d = dia[R[:, 0].astype(int)].astype('datetime64[s]').astype(np.int64)
    L = [dict(t=int(t), fim=int(t) + 86399, odd=float(r[1]), p=float(min(r[6], .99)), fr=float(r[8]), dia=str(t)) for t, r in zip(d, R)]
    return bt.banca(L, None)


def frescura(C):
    """A odd da Pinnacle desta fonte está actual? Por época: jogos com o 1X2 igual à sexta ou terça e no fecho, e distância à média das casas."""
    out = []
    for s in np.unique(C.ep):
        r = dict(epoca=str(s))
        for b in ('PS', 'Avg'):
            a, f = C.odds('1x2', b), C.odds('1x2', b, True)
            q = (C.ep == s) & np.isfinite(a).all(1) & np.isfinite(f).all(1)
            r['iguais_' + b], r['n_' + b] = float((np.abs(a[q] - f[q]) < 1e-9).all(1).mean()) if q.sum() >= 50 else None, int(q.sum())
        for nm, fim in (('pre', False), ('fecho', True)):
            x, y = C.justa('1x2', 'PS', fim, 'potência'), C.justa('1x2', 'Avg', fim, 'potência')
            q = (C.ep == s) & np.isfinite(x).all(1) & np.isfinite(y).all(1)
            r['distancia_' + nm] = float(100 * np.abs(x[q] - y[q]).mean()) if q.sum() >= 50 else None
        out.append(r)
    return out


def europa(C):
    dia, out = C.dia, {}
    P = {**C.per, 'depois do treino': ~C.per['treino'], 'tudo': np.ones(len(dia), bool)}
    fatia = lambda R, q: R[q[R[:, 0].astype(int)]]                                                       # noqa: E731
    R2 = C.apostas()
    out['limiares'] = [dict(limiar=lim, periodo=k, **resumo(fatia(R, q), dia)) for lim in (0., .02, .03, .05) for R in [C.apostas(lim=lim)] for k, q in P.items()]
    out['mercados'] = [dict(mercado=MERC[m], periodo=k, **resumo(fatia(R, q), dia)) for m in MERC for R in [C.apostas(mercados=(m,))] for k, q in P.items()]
    out['epocas'] = [dict(epoca=str(s), **resumo(fatia(R2, C.ep == s), dia)) for s in np.unique(C.ep) if (C.ep[R2[:, 0].astype(int)] == s).sum() >= 30]
    out['ligas'] = [dict(liga=str(s), **resumo(fatia(R2, C.liga == s), dia)) for s in np.unique(C.liga)]
    out['casas'] = []
    for b, nm in CASAS.items():
        for com in COMISSAO.get(b, (0.,)):
            R = C.apostas(b, mercados=tuple(MERC) if b in TRES else ('1x2',), comissao=com)
            if len(R) >= 100:
                out['casas'].append(dict(casa=nm + (', comissão de %d %%' % round(100 * com) if com else ''), mercados='os três' if b in TRES else '1X2', epocas=sorted({str(x) for x in C.ep[R[:, 0].astype(int)]}), **resumo(R, dia),
                                         depois=resumo(fatia(R, P['depois do treino']), dia)))
    out['tectos'] = [dict(tecto=None if cap > 1e6 else cap, periodo=k, **resumo(fatia(R, P[k]), dia)) for cap in (5., 10., 15., 30., 1e9) for R in [C.apostas(cap=cap)] for k in ('tudo', 'depois do treino')]
    out['frescura'] = frescura(C)
    # sem a Pinnacle: a média das casas como referência, que existe em todas as épocas
    R = C.apostas(ref='Avg')
    out['sem_pinnacle'] = [dict(periodo=k, **resumo(fatia(R, q), dia)) for k, q in P.items()]
    out['banca'] = {k: banca(fatia(R2, P[k]), dia) for k in ('treino', 'depois do treino', 'tudo')}
    # ataques, só com as épocas que vêm depois do treino
    q = P['depois do treino']
    base = fatia(R2, q)
    A = {}

    def ataque(nome, R, juiz=3, passa=None):
        x = ic(R[:, juiz], dia[R[:, 0].astype(int)])
        A[nome] = dict(**x, resiste=bool(x.get('p', 1) < .05 and x['media'] > 0) if passa is None else bool(passa))
    j = base[:, 0].astype(int)
    for nm, g in (('sem a melhor liga', C.liga), ('sem o melhor dia', dia)):
        u, i = np.unique(g[j], return_inverse=True)
        k = np.bincount(i, np.nan_to_num(base[:, 3])).argmax()
        ataque(nm, base[i != k])
    c = np.nanquantile(base[:, 3], .99)
    ataque('sem o 1 % de maior valor', base[~(base[:, 3] > c)])
    ataque('odds até 5', fatia(C.apostas(cap=5.), q))
    ataque('valor previsto até 5 % (sem preços suspeitos)', fatia(C.apostas(tecto=.05), q))
    for m in ('proporção', 'Shin'):
        ataque('margem tirada por ' + m, fatia(C.apostas(metodo=m), q))
    ataque('preço 1 % pior do que o publicado', fatia(C.apostas(desconto=.01), q))
    ataque('preço 2 % pior do que o publicado', fatia(C.apostas(desconto=.02), q))
    ataque('outro juiz: fecho da média das casas', base, 4)
    ataque('outro juiz e preço 1 % pior', fatia(C.apostas(desconto=.01), q), 4)
    l_ = [x for x in out['ligas']]
    pos = [ic(base[C.liga[j] == x['liga'], 3], dia[j[C.liga[j] == x['liga']]]) for x in l_]
    pos = [x['media'] > 0 for x in pos if x.get('media') is not None]
    A['ligas com valor positivo'] = dict(n=len(pos), a_favor=int(sum(pos)), resiste=sum(pos) > .55 * len(pos))
    A['épocas com valor positivo'] = dict(n=len(out['epocas']), a_favor=int(sum(x['pinnacle']['media'] > 0 for x in out['epocas'])), resiste=sum(x['pinnacle']['media'] > 0 for x in out['epocas']) >= .75 * len(out['epocas']))
    x = ic(base[:, 5], dia[j])
    A['lucro nos resultados, com margem'] = dict(**x, resiste=x['lo'] > 0)
    out['ataques'] = A
    # quantas apostas chegam para provar um valor de 1 %, e quantas para o provar pelos resultados
    out['chega'] = dict(desvio_valor=float(np.nanstd(R2[:, 3])), desvio_lucro=float(np.std(R2[:, 5])), **{k: int(np.ceil(((1.96 + .84) * np.nanstd(R2[:, c]) / .01) ** 2)) for k, c in (('apostas_pelo_fecho', 3), ('apostas_pelo_resultado', 5))})
    return out


FAM, LADO = ('ml', 'ah', 'tot', 'tt_home', 'tt_away'), (('home', 'draw', 'away'), ('home', 'away'), *(('over', 'under'),) * 3)


def goalroi(base):
    """1xBet contra a Pinnacle da recolha própria: a mesma linha, viva nas duas à hora da decisão. O fecho é o da mesma linha, se ainda existir."""
    B = at.Base(base)
    z, V = np.load(Path(base) / 'casas.npz'), np.load(Path(base) / 'linhas.npz')
    na = np.load(B.painel)['pH'].shape[0]
    chave = lambda j, f, L, i: ((np.asarray(j, np.int64) * 5 + f) * 256 + np.round((np.nan_to_num(L) + 20) * 4).astype(np.int64)) * 4 + i      # noqa: E731
    s = V['j'] < na
    k = chave(V['j'][s], V['f'][s], V['L'][s], V['i'][s])
    o = np.argsort(k)
    K, P = k[o], V['p'][s][o]

    def acha(q):
        i = np.clip(np.searchsorted(K, q), 0, len(K) - 1)
        return np.where(K[i] == q, i, -1)
    m = z['x_viva']
    xj, xf, xL, xg, xo = z['jogo'][z['x_j'][m]], z['x_f'][m], z['x_L'][m], z['x_g'][m], z['x_o'][m]
    out = []
    for g, hora in ((1, '6 h'), (2, '2 h')):
        s = (xg == g) & (xj < na)
        j, f, L, ox = xj[s], xf[s], xL[s], xo[s]
        ia, ic_ = acha(chave(j, f, L, g)), acha(chave(j, f, L, 3))
        T = []
        for ff in range(5):
            for c, la in enumerate(LADO[ff]):
                i = np.where((f == ff) & (ia >= 0) & np.isfinite(ox[:, c]) & (ox[:, c] >= 1.1) & (ox[:, c] <= CAP))[0]
                T.append(np.c_[j[i], ox[i, c], ox[i, c] * P[ia[i], c] - 1, np.where(ic_[i] >= 0, ox[i, c] * P[np.maximum(ic_[i], 0), c] - 1, np.nan), n.lucro(n.fraccao(FAM[ff], L[i], la, B.hg[j[i]], B.ag[j[i]]), ox[i, c])])
        T = np.concatenate(T)
        jogos = len(np.unique(T[:, 0]))
        T = T[np.lexsort((-T[:, 2], T[:, 0]))]
        for lo, hi, nm in ((-9, 0, 'abaixo do justo'), (0, .02, '0 a 2 %'), (.02, .10, '2 a 10 %'), (.10, 9, 'mais de 10 % (preço suspeito)')):
            q = (T[:, 2] > lo) & (T[:, 2] <= hi)
            d = B.dia[T[:, 0].astype(int)]
            out.append(dict(hora=hora, grupo=nm, jogos_vistos=jogos, n=int(q.sum()), jogos=int(len(np.unique(T[q, 0]))), previsto=float(T[q, 2].mean()), pinnacle=ic(T[q, 3], d[q]), roi=ic(T[q, 4], d[q])))
        q = np.where((T[:, 2] > .02) & (T[:, 2] <= .10))[0]
        q = q[np.r_[True, T[q[1:], 0] != T[q[:-1], 0]]]
        out.append(dict(hora=hora, grupo='2 a 10 %, uma por jogo', jogos_vistos=jogos, n=len(q), jogos=len(q), previsto=float(T[q, 2].mean()), pinnacle=ic(T[q, 3], d[q]), roi=ic(T[q, 4], d[q])))
    return out


def main(fonte, base, saida):
    C = Casas(fonte)
    E = europa(C)
    G = goalroi(base)
    # contagem das regras: 4 limiares, 3 mercados, cada casa à parte, a média como referência e 6 variantes nos ataques
    f = lambda p: next(x for x in E['limiares'] if x['limiar'] == LIM and x['periodo'] == p)               # noqa: E731
    va, te = f('validacao'), f('teste')
    rep = [x for x in G if x['grupo'] == '2 a 10 %, uma por jogo']
    passa = va['pinnacle']['p'] < .05 / 3 and va['pinnacle']['media'] > 0                                  # três limiares com valor pedido
    if not passa or te['pinnacle']['media'] <= 0:
        cl = 'REJEITADO'
    elif te['pinnacle']['p'] >= .05:
        cl = 'EXPLORATÓRIO'
    elif not all(x['resiste'] for x in E['ataques'].values()):
        cl = 'PROMETEDOR'
    else:
        cl = 'ROBUSTO' if all(x['pinnacle'].get('p', 1) < .01 for x in rep) else 'VALIDADO'
    R = dict(id='BB-CASAS-' + hashlib.sha256(Path(__file__).read_bytes() + json.dumps(co.CFG['divisao']['europa']).encode()).hexdigest()[:10], classe=cl, regras_testadas=4 + len(MERC) + len(E['casas']) - 1 + 1 + 6, jogos=len(C.L), europa=E, goalroi=G)
    json.dump(R, open(Path(saida) / 'casas.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for x in ('fonte', 'base', 'saida'):
        c.add_argument('--' + x, required=True)
    a = c.parse_args()
    R = main(a.fonte, a.base, a.saida)
    t = lambda x: '%+.2f %% (%+.2f a %+.2f)' % (100 * x['media'], 100 * x['lo'], 100 * x['hi']) if x.get('media') is not None else '— n%d' % x['n']      # noqa: E731
    linha = lambda nm, x: print('%-52s n %6d odd %.2f previsto %+.1f %% | fecho Pinnacle %s | fecho média %s | ROI %s | lucro %+.0f u, queda %.0f u' % (nm, x['n'], x['odd'], 100 * x['previsto'], t(x['pinnacle']), t(x['media']), t(x['roi']), x['lucro'], x['queda_max']))      # noqa: E731
    E = R['europa']
    print(R['id'], R['classe'])
    for x in E['limiares']:
        linha('melhor odd > %.0f %%, %s' % (100 * x['limiar'], x['periodo']), x)
    for k, nm in (('mercados', 'mercado'), ('epocas', 'epoca'), ('casas', 'casa')):
        for x in E[k]:
            linha('%s %s' % (x[nm], x.get('periodo', '')), x)
    for x in E['sem_pinnacle']:
        linha('sem Pinnacle, %s' % x['periodo'], x)
    print('banca', E['banca'], '\nchega', E['chega'])
    for k, x in E['ataques'].items():
        print('  ', 'resiste' if x['resiste'] else 'FALHA  ', k, t(x) if 'media' in x else x)
    for x in R['goalroi']:
        print('goal-roi', x['hora'], '%-32s' % x['grupo'], 'n %5d jogos %4d de %4d previsto %+.1f %% | fecho mesma linha %s | ROI %s' % (x['n'], x['jogos'], x['jogos_vistos'], 100 * x['previsto'], t(x['pinnacle']), t(x['roi'])), 'p %.4f' % x['pinnacle'].get('p', 1))
