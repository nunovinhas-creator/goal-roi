"""Golos efectivos e forma recente. Só biblioteca padrão; cada função recebe apenas jogos anteriores ao corte.

A forma mede o desvio face ao esperado pela força da época, encolhido para o neutro: log((K + produzido) / (K + esperado)).
Uma equipa que rende o habitual tem forma 0, por isso os últimos 5 e 10 jogos não contam a época outra vez.
"""
import math

from . import model


def conversao(jogos, indicador='enquadrados'):
    """Golos por unidade do indicador, com os pesos dos jogos; só nos jogos em que o indicador existe."""
    g = u = 0.0
    for j, w in jogos:
        if j[indicador] is not None:
            g += w * sum(j['golos'])
            u += w * sum(j[indicador])
    return g / u if u > 0 else None


def efectivos(j, w, conv, indicador='enquadrados'):
    """(casa, fora) em golos efectivos. Sem o indicador, valem os golos."""
    v = j[indicador]
    if not w or v is None or conv is None:
        return float(j['golos'][0]), float(j['golos'][1])
    return tuple((1 - w) * g + w * conv * x for g, x in zip(j['golos'], v))


def forma(linhas, n, k):
    """linhas = [(produzido, esperado)] por ordem de data -> log((K + Σprod) / (K + Σesp)) nos últimos n."""
    ult = linhas[-n:]
    return math.log((k + sum(p for p, _ in ult)) / (k + sum(e for _, e in ult))) if ult else 0.0


def lambdas(jogo, epoca, anterior, partida, par, versao='F', indicador='enquadrados'):
    """Golos esperados de um jogo. `epoca` e `anterior` = jogos da mesma divisão nesta época e na passada; só contam os que são até ao corte.

    `partida` = {equipa: (ataque, defesa)} das equipas novas na divisão. É a conta de backtest.prever para um jogo só, sem numpy."""
    J = [j for j in epoca if j['data'] <= jogo['corte']]
    T = [(j, par['delta']) for j in anterior] + [(j, 1.0) for j in J]
    conv = conversao(T)

    def g(j):
        if indicador == 'xg' and j['xg'] is not None:
            return efectivos(j, par['w'], 1.0, 'xg')
        return efectivos(j, par['w'], conv)
    equipas = {q for j, _ in T for q in (j['casa'], j['fora'])} | {jogo['casa'], jogo['fora']}
    f = model.ajustar([(j['casa'], j['fora'], *g(j), w) for j, w in T], {q: partida.get(q, (0.0, 0.0)) for q in equipas}, par['kappa'])
    m, h, a, d = f['m'], f['h'], f['a'], f['d']
    zero = versao in 'BC'

    def esperado(j):
        return (math.exp(m + h), math.exp(m)) if zero else (math.exp(m + h + a[j['casa']] - d[j['fora']]), math.exp(m + a[j['fora']] - d[j['casa']]))

    def linhas(q, sofre, local=None):
        out = []
        for j in J:
            if q in (j['casa'], j['fora']) and (local is None or j[local] == q):
                s = (0 if j['casa'] == q else 1) ^ sofre
                out.append((g(j)[s], esperado(j)[s]))
        return out
    c, v = jogo['casa'], jogo['fora']
    z = [m + h, m] if zero else [m + h + a[c] - d[v], m + a[v] - d[c]]
    if versao != 'A':
        p = par[versao]
        z[0] += p['beta'] * (forma(linhas(c, 0), p['n'], p['k']) + forma(linhas(v, 1), p['n'], p['k']))
        z[1] += p['beta'] * (forma(linhas(v, 0), p['n'], p['k']) + forma(linhas(c, 1), p['n'], p['k']))
    if versao == 'F':
        z[0] += p['beta_v'] * (forma(linhas(c, 0, 'casa'), 10, p['k_v']) + forma(linhas(v, 1, 'fora'), 10, p['k_v']))
        z[1] += p['beta_v'] * (forma(linhas(v, 0, 'fora'), 10, p['k_v']) + forma(linhas(c, 1, 'casa'), 10, p['k_v']))
    return math.exp(z[0]), math.exp(z[1])


def descritivas(jogos, equipa):
    """Estatísticas simples de uma equipa (mostram-se, não entram no modelo). Taxas sobre os jogos em que o valor existe."""
    L = [(j['golos'] if j['casa'] == equipa else j['golos'][::-1], j['casa'] == equipa,
          j['enquadrados'] and (j['enquadrados'] if j['casa'] == equipa else j['enquadrados'][::-1]))
         for j in jogos if equipa in (j['casa'], j['fora'])]

    def bloco(sel):
        n = len(sel)
        if not n:
            return {'jogos': 0}
        m = lambda f: sum(f(g) for g, _, _ in sel) / n
        e = [x for _, _, x in sel if x]
        return {'jogos': n, 'vitorias': m(lambda g: g[0] > g[1]), 'empates': m(lambda g: g[0] == g[1]), 'derrotas': m(lambda g: g[0] < g[1]),
                'pontos': m(lambda g: 3 * (g[0] > g[1]) + (g[0] == g[1])), 'marcados': m(lambda g: g[0]), 'sofridos': m(lambda g: g[1]),
                'over15': m(lambda g: sum(g) > 1), 'over25': m(lambda g: sum(g) > 2), 'over35': m(lambda g: sum(g) > 3),
                'btts': m(lambda g: min(g) > 0), 'sem_sofrer': m(lambda g: g[1] == 0),
                'enquadrados': sum(x[0] for x in e) / len(e) if e else None, 'enquadrados_sofridos': sum(x[1] for x in e) / len(e) if e else None}
    return {'epoca': bloco(L), 'ultimos10': bloco(L[-10:]), 'ultimos5': bloco(L[-5:]), 'casa': bloco([x for x in L if x[1]]), 'fora': bloco([x for x in L if not x[1]])}
