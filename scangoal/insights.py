"""Análise e interpretação por regras (sem LLM): evidência por tipo, movimento da odd, calibração, segmentos, sorte e risco.

Tudo aqui é exploratório, exceto quando um segmento atinge o limiar de conclusão do relatório.
Dimensões fixadas a 12/11/2026, antes de haver dados suficientes para as escolher pelo resultado.
"""
import bisect
import math
from datetime import datetime
from functools import lru_cache

from .eligibility import bet_identity, game_identity
from .parser import competition_kind

PRIOR_WEIGHT = 10        # pseudo-observações centradas na taxa necessária ("sem vantagem")
ODDS_LOSS = 0.02         # perda de odd usada na evidência "com perda de odd" (a mesma coluna −2 % do relatório)
MIN_SEGMENT = 10         # resultados mínimos para um segmento aparecer
HINT_AT = 30


def _betacf(a, b, x):
    """Fração contínua da beta incompleta (Lentz). P2 (15/12/2026): as mesmas operações, pela mesma ordem, que a versão
    anterior (tests/test_beta_exact.py compara bit a bit), sem criar um tuplo por passo."""
    qab, qap, qam, c, d = a + b, a + 1.0, a - 1.0, 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        am2 = a + m2
        aa = m * (b - m) * x / ((qam + m2) * am2)
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1.0 + aa / c
        if not abs(c) > 1e-30:
            c = 1e-30
        h *= d * c
        aa = -(a + m) * (qab + m) * x / (am2 * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
        c = 1.0 + aa / c
        if not abs(c) > 1e-30:
            c = 1e-30
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-10:
            break
    return h


@lru_cache(maxsize=65536)
def _log_beta_norm(a, b):
    """lgamma(a + b) − lgamma(a) − lgamma(b), calculado pela mesma ordem que antes; igual em todos os passos da bisseção."""
    return math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b)


@lru_cache(maxsize=262144)   # função pura de três números: o mesmo valor, sem refazer a fração contínua
def beta_cdf(x, a, b):
    """Função beta incompleta regularizada I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(_log_beta_norm(a, b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * _betacf(a, b, x) / a
    return 1.0 - front * _betacf(b, a, 1.0 - x) / b


LABELS = {'BETFAIR/pre': 'dinheiro na Betfair antes do jogo', 'BETFAIR/live': 'dinheiro na Betfair durante o jogo', 'OPEN_GAME': 'jogo aberto com odd',
          'OPEN_GAME_NO_ODDS': 'jogo aberto sem odd', 'STAKE_LOAD': 'aposta grande na Stake', 'POLYMARKET': 'dinheiro na Polymarket', 'TOTALS_FORM': 'forma de golos',
          'TOTALS_FORM_NO_ODDS': 'forma de golos sem odd', 'WEAKENED_LINEUP': 'contra a equipa com alinhamento enfraquecido', 'GOAL_BREWING': 'golo a caminho'}


def wilson(k, n):
    if not n:
        return None
    z, p = 1.96, k / n
    c, h = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def evidence(hits, misses, break_even):
    """Estimativa prudente da taxa de acerto e probabilidade de estar acima da taxa necessária.

    Prior Beta centrado na taxa necessária com peso de 10 apostas: sem dados, a resposta é "sem vantagem" (50 %).
    """
    n = hits + misses
    if break_even is None or not 0 < break_even < 1:
        return {'prudent_rate': round((hits + 1) / (n + 2), 4) if n else None, 'prob_above': None}
    a, b = break_even * PRIOR_WEIGHT + hits, (1 - break_even) * PRIOR_WEIGHT + misses
    return {'prudent_rate': round(a / (a + b), 4), 'prob_above': round(1.0 - beta_cdf(break_even, a, b), 4)}


def tail_below(hits, misses, break_even):
    """Probabilidade posterior, NÃO arredondada, de a taxa estar abaixo da necessária (o complemento de prob_above).

    Para comparar com fasquias muito exigentes (PR 3): prob_above vem arredondado a 4 casas e 0,99995 já aparece como 1.
    """
    if break_even is None or not 0 < break_even < 1:
        return None
    a, b = break_even * PRIOR_WEIGHT + hits, (1 - break_even) * PRIOR_WEIGHT + misses
    return beta_cdf(break_even, a, b)


@lru_cache(maxsize=65536)
def beta_ppf(q, a, b):
    """Quantil da distribuição Beta, por bisseção."""
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if beta_cdf(mid, a, b) < q else (lo, mid)
    return (lo + hi) / 2


def posterior(hits, misses, break_even):
    """Distribuição da vantagem (taxa de acerto menos taxa necessária), com o mesmo prior prudente de evidence().

    edge: estimativa central; edge_ci: intervalo de 90 %; prob_above_cut: probabilidade de continuar acima do necessário
    se a odd conseguida for 2 % pior do que a anunciada.
    """
    if break_even is None or not 0 < break_even < 1:
        return {'edge': None, 'edge_ci': None, 'prob_above_cut': None}
    a, b = break_even * PRIOR_WEIGHT + hits, (1 - break_even) * PRIOR_WEIGHT + misses
    need = min(0.999, break_even / (1 - ODDS_LOSS))
    return {'edge': round(a / (a + b) - break_even, 4),
            'edge_ci': [round(beta_ppf(0.05, a, b) - break_even, 4), round(beta_ppf(0.95, a, b) - break_even, 4)],
            'prob_above_cut': round(1.0 - beta_cdf(need, a, b), 4)}


class Votes:
    """Um voto por jogo, com uma unidade por aposta (regras de 12/11/2026 e 15/11/2026).

    Unidades estatísticas, da mais fina para a independente:
    - sinal: cada mensagem do bot;
    - aposta: (jogo, mercado, seleção). Sinais repetidos na mesma aposta são a mesma observação e contam uma vez;
    - jogo: apostas diferentes no mesmo jogo (outros mercados ou seleções) têm resultados correlacionados e repartem um voto.
    Um jogo com duas apostas certas conta um acerto, não dois; com uma certa e uma errada conta meio acerto e meia falha.
    É o lado prudente: a evidência nunca cresce por o bot repetir sinais, nem por cobrir vários mercados do mesmo jogo.
    Identidade fail-closed (revisão #5910343843): um sinal sem jogo comprovável (match_id vazio ou ausente) não vota e conta
    em `unidentified`; nunca recebe um jogo próprio. Mercado ou seleção em falta juntam-se numa só aposta dentro do jogo.
    """
    def __init__(self):
        self.m = {}
        self.unidentified = 0
        # Contributo de cada jogo para totals() (refeito só quando o jogo muda) e a ordem fixa dos jogos. Os mesmos números
        # somados pela mesma ordem: o resultado é igual, sem refazer todos os jogos a cada chamada (game_steps chama
        # totals() depois de cada jogo novo).
        self._part = {}
        self._order = []

    def add(self, r):
        if r['w'] is None or r['w'] == 0:
            return
        key = game_identity(r)
        if key is None:
            self.unidentified += 1
            return
        game = self.m.get(key)
        if game is None:
            game = self.m[key] = {}
            bisect.insort(self._order, key, key=str)
        self._part.pop(key, None)
        u = game.setdefault(bet_identity(r), [0.0, 0.0, 0, 0.0, 0])   # acertos, falhas, sinais, soma de 1/odd, sinais com odd
        u[0] += max(r['w'], 0)
        u[1] += max(-r['w'], 0)
        u[2] += 1
        if r['odds']:
            u[3] += 1 / r['odds']
            u[4] += 1

    def remove(self, r):
        """Remove the previously counted version when its result is corrected."""
        key, bet = game_identity(r), bet_identity(r)
        game = self.m[key]
        u = game[bet]
        self._part.pop(key, None)
        if u[2] == 1:
            del game[bet]
            if not game:
                del self.m[key]
                self._order.remove(key)
            return
        u[0] -= max(r['w'], 0)
        u[1] -= max(-r['w'], 0)
        u[2] -= 1
        if r['odds']:
            u[3] -= 1 / r['odds']
            u[4] -= 1

    def totals(self):
        """-> (acertos, falhas, taxa necessária, jogos). A soma segue uma ordem fixa: o resultado não depende da ordem de entrada."""
        hits = misses = 0.0
        priced = []
        part = self._part
        for key in self._order:
            p = part.get(key)
            if p is None:
                bets = [self.m[key][b] for b in sorted(self.m[key], key=str)]
                inv = [u[3] / u[4] for u in bets if u[4]]
                p = part[key] = (sum(u[0] / u[2] for u in bets) / len(bets), sum(u[1] / u[2] for u in bets) / len(bets),
                                 sum(inv) / len(inv) if inv else None)
            hits += p[0]
            misses += p[1]
            if p[2] is not None:
                priced.append(p[2])
        return hits, misses, sum(priced) / len(priced) if priced else None, len(self.m)

    def bets(self):
        """Apostas distintas (jogo, mercado, seleção) com resultado decidido."""
        return sum(len(g) for g in self.m.values())


def clustered(done):
    v = Votes()
    for r in done:
        v.add(r)
    return v.totals()


def effective(done):
    """Acertos e falhas efetivos: meia vitória conta meio acerto, meia derrota meia falha, devolvida não conta."""
    return (round(sum(r['w'] for r in done if r['w'] > 0), 2), round(-sum(r['w'] for r in done if r['w'] < 0), 2))


def summarize(rows):
    """Resumo de um conjunto de sinais com resultado: acerto, taxa necessária, evidência e ROI à odd anunciada.

    O acerto e a taxa necessária mostrados contam cada sinal; a evidência (prob_above, edge...) conta um voto por jogo.
    """
    done = [r for r in rows if r['w'] is not None]
    hits, misses = sum(1 for r in done if r['w'] > 0), sum(1 for r in done if r['w'] < 0)
    priced = [r for r in done if r['odds'] and r['w'] != 0]
    be = sum(1 / r['odds'] for r in priced) / len(priced) if priced else None
    pls = [(r['w'] * (r['odds'] - 1) if r['w'] > 0 else r['w']) for r in done if r['odds']]
    eh, em = effective(done)
    out = {'n': hits + misses, 'signals': len(rows), 'hits': hits, 'misses': misses,
           'hit_rate': round(eh / (eh + em), 4) if eh + em else None, 'ci95': wilson(eh, eh + em),
           'break_even': round(be, 4) if be else None, 'roi': round(sum(pls) / len(pls), 4) if pls else None}
    votes = Votes()
    for r in done:
        votes.add(r)
    ch, cm, cbe, games = votes.totals()
    out['games'], out['bets'], out['unidentified'] = games, votes.bets(), votes.unidentified
    out.update(evidence(ch, cm, cbe))
    out.update(posterior(ch, cm, cbe))
    return out


class PoolVotes:
    """Votos por jogo de um conjunto fixo, para obter clustered(conjunto − parte) sem refazer os jogos que a parte não toca.

    Cada jogo guarda os seus sinais pela ordem do conjunto. Os jogos que a parte não toca contribuem exatamente com o
    mesmo valor; os tocados são refeitos com os sinais que sobram. A soma segue a mesma ordem fixa de Votes.totals().
    """
    def __init__(self, rows):
        self.games = {}
        for r in rows:
            if r['w'] is None or r['w'] == 0:
                continue
            key = game_identity(r)
            if key is not None:
                self.games.setdefault(key, []).append(r)
        self.order = sorted(self.games, key=str)
        self._part = {}

    @staticmethod
    def _part_of(key, rows):
        v = Votes()
        for r in rows:
            v.add(r)
        v.totals()
        return v._part.get(key)

    def totals_without(self, part):
        """-> o mesmo que clustered([r for r in conjunto if r não está em `part` and r['w'] is not None])."""
        drop = {id(r) for r in part}
        touched = {game_identity(r) for r in part if r['w'] is not None and r['w'] != 0}
        hits = misses = 0.0
        priced, games = [], 0
        for key in self.order:
            if key in touched:
                rest = [r for r in self.games[key] if id(r) not in drop]
                if not rest:
                    continue
                p = self._part_of(key, rest)
            else:
                p = self._part.get(key)
                if p is None:
                    p = self._part[key] = self._part_of(key, self.games[key])
            hits += p[0]
            misses += p[1]
            if p[2] is not None:
                priced.append(p[2])
            games += 1
        return hits, misses, sum(priced) / len(priced) if priced else None, games


def prob_better(a, b):
    """Probabilidade (aprox. normal) de a vantagem do conjunto a ser maior do que a do conjunto b. Precisa de 5 jogos em cada."""
    return prob_better_totals(clustered([r for r in a if r['w'] is not None]), clustered([r for r in b if r['w'] is not None]))


def prob_better_totals(pa, pb):
    """prob_better a partir dos totais por jogo (Votes.totals) dos dois conjuntos."""
    if pa[2] is None or pb[2] is None or pa[3] < 5 or pb[3] < 5:
        return None
    mean = var = 0.0
    for sign, (h, m, be, _) in ((1, pa), (-1, pb)):
        x, y = be * PRIOR_WEIGHT + h, (1 - be) * PRIOR_WEIGHT + m
        mean += sign * (x / (x + y) - be)
        var += x * y / ((x + y) ** 2 * (x + y + 1))
    return round(0.5 * (1 + math.erf(mean / math.sqrt(2 * var))), 4)


def family(b):
    return {'BETFAIR': 'Betfair', 'STAKE_LOAD': 'Stake', 'POLYMARKET': 'Polymarket', 'OPEN_GAME': 'Jogo aberto', 'OPEN_GAME_NO_ODDS': 'Jogo aberto',
            'TOTALS_FORM': 'Forma de golos', 'TOTALS_FORM_NO_ODDS': 'Forma de golos', 'WEAKENED_LINEUP': 'Alinhamento enfraquecido', 'GOAL_BREWING': 'Golo a caminho'}.get(b['type'], b['type'])


def odds_band(o):
    return None if not o else 'odd até 1,50' if o < 1.5 else 'odd 1,50 a 2,00' if o < 2 else 'odd 2,00 a 3,00' if o < 3 else 'odd acima de 3,00'


def dimensions(b, multi):
    """(dimensão, valor) aplicáveis a um sinal. Lista fixa; não acrescentar sem data."""
    out = [('Competição', b['kind']), ('Faixa de odd', odds_band(b['odds'])),
           ('Outros sinais no mesmo jogo', 'jogo com vários tipos de sinal' if game_identity(b) in multi else 'jogo com um só tipo de sinal'),
           ('Dia', 'fim de semana' if datetime.fromisoformat(b['date_utc']).weekday() >= 5 else 'dia de semana')]
    if b['type'] == 'BETFAIR':
        out += [('Momento', 'antes do jogo' if b['phase'] == 'pre' else 'durante o jogo'),
                ('Reforço', 'sem reforço' if b['max_mult'] == 1 else 'reforço ×2' if b['max_mult'] < 4 else 'reforço ×4 ou mais'),
                ('Quota de mercado', '80 % ou mais' if (b['share'] or 0) >= 80 else 'menos de 80 %'),
                ('Tamanho do mercado', '10 mil $ ou mais' if (b['mkt_volume'] or 0) >= 10000 else 'menos de 10 mil $')]
        if b['n_signals'] > 1 and b['odds_last'] and b['odds_last'] != b['odds']:
            out.append(('Odd depois do sinal', 'desceu' if b['odds_last'] < b['odds'] else 'subiu'))
        if b['phase'] == 'pre' and b['lead_min'] is not None:
            out.append(('Antecedência', 'mais de 60 min' if b['lead_min'] > 60 else '60 min ou menos'))
    if b['type'].startswith('OPEN_GAME') or b['type'].startswith('TOTALS_FORM'):
        out.append(('Parte do jogo', '1.ª parte' if (b['minute'] or 0) < 46 else '2.ª parte'))
        if b.get('bot_over_pct') is not None:
            out.append(('Confiança indicada pelo bot', '95 % ou mais' if b['bot_over_pct'] >= 95 else 'menos de 95 %'))
        if b.get('rhythm') is not None:
            out.append(('Ritmo indicado pelo bot', '90 ou mais' if b['rhythm'] >= 90 else 'menos de 90'))
        if b['market'] and b['score_at_signal']:
            need = float(b['selection'].split()[1]) - sum(b['score_at_signal'])
            out.append(('Golos em falta para ganhar', 'até 1 golo' if need <= 1 else 'entre 1 e 2 golos' if need <= 2 else 'mais de 2 golos'))
    if b['type'] == 'GOAL_BREWING':
        out += [('Parte do jogo', '1.ª parte' if (b['minute'] or 0) < 46 else '2.ª parte'),
                ('Vantagem indicada pelo bot', '15 pontos ou mais acima do habitual' if b['bot_prob'] - b['usual_prob'] >= 15 else 'menos de 15 pontos acima do habitual')]
    if b['type'] == 'POLYMARKET':
        out += [('Momento', 'antes do jogo' if b['phase'] == 'pre' else 'durante o jogo'),
                ('Mercado', 'golos (mais/menos)' if 'total' in (b['market'] or '').lower() else 'vencedor' if b['market'] == '1X2' else 'outro mercado'),
                ('Quota de mercado', None if b.get('share') is None else '80 % ou mais' if b['share'] >= 80 else 'menos de 80 %')]
    if b['type'] == 'STAKE_LOAD':
        late = b.get('after_kickoff_min')
        out += [('Momento do aviso', None if late is None else 'antes do início' if late < 0 else 'até 45 min depois do início' if late <= 45 else 'mais de 45 min depois do início'),
                ('Mercado', 'golos (total asiático)' if b['market'] == 'Asian Total' else 'outros mercados')]
    return [(d, v) for d, v in out if v]


def segments(signals):
    types_by_match = {}
    for b in signals:
        types_by_match.setdefault(b['match_id'], set()).add(family(b))
    multi = {m for m, t in types_by_match.items() if len(t) > 1}
    cells = {}
    for b in signals:
        b['kind'] = competition_kind(b.get('league'), b.get('teams'))
        for dim, val in dimensions(b, multi):
            cells.setdefault((family(b), dim, val), []).append(b)
    out, tested = [], 0
    for (fam, dim, val), rows in cells.items():
        s = summarize(rows)
        if s['n'] < MIN_SEGMENT:
            continue
        tested += 1
        out.append(dict(s, family=fam, dimension=dim, value=val))
    out.sort(key=lambda s: (-(s['prob_above'] if s['prob_above'] is not None else -1), -s['n']))
    return out, tested


def price_move(signals):
    """Betfair com reforço: a odd do último sinal face à do primeiro. Antes do jogo é um indicador de concordância do mercado."""
    out = {}
    for phase in ('pre', 'live'):
        rows = [b for b in signals if b['type'] == 'BETFAIR' and b['phase'] == phase and b['n_signals'] > 1 and b['odds_last']]
        moves = sorted(math.log(b['odds_last'] / b['odds']) for b in rows)
        down, up = [b for b in rows if b['odds_last'] < b['odds']], [b for b in rows if b['odds_last'] > b['odds']]
        out[phase] = {'n': len(rows), 'shortened': len(down), 'drifted': len(up), 'unchanged': len(rows) - len(down) - len(up),
                      'median_move_pct': round((math.exp(moves[len(moves) // 2]) - 1) * 100, 1) if moves else None,
                      'when_shortened': summarize(down), 'when_drifted': summarize(up)}
    return out


def calibration(signals):
    """Por faixa de odd: taxa de acerto observada contra a que a odd implica (todos os tipos com odd)."""
    out = []
    for name in ('odd até 1,50', 'odd 1,50 a 2,00', 'odd 2,00 a 3,00', 'odd acima de 3,00'):
        s = summarize([b for b in signals if odds_band(b['odds']) == name])
        out.append(dict(s, band=name))
    return out


def bot_confidence(signals):
    """Jogo aberto com odd: a percentagem "Over" que o bot indica contra o que aconteceu."""
    out = []
    for name, lo, hi in (('menos de 85 %', 0, 85), ('85 a 94 %', 85, 95), ('95 a 99 %', 95, 100), ('100 %', 100, 101)):
        rows = [b for b in signals if b['type'] == 'OPEN_GAME' and b.get('bot_over_pct') is not None and lo <= b['bot_over_pct'] < hi]
        s = summarize(rows)
        done = [b for b in rows if b['w'] is not None and b['w'] != 0]
        out.append({'band': name, 'n': s['n'], 'hits': s['hits'], 'hit_rate': s['hit_rate'], 'break_even': s['break_even'],
                    'stated': round(sum(b['bot_over_pct'] for b in done) / len(done) / 100, 4) if done else None})
    return out


def next_goal(signals):
    mins = sorted(b['next_goal_min'] for b in signals if b['type'].startswith('OPEN_GAME') and b.get('next_goal_min') is not None)
    return {'n': len(mins), 'median_min': mins[len(mins) // 2] if mins else None}


REGIME_MIN, REGIME_RECENT = 80, 40


def regime(signals):
    """Mudança de comportamento: os últimos 40 resultados de cada tipo contra os anteriores (precisa de 80 no total).

    Compara a diferença entre acerto e taxa necessária nos dois períodos; |z| >= 2 assinala a mudança.
    """
    by = {}
    for b in signals:
        if b['w'] is not None and b['w'] != 0 and b['odds']:
            by.setdefault(b['type'] if b['type'] != 'BETFAIR' else 'BETFAIR/%s' % b['phase'], []).append(b)
    out = []
    for name, rows in sorted(by.items()):
        rows.sort(key=lambda b: b['date_utc'])
        row = {'type': name, 'n': len(rows), 'needed': REGIME_MIN, 'state': 'poucos dados'}
        if len(rows) >= REGIME_MIN:
            old, new = summarize(rows[:-REGIME_RECENT]), summarize(rows[-REGIME_RECENT:])
            edge = lambda s: s['hit_rate'] - s['break_even']
            se = math.sqrt(old['hit_rate'] * (1 - old['hit_rate']) / old['n'] + new['hit_rate'] * (1 - new['hit_rate']) / new['n'])
            z = (edge(new) - edge(old)) / se if se else 0.0
            row.update(before={k: old[k] for k in ('n', 'hit_rate', 'break_even', 'roi')}, recent={k: new[k] for k in ('n', 'hit_rate', 'break_even', 'roi')},
                       z=round(z, 2), state='piorou' if z <= -2 else 'melhorou' if z >= 2 else 'estável')
        out.append(row)
    return out


def luck_and_risk(bets):
    """Saldo real contra o que a pura sorte explicaria se as odds fossem justas; e pior sequência."""
    done = [b for b in bets if b['w'] is not None]
    pls = [(b['w'] * (b['odds'] - 1) if b['w'] > 0 else b['w']) for b in done]
    units, sd = sum(pls), math.sqrt(sum(b['odds'] - 1 for b in done)) if done else 0.0
    peak = total = dd = 0.0
    run = worst_run = 0
    for x in pls:
        total += x
        peak = max(peak, total)
        dd = max(dd, peak - total)
        run = run + 1 if x < 0 else 0
        worst_run = max(worst_run, run)
    return {'n': len(done), 'units': round(units, 2), 'luck_sd': round(sd, 2), 'z': round(units / sd, 2) if sd else None,
            'max_drawdown': round(dd, 2), 'longest_losing_run': worst_run}


def pct(v):
    return ('%.0f %%' % (v * 100))


def dec(v, places=2, plus=False):
    return format(v, ('+' if plus else '') + '.%df' % places).replace('.', ',')


def narrative(acc, segs, tested, move, calib, luck, min_settled, regime=None):
    """Frases simples, geradas por regras a partir dos números. Nunca afirmam mais do que a amostra permite."""
    out = []
    rated = [(k, g) for k, g in acc.items() if g.get('prob_above') is not None and not g.get('baseline') and g['hits'] + g['misses'] >= 5]
    for k, g in sorted(rated, key=lambda kv: -kv[1]['prob_above'])[:1]:
        n = g['hits'] + g['misses']
        out.append('O tipo de sinal com melhor evidência é %s: acertou %d em %d, precisa de %s, e a probabilidade de estar acima do mínimo é %s%s.'
                   % (LABELS.get(k, k), g['hits'], n, pct(g['break_even']), pct(g['prob_above']), '' if n >= HINT_AT else ' (amostra pequena, menos de %d resultados)' % HINT_AT))
    for k, g in sorted(rated, key=lambda kv: kv[1]['prob_above'])[:1]:
        if len(rated) > 1:
            out.append('O mais fraco é %s: %d em %d, precisa de %s, probabilidade de estar acima do mínimo %s.'
                       % (LABELS.get(k, k), g['hits'], g['hits'] + g['misses'], pct(g['break_even']), pct(g['prob_above'])))
    if luck['n'] >= 10 and luck['z'] is not None:
        z = luck['z']
        word = 'dentro do que a sorte explica' if abs(z) < 2 else ('acima do que a sorte costuma explicar' if z > 0 else 'abaixo do que a sorte costuma explicar')
        out.append('Saldo de %s unidades em %d apostas, %s (a oscilação normal nesta amostra é de cerca de ±%s unidades).'
                   % (dec(luck['units'], 2, True), luck['n'], word, dec(2 * luck['luck_sd'], 1)))
    pre = move['pre']
    if pre['n'] >= 5:
        out.append('Antes do jogo, a odd desceu depois do sinal em %d de %d apostas Betfair com reforço: %s.'
                   % (pre['shortened'], pre['n'], 'o mercado tende a acompanhar o sinal' if pre['shortened'] > pre['drifted'] else 'o mercado não tem acompanhado o sinal'))
    strong = [s for s in segs if s['prob_above'] is not None and s['n'] >= HINT_AT and (s['prob_above'] >= 0.95 or s['prob_above'] <= 0.05)]
    for s in strong[:3]:
        out.append('%s, %s = %s: %d em %d (%s contra %s necessários). Indício %s.'
                   % (s['family'], s['dimension'].lower(), s['value'], s['hits'], s['n'], pct(s['hit_rate']), pct(s['break_even']),
                      'positivo' if s['prob_above'] >= 0.95 else 'negativo'))
    for r in regime or ():
        if r['state'] in ('piorou', 'melhorou'):
            out.append('Mudança de comportamento em %s: nos últimos %d resultados o acerto foi %s, contra %s antes (%s).'
                       % (LABELS.get(r['type'], r['type']), r['recent']['n'], pct(r['recent']['hit_rate']), pct(r['before']['hit_rate']), r['state']))
    if tested:
        out.append('Foram comparados %d segmentos; com tantos cortes, alguns parecem bons ou maus só por acaso. Um segmento só conta depois de se repetir em dados novos e de chegar a %d resultados.'
                   % (tested, min_settled))
    if not out:
        out.append('Ainda não há resultados suficientes para interpretar.')
    return out


def build(signals, bets, accuracy, min_settled):
    for k, g in accuracy.items():
        h, m = g.get('vote_hits', g.get('eff_hits', g['hits'])), g.get('vote_misses', g.get('eff_misses', g['misses']))
        be = g.get('vote_break_even') or g['break_even']
        g.update(evidence(h, m, be))
        g.update(posterior(h, m, be))
    segs, tested = segments(signals)
    move, calib, luck = price_move(signals), calibration(signals), luck_and_risk(bets)
    reg = regime(signals)
    return {'regime': reg, 'bot_confidence': bot_confidence(signals), 'next_goal': next_goal(signals), 'segments': segs[:40], 'segments_tested': tested, 'price_move': move, 'calibration': calib, 'luck': luck,
            'narrative': narrative(accuracy, segs, tested, move, calib, luck, min_settled, reg),
            'method': {'prior_weight': PRIOR_WEIGHT, 'odds_loss': ODDS_LOSS, 'one_vote_per_match': True, 'min_segment': MIN_SEGMENT, 'hint_at': HINT_AT}}
