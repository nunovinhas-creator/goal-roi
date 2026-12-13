"""Cérebro dos drops — procura padrões de ACERTO nos movimentos de odds da Pinnacle, com confirmação prospetiva.

Foco (o Nuno aposta em múltiplas): acerto do resultado num mercado, mesmo que o sinal venha de outro mercado. Um acerto
só conta se for MAIOR do que a probabilidade que a Pinnacle já dava à aposta no momento (sem margem, pelo método de
potência, que respeita o enviesamento favorito/azarão): vantagem = acerto − implícito; z = Σ(acerto − p)/√Σp(1−p).

Momentos de decisão: 6 h e 2 h antes do início; só se usa o que se sabia nesse momento.
  Variáveis: variação da probabilidade (pp) nas linhas FIXAS Over 1,5/2,5/3,5 e nas linhas principais (handicap,
  1X2, golos por equipa) desde a abertura e, às 2 h, entre 6 h e 2 h; tipo de movimento nos golos (só preço, só linha,
  linha e preço); mudança das linhas principais; níveis (favorito, Over 2,5, margem); "ecos" — um mercado mexe
  sozinho cedo (abertura → 6 h, >= 1 pp) e outro acompanha depois (6 h → 2 h, >= 0,7 pp, quieto antes), no mesmo
  sentido (só às 2 h; entram como condição isolada, não em pares).
  Apostas (15): Over/Under 1,5/2,5/3,5, 1/X/2, handicap principal, golos por equipa, ao preço do momento.

Disciplina (revista a 09/12/2026 depois de duas auditorias externas):
  1. Só ligas com resultados fiáveis: >= 70 % dos jogos fechados com resultado (mínimo 5 jogos). Aprende e aposta só aí.
  2. Descoberta com todos os jogos já terminados; as melhores hipóteses (z >= 2, n >= 25) são REGISTADAS com data e
     limiares congelados — no máximo 10 por dia.
  3. Confirmação prospetiva: cada registada só é avaliada com jogos que começaram DEPOIS do registo, uma única vez,
     quando junta 80 jogos com resultado. Holm a 5 % sobre TODAS as registadas (as por avaliar contam com p = 1). Nunca se reutilizam
     jogos de confirmação na mesma hipótese. Expira ao fim de 45 dias sem chegar aos 40.
  4. Confirmadas geram apostas ao vivo (Telegram); ao fim de 30 apostas sem acerto acima do implícito, despromovidas.
Modo ACERTO (09/12/2026, pedido do Nuno — o modo principal): procura, com registo próprio, os padrões de movimento
das odds depois dos quais uma aposta, em QUALQUER mercado (as 15), ACERTA MAIS do que a média dessa aposta, sem exigir
que bata a probabilidade da Pinnacle. "Se as odds mexem assim, normalmente acontece aquilo." Ordenados por quanto o
padrão sobe o acerto no pior caso razoável (limite inferior de Wilson − média). O modo vantagem está desligado. Variáveis: as mesmas + quedas de preço em qualquer linha Under/Over desde a abertura (só no modo acerto).
  Descoberta: n >= 30 e limite inferior de Wilson (95 %) do acerto acima do acerto médio dessa aposta; registo de no
  máximo 10 por dia. Confirmação com os 60 jogos seguintes: teste binomial contra o acerto médio do registo, Holm a 5 %
  sobre todos os registos do modo acerto. Confirmados geram avisos Telegram; os em teste só aparecem na página.
  Acertar mais não é ganhar dinheiro: a odd destes jogos é, em regra, mais baixa.
Mais hipóteses (10/12/2026, pedido do Nuno — o resto fica igual): no modo acerto entram também
  - condições: queda de PREÇO de cada linha de golos por equipa (Casa Over 1,5/2,5/3,5, Fora Over 1,5/2,5,
    Casa/Fora Under 0,5/1,5) >= 3, 5 ou 8 % desde a abertura, sozinhas e aos pares com as outras;
  - apostas: 1X, X2, 12, favorito vence, favorito não perde, casa marca, fora marca, ambas marcam sim/não.
    Dupla hipótese e ambas marcam não têm odd própria: usa-se a odd justa (1X2 / golos por equipa sem margem).
Nada disto garante lucro.
"""
import datetime as dt
import math

import markets as mkt
import pinnacle_drops as pd

DECISIONS = {'6h': {'at': 'p6', 'window_min': (360, 395), 'cov': 6},     # janela logo ANTES da marca: o preço p6/p2
             '2h': {'at': 'p2', 'window_min': (120, 155), 'cov': 2}}     # é então o preço atual
FIXED_TOT = ('1.5', '2.5', '3.5')
BETS = ('o15_over', 'o15_under', 'o25_over', 'o25_under', 'o35_over', 'o35_under', 'ml_home', 'ml_draw', 'ml_away', 'ah_home', 'ah_away',
        'tth_over', 'tth_under', 'tta_over', 'tta_under')
# Apostas extra só do modo acerto (10/12). O modo vantagem continua só com BETS.
EXTRA_BETS = ('dc_1x', 'dc_x2', 'dc_12', 'fav_win', 'fav_nolose', 'sc_home', 'sc_away', 'btts_yes', 'btts_no')
# Quedas por linha nos golos por equipa (10/12): (nome, chave); condição "cai >= x %" para cada x de TT_DROPS.
TT_LINES = (('CO1.5', 'tt|home|1.5|over'), ('CO2.5', 'tt|home|2.5|over'), ('CO3.5', 'tt|home|3.5|over'),
            ('FO1.5', 'tt|away|1.5|over'), ('FO2.5', 'tt|away|2.5|over'),
            ('CU0.5', 'tt|home|0.5|under'), ('CU1.5', 'tt|home|1.5|under'),
            ('FU0.5', 'tt|away|0.5|under'), ('FU1.5', 'tt|away|1.5|under'))
TT_DROPS = (3.0, 5.0, 8.0)
TT_NAMES = {'CO': 'Casa Over', 'FO': 'Fora Over', 'CU': 'Casa Under', 'FU': 'Fora Under'}
SHIFT_FEATURES = ('tot', 'ah', 'ml_home', 'ml_away', 'ml_draw', 'tth', 'tta')
MIN_GAMES = 60                  # jogos com resultado por momento de decisão antes de começar
N_DISC = 25                     # n mínimo na descoberta
Z_REG = 2.0                     # z mínimo na descoberta para registar
MAX_NEW_PER_DAY = 10            # registos novos por dia (limita a família de testes)
N_CONF = 80                     # jogos de confirmação (todos posteriores ao registo)
EXPIRE_DAYS = 45
ALPHA = 0.05
TOP_K = 25                      # mostradas na página
COVER_MIN, COVER_N = 0.7, 5     # cobertura de resultados por liga
# "Eco": um mercado mexe sozinho cedo (abertura → 6 h) e outro mercado acompanha mais tarde (6 h → 2 h), no mesmo
# sentido, sem ter mexido antes. Só na decisão das 2 h.
ECO_FAMILIES = ('tth', 'tta', 'tot', 'ah', 'ml_home', 'ml_away')
ECO_EARLY, ECO_LATE, ECO_QUIET = 1.0, 0.7, 0.5   # pp
# Ecos agregados por tema (há poucos ecos de cada par; juntos chegam mais depressa a amostra útil):
ECO_GROUPS = {'casa': {'ml_home': 1, 'ah': 1, 'tth': 1, 'ml_away': -1},     # força da casa
              'golos': {'tot': 1, 'tth': 1, 'tta': 1}}                      # mais golos
FWD_MIN, FWD_DEMOTE = 30, 0.0
# modo acerto
HIT_BETS = BETS + EXTRA_BETS   # todos os mercados (09/12: "se as odds mexem, normalmente acontece aquilo"; extra a 10/12)
# Modo vantagem (acerto acima da probabilidade da Pinnacle): desligado a 09/12 por decisão do Nuno — não regista
# hipóteses novas nem gera apostas; o que já estava registado continua só a ser medido.
EDGE_ACTIVE = False
HIT_N_DISC = 30
HIT_N_CONF = 60
HIT_ALERT_TARGET_ODDS = 1.85     # 13/12/2026: odd mínima a pedir na casa, realçada no alerta
HIT_ALERT_MIN_ODDS = 1.70        # 13/12/2026: alertas Telegram do modo acerto só com odd >= 1,70 (a escolha fica registada)
HIT_MAX_NEW_PER_DAY = 10
# Exceções por dia (decisão do Nuno): a 09/12 os 10 registos foram gastos nos Overs antes de o modo passar a todos os
# mercados; nesse dia o limite sobe para que os outros mercados entrem logo.
HIT_MAX_NEW_BY_DAY = {'2026-12-09': 30}
HIT_ONLY = ('qu', 'qo', 'qu_alta', 'qu_baixa')          # quedas de preço: só entram no modo acerto
HIT_DROP = {'qu': 5.0, 'qo': 3.0, 'qu_alta': 5.0, 'qu_baixa': 5.0}   # "cai" = queda >= isto (%) desde a abertura
HIT_QUIET = 1.0                                        # "não cai" = queda < 1 %
LABEL = {'o15': 'Over 1,5', 'o25': 'Over 2,5', 'o35': 'Over 3,5', 'tot': 'Over principal', 'ah': 'handicap casa', 'ml_home': '1 (casa)', 'ml_away': '2 (fora)',
         'ml_draw': 'X (empate)', 'tth': 'Over golos casa', 'tta': 'Over golos fora'}
BET_LABEL = {'o15_over': 'Over 1,5', 'o15_under': 'Under 1,5', 'o25_over': 'Over 2,5', 'o25_under': 'Under 2,5',
             'o35_over': 'Over 3,5', 'o35_under': 'Under 3,5', 'tot_over': 'Over {L}', 'tot_under': 'Under {L}', 'ml_home': '1 (casa)', 'ml_draw': 'X (empate)',
             'ml_away': '2 (fora)', 'ah_home': 'Handicap casa {L}', 'ah_away': 'Handicap fora {L}',
             'tth_over': 'Casa Over {L} golos', 'tth_under': 'Casa Under {L} golos',
             'tta_over': 'Fora Over {L} golos', 'tta_under': 'Fora Under {L} golos',
             'dc_1x': '1X (casa não perde)', 'dc_x2': 'X2 (fora não perde)', 'dc_12': '12 (sem empate)',
             'fav_win': 'Favorito vence', 'fav_nolose': 'Favorito não perde', 'sc_home': 'Casa marca', 'sc_away': 'Fora marca',
             'btts_yes': 'Ambas marcam', 'btts_no': 'Ambas não marcam'}


# ---------------------------------------------------------------------------------------------- fichas

def card_of(game):
    """Ficha {chave: {'o','p6','p2','c'}} de um jogo ao vivo (mk) ou do histórico (só totais)."""
    if game.get('mk'):
        return game['mk']
    card = {}
    for x in game.get('lines') or []:
        if x.get('p2') is None or x.get('p6') is None:
            continue
        card['tot|%s|%s' % (mkt.num(x['line']), x['side'])] = {'o': x['open'], 'p6': x['p6'], 'p2': x['p2'], 'c': x['close']}
    return card


def coverage(game):
    return game.get('coverage_h') if game.get('source') == 'pinnapi' else 48.0


VIRTUAL = ('dc|', 'btts|')     # seleções sem odd própria: odd justa


def price(card, key, when):
    if key.startswith(VIRTUAL):
        p = fair(card, key, when)
        return round(1 / p, 4) if p else None
    v = (card.get(key) or {}).get(when)
    return v if v and v > 1 else None


def devig_power(odds):
    """Método de potência: p_i = (1/o_i)^k com k tal que Σ p_i = 1 (k > 1 quando há margem). Dá mais margem aos
    azarões do que a normalização simples, como mostra o enviesamento favorito/azarão."""
    r = [1 / o for o in odds]
    if sum(r) <= 1:
        return [x / sum(r) for x in r]
    lo, hi = 1.0, 10.0
    for _ in range(60):
        k = (lo + hi) / 2
        if sum(x ** k for x in r) > 1:
            lo = k
        else:
            hi = k
    k = (lo + hi) / 2
    return [x ** k for x in r]


def fair(card, key, when):
    """Probabilidade sem margem da seleção no instante `when` (par contrário; 1X2 nos três), método de potência."""
    if key.startswith('dc|'):
        ph, pdr, pa = (fair(card, 'ml|' + s, when) for s in ('home', 'draw', 'away'))
        if None in (ph, pdr, pa):
            return None
        return {'dc|1x': ph + pdr, 'dc|x2': pa + pdr, 'dc|12': ph + pa}.get(key)
    if key.startswith('btts|'):
        h, a = fair(card, 'tt|home|0.5|over', when), fair(card, 'tt|away|0.5|over', when)
        if h is None or a is None:
            return None
        return h * a if key == 'btts|yes' else 1 - h * a        # aproximação: golos das duas equipas independentes
    p = price(card, key, when)
    if not p:
        return None
    if key.startswith('ml|'):
        sides = ('home', 'draw', 'away')
        ps = [price(card, 'ml|' + s, when) for s in sides]
        if not all(ps):
            return None
        return devig_power(ps)[sides.index(key.split('|')[1])]
    q = price(card, mkt.opposite(key), when)
    return devig_power([p, q])[0] if q else None


def main_line(card, prefix, sides, when):
    best, gap = None, 9e9
    lines = {}
    for k in card:
        if k.startswith(prefix + '|'):
            L, side = k[len(prefix) + 1:].rsplit('|', 1)
            v = price(card, k, when)
            if v:
                lines.setdefault(L, {})[side] = v
    for L, d in lines.items():
        if all(s in d for s in sides) and abs(d[sides[0]] - d[sides[1]]) < gap:
            best, gap = L, abs(d[sides[0]] - d[sides[1]])
    return best


FAMILIES = {'tot': ('tot', ('over', 'under')), 'ah': ('ah', ('home', 'away')),
            'tth': ('tt|home', ('over', 'under')), 'tta': ('tt|away', ('over', 'under'))}


def bet_keys(card, when):
    """Aposta -> chave concreta (linha principal no momento de decisão)."""
    out = {}
    for fam, (prefix, sides) in FAMILIES.items():
        L = main_line(card, prefix, sides, when)
        if L is not None:
            for s in sides:
                out['%s_%s' % (fam, s)] = '%s|%s|%s' % (prefix, L, s)
    for s in ('home', 'draw', 'away'):
        if price(card, 'ml|' + s, when):
            out['ml_' + s] = 'ml|' + s
    for L in FIXED_TOT:
        for side in ('over', 'under'):
            k = 'tot|%s|%s' % (L, side)
            if price(card, k, when) and price(card, mkt.opposite(k), when):
                out['o%s_%s' % (L.replace('.', ''), side)] = k
    out.update(extra_keys(card, when))
    return out


def extra_keys(card, when):
    """Apostas extra do modo acerto (só as que têm probabilidade calculável no momento)."""
    out = {}
    for s in ('1x', 'x2', '12'):
        if fair(card, 'dc|' + s, when) is not None:
            out['dc_' + s] = 'dc|' + s
    ph, pa = price(card, 'ml|home', when), price(card, 'ml|away', when)
    if ph and pa and ph != pa and fair(card, 'ml|home', when) is not None:
        fav = 'home' if ph < pa else 'away'
        out['fav_win'] = 'ml|' + fav
        out['fav_nolose'] = 'dc|1x' if fav == 'home' else 'dc|x2'
    for team in ('home', 'away'):
        k = 'tt|%s|0.5|over' % team
        if fair(card, k, when) is not None:
            out['sc_' + team] = k
    if 'sc_home' in out and 'sc_away' in out:
        out['btts_yes'], out['btts_no'] = 'btts|yes', 'btts|no'
    return out


def features(card, cov, decision):
    """Variáveis conhecidas no momento de decisão (None quando a janela não foi acompanhada)."""
    at = DECISIONS[decision]['at']
    keys = bet_keys(card, at)
    rep = {'tot': keys.get('tot_over'), 'ah': keys.get('ah_home'), 'tth': keys.get('tth_over'),
           'tta': keys.get('tta_over'), 'ml_home': 'ml|home', 'ml_away': 'ml|away', 'ml_draw': 'ml|draw'}
    windows = [('o', 'desde a abertura', 20)]
    if decision == '2h':
        windows.append(('p6', 'entre 6 h e 2 h', 6))
    f = {}
    for name, key in rep.items():
        for start, _, need in windows:
            fid = '%s@%s' % (name, start)
            a, b = (fair(card, key, start), fair(card, key, at)) if key and cov >= need else (None, None)
            f[fid] = round((b - a) * 100, 3) if a is not None and b is not None else None
    fh, fa = fair(card, 'ml|home', at), fair(card, 'ml|away', at)
    f['fav'] = round(max(fh, fa) * 100, 2) if fh and fa else None
    m_over = keys.get('tot_over')
    po, pu = (price(card, m_over, at), price(card, mkt.opposite(m_over), at)) if m_over else (None, None)
    f['margem'] = round((1 / po + 1 / pu - 1) * 100, 2) if po and pu else None     # ligas pequenas têm margens maiores
    f['over'] = round(fair(card, keys['tot_over'], at) * 100, 2) if keys.get('tot_over') and fair(card, keys['tot_over'], at) else None
    for fam in ('tot', 'ah'):
        prefix, sides = FAMILIES[fam]
        L0, L1 = main_line(card, prefix, sides, 'o'), main_line(card, prefix, sides, at)
        f['linha_%s' % fam] = (float(L1) - float(L0)) if cov >= 20 and L0 is not None and L1 is not None else None
    # linhas fixas: o mesmo contrato ao longo do tempo
    for L in FIXED_TOT:
        k = 'tot|%s|over' % L
        for start, _, need in windows:
            a_, b_ = (fair(card, k, start), fair(card, k, at)) if cov >= need else (None, None)
            f['o%s@%s' % (L.replace('.', ''), start)] = round((b_ - a_) * 100, 3) if a_ is not None and b_ is not None else None
    # tipo de movimento nos golos desde a abertura: 0 nada, 1 só preço, 2 só linha, 3 linha e preço
    lt, sh = f.get('linha_tot'), f.get('tot@o')
    if lt is not None and sh is not None:
        f['tipo_tot'] = (2 if lt != 0 else 0) + (1 if abs(sh) >= 1.0 else 0)
    else:
        f['tipo_tot'] = None
    if decision == '2h':
        for x in ECO_FAMILIES:
            for y in ECO_FAMILIES:
                if x == y or {x, y} == {'ml_home', 'ml_away'}:
                    continue
                xe, ye, yl = f.get('%s@o' % x), f.get('%s@o' % y), f.get('%s@p6' % y)
                xl = f.get('%s@p6' % x)
                if None in (xe, ye, yl):
                    f['eco:%s>%s' % (x, y)] = None
                    continue
                if (xe - (xl or 0)) >= ECO_EARLY and abs(ye - yl) < ECO_QUIET and yl >= ECO_LATE:
                    v = 1
                elif (xe - (xl or 0)) <= -ECO_EARLY and abs(ye - yl) < ECO_QUIET and yl <= -ECO_LATE:
                    v = -1
                else:
                    v = 0
                f['eco:%s>%s' % (x, y)] = v
        for gname, members in ECO_GROUPS.items():
            early, late, quiet = {}, {}, {}
            for fam, sign in members.items():
                e_, l_ = f.get('%s@o' % fam), f.get('%s@p6' % fam)
                if e_ is None or l_ is None:
                    continue
                early[fam], late[fam] = sign * (e_ - l_), sign * l_
            v = None if len(early) < 2 else 0
            for d in (1, -1):
                if any(d * early[x] >= ECO_EARLY and d * late[y] >= ECO_LATE and abs(early[y]) < ECO_QUIET
                       for x in early for y in early if x != y):
                    v = d
                    break
            f['eco_%s' % gname] = v
    o25 = fair(card, 'tot|2.5|over', at)
    f['over'] = round(o25 * 100, 2) if o25 is not None else f['over']
    f.update(raw_drops(card, at, cov))
    f.update(tt_drops(card, at, cov))
    return f, keys


def tt_drops(card, at, cov):
    """Queda de PREÇO (%) de cada linha de golos por equipa desde a abertura até ao momento de decisão
    (1 − odd agora / odd de abertura). None sem abertura acompanhada (cobertura < 20 h) ou sem a linha."""
    out = {}
    for name, key in TT_LINES:
        o, a = price(card, key, 'o'), price(card, key, at)
        out['qt:' + name] = round(max(0.0, (1 - a / o) * 100), 3) if cov >= 20 and o and a else None
    return out


def raw_drops(card, at, cov):
    """Maior queda de PREÇO (%) desde a abertura até ao momento de decisão em qualquer linha Under / Over de golos;
    Under das linhas altas (>= 3) e baixas (<= 2,25) à parte. None sem abertura acompanhada (cobertura < 20 h)."""
    out = dict.fromkeys(HIT_ONLY)
    if cov < 20:
        return out
    seen = False
    for k in card:
        if not k.startswith('tot|'):
            continue
        _, L, side = k.split('|')
        o, a = price(card, k, 'o'), price(card, k, at)
        if not o or not a:
            continue
        seen = True
        d = max(0.0, (o / a - 1) * 100)
        names = ['qu' if side == 'under' else 'qo']
        if side == 'under' and float(L) >= 3:
            names.append('qu_alta')
        if side == 'under' and float(L) <= 2.25:
            names.append('qu_baixa')
        for n in names:
            out[n] = round(max(out[n] or 0.0, d), 3)
    if seen:
        out = {k: (v if v is not None else 0.0) for k, v in out.items()}
    return out


def targets(card, keys, at, ft):
    """Por aposta: preço e probabilidade implícita (sem margem) no momento, acerto, CLV e lucro."""
    out = {}
    for bet, key in keys.items():
        p, q, pi = price(card, key, at), fair(card, key, 'c'), fair(card, key, at)
        if not p or pi is None:
            continue
        t = {'key': key, 'price': p, 'p': round(pi, 5), 'ev': round(p * q - 1, 5) if q is not None else None}
        if ft:
            u = mkt.settle(key, p, ft[0], ft[1])
            t['units'] = u
            if u != 0:
                t['hit'] = 1 if u > 0 else 0
        out[bet] = t
    return out


def dataset(games, decision):
    rows = []
    need = DECISIONS[decision]['cov']
    for g in games:
        cov = coverage(g) or 0
        if cov < need:
            continue
        card = card_of(g)
        if not card:
            continue
        f, keys = features(card, cov, decision)
        t = targets(card, keys, DECISIONS[decision]['at'], g.get('ft'))
        if t and g.get('ft'):                        # aprende só com jogos com resultado
            rows.append({'game': g.get('fixtureId'), 'kickoff': g.get('kickoff'), 'home': g.get('home'),
                         'away': g.get('away'), 'f': f, 't': t})
    rows.sort(key=lambda r: r['kickoff'] or '')
    return rows


# --------------------------------------------------------------------------------------------- hipóteses

def quantile(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    i = (len(xs) - 1) * q
    lo, hi = int(math.floor(i)), int(math.ceil(i))
    return xs[lo] + (xs[hi] - xs[lo]) * (i - lo)


def conditions(rows, skip=HIT_ONLY):
    """Condições simples com limiares tirados SÓ das linhas dadas (o conjunto de descoberta)."""
    out = []
    names = sorted({k for r in rows for k in r['f']} - set(skip))
    for name in names:
        if name.startswith('qt:'):                   # golos por equipa: só no modo acerto (skip vazio)
            if skip:
                continue
            for thr in TT_DROPS:
                c = {'id': '%s:cai%g' % (name, thr), 'f': name, 'op': '>=', 'thr': thr}
                if sum(1 for r in rows if holds(c, r['f'])) >= N_DISC:
                    out.append(c)
            continue
        xs = [r['f'][name] for r in rows if r['f'].get(name) is not None]
        if len(xs) < N_DISC:
            continue
        if name in HIT_ONLY:
            thr = HIT_DROP[name]
            out += [c for c in ({'id': name + ':cai', 'f': name, 'op': '>=', 'thr': thr},
                                {'id': name + ':quieto', 'f': name, 'op': '<', 'thr': HIT_QUIET})
                    if sum(1 for x in xs if holds(c, {name: x})) >= N_DISC]
            continue
        if name.startswith('linha_'):
            out += [{'id': name + ':sobe', 'f': name, 'op': '>', 'thr': 0.0},
                    {'id': name + ':desce', 'f': name, 'op': '<', 'thr': 0.0}]
            continue
        if name.startswith('eco'):
            out += [{'id': '%s:%s' % (name, 'sobe' if v > 0 else 'desce'), 'f': name, 'op': '==', 'thr': v, 'eco': True}
                    for v in (1, -1) if sum(1 for x in xs if x == v) >= N_DISC]
            continue
        if name == 'tipo_tot':
            out += [{'id': 'tipo_tot:%d' % v, 'f': name, 'op': '==', 'thr': v} for v in (0, 1, 2, 3)
                    if sum(1 for x in xs if x == v) >= N_DISC]
            continue
        lo, hi = (quantile(xs, 1 / 3), quantile(xs, 2 / 3)) if name in ('fav', 'over', 'margem') else (quantile(xs, 0.2), quantile(xs, 0.8))
        if hi is not None and hi > lo:
            out += [{'id': name + ':alto', 'f': name, 'op': '>=', 'thr': round(hi, 3)},
                    {'id': name + ':baixo', 'f': name, 'op': '<=', 'thr': round(lo, 3)}]
    return out


def holds(cond, f):
    v = f.get(cond['f'])
    if v is None:
        return False
    return {'>': v > cond['thr'], '<': v < cond['thr'], '>=': v >= cond['thr'], '<=': v <= cond['thr'],
            '==': v == cond['thr']}[cond['op']]


def stats(vals):
    """vals = [(acertou, prob. implícita)] -> acerto, implícito, vantagem e z binomial."""
    n = len(vals)
    if n < 2:
        return None
    hit = sum(h for h, _ in vals) / n
    imp = sum(p for _, p in vals) / n
    var = sum(p * (1 - p) for _, p in vals)
    z = sum(h - p for h, p in vals) / math.sqrt(var) if var > 0 else 0.0
    return {'n': n, 'hit': hit, 'imp': imp, 'mean': hit - imp, 't': z}


def norm_sf(t):
    return 0.5 * math.erfc(t / math.sqrt(2))


TIPO = {0: 'golos sem movimento', 1: 'golos: só o preço mexeu (mesma linha)', 2: 'golos: só a linha mudou',
        3: 'golos: linha e preço mudaram'}


ECO_LABEL = {'tth': 'golos da casa (Over)', 'tta': 'golos de fora (Over)', 'tot': 'Over principal',
             'ah': 'handicap da casa', 'ml_home': 'vitória da casa', 'ml_away': 'vitória de fora'}


HIT_COND_LABEL = {'qu': 'alguma linha Under', 'qo': 'alguma linha Over', 'qu_alta': 'um Under de linha alta (3 ou mais)',
                  'qu_baixa': 'um Under de linha baixa (até 2,25)'}


def describe_cond(c):
    if c['f'].startswith('qt:'):
        n = c['f'][3:]
        return '%s %s caiu ≥ %s %% desde a abertura' % (TT_NAMES[n[:2]], n[2:].replace('.', ','), ('%g' % c['thr']).replace('.', ','))
    if c['f'] in HIT_ONLY:
        what = HIT_COND_LABEL[c['f']]
        if c['op'] == '>=':
            return '%s caiu ≥ %s %% desde a abertura' % (what, ('%g' % c['thr']).replace('.', ','))
        quiet = {'qu': 'nenhuma linha Under', 'qo': 'nenhuma linha Over', 'qu_alta': 'nenhum Under de linha alta',
                 'qu_baixa': 'nenhum Under de linha baixa'}[c['f']]
        return '%s caiu desde a abertura (todas < %s %%)' % (quiet, ('%g' % c['thr']).replace('.', ','))
    if c['f'] in ('eco_casa', 'eco_golos'):
        what = {'eco_casa': ('a favor da casa', 'contra a casa'), 'eco_golos': ('para mais golos', 'para menos golos')}[c['f']]
        return 'eco %s: um mercado mexe sozinho até às 6 h e outro acompanha entre 6 h e 2 h' % what[0 if c['thr'] > 0 else 1]
    if c['f'].startswith('eco:'):
        x, y = c['f'][4:].split('>')
        verb = 'sobe' if c['thr'] > 0 else 'desce'
        return 'eco: %s %s sozinho até às 6 h e depois %s %s entre 6 h e 2 h' % (ECO_LABEL[x], verb, ECO_LABEL[y], verb)
    if c['f'] == 'tipo_tot':
        return TIPO[int(c['thr'])] + ' desde a abertura'
    if c['f'].startswith('linha_'):
        return 'linha principal de %s %s' % ('golos' if c['f'] == 'linha_tot' else 'handicap', 'sobe' if c['op'] == '>' else 'desce')
    if c['f'] == 'margem':
        return 'margem da Pinnacle nos golos %s %s %%' % ('≥' if c['op'] == '>=' else '≤', ('%.1f' % c['thr']).replace('.', ','))
    if c['f'] in ('fav', 'over'):
        what = 'favorito com' if c['f'] == 'fav' else 'Over 2,5 com'
        odd = ('odd %s %.2f' % ('até ≈' if c['op'] == '>=' else 'a partir de ≈', 100 / c['thr'])).replace('.', ',') if c['thr'] > 0 else ''
        return '%s %s %s %% de probabilidade (%s)' % (what, '≥' if c['op'] == '>=' else '≤', ('%.0f' % c['thr']), odd)
    name, start = c['f'].split('@')
    span = 'desde a abertura' if start == 'o' else 'entre 6 h e 2 h'
    sign = '+' if c['thr'] >= 0 else ''
    return '%s %s %s%s pp %s' % (LABEL[name], '≥' if c['op'] == '>=' else '≤', sign, ('%.1f' % c['thr']).replace('.', ','), span)


def describe(h):
    return '%s, %s → %s' % (h['decision'], ' e '.join(describe_cond(c) for c in h['conds']), BET_LABEL[h['bet']].format(L='(linha principal)').strip())


def evaluate(rows, conds, bet):
    vals = []
    for r in rows:
        t = r['t'].get(bet)
        if t is not None and 'hit' in t and all(holds(c, r['f']) for c in conds):
            vals.append((t['hit'], t['p']))
    return vals


def money(rows, conds, bet):
    sel = [r['t'][bet] for r in rows if bet in r['t'] and 'units' in r['t'][bet] and all(holds(c, r['f']) for c in conds)]
    units = [t['units'] for t in sel]
    return {'n': len(units), 'roi': round(sum(units) / len(units), 4) if units else None,
            'odds': round(sum(t['price'] for t in sel) / len(sel), 3) if sel else None}


def rnd(st):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in (st or {}).items()}


def coverage_by_league(games, now):
    """Cobertura de resultados por liga (jogos com 3 h desde o início). Só contam jogos cujo resultado foi procurado
    (score_wanted) ou obtido: o histórico só procura resultados de uma parte dos jogos (regras + amostra de controlo),
    e os que nunca foram procurados não dizem nada sobre a fiabilidade das fontes nessa liga."""
    cov = {}
    for g in games:
        k = pd.utc(g.get('kickoff'))
        if not k or k > now - dt.timedelta(hours=3) or not g.get('league'):
            continue
        if not g.get('ft') and not g.get('score_wanted'):
            continue
        c = cov.setdefault(g['league'], [0, 0])
        c[0] += 1
        c[1] += 1 if g.get('ft') else 0
    return {lg: {'n': n, 'res': r, 'ok': n >= COVER_N and r / n >= COVER_MIN, 'bad': n >= COVER_N and r / n < COVER_MIN}
            for lg, (n, r) in cov.items()}


def discover(rows, decision):
    """Todas as hipóteses (1 ou 2 condições × aposta) com n >= N_DISC e vantagem > 0, ordenadas por z."""
    conds = conditions(rows)
    single = [[c] for c in conds]
    plain = [c for c in conds if not c.get('eco')]            # os ecos entram sozinhos (já são uma sequência)
    pairs = [[a, b] for i, a in enumerate(plain) for b in plain[i + 1:] if a['f'] != b['f']]
    cand, tested = [], 0
    for combo in single + pairs:
        m = [all(holds(c, r['f']) for c in combo) for r in rows]
        if sum(m) < N_DISC:
            continue
        for bet in BETS:
            vals = [(r['t'][bet]['hit'], r['t'][bet]['p']) for r, ok in zip(rows, m)
                    if ok and bet in r['t'] and 'hit' in r['t'][bet]]
            if len(vals) < N_DISC:
                continue
            tested += 1
            s_ = stats(vals)
            if s_ and s_['mean'] > 0:
                sig = (bet, tuple(i for i, ok in enumerate(m) if ok))        # mesmas apostas = mesma hipótese
                h = {'conds': combo, 'bet': bet, 'decision': decision, 'disc': rnd(s_), '_sig': sig}
                h['id'] = '%s|%s|%s' % (decision, '&'.join(c['id'] for c in combo), bet)
                h['text'] = describe(h)
                cand.append(h)
    cand.sort(key=lambda h: (-h['disc']['t'], len(h['conds'])))
    seen, uniq = set(), []
    for h in cand:                     # duas formas de descrever os mesmos jogos contam uma vez (fica a mais simples)
        if h['_sig'] not in seen:
            seen.add(h['_sig'])
            uniq.append(h)
        h.pop('_sig')
    return uniq, tested


def holm(pvals):
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    ok, stop = set(), False
    for rank, i in enumerate(order):
        if stop or pvals[i] > ALPHA / (len(pvals) - rank):
            stop = True
            continue
        ok.add(i)
    return ok

# ------------------------------------------------------------------------------------- modo acerto

def wilson_low(hits, n, z=1.96):
    if not n:
        return 0.0
    p = hits / n
    return (p + z * z / (2 * n) - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def hit_stats(sel, base=None):
    """sel = [alvo da aposta] com 'hit' -> acerto, limite inferior (Wilson 95 %), odd média, implícito médio."""
    n = len(sel)
    if not n:
        return {'n': 0}
    h = sum(t['hit'] for t in sel)
    out = {'n': n, 'wins': h, 'hit': h / n, 'low': wilson_low(h, n), 'odds': sum(t['price'] for t in sel) / n,
           'imp': sum(t['p'] for t in sel) / n}
    if base is not None and 0 < base < 1:
        out['base'] = base
        out['z'] = (h - n * base) / math.sqrt(n * base * (1 - base))
    return out


def hit_base(rows):
    out = {}
    for bet in HIT_BETS:
        sel = [r['t'][bet] for r in rows if bet in r['t'] and 'hit' in r['t'][bet]]
        if sel:
            out[bet] = sum(t['hit'] for t in sel) / len(sel)
    return out


def select_hit(rows, conds, bet):
    return [r['t'][bet] for r in rows if bet in r['t'] and 'hit' in r['t'][bet] and all(holds(c, r['f']) for c in conds)]


def discover_hit(rows, decision):
    """Hipóteses (1 ou 2 condições × Over 1,5/2,5/3,5) cujo acerto, no pior caso razoável (Wilson 95 %), fica acima do
    acerto médio dessa aposta. Ordenadas por esse limite inferior."""
    base = hit_base(rows)
    conds = conditions(rows, skip=())
    plain = [c for c in conds if not c.get('eco')]
    pairs = [[a, b] for i, a in enumerate(plain) for b in plain[i + 1:] if a['f'] != b['f']]
    cand, tested = [], 0
    for combo in [[c] for c in conds] + pairs:
        m = [all(holds(c, r['f']) for c in combo) for r in rows]
        if sum(m) < HIT_N_DISC:
            continue
        for bet in HIT_BETS:
            if bet not in base:
                continue
            sel = [r['t'][bet] for r, ok in zip(rows, m) if ok and bet in r['t'] and 'hit' in r['t'][bet]]
            if len(sel) < HIT_N_DISC:
                continue
            tested += 1
            st_ = hit_stats(sel, base[bet])
            st_['lift'] = st_['hit'] - base[bet]
            st_['lift_low'] = st_['low'] - base[bet]          # subida do acerto no pior caso razoável
            if st_['low'] > base[bet]:
                h = {'conds': combo, 'bet': bet, 'decision': decision, 'disc': rnd(st_), 'mode': 'acerto',
                     '_sig': (bet, tuple(i for i, ok in enumerate(m) if ok))}
                h['id'] = 'acerto|%s|%s|%s' % (decision, '&'.join(c['id'] for c in combo), bet)
                h['text'] = describe(h)
                cand.append(h)
    cand.sort(key=lambda h: (-h['disc']['lift_low'], len(h['conds'])))
    seen, uniq = set(), []
    for h in cand:
        if h['_sig'] not in seen:
            seen.add(h['_sig'])
            uniq.append(h)
        h.pop('_sig')
    return uniq, tested, base


def learn_hit_decision(b, rows, decision, now, info):
    """Descoberta, registo e confirmação prospetiva do modo acerto para um momento de decisão."""
    reg = b.setdefault('registry_hit', {})
    today = now.date().isoformat()
    new_today = sum(1 for r in reg.values() if r['registered_at'][:10] == today)
    if len(rows) >= MIN_GAMES:
        cand, tested, base = discover_hit(rows, decision)
        info.update(hypotheses=len(cand), tested=tested, base={k: round(v, 4) for k, v in base.items()},
                    top=cand[:TOP_K], status='a analisar')
        per_bet = {}
        for h in cand:                                         # registo: as melhores de cada aposta, alternadas
            per_bet.setdefault(h['bet'], []).append(h)
        order = [h for grp in zip(*[v + [None] * (len(cand) - len(v)) for v in per_bet.values()]) for h in grp if h]
        for h in order:
            if new_today >= HIT_MAX_NEW_BY_DAY.get(today, HIT_MAX_NEW_PER_DAY):
                break
            if h['id'] in reg:
                continue
            reg[h['id']] = dict(h, registered_at=pd.iso(now), status='em teste', base=h['disc']['base'])
            new_today += 1
    else:
        info.update(status='a recolher')
    for r in reg.values():
        if r['decision'] != decision or r['status'] != 'em teste':
            continue
        after = [x for x in rows if pd.utc(x['kickoff']) > pd.utc(r['registered_at'])]
        sel = select_hit(after, r['conds'], r['bet'])
        r['progress'] = rnd(hit_stats(sel, r['base']))
        if len(sel) >= HIT_N_CONF:
            st_ = hit_stats(sel[:HIT_N_CONF], r['base'])
            r['conf'] = dict(rnd(st_), p=norm_sf(st_['z']), at=pd.iso(now))
            r['status'] = 'avaliado'
        elif now - pd.utc(r['registered_at']) > dt.timedelta(days=EXPIRE_DAYS):
            r['status'] = 'expirado'


def close_hit(b):
    reg = b.setdefault('registry_hit', {})
    allr = list(reg.values())
    passed = holm([r['conf']['p'] if r.get('conf') else 1.0 for r in allr])
    for i, r in enumerate(allr):
        if not r.get('conf') or r['status'] == 'despromovido':
            continue
        r['status'] = 'confirmado' if i in passed and r['conf']['hit'] > r['base'] else 'rejeitado'
    return {'em_teste': sum(1 for r in allr if r['status'] == 'em teste'),
            'avaliados': sum(1 for r in allr if r.get('conf')),
            'confirmados': sum(1 for r in allr if r['status'] == 'confirmado')}



def learn(state, games, now):
    """Descoberta + registo + confirmação prospetiva. Devolve o resumo para a página."""
    b = state.setdefault('brain', {})
    reg = b.setdefault('registry', {})
    cover = coverage_by_league(games, now)
    good = [g for g in games if (cover.get(g.get('league')) or {}).get('ok')]
    out = {'at': pd.iso(now), 'decisions': {}, 'hit': {'decisions': {}},
           'coverage': {'leagues': len(cover), 'ok': sum(1 for c in cover.values() if c['ok']),
                        'games': sum(c['n'] for c in cover.values()), 'games_ok': sum(c['n'] for c in cover.values() if c['ok'])}}
    b['coverage'] = {lg: c['ok'] for lg, c in cover.items()}
    # modo acerto: fora só as ligas com cobertura comprovadamente má (>= 5 jogos e < 70 % com resultado); as que ainda
    # têm poucos jogos entram (cada jogo usado tem resultado)
    b['coverage_bad'] = sorted(lg for lg, c in cover.items() if c['bad'])
    bad = set(b['coverage_bad'])
    good_hit = [g for g in games if g.get('league') and g.get('league') not in bad]
    today = now.date().isoformat()
    new_today = sum(1 for r in reg.values() if r['registered_at'][:10] == today)
    for decision in DECISIONS:
        rows = [r for r in dataset(good, decision) if pd.utc(r['kickoff']) < now]
        info = {'games': len(rows), 'status': 'a recolher', 'need': MIN_GAMES}
        out['decisions'][decision] = info
        rows_hit = [r for r in dataset(good_hit, decision) if pd.utc(r['kickoff']) < now]
        hinfo = {'games': len(rows_hit), 'need': MIN_GAMES}
        out['hit']['decisions'][decision] = hinfo
        learn_hit_decision(b, rows_hit, decision, now, hinfo)
        if len(rows) >= MIN_GAMES:
            cand, tested = discover(rows, decision)
            info.update(status='a analisar', hypotheses=len(cand), tested=tested, top=cand[:TOP_K],
                        baseline={b_: rnd(s_) for b_ in BETS for s_ in [stats([(r['t'][b_]['hit'], r['t'][b_]['p'])
                                  for r in rows if b_ in r['t'] and 'hit' in r['t'][b_]])] if s_})
            for h in cand:                                         # registo (limiares congelados)
                if not EDGE_ACTIVE or new_today >= MAX_NEW_PER_DAY or h['disc']['t'] < Z_REG:
                    break
                if h['id'] in reg:
                    continue
                reg[h['id']] = dict(h, registered_at=pd.iso(now), status='em teste')
                new_today += 1
        for r in reg.values():                                     # confirmação prospetiva
            if r['decision'] != decision or r['status'] != 'em teste':
                continue
            after = [x for x in rows if pd.utc(x['kickoff']) > pd.utc(r['registered_at'])]
            vals = evaluate(after, r['conds'], r['bet'])
            r['progress'] = rnd(stats(vals)) if len(vals) >= 2 else {'n': len(vals)}
            if len(vals) >= N_CONF:
                vals = vals[:N_CONF]                               # amostra de tamanho fixo, avaliada uma vez
                s_ = stats(vals)
                r['conf'] = dict(rnd(s_), p=norm_sf(s_['t']), at=pd.iso(now))
                r['conf_money'] = money(after, r['conds'], r['bet'])
                r['status'] = 'avaliado'
            elif now - pd.utc(r['registered_at']) > dt.timedelta(days=EXPIRE_DAYS):
                r['status'] = 'expirado'
    # Holm sobre TODAS as registadas (as que ainda não foram avaliadas contam com p = 1): a família é tudo o que
    # alguma vez foi posto à prova, por isso registar mais hipóteses torna a confirmação mais exigente.
    allr = list(reg.values())
    passed = holm([r['conf']['p'] if r.get('conf') else 1.0 for r in allr])
    evaluated = [r for r in allr if r.get('conf')]
    for i, r in enumerate(allr):
        if not r.get('conf') or r['status'] == 'despromovido':
            continue
        r['status'] = 'confirmado' if i in passed and r['conf']['mean'] > 0 else 'rejeitado'
    out['registry'] = {'em_teste': sum(1 for r in reg.values() if r['status'] == 'em teste'), 'avaliados': len(evaluated),
                       'confirmados': sum(1 for r in reg.values() if r['status'] == 'confirmado')}
    out['hit']['registry'] = close_hit(b)
    return out


# ------------------------------------------------------------------------------------------ ao vivo

def active(state):
    """Padrões confirmados (prospetivamente) e não despromovidos."""
    return [r for r in state.setdefault('brain', {}).setdefault('registry', {}).values() if r['status'] == 'confirmado']


def decide(state, now, log=print):
    b = state.setdefault('brain', {})
    picks = b.setdefault('picks', {})
    pats = active(state) if EDGE_ACTIVE else []
    cover = b.get('coverage') or {}
    new = []
    for ev in state.get('events', {}).values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or not pats or not cover.get(ev.get('league')):
            continue
        mins = (kickoff - now).total_seconds() / 60
        first = pd.utc(ev.get('first_seen'))
        cov = (kickoff - first).total_seconds() / 3600 if first else 0
        for decision, cfg in DECISIONS.items():
            lo, hi = cfg['window_min']
            if not (lo <= mins <= hi) or cov < cfg['cov'] + 0.0:
                continue
            card = mkt.close_card(ev, kickoff, cov)
            f, keys = features(card, cov, decision)
            for p in pats:
                if p['decision'] != decision or p['bet'] not in keys or not all(holds(c, f) for c in p['conds']):
                    continue
                key = keys[p['bet']]
                pid = '%s|%s|%s' % (ev['event_id'], decision, key)
                odds = price(card, key, cfg['at'])
                if pid in picks or not odds:
                    continue
                picks[pid] = {'id': pid, 'event_id': ev['event_id'], 'home': ev.get('home'), 'away': ev.get('away'),
                              'league': ev.get('league'), 'kickoff': pd.iso(kickoff), 'decided_at': pd.iso(now),
                              'decision': decision, 'key': key, 'bet': p['bet'], 'odds': odds, 'pattern': p['id'],
                              'text': p['text'], 'fair_now': round(fair(card, key, cfg['at']) or 0, 4),
                              'hold': p.get('conf'), 'ev_close': None, 'units': None, 'hit': None, 'telegram': 'pendente'}
                new.append(picks[pid])
    if new:
        log('cérebro: %d apostas novas' % len(new))
    return new


def settle_forward(state):
    """CLV de cada aposta ao vivo quando a ficha fecha; lucro quando há resultado; despromoção."""
    b = state.setdefault('brain', {})
    games = {str(k): g for k, g in state.get('games', {}).items()}
    for p in b.get('picks', {}).values():
        g = games.get(str(p['event_id']))
        if not g:
            continue
        card = card_of(g)
        if p['ev_close'] is None:
            q = fair(card, p['key'], 'c')
            if q is not None:
                p['ev_close'] = round(p['odds'] * q - 1, 5)
        if p['units'] is None and g.get('ft'):
            p['units'] = mkt.settle(p['key'], p['odds'], g['ft'][0], g['ft'][1])
            p['hit'] = None if p['units'] == 0 else int(p['units'] > 0)
    for r in b.get('registry', {}).values():
        if r['status'] not in ('confirmado', 'despromovido'):
            continue
        mine = [p for p in b.get('picks', {}).values() if p['pattern'] == r['id']]
        hv = [(p['hit'], p['fair_now']) for p in mine if p.get('hit') is not None]
        evs = [p['ev_close'] for p in mine if p['ev_close'] is not None]
        s_ = stats(hv)
        r['forward'] = {'n': len(hv), 'hit': round(s_['hit'], 4) if s_ else None, 'imp': round(s_['imp'], 4) if s_ else None,
                        'z': round(s_['t'], 3) if s_ else None, 'clv': round(sum(evs) / len(evs), 4) if evs else None}
        if r['status'] == 'confirmado' and len(hv) >= FWD_MIN and s_ and s_['t'] <= FWD_DEMOTE:
            r['status'] = 'despromovido'
            r['demoted_at'] = pd.iso(pd.utc(max(p['decided_at'] for p in b['picks'].values() if p['pattern'] == r['id'])))


def decide_hit(state, now, log=print):
    """Modo acerto: jogos que encaixam nos padrões registados. Confirmados -> Telegram; em teste -> só página."""
    b = state.setdefault('brain', {})
    picks = b.setdefault('picks_hit', {})
    pats = [r for r in b.get('registry_hit', {}).values() if r['status'] in ('confirmado', 'em teste')]
    pats.sort(key=lambda r: (r['status'] != 'confirmado', -(r.get('disc') or {}).get('lift_low', 0)))
    bad = set(b.get('coverage_bad') or [])
    new = []
    for ev in state.get('events', {}).values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or not pats or not ev.get('league') or ev.get('league') in bad:
            continue
        mins = (kickoff - now).total_seconds() / 60
        first = pd.utc(ev.get('first_seen'))
        cov = (kickoff - first).total_seconds() / 3600 if first else 0
        for decision, cfg in DECISIONS.items():
            lo, hi = cfg['window_min']
            if not (lo <= mins <= hi) or cov < cfg['cov'] + 0.0:
                continue
            card = mkt.close_card(ev, kickoff, cov)
            f, keys = features(card, cov, decision)
            for p in pats:
                if p['decision'] != decision or p['bet'] not in keys or not all(holds(c, f) for c in p['conds']):
                    continue
                key = keys[p['bet']]
                pid = '%s|%s' % (ev['event_id'], key)               # uma escolha por jogo e aposta
                odds = price(card, key, cfg['at'])
                if not odds:
                    continue
                if pid in picks:
                    q = picks[pid]
                    if p['id'] not in q['patterns']:
                        q['patterns'].append(p['id'])
                    if p['status'] == 'confirmado' and q['level'] != 'confirmado':
                        q.update(level='confirmado', pattern=p['id'], text=p['text'], hold=p.get('conf'), telegram='pendente')
                    continue
                picks[pid] = {'id': pid, 'event_id': ev['event_id'], 'home': ev.get('home'), 'away': ev.get('away'),
                              'league': ev.get('league'), 'kickoff': pd.iso(kickoff), 'decided_at': pd.iso(now),
                              'decision': decision, 'key': key, 'bet': p['bet'], 'odds': odds, 'pattern': p['id'],
                              'patterns': [p['id']], 'text': p['text'], 'level': p['status'],
                              'expected': (p.get('conf') or p.get('disc') or {}).get('hit'), 'hold': p.get('conf'),
                              'units': None, 'hit': None,
                              'telegram': 'pendente' if p['status'] == 'confirmado' else 'não envia (em teste)'}
                new.append(picks[pid])
    if new:
        log('cérebro (acerto): %d jogos novos' % len(new))
    return new


def settle_hit(state):
    b = state.setdefault('brain', {})
    games = {str(k): g for k, g in state.get('games', {}).items()}
    for p in b.get('picks_hit', {}).values():
        g = games.get(str(p['event_id']))
        if p['units'] is None and g and g.get('ft'):
            p['units'] = mkt.settle(p['key'], p['odds'], g['ft'][0], g['ft'][1])
            p['hit'] = None if p['units'] == 0 else int(p['units'] > 0)
    for r in b.get('registry_hit', {}).values():
        mine = [p for p in b.get('picks_hit', {}).values() if r['id'] in p.get('patterns', []) and p.get('hit') is not None]
        r['forward'] = {'n': len(mine), 'hit': round(sum(p['hit'] for p in mine) / len(mine), 4) if mine else None}
        if r['status'] == 'confirmado' and len(mine) >= FWD_MIN and r['forward']['hit'] <= r['base']:
            r['status'] = 'despromovido'
            r['demoted_at'] = pd.iso(pd.utc(max(p['decided_at'] for p in mine)))


def step(state, now, history_games, log=print, every_min=60):
    b = state.setdefault('brain', {})
    last = pd.utc((b.get('learned') or {}).get('at'))
    if not last or now - last >= dt.timedelta(minutes=every_min):
        live = [g for g in state.get('games', {}).values() if g.get('status') == 'ok']
        seen, merged = set(), []
        for g in live + [g for g in history_games if g.get('status') == 'ok']:
            k = (pd.core(g.get('home')), pd.core(g.get('away')), (g.get('kickoff') or '')[:10])
            if k not in seen:
                seen.add(k)
                merged.append(g)
        b['learned'] = learn(state, merged, now)
        log('cérebro: ' + ', '.join('%s %d jogos (%s)' % (d, x['games'], x['status']) for d, x in b['learned']['decisions'].items()))
    decide(state, now, log)
    settle_forward(state)
    decide_hit(state, now, log)
    settle_hit(state)
    return b


# ------------------------------------------------------------------------------------------ Telegram

def message(p):
    from zoneinfo import ZoneInfo
    t = pd.utc(p['kickoff']).astimezone(ZoneInfo('Europe/Lisbon')).strftime('%H:%M')
    m = mkt.parse(p['key'])
    L = ('%g' % m['line']).replace('.', ',') if 'line' in m else ''
    bet = BET_LABEL[p['bet']].format(L=L).strip()
    esc = lambda s: str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    return '\n'.join([
        '🧠 <b>Cérebro dos drops — APOSTA</b>',
        '<b>%s – %s</b>' % (esc(p['home']), esc(p['away'])),
        '%s · %s (Lisboa)' % (esc(p['league']), t),
        '',
        '➡️ <b>%s</b> — Pinnacle agora %s' % (esc(bet), ('%.2f' % p['odds']).replace('.', ',')),
        'Padrão confirmado: %s' % esc(p['text']),
        'Acerto na confirmação (jogos depois do registo): %s; a Pinnacle dá agora %s' % (
            ('%.0f %%' % (100 * (p.get('hold') or {}).get('hit', 0))), ('%.0f %%' % (100 * (p.get('fair_now') or 0)))),
        '',
        '<i>Só vale com odd igual ou melhor que esta. Medido depois contra o fecho da Pinnacle.</i>'])


def message_hit(p):
    from zoneinfo import ZoneInfo
    t = pd.utc(p['kickoff']).astimezone(ZoneInfo('Europe/Lisbon')).strftime('%H:%M')
    m = mkt.parse(p['key']) if p.get('key') else {}
    L = ('%g' % m['line']).replace('.', ',') if 'line' in m else ''
    bet = BET_LABEL[p['bet']].format(L=L).strip()
    esc = lambda s: str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    h = p.get('hold') or {}
    return '\n'.join([
        '🎯 <b>Cérebro — padrão de ACERTO</b>',
        '<b>%s – %s</b>' % (esc(p['home']), esc(p['away'])),
        '%s · %s (Lisboa)' % (esc(p['league']), t),
        '',
        '➡️ <b>%s</b>' % esc(bet),
        '%s do %s: %s' % ('Odd justa (sem margem)' if str(p.get('key') or '').startswith(VIRTUAL) else 'Odd Pinnacle agora',
                         esc(bet), ('%.2f' % p['odds']).replace('.', ',')),
        '✅ <b>Apostar só com odd ≥ %s</b>' % ('%.2f' % HIT_ALERT_TARGET_ODDS).replace('.', ','),
        '',
        'Padrão: %s' % esc(p['text']),
        'Acerto na confirmação: %s em %d jogos (média dessa aposta: %s)' % (
            '%.0f %%' % (100 * h.get('hit', 0)), h.get('n', 0), '%.0f %%' % (100 * h.get('base', 0))),
        '',
        '<i>Acertar mais não garante lucro: a odd já é mais baixa nestes jogos.</i>'])


def notify(state, now, send, log=print, max_sends=6):
    sent = 0
    for p in sorted(state.get('brain', {}).get('picks', {}).values(), key=lambda p: p['kickoff']):
        if p.get('telegram') != 'pendente' or sent >= max_sends:
            continue
        if pd.utc(p['kickoff']) <= now:
            p['telegram'] = 'expirada'
            continue
        p['telegram'] = 'a_enviar'
        p['telegram'] = send(message(p))
        sent += 1
    for p in sorted(state.get('brain', {}).get('picks_hit', {}).values(), key=lambda p: p['kickoff']):
        if p.get('telegram') != 'pendente':
            continue
        if (p.get('odds') or 0) < HIT_ALERT_MIN_ODDS:
            p['telegram'] = 'não envia (odd < 1,70)'
            continue
        if sent >= max_sends:
            continue
        if pd.utc(p['kickoff']) <= now:
            p['telegram'] = 'expirada'
            continue
        p['telegram'] = 'a_enviar'
        p['telegram'] = send(message_hit(p))
        sent += 1
    if sent:
        log('cérebro telegram: %d' % sent)
    return sent


def public_hit(b, learned):
    H = learned.get('hit') or {}
    picks = sorted(b.get('picks_hit', {}).values(), key=lambda p: p['kickoff'], reverse=True)
    reg = sorted(b.get('registry_hit', {}).values(), key=lambda r: r['registered_at'], reverse=True)
    def fol(level):
        done = [p for p in picks if p['level'] == level and p.get('hit') is not None]
        return {'picks': sum(1 for p in picks if p['level'] == level), 'settled': len(done),
                'hit': round(sum(p['hit'] for p in done) / len(done), 4) if done else None,
                'units': round(sum(p['units'] for p in done), 3) if done else None}
    return {'decisions': H.get('decisions', {}), 'summary': H.get('registry'), 'registry': reg[:200], 'picks': picks[:150],
            'follow': {'confirmado': fol('confirmado'), 'em teste': fol('em teste')},
            'method': {'bets': list(HIT_BETS), 'n_disc': HIT_N_DISC, 'n_conf': HIT_N_CONF, 'max_new_per_day': HIT_MAX_NEW_PER_DAY}}


def public(state):
    b = state.get('brain', {})
    learned = b.get('learned') or {}
    picks = sorted(b.get('picks', {}).values(), key=lambda p: p['kickoff'], reverse=True)
    settled = [p for p in picks if p.get('units') is not None]
    hv = stats([(p['hit'], p['fair_now']) for p in picks if p.get('hit') is not None])
    reg = sorted(b.get('registry', {}).values(), key=lambda r: r['registered_at'], reverse=True)
    return {'at': learned.get('at'), 'decisions': learned.get('decisions', {}), 'coverage': learned.get('coverage'),
            'summary': learned.get('registry'), 'registry': reg[:200],
            'picks': picks[:100],
            'follow': {'picks': len(picks), 'settled': len(settled), 'units': round(sum(p['units'] for p in settled), 3),
                       'roi': round(sum(p['units'] for p in settled) / len(settled), 4) if settled else None,
                       'hit': round(hv['hit'], 4) if hv else None, 'imp': round(hv['imp'], 4) if hv else None},
            'hit': public_hit(b, learned),
            'method': {'min_games': MIN_GAMES, 'n_disc': N_DISC, 'z_reg': Z_REG, 'max_new_per_day': MAX_NEW_PER_DAY,
                       'n_conf': N_CONF, 'alpha': ALPHA, 'cover_min': COVER_MIN, 'fwd_min': FWD_MIN,
                       'expire_days': EXPIRE_DAYS}}
