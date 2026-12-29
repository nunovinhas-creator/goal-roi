"""Fases 4, 5 e 6: quatro perguntas do pedido a que a pesquisa por combinações não responde directamente.

  python3 research/blackbox/perguntas.py --base PASTA --saida PASTA

1. Interacções. Duas condições juntas dão mais do que a soma das duas? Em cada par e em cada aposta compara-se quem cumpre as duas, só uma
   ou nenhuma (contraste 2x2). O percurso é o do resto: escolha no treino, validação (BH 10 %), teste (Holm 5 %), e o mesmo em mundos sorteados.
2. As três sequências dadas como exemplo no pedido, e os mesmos acontecimentos por outra ordem.
3. O mesmo movimento por outro caminho: depressa ou devagar, cedo ou tarde, a direito ou com recuos.
4. Assimetria: o que a odd andou das 6 h às 2 h desfaz-se até ao início? Subidas e descidas em separado, no treino e depois.
"""
import argparse
import json
import sys
import time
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
import relacoes as re_  # noqa: E402
import sequencias as sq  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')
SEM = co.CFG['semente'] + 77
ESTUDOS = ('R-T6', 'R-T2', 'R-T0', 'R-EU-PRE', 'R-EU-FECHO', 'M-T2-T0', 'M-EU')
CANDIDATOS, MIN_VA = 300, 15


# ------------------------------------------------------------------------------------------------------ 1. interacções
def celulas(W, w, tot):
    """Somas nas quatro células de cada par: as duas condições, só a primeira, só a segunda, nenhuma."""
    s11 = (W.T @ (W * w[:, None])).astype(float)
    a = np.diag(s11)
    return s11, a[:, None] - s11, a[None] - s11, tot - a[:, None] - a[None] + s11


def contraste(S, N, V):
    """(m11 − m10 − m01 + m00) e o seu z, com m = média do resíduo em cada célula."""
    with np.errstate(divide='ignore', invalid='ignore'):
        d = S[0] / N[0] - S[1] / N[1] - S[2] / N[2] + S[3] / N[3]
        ep = np.sqrt(sum(v / k ** 2 for v, k in zip(V, N)))
        return d, d / ep


def interaccoes(nome, base, rep=20, completo=5, fala=print):
    t0 = time.time()
    C = ad.Contexto(nome, base)
    M, A = C.M, C.A
    eu = C.origem == 'europa'
    if nome in ('R-T6', 'R-T2'):
        for k in ('n_tot', 'n_ah'):
            M['V'].pop(k, None)
    ks = []
    for k in A:
        # as variáveis falam do favorito: apostas na casa ou no visitante dão interacções de definição com «favorito joga em casa»
        if k in ('casa', 'fora', 'ah_casa', 'ah_fora') or k.startswith(('gcasa', 'gvisi')):
            continue
        if not any(np.allclose(C.E[k], -C.E[j], atol=1e-3, equal_nan=True) for j in ks):       # Menos é o simétrico de Mais: conta uma vez
            ks.append(k)
    fala(nome, 'apostas:', ', '.join(ks))
    E, V = np.stack([C.E[k] for k in ks], 1), np.stack([C.V[k] for k in ks], 1)
    disp = np.isfinite(E) & np.isfinite(V)
    X, L = am.gerar(M, C.per['tr'], co.CFG['condicoes'])
    var = np.unique([x['var'] for x in L], return_inverse=True)[1]
    par = np.triu(var[:, None] != var[None], 1)
    nm = 80 if eu else 40
    rng = np.random.default_rng(SEM)
    R = mo.acaso_resultado(rng, A, ks, M['lam'], M['sup_t'], rep) if C.estudo == 'resultado' else rng.choice([-1., 1.], (rep, len(E), 1)) * np.nan_to_num(E)[None]
    P = [(X[s].astype(np.float32), s) for s in (C.per[k] for k in ('tr', 'va', 'te'))]
    mundos = [E, *R]
    zmax, soma, pares, pares_f = np.zeros(rep + 1), np.zeros((rep + 1, 5)), 0, 0
    cand = [[] for _ in range(completo + 1)]
    for k in range(len(ks)):
        c0 = [celulas(W, disp[s, k].astype(np.float32), disp[s, k].sum()) for W, s in P]
        v0 = [celulas(W, np.where(disp[s, k], V[s, k], 0).astype(np.float32), np.where(disp[s, k], V[s, k], 0).sum()) for W, s in P]
        cf, vf = [a + b for a, b in zip(c0[1], c0[2])], [a + b for a, b in zip(v0[1], v0[2])]
        ok = par & (np.min(c0[0], 0) >= nm)
        fut = ok & (np.min(cf, 0) >= nm / 2)
        pares += int(ok.sum())
        pares_f += int(fut.sum())
        if not ok.any():
            continue
        cva, cte = np.min(c0[1], 0), np.min(c0[2], 0)
        for w, Y in enumerate(mundos):
            s0 = [celulas(W, np.where(disp[s, k], Y[s, k], 0).astype(np.float32), np.where(disp[s, k], Y[s, k], 0).sum(dtype=float)) for W, s in P]
            d, z = contraste(s0[0], c0[0], v0[0])
            zf = contraste([a + b for a, b in zip(s0[1], s0[2])], cf, vf)[1]
            zmax[w] = max(zmax[w], np.abs(z[ok]).max())
            a, b = z[fut], zf[fut]
            soma[w] += [a.sum(), b.sum(), (a * a).sum(), (b * b).sum(), (a * b).sum()]
            if w <= completo:
                i, j = np.where(ok)
                q = np.argsort(-np.abs(z[i, j]))[:3000]
                i, j = i[q], j[q]
                (dv, zv), (dt, zt) = contraste(s0[1], c0[1], v0[1]), contraste(s0[2], c0[2], v0[2])
                cand[w] += [(abs(z[a_, b_]), k, a_, b_, d[a_, b_], z[a_, b_], dv[a_, b_], zv[a_, b_], cva[a_, b_], dt[a_, b_], zt[a_, b_], cte[a_, b_]) for a_, b_ in zip(i, j)]

    def percurso(L_):
        vis, esc = set(), []
        for r in sorted(L_, key=lambda x: -x[0]):
            c = (r[1], var[r[2]], var[r[3]])
            if c in vis:
                continue
            vis.add(c)
            esc.append(r)
            if len(esc) >= CANDIDATOS:
                break
        s = np.array([np.sign(r[5]) for r in esc])
        p = np.array([n.p_unilateral(q * r[7]) if r[8] >= MIN_VA and np.isfinite(r[7]) else 1. for q, r in zip(s, esc)])
        passa, aj = n.bh(p, co.CFG['seleccao']['fdr_validacao'])
        sob = [(r, q, a) for r, q, a, o in zip(esc, s, aj, passa) if o]
        pt = [n.p_unilateral(q * r[10]) if r[11] >= MIN_VA and np.isfinite(r[10]) else 1. for r, q, _ in sob]
        h = n.holm(pt)[1] if sob else []
        return esc, [dict(aposta=A[ks[r[1]]]['texto'], a=L[r[2]]['texto'], b=L[r[3]]['texto'], treino=float(r[4]), z_treino=float(r[5]), validacao=float(r[6]), z_validacao=float(r[7]), p_bh=float(a), teste=float(r[9]), z_teste=float(r[10]), p_holm=float(x))
                     for (r, q, a), x in zip(sob, h)]

    def corr(s, m):
        return float((s[4] / m - s[0] * s[1] / m ** 2) / np.sqrt((s[2] / m - (s[0] / m) ** 2) * (s[3] / m - (s[1] / m) ** 2)))
    esc, sob = percurso(cand[0])
    ac = [percurso(c)[1] for c in cand[1:]]
    alfa = co.CFG['seleccao']['alfa_teste']
    r = dict(experiencia=nome, estudo=C.estudo, condicoes=len(L), apostas=len(ks), pares=pares, z_max=float(zmax[0]), z_max_acaso=[float(x) for x in zmax[1:]], persistencia=corr(soma[0], pares_f), persistencia_acaso=[corr(s, pares_f) for s in soma[1:]],
             candidatos=len(esc), passam=len(sob), confirmam=sum(x['p_holm'] <= alfa for x in sob), passam_acaso=[len(x) for x in ac], confirmam_acaso=[sum(y['p_holm'] <= alfa for y in x) for x in ac],
             melhores=sorted(sob, key=lambda x: x['p_holm'])[:20], segundos=round(time.time() - t0, 1))
    fala('%-11s pares x apostas %d | maior |z| %.2f (acaso %.2f a %.2f) | persistência %+.3f (acaso %+.3f a %+.3f) | candidatos %d, passam %d (acaso %s), confirmados %d (acaso %s) | %.0f s' % (
        nome, pares, r['z_max'], min(r['z_max_acaso']), max(r['z_max_acaso']), r['persistencia'], min(r['persistencia_acaso']), max(r['persistencia_acaso']), len(esc), r['passam'], r['passam_acaso'], r['confirmam'], r['confirmam_acaso'], r['segundos']))
    return r


# ------------------------------------------------------------------------------------------- 2. as sequências do pedido
SEQUENCIAS = {'A': 'a odd do favorito desce, depois a do empate sobe, depois o handicap encurta para o favorito', 'B': 'a odd do favorito sobe, depois a de Mais golos desce, depois a do favorito volta a descer',
              'C': 'o handicap mexe primeiro, o 1X2 segue-o no mesmo sentido e os golos não mexem'}


def grupos(EV):
    """Para cada sequência: máscara dos jogos por esta ordem e dos que tiveram os mesmos acontecimentos por outra, ou ao mesmo tempo."""
    tem = lambda e, *k: all(any(x == c for _, x in e) for c in k)                                          # noqa: E731
    G = {}
    for nm, s in (('A', ('F+', 'E-', 'H+')), ('B', ('F-', 'G+', 'F+'))):
        por = np.array([sq.contem(e, s) for e in EV])
        G[nm] = [(por, np.array([tem(e, *s) for e in EV]) & ~por, None)]
    for sinal in '+-':
        h, f = 'H' + sinal, 'F' + sinal
        prim = [{k: next((c for c, x in e if x == k), None) for k in (h, f)} for e in EV]
        sem = np.array([not any(x[0] == 'G' for _, x in e) for e in EV])
        dois = np.array([p[h] is not None and p[f] is not None for p in prim]) & sem
        antes, junto = (np.array([bool(d) and q(p[h], p[f]) for d, p in zip(dois, prim)]) for q in (lambda x, y: x < y, lambda x, y: x == y))
        G.setdefault('C', []).append((antes, dois & ~antes, junto))
    return G


def sequencias(base):
    B = at.Base(base)
    out = []
    for rel in ('T2', 'T0'):
        M = sq.mesa(B, rel, co.CFG['divisao']['recolha_propria']['treino_ate'])
        A = at.apostas(B, M, **co.CFG['apostas'])
        for nm, g in grupos(M['EV']).items():
            for i, (por, outra, junto) in enumerate(g):
                lado = '' if len(g) == 1 else (', a favor do favorito', ', contra o favorito')[i]
                for k in ('fav', 'emp', 'nfav', 'ah_fav', 'ah_nfav', 'mais', 'menos'):
                    a = A[k]
                    r = dict(sequencia=nm, texto=SEQUENCIAS[nm] + lado, decisao='2 h' if rel == 'T2' else 'início', alvo=k, aposta=a['texto'], com=int(por.sum()), por_outra=int(outra.sum()), na_mesma_fotografia=None if junto is None else int(junto.sum()), **va.metricas(a, por, M['dia']))
                    o = outra & np.isfinite(a['e'])
                    r['efeito_outra_ordem'] = float(100 * a['e'][o].mean()) if o.sum() >= 20 else None
                    if rel == 'T2':
                        y = 100 * (a['p0'] - a['p'])
                        for q_, m in (('mov', por), ('mov_outra_ordem', outra)):
                            q = m & np.isfinite(y)
                            r[q_], r['n_' + q_] = float(y[q].mean()) if q.sum() >= 20 else None, int(q.sum())
                        q = (por | outra) & np.isfinite(y)
                        r['mov_dif'], r['mov_dif_t'] = re_.reg(y[q], por[q].astype(float), M['dia'][q])[0][0] if r['n_mov'] >= 20 else (None, None)
                    out.append(r)
    L = [r for r in out if r.get('jogos', 0) >= 20]
    for r, a in zip(L, n.bh([r['p'] for r in L])[1]):
        r['p_corrigido'] = float(a)
    return out


# ------------------------------------------------------------------------------------ 3. o mesmo movimento, outro caminho
def caminhos(base):
    """Jogos com movimento claro até ao início. O resultado a favor do movimento muda com a maneira como lá se chegou? Ao mesmo tamanho de movimento."""
    B = at.Base(base)
    M = at.mesa(B, 'T0')
    A = at.apostas(B, M, **co.CFG['apostas'])
    V, out = M['V'], []
    for nm, alvo, s, tot, fim, th, un in (('favorito no 1X2', 'fav', 'F', 'd_pF_ab_0', 'd_pF_2_0', 1.5, 'pp'), ('favorito no handicap', 'ah_fav', 'ah', 'd_ah_ab_0', 'd_ah_2_0', .08, 'golos'), ('golos esperados', 'mais', 'gol', 'd_lam_ab_0', 'd_lam_2_0', .08, 'golos')):
        x, a = V[tot], A[alvo]
        m = np.isfinite(x) & (np.abs(x) >= th) & np.isfinite(a['e'])
        y = np.sign(x) * a['e']
        ult = V[fim] / np.where(m, x, np.nan)
        rap = np.where(m, np.abs(V['pico_' + s]) / np.where(m, np.abs(x), np.nan), np.nan)        # parte do movimento feita na hora mais forte
        q1, q2 = np.nanquantile(rap, [1 / 3, 2 / 3])
        for q, g1, g0, t1, t0 in (('velocidade', rap >= q2, rap <= q1, 'repentino: uma só hora fez %d %% ou mais do total' % round(100 * q2), 'gradual: nenhuma hora fez mais de %d %%' % round(100 * q1)),
                                  ('altura', ult >= .5, ult <= .1, 'metade ou mais nas últimas 2 h', 'quase tudo antes das 2 h'),
                                  ('recuos', V['inv_n_' + s] >= 1, V['inv_n_' + s] == 0, 'com inversões pelo meio', 'sempre no mesmo sentido')):
            i, j = m & g1, m & g0
            u = i | j
            r = dict(mercado=nm, comparacao=q, grupo=t1, outro=t0, n=int(i.sum()), n_outro=int(j.sum()), limiar=th, unidade=un)
            if min(i.sum(), j.sum()) >= 30:
                c, t = re_.reg(100 * y[u], np.stack([i[u], np.minimum(np.abs(x[u]), 6 * th)], 1).astype(float), M['dia'][u])[0][0]
                r.update(efeito=float(100 * y[i].mean()), efeito_outro=float(100 * y[j].mean()), diferenca=c, t=t, p=float(2 * n.p_unilateral(abs(t))))
            out.append(r)
    L = [r for r in out if 'p' in r]
    for r, a in zip(L, n.bh([r['p'] for r in L])[1]):
        r['p_corrigido'] = float(a)
    return out


# ------------------------------------------------------------------------------------------------------ 4. assimetria
def assimetria(base):
    """Quanto do movimento das 6 h às 2 h continua (+) ou se desfaz (−) até ao início, por ponto (1X2) ou décima de golo."""
    B = at.Base(base)
    M = at.mesa(B, 'T2')
    A = at.apostas(B, M, **co.CFG['apostas'])
    per = dict(zip(('treino', 'validacao', 'teste'), co.periodos(M, 'recolha_propria', np.isfinite(A['mais']['p0']) | np.isfinite(A['fav']['p0']))))
    per['depois'] = per['validacao'] | per['teste']
    per['tudo'] = per['depois'] | per['treino']
    out = []
    for alvo, var, f in (('fav', 'd_pF_6_2', 1.), ('ah_fav', 'd_ah_6_2', .1), ('mais', 'd_lam_6_2', .1), ('gfav_mais', 'd_lF_6_2', .1), ('gnfav_mais', 'd_lN_6_2', .1)):
        x, y = M['V'][var], 100 * (A[alvo]['p0'] - A[alvo]['p'])
        lim = np.nanpercentile(np.abs(x), 99)
        x = np.clip(x, -lim, lim)
        r = dict(alvo=alvo)
        for nm, q in per.items():
            c, k, _ = re_.reg(y[q], np.stack([np.maximum(x, 0), np.minimum(x, 0)], 1)[q], M['dia'][q])
            d = re_.reg(y[q], np.stack([x, np.minimum(x, 0)], 1)[q], M['dia'][q])[0][1]
            r[nm] = dict(n=k, subir=[f * c[0][0], c[0][1]], descer=[f * c[1][0], c[1][1]], diferenca=[f * d[0], d[1]])
        out.append(r)
    return out


def main(base, saida, fala=print):
    R = dict(sequencias=sequencias(base), caminhos=caminhos(base), assimetria=assimetria(base), interaccoes=[])
    f = Path(saida) / 'perguntas.json'
    for e in ESTUDOS:
        R['interaccoes'].append(interaccoes(e, base, fala=fala))
        json.dump(R, open(f, 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=float)
    return R


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    Path(a.saida).mkdir(parents=True, exist_ok=True)
    main(a.base, a.saida, lambda *x: print(*x, flush=True))
