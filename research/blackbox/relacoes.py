"""Fases 6 e 8: relações entre mercados, entre casas e ao longo do dia; eficiência do preço e CLV.

  python3 research/blackbox/relacoes.py --base PASTA --saida PASTA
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
import modelos as mo  # noqa: E402
import nucleo as n  # noqa: E402

warnings.filterwarnings('ignore')
SEM = co.CFG['semente']


def reg(y, X, g):
    """Mínimos quadrados com erros agrupados por dia. X sem constante. -> [(coef, t)], n, R²"""
    X = np.asarray(X, float).reshape(len(y), -1)
    m = np.isfinite(y) & np.isfinite(X).all(1)
    y, X, g = y[m], X[m], np.asarray(g)[m]
    Z = np.c_[np.ones(len(y)), X]
    C = np.linalg.inv(Z.T @ Z)
    b = C @ Z.T @ y
    u = (y - Z @ b)[:, None] * Z
    _, k = np.unique(g, return_inverse=True)
    S = np.zeros((k.max() + 1, Z.shape[1]))
    np.add.at(S, k, u)
    V = C @ (S.T @ S) @ C
    return [(float(b[i]), float(b[i] / np.sqrt(V[i, i]))) for i in range(1, len(b))], int(m.sum()), float(1 - ((y - Z @ b) ** 2).sum() / ((y - y.mean()) ** 2).sum())


def frente(x):
    y = x.astype(float).copy()
    for c in range(1, y.shape[1]):
        y[:, c] = np.where(np.isfinite(y[:, c]), y[:, c], y[:, c - 1])
    return y


# ------------------------------------------------------------------------------------ próprio mercado contra todos
PROPRIO = {'mais': ('lam', 'd_lam', 'q_o', 'q_u', 'mrg_tot'), 'ah_fav': ('sup', 'd_ah'), 'fav': ('pF', 'pD', 'd_pF', 'd_pD', 'd_pN', 'mrg_ml', 'd_mrg'), 'emp': ('pF', 'pD', 'd_pF', 'd_pD', 'd_pN', 'mrg_ml', 'd_mrg'),
           'gfav_mais': ('lamF', 'd_lF'), 'gnfav_mais': ('lamN', 'd_lN')}


def proprio_ou_todos(M, A, campo, onde, alvos):
    out = []
    ctx = ('fav_casa', 'topo', 'fem', 'jovem', 'fds', 'hora')
    for k in alvos:
        a = A[k]
        y = 100 * (a[campo] - a['p'])
        nomes = list(M['V'])
        own = [v for v in nomes if v.startswith(PROPRIO[k])]
        P = {}
        for nm, vs in (('proprio', own), ('todos', nomes), ('contexto', [v for v in nomes if v in ctx])):
            X = np.stack([M['V'][v] for v in vs], 1).astype(np.float32)
            for mod, novo in (('regressão', mo.Cumeeira), ('boosting', mo.lgb)):
                P[nm, mod] = mo.passo_a_passo(X, y, M['dia'], novo)
        P['deriva', ''] = mo.passo_a_passo(np.zeros((len(y), 1), np.float32), y, M['dia'], mo.Cumeeira)
        for mod in ('regressão', 'boosting'):
            m = np.isfinite(P['todos', mod]) & np.isfinite(P['proprio', mod]) & np.isfinite(y)
            _, g = np.unique(M['dia'][m], return_inverse=True)
            s = lambda v: np.bincount(g, v)                                                             # noqa: E731
            e0, ep, et, ed, ec = (s(y[m] ** 2), *(s((y[m] - P[q][m]) ** 2) for q in (('proprio', mod), ('todos', mod), ('deriva', ''), ('contexto', mod))))
            c = np.random.default_rng(SEM).multinomial(len(e0), np.ones(len(e0)) / len(e0), 3000)
            f = lambda v: float(100 * (1 - v.sum() / e0.sum()))                                          # noqa: E731
            d = 100 * (c @ (ep - et)) / (c @ e0)
            out.append(dict(onde=onde, alvo=k, modelo=mod, n=int(m.sum()), r2_deriva=f(ed), r2_contexto=f(ec), r2_proprio=f(ep), r2_todos=f(et), ganho=float(100 * (ep - et).sum() / e0.sum()),
                            ganho_lo=float(np.percentile(d, 2.5)), ganho_hi=float(np.percentile(d, 97.5))))
    return out


def europa_proprio(M, A):
    """Na Europa: só o próprio mercado (média das casas) contra tudo, por épocas."""
    own = {'emp': ('pF', 'pD'), 'fav': ('pF', 'pD'), 'ah_fav': ('sup',), 'o2.5': ('lam',)}
    ep, out = M['epoca'], []
    es = sorted(set(ep))
    for k, vs in own.items():
        a = A[k]
        y = 100 * (a['p0'] - a['p'])
        nomes = list(M['V'])
        casas = [v for v in nomes if v.startswith('dif_')]
        E = {}
        for nm, q in (('proprio', list(vs)), ('mercados', [v for v in nomes if v not in casas]), ('todos', nomes)):
            X = np.stack([M['V'][v] for v in q], 1).astype(np.float32)
            p = np.full(len(y), np.nan)
            for i, s in enumerate(es[2:], 2):
                t, u = np.isfinite(y) & np.isin(ep, es[:i]), np.isfinite(y) & (ep == s)
                p[u] = mo.lgb(reg_lambda=200., n_estimators=200, min_child_samples=300).fit(X[t], y[t]).predict(X[u])
            E[nm] = p
        m = np.isfinite(y) & np.isfinite(E['todos'])
        _, g = np.unique(M['dia'][m], return_inverse=True)
        s = {nm: np.bincount(g, (y[m] - p[m]) ** 2) for nm, p in E.items()}
        e0 = np.bincount(g, y[m] ** 2)
        c = np.random.default_rng(SEM).multinomial(len(e0), np.ones(len(e0)) / len(e0), 2000)
        r = dict(onde='Europa, pré ao fecho', alvo=k, modelo='boosting', n=int(m.sum()), **{'r2_' + nm: float(100 * (1 - v.sum() / e0.sum())) for nm, v in s.items()})
        for nm, a_, b_ in (('ganho_mercados', 'proprio', 'mercados'), ('ganho_casas', 'mercados', 'todos')):
            d = 100 * (c @ (s[a_] - s[b_])) / (c @ e0)
            r[nm] = [float(100 * (s[a_] - s[b_]).sum() / e0.sum()), float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))]
        out.append(r)
    return out


# --------------------------------------------------------------------------------------------- quem mexe primeiro
def lideranca(B, per):
    """Movimento de X nos últimos 60 min contra o de Y nos 60 min seguintes, descontado o movimento recente do próprio Y. 6 h antes até ao início."""
    z = np.load(B.painel)
    na = z['pH'].shape[0]
    s = np.where(np.nan_to_num(z['sup_ah'][:, 54]) >= 0, 1, -1)
    Q = {'1X2': frente(s[:, None] * z['sup_ml']), 'handicap': frente(s[:, None] * z['sup_ah']), 'golos': frente(z['lam']), 'golos casa': frente(z['lam_h']), 'golos fora': frente(z['lam_a']), 'empate': frente(100 * z['pD']) * .06}
    pts = np.arange(54, 70, 3)
    dia = B.dia[:na]
    out = []
    for x, y in ((x, y) for x in Q for y in Q if x != y):
        r = dict(de=x, para=y)
        for nm, m in per.items():
            Y = np.concatenate([(Q[y][:, c + 3] - Q[y][:, c])[m] for c in pts])
            X = np.stack([np.concatenate([(Q[k][:, c] - Q[k][:, c - 3])[m] for c in pts]) for k in (x, y)], 1)
            c, k, _ = reg(Y, np.clip(X, -.5, .5), np.tile(dia[m], len(pts)))
            r[nm] = dict(coef=c[0][0], t=c[0][1], proprio=c[1][0], t_proprio=c[1][1], n=k)
        out.append(r)
    return out


def sincronia(B):
    z = np.load(B.painel)
    Q = {'1X2': (z['pH'], .003), 'handicap': (z['sup_ah'], .01), 'golos': (z['lam'], .01), 'golos casa': (z['lam_h'], .01), 'golos fora': (z['lam_a'], .01)}
    D = np.stack([np.where(np.isfinite(d := np.diff(frente(q), axis=1)), np.abs(d) >= t, False) for q, t in Q.values()])
    k = D.sum(0)
    v = k[k > 0]
    return dict(fotografias_com_mudanca=int(len(v)), mudam_juntos={int(i): float((v == i).mean()) for i in range(1, 6)},
                par={'%s e %s' % (a, b): float((D[i] & D[j]).sum() / max((D[i] | D[j]).sum(), 1)) for i, a in enumerate(Q) for j, b in enumerate(Q) if i < j})


# ------------------------------------------------------------------------------------------- confirmação e assimetria
def confirmacao(M, A):
    """O movimento do favorito até às 2 h vale mais quando os golos o acompanham? Medido no que a odd faz a seguir e no resultado."""
    V = M['V']
    H, G, F = V['d_ah_ab_2'], V['d_lam_ab_2'], V['d_pF_ab_2']
    out = []
    a, m_ = A['ah_fav'], A['mais']
    for nm, m in (('favorito sobe, golos sobem', (H >= .08) & (G >= .08)), ('favorito sobe, golos parados', (H >= .08) & (np.abs(G) < .03)), ('favorito sobe, golos descem', (H >= .08) & (G <= -.08)),
                  ('favorito desce, golos sobem', (H <= -.08) & (G >= .08)), ('favorito desce, golos parados', (H <= -.08) & (np.abs(G) < .03)), ('favorito desce, golos descem', (H <= -.08) & (G <= -.08)),
                  ('favorito parado, golos sobem', (np.abs(H) < .03) & (G >= .08)), ('favorito parado, golos descem', (np.abs(H) < .03) & (G <= -.08)), ('tudo parado', (np.abs(H) < .03) & (np.abs(G) < .03))):
        r = dict(caso=nm)
        for k, b in (('ah_fav', a), ('mais', m_)):
            y = 100 * (b['p0'] - b['p'])
            q = m & np.isfinite(y)
            e = m & np.isfinite(b['e'])
            r[k] = dict(n_mov=int(q.sum()), mov=float(y[q].mean()) if q.any() else None, t_mov=float(y[q].mean() / n.ep_dias(y[q], M['dia'][q])) if q.sum() > 5 else None,
                        n_res=int(e.sum()), res=float(100 * b['e'][e].mean()) if e.any() else None, z_res=float(b['e'][e].sum() / np.sqrt(b['v'][e].sum())) if e.any() else None)
        out.append(r)
    del F
    return out


def assimetria(M, A):
    """Parte do movimento que se desfaz, separando subidas e descidas."""
    out = []
    for alvo, var, un in (('fav', 'd_pF_6_2', 'pp'), ('ah_fav', 'd_ah_6_2', 'golos'), ('mais', 'd_lam_6_2', 'golos'), ('gfav_mais', 'd_lF_6_2', 'golos'), ('gnfav_mais', 'd_lN_6_2', 'golos')):
        x = M['V'][var]
        y = 100 * (A[alvo]['p0'] - A[alvo]['p'])
        e = A[alvo]['e'] / np.where(A[alvo]['v'] > .01, A[alvo]['v'], np.nan)
        lim = np.nanpercentile(np.abs(x), 99)
        X = np.clip(x, -lim, lim)
        c, k, _ = reg(y, np.stack([np.maximum(X, 0), np.minimum(X, 0)], 1), M['dia'])
        c2, k2, _ = reg(e, X, M['dia'])
        out.append(dict(alvo=alvo, variavel=var, unidade=un, depois_de_subir=c[0], depois_de_descer=c[1], n=k, resultado=c2[0], n_resultado=k2))
    return out


def por_grupo(M, A, alvos=('mais', 'ah_fav')):
    """Deriva das 2 h ao início por tipo de jogo: onde está e onde não está."""
    V, J = M['V'], M['J']
    mg = V['mrg_ml']
    q = np.nanquantile(mg, [1 / 3, 2 / 3])
    G = {'margem 1X2 baixa': mg <= q[0], 'margem 1X2 média': (mg > q[0]) & (mg <= q[1]), 'margem 1X2 alta': mg > q[1], 'liga principal': V['topo'] == 1, 'feminino': V['fem'] == 1, 'jovem ou equipa B': V['jovem'] == 1,
         'favorito fraco (até 0,35 golos)': V['sup'] <= .35, 'favorito médio': (V['sup'] > .35) & (V['sup'] <= 1), 'favorito forte (mais de 1 golo)': V['sup'] > 1,
         'até 2,5 golos': V['lam'] <= 2.5, '2,5 a 3,2 golos': (V['lam'] > 2.5) & (V['lam'] <= 3.2), 'mais de 3,2 golos': V['lam'] > 3.2, 'dia de semana': V['fds'] == 0, 'fim de semana': V['fds'] == 1}
    del J
    out = []
    for nm, m in G.items():
        r = dict(grupo=nm)
        for k in alvos:
            y = 100 * (A[k]['p0'] - A[k]['p'])
            u = m & np.isfinite(y)
            r[k] = dict(n=int(u.sum()), mov=float(y[u].mean()), t=float(y[u].mean() / n.ep_dias(y[u], M['dia'][u])))
        out.append(r)
    return out


# -------------------------------------------------------------------------------------------------- as duas casas
def duas_casas(base, B):
    """1xBet contra Pinnacle às 6 h e às 2 h: quem segue quem, e quanto vale o atraso. Só linhas com prova nas duas casas."""
    z = np.load(Path(base) / 'casas.npz')
    jogo = z['jogo']

    def tab(pre):
        m = z[pre + '_viva'] & np.isin(z[pre + '_g'], (1, 2))
        k = ((z[pre + '_j'][m].astype(np.int64) * 5 + z[pre + '_f'][m]) * 256 + np.round((np.nan_to_num(z[pre + '_L'][m]) + 20) * 4).astype(np.int64)) * 4 + z[pre + '_g'][m]
        return k, z[pre + '_p'][m], z[pre + '_o'][m]
    kx, px, ox = tab('x')
    kp, pp, op = tab('p')
    o = np.argsort(kp)
    kp, pp, op = kp[o], pp[o], op[o]

    def casa(k):
        i = np.clip(np.searchsorted(kp, k), 0, len(kp) - 1)
        return np.where(kp[i] == k, i, -1)
    out = {}
    six = kx % 4 == 1
    k6 = kx[six]
    x6 = px[six]
    i6, i2 = casa(k6), casa(k6 + 1)
    s = np.argsort(kx)
    j2 = np.clip(np.searchsorted(kx[s], k6 + 1), 0, len(kx) - 1)
    ok2 = kx[s][j2] == k6 + 1
    x2 = np.where(ok2[:, None], px[s][j2], np.nan)
    ok = (i6 >= 0) & (i2 >= 0) & ok2
    f = (k6 // 4 // 256) % 5
    jx = (k6 // 4 // 256) // 5
    dia = B.dia[jogo[jx]]
    res = []
    for nm, q in (('1X2', f == 0), ('handicap', f == 1), ('total', f == 2), ('golos por equipa', f >= 3)):
        m = ok & q
        c = 0
        P6, P2, X6, X2 = pp[i6[m], c], pp[i2[m], c], x6[m, c], x2[m, c]
        g = 100 * (X6 - P6)
        a, k, r = reg(100 * (X2 - X6), g, dia[m])
        b, _, r2 = reg(100 * (P2 - P6), g, dia[m])
        d, _, r3 = reg(100 * (X2 - X6), 100 * (P2 - P6), dia[m])
        res.append(dict(mercado=nm, n=k, jogos=int(len(np.unique(jx[m]))), xbet_segue=a[0], r2_xbet=r, pinnacle_segue=b[0], r2_pinnacle=r2, mesma_janela=d[0], r2_mesma=r3))
    out['ajuste'] = res
    return out


def valor_xbet(base, B):
    """Quando a 1xBet paga acima do preço justo da Pinnacle na mesma linha: esse valor existe? Dois juízes: a mesma linha da Pinnacle 4 h depois
    (só para a decisão às 6 h) e o fecho limpo da recolha própria, tirado da linha principal. E o resultado."""
    z = np.load(Path(base) / 'casas.npz')
    jogo, F = z['jogo'], B.F
    fams, lados = ('ml', 'ah', 'tot', 'tt_home', 'tt_away'), (('home', 'draw', 'away'), ('home', 'away'), *(('over', 'under'),) * 3)

    def tab(pre):
        m = z[pre + '_viva']
        k = ((z[pre + '_j'][m].astype(np.int64) * 5 + z[pre + '_f'][m]) * 256 + np.round((np.nan_to_num(z[pre + '_L'][m]) + 20) * 4).astype(np.int64)) * 4 + z[pre + '_g'][m]
        o = np.argsort(k)
        return k[o], z[pre + '_p'][m][o], z[pre + '_o'][m][o]
    (kx, _, ox), (kp, pp, _) = tab('x'), tab('p')

    def acha(k):
        i = np.clip(np.searchsorted(kp, k), 0, len(kp) - 1)
        return np.where(kp[i] == k, i, -1)
    out = []
    for g, hora in ((1, '6 h'), (2, '2 h')):
        s = kx % 4 == g
        k, o = kx[s], ox[s]
        ip, i2 = acha(k), acha(k + 1) if g == 1 else np.full(s.sum(), -1)
        L, f, j = ((k // 4) % 256) / 4 - 20, (k // 4 // 256) % 5, jogo[(k // 4 // 256) // 5]
        R = []
        for ff in range(5):
            for c, lado in enumerate(lados[ff]):
                q = np.where((ip >= 0) & np.isfinite(o[:, c]) & (f == ff) & (o[:, c] >= 1.3) & (o[:, c] <= 5))[0]
                jq, od = j[q], o[q, c]
                lam = F['lam'][jq, 3]
                sup = np.where(np.isfinite(F['sup_ah'][jq, 3]), F['sup_ah'][jq, 3], F['sup_ml'][jq, 3])
                if ff == 0:
                    p0 = F[('pH', 'pD', 'pA')[c]][jq, 3]
                else:
                    if ff == 1:
                        a = at.p_handicap(L[q], lam, sup)
                    else:
                        la = lam if ff == 2 else F['lam_h' if ff == 3 else 'lam_a'][jq, 3]
                        a = np.full(len(q), np.nan)
                        for y in np.unique(L[q]):
                            u = (L[q] == y) & np.isfinite(la)
                            a[u] = n.p_over(la[u], y)
                    p0 = a if c == 0 else 1 - a
                fr = n.fraccao(fams[ff], L[q], lado, B.hg[jq], B.ag[jq])
                R.append(np.c_[jq, od * pp[ip[q], c] - 1, np.where(i2[q] >= 0, od * pp[np.maximum(i2[q], 0), c] - 1, np.nan), od * p0 - 1, n.lucro(fr, od)])
        T = np.concatenate(R)
        d = B.dia[T[:, 0].astype(int)]
        for a, b in ((-.02, 0), (0, .02), (.02, .05), (.05, .3)):
            m = (T[:, 1] > a) & (T[:, 1] <= b)
            r = dict(hora=hora, de=a, ate=b, n=int(m.sum()), jogos=int(len(np.unique(T[m, 0]))), agora=float(T[m, 1].mean()))
            for nm, c in (('quatro_horas', 2), ('fecho', 3), ('roi', 4)):
                q = m & np.isfinite(T[:, c])
                r[nm], r['n_' + nm] = [float(x) for x in n.ic_dias(T[q, c], d[q])] if q.sum() > 20 else None, int(q.sum())
            out.append(r)
    return out


def xbet_contra_fecho(base, B):
    """A odd da 1xBet às 6 h e às 2 h, avaliada pelo preço justo da Pinnacle na última fotografia (recolha própria). Só jogos nas duas recolhas."""
    z = np.load(Path(base) / 'casas.npz')
    FAM = {'ml': 0, 'ah': 1, 'tot': 2, 'tt_home': 3, 'tt_away': 4}
    m = z['x_viva']
    k = lambda j, f, L, g: ((j.astype(np.int64) * 5 + f) * 256 + np.round((np.nan_to_num(L) + 20) * 4).astype(np.int64)) * 4 + g      # noqa: E731
    kx, ox, px = k(z['jogo'][z['x_j'][m]], z['x_f'][m], z['x_L'][m], z['x_g'][m]), z['x_o'][m], z['x_p'][m]
    o = np.argsort(kx)
    kx, ox, px = kx[o], ox[o], px[o]
    out = []
    for rel, g in (('T6', 1), ('T2', 2)):
        M = at.mesa(B, rel)
        A = at.apostas(B, M)
        forte = M['V']['sup'] > .99
        caiu = M['V']['d_lam_ab_%s' % rel[1]] <= -.03
        for alvo in ('fav', 'nfav', 'ah_fav', 'ah_nfav', 'mais', 'menos', 'o2.5', 'o3.5', 'u2.5', 'gfav_mais'):
            a = A[alvo]
            c = np.where(a['lado'] == 'draw', 1, np.where(a['lado'] == 'away', np.where(a['fam'] == 'ml', 2, 1), np.where(a['lado'] == 'under', 1, 0)))
            kk = k(M['j'], np.vectorize(FAM.get)(a['fam']), a['L'], g)
            i = np.clip(np.searchsorted(kx, kk), 0, len(kx) - 1)
            tem = (kx[i] == kk) & np.isfinite(a['p0'])
            od = np.where(tem, ox[i, c], np.nan)
            v = 100 * (od * a['p0'] - 1)
            for nm, q in (('todos', tem), ('favorito com mais de 1 golo', tem & forte), ('golos tinham descido', tem & caiu), ('Pinnacle já 1,5 pp acima', tem & (100 * (a['p'] - np.where(tem, px[i, c], np.nan)) >= 1.5))):
                q = q & np.isfinite(v)
                if q.sum() < 40:
                    continue
                r = n.lucro(a['fr'], od)
                e = q & np.isfinite(r)
                x = n.ic_dias(v[q], M['dia'][q])
                roi = n.ic_dias(r[e], M['dia'][e]) if e.sum() > 20 else (np.nan,) * 3
                out.append(dict(hora=rel, alvo=alvo, aposta=a['texto'], grupo=nm, n=int(q.sum()), odd_1xbet=float(od[q].mean()), odd_pinnacle=float(np.nanmean(a['odd'][q])), valor=[float(b) for b in x],
                                valor_pinnacle=float(100 * np.nanmean(a['odd'][q] * a['p0'][q] - 1)), n_res=int(e.sum()), roi=[float(b) for b in roi]))
    return out


# ------------------------------------------------------------------------------------------------------- eficiência
def perda_por_instante(B):
    """Quanto melhora a previsão do mercado da abertura ao início, nos mesmos jogos (log loss, 1X2 e Mais/Menos na linha principal do fim)."""
    F, r = B.F, np.isfinite(B.hg)
    y = np.where(B.hg > B.ag, 0, np.where(B.hg == B.ag, 1, 2))
    P = np.stack([F['pH'], F['pD'], F['pA']], 2)
    out = []
    for nm, i in (('três instantes, as duas recolhas', (0, 1, 2)), ('quatro instantes, recolha própria', (0, 1, 2, 3))):
        m = r & np.isfinite(P[:, i, 0]).all(1)
        L = -np.log(P[m][:, i][np.arange(m.sum()), :, y[m]])
        d = [n.ic_dias(1000 * (L[:, k] - L[:, k - 1]), B.dia[m]) for k in range(1, len(i))]
        out.append(dict(amostra=nm, mercado='1X2', n=int(m.sum()), perda=[float(x) for x in L.mean(0)], mudanca_milesimas=[[float(v) for v in x] for x in d]))
        lam = F['lam'][:, i]
        q = r & np.isfinite(lam).all(1) & np.isfinite(F['L_tot'][:, i[-1]])
        Li = F['L_tot'][q, i[-1]]
        p = np.stack([np.concatenate([[n.p_over(a, b)] for a, b in zip(lam[q, c], Li)]) for c in range(len(i))], 1)
        fr = n.fraccao('tot', Li, 'over', B.hg[q], B.ag[q])
        L = -(np.clip(fr, 0, None)[:, None] * np.log(p) + np.clip(-fr, 0, None)[:, None] * np.log(1 - p))
        d = [n.ic_dias(1000 * (L[:, k] - L[:, k - 1]), B.dia[q]) for k in range(1, len(i))]
        out.append(dict(amostra=nm, mercado='golos', n=int(q.sum()), perda=[float(x) for x in L.mean(0)], mudanca_milesimas=[[float(v) for v in x] for x in d]))
    return out


def excesso(B):
    """O preço exagera? Resíduo do resultado contra o movimento já feito (log-odds). -1 = o movimento era todo ruído; 0 = certo."""
    out = []
    for rel in ('T6', 'T2', 'T0'):
        M = at.mesa(B, rel)
        A = at.apostas(B, M)
        t, g, s, cf = M['t'], M['g'], M['s'], M['casa_fav']
        lg = n.logit
        fv = np.where(cf[:, None], g['pH'], g['pA'])
        for nm, k, q in (('1X2, favorito', 'fav', lg(fv)), ('empate', 'emp', lg(g['pD'])), ('handicap', 'ah_fav', s[:, None] * g['sup_ah'] / .65), ('total de golos', 'mais', g['lam'] / .62), ('golos da casa', 'gcasa_mais', g['lam_h'] / .5),
                         ('golos do visitante', 'gvisi_mais', g['lam_a'] / .5)):
            a = A[k]
            for i in range(t):
                x = np.clip(q[:, t] - q[:, i], -1, 1)
                m = np.isfinite(a['e']) & np.isfinite(x) & (a['v'] > .01)
                y, v, x_ = a['e'][m], a['v'][m], x[m]
                w = (x_ * x_ * v).sum()
                b = (x_ * y).sum() / w
                _, h = np.unique(M['dia'][m], return_inverse=True)
                e = np.sqrt((np.bincount(h, x_ * (y - b * x_ * v)) ** 2).sum()) / w
                out.append(dict(mercado=nm, de=at.INST[i], ate=rel, coef=float(b), t=float(b / e), n=int(m.sum())))
    return out


def excesso_europa(M, A, X_=None):
    out = []
    for nm, k, v in (('1X2, favorito', 'fav', 'd_pF_ab_0'), ('empate', 'emp', 'd_pD_ab_0'), ('handicap', 'ah_fav', 'd_ah_ab_0'), ('Mais de 2,5', 'o2.5', 'd_lam_ab_0')):
        a = A[k]
        x = M['V'][v] / {'fav': 100 * .24, 'emp': 100 * .19, 'ah_fav': .65, 'o2.5': .62}[k]
        for s in ['todas', *sorted(set(M['epoca']))]:
            m = np.isfinite(a['e']) & np.isfinite(x) & (a['v'] > .01) & ((M['epoca'] == s) | (s == 'todas'))
            e, w, y = a['e'][m] - a['v'][m] * np.average(a['e'][m] / a['v'][m], weights=a['v'][m]), a['v'][m], np.clip(x[m], -1, 1)
            y = y - np.average(y, weights=w)
            z = (y * y * w).sum()
            b = (y * e).sum() / z
            _, h = np.unique(M['dia'][m], return_inverse=True)
            ep = np.sqrt((np.bincount(h, y * (e - b * y * w)) ** 2).sum()) / z
            out.append(dict(mercado=nm, epoca=s, coef=float(b), t=float(b / ep), n=int(m.sum())))
    return out


def relogio_do_preco(B):
    """Margem, deriva e valor líquido da odd à medida que o início se aproxima (jogos seguidos desde as 6 h, linha principal de cada momento)."""
    z = np.load(B.painel)
    G = z['grelha']
    na = z['pH'].shape[0]
    dia = B.dia[:na]
    mg = {k: frente(z[k]) for k in ('mrg_ml', 'mrg_ah', 'mrg_tot')}
    viu = np.isfinite(mg['mrg_tot'][:, 54])
    lam, sup = frente(z['lam']), frente(z['sup_ah'])
    s = np.where(sup[:, 54] >= 0, 1, -1)
    cf = np.where(np.isfinite(z['pH'][:, 54]), z['pH'][:, 54] >= z['pA'][:, 54], s > 0)
    pF = frente(np.where(cf[:, None], z['pH'], z['pA']))
    forte = np.abs(sup[:, 54]) > 1
    out = []
    lf, sf = lam[:, -1], sup[:, -1]
    for c in range(54, 73):
        r = dict(minutos=int(G[c]), **{k: float(100 * np.nanmean(v[viu, c])) for k, v in mg.items()}, deriva_fav=float(100 * np.nanmean((pF[:, c] - pF[:, 54])[viu])), deriva_golos=float(np.nanmean((lam[:, c] - lam[:, 54])[viu])),
                 deriva_ah=float(np.nanmean((s * (sup[:, c] - sup[:, 54]))[viu])))
        L, oa, ob = z['L_tot'][:, c].astype(float), z['oa_tot'][:, c].astype(float), z['ob_tot'][:, c].astype(float)
        m = viu & np.isfinite(L) & np.isfinite(lf)
        p = np.full(na, np.nan)
        for l_ in np.unique(L[m]):
            q = m & (L == l_)
            p[q] = n.p_over(lf[q], l_)
        Lh, ha, hb = z['L_ah'][:, c].astype(float), z['oa_ah'][:, c].astype(float), z['ob_ah'][:, c].astype(float)
        ph = at.p_handicap(np.where(viu, Lh, np.nan), lf, sf)
        of, ob_, pf = np.where(cf, ha, hb), np.where(cf, hb, ha), np.where(cf, ph, 1 - ph)
        for nm, v in (('mais', oa * p - 1), ('menos', ob * (1 - p) - 1), ('favorito', of * pf - 1), ('nao_favorito', ob_ * (1 - pf) - 1)):
            r['liq_' + nm] = float(100 * np.nanmean(v[viu]))
            r['liq_' + nm + '_forte'] = float(100 * np.nanmean(v[viu & forte]))
        out.append(r)
    # diferenças emparelhadas entre 6 h, 2 h, 80 min e o início
    def val(c, nm):
        L, oa, ob = z['L_tot'][:, c].astype(float), z['oa_tot'][:, c].astype(float), z['ob_tot'][:, c].astype(float)
        p = np.full(na, np.nan)
        for l_ in np.unique(L[np.isfinite(L)]):
            q = (L == l_) & np.isfinite(lf)
            p[q] = n.p_over(lf[q], l_)
        return 100 * ((oa * p if nm == 'mais' else ob * (1 - p)) - 1)
    par = []
    for nm in ('mais', 'menos'):
        for gr, m in (('todos', viu), ('favorito com mais de 1 golo', viu & forte)):
            for a, b, tx in ((66, 68, '2 h -> 1 h 20'), (54, 68, '6 h -> 1 h 20'), (66, 72, '2 h -> início'), (68, 72, '1 h 20 -> início'), (54, 72, '6 h -> início')):
                d = val(b, nm) - val(a, nm)
                q = m & np.isfinite(d)
                par.append(dict(aposta=nm, grupo=gr, entre=tx, n=int(q.sum()), dif=[float(x) for x in n.ic_dias(d[q], dia[q])]))
    return dict(curva=out, pares=par, jogos=int(viu.sum()), jogos_forte=int((viu & forte).sum()))


def main(base, saida, so_xbet=False):
    B = at.Base(base)
    R = {}
    Path(saida).mkdir(parents=True, exist_ok=True)
    if so_xbet:
        R = json.load(open(Path(saida) / 'relacoes.json', encoding='utf-8'))
        R.update(duas_casas=duas_casas(base, B), xbet_fecho=xbet_contra_fecho(base, B), valor_xbet=valor_xbet(base, B))
        json.dump(R, open(Path(saida) / 'relacoes.json', 'w'), ensure_ascii=False, indent=1, default=float)
        return {k: R[k] for k in ('duas_casas', 'valor_xbet')}

    def guarda():
        json.dump(R, open(Path(saida) / 'relacoes.json', 'w'), ensure_ascii=False, indent=1, default=float)
    M6, M2 = at.mesa(B, 'T6'), at.mesa(B, 'T2')
    A6, A2 = at.apostas(B, M6), at.apostas(B, M2)
    al = ['mais', 'ah_fav', 'fav', 'emp', 'gfav_mais', 'gnfav_mais']
    d = co.CFG['divisao']['recolha_propria']
    na = np.load(B.painel)['pH'].shape[0]
    dia = B.dia[:na]
    a, b = np.datetime64(d['treino_ate']), np.datetime64(d['validacao_ate'])
    R['lideranca'] = lideranca(B, dict(treino=dia <= a, validacao=(dia > a) & (dia <= b), teste=dia > b))
    R['sincronia'] = sincronia(B)
    R['confirmacao'] = confirmacao(M2, A2)
    R['assimetria'] = assimetria(M2, A2)
    R['por_grupo'] = por_grupo(M2, A2)
    R['duas_casas'] = duas_casas(base, B)
    R['xbet_fecho'] = xbet_contra_fecho(base, B)
    R['valor_xbet'] = valor_xbet(base, B)
    R['perda_por_instante'] = perda_por_instante(B)
    R['excesso'] = excesso(B)
    R['relogio'] = relogio_do_preco(B)
    M, A = co.ler_mesa(base, 'europa', 'FECHO')
    R['excesso_europa'] = excesso_europa(M, A)
    guarda()
    R['proprio_ou_todos'] = proprio_ou_todos(M2, A2, 'p0', 'goal-roi, 2 h ao início', al) + proprio_ou_todos(M6, A6, 'p0', 'goal-roi, 6 h ao início', al)
    guarda()
    M, A = co.ler_mesa(base, 'europa', 'PRE')
    R['proprio_ou_todos_europa'] = europa_proprio(M, A)
    guarda()
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--so-xbet', action='store_true', help='refaz só a comparação com a 1xBet')
    a = c.parse_args()
    R = main(a.base, a.saida, a.so_xbet)
    f = lambda v: '%+.2f' % v if isinstance(v, float) else str(v)                                       # noqa: E731
    for k, v in R.items():
        print('\n###', k)
        if isinstance(v, list):
            for r in v:
                print('  ', {a: (round(b, 3) if isinstance(b, float) else [round(x, 3) for x in b] if isinstance(b, (list, tuple)) and b and isinstance(b[0], float) else b) for a, b in r.items()})
        else:
            print(json.dumps(v, ensure_ascii=False, default=float)[:6000])
