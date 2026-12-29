"""Fase 2: junta as duas recolhas da Pinnacle (e a 1xBet) numa base com um registo por jogo.

  python3 research/blackbox/dados.py --fontes PASTA --saida PASTA

PASTA de fontes: ver obter_dados.sh. Nada é estimado nem preenchido: o que não foi observado fica vazio (nan) e é contado.

Regras de leitura (medidas em DATA_AUDIT.md)
  1. Identidade: as duas equipas (nomes da liquidação, data/team_aliases.json) e início a menos de 60 min. Quando os nomes não chegam, as
     próprias odds: as duas recolhas lêem a mesma casa, e o mesmo jogo tem os mesmos números. Jogo nas duas recolhas = um só.
  2. Instantes: T24 (24 h antes ou, se o jogo só apareceu depois, a primeira odd vista), T6, T2 (6 e 2 h antes) e T0 (última fotografia
     antes da hora marcada).
  3. Linha viva: uma linha só conta se mudou na última fotografia em que a família mudou. Apanha 95 % das linhas retiradas e perde 4 % das boas.
  4. Prova (OddsPapi, sem horas): a odd do instante só conta se for diferente de uma anterior. Sem isso pode ter aparecido depois.
  5. O fecho da OddsPapi não entra: é tirado à hora real do início e traz minutos de jogo.
  6. O resultado dos jogos de taça não entra: a liquidação só aceita jogos acabados aos 90 minutos, por isso faltam os empates que foram a
     prolongamento ou penáltis. O jogo fica na base e conta nos estudos do movimento das odds.
"""
import argparse
import collections
import datetime as dt
import difflib
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import polars as pl

R = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(R / 'scripts')]
import nucleo as n  # noqa: E402
import pinnacle_drops as pdr  # noqa: E402
import results_extra as rx  # noqa: E402
import settlement as st  # noqa: E402

GRELHA = np.arange(1440, -1, -20)                     # minutos antes do início
INST = {'T24': 1440, 'T6': 360, 'T2': 120, 'T0': 0}
FAMS = ('tot', 'ah', 'tt_home', 'tt_away')
LADOS = {'ml': ('home', 'draw', 'away'), 'ah': ('home', 'away'), 'tot': ('over', 'under'), 'tt_home': ('over', 'under'),
         'tt_away': ('over', 'under')}
JOVEM = re.compile(r'\bU ?-?\d\d\b|Youth|Reserve|Primavera|Junior|\bII\b', re.I)
FEM = re.compile(r'\bWomen\b|\(W\)|Femen|Femin|Frauen|Ladies|\bW$', re.I)
TACA = re.compile(r'\bcup\b|\bcopa\b|\bta[cç]a\b|pokal|\bcoupe\b|\bbeker\b|trophy|\bcoppa\b|\bkupas|\bcupa\b|shield|play[- ]?off|knockout', re.I)
TOL_FAMILIA = 60.                                      # s: mudou na mesma fotografia


def ts(s):
    return pdr.utc(s).timestamp()


def fam_linha(k):
    p = k.split('|')
    if p[0] == 'ml':
        return 'ml', None, p[1]
    if p[0] == 'tt':
        return 'tt_' + p[1], float(p[2]), p[3]
    return p[0], float(p[1]), p[2]


# ------------------------------------------------------------------------------------------ leitura das fontes
def ler_series(fontes):
    """Séries completas da recolha própria, por event_id (a versão com mais registos)."""
    S = {}
    for f in sorted(Path(fontes).glob('series/*.jsonl.gz')):
        for l in gzip.open(f, 'rt'):
            e = json.loads(l)
            k = str(e['event_id'])
            if k not in S or sum(map(len, e['mk'].values())) >= sum(map(len, S[k]['mk'].values())):
                S[k] = e
    return S


def ler_estados(fontes):
    A = json.load(open(Path(fontes) / 'pinnapi-dados' / 'pinnapi_estado.json', encoding='utf-8'))['games']
    B = json.load(open(Path(fontes) / 'pinnacle-dados' / 'pinnacle_estado.json', encoding='utf-8'))['games']
    return A, {k: g for k, g in B.items() if g.get('status') == 'ok' and g.get('mk')}, B


def semelhanca(a, b):
    return difflib.SequenceMatcher(None, pdr.norm(a), pdr.norm(b)).ratio()


def emparelhar(A, B):
    """event_id -> (fixtureId, como) do mesmo jogo na outra recolha, e os que lá estão com a casa e o visitante trocados.
    Primeiro pelos nomes; depois, nos que sobram, pelas odds de abertura, 6 h e 2 h, com pelo menos 20 em comum:
      odds      25 % ou mais das odds iguais ao cêntimo
      mistura   nomes parecidos e preços a menos de 3 pp (ou nomes bem parecidos e a menos de 6 pp)"""
    al = rx.load_aliases()
    dia = collections.defaultdict(list)
    for k, g in B.items():
        dia[pdr.utc(g['kickoff']).date()].append((k, g))
    out = {}
    for k, g in A.items():
        d = pdr.utc(g['kickoff'])
        for x in (-1, 0, 1):
            for k2, g2 in dia.get(d.date() + dt.timedelta(x), []):
                if abs((pdr.utc(g2['kickoff']) - d).total_seconds()) <= 3600 and rx.same_team(g['home'], g2['home'], al) \
                        and rx.same_team(g['away'], g2['away'], al):
                    out[k] = (k2, 'nomes')
    usados = {b for b, _ in out.values()}

    def odds(g):
        return {(k, c): float(v[c]) for k, v in (g.get('mk') or {}).items() for c in ('o', 'p6', 'p2') if (v.get(c) or 0) > 1}
    livres = sorted((ts(g['kickoff']), k) for k, g in B.items() if k not in usados)
    t2 = np.array([t for t, _ in livres])
    ob = {k: odds(B[k]) for _, k in livres}
    pares, trocas = [], []
    for k, g in A.items():
        if k in out:
            continue
        oa, t = odds(g), ts(g['kickoff'])
        for i in range(*np.searchsorted(t2, [t - 3600, t + 3600.5])):
            k2 = livres[i][1]
            h = B[k2]
            c = [x for x in oa if x in ob[k2]]
            if len(c) >= 20:
                a, b = (np.array([o[x] for x in c]) for o in (oa, ob[k2]))
                ig, d = float((np.abs(a - b) <= .0011 * np.maximum(1, a)).mean()), float(np.median(np.abs(1 / a - 1 / b)))
                n1, n2 = sorted((semelhanca(g['home'], h['home']), semelhanca(g['away'], h['away'])))
                if ig >= .25 or (n1 >= .42 and n2 >= .64 and d <= .03) or (n1 >= .55 and d <= .06):
                    pares.append((-ig, d, k, k2, 'odds' if ig >= .25 else 'nomes e preço'))
            if min(semelhanca(g['home'], h['away']), semelhanca(g['away'], h['home'])) >= .65:
                trocas.append((k, k2))
    for _, _, k, k2, como in sorted(pares):
        if k not in out and k2 not in usados:
            out[k] = (k2, como)
            usados.add(k2)
    return out, {k2: k for k, k2 in trocas if k not in out and k2 not in usados}


# ------------------------------------------------------------------------------------------ estado de um jogo
def degraus(rows, inicio):
    """Série -> (horas, odds) só com o que foi visto antes do início."""
    v = sorted((ts(a), float(b)) for a, b in rows)
    v = [x for x in v if x[0] < inicio and x[1] > 1]
    return (np.array([x[0] for x in v]), np.array([x[1] for x in v])) if v else (None, None)


def painel_jogo(e):
    """Odds em vigor em cada ponto da grelha: {(familia, linha): [odd por lado (73,)], hora da última mudança (73,)}."""
    ko = ts(e['starts'])
    g = ko - GRELHA * 60.
    g[-1] = ko - 1
    X = collections.defaultdict(dict)
    for k, rs in e['mk'].items():
        f, L, s = fam_linha(k)
        t, o = degraus(rs, ko)
        if t is None:
            continue
        i = np.searchsorted(t, g, side='right') - 1
        ok = i >= 0
        X[f, L][s] = (np.where(ok, o[np.clip(i, 0, None)], np.nan), np.where(ok, t[np.clip(i, 0, None)], -np.inf))
    out = {}
    for (f, L), d in X.items():
        if all(s in d for s in LADOS[f]):
            out[f, L] = (np.stack([d[s][0] for s in LADOS[f]], 1), np.max([d[s][1] for s in LADOS[f]], 0))
    return out, g


def linhas_painel(S, ids):
    """Tabela longa (jogo, ponto da grelha, família, linha, odds, idade, viva)."""
    J, G_, F, L_, O, I, V = ([] for _ in range(7))
    fid = {f: i for i, f in enumerate(LADOS)}
    for j, k in enumerate(ids):
        X, g = painel_jogo(S[k])
        for f in LADOS:
            ls = [(L, v) for (q, L), v in X.items() if q == f]
            if not ls:
                continue
            ult = np.max([v[1] for _, v in ls], 0)
            for L, (o, t) in ls:
                m = np.isfinite(o).all(1)
                if not m.any():
                    continue
                q = np.where(m)[0]
                J.append(np.full(len(q), j, np.int32))
                G_.append(q.astype(np.int16))
                F.append(np.full(len(q), fid[f], np.int8))
                L_.append(np.full(len(q), np.nan if L is None else L, np.float32))
                x = np.full((len(q), 3), np.nan)
                x[:, :o.shape[1]] = o[q]
                O.append(x)
                I.append(((g - t) / 60)[q])
                V.append((t >= ult - TOL_FAMILIA)[q])
    return dict(j=np.concatenate(J), g=np.concatenate(G_), f=np.concatenate(F), L=np.concatenate(L_).astype(float), o=np.concatenate(O),
                idade=np.concatenate(I), viva=np.concatenate(V))


def com_justas(T):
    p = np.full(T['o'].shape, np.nan)
    ml = T['f'] == 0
    p[ml] = n.potencia(T['o'][ml])
    p[~ml, :2] = n.potencia(T['o'][~ml, :2])
    T['p'] = p
    T['margem'] = np.nansum(1 / T['o'], 1) - 1
    return T


def principal(T, nj, ng):
    """Linha principal (a mais equilibrada das vivas) por jogo, ponto e família -> {campo: (nj, ng)}; e o 1X2."""
    out = {}

    def grava(nome, i, v):
        a = np.full((nj, ng), np.nan)
        a[T['j'][i], T['g'][i]] = v
        out[nome] = a
    i = np.where((T['f'] == 0) & T['viva'])[0]
    for c, nome in enumerate(('pH', 'pD', 'pA')):
        grava(nome, i, T['p'][i, c])
        grava('o_' + nome[1], i, T['o'][i, c])
    grava('mrg_ml', i, T['margem'][i])
    grava('idade_ml', i, T['idade'][i])
    for c, f in enumerate(LADOS):
        if f == 'ml':
            continue
        i = np.where((T['f'] == c) & T['viva'])[0]
        eq = np.abs(T['p'][i, 0] - .5)
        i = i[np.lexsort((eq, T['g'][i], T['j'][i]))]
        k = T['j'][i].astype(np.int64) * ng + T['g'][i]
        i = i[np.r_[True, k[1:] != k[:-1]]] if len(i) else i
        for nome, v in (('L_', T['L'][i]), ('p_', T['p'][i, 0]), ('oa_', T['o'][i, 0]), ('ob_', T['o'][i, 1]), ('mrg_', T['margem'][i]),
                        ('idade_', T['idade'][i])):
            grava(nome + f, i, v)
        nl = np.zeros((nj, ng))
        m = (T['f'] == c) & T['viva']
        np.add.at(nl, (T['j'][m], T['g'][m]), 1)
        out['n_' + f] = nl
    return out


def golos(out):
    """Golos esperados e vantagem da casa a partir das linhas principais."""
    out['lam'] = n.lam_de(out['p_tot'], out['L_tot'])
    out['lam_h'] = n.lam_de(out['p_tt_home'], out['L_tt_home'])
    out['lam_a'] = n.lam_de(out['p_tt_away'], out['L_tt_away'])
    s = out['lam'].shape
    t = out['lam'].ravel()
    x = out['pH'] / (out['pH'] + out['pA'])
    out['sup_ml'] = n.vantagem_de(t, x.ravel(), 'ml').reshape(s)
    out['sup_ah'] = n.vantagem_de(t, out['p_ah'].ravel(), 'ah', out['L_ah'].ravel()).reshape(s)
    return out


def odds_fixas(T, nj, ng, quais):
    """Odds de linhas fixas (ex.: Mais/Menos de 2,5), quando existem e estão vivas."""
    out = {}
    fid = {f: i for i, f in enumerate(LADOS)}
    for f, L in quais:
        i = np.where((T['f'] == fid[f]) & (T['L'] == L) & T['viva'])[0]
        for c, s in enumerate('ab'):
            a = np.full((nj, ng), np.nan)
            a[T['j'][i], T['g'][i]] = T['o'][i, c]
            out['o%s_%s_%g' % (s, f, L)] = a
        a = np.full((nj, ng), np.nan)
        a[T['j'][i], T['g'][i]] = T['p'][i, 0]
        out['pf_%s_%g' % (f, L)] = a
    return out


FIXAS = [('tot', 1.5), ('tot', 2.5), ('tot', 3.5), ('ah', 0.), ('tt_home', .5), ('tt_home', 1.5), ('tt_away', .5), ('tt_away', 1.5)]


# --------------------------------------------------------------------------------------- fichas sem horas (OddsPapi)
def linhas_fichas(B, ids, campo='mk'):
    """Mesma tabela longa para as fichas de quatro instantes. `viva` = prova de existência no instante (regra 4)."""
    J, G_, F, L_, O, V = ([] for _ in range(6))
    fid = {f: i for i, f in enumerate(LADOS)}
    for j, k in enumerate(ids):
        X = collections.defaultdict(dict)
        for q, v in (B[k].get(campo) or {}).items():
            f, L, s = fam_linha(q)
            X[f, L][s] = v
        for (f, L), d in X.items():
            if not all(s in d for s in LADOS[f]):
                continue
            v = [d[s] for s in LADOS[f]]
            prova = (True, any(x['o'] != x['p6'] for x in v), any(x['o'] != x['p2'] or x['p6'] != x['p2'] for x in v), False)
            for c, i in enumerate(('o', 'p6', 'p2', 'c')):
                o = [x[i] for x in v]
                if min(o) <= 1:
                    continue
                J.append(j)
                G_.append(c)
                F.append(fid[f])
                L_.append(np.nan if L is None else L)
                O.append(o + [np.nan] * (3 - len(o)))
                V.append(prova[c])
    T = dict(j=np.array(J, np.int32), g=np.array(G_, np.int16), f=np.array(F, np.int8), L=np.array(L_, float), o=np.array(O, float),
             viva=np.array(V, bool))
    T['idade'] = np.full(len(J), np.nan)
    return T


def coerentes(T):
    """Nas fichas sem horas, uma linha parada denuncia-se por dar golos (ou vantagem) longe da mediana das outras: tira-a."""
    for c, tol in ((2, .22), (1, None)):
        i = np.where((T['f'] == c) & T['viva'])[0]
        if not len(i):
            continue
        v = n.lam_de(T['p'][i, 0], T['L'][i]) if c == 2 else -T['L'][i] + (T['p'][i, 0] - .5) * 2.4      # ≈ vantagem em golos
        k = T['j'][i].astype(np.int64) * 8 + T['g'][i]
        o = np.lexsort((v, k))
        kk, vv = k[o], v[o]
        ini = np.r_[0, np.where(kk[1:] != kk[:-1])[0] + 1]
        fim = np.r_[ini[1:], len(kk)]
        med = np.repeat((vv[(ini + fim - 1) // 2] + vv[(ini + fim) // 2]) / 2, fim - ini)
        mau = np.abs(vv - med) > (tol or .30)
        T['viva'][i[o[mau]]] = False
    return T


# ------------------------------------------------------------------------------------------------- jogos
def paises(A, B, par):
    """Nome comum de liga: o da recolha própria quando a liga aparece nas duas."""
    v = collections.defaultdict(collections.Counter)
    for a, b in par.items():
        v[st.league_key(B[b])][st.league_key(A[a])] += 1
    return {k: c.most_common(1)[0][0] for k, c in v.items()}


def repetidos(ids, A, B):
    """Mesmo jogo duas vezes (mesmas equipas e categoria, a menos de 26 h; ou mesma liga, mesma hora, uma equipa igual e a outra quase) -> fica
    o primeiro da lista, que é o da recolha própria.
    Jogo de sub-19 ou feminino com o resultado do jogo sénior do mesmo dia -> resultado anulado."""
    al = rx.load_aliases()
    G = {(q, k): (A if q == 'a' else B)[k] for q, k in ids}
    dia = collections.defaultdict(list)
    for x, g in G.items():
        dia[pdr.utc(g['kickoff']).date()].append(x)
    cat = {x: (bool(JOVEM.search(' '.join(map(str, (g['league'], g['home'], g['away']))))),
               bool(FEM.search(' '.join(map(str, (g['league'], g['home'], g['away'])))))) for x, g in G.items()}
    ordem = {x: i for i, x in enumerate(ids)}
    sai, anula = {}, set()
    for x in ids:
        g = G[x]
        d = pdr.utc(g['kickoff'])
        for dd in (-1, 0, 1):
            for y in dia.get(d.date() + dt.timedelta(dd), []):
                if ordem[y] <= ordem[x] or y in sai:
                    continue
                h = G[y]
                dif = abs((pdr.utc(h['kickoff']) - d).total_seconds())
                u, v = rx.same_team(g['home'], h['home'], al), rx.same_team(g['away'], h['away'], al)
                if not (u and v) and (u or v) and dif == 0 and pdr.norm(g['league']) == pdr.norm(h['league']):
                    q = 'away' if u else 'home'
                    u = v = semelhanca(g[q], h[q]) >= .8
                if dif > 26 * 3600 or not (u and v):
                    continue
                if cat[x] == cat[y]:
                    if pdr.norm(g['league']) == pdr.norm(h['league']) or x[0] != y[0]:
                        sai[y] = (x, 'repetido')
                elif g.get('ft') and g.get('ft') == h.get('ft'):
                    anula.add(x if sum(cat[x]) > sum(cat[y]) else y)
    return [x for x in ids if x not in sai], anula, [(y, *v, G[y]['home'], G[y]['away'], G[y]['league'], G[y]['kickoff']) for y, v in sai.items()]


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def construir(fontes, saida):
    saida = Path(saida)
    saida.mkdir(parents=True, exist_ok=True)
    A, B, Btudo = ler_estados(fontes)
    S = ler_series(fontes)
    lig, trocados = emparelhar(A, B)
    como = {k: c for k, (_, c) in lig.items()}
    par = {k: b for k, (b, _) in lig.items()}
    rev = {b: a for a, b in par.items()}
    ids = [('a', k) for k in sorted(A, key=lambda k: (A[k]['kickoff'], k)) if k in S]
    ids += [('b', k) for k in sorted(B, key=lambda k: (B[k]['kickoff'], k)) if k not in rev and k not in trocados]
    liga = paises(A, B, par)
    ids, anulados, fora = repetidos(ids, A, B)
    fora += [(('b', k), ('a', a), 'repetido, com casa e visitante trocados', B[k]['home'], B[k]['away'], B[k]['league'], B[k]['kickoff']) for k, a in trocados.items()]
    dois = [k for k, b in par.items() if A[k].get('ft') and B[b].get('ft')]
    discorda = [k for k in dois if A[k]['ft'] != B[par[k]]['ft']]
    print('ligados', dict(collections.Counter(como.values())), '| com resultado nas duas', len(dois), '| resultados diferentes', len(discorda))
    for k in discorda:
        print('   ', A[k]['home'], A[k]['away'], A[k]['league'], A[k]['ft'], '|', B[par[k]]['home'], B[par[k]]['away'], B[par[k]]['league'], B[par[k]]['ft'], como[k])
        anulados.add(('a', k))
    print('repetidos retirados', len(fora), '| resultados anulados', len(anulados))
    J, tacas = [], 0
    for i, (q, k) in enumerate(ids):
        g = A[k] if q == 'a' else B[k]
        b = B.get(par.get(k)) if q == 'a' else g
        r = g if g.get('ft') else b if b and b.get('ft') else None
        if (q, k) in anulados:
            r = None
        pais, lg = st.league_key(g)
        if q == 'b':
            pais, lg = liga.get((pais, lg), (pais, lg))
        nomes = ' '.join(map(str, (g['league'], g['home'], g['away'])))
        ko = pdr.utc(g['kickoff'])
        obs = r['ft'] if r else (None, None)
        taca = bool(TACA.search(str(g['league']) + ' ' + str(b['league'] if b else '')))
        if r and taca:
            tacas += 1
            r = None
        J.append(dict(jogo=i, fonte='ambas' if q == 'a' and b else 'pinnapi' if q == 'a' else 'oddspapi',
                      id_pinnapi=k if q == 'a' else None, id_oddspapi=par.get(k) if q == 'a' else k, ligado=como.get(k) if q == 'a' else None, inicio=ko, dia=ko.date(),
                      casa=g['home'], fora=g['away'], liga_nome=g['league'], pais=pais, liga='%s | %s' % (pais, lg),
                      epoca='%d/%02d' % ((ko.year, ko.year % 100 + 1) if ko.month >= 7 else (ko.year - 1, ko.year % 100)),
                      topo=bool(st.top_league(g)), jovem=bool(JOVEM.search(nomes)), feminino=bool(FEM.search(nomes)),
                      cobertura_h=g.get('coverage_h') if q == 'a' else None,
                      taca=taca, hg=r['ft'][0] if r else None, ag=r['ft'][1] if r else None, hg_visto=obs[0], ag_visto=obs[1],
                      res_fonte=(r.get('ft_source') or '?') if r else None,
                      res_ligacao=re.sub('^outro:.*', 'outra recolha', str(r.get('ft_match') or 'directa')) if r else None))
    J = pl.DataFrame(J, infer_schema_length=None)
    na = sum(q == 'a' for q, _ in ids)
    print('jogos', len(J), '| recolha própria', na, '| só OddsPapi', len(J) - na, '| nas duas', len(par), '| com resultado', J['hg'].is_not_null().sum())
    J.write_parquet(saida / 'jogos.parquet')
    with open(saida / 'excluidos.csv', 'w', encoding='utf-8') as f:
        f.write('motivo,fonte,id,casa,fora,liga,inicio,fica\n')
        for (q, k), (q2, k2), m, *r in fora:
            f.write('%s,%s,%s,"%s","%s","%s",%s,%s\n' % (m, 'pinnapi' if q == 'a' else 'oddspapi', k, r[0], r[1], r[2], r[3], k2))
        for q, k in sorted(anulados):
            g = (A if q == 'a' else B)[k]
            m = 'resultados diferentes nas duas recolhas' if k in discorda else 'resultado do jogo sénior'
            f.write(m + ',%s,%s,"%s","%s","%s",%s,\n' % ('pinnapi' if q == 'a' else 'oddspapi', k, g['home'], g['away'], g['league'], g['kickoff']))

    # --- séries: painel de 20 em 20 min
    T = com_justas(linhas_painel(S, [k for q, k in ids if q == 'a']))
    P = principal(T, na, len(GRELHA))
    P = golos(P)
    P.update(odds_fixas(T, na, len(GRELHA), FIXAS))
    np.savez_compressed(saida / 'painel.npz', grelha=GRELHA, **{k: v.astype(np.float32) for k, v in P.items()})
    print('painel', P['pH'].shape, 'linhas lidas', len(T['j']), 'vivas %.1f%%' % (100 * T['viva'].mean()))

    # --- quatro instantes, as duas recolhas
    idb = [k for q, k in ids if q == 'b']
    Tb = coerentes(com_justas(linhas_fichas(B, idb)))
    Q = golos(principal(Tb, len(idb), 4))
    Q.update(odds_fixas(Tb, len(idb), 4, FIXAS))
    col = [int(np.where(GRELHA == m)[0][0]) for m in INST.values()]
    F = {}
    for k in P:
        if k in Q:
            X = P[k][:, col].copy()
            prim = np.argmax(np.isfinite(P[k]), 1)              # abertura = 24 h antes ou, se só apareceu depois, a primeira odd vista
            v = P[k][np.arange(na), prim]
            m = ~np.isfinite(X[:, 0]) & np.isfinite(v)
            X[m, 0] = v[m]
            F[k] = np.r_[X, Q[k]]
    vis = np.full(len(J), np.nan)                               # minutos antes do início em que o jogo foi visto pela 1.ª vez
    vis[:na] = GRELHA[np.argmax(np.isfinite(P['lam']), 1)]
    F['visto_min'] = np.repeat(vis[:, None], 4, 1)
    m = T['viva'] & np.isin(T['g'], col)
    de = {c: i for i, c in enumerate(col)}
    mb = Tb['viva']
    np.savez_compressed(saida / 'linhas.npz', j=np.r_[T['j'][m], Tb['j'][mb] + na], i=np.r_[[de[x] for x in T['g'][m]], Tb['g'][mb]].astype(np.int8),
                        f=np.r_[T['f'][m], Tb['f'][mb]], L=np.r_[T['L'][m], Tb['L'][mb]], o=np.r_[T['o'][m], Tb['o'][mb]].astype(np.float32),
                        p=np.r_[T['p'][m], Tb['p'][mb]].astype(np.float32))
    np.savez_compressed(saida / 'instantes.npz', **{k: v.astype(np.float32) for k, v in F.items()})
    print('instantes', F['pH'].shape, {i: int(np.isfinite(F['pH'][:, c]).sum()) for c, i in enumerate(INST)})

    # --- 1xBet nos mesmos instantes (só OddsPapi)
    idx = [k if q == 'b' else par.get(k) for q, k in ids]
    com = [i for i, k in enumerate(idx) if k and B[k].get('x1')]
    Tx = com_justas(linhas_fichas(B, [idx[i] for i in com], 'x1'))
    Tp = com_justas(linhas_fichas(B, [idx[i] for i in com], 'mk'))
    np.savez_compressed(saida / 'casas.npz', jogo=np.array(com), **{'x_' + k: v for k, v in Tx.items()}, **{'p_' + k: v for k, v in Tp.items()})
    print('1xBet: jogos', len(com), 'linhas', len(Tx['j']))
    man = {'fontes': {str(p.relative_to(fontes)): {'bytes': p.stat().st_size, 'sha256': sha(p)} for p in
                      [Path(fontes) / 'pinnapi-dados/pinnapi_estado.json', Path(fontes) / 'pinnacle-dados/pinnacle_estado.json',
                       *sorted(Path(fontes).glob('series/*.jsonl.gz'))]},
           'jogos': len(J), 'com_resultado': int(J['hg'].is_not_null().sum()), 'resultados_de_taca_fora': tacas, 'nas_duas': len(par), 'ligados_por': dict(collections.Counter(como.values())),
           'resultado_nas_duas': len(dois), 'resultados_diferentes': len(discorda), 'repetidos': len(fora), 'resultados_anulados': len(anulados), 'oddspapi_todos': len(Btudo)}
    json.dump(man, open(saida / 'manifesto.json', 'w'), indent=1)
    return J, P, F


if __name__ == '__main__':
    c = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    c.add_argument('--fontes', required=True)
    c.add_argument('--saida', required=True)
    a = c.parse_args()
    construir(a.fontes, a.saida)
