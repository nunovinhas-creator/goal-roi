"""Fases 10 e 12: tentar destruir cada padrão que passou a validação e só depois classificá-lo.

  python3 research/blackbox/adversario.py --base PASTA --saida PASTA

Classes
  REJEITADO     não passou a validação, ou mudou de sinal no teste
  EXPLORATÓRIO  passou a validação, mas o teste não chega a p < 0,05
  PROMETEDOR    passou a validação e o teste (p < 0,05), sem resistir à correcção de Holm ou falhando algum ataque
  VALIDADO      passou a validação e o teste com Holm, e resistiu a todos os ataques
  ROBUSTO       validado e repetido noutra base independente (goal-roi <-> Europa)
"""
import argparse
import json
import pickle
import sys
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomos as am  # noqa: E402
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import nucleo as n  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')
EQUIV = {'mais': 'o2.5', 'menos': 'u2.5', 'o2.5': 'o2.5', 'u2.5': 'u2.5', **{k: k for k in ('fav', 'emp', 'nfav', 'casa', 'fora', 'ah_fav', 'ah_nfav', 'ah_casa', 'ah_fora')}}
COMUNS = ('pF', 'pD', 'lam', 'sup', 'fav_casa', 'fds', 'inc_sup', 'inc_emp')


class Contexto:
    """Mesa, apostas, períodos e resíduos de uma experiência, uma só vez."""
    def __init__(self, nome, base):
        # C-EU-*: a mesma mesa de R-EU-*, sem corrigir o erro médio do preço (precos.py)
        origem, relogio, self.estudo, divisao, self.campo, _ = co.EXP[nome.replace('C-EU', 'R-EU')]
        self.nome, self.origem, self.relogio = nome, origem, relogio
        self.M, self.A = co.ler_mesa(base, origem, relogio)
        ks = list(self.A)
        E = self.E = {}
        V = self.V = {}
        for k in ks:
            a = self.A[k]
            if self.estudo == 'resultado':
                E[k], V[k] = a['e'], a['v']
            else:
                E[k] = 100 * (a[self.campo] - a['p'])
                V[k] = E[k] ** 2
        util = np.isfinite(np.stack(list(E.values()), 1)).any(1)
        self.per = dict(zip(('tr', 'va', 'te'), co.periodos(self.M, divisao, util)))
        if nome.startswith('R-EU'):                                        # a mesma correcção de correr.py, aprendida só no treino
            for k in ks:
                p, e, v = self.A[k]['p'], E[k], V[k]
                q = np.isfinite(e) & np.isfinite(v)
                t = q & self.per['tr']
                Z = lambda m: v[m][:, None] * np.c_[np.ones(m.sum()), n.logit(p[m])]                      # noqa: E731, B023
                b = np.linalg.lstsq(Z(t) / np.sqrt(v[t])[:, None], e[t] / np.sqrt(v[t]), rcond=None)[0]
                E[k] = e.copy()
                E[k][q] -= Z(q) @ b

    def mascara(self, atomos, f=1.):
        return np.logical_and.reduce([am.aplicar(self.M, a, f) for a in atomos])


def z(e, v, m):
    q = m & np.isfinite(e) & np.isfinite(v)
    s = v[q].sum()
    return (float(e[q].sum() / np.sqrt(s)) if s > 0 else 0., int(q.sum()), float(e[q].mean()) if q.any() else np.nan)


def justa_proporcional(odd, p, campo, B, M, a):
    """Movimento da mesma linha com a margem tirada na proporção, nas linhas que ainda existem no fim. Lê as odds outra vez."""
    t, i = M['t'], at.INST.index({'p0': 'T0', 'p2': 'T2'}[campo])
    out = np.full(len(p), np.nan)
    for f in np.unique(a['fam']):
        for l_ in np.unique(a['lado']):
            m = (a['fam'] == f) & (a['lado'] == l_) & np.isfinite(p)
            if not m.any():
                continue
            c = {'home': 0, 'draw': 1, 'away': 2 if f == 'ml' else 1, 'over': 0, 'under': 1}[l_]
            k = 3 if f == 'ml' else 2
            _, o0 = B.ler(M['j'][m], t, at.FID[f], a['L'][m])
            _, o1 = B.ler(M['j'][m], i, at.FID[f], a['L'][m])
            out[m] = 100 * (n.proporcional(o1[:, :k])[:, c] - n.proporcional(o0[:, :k])[:, c])
    return out


def atacar(C, alvo, atomos, B=None):
    """Lista de ataques. Cada um diz se o padrão resiste (só com os jogos de validação e teste, que não o escolheram)."""
    M, A = C.M, C.A
    a, e, v = A[alvo], C.E[alvo], C.V[alvo]
    dep = C.per['va'] | C.per['te']
    m0 = C.mascara(atomos)
    m = m0 & dep & np.isfinite(e)
    zz, k, ef = z(e, v, m)
    out = dict(depois=dict(z=zz, n=k, efeito=ef), ataques={})
    T = out['ataques']

    def ataque(nome, valor, passa):
        T[nome] = dict(valor=valor, resiste=bool(passa))
    if k < 20:
        ataque('amostra', k, False)
        return out
    # 1. liga e 2. dia que mais contribuem
    for nome, g in (('sem a melhor liga', M['liga']), ('sem o melhor dia', M['dia'])):
        u, i = np.unique(g[m], return_inverse=True)
        s = np.bincount(i, e[m])
        q = m.copy()
        q[np.where(m)[0][i == s.argmax()]] = False
        x = z(e, v, q)
        ataque(nome, dict(z=x[0], efeito=x[2], tirou='%s (%d jogos)' % (u[s.argmax()], (i == s.argmax()).sum())), x[0] > 1.28 and x[2] > .4 * ef)
    # 2b. cada dia conta como um só caso (se num dia os preços mexerem todos juntos, os jogos não são independentes)
    _, i = np.unique(M['dia'][m], return_inverse=True)
    s = np.bincount(i, e[m])
    zd = float(s.sum() / np.sqrt((s ** 2).sum()))
    ataque('um dia, um caso', dict(z=zd, dias=int(len(s)), dias_a_favor=int((s > 0).sum())), zd > 1.645)
    # 2c. estabilidade por competição e no tempo (época na Europa, semana no goal-roi)
    def mesmo(g, q, minimo):
        u, i = np.unique(g[q], return_inverse=True)
        c, s_ = np.bincount(i), np.bincount(i, e[q])
        b = c >= minimo
        return {str(x): [int(y), float(z_ / y)] for x, y, z_ in zip(u[b], c[b], s_[b])}
    tempo = M['epoca'] if 'epoca' in M else M['dia'].astype('datetime64[W]').astype(str)
    pl_, pt = mesmo(M['liga'], m, 5), mesmo(tempo, m0 & np.isfinite(e), 10)
    out['por_liga'] = dict(sorted(pl_.items(), key=lambda x: -x[1][0])[:12])
    out['por_tempo'] = pt
    nl, sl = len(pl_), sum(x[1] > 0 for x in pl_.values())
    if nl >= 5:
        ataque('a maioria das ligas no mesmo sentido', dict(ligas=nl, a_favor=sl), sl > .55 * nl)
    nt, st = len(pt), sum(x[1] > 0 for x in pt.values())
    if nt >= 2:
        ataque('épocas ou semanas no mesmo sentido', dict(periodos=nt, a_favor=st), st >= .75 * nt)
    # 3. poucos casos extremos: sem os 5 % de maiores movimentos; no resultado, sem o 1 % de maiores lucros
    if C.estudo == 'movimento':
        c = np.quantile(e[m], .95)
        x = z(e, v, m & (e <= c))
        ataque('sem os 5 % maiores', dict(z=x[0], efeito=x[2]), x[2] > 0)
    else:
        g = np.where(m, a['lucro'], np.nan)
        i = np.argsort(-np.nan_to_num(g, nan=-9))[:max(1, int(.01 * k))]
        q = m.copy()
        q[i] = False
        r_ = float(np.nanmean(a['lucro'][m])), float(np.nanmean(a['lucro'][q]))
        ataque('sem o 1 % de maiores lucros', dict(roi=r_[0], roi_sem=r_[1]), r_[1] > 0)
    # 4. limiares 20 % mais largos e mais apertados
    for f in (.8, 1.2):
        x = z(e, v, C.mascara(atomos, f) & dep)
        ataque('limiares × %.1f' % f, dict(z=x[0], n=x[1], efeito=x[2]), x[1] >= 15 and x[2] > .4 * ef)
    # 5. bate o normal dessa aposta?
    f_ = dep & ~m0 & np.isfinite(e)
    if f_.sum() > 30:
        d = ef - e[f_].mean()
        ep = np.sqrt((v[m].sum() / k ** 2) + v[f_].sum() / f_.sum() ** 2)
        ataque('acima dos outros jogos', dict(diferenca=float(d), z=float(d / ep), outros=float(e[f_].mean())), d / ep > 1.28)
    # 6. cada metade do tempo depois do treino
    q = np.quantile(M['dia'][m].astype(int), .5)
    h = [z(e, v, m & (M['dia'].astype(int) <= q)), z(e, v, m & (M['dia'].astype(int) > q))]
    ataque('duas metades do tempo', [x[2] for x in h], all(x[2] > 0 for x in h if x[1] >= 10))
    # 7. baralhar: a etiqueta do padrão trocada entre jogos com margem e golos parecidos
    rng = np.random.default_rng(co.CFG['semente'])
    base = dep & np.isfinite(e)
    i = np.where(base)[0]
    est = np.zeros(len(i), int)
    for w in ('mrg_ml', 'lam', 'pF'):
        if w in M['V']:
            x = np.nan_to_num(M['V'][w][i], nan=np.nanmedian(M['V'][w][i]))
            est = est * 3 + np.searchsorted(np.quantile(x, [1 / 3, 2 / 3]), x)
    o = np.argsort(est, kind='stable')
    lab = m[i][o]
    ini = np.searchsorted(est[o], np.arange(28))
    nul = []
    for _ in range(1000):
        p = np.concatenate([a_ + rng.permutation(b_ - a_) for a_, b_ in zip(ini[:-1], ini[1:])])
        nul.append(e[i][o][lab[p]].mean())
    pp = float((np.array(nul) >= ef).mean())
    ataque('etiquetas baralhadas', dict(p=pp), pp < .05)
    if C.estudo == 'movimento':
        # 8. outra maneira de tirar a margem, só com linhas que ainda existem no fim
        if C.origem != 'europa' and B is not None:
            y = justa_proporcional(a['odd'], a['p'], C.campo, B, M, a)
            q = m & np.isfinite(y)
            x = z(y, y ** 2, q)
            ataque('margem tirada na proporção, só linhas que ficaram', dict(z=x[0], n=x[1], efeito=x[2]), x[0] > 1.28 and x[2] > .4 * ef)
            # 9. a margem mudou das 2 h para o início: vê-se também onde ela não mudou?
            g = M['g'].get('mrg_tot' if a['fam'][0] == 'tot' else 'mrg_ml')
            if g is not None and np.isfinite(g[:, 3]).any():
                d = np.abs(g[:, 3] - g[:, M['t']])
                x = z(e, v, m & (d < .004))
                if x[1] >= 20:
                    ataque('margem igual nos dois momentos', dict(z=x[0], n=x[1], efeito=x[2]), x[2] > .3 * ef)
        liq = 100 * (a['odd'] * a[C.campo] - 1)
        out['liquido'] = [float(x) for x in n.ic_dias(liq[m], M['dia'][m])]
        r = m0 & np.isfinite(a['e'])
        out['resultado'] = va.metricas(a, r, M['dia'], M['liga'])
    else:
        met = va.metricas(a, m0 & dep, M['dia'], M['liga'])
        ataque('lucro sem a melhor liga e com margem', dict(roi=met.get('roi'), lo=met.get('roi_lo')), (met.get('roi_lo') or -1) > 0)
        out['resultado'] = va.metricas(a, m0, M['dia'], M['liga'])
        out['resultado_depois'] = met
    out['ligas'] = int(len(np.unique(M['liga'][m])))
    return out


def noutra_base(C, alvo, atomos, outro):
    """O mesmo padrão na outra base, quando todas as condições existem lá."""
    if any(a['var'] not in COMUNS for a in atomos):
        return None
    k = EQUIV.get(alvo) if outro.origem == 'europa' else alvo
    if k not in outro.E:
        return None
    m = outro.mascara(atomos)
    e, v = outro.E[k], outro.V[k]
    x = z(e, v, m)
    s = {str(p): z(e, v, m & (outro.M['epoca'] == p))[2] for p in np.unique(outro.M['epoca'])} if 'epoca' in outro.M else None
    return dict(base=outro.nome, aposta=k, z=x[0], n=x[1], efeito=x[2], p=float(n.p_unilateral(x[0])), por_epoca=s)


def classificar(r):
    if not r['passa_va'] or r['ef_te'] <= 0 or not np.isfinite(r['z_te']):
        return 'REJEITADO'
    if r['p_te'] >= .05 or r['n_te'] < 25:
        return 'EXPLORATÓRIO'
    if r.get('p_te_holm', 1) > .05 or not all(x['resiste'] for x in r['adv']['ataques'].values()):
        return 'PROMETEDOR'
    o = r.get('outra_base')
    return 'ROBUSTO' if o and o['p'] < .01 else 'VALIDADO'


def o_que_conta(C, saida):
    """Os padrões do movimento repetem-se uns aos outros. Um só ajuste com os factores principais diz quais contam por si (só jogos depois do treino)."""
    from relacoes import reg
    V, dep = C.M['V'], C.per['va'] | C.per['te']
    F = {'favorito com mais de 1 golo': V['sup'] > .99, 'mais de 3,2 golos esperados': V['lam'] > 3.2, 'golos tinham descido (0,03 ou mais)': V['d_lam_ab_2'] <= -.03, 'golos tinham subido (0,03 ou mais)': V['d_lam_ab_2'] >= .03,
         'favorito tinha descido (0,04 ou mais)': V['d_ah_ab_2'] <= -.04, 'favorito tinha subido (0,04 ou mais)': V['d_ah_ab_2'] >= .04, 'margem dos totais acima de 7,8 %': V['mrg_tot'] > 7.8, 'dia de semana': V['fds'] == 0,
         'liga principal': V['topo'] == 1, 'começa até às 12 h UTC': V['hora'] <= 12}
    out = []
    X = np.stack([f.astype(float) for f in F.values()], 1)
    for k in ('mais', 'gfav_mais', 'ah_fav', 'fav', 'emp'):
        y = np.where(dep, C.E[k], np.nan)
        c, m, r2 = reg(y, X, C.M['dia'])
        out.append(dict(alvo=k, aposta=C.A[k]['texto'], n=m, r2=r2, factores={nm: dict(coef=b, t=t, n=int((X[:, i] == 1)[np.isfinite(y)].sum()), sozinho=float(np.nanmean(y[X[:, i] == 1]))) for i, (nm, (b, t)) in enumerate(zip(F, c))}))
    json.dump(out, open(Path(saida) / 'o_que_conta.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return out


def alerta_exacto(B):
    """A regra do alerta como está em scripts/padrao_foco.py, aplicada a todos os jogos da recolha própria: na primeira fotografia entre 90 e 15 min
    antes do início em que Menos de 2,5 já caiu 12 % ou mais em 24 h, num jogo seguido há 19 h ou mais, aposta em Mais de 2,5 à odd desse momento."""
    z = np.load(B.painel)
    G, u, o, p = z['grelha'], z['ob_tot_2.5'].astype(float), z['oa_tot_2.5'].astype(float), z['pf_tot_2.5'].astype(float)
    na = len(u)
    k0 = np.isfinite(u).argmax(1)
    ab = u[np.arange(na), k0]
    c = np.full(na, -1)
    for i in np.where((G > 15) & (G <= 90))[0]:
        c[(c < 0) & np.isfinite(u[:, i]) & np.isfinite(o[:, i]) & (100 * (1 - u[:, i] / ab) >= 12) & (G[k0] >= 24 * .8 * 60)] = i
    j = np.where(c >= 0)[0]
    odd, pj = o[j, c[j]], p[j, c[j]]
    fr = n.fraccao('tot', np.full(len(j), 2.5), 'over', B.hg[j], B.ag[j])
    a = dict(fr=fr, odd=odd, p=pj, e=n.residuo(fr, pj), lucro=n.lucro(fr, odd), v=pj * (1 - pj))
    dia, liga, t = B.dia[j], B.J['liga'].to_numpy()[j], np.ones(len(j), bool)
    d = co.CFG['divisao']['recolha_propria']
    x, y = np.datetime64(d['treino_ate']), np.datetime64(d['validacao_ate'])
    return dict(onde='goal-roi, regra exacta do alerta', cumprem=len(j), tudo=va.metricas(a, t, dia, liga), tr=va.metricas(a, dia <= x, dia, liga), va=va.metricas(a, (dia > x) & (dia <= y), dia, liga), te=va.metricas(a, dia > y, dia, liga), adv=dict(ataques={}))


def alerta_u1(base, B, ctx):
    """O padrão que tem hoje o alerta do Telegram, atacado como os outros. Foi escolhido nestes mesmos jogos: só a Europa é prova independente."""
    out = [alerta_exacto(B)]
    for nome, var, onde in (('R-T2', 'q_u2.5_ab_2', 'goal-roi, 2 h antes'), ('R-T0', 'q_u2.5_ab_0', 'goal-roi, início'), ('R-EU-FECHO', 'q_u2.5_ab_0', 'Europa, fecho')):
        C = ctx[nome] = ctx.get(nome) or Contexto(nome, base)
        a = dict(var=var, op='>=', lim=12.)
        m, A = C.mascara([a]), C.A['o2.5']
        M = C.M
        r = dict(onde=onde, tudo=va.metricas(A, m, M['dia'], M['liga']), adv=atacar(C, 'o2.5', [a], B))
        for k, p in C.per.items():
            r[k] = va.metricas(A, m & p, M['dia'], M['liga'])
        if 'epoca' in M:
            r['epocas'] = {str(s): va.metricas(A, m & (M['epoca'] == s), M['dia']) for s in np.unique(M['epoca'])}
        else:
            r['semanas'] = {str(d): va.metricas(A, m & (M['dia'] > d) & (M['dia'] <= d + 7), M['dia']) for d in np.arange('2026-11-01', '2026-12-28', 7, dtype='datetime64[D]')
                            if (m & (M['dia'] > d) & (M['dia'] <= d + 7)).any()}
        out.append(r)
    return out


def alerta(base, saida, B=None, ctx=None):
    B, ctx = B or at.Base(base), {} if ctx is None else ctx
    ctx['M-T2-T0'] = ctx.get('M-T2-T0') or Contexto('M-T2-T0', base)
    o_que_conta(ctx['M-T2-T0'], saida)
    r = alerta_u1(base, B, ctx)
    json.dump(r, open(Path(saida) / 'alerta_u1.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return r


def main(base, saida, fala=print):
    saida = Path(saida)
    B = at.Base(base)
    ctx = {}
    out = []
    for f in sorted(saida.glob('*.pkl')):
        d = pickle.load(open(f, 'rb'))
        nome = d['res']['nome']
        sob = [r for r in d['cand'] if r['passa_va']]
        if not sob:
            continue
        ctx[nome] = ctx.get(nome) or Contexto(nome, base)
        for r in sob:
            at_ = [d['atomos'][c] for c in r['conds']]
            r = dict(r, experiencia=nome, id=d['res']['id'], estudo=d['res']['estudo'], aposta=ctx[nome].A[r['alvo']]['texto'], textos=[a['texto'] for a in at_], variaveis=[a['var'] for a in at_])
            r['adv'] = atacar(ctx[nome], r['alvo'], at_, B)
            eu, fim = ctx[nome].origem == 'europa', ctx[nome].relogio in ('FECHO', 'T0')
            par = ('M-T2-T0' if eu else 'M-EU') if d['res']['estudo'] == 'movimento' else ('R-T0' if fim else 'R-T2') if eu else 'R-EU-FECHO' if fim else 'R-EU-PRE'
            ctx[par] = ctx.get(par) or Contexto(par, base)
            r['outra_base'] = noutra_base(ctx[nome], r['alvo'], at_, ctx[par])
            r['classe'] = classificar(r)
            out.append(r)
        fala(nome, 'padrões atacados', len(sob), {c: sum(x['classe'] == c for x in out if x['experiencia'] == nome) for c in ('ROBUSTO', 'VALIDADO', 'PROMETEDOR', 'EXPLORATÓRIO', 'REJEITADO')})
    json.dump(out, open(saida / 'adversario.json', 'w'), ensure_ascii=False, indent=1, default=float)
    alerta(base, saida, B, ctx)
    return out


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--so-alerta', action='store_true', help='só o padrão do alerta e o ajuste conjunto dos factores')
    a = c.parse_args()
    (alerta if a.so_alerta else main)(a.base, a.saida)
