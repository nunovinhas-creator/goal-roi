"""Condições simples («átomos») a partir das variáveis de uma mesa. Os limiares saem só dos jogos de treino e são arredondados."""
import numpy as np


def redondo(x):
    """Arredonda a dois algarismos significativos."""
    if x == 0 or not np.isfinite(x):
        return x
    k = 1 - int(np.floor(np.log10(abs(x))))
    return round(float(x), k)


def f(x):
    return ('%g' % x).replace('.', ',')


def gerar(M, treino, cfg):
    """-> (X bool [jogos, condições], lista de {nome, var, op, lim, texto, grupo, janela})."""
    X, L = [], []
    nt = treino.sum()

    def poe(m, var, op, lim, texto):
        m = np.asarray(m, bool)
        s = m[treino].mean() if nt else 0
        if not cfg['suporte_min'] <= s <= cfg['suporte_max']:
            return
        if any(l['var'] == var and np.array_equal(m, X[i]) for i, l in enumerate(L)):
            return
        d = M['D'][var]
        X.append(m)
        L.append(dict(nome='%s%s%s' % (var, op, '' if lim is None else f(lim) if not isinstance(lim, tuple) else '%s..%s' % tuple(map(f, lim))),
                      var=var, op=op, lim=lim, texto=texto, grupo=d['grupo'], janela=d['janela']))
    with np.errstate(invalid='ignore'):
        for var, x in M['V'].items():
            d = M['D'][var]
            g, tx = d['grupo'], d['texto']
            t = x[treino & np.isfinite(x)]
            if len(t) < 100:
                continue
            u = np.unique(t)
            if g == 'marca':
                poe(x == 1, var, '=', 1, tx)
                poe(x == 0, var, '=', 0, 'não: ' + tx)
            elif g == 'marca3':
                for v in (1, 0, -1):
                    if v or var == 'ordem':
                        poe(x == v, var, '=', v, '%s = %d' % (tx, v))
            elif g in ('mov', 'odd') or (g == 'relacao' and (t < 0).any() and len(u) > 12) or var.startswith(('ult', 'pico', 'acel')):
                a = np.abs(t[t != 0])
                if len(a) < 50:
                    continue
                for q in cfg['quantis_movimento']:
                    c = redondo(np.quantile(a, q))
                    if c > 0:
                        poe(x >= c, var, '>=', c, '%s: +%s ou mais' % (tx, f(c)))
                        poe(x <= -c, var, '<=', -c, '%s: %s ou menos' % (tx, f(-c)))
                if g == 'mov' and d['janela']:
                    c = redondo(np.quantile(np.abs(t), cfg['quantil_parado']))
                    if c > 0:
                        poe(np.abs(x) <= c, var, 'parado', c, '%s: parado (até %s)' % (tx, f(c)))
            elif len(u) <= 12:
                for v in u:
                    poe(x >= v, var, '>=', v, '%s: %s ou mais' % (tx, f(v)))
                    poe(x <= v, var, '<=', v, '%s: %s ou menos' % (tx, f(v)))
            else:
                q = [redondo(v) for v in np.quantile(t, [.1, .25, .5, .75, .9])]
                poe(x <= q[0], var, '<=', q[0], '%s: até %s' % (tx, f(q[0])))
                poe(x <= q[1], var, '<=', q[1], '%s: até %s' % (tx, f(q[1])))
                poe((x > q[1]) & (x <= q[2]), var, 'entre', (q[1], q[2]), '%s: %s a %s' % (tx, f(q[1]), f(q[2])))
                poe((x > q[2]) & (x <= q[3]), var, 'entre', (q[2], q[3]), '%s: %s a %s' % (tx, f(q[2]), f(q[3])))
                poe(x > q[3], var, '>', q[3], '%s: acima de %s' % (tx, f(q[3])))
                poe(x > q[4], var, '>', q[4], '%s: acima de %s' % (tx, f(q[4])))
    return np.array(X).T, L


def aplicar(M, a, factor=1.):
    """Uma condição noutra mesa, com o limiar multiplicado por `factor` (sensibilidade)."""
    x = M['V'][a['var']]
    op, c = a['op'], a['lim']
    with np.errstate(invalid='ignore'):
        if op == '=':
            return x == c
        if op == 'entre':
            m = (c[0] + c[1]) / 2
            h = (c[1] - c[0]) / 2 * factor
            return (x > m - h) & (x <= m + h)
        c = c * factor
        return {'>=': x >= c, '<=': x <= c, '>': x > c, 'parado': np.abs(x) <= c}[op]
