"""Cérebro dos drops — procura padrões lucrativos nos movimentos de odds da Pinnacle, com disciplina estatística.

Foco (pedido do Nuno, que aposta em múltiplas): ACERTO do resultado num mercado, mesmo que o sinal venha de outro
mercado. Mas o acerto só conta se for MAIOR do que a probabilidade que a própria Pinnacle dá a essa aposta no momento
(sem margem): um Over 1,5 que acerta 75 % não vale nada se a Pinnacle já lhe dava 78 %. Por isso cada hipótese é medida
por acerto real − probabilidade implícita (vantagem), com o teste binomial z = Σ(acerto − p) / √Σ p(1 − p).
Numa múltipla, cada perna com vantagem multiplica-a; a CLV fica só como informação.

Momentos de decisão: 6 h e 2 h antes do início. Só se usa o que se sabia nesse momento.
  Variáveis (pontos percentuais de probabilidade sem margem): movimento desde a abertura (24 h) e, às 2 h, também entre
  as 6 h e as 2 h, nas linhas principais de golos, handicap, 1X2 e golos por equipa; mudança da linha principal de golos
  e de handicap; nível (força do favorito, probabilidade do Over principal).
  Apostas (11): Over/Under principal, 1/X/2, handicap principal casa/fora, golos de cada equipa Over/Under — ao preço
  da Pinnacle no momento de decisão.
  Alvo: acertou (1/0; meia vitória conta como acerto, devolução fica de fora) contra a probabilidade implícita no
  momento; CLV e lucro ao preço do momento ao lado.

Hipótese = condição (uma variável numa cauda, ou duas em conjunto) × aposta × momento. Milhares de hipóteses, por isso:
  1. Descoberta nos 60 % de jogos (com resultado) mais antigos: ficam as 25 melhores (z > 0, n >= 25).
  2. Confirmação nos 40 % mais recentes, que não serviram para escolher: vantagem > 0, Holm a 5 % entre as 25 e
     permutação (1000 baralhações do par variáveis/resultado, máximo do z das 25) a 5 %.
  3. Ao vivo: cada padrão confirmado gera apostas; depois de 30 com resultado, se o acerto não ficar acima do
     implícito (z <= 0), é despromovido e não volta. É a única prova que não depende de nada do passado.
Telegram: só padrões confirmados e não despromovidos (nível "aposta"). Nada disto garante lucro.
"""
import datetime as dt
import math
import random

import markets as mkt
import pinnacle_drops as pd

DECISIONS = {'6h': {'at': 'p6', 'window_min': (360, 395), 'cov': 6},     # janela logo ANTES da marca: o preço p6/p2
             '2h': {'at': 'p2', 'window_min': (120, 155), 'cov': 2}}     # é então o preço atual
FIXED_TOT = ('1.5', '2.5', '3.5')
BETS = ('o15_over', 'o15_under', 'o25_over', 'o25_under', 'o35_over', 'o35_under', 'ml_home', 'ml_draw', 'ml_away', 'ah_home', 'ah_away',
        'tth_over', 'tth_under', 'tta_over', 'tta_under')
SHIFT_FEATURES = ('tot', 'ah', 'ml_home', 'ml_away', 'ml_draw', 'tth', 'tta')
MIN_GAMES = 60                  # jogos com o momento de decisão disponível antes de começar
DISC_SHARE = 0.6
N_DISC, N_HOLD = 25, 15
TOP_K = 25
ALPHA = 0.05
N_PERM = 1000
FWD_MIN, FWD_DEMOTE = 30, 0.0
LABEL = {'tot': 'Over principal', 'ah': 'handicap casa', 'ml_home': '1 (casa)', 'ml_away': '2 (fora)',
         'ml_draw': 'X (empate)', 'tth': 'Over golos casa', 'tta': 'Over golos fora'}
BET_LABEL = {'o15_over': 'Over 1,5', 'o15_under': 'Under 1,5', 'o25_over': 'Over 2,5', 'o25_under': 'Under 2,5',
             'o35_over': 'Over 3,5', 'o35_under': 'Under 3,5', 'tot_over': 'Over {L}', 'tot_under': 'Under {L}', 'ml_home': '1 (casa)', 'ml_draw': 'X (empate)',
             'ml_away': '2 (fora)', 'ah_home': 'Handicap casa {L}', 'ah_away': 'Handicap fora {L}',
             'tth_over': 'Casa Over {L} golos', 'tth_under': 'Casa Under {L} golos',
             'tta_over': 'Fora Over {L} golos', 'tta_under': 'Fora Under {L} golos'}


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


def price(card, key, when):
    v = (card.get(key) or {}).get(when)
    return v if v and v > 1 else None


def fair(card, key, when):
    """Probabilidade sem margem da seleção no instante `when` (par contrário; 1X2 normalizado nos três)."""
    p = price(card, key, when)
    if not p:
        return None
    if key.startswith('ml|'):
        ps = [price(card, 'ml|' + s, when) for s in ('home', 'draw', 'away')]
        if not all(ps):
            return None
        return (1 / p) / sum(1 / x for x in ps)
    q = price(card, mkt.opposite(key), when)
    return (1 / p) / (1 / p + 1 / q) if q else None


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
    return f, keys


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


def conditions(rows):
    """Condições simples com limiares tirados SÓ das linhas dadas (o conjunto de descoberta)."""
    out = []
    names = sorted({k for r in rows for k in r['f']})
    for name in names:
        xs = [r['f'][name] for r in rows if r['f'].get(name) is not None]
        if len(xs) < N_DISC:
            continue
        if name.startswith('linha_'):
            out += [{'id': name + ':sobe', 'f': name, 'op': '>', 'thr': 0.0},
                    {'id': name + ':desce', 'f': name, 'op': '<', 'thr': 0.0}]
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
    return {'>': v > cond['thr'], '<': v < cond['thr'], '>=': v >= cond['thr'], '<=': v <= cond['thr']}[cond['op']]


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


def describe_cond(c):
    if c['f'].startswith('linha_'):
        return 'linha principal de %s %s' % ('golos' if c['f'] == 'linha_tot' else 'handicap', 'sobe' if c['op'] == '>' else 'desce')
    if c['f'] == 'margem':
        return 'margem da Pinnacle nos golos %s %s %%' % ('≥' if c['op'] == '>=' else '≤', ('%.1f' % c['thr']).replace('.', ','))
    if c['f'] in ('fav', 'over'):
        what = 'favorito com' if c['f'] == 'fav' else 'Over principal com'
        return '%s %s %s %% de probabilidade' % (what, '≥' if c['op'] == '>=' else '≤', ('%.0f' % c['thr']))
    name, start = c['f'].split('@')
    span = 'desde a abertura' if start == 'o' else 'entre 6 h e 2 h'
    sign = '+' if c['thr'] >= 0 else ''
    return '%s %s %s%s pp %s' % (LABEL[name], '≥' if c['op'] == '>=' else '≤', sign, ('%.1f' % c['thr']).replace('.', ','), span)


def describe(h):
    return '%s, %s → %s' % (h['decision'], ' e '.join(describe_cond(c) for c in h['conds']), BET_LABEL[h['bet']].format(L='(linha principal)').strip())


def evaluate(rows, conds, bet, perm=None):
    """Valores de ev das linhas que cumprem as condições e têm a aposta (perm: baralhação das variáveis)."""
    vals = []
    for i, r in enumerate(rows):
        f = rows[perm[i]]['f'] if perm else r['f']
        t = r['t'].get(bet)
        if t is not None and 'hit' in t and all(holds(c, f) for c in conds):
            vals.append((t['hit'], t['p']))
    return vals


def learn(games, now, rng=None):
    rng = rng or random.Random(20261208)
    out = {'at': pd.iso(now), 'decisions': {}}
    for decision in DECISIONS:
        rows = dataset(games, decision)
        info = {'games': len(rows), 'status': 'a recolher', 'need': MIN_GAMES}
        out['decisions'][decision] = info
        if len(rows) < MIN_GAMES:
            continue
        cut = int(len(rows) * DISC_SHARE)
        disc, hold = rows[:cut], rows[cut:]
        conds = conditions(disc)
        single = [[c] for c in conds]
        pairs = [[a, b] for i, a in enumerate(conds) for b in conds[i + 1:] if a['f'] != b['f']]
        cand = []
        masks = {}
        for combo in single + pairs:
            key = tuple(c['id'] for c in combo)
            m = [all(holds(c, r['f']) for c in combo) for r in disc]
            if sum(m) < N_DISC:
                continue
            masks[key] = m
            for bet in BETS:
                vals = [(r['t'][bet]['hit'], r['t'][bet]['p']) for r, ok in zip(disc, m)
                        if ok and bet in r['t'] and 'hit' in r['t'][bet]]
                s = stats(vals) if len(vals) >= N_DISC else None
                if s and s['mean'] > 0:
                    cand.append({'conds': combo, 'bet': bet, 'decision': decision, 'disc': s})
        cand.sort(key=lambda h: -h['disc']['t'])
        top = cand[:TOP_K]
        for h in top:
            h['hold'] = stats(evaluate(hold, h['conds'], h['bet'])) or {'n': len(evaluate(hold, h['conds'], h['bet'])), 'mean': None, 't': None}
            h['p'] = norm_sf(h['hold']['t']) if h['hold'].get('t') is not None and h['hold']['n'] >= N_HOLD else 1.0
            sel = [r['t'][h['bet']] for r in hold if h['bet'] in r['t'] and 'units' in r['t'][h['bet']]
                   and all(holds(c, r['f']) for c in h['conds'])]
            units = [t['units'] for t in sel]
            evs = [t['ev'] for t in sel if t.get('ev') is not None]
            h['hold_units'] = {'n': len(units), 'roi': round(sum(units) / len(units), 4) if units else None,
                               'odds': round(sum(t['price'] for t in sel) / len(sel), 3) if sel else None,
                               'clv': round(sum(evs) / len(evs), 4) if evs else None}
        # Holm entre as TOP_K
        order = sorted(range(len(top)), key=lambda i: top[i]['p'])
        holm_ok, stop = set(), False
        for rank, i in enumerate(order):
            if stop or top[i]['p'] > ALPHA / (len(top) - rank):
                stop = True
                continue
            holm_ok.add(i)
        # permutação: máximo do t na confirmação, com as variáveis baralhadas entre jogos
        obs = [h['hold']['t'] if h['hold'].get('t') is not None and h['hold']['n'] >= N_HOLD else -99 for h in top]
        max_null = []
        idx = list(range(len(hold)))
        for _ in range(N_PERM if top else 0):
            rng.shuffle(idx)
            best = -99
            for h in top:
                s = stats(evaluate(hold, h['conds'], h['bet'], perm=idx))
                if s and s['n'] >= N_HOLD:
                    best = max(best, s['t'])
            max_null.append(best)
        for i, h in enumerate(top):
            h['perm_p'] = round((1 + sum(1 for x in max_null if x >= obs[i])) / (1 + len(max_null)), 4) if max_null else 1.0
            h['confirmed'] = i in holm_ok and h['perm_p'] < ALPHA and (h['hold'].get('mean') or 0) > 0
            h['id'] = '%s|%s|%s' % (decision, '&'.join(c['id'] for c in h['conds']), h['bet'])
            h['text'] = describe(h)
            for part in ('disc', 'hold'):
                for k in ('mean', 't', 'hit', 'imp'):
                    if h[part].get(k) is not None:
                        h[part][k] = round(h[part][k], 4)
        info.update(status='a analisar', discovery=len(disc), holdout=len(hold), hypotheses=len(cand),
                    tested=len(masks) * len(BETS), top=top,
                    baseline={b: s_ for b in BETS for s_ in [stats([(r['t'][b]['hit'], r['t'][b]['p']) for r in rows
                                                                    if b in r['t'] and 'hit' in r['t'][b]])] if s_})
    return out


# ------------------------------------------------------------------------------------------ ao vivo

def active(state):
    """Padrões confirmados e não despromovidos (congelados no momento da confirmação)."""
    b = state.setdefault('brain', {})
    reg = b.setdefault('registry', {})
    for d in (b.get('learned') or {}).get('decisions', {}).values():
        for h in d.get('top') or []:
            if h.get('confirmed') and h['id'] not in reg:
                reg[h['id']] = {'id': h['id'], 'decision': h['decision'], 'conds': h['conds'], 'bet': h['bet'],
                                'text': h['text'], 'confirmed_at': b['learned']['at'], 'hold': h['hold'],
                                'perm_p': h['perm_p'], 'status': 'ativo'}
    return [r for r in reg.values() if r['status'] == 'ativo']


def decide(state, now, log=print):
    b = state.setdefault('brain', {})
    picks = b.setdefault('picks', {})
    pats = active(state)
    new = []
    for ev in state.get('events', {}).values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff:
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
                              'hold': p.get('hold'), 'ev_close': None, 'units': None, 'hit': None, 'telegram': 'pendente'}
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
        mine = [p for p in b.get('picks', {}).values() if p['pattern'] == r['id']]
        hv = [(p['hit'], p['fair_now']) for p in mine if p.get('hit') is not None]
        evs = [p['ev_close'] for p in mine if p['ev_close'] is not None]
        s_ = stats(hv)
        r['forward'] = {'n': len(hv), 'hit': round(s_['hit'], 4) if s_ else None, 'imp': round(s_['imp'], 4) if s_ else None,
                        'z': round(s_['t'], 3) if s_ else None, 'clv': round(sum(evs) / len(evs), 4) if evs else None}
        if r['status'] == 'ativo' and len(hv) >= FWD_MIN and s_ and s_['t'] <= FWD_DEMOTE:
            r['status'] = 'despromovido'
            r['demoted_at'] = pd.iso(pd.utc(max(p['decided_at'] for p in b['picks'].values() if p['pattern'] == r['id'])))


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
        b['learned'] = learn(merged, now)
        log('cérebro: ' + ', '.join('%s %d jogos (%s)' % (d, x['games'], x['status']) for d, x in b['learned']['decisions'].items()))
    decide(state, now, log)
    settle_forward(state)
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
        'Acerto na confirmação: %s (a Pinnacle dava %s)' % (
            ('%.0f %%' % (100 * (p.get('hold') or {}).get('hit', 0))), ('%.0f %%' % (100 * (p.get('fair_now') or 0)))),
        '',
        '<i>Só vale com odd igual ou melhor que esta. Medido depois contra o fecho da Pinnacle.</i>'])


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
    if sent:
        log('cérebro telegram: %d' % sent)
    return sent


def public(state):
    b = state.get('brain', {})
    learned = b.get('learned') or {}
    picks = sorted(b.get('picks', {}).values(), key=lambda p: p['kickoff'], reverse=True)
    done = [p for p in picks if p.get('ev_close') is not None]
    settled = [p for p in picks if p.get('units') is not None]
    hv = stats([(p['hit'], p['fair_now']) for p in picks if p.get('hit') is not None])
    return {'at': learned.get('at'), 'decisions': learned.get('decisions', {}),
            'registry': sorted(b.get('registry', {}).values(), key=lambda r: r['confirmed_at'], reverse=True),
            'picks': picks[:100],
            'follow': {'picks': len(picks), 'clv_n': len(done),
                       'clv': round(sum(p['ev_close'] for p in done) / len(done), 4) if done else None,
                       'settled': len(settled), 'units': round(sum(p['units'] for p in settled), 3),
                       'roi': round(sum(p['units'] for p in settled) / len(settled), 4) if settled else None,
                       'hit': round(hv['hit'], 4) if hv else None, 'imp': round(hv['imp'], 4) if hv else None},
            'method': {'min_games': MIN_GAMES, 'disc_share': DISC_SHARE, 'top_k': TOP_K, 'alpha': ALPHA,
                       'n_perm': N_PERM, 'n_disc': N_DISC, 'n_hold': N_HOLD, 'fwd_min': FWD_MIN}}
