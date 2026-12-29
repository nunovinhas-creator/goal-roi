"""Corre uma experiência completa: condições, pesquisa, mundo do acaso, candidatos, validação e teste. Guarda tudo em --saida.

  python3 research/blackbox/correr.py --base PASTA --saida PASTA EXPERIENCIA [...]
"""
import argparse
import datetime as dt
import hashlib
import json
import pickle
import sys
import time
from pathlib import Path

import numpy as np

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import atomos as am  # noqa: E402
import atributos as at  # noqa: E402
import motor as mo  # noqa: E402
import nucleo as n  # noqa: E402
import validacao as va  # noqa: E402

CFG = json.loads((AQUI / 'config.json').read_text(encoding='utf-8'))
# nome: (origem, relógio, estudo, divisão, instante do movimento, texto)
EXP = {
    'R-T6': ('goalroi', 'T6', 'resultado', 'duas_recolhas', None, 'resultado, decisão 6 h antes'),
    'R-T2': ('goalroi', 'T2', 'resultado', 'duas_recolhas', None, 'resultado, decisão 2 h antes'),
    'R-T0': ('goalroi', 'T0', 'resultado', 'recolha_propria', None, 'resultado, última fotografia, com o percurso completo'),
    'M-T6-T2': ('goalroi', 'T6', 'movimento', 'duas_recolhas', 'p2', 'movimento da odd das 6 h às 2 h'),
    'M-T6-T0': ('goalroi', 'T6', 'movimento', 'recolha_propria', 'p0', 'movimento da odd das 6 h ao início'),
    'M-T2-T0': ('goalroi', 'T2', 'movimento', 'recolha_propria', 'p0', 'movimento da odd das 2 h ao início'),
    'S-T0': ('sequencias', 'T0', 'resultado', 'recolha_propria', None, 'resultado, última fotografia, pela ordem dos movimentos'),
    'S-T2': ('sequencias', 'T2', 'movimento', 'recolha_propria', 'p0', 'movimento das 2 h ao início, pela ordem dos movimentos até às 2 h'),
    'R-EU-PRE': ('europa', 'PRE', 'resultado', 'europa', None, 'Europa: resultado, odd de sexta ou terça'),
    'R-EU-FECHO': ('europa', 'FECHO', 'resultado', 'europa', None, 'Europa: resultado, odd de fecho, com o movimento até ao fecho'),
    'M-EU': ('europa', 'PRE', 'movimento', 'europa', 'p0', 'Europa: movimento da odd até ao fecho'),
}


def ler_mesa(base, origem, relogio):
    if origem == 'europa':
        import europa_mesa as em
        return em.mesa(base, relogio)
    B = at.Base(base)
    if origem == 'sequencias':
        import sequencias as sq
        M = sq.mesa(B, relogio, CFG['divisao']['recolha_propria']['treino_ate'], CFG['motor']['n_min']['1'])
    else:
        M = at.mesa(B, relogio)
    return M, at.apostas(B, M, **CFG['apostas'])


def periodos(M, divisao, util):
    d = CFG['divisao'][divisao]
    if 'treino' in d:
        return [util & np.isin(M['epoca'], d[k]) for k in ('treino', 'validacao', 'teste')]
    a, b, c = (np.datetime64(d[k]) for k in ('treino_ate', 'validacao_ate', 'teste_ate'))
    # purga: só entram na validação (e no teste) jogos decididos depois de acabarem os do período anterior (início + 2 h)
    h = at.HORAS[M['relogio']]
    dec = M['inicio'] - h * 3600
    fim = lambda x: (x + np.timedelta64(1, 'D')).astype('datetime64[s]').astype(np.int64) + 2 * 3600    # noqa: E731
    return [util & (M['dia'] <= a), util & (M['dia'] > a) & (M['dia'] <= b) & (dec >= fim(a)), util & (M['dia'] > b) & (M['dia'] <= c) & (dec >= fim(b))]


def identidade(nome, base):
    """Resumo da configuração, do código e dos dados de que esta experiência depende. Muda se algum deles mudar."""
    o = EXP[nome][0]
    cod = ['config.json', 'nucleo.py', 'atributos.py', 'atomos.py', 'motor.py', 'validacao.py', 'correr.py']
    cod += ['europa.py', 'europa_mesa.py'] if o == 'europa' else ['dados.py'] + ['sequencias.py'] * (o == 'sequencias')
    h = hashlib.sha256()
    for f in cod:
        h.update((AQUI / f).read_bytes())
    for f in ['europa.npz'] if o == 'europa' else ['instantes.npz', 'painel.npz', 'linhas.npz']:
        with np.load(Path(base) / f, allow_pickle=True) as z:                    # o conteúdo, não o ficheiro: o zip guarda a hora
            for k in sorted(z.files):
                h.update(k.encode() + (z[k].tobytes() if z[k].dtype != object else repr(z[k].tolist()).encode()))
    h.update(nome.encode())
    return 'BB-%s-%s' % (nome, h.hexdigest()[:10])


def correr(nome, base, saida, rep=None, ordem=None, fala=print):
    t0 = time.time()
    origem, relogio, estudo, divisao, alvo_mov, texto = EXP[nome]
    M, A = ler_mesa(base, origem, relogio)
    if divisao == 'duas_recolhas':                                           # contagens de linhas têm outro sentido nas fichas sem horas: ficam de fora
        for k in ('n_tot', 'n_ah'):
            M['V'].pop(k, None)
    nomes = list(A)
    cm = CFG['motor']
    fmin = cm['n_min_europa'] if origem == 'europa' else 1                   # a Europa tem dez vezes mais jogos: exige-se mais
    nmin = {int(k): v * fmin for k, v in cm['n_min'].items()}
    P = np.stack([A[k]['p'] for k in nomes], 1)
    if estudo == 'resultado':
        E, V = np.stack([A[k]['e'] for k in nomes], 1), np.stack([A[k]['v'] for k in nomes], 1)
    else:
        E = 100 * (np.stack([A[k][alvo_mov] for k in nomes], 1) - P)
    util = np.isfinite(E).any(1)
    tr, vl, te = periodos(M, divisao, util)
    if estudo == 'movimento':                                                # acaso = a odd tanto pode subir como descer
        deriva = np.nanmean(E[tr], 0)
        V = E ** 2
    recal = {}
    if estudo == 'resultado' and origem == 'europa':                         # com 26 mil jogos vê-se o erro do método da margem: tira-se, só com o treino
        for k in range(len(nomes)):
            m = tr & np.isfinite(E[:, k]) & np.isfinite(V[:, k])
            Z = lambda q: V[q, k][:, None] * np.c_[np.ones(q.sum()), n.logit(P[q, k])]                    # noqa: E731
            b = np.linalg.lstsq(Z(m) / np.sqrt(V[m, k])[:, None], E[m, k] / np.sqrt(V[m, k]), rcond=None)[0]
            q = np.isfinite(E[:, k]) & np.isfinite(V[:, k])
            E[q, k] -= Z(q) @ b
            recal[nomes[k]] = [round(float(x), 4) for x in b]
    disp = np.isfinite(E) & np.isfinite(V)
    X, L = am.gerar(M, tr, CFG['condicoes'])
    var = np.array([l['var'] for l in L])
    rng = np.random.default_rng(CFG['semente'])
    rep = cm['repeticoes_acaso'] if rep is None else rep
    if estudo == 'resultado':
        R = mo.acaso_resultado(rng, A, nomes, M['lam'], M['sup_t'], rep)
    else:
        R = rng.choice([-1., 1.], (rep, len(E), 1)) * np.nan_to_num(E)[None]
    fala('%s: treino %d, validação %d, teste %d; condições %d de %d variáveis; apostas %d' % (nome, tr.sum(), vl.sum(), te.sum(), X.shape[1], len(set(var)), len(nomes)))
    fut = vl | te
    cs = CFG['seleccao']

    def percurso(E_, R_, rep4, diz):
        """Tudo o que se faz com dados reais: pesquisar no treino, escolher candidatos por ordem, confirmar na validação."""
        C = mo.pesquisar(X[tr], var, disp[tr], E_[tr], V[tr], R_[:, tr], nmin, cm['z_guardar'], ordem or cm['ordem_max'], np.arange(X.shape[1]), rep4, diz)
        ord_, alvo, conds, nt, z = mo.juntar(C)
        cand = []
        for o, q in cs['quotas_por_ordem'].items():
            i = np.where((ord_ == int(o)) & (z > 1.645))[0]
            if not len(i):
                continue
            esc = i[va.diversos(X[tr], alvo[i], conds[i], z[i], q, cs['semelhanca_max'], disp[tr])]
            for a in esc:
                c = [int(x) for x in conds[a] if x >= 0]
                k = int(alvo[a])
                m = X[:, c].all(1)
                r = dict(alvo=nomes[k], conds=c, nomes=[L[x]['nome'] for x in c], ordem=int(ord_[a]), n_tr=int(nt[a]), z_tr=float(z[a]))
                for q_, s in (('va', vl), ('te', te)):
                    r['z_' + q_], r['n_' + q_] = va.z_de(E_[:, k], V[:, k], m & s)
                    r['ef_' + q_] = float(np.nanmean(E_[m & s & disp[:, k], k])) if r['n_' + q_] else np.nan
                r['ef_tr'] = float(np.nanmean(E_[m & tr & disp[:, k], k]))
                cand.append(r)
        p = np.array([n.p_unilateral(r['z_va']) if r['n_va'] >= cs['n_validacao_min'] and np.isfinite(r['z_va']) else 1. for r in cand])
        passa, aj = n.bh(p, cs['fdr_validacao'])
        for r, a, b, c in zip(cand, p, aj, passa):
            r.update(p_va=float(a), p_va_bh=float(b), passa_va=bool(c), p_te=float(n.p_unilateral(r['z_te'])) if r['n_te'] >= cs['n_teste_min'] and np.isfinite(r['z_te']) else 1.)
        sob = [r for r in cand if r['passa_va']]
        if sob:
            for r, a in zip(sob, n.holm([r['p_te'] for r in sob])[1]):
                r['p_te_holm'] = float(a)
        return C, cand

    def resumo(cand):
        s_ = [r for r in cand if r['passa_va']]
        return dict(candidatos=len(cand), passam=len(s_), confirmam_teste=int(sum(r['p_te_holm'] <= cs['alfa_teste'] for r in s_)), teste_positivo=int(sum(r['z_te'] > 0 for r in s_)),
                    z_va=float(np.nanmean([r['z_va'] for r in cand])), z_te=float(np.nanmean([r['z_te'] for r in cand])))
    C, cand = percurso(E, R, cm['repeticoes_acaso_ordem4'], fala)
    # persistência: o que é bom no treino continua bom?
    per = va.persistencia(X, E, V, disp, tr, fut, var, nmin[2], max(20, nmin[2] // 3))
    per0 = [va.persistencia(X, R[r], V, disp, tr, fut, var, nmin[2], max(20, nmin[2] // 3))[0] for r in range(rep)]
    # o mesmo percurso, do princípio ao fim, em mundos onde não há nada para encontrar
    vazio = np.zeros((0, *E.shape), np.float32)
    acaso = [resumo(percurso(np.where(disp, R[r], np.nan), vazio, 0, lambda *x: None)[1]) for r in range(min(rep, cm['repeticoes_percurso_completo']))]
    fala('acaso, percurso completo: ' + str(acaso))
    i3 = np.searchsorted(mo.BORDAS, 3.) + 1
    res = dict(id=identidade(nome, base), nome=nome, texto=texto, origem=origem, relogio=relogio, estudo=estudo, quando=dt.datetime.now(dt.timezone.utc).isoformat()[:19] + 'Z',
               segundos=round(time.time() - t0, 1), jogos=dict(treino=int(tr.sum()), validacao=int(vl.sum()), teste=int(te.sum())), condicoes=len(L), variaveis=len(set(var)),
               alvos=nomes, avaliadas={o: c.avaliadas for o, c in C.items()}, sem_jogos={o: c.sem_jogos for o, c in C.items()},
               z_max={o: float(c.max[0]) for o, c in C.items()}, z_max_acaso={o: [round(float(x), 3) for x in c.max[1:]] for o, c in C.items()},
               z3={o: int(c.hist[0][i3:].sum()) for o, c in C.items()}, z3_acaso={o: [int(h[i3:].sum()) for h in c.hist[1:]] for o, c in C.items()},
               persistencia=dict(real=per[0], pares=per[1], acaso=[round(x, 4) for x in per0]),
               seleccao=resumo(cand), seleccao_acaso=acaso)
    if recal:
        res['recalibracao'] = recal
    if estudo == 'movimento':
        res['deriva_pp'] = {k: round(float(x), 3) for k, x in zip(nomes, deriva)}
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    s12 = [np.concatenate([x[i] for o in (1, 2) for x in C[o].guardadas]) for i in range(5)]
    pickle.dump(dict(res=res, cand=cand, atomos=L, hist={o: c.hist for o, c in C.items()}, bordas=mo.BORDAS, simples_e_pares=s12), open(saida / ('%s.pkl' % nome), 'wb'))
    with open(saida / 'experiencias.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps(res, ensure_ascii=False) + '\n')
    fala(json.dumps({k: v for k, v in res.items() if k not in ('alvos', 'texto')}, ensure_ascii=False)[:2600])
    return res, cand, L


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--rep', type=int)
    c.add_argument('--ordem', type=int)
    c.add_argument('--forcar', action='store_true', help='repete mesmo que já exista um resultado com o mesmo identificador')
    c.add_argument('experiencias', nargs='+', choices=list(EXP))
    a = c.parse_args()
    reg = Path(a.saida) / 'experiencias.jsonl'
    for e in a.experiencias:
        feitas = [json.loads(x)['id'] for x in reg.open(encoding='utf-8')] if reg.exists() else []
        if identidade(e, a.base) in feitas and not a.forcar:                       # retoma um lote interrompido sem repetir o que está feito
            print(e, 'já feita, com o mesmo código, configuração e dados')
            continue
        correr(e, a.base, a.saida, a.rep, a.ordem, lambda *x: print(*x, flush=True))
