"""«Motor de sinais», segunda parte: procurar o sinal certo para apostar e avisar quando a vantagem passar no teste (25/12/2026).

scripts/motor_sinais.py aposta sempre no sentido do sinal e serve de comparação. Aqui há dois métodos. Cada jogo leva no
máximo uma aposta simulada, de um só método, e por isso nunca há apostas nos dois lados.

«preco»: cruza o sinal com o movimento de cada odd (última hora e desde a primeira fotografia), a hora do jogo e o sentido
do sinal, e prevê a probabilidade ao fecho. Vê 1X2, handicap, golos e golos por equipa, até 0,5 da linha principal. Aposta
se a odd de agora paga mais do que a probabilidade prevista. A odd mínima é o inverso dessa probabilidade: serve para
comparar com outra casa. Os pesos vêm do histórico e não mudam durante o teste.

«resultados»: em cada sinal guarda o preço de cerca de 25 apostas (a favor, ao contrário, dupla hipótese, empate, mais e
menos golos, golos de cada equipa) e soma os acertos por sinal. Nos sinais de golos, «a» é o favorito e «b» o adversário;
nos de resultado, «a» é o lado do sinal. Escolher logo a que mais acertou em sinais iguais foi ensaiado (8 a 25/12: 1434
apostas, ROI -3,3 %, CLV igual ao de um mercado parado). Por isso uma aposta destas só se faz depois de provada: acerto
acima do que a Pinnacle dava, descontado o número de comparações (Bonferroni, 1 %), lucro, e a mesma diferença positiva
em 30 ou mais jogos novos.

Vantagem apanhada: no método do preço, 100 ou mais apostas com fecho, CLV médio acima de zero por mais de 2,8 erros-padrão,
50 ou mais resultados e lucro; nos resultados, uma aposta provada. Nessa altura sai um aviso no Telegram e, daí em diante,
cada aposta nova do método. Quando a condição deixa de se cumprir (no preço, CLV das últimas 100 não positivo), sai outro
aviso e as apostas deixam de ser enviadas. O 2,8 conta com a verificação repetida: se o CLV verdadeiro for zero, o aviso
falso sai em cerca de 4 % dos casos até às 3000 apostas (simulação).

Corre dentro de scripts/pinnapi_live.py. Não aposta dinheiro e não altera outras regras.

Refazer o histórico (scripts/motor_ideias_historico.json: somas, pesos e ensaios; sem odds em bruto):
python3 scripts/motor_ideias.py ESTADO.json SAIDA.json [SERIES.json|SERIES.jsonl.gz ...]
"""
import datetime as dt
import gzip
import html
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

import alerta_quedas_multiplas as quedas
import markets as mkt
import motor_sinais as motor
import odds_signal_engine as engine
import pinnacle_drops as pd

BOX = 'motor_ideias'
RULES = 1                               # subir se mudar a escolha: a medição das escolhas recomeça
HISTORY = Path(__file__).with_name('motor_ideias_historico.json')
MIN_N = 50                              # jogos do mesmo sinal para uma aposta ser candidata
WEIGHT = 100                            # jogos fictícios sem desvio, para não acreditar em amostras pequenas
PROOF, PROOF_NEW = 0.01, 30             # risco de uma aposta parecer provada por acaso; jogos novos para confirmar
ODDS = (1.30, 2.50)
SHOW_N = 30                             # abaixo disto a aposta não aparece na página
GIVE_UP = dt.timedelta(days=10)         # sem resultado ao fim deste prazo, o sinal não conta
PAGE = 50
PRICE, RESULTS = 'preco', 'resultados'
NAMES = {PRICE: 'pelo preço', RESULTS: 'pelos resultados'}
PRICE_ODDS = (1.25, 6.0)
HOUR = dt.timedelta(minutes=62)         # «última hora», com folga para a recolha de 20 em 20 min
NEAR_H, FAR_H = 2, 8                    # o peso dos movimentos muda perto e longe do jogo
RIDGE, CLIP = 300.0, 0.12               # encolhimento dos pesos; tecto do movimento usado para os aprender
EDGE_N, EDGE_SETTLED, EDGE_Z = 100, 50, 2.8
RESULT = (engine.HOME, engine.AWAY)
WIN = {'home': ('ml|home', 'ah|-0.5|home'), 'away': ('ml|away', 'ah|0.5|away')}     # a chave ah leva a linha da casa
NET = {'home': 'ah|0.5|home', 'away': 'ah|-0.5|away'}
BY2 = {'home': 'ah|-1.5|home', 'away': 'ah|1.5|away'}


def menu(direction, quote):
    """{aposta: (chave, odd, probabilidade justa)} com o que a Pinnacle oferece agora; quote(chave) -> (odd, justa)."""
    out = {}

    def add(idea, *keys):
        for key in keys:
            odd, fair = quote(key)
            if odd and fair:
                out[idea] = (key, odd, fair)
                return
    for line in ('1.5', '2.5', '3.5', '4.5'):
        add('mais_' + line, 'tot|%s|over' % line)
        add('menos_' + line, 'tot|%s|under' % line)
    add('empate', 'ml|draw')
    if direction in RESULT:
        side = direction.lower()
    else:
        fair = {s: max([quote(k)[1] or 0 for k in WIN[s]]) for s in WIN}
        if fair['home'] == fair['away']:
            return out
        side = max(fair, key=fair.get)
    for who, team in (('a', side), ('b', 'away' if side == 'home' else 'home')):
        add(who + '_vence', *WIN[team])
        add(who + '_rede', NET[team])
        add(who + '_por2', BY2[team])
        for line in ('0.5', '1.5', '2.5'):
            add('%s_mais_%s' % (who, line), 'tt|%s|%s|over' % (team, line))
        for line in ('0.5', '1.5'):
            add('%s_menos_%s' % (who, line), 'tt|%s|%s|under' % (team, line))
    return out


def describe(idea, direction):
    """(nome em português, 'favor' | 'contra' | None) da aposta face ao sentido do sinal."""
    if idea == 'empate':
        return 'Empate', None
    parts = idea.split('_')
    if parts[0] in ('mais', 'menos'):
        text = '%s de %s' % (parts[0].capitalize(), parts[1].replace('.', ','))
        if direction in RESULT:
            return text, None
        return text, 'favor' if (parts[0] == 'mais') == (direction == engine.OVER) else 'contra'
    if direction in RESULT:
        team = 'Casa' if (parts[0] == 'a') == (direction == engine.HOME) else 'Fora'
        side = 'favor' if parts[0] == 'a' else 'contra'
    else:
        team, side = 'Favorito' if parts[0] == 'a' else 'Não favorito', None
    if parts[1] in ('mais', 'menos'):
        return '%s marca %s de %s' % (team, parts[1], parts[2].replace('.', ',')), None
    return '%s %s' % (team, {'vence': 'vence', 'rede': 'não perde', 'por2': 'vence por 2 ou mais'}[parts[1]]), side


def _add(counts, ideas, ft):
    """Soma o resultado de um sinal: [jogos, acertos, soma da justa, variância, unidades, soma das odds] por aposta."""
    for idea, (key, odd, fair) in ideas.items():
        units = mkt.settle(key, odd, *ft)
        c = counts.setdefault(idea, [0, 0, 0.0, 0.0, 0.0, 0.0])
        for i, x in enumerate((1, int(units > 0), fair, fair * (1 - fair), units, odd)):
            c[i] = round(c[i] + x, 4)


def _merge(*tables):
    out = {}
    for table in tables:
        for group, ideas in table.items():
            for idea, c in ideas.items():
                old = out.setdefault(group, {}).get(idea) or [0] * 6
                out[group][idea] = [round(a + b, 4) for a, b in zip(old, c)]
    return out


def choose(ideas, counts, proven):
    """(aposta, probabilidade estimada) da aposta provada que mais deve acertar, ou None."""
    best = None
    for idea in proven:
        if idea not in ideas:
            continue
        _, odd, fair = ideas[idea]
        c = counts[idea]
        p = min(0.98, fair + (c[1] - c[2]) / (c[0] + WEIGHT))
        if ODDS[0] <= odd <= ODDS[1] and odd * p > 1 and (best is None or p > best[1]):
            best = (idea, round(p, 4))
    return best


def _cut(ev, until):
    """O jogo tal como se via em `until` (nada do que apareceu depois)."""
    return dict(ev, gone={}, mk={k: x for k, rows in (ev.get('mk') or {}).items() if (x := [r for r in rows if pd.utc(r[0]) <= until])})


def _quoter(ev, kickoff):
    card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))
    return card, lambda key: motor._quote(ev, card, key)


def _toward(key, direction):
    """1 se a seleção vai no sentido do sinal, -1 se vai contra, 0 se não se aplica."""
    m = mkt.parse(key)
    if direction in RESULT:
        if m['type'] in ('ml', 'ah'):
            return 0 if m['side'] == 'draw' else 1 if m['side'] == direction.lower() else -1
        return (1 if (m['team'] == direction.lower()) == (m['side'] == 'over') else -1) if m['type'] == 'tt' else 0
    return (1 if (m['side'] == 'over') == (direction == engine.OVER) else -1) if m['type'] in ('tot', 'tt') else 0


def price_rows(ev, kickoff, now, direction, quote, card):
    """[(chave, odd, justa, variáveis)] das seleções até 0,5 da linha principal de cada mercado."""
    first = min((pd.utc(rows[0][0]) for rows in ev['mk'].values() if rows), default=now)
    before = [_quoter(_cut(ev, t), kickoff)[1] for t in (now - HOUR, first)]
    hours = (kickoff - now).total_seconds() / 3600
    keys = [k for k in card if k.startswith('ml|')]
    for prefix, sides in (('ah', ('home', 'away')), ('tot', ('over', 'under')), ('tt|home', ('over', 'under')), ('tt|away', ('over', 'under'))):
        main = mkt.main_line(card, prefix, sides)
        if main is not None:
            keys += [k for k in card if k.startswith(prefix + '|') and abs(mkt.parse(k)['line'] - float(main)) <= 0.5]
    out = []
    for key in sorted(keys):
        odd, fair = quote(key)
        if not odd or not fair or not PRICE_ODDS[0] <= odd <= PRICE_ODDS[1]:
            continue
        hour, total = [fair - (q(key)[1] or fair) for q in before]
        x = [hour, total, fair - 0.5, 0.01 * _toward(key, direction)]
        x += [v * on for on in (hours < NEAR_H, hours > FAR_H) for v in (hour, total)]
        out.append((key, odd, fair, x))
    return out


def choose_price(rows, weights):
    """(chave, odd, justa, probabilidade prevista) com mais valor, ou None se nenhuma odd paga a previsão."""
    best = None
    for key, odd, fair, x in rows:
        p = min(0.98, max(0.02, fair + sum(a * b for a, b in zip(weights, x))))
        if odd * p > 1 and (best is None or odd * p > best[1] * best[3]):
            best = (key, odd, fair, round(p, 4))
    return best


def limit(table):
    """Quantos desvios-padrão tem de ter uma aposta para estar acima do acaso, com tantas comparadas."""
    n = sum(c[0] >= MIN_N for ideas in table.values() for c in ideas.values())
    return NormalDist().inv_cdf(1 - PROOF / max(1, n))


def above(c, cut):
    return c[0] >= MIN_N and c[3] > 0 and (c[1] - c[2]) / math.sqrt(c[3]) >= cut


def proofs(table, new):
    """{sinal: [apostas provadas]}: acima do acaso, com lucro e confirmadas nos jogos novos."""
    cut, out = limit(table), {}
    for group, ideas in table.items():
        for idea, c in ideas.items():
            live = (new.get(group) or {}).get(idea) or [0, 0, 0.0]
            if above(c, cut) and c[4] > 0 and live[0] >= PROOF_NEW and live[1] > live[2]:
                out.setdefault(group, []).append(idea)
    return out


def history():
    return json.loads(HISTORY.read_text(encoding='utf-8'))


def _settle(box, games, now):
    for ident, sig in list(box['pending'].items()):
        kickoff = pd.utc(sig['kickoff'])
        ft = quedas._score(games.get(sig['eid'])) if kickoff and kickoff <= now else None
        if ft:
            _add(box['counts'].setdefault('%s|%s' % (sig['state'], sig['direction']), {}), sig['menu'], ft)
        if ft or not kickoff or now - kickoff > GIVE_UP:
            del box['pending'][ident]


def _bet(eid, ev, signal, how, key, odd, fair, p, name, side, now):
    return {'eid': eid, 'rules': RULES, 'how': how, 'state': signal.state, 'direction': signal.direction, 'key': key, 'name': name,
            'side': side, 'odd': odd, 'fair': fair, 'p': p, 'close_odd': odd, 'close_fair': fair, 'at': pd.iso(now), 'status': None,
            'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league')}


def register(state, now):
    """Em cada recolha: soma os resultados que chegaram, guarda os sinais novos e escolhe no máximo uma aposta por jogo."""
    box = state.setdefault(BOX, {})
    box.setdefault('since', pd.iso(now))
    for name in ('pending', 'counts', 'bets', 'edge'):
        box.setdefault(name, {})
    _settle(box, state.get('games') or {}, now)
    cut = now - dt.timedelta(days=motor.KEEP_DAYS)
    box['bets'] = bets = {i: b for i, b in box['bets'].items() if b['rules'] == RULES and (pd.utc(b['kickoff']) or now) >= cut}
    past = history()
    known = _merge(past['counts'], box['counts'])
    proven = proofs(known, box['counts'])
    for eid, ev in (state.get('events') or {}).items():
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('last_seen'))
        if not kickoff or kickoff <= now or not seen or now - seen > motor.FRESH:
            continue
        card, quote = _quoter(ev, kickoff)
        bet = bets.get(eid)
        if bet:
            bet['kickoff'] = ev.get('starts')
            bet['close_odd'], bet['close_fair'] = quote(bet['key'])
        signal = motor.classify_game(ev, kickoff, now)
        if not signal or signal.state == engine.IGNORE or not signal.direction:
            continue
        group = '%s|%s' % (signal.state, signal.direction)
        ident, ideas = '%s|%s' % (eid, group), None
        if ident in box['pending']:
            box['pending'][ident]['kickoff'] = ev.get('starts')
        else:
            ideas = menu(signal.direction, quote)
            if ideas:
                box['pending'][ident] = {'eid': eid, 'state': signal.state, 'direction': signal.direction, 'at': pd.iso(now),
                                         'kickoff': ev.get('starts'), 'menu': ideas}
        if bet:
            continue
        best = choose_price(price_rows(ev, kickoff, now, signal.direction, quote, card), past['weights'])
        if best:
            side = {1: 'favor', -1: 'contra'}.get(_toward(best[0], signal.direction))
            bets[eid] = _bet(eid, ev, signal, PRICE, *best, motor.label(best[0]), side, now)
            continue
        best = choose(ideas or {}, known.get(group) or {}, proven.get(group) or [])
        if best:
            bets[eid] = _bet(eid, ev, signal, RESULTS, *ideas[best[0]], best[1], *describe(best[0], signal.direction), now)
    return box


def bet_games(state):
    """Jogos com aposta escolhida (a liquidação procura-os logo a seguir aos jogos com alerta)."""
    return set((state.get(BOX) or {}).get('bets') or {})


def _mean(values):
    return round(sum(values) / len(values), 4) if values else None


def _score(bets):
    """Balanço de uma lista de apostas já com `units` (None sem resultado), `fair`, `odd` e `clv`."""
    done = [b for b in bets if b['units'] is not None]
    units, clv = [b['units'] for b in done], [b for b in bets if b.get('clv') is not None]
    return {'bets': len(bets), 'settled': len(done), 'hits': sum(u > 0 for u in units), 'fair': _mean([b['fair'] for b in done]),
            'odd': _mean([b['odd'] for b in done]), 'units': round(sum(units), 2) if done else None, 'roi': _mean(units),
            'roi_ci': motor._interval(units), 'clv': _mean([b['clv'] for b in clv]), 'clv_n': len(clv),
            'clv_still': _mean([b['odd'] * b['fair'] - 1 for b in clv])}


def _rows(state, now):
    """Apostas da regra atual com resultado, lucro e CLV, por hora de início."""
    box, games, rows = state.get(BOX) or {}, state.get('games') or {}, []
    for bet in (box.get('bets') or {}).values():
        kickoff = pd.utc(bet['kickoff'])
        if not kickoff or bet['rules'] != RULES:
            continue
        started = kickoff <= now
        ft, close = quedas._score(games.get(bet['eid'])) if started else None, bet.get('close_fair')
        rows.append(dict(bet, started=started, ft=ft, units=mkt.settle(bet['key'], bet['odd'], *ft) if ft else None,
                         clv=round(bet['odd'] * close - 1, 4) if started and close else None))
    return sorted(rows, key=lambda r: (r['kickoff'], r['eid']))


def edge(rows, open_now=False):
    """True se o método tem vantagem demonstrada. Depois de aberta, mantém-se enquanto as últimas EDGE_N tiverem CLV positivo."""
    clv = [r['clv'] for r in rows if r['clv'] is not None]
    units = [r['units'] for r in rows if r['units'] is not None]
    if len(clv) < EDGE_N or sum(clv[-EDGE_N:]) <= 0:
        return False
    if open_now:
        return True
    mean = sum(clv) / len(clv)
    error = math.sqrt(sum((c - mean) ** 2 for c in clv) / (len(clv) - 1) / len(clv))
    return mean > EDGE_Z * error and len(units) >= EDGE_SETTLED and sum(units) > 0


def _pt(x, digits=0, sign=False):
    return (('%+.*f' if sign else '%.*f') % (digits, x)).replace('.', ',')


def edge_message(how, opened, score, found=()):
    if not opened:
        return '<b>Motor de sinais: vantagem perdida</b>\nMétodo %s. Deixo de enviar as apostas.' % NAMES[how]
    if how == PRICE:
        lines = ['%d apostas simuladas · acertou %s %% (a Pinnacle dava %s %%)' % (
            score['bets'], _pt(100 * score['hits'] / score['settled']), _pt(100 * score['fair'])),
            'CLV %s %% · ROI %s %%' % (_pt(100 * score['clv'], 1, True), _pt(100 * score['roi'], 1, True))]
    else:
        lines = ['%s → %s: acertou %d de %d (a Pinnacle dava %s %%)' % (signal_name(group), describe(idea, group.split('|')[1])[0],
                                                                       c[1], c[0], _pt(100 * c[2] / c[0])) for group, idea, c in found]
    return '\n'.join(['<b>Motor de sinais: vantagem apanhada</b>', 'Método %s' % NAMES[how]] + lines + ['A partir de agora envio cada aposta nova.'])


def signal_name(group):
    state, direction = group.split('|')
    return '%s, %s' % ({engine.CONFIRMED_3_3: 'Confirmado 3/3', engine.CONFIRMED_2_3: 'Confirmado 2/3', engine.REVERSAL: 'Reversão',
                        engine.SINGLE_PULSE: 'Pulso único'}[state],
                       {engine.HOME: 'para casa', engine.AWAY: 'para fora', engine.OVER: 'mais golos', engine.UNDER: 'menos golos'}[direction])


def bet_message(bet, now):
    start = pd.utc(bet['kickoff']).astimezone(quedas.LISBOA)
    day = '' if start.date() == now.astimezone(quedas.LISBOA).date() else start.strftime('%d/%m ')
    return '<b>Motor de sinais: aposta</b>\n<b>%s – %s</b> · %s%s\n%s a %s\nNão apostar abaixo de %s' % (
        html.escape(str(bet['home'])), html.escape(str(bet['away'])), day, start.strftime('%H:%M'), html.escape(bet['name']),
        _pt(bet['odd'], 2), _pt(math.ceil(100 / bet['p']) / 100, 2))


def notify(state, now, send):
    """Regista a recolha e avisa: vantagem apanhada ou perdida, e as apostas dos métodos com vantagem. -> entregues."""
    box, n = register(state, now), 0
    rows, known = _rows(state, now), _merge(history()['counts'], box['counts'])
    found = [(group, idea, known[group][idea]) for group, ideas in sorted(proofs(known, box['counts']).items()) for idea in ideas]
    for how in (PRICE, RESULTS):
        mine = [r for r in rows if r['how'] == how]
        old = box['edge'].get(how) or {}
        opened = edge(mine, bool(old.get('open'))) if how == PRICE else bool(found)
        if opened != bool(old.get('open')):
            old = box['edge'][how] = {'open': opened, 'at': pd.iso(now), 'status': None}
        if old and old['status'] in (None, 'falhou'):
            old['status'] = send(edge_message(how, old['open'], _score(mine), found))
            n += old['status'] == 'entregue'
        for bet in box['bets'].values() if opened else ():
            if bet['how'] == how and bet['status'] in (None, 'falhou') and bet['at'] >= old['at'] and pd.utc(bet['kickoff']) > now:
                bet['status'] = send(bet_message(bet, now))
                n += bet['status'] == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real; um 'falhou' volta a tentar enquanto não começar."""
    box = state.get(BOX) or {}
    for item in list((box.get('edge') or {}).values()) + list((box.get('bets') or {}).values()):
        if item.get('status') == mark:
            item['status'] = result
            return


def _groups(past, new):
    table = _merge(past, new)
    cut, out = limit(table), []
    for state in motor.STATES:
        for direction in (engine.HOME, engine.AWAY, engine.OVER, engine.UNDER):
            group = '%s|%s' % (state, direction)
            rows = []
            for idea, c in (table.get(group) or {}).items():
                n, hits, fair, _, units, odds = c
                if n < SHOW_N:
                    continue
                name, side = describe(idea, direction)
                live = (new.get(group) or {}).get(idea) or [0, 0]
                rows.append({'name': name, 'side': side, 'n': int(n), 'hit': round(hits / n, 4), 'fair': round(fair / n, 4),
                             'odd': round(odds / n, 2), 'roi': round(units / n, 4), 'new_n': int(live[0]), 'new_hits': int(live[1]),
                             'above': above(c, cut)})
            if rows:
                rows.sort(key=lambda r: (-r['hit'], r['name']))
                out.append({'state': state, 'direction': direction, 'n': max(r['n'] for r in rows), 'ideas': rows})
    return out


def public(state, now):
    box, past = state.get(BOX) or {}, history()
    rows = _rows(state, now)
    waiting, gone = [r for r in rows if not r['started']], [r for r in rows if r['started']][::-1]
    groups = _groups(past['counts'], box.get('counts') or {})
    methods = []
    for how in (PRICE, RESULTS):
        methods.append(dict(_score([r for r in rows if r['how'] == how]), how=how, trial=past['trial'] if how == PRICE else None,
                            edge=bool(((box.get('edge') or {}).get(how) or {}).get('open'))))
    return {'since': box.get('since'), 'rules': RULES, 'history': {k: past[k] for k in ('from', 'to', 'games', 'settled')}, 'edge_n': EDGE_N,
            'compared': sum(r['n'] >= MIN_N for g in groups for r in g['ideas']), 'above': sum(r['above'] for g in groups for r in g['ideas']),
            'groups': groups, 'methods': methods, 'open_total': len(waiting), 'open': waiting[:PAGE],
            'past_total': len(gone), 'past': gone[:PAGE]}


# ------------------------------------------------------------------------------------------------ histórico
def replay(ev):
    """(sinais, momentos) de um jogo já fechado, só com o que se via em cada recolha.

    sinais: o primeiro de cada estado e sentido, com o menu de apostas. momentos: as linhas do método do preço em todas as
    recolhas com sinal, com a probabilidade ao fecho."""
    kickoff, seen, signals, moments = pd.utc(ev.get('starts')), set(), [], []
    stamps = {r[0] for rows in (ev.get('mk') or {}).values() for r in rows[1:]}
    final = _quoter(dict(ev, gone={}), kickoff)[1] if kickoff else None
    for stamp in sorted(s for s in stamps if kickoff and pd.utc(s) < kickoff):
        now = pd.utc(stamp)
        view = dict(_cut(ev, now), gone={k: t for k, t in (ev.get('gone') or {}).items() if t and t <= stamp})
        signal = motor.classify_game(view, kickoff, now)
        if not signal or signal.state == engine.IGNORE or not signal.direction:
            continue
        card, quote = _quoter(view, kickoff)
        if (signal.state, signal.direction) not in seen:
            seen.add((signal.state, signal.direction))
            signals.append((stamp, '%s|%s' % (signal.state, signal.direction), menu(signal.direction, quote)))
        rows = [r + (final(r[0])[1],) for r in price_rows(view, kickoff, now, signal.direction, quote, card)]
        moments.append((stamp, [r for r in rows if r[4]]))
    return signals, moments


class Fit:
    """Regressão com encolhimento (ridge, sem constante) do movimento até ao fecho, acumulada dia a dia."""

    def __init__(self, size=8):
        self.n, self.xx, self.xy = 0, [[0.0] * size for _ in range(size)], [0.0] * size
        self.s1, self.s2 = [0.0] * size, [0.0] * size

    def add(self, moments):
        rows = [r for _, rows in moments for r in rows]
        w = 1 / math.sqrt(len(rows)) if rows else 0             # um jogo com muitas recolhas não pode mandar no resultado
        for _, _, fair, x, close in rows:
            y = max(-CLIP, min(CLIP, close - fair))
            self.n += 1
            for i, a in enumerate(x):
                self.s1[i] += a
                self.s2[i] += a * a
                self.xy[i] += w * a * y
                line = self.xx[i]
                for j, b in enumerate(x):
                    line[j] += w * a * b

    def weights(self):
        size = len(self.xy)
        if not self.n:
            return [0.0] * size
        var = [max(1e-12, self.s2[i] / self.n - (self.s1[i] / self.n) ** 2) for i in range(size)]
        m = [self.xx[i][:] + [self.xy[i]] for i in range(size)]
        for i in range(size):
            m[i][i] += RIDGE * var[i]
        for i in range(size):                                   # eliminação de Gauss; a matriz é definida positiva
            for k in range(size):
                if k != i:
                    f = m[k][i] / m[i][i]
                    m[k] = [a - f * b for a, b in zip(m[k], m[i])]
        return [round(m[i][size] / m[i][i], 6) for i in range(size)]


def build_history(events, games, warm=5):
    """Somas por sinal, pesos do preço e ensaio dia a dia do método do preço (cada dia só conhece os anteriores)."""
    days = {}
    for eid, ev in events.items():
        signals, moments = replay(ev)
        if signals:
            days.setdefault(ev['starts'][:10], []).append((eid, signals, moments, quedas._score(games.get(eid))))
    counts, fit, trial = {}, Fit(), []
    for i, day in enumerate(sorted(days)):
        weights = fit.weights()
        for _, _, moments, ft in days[day] if i >= warm else ():
            for _, rows in moments:
                best = choose_price([r[:4] for r in rows], weights)
                if best:
                    key, odd, fair, _ = best
                    close = next(r[4] for r in rows if r[0] == key)
                    trial.append({'odd': odd, 'fair': fair, 'units': mkt.settle(key, odd, *ft) if ft else None, 'clv': round(odd * close - 1, 4)})
                    break
        for _, signals, moments, ft in days[day]:
            fit.add(moments)
            for _, group, ideas in signals if ft else ():
                _add(counts.setdefault(group, {}), ideas, ft)
    return {'from': min(days), 'to': max(days), 'games': sum(map(len, days.values())),
            'settled': sum(1 for rows in days.values() for r in rows if r[3]), 'weights': fit.weights(), 'trial': _score(trial),
            'counts': counts}


def _events(path):
    if path.endswith('.gz'):
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            return {e['event_id']: e for e in map(json.loads, f)}
    return json.loads(Path(path).read_text(encoding='utf-8'))['events']


def main(argv):
    state = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    limit_ = pd.utc(max(r[-1][0] for e in state['events'].values() for r in (e.get('mk') or {}).values() if r))   # só jogos já começados
    events, last = {}, lambda e: max((rows[-1][0] for rows in (e.get('mk') or {}).values() if rows), default='')
    for source in [state['events']] + [_events(p) for p in argv[2:]]:
        for eid, ev in source.items():
            if eid not in events or last(ev) > last(events[eid]):
                events[eid] = ev
    out = build_history({e: v for e, v in events.items() if v.get('mk') and (pd.utc(v.get('starts')) or limit_) <= limit_}, state['games'])
    Path(argv[1]).write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'counts'}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1:])
