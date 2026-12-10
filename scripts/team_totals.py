"""Teste "Golos por equipa" (10/12/2026): o que acontece nos jogos em que cai um total de golos de uma equipa.

Perguntas do Nuno:
  * Casa Over 1,5/2,5/3,5 ou Fora Over 1,5/2,5 caem -> o jogo dá Over 2,5? O favorito vence?
  * Casa/Fora Under 0,5/1,5 caem -> o jogo dá Under 2,5? A equipa marcada para o Under perde?

Aqui só se exporta uma linha curta por jogo (quedas destes mercados, favorito, resultado); a página agrega com o
limiar escolhido. Queda = 1 - odd de fecho / odd do início da janela de 24 h (a mesma das regras R1-RC).
No ao vivo usa-se o campo 'drop' da ficha, que só existe se a janela foi acompanhada desde o início.
"""

MARKETS = (
    ('home', 1.5, 'over'), ('home', 2.5, 'over'), ('home', 3.5, 'over'),
    ('away', 1.5, 'over'), ('away', 2.5, 'over'),
    ('home', 0.5, 'under'), ('home', 1.5, 'under'),
    ('away', 0.5, 'under'), ('away', 1.5, 'under'),
)
MIN_DROP = 3.0   # abaixo disto o jogo só entra se tiver resultado (para a base de comparação)


def code(team, line, side):
    """('home', 1.5, 'over') -> 'CO1.5'  (C/F = casa/fora, O/U = over/under)."""
    return ('C' if team == 'home' else 'F') + ('O' if side == 'over' else 'U') + ('%g' % line)


def _drop(m):
    if not isinstance(m, dict):
        return None
    if 'drop' in m:                     # ficha do ao vivo: None quando a janela não foi acompanhada inteira
        d = m.get('drop')
        return round(float(d), 2) if isinstance(d, (int, float)) else None
    o, c = m.get('o'), m.get('c')
    if not isinstance(o, (int, float)) or not isinstance(c, (int, float)) or o <= 1 or c <= 1:
        return None
    return round(max(0.0, (1 - c / o) * 100), 2)


def favourite(mk):
    """Favorito pela odd de fecho do 1X2 da Pinnacle: ('home'|'away', odd) ou (None, None) se faltar ou empatar."""
    h = (mk.get('ml|home') or {}).get('c')
    a = (mk.get('ml|away') or {}).get('c')
    if not isinstance(h, (int, float)) or not isinstance(a, (int, float)) or h == a:
        return None, None
    return ('home', h) if h < a else ('away', a)


def row(g, src):
    mk = g.get('mk') or {}
    if g.get('status') != 'ok' or not mk:
        return None
    drops = {}
    for team, line, side in MARKETS:
        d = _drop(mk.get('tt|%s|%g|%s' % (team, line, side)))
        if d is not None and d > 0:
            drops[code(team, line, side)] = d
    ft = g.get('ft')
    ft = [int(ft[0]), int(ft[1])] if isinstance(ft, (list, tuple)) and len(ft) == 2 else None
    if not ft and max(drops.values(), default=0) < MIN_DROP:
        return None
    fav, fodd = favourite(mk)
    return {'id': g.get('fixtureId'), 'src': src, 'k': g.get('kickoff'), 'h': g.get('home'), 'a': g.get('away'),
            'lg': g.get('league'), 'fav': fav, 'fo': fodd, 'ft': ft,
            'd': {k: v for k, v in drops.items() if v >= 1}}


def public(games, src):
    """Lista de linhas para a página (jogos com resultado + jogos por liquidar com queda >= 3 %)."""
    rows = [r for r in (row(g, src) for g in games) if r]
    rows.sort(key=lambda r: r.get('k') or '', reverse=True)
    return {'min_drop': MIN_DROP, 'markets': [code(*m) for m in MARKETS], 'rows': rows}


def summary(rows, threshold):
    """Agregação igual à da página (usada nos testes e para leituras rápidas)."""
    out = {}
    base = [r for r in rows if r.get('ft')]
    for m in [code(*x) for x in MARKETS]:
        sel = [r for r in base if (r.get('d') or {}).get(m, 0) >= threshold]
        team = 'home' if m[0] == 'C' else 'away'
        n = len(sel)
        tot = [r['ft'][0] + r['ft'][1] for r in sel]
        if m[1] == 'O':
            fav = [r for r in sel if r.get('fav')]
            fw = [_wins(r, r['fav']) for r in fav]
            out[m] = {'n': n, 'over25': sum(t >= 3 for t in tot), 'fav_n': len(fav), 'fav_win': sum(fw),
                      'both': sum(1 for r, w in zip(fav, fw) if w and sum(r['ft']) >= 3),
                      'team_win': sum(_wins(r, team) for r in sel)}
        else:
            lose = [_wins(r, 'away' if team == 'home' else 'home') for r in sel]
            out[m] = {'n': n, 'under25': sum(t <= 2 for t in tot), 'team_lose': sum(lose),
                      'both': sum(1 for t, l in zip(tot, lose) if l and t <= 2)}
    return out


def _wins(r, side):
    h, a = r['ft']
    return h > a if side == 'home' else a > h
