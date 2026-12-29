"""Fase 12: pôr à prova o próprio laboratório.

  python3 research/blackbox/controlos.py --base PASTA --saida PASTA

  poder      planta-se uma vantagem verdadeira num mundo em que o preço está certo e vê-se quantas vezes o percurso completo a encontra.
             Sem isto, «não encontrei nada» não quer dizer «não há nada».
  fugas      apaga-se tudo o que aconteceu depois da hora da decisão e confirma-se que nenhuma variável muda.
  repetidos  procura jogos que possam ser o mesmo com nomes diferentes.
"""
import argparse
import json
import pickle
import shutil
import sys
import tempfile
import time
import warnings
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomos as am  # noqa: E402
import atributos as at  # noqa: E402
import correr as co  # noqa: E402
import motor as mo  # noqa: E402
import nucleo as n  # noqa: E402
import validacao as va  # noqa: E402

warnings.filterwarnings('ignore')


# --------------------------------------------------------------------------------------------------------- poder
def poder(base, saida, nome='R-T2', efeitos=(4, 6, 8, 10, 14), repetir=40, tamanhos=((.06, .12), (.12, .30)), fala=print):
    """Condições de 1 e 2 factores, plantadas ao acaso. As de 3 e 4 entram na correcção com os valores p que tiveram na corrida real."""
    origem, relogio, _, divisao, _, _ = co.EXP[nome]
    M, A = co.ler_mesa(base, origem, relogio)
    if divisao == 'duas_recolhas':
        for k in ('n_tot', 'n_ah'):
            M['V'].pop(k, None)
    nomes = list(A)
    P = np.stack([A[k]['p'] for k in nomes], 1)
    E0, V = np.stack([A[k]['e'] for k in nomes], 1), np.stack([A[k]['v'] for k in nomes], 1)
    O = np.stack([A[k]['odd'] for k in nomes], 1)
    disp = np.isfinite(E0) & np.isfinite(V)
    tr, vl, te = co.periodos(M, divisao, np.isfinite(E0).any(1))
    X, L = am.gerar(M, tr, co.CFG['condicoes'])
    var = np.array([l_['var'] for l_ in L])
    f = co.CFG['motor']['n_min_europa'] if origem == 'europa' else 1
    nmin = {int(k): v * f for k, v in co.CFG['motor']['n_min'].items()}
    cs = co.CFG['seleccao']
    real = pickle.load(open(Path(saida) / ('%s.pkl' % nome), 'rb'))['cand']
    p34 = np.array([r['p_va'] for r in real if r['ordem'] > 2])
    rng = np.random.default_rng(co.CFG['semente'] + 7)
    R = mo.acaso_resultado(rng, A, nomes, M['lam'], M['sup_t'], repetir)
    vi = np.unique(var, return_inverse=True)[1]
    out = []
    t0 = time.time()
    for lo, hi in tamanhos:
        for ef in efeitos:
            ach = conf = 0
            ns, roi, real_ = [], [], []
            for r in range(repetir):
                # escolher a condição e a aposta a favorecer
                while True:
                    a, b = rng.integers(X.shape[1], size=2)
                    k = int(rng.integers(len(nomes)))
                    if a == b or vi[a] == vi[b]:
                        continue
                    m = X[:, a] & X[:, b]
                    s = (m & tr & disp[:, k]).sum() / max((tr & disp[:, k]).sum(), 1)
                    if lo <= s < hi and (m & tr & disp[:, k]).sum() >= nmin[2] and (m & vl).sum() >= 25 and (m & te).sum() >= 25:
                        break
                E = np.where(disp, R[r], np.nan).astype(float)
                # probabilidade verdadeira = a do preço + efeito, nos jogos da condição: parte das apostas perdidas (ou meio perdidas) passa a ganha
                q = np.where(m & disp[:, k])[0]
                e = E[q, k]
                w = np.where(e >= 0, 0., np.where(-e > .75 * P[q, k], 1., .5))
                vira = (w > 0) & (rng.random(len(q)) < np.clip(ef / 100 / np.maximum(1 - P[q, k], .05), 0, 1))
                antes = float(e.mean())
                E[q[vira], k] += w[vira]
                real_.append(100 * (float(E[q, k].mean()) - antes))
                roi.append(float(np.nanmean(O[q, k] * np.minimum(P[q, k] + ef / 100, .999) - 1)))
                C = mo.pesquisar(X[tr], var, disp[tr], E[tr], V[tr], np.zeros((0, tr.sum(), len(nomes)), np.float32), nmin, 2.5, 2, None, 0, lambda *x: None)
                ord_, alvo, conds, nt, z = mo.juntar(C)
                cand = []
                for o in ('1', '2'):
                    i = np.where((ord_ == int(o)) & (z > 1.645))[0]
                    if len(i):
                        cand += list(i[va.diversos(X[tr], alvo[i], conds[i], z[i], cs['quotas_por_ordem'][o], cs['semelhanca_max'], disp[tr])])
                pv, pt, igual = [], [], []
                for c in cand:
                    j = int(alvo[c])
                    mm = X[:, conds[c][conds[c] >= 0]].all(1)
                    zv, nv = va.z_de(E[:, j], V[:, j], mm & vl)
                    zt, nt_ = va.z_de(E[:, j], V[:, j], mm & te)
                    pv.append(float(n.p_unilateral(zv)) if nv >= cs['n_validacao_min'] else 1.)
                    pt.append(float(n.p_unilateral(zt)) if nt_ >= cs['n_teste_min'] else 1.)
                    d = tr & disp[:, k]
                    igual.append(j == k and (mm & m & d).sum() > .5 * min((mm & d).sum(), (m & d).sum()))
                passa = n.bh(np.r_[pv, p34], cs['fdr_validacao'])[0][:len(pv)]
                s_ = np.where(passa)[0]
                igual = np.array(igual)
                ach += bool(igual[s_].any()) if len(s_) else 0
                if len(s_):
                    h = n.holm([pt[x] for x in s_])[1]
                    conf += bool((igual[s_] & (h <= cs['alfa_teste'])).any())
                ns.append(int((m & tr & disp[:, k]).sum()))
            out.append(dict(estudo=nome, efeito_pp=ef, parte_dos_jogos=[lo, hi], n_treino=float(np.mean(ns)), plantado_pp=float(np.mean(real_)), roi_verdadeiro=float(np.mean(roi)), encontrado=ach / repetir, confirmado=conf / repetir, repeticoes=repetir))
            fala(nome, out[-1], '%.0f s' % (time.time() - t0))
    return out


def detectavel():
    """Contas de guardanapo: a vantagem mínima que se vê com n apostas (z = 2,5 com 80 % de hipóteses), a odd 1,90 e p de 50 %."""
    r = []
    for k in (100, 250, 500, 1000, 2500, 5000, 10000):
        d = (2.5 + .84) * .5 / np.sqrt(k)
        r.append(dict(apostas=k, efeito_pp=float(100 * d), roi=float(1.9 * (.5 + d) - 1)))
    return r


# --------------------------------------------------------------------------------------------------------- fugas
def fugas(base, fala=print):
    """Estraga tudo o que é posterior à decisão e volta a construir a mesa. As variáveis têm de sair iguais."""
    out = []
    for rel, i0, col in (('T6', 2, 55), ('T2', 3, 67)):
        with tempfile.TemporaryDirectory() as t:
            for f in Path(base).iterdir():
                if f.name not in ('instantes.npz', 'painel.npz', 'linhas.npz'):
                    (Path(t) / f.name).symlink_to(f.resolve())
            rng = np.random.default_rng(1)
            z = dict(np.load(Path(base) / 'instantes.npz', allow_pickle=True))
            nI = len(at.INST)
            for k, v in z.items():
                if v.ndim >= 2 and v.shape[1] == nI and v.dtype.kind == 'f':
                    v = v.copy()
                    v[:, i0:] = rng.random(v[:, i0:].shape)
                    z[k] = v
            np.savez(Path(t) / 'instantes.npz', **z)
            z = dict(np.load(Path(base) / 'painel.npz', allow_pickle=True))
            nG = len(z['grelha'])
            for k, v in z.items():
                if v.ndim == 2 and v.shape[1] == nG and v.dtype.kind == 'f':
                    v = v.copy()
                    v[:, col:] = rng.random(v[:, col:].shape)
                    z[k] = v
            np.savez(Path(t) / 'painel.npz', **z)
            shutil.copy(Path(base) / 'linhas.npz', Path(t) / 'linhas.npz')
            A, B = at.mesa(at.Base(base), rel), at.mesa(at.Base(t), rel)
            iguais = len(A['j']) == len(B['j']) and (A['j'] == B['j']).all()
            mal = [k for k in A['V'] if not iguais or not np.allclose(np.nan_to_num(A['V'][k].astype(float), nan=-9e9), np.nan_to_num(B['V'][k].astype(float), nan=-9e9))]
        out.append(dict(decisao=rel, variaveis=len(A['V']), mesmos_jogos=bool(iguais), mudaram=mal))
        fala('fugas', out[-1])
    return out


# ------------------------------------------------------------------------------------------------------ repetidos
def repetidos(base):
    """Pares de jogos com o mesmo início e preços iguais em três mercados: ou são o mesmo jogo, ou coincidência."""
    import polars as pl
    B = at.Base(base)
    J = pl.read_parquet(Path(base) / 'jogos.parquet')
    F = B.F
    i = at.INST.index('T2')
    x = np.stack([F['pH'][:, i], F['pD'][:, i], F['lam'][:, i]], 1)
    ok = np.isfinite(x).all(1)
    t = (B.inicio // 1800).astype(np.int64)
    d = {}
    for j in np.where(ok)[0]:
        for s in (0, 1):
            d.setdefault((int(t[j]) + s, *np.round(x[j], 3)), []).append(int(j))
    par = {tuple(sorted((a, b))) for v in d.values() if len(v) > 1 for a in v for b in v if a < b}
    nm = [c for c in J.columns if J[c].dtype == pl.String]
    return dict(pares=len(par), exemplos=[[{c: J[c][k] for c in nm[:6]} for k in p] for p in sorted(par)[:10]])


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--base', required=True)
    c.add_argument('--saida', required=True)
    c.add_argument('--repetir', type=int, default=40)
    c.add_argument('--so-poder', action='store_true', help='refaz só as vantagens plantadas')
    a = c.parse_args()
    f = lambda *x: print(*x, flush=True)                                                                # noqa: E731
    if a.so_poder:
        R = json.load(open(Path(a.saida) / 'controlos.json', encoding='utf-8'))
    else:
        R = dict(detectavel=detectavel(), fugas=fugas(a.base, f), repetidos=repetidos(a.base))
        f(R['repetidos'])
    R['poder'] = poder(a.base, a.saida, 'R-EU-PRE', efeitos=(2, 3, 4, 6), repetir=max(1, a.repetir // 2), fala=f) + poder(a.base, a.saida, 'R-T2', repetir=a.repetir, fala=f)
    json.dump(R, open(Path(a.saida) / 'controlos.json', 'w'), ensure_ascii=False, indent=1, default=float)
