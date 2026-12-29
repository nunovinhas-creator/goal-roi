"""Fase 3: o que se sabe de cada jogo na hora da decisão, e as apostas que se podiam fazer a essa hora.

Relógios (hora da decisão)
  T6  6 h antes     usa a abertura e as 6 h                       goal-roi, as duas recolhas
  T2  2 h antes     usa a abertura, as 6 h e as 2 h               goal-roi, as duas recolhas
  T0  última foto   usa tudo até à última fotografia pré-jogo     só recolha própria (com percurso de 20 em 20 min)

Nenhuma variável usa nada posterior ao relógio. O movimento posterior e o resultado só entram como alvo.
"""
import sys
from pathlib import Path

import numpy as np
import polars as pl

sys.path.insert(0, str(Path(__file__).resolve().parent))
import nucleo as n  # noqa: E402

FID = {'ml': 0, 'ah': 1, 'tot': 2, 'tt_home': 3, 'tt_away': 4}
INST = ('AB', 'T6', 'T2', 'T0')
PAISES = ('england', 'spain', 'italy', 'israel', 'portugal', 'france', 'turkey', 'saudi arabia')         # só ficam os que têm jogos que cheguem
HORAS = {'T6': 6, 'T2': 2, 'T0': 0}
JANELAS = {'T6': [('ab_6', 0, 1)], 'T2': [('ab_6', 0, 1), ('6_2', 1, 2), ('ab_2', 0, 2)],
           'T0': [('ab_6', 0, 1), ('6_2', 1, 2), ('2_0', 2, 3), ('ab_0', 0, 3)]}
TXT_J = {'ab_6': 'da abertura às 6 h', '6_2': 'das 6 h às 2 h', 'ab_2': 'da abertura às 2 h', '2_0': 'das 2 h ao início', 'ab_0': 'da abertura ao início'}


class Base:
    def __init__(self, pasta):
        p = Path(pasta)
        self.J = pl.read_parquet(p / 'jogos.parquet')
        self.F = {k: v.astype(float) for k, v in np.load(p / 'instantes.npz').items()}
        z = np.load(p / 'linhas.npz')
        k = self.chave(z['j'], z['i'], z['f'], z['L'])
        o = np.argsort(k, kind='stable')
        self.k, self.lp, self.lo = k[o], z['p'][o].astype(float), z['o'][o].astype(float)
        self.painel = p / 'painel.npz'
        self.hg = self.J['hg'].cast(pl.Float64).to_numpy()
        self.ag = self.J['ag'].cast(pl.Float64).to_numpy()
        self.dia = self.J['dia'].to_numpy().astype('datetime64[D]')
        self.inicio = self.J['inicio'].dt.epoch('s').to_numpy()

    @staticmethod
    def chave(j, i, f, L):
        return ((np.asarray(j, np.int64) * 4 + i) * 5 + f) * 256 + np.round((np.nan_to_num(L) + 20) * 4).astype(np.int64)

    def ler(self, j, i, f, L):
        """(probabilidades, odds) da linha no instante i, nan se não existia."""
        q = self.chave(j, i, f, L)
        a = np.clip(np.searchsorted(self.k, q), 0, len(self.k) - 1)
        ok = self.k[a] == q
        return np.where(ok[:, None], self.lp[a], np.nan), np.where(ok[:, None], self.lo[a], np.nan)


def p_handicap(L, lam, sup):
    """Probabilidade justa da casa na linha de handicap L, com `lam` golos e `sup` de vantagem."""
    out = np.full(len(L), np.nan)
    ok = np.isfinite(L) & np.isfinite(lam) & np.isfinite(sup) & (lam - np.abs(sup) > .03)
    if not ok.any():
        return out
    M = n.matriz((lam[ok] + sup[ok]) / 2, (lam[ok] - sup[ok]) / 2)
    D = np.subtract.outer(np.arange(11), np.arange(11))
    l_ = L[ok]
    q = np.round(l_ * 4).astype(int) % 2 != 0
    w = d = 0
    for x in (np.where(q, l_ - .25, l_), np.where(q, l_ + .25, l_)):
        z = D[None] + x[:, None, None]
        w, d = w + (M * (z > 1e-9)).sum((1, 2)), d + (M * (z < -1e-9)).sum((1, 2))
    out[ok] = w / (w + d)
    return out


def variancia_nula(fam, L, lado, p, lam, sup):
    """Variância do resíduo se o preço estiver certo, pela matriz de golos (com devoluções e meias apostas)."""
    v = p * (1 - p)
    if fam == 'ml':
        return v
    ok = np.isfinite(L) & np.isfinite(lam) & np.isfinite(sup) & (lam - np.abs(sup) > .03) & np.isfinite(p)
    if ok.any():
        M = n.matriz((lam[ok] + sup[ok]) / 2, (lam[ok] - sup[ok]) / 2).reshape(ok.sum(), -1)
        hg, ag = (x.ravel() for x in np.meshgrid(range(11), range(11), indexing='ij'))
        f = np.stack([n.fraccao(fam, L[ok], lado, np.full(ok.sum(), h), np.full(ok.sum(), a)) for h, a in zip(hg, ag)], 1)
        v = v.copy()
        v[ok] = (M * n.residuo(f, p[ok][:, None]) ** 2).sum(1)
    return v


def mesa(B, relogio):
    """Tudo o que se sabe à hora `relogio`. -> dict com linhas (jogos), variáveis, textos, apostas."""
    t = INST.index(relogio)
    F = B.F
    base = np.isfinite(F['lam'][:, t]) & (np.isfinite(F['sup_ah'][:, t]) | np.isfinite(F['pH'][:, t]))
    j = np.where(base)[0]
    g = {k: v[j] for k, v in F.items()}
    J = B.J[j]
    V, D = {}, {}

    def poe(nome, v, texto, grupo, janela=None):
        V[nome] = np.asarray(v, float)
        D[nome] = dict(texto=texto, grupo=grupo, janela=janela, disponivel=relogio)
    sup = np.where(np.isfinite(g['sup_ah']), g['sup_ah'], g['sup_ml'])
    casa_fav = np.where(np.isfinite(g['pH'][:, t]), g['pH'][:, t] >= g['pA'][:, t], sup[:, t] >= 0)
    s = np.where(casa_fav, 1., -1.)
    pF = np.where(casa_fav[:, None], g['pH'], g['pA'])
    pN = np.where(casa_fav[:, None], g['pA'], g['pH'])
    lF = np.where(casa_fav[:, None], g['lam_h'], g['lam_a'])
    lN = np.where(casa_fav[:, None], g['lam_a'], g['lam_h'])
    # níveis
    poe('pF', 100 * pF[:, t], 'probabilidade do favorito (%)', 'nivel')
    poe('pD', 100 * g['pD'][:, t], 'probabilidade do empate (%)', 'nivel')
    poe('lam', g['lam'][:, t], 'golos esperados', 'nivel')
    poe('sup', np.abs(sup[:, t]), 'vantagem do favorito em golos', 'nivel')
    poe('lamN', lN[:, t], 'golos esperados do não favorito', 'nivel')
    poe('lamF', lF[:, t], 'golos esperados do favorito', 'nivel')
    poe('mrg_ml', 100 * g['mrg_ml'][:, t], 'margem do 1X2 (%)', 'nivel')
    poe('mrg_tot', 100 * g['mrg_tot'][:, t], 'margem dos totais (%)', 'nivel')
    poe('n_tot', g['n_tot'][:, t], 'linhas de totais abertas', 'nivel')
    poe('n_ah', g['n_ah'][:, t], 'linhas de handicap abertas', 'nivel')
    if t > 1:
        poe('pF_ab', 100 * pF[:, 0], 'probabilidade do favorito na abertura (%)', 'nivel')
        poe('lam_ab', g['lam'][:, 0], 'golos esperados na abertura', 'nivel')
    # incoerências entre mercados no mesmo instante
    poe('inc_sup', s * (g['sup_ml'] - g['sup_ah'])[:, t], 'favorito mais forte no 1X2 do que no handicap (golos)', 'relacao')
    poe('inc_gol', (g['lam_h'] + g['lam_a'] - g['lam'])[:, t], 'golos por equipa acima do total do jogo (golos)', 'relacao')
    M_ok = np.isfinite(sup[:, t]) & (g['lam'][:, t] - np.abs(sup[:, t]) > .03)
    pdm = np.full(len(j), np.nan)
    M = n.matriz((g['lam'][M_ok, t] + sup[M_ok, t]) / 2, (g['lam'][M_ok, t] - sup[M_ok, t]) / 2)
    pdm[M_ok] = np.einsum('ijj->i', M)
    poe('inc_emp', 100 * (g['pD'][:, t] - pdm), 'empate acima do que os golos e o handicap dizem (pp)', 'relacao')
    # movimentos
    for w, a, b in JANELAS[relogio]:
        tx = TXT_J[w]
        dd = lambda x: x[:, b] - x[:, a]                                                              # noqa: E731
        poe('d_pF_' + w, 100 * dd(pF), 'favorito no 1X2 (pp) ' + tx, 'mov', w)
        poe('d_pD_' + w, 100 * dd(g['pD']), 'empate (pp) ' + tx, 'mov', w)
        poe('d_pN_' + w, 100 * dd(pN), 'não favorito (pp) ' + tx, 'mov', w)
        poe('d_ah_' + w, s * dd(g['sup_ah']), 'favorito no handicap (golos) ' + tx, 'mov', w)
        poe('d_lam_' + w, dd(g['lam']), 'golos esperados ' + tx, 'mov', w)
        poe('d_lF_' + w, dd(lF), 'golos do favorito ' + tx, 'mov', w)
        poe('d_lN_' + w, dd(lN), 'golos do não favorito ' + tx, 'mov', w)
        for L in (2.5, 3.5):
            for c, nm in (('a', 'Mais'), ('b', 'Menos')):
                o = g['o%s_tot_%g' % (c, L)]
                poe('q_%s%g_%s' % ('o' if c == 'a' else 'u', L, w), 100 * (1 - o[:, b] / o[:, a]), 'queda da odd de %s de %g (%%) ' % (nm, L) + tx, 'odd', w)
        poe('d_mrg_' + w, 100 * dd(g['mrg_ml']), 'margem do 1X2 (pp) ' + tx, 'mov', w)
        # relações entre movimentos
        dm = s * dd(g['sup_ml'])
        da = s * dd(g['sup_ah'])
        poe('x_res_' + w, dm - da, '1X2 a mexer mais do que o handicap, a favor do favorito (golos) ' + tx, 'relacao', w)
        dg = dd(g['lam_h']) + dd(g['lam_a'])
        poe('x_gol_' + w, dg - dd(g['lam']), 'golos por equipa a mexer mais do que o total (golos) ' + tx, 'relacao', w)
        k = np.stack([100 * dd(pF) / 1.5, s * dd(g['sup_ah']) / .08, dd(g['lam']) / .08, dd(g['lam_h']) / .08, dd(g['lam_a']) / .08], 1)
        poe('n_mexe_' + w, np.where(np.isfinite(k).sum(1) >= 3, (np.abs(k) >= 1).sum(1), np.nan), 'mercados que mexeram ' + tx, 'relacao', w)
        gg = k[:, 2:]
        poe('n_golos_' + w, np.where(np.isfinite(gg).sum(1) >= 2, (gg >= 1).sum(1) - (gg <= -1).sum(1), np.nan),
            'mercados de golos a subir menos a descer ' + tx, 'relacao', w)
        poe('contra_res_' + w, np.where(np.isfinite(dm + da), (dm * da < 0) & (np.abs(dm) >= .05) & (np.abs(da) >= .05), np.nan),
            '1X2 e handicap em sentidos contrários ' + tx, 'marca', w)
        poe('contra_gol_' + w, np.where(np.isfinite(dg + dd(g['lam'])), (dg * dd(g['lam']) < 0) & (np.abs(dg) >= .05) & (np.abs(dd(g['lam'])) >= .05), np.nan),
            'total e golos por equipa em sentidos contrários ' + tx, 'marca', w)
        poe('fav_golos_' + w, np.where(np.isfinite(da + dd(g['lam'])), np.sign(da) * np.sign(dd(g['lam'])) * ((np.abs(da) >= .05) & (np.abs(dd(g['lam'])) >= .05)), np.nan),
            'favorito e golos no mesmo sentido (1) ou em sentidos contrários (-1) ' + tx, 'marca3', w)
    # forma: comparar janelas seguidas
    if relogio != 'T6':
        ws = [(a, b, w) for w, a, b in JANELAS[relogio] if not w.startswith('ab') or w == 'ab_6']
        (a1, b1, _), (a2, b2, w2) = ws[-2], ws[-1]
        for nm, x, th, tt in (('F', 100 * pF, 1., 'favorito'), ('ah', s[:, None] * g['sup_ah'], .05, 'favorito no handicap'), ('gol', g['lam'], .05, 'golos')):
            u, v = x[:, b1] - x[:, a1], x[:, b2] - x[:, a2]
            ok = np.isfinite(u + v)
            grande = (np.abs(u) >= th) & (np.abs(v) >= th)
            poe('inv_' + nm, np.where(ok, np.where(grande & (u * v < 0), np.sign(v), 0), np.nan), 'inversão do movimento (%s): 1 desceu e subiu, -1 subiu e desceu' % tt, 'marca3', w2)
            poe('cont_' + nm, np.where(ok, np.where(grande & (u * v > 0), np.sign(v), 0), np.nan), 'movimento que continua (%s): 1 sempre a subir, -1 sempre a descer' % tt, 'marca3', w2)
            poe('volta_' + nm, np.where(ok, (np.abs(u + v) < .4 * th) & (np.maximum(np.abs(u), np.abs(v)) >= 1.5 * th), np.nan),
                'mexeu e voltou ao ponto de partida (%s)' % tt, 'marca', w2)
    # contexto
    ko = J['inicio'].dt
    h = ko.hour().to_numpy() + ko.minute().to_numpy() / 60
    poe('fav_casa', casa_fav, 'favorito joga em casa', 'marca')
    poe('topo', J['topo'].to_numpy(), 'liga principal', 'marca')
    poe('fem', J['feminino'].to_numpy(), 'jogo feminino', 'marca')
    poe('jovem', J['jovem'].to_numpy(), 'escalão jovem ou equipa B', 'marca')
    poe('fds', ko.weekday().to_numpy() >= 6, 'sábado ou domingo', 'marca')
    poe('hora', h, 'hora do início (UTC)', 'nivel')
    pais = J['pais'].to_numpy()
    for x in PAISES:
        poe('pais_' + x, pais == x, 'país: ' + x, 'marca')
    if relogio == 'T0':
        percurso(B, j, s, poe)
    return dict(relogio=relogio, t=t, j=j, J=J, V=V, D=D, s=s, casa_fav=casa_fav, g=g, sup=sup, lam=g['lam'][:, t], sup_t=sup[:, t],
                dia=B.dia[j], inicio=B.inicio[j], hg=B.hg[j], ag=B.ag[j], liga=J['liga'].to_numpy(), fonte=J['fonte'].to_numpy())


# ------------------------------------------------------------------------------------------- percurso (T0)
def zigzag(x, th):
    """Número de inversões de pelo menos `th` ao longo de uma linha (ignora nan)."""
    out = np.zeros(len(x))
    for i, y in enumerate(x):
        y = y[np.isfinite(y)]
        if len(y) < 3:
            out[i] = np.nan
            continue
        d, ext, k = 0, y[0], 0
        mi = ma = y[0]
        for v in y[1:]:
            if d == 0:
                mi, ma = min(mi, v), max(ma, v)
                if v - mi >= th:
                    d, ext = 1, v
                elif ma - v >= th:
                    d, ext = -1, v
            elif d == 1:
                if v > ext:
                    ext = v
                elif ext - v >= th:
                    d, ext, k = -1, v, k + 1
            else:
                if v < ext:
                    ext = v
                elif v - ext >= th:
                    d, ext, k = 1, v, k + 1
        out[i] = k
    return out


def corrida(x):
    """Maior número de passos seguidos no mesmo sentido (passos sem mudança não contam nem interrompem)."""
    d = np.sign(np.diff(x, axis=1))
    d[~np.isfinite(d)] = 0
    best = np.zeros(len(x))
    cur = np.zeros(len(x))
    last = np.zeros(len(x))
    for k in range(d.shape[1]):
        v = d[:, k]
        m = v != 0
        cur = np.where(m, np.where(v == last, cur + 1, 1), cur)
        last = np.where(m, v, last)
        best = np.maximum(best, cur)
    return best


def percurso(B, j, s, poe):
    z = np.load(B.painel)
    na = z['pH'].shape[0]
    if (j >= na).any():
        raise ValueError('T0 só existe na recolha própria')
    G = z['grelha']
    lados = {'F': (100 * np.where((s > 0)[:, None], z['pH'][j], z['pA'][j]).astype(float), 1., 1.5, 'favorito (pp)'),
             'ah': (s[:, None] * z['sup_ah'][j].astype(float), .05, .08, 'favorito no handicap (golos)'),
             'gol': (z['lam'][j].astype(float), .05, .08, 'golos esperados')}
    prim = {}
    for nm, (x, th, forte, tt) in lados.items():
        ab = np.full(len(x), np.nan)
        k0 = np.argmax(np.isfinite(x), 1)
        tem = np.isfinite(x).any(1)
        ab[tem] = x[np.arange(len(x)), k0][tem]
        y = x.copy()                                                  # última odd conhecida
        for c in range(1, y.shape[1]):
            y[:, c] = np.where(np.isfinite(y[:, c]), y[:, c], y[:, c - 1])
        net = y[:, -1] - ab
        st = np.abs(np.diff(y, axis=1))
        tot = np.nansum(st, 1)
        poe('inv_n_' + nm, zigzag(x, th), 'número de inversões, ' + tt, 'percurso')
        poe('mud_n_' + nm, np.where(tem, (st > th / 10).sum(1), np.nan), 'fotografias em que mexeu, ' + tt, 'percurso')
        poe('efic_' + nm, np.where(tot > th, np.abs(net) / np.maximum(tot, 1e-9), np.nan), 'percurso directo (1) ou aos ziguezagues (0), ' + tt, 'percurso')
        poe('ampl_' + nm, np.where(tem, np.nanmax(np.where(tem[:, None], y, 0), 1) - np.nanmin(np.where(tem[:, None], y, 0), 1), np.nan),
            'distância entre o máximo e o mínimo, ' + tt, 'percurso')
        poe('total_' + nm, np.where(tem, tot, np.nan), 'movimento total, somando todos os passos, ' + tt, 'percurso')
        if nm != 'ah':
            poe('vol_' + nm, np.where(tem, 100 * tot / ab, np.nan), 'movimento total em percentagem do nível de abertura, ' + tt, 'percurso')
        poe('acel_' + nm, (y[:, -1] - y[:, -4]) - (y[:, -4] - y[:, -7]), 'aceleração: movimento da última hora menos o da hora anterior, ' + tt, 'percurso')
        poe('corr_' + nm, np.where(tem, corrida(y), np.nan), 'maior série de passos no mesmo sentido, ' + tt, 'percurso')
        for m in (60, 180):
            c = int(m / 20)
            poe('ult%d_%s' % (m, nm), y[:, -1] - y[:, -1 - c], 'movimento nos últimos %d min, ' % m + tt, 'percurso')
        w3 = y[:, 3:] - y[:, :-3]                                     # janelas de 60 min
        a = np.nan_to_num(np.abs(w3))
        k = a.argmax(1)
        poe('pico_' + nm, np.where(tem, w3[np.arange(len(x)), k], np.nan), 'maior movimento em 60 min, ' + tt, 'percurso')
        poe('hpico_' + nm, np.where(tem & (a.max(1) >= th), G[3:][k] / 60, np.nan), 'horas antes do início em que foi o maior movimento, ' + tt, 'percurso')
        f = np.abs(y - ab[:, None]) >= forte
        q = np.where(f.any(1), G[f.argmax(1)] / 60, np.nan)
        prim[nm] = q
        poe('h1_' + nm, q, 'horas antes do início do 1.º movimento forte, ' + tt, 'percurso')
        ex = np.nanmax(np.where(tem[:, None], np.abs(y - ab[:, None]), 0), 1)
        poe('recuo_' + nm, np.where(tem & (ex >= forte), 1 - np.abs(net) / np.maximum(ex, 1e-9), np.nan), 'parte do movimento que foi desfeita, ' + tt, 'percurso')
    r, g_ = np.fmax(prim['F'], prim['ah']), prim['gol']
    poe('ordem', np.where(np.isfinite(r) & np.isfinite(g_), np.sign(np.where(np.abs(r - g_) < .34, 0, r - g_)), np.nan),
        'quem mexeu primeiro: 1 resultado, 0 ao mesmo tempo, -1 golos', 'marca3')


# --------------------------------------------------------------------------------------------------- apostas
def apostas(B, M, odd_min=1.10, odd_max=15.):
    """Alvos: odd real nesse instante, probabilidade justa, resíduo, lucro, variância sob o acaso e movimento posterior."""
    j, t, g, cf = M['j'], M['t'], M['g'], M['casa_fav']
    A = {}
    N = len(j)

    def junta(nome, texto, fam, lado, L, p, o):
        """lado: vector de 'home/draw/away' ou 'over/under' (uma cadeia ou um vector)."""
        lado = np.broadcast_to(np.asarray(lado), (N,))
        fam_ = np.broadcast_to(np.asarray(fam), (N,))
        L = np.broadcast_to(np.asarray(L, float), (N,)).copy()
        ok = np.isfinite(p) & np.isfinite(o) & (o >= odd_min) & (o <= odd_max)
        fr, v = np.full(N, np.nan), np.full(N, np.nan)
        dep = {x: np.full(N, np.nan) for x in ('T2', 'T0')}
        for f in np.unique(fam_):
            for l_ in np.unique(lado):
                m = ok & (fam_ == f) & (lado == l_)
                if not m.any():
                    continue
                fr[m] = n.fraccao(f, L[m], l_, M['hg'][m], M['ag'][m])
                v[m] = variancia_nula(f, L[m], l_, p[m], M['lam'][m], M['sup_t'][m])
                c = {'home': 0, 'draw': 1, 'away': 2 if f == 'ml' else 1, 'over': 0, 'under': 1}[l_]
                for x in dep:
                    i = INST.index(x)
                    if i <= t:
                        continue
                    q, _ = B.ler(j[m], i, FID[f], L[m])
                    q = q[:, c]
                    if f != 'ml':                                      # a linha saiu: preço implícito da linha principal
                        lam, sup = g['lam'][m, i], M['sup'][m, i]
                        d = p_handicap(L[m], lam, sup) if f == 'ah' else np.full(m.sum(), np.nan)
                        if f != 'ah':
                            la = lam if f == 'tot' else g['lam_h' if f == 'tt_home' else 'lam_a'][m, i]
                            for y in np.unique(L[m]):
                                z = L[m] == y
                                d[z] = np.where(np.isfinite(la[z]), n.p_over(np.nan_to_num(la[z], nan=1.), y), np.nan)
                        d = d if c == 0 else 1 - d
                        q = np.where(np.isfinite(q), q, d)
                    dep[x][m] = q
        A[nome] = dict(texto=texto, fam=fam_, lado=lado, L=L, p=np.where(ok, p, np.nan), odd=np.where(ok, o, np.nan), fr=fr, v=v,
                       e=n.residuo(fr, p), lucro=n.lucro(fr, o), p2=dep['T2'], p0=dep['T0'])
    x = lambda k: g[k][:, t]                                                                           # noqa: E731
    fav, nf = np.where(cf, 'home', 'away'), np.where(cf, 'away', 'home')
    w = lambda a, b: np.where(cf, a, b)                                                                # noqa: E731
    nan = np.nan
    junta('fav', 'vence o favorito', 'ml', fav, nan, w(x('pH'), x('pA')), w(x('o_H'), x('o_A')))
    junta('emp', 'empate', 'ml', 'draw', nan, x('pD'), x('o_D'))
    junta('nfav', 'vence o não favorito', 'ml', nf, nan, w(x('pA'), x('pH')), w(x('o_A'), x('o_H')))
    junta('casa', 'vence a casa', 'ml', 'home', nan, x('pH'), x('o_H'))
    junta('fora', 'vence o visitante', 'ml', 'away', nan, x('pA'), x('o_A'))
    ph = x('p_ah')
    junta('ah_fav', 'favorito no handicap principal', 'ah', fav, x('L_ah'), w(ph, 1 - ph), w(x('oa_ah'), x('ob_ah')))
    junta('ah_nfav', 'não favorito no handicap principal', 'ah', nf, x('L_ah'), w(1 - ph, ph), w(x('ob_ah'), x('oa_ah')))
    junta('ah_casa', 'casa no handicap principal', 'ah', 'home', x('L_ah'), ph, x('oa_ah'))
    junta('ah_fora', 'visitante no handicap principal', 'ah', 'away', x('L_ah'), 1 - ph, x('ob_ah'))
    junta('mais', 'Mais golos, linha principal', 'tot', 'over', x('L_tot'), x('p_tot'), x('oa_tot'))
    junta('menos', 'Menos golos, linha principal', 'tot', 'under', x('L_tot'), 1 - x('p_tot'), x('ob_tot'))
    for L in (1.5, 2.5, 3.5):
        junta('o%g' % L, 'Mais de %g' % L, 'tot', 'over', L, x('pf_tot_%g' % L), x('oa_tot_%g' % L))
        junta('u%g' % L, 'Menos de %g' % L, 'tot', 'under', L, 1 - x('pf_tot_%g' % L), x('ob_tot_%g' % L))
    for e, nm in (('home', 'casa'), ('away', 'visitante')):
        k = 'tt_' + e
        junta('g%s_mais' % nm[:4], 'golos da equipa %s: Mais, linha principal' % ('da casa' if e == 'home' else 'visitante'), k, 'over', x('L_' + k), x('p_' + k), x('oa_' + k))
        junta('g%s_menos' % nm[:4], 'golos da equipa %s: Menos, linha principal' % ('da casa' if e == 'home' else 'visitante'), k, 'under', x('L_' + k), 1 - x('p_' + k), x('ob_' + k))
    ff, fn = np.where(cf, 'tt_home', 'tt_away'), np.where(cf, 'tt_away', 'tt_home')
    for nm, fa, (a, b), tx in (('gfav', ff, ('tt_home', 'tt_away'), 'favorito'), ('gnfav', fn, ('tt_away', 'tt_home'), 'não favorito')):
        L, p = w(x('L_' + a), x('L_' + b)), w(x('p_' + a), x('p_' + b))
        junta(nm + '_mais', 'golos do %s: Mais, linha principal' % tx, fa, 'over', L, p, w(x('oa_' + a), x('oa_' + b)))
        junta(nm + '_menos', 'golos do %s: Menos, linha principal' % tx, fa, 'under', L, 1 - p, w(x('ob_' + a), x('ob_' + b)))
    return A


if __name__ == '__main__':
    B = Base(sys.argv[1])
    for r in ('T6', 'T2', 'T0'):
        M = mesa(B, r)
        A = apostas(B, M)
        print(r, 'jogos', len(M['j']), 'com resultado', np.isfinite(M['hg']).sum(), 'variáveis', len(M['V']), 'apostas', len(A))
        for k, a in A.items():
            m = np.isfinite(a['e'])
            u = np.isfinite(a['p0']) & np.isfinite(a['p'])
            print('  %-12s n %5d odd %.2f acerto-previsto %+.2f pp (z %+.1f) ROI %+.1f%% | razão var %.3f | mov. até ao início %+.2f pp (dp %.2f) n %d' % (
                k, m.sum(), np.median(a['odd'][m]), 100 * a['e'][m].mean(), a['e'][m].sum() / np.sqrt(a['v'][m].sum()), 100 * a['lucro'][m].mean(),
                (a['e'][m] ** 2).sum() / a['v'][m].sum(), 100 * np.mean(a['p0'][u] - a['p'][u]) if u.any() else np.nan, 100 * np.std(a['p0'][u] - a['p'][u]) if u.any() else np.nan, u.sum()))
