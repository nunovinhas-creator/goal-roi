"""«Motor de sinais», segunda parte: comparar várias apostas para o mesmo sinal e escolher uma (25/12/2026).

scripts/motor_sinais.py aposta sempre no sentido do sinal. Aqui, quando um jogo entra num estado (3/3, 2/3, reversão,
pulso único) num sentido (casa, fora, mais ou menos golos), guarda-se o preço de cerca de 25 apostas possíveis: a favor,
ao contrário, dupla hipótese, empate, mais e menos golos, golos de cada equipa. Com o resultado, cada uma soma acertos
na tabela do seu sinal. Nos sinais de golos, «a» é o favorito e «b» o adversário; nos de resultado, «a» é o lado do sinal.

A tabela parte do histórico (scripts/motor_ideias_historico.json, só somas) e continua com os jogos novos, à parte.

Escolha: por jogo, uma só aposta simulada, no primeiro sinal com uma candidata. Candidata = 50 ou mais jogos do mesmo
sinal, odd de 1,30 a 2,50, e valor positivo com a probabilidade da Pinnacle corrigida pelo que o motor aprendeu (a
correção é encolhida: 100 jogos fictícios sem desvio). Entre as candidatas ganha a que mais deve acertar.

«Acima do acaso» = acerto acima do que a Pinnacle dava, já descontando o número de apostas comparadas (Bonferroni, 5 %).

Corre dentro de scripts/pinnapi_live.py. Não envia Telegram, não aposta dinheiro e não altera outras regras.

Refazer o histórico: python3 scripts/motor_ideias.py ESTADO.json SAIDA.json [SERIES.json|SERIES.jsonl.gz ...]
"""
import datetime as dt
import gzip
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
ODDS = (1.30, 2.50)
SHOW_N = 30                             # abaixo disto a aposta não aparece na página
GIVE_UP = dt.timedelta(days=10)         # sem resultado ao fim deste prazo, o sinal não conta
PAGE = 50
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


def choose(ideas, counts):
    """(aposta, probabilidade estimada) da candidata que mais deve acertar, ou None."""
    best = None
    for idea, (_, odd, fair) in ideas.items():
        c = counts.get(idea)
        if not c or c[0] < MIN_N or not ODDS[0] <= odd <= ODDS[1]:
            continue
        p = min(0.98, fair + (c[1] - c[2]) / (c[0] + WEIGHT))
        if odd * p > 1 and (best is None or p > best[1]):
            best = (idea, round(p, 4))
    return best


def limit(table):
    """Quantos desvios-padrão tem de ter uma aposta para estar acima do acaso, com tantas comparadas."""
    n = sum(c[0] >= MIN_N for ideas in table.values() for c in ideas.values())
    return NormalDist().inv_cdf(1 - 0.05 / max(1, n))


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


def register(state, now):
    """Em cada recolha: soma os resultados que chegaram, guarda os sinais novos e escolhe no máximo uma aposta por jogo."""
    box = state.setdefault(BOX, {})
    box.setdefault('since', pd.iso(now))
    for name in ('pending', 'counts', 'bets'):
        box.setdefault(name, {})
    _settle(box, state.get('games') or {}, now)
    cut = now - dt.timedelta(days=motor.KEEP_DAYS)
    box['bets'] = bets = {i: b for i, b in box['bets'].items() if b['rules'] == RULES and (pd.utc(b['kickoff']) or now) >= cut}
    known = _merge(history()['counts'], box['counts'])
    for eid, ev in (state.get('events') or {}).items():
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('last_seen'))
        if not kickoff or kickoff <= now or not seen or now - seen > motor.FRESH:
            continue
        card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))

        def quote(key):
            return motor._quote(ev, card, key)                      # noqa: B023  usado só nesta volta
        bet = bets.get(eid)
        if bet:
            bet['kickoff'] = ev.get('starts')
            bet['close_odd'], bet['close_fair'] = quote(bet['key'])
        signal = motor.classify_game(ev, kickoff, now)
        if not signal or signal.state == engine.IGNORE or not signal.direction:
            continue
        group = '%s|%s' % (signal.state, signal.direction)
        ident = '%s|%s' % (eid, group)
        if ident in box['pending']:
            box['pending'][ident]['kickoff'] = ev.get('starts')
            continue
        ideas = menu(signal.direction, quote)
        if not ideas:
            continue
        box['pending'][ident] = {'eid': eid, 'state': signal.state, 'direction': signal.direction, 'at': pd.iso(now),
                                 'kickoff': ev.get('starts'), 'menu': ideas}
        best = None if bet else choose(ideas, known.get(group) or {})
        if best:
            key, odd, fair = ideas[best[0]]
            bets[eid] = {'eid': eid, 'rules': RULES, 'state': signal.state, 'direction': signal.direction, 'idea': best[0],
                         'p': best[1], 'at': pd.iso(now), 'kickoff': ev.get('starts'), 'home': ev.get('home'),
                         'away': ev.get('away'), 'league': ev.get('league'), 'key': key, 'odd': odd, 'fair': fair,
                         'close_odd': odd, 'close_fair': fair}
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


def _groups(past, new):
    table = _merge(past, new)
    cut, out = limit(table), []
    for state in motor.STATES:
        for direction in (engine.HOME, engine.AWAY, engine.OVER, engine.UNDER):
            group = '%s|%s' % (state, direction)
            rows = []
            for idea, c in (table.get(group) or {}).items():
                n, hits, fair, var, units, odds = c
                if n < SHOW_N:
                    continue
                name, side = describe(idea, direction)
                live = (new.get(group) or {}).get(idea) or [0, 0]
                rows.append({'name': name, 'side': side, 'n': int(n), 'hit': round(hits / n, 4), 'fair': round(fair / n, 4),
                             'odd': round(odds / n, 2), 'roi': round(units / n, 4), 'new_n': int(live[0]), 'new_hits': int(live[1]),
                             'above': n >= MIN_N and var > 0 and (hits - fair) / math.sqrt(var) >= cut})
            if rows:
                rows.sort(key=lambda r: (-r['hit'], r['name']))
                out.append({'state': state, 'direction': direction, 'n': max(r['n'] for r in rows), 'ideas': rows})
    return out


def public(state, now):
    box, games, past = state.get(BOX) or {}, state.get('games') or {}, history()
    rows = []
    for bet in (box.get('bets') or {}).values():
        kickoff = pd.utc(bet['kickoff'])
        if not kickoff or bet['rules'] != RULES:
            continue
        started = kickoff <= now
        ft, close = quedas._score(games.get(bet['eid'])) if started else None, bet.get('close_fair')
        name, side = describe(bet['idea'], bet['direction'])
        rows.append(dict(bet, name=name, side=side, started=started, ft=ft, units=mkt.settle(bet['key'], bet['odd'], *ft) if ft else None,
                         clv=round(bet['odd'] * close - 1, 4) if started and close else None))
    rows.sort(key=lambda r: (r['kickoff'], r['eid']))
    waiting, gone = [r for r in rows if not r['started']], [r for r in rows if r['started']][::-1]
    groups = _groups(past['counts'], box.get('counts') or {})
    return {'since': box.get('since'), 'rules': RULES, 'history': {k: v for k, v in past.items() if k != 'counts'},
            'compared': sum(r['n'] >= MIN_N for g in groups for r in g['ideas']), 'above': sum(r['above'] for g in groups for r in g['ideas']),
            'groups': groups, 'choice': _score(rows), 'open_total': len(waiting), 'open': waiting[:PAGE],
            'past_total': len(gone), 'past': gone[:PAGE]}


# ------------------------------------------------------------------------------------------------ histórico
def replay(ev):
    """Sinais de um jogo já fechado: o primeiro de cada estado e sentido, com o menu de apostas desse momento."""
    kickoff, seen, out = pd.utc(ev.get('starts')), set(), []
    moments = {r[0] for rows in (ev.get('mk') or {}).values() for r in rows[1:]}
    for stamp in sorted(s for s in moments if kickoff and pd.utc(s) < kickoff):
        cut = dict(ev, mk={k: x for k, rows in ev['mk'].items() if (x := [r for r in rows if r[0] <= stamp])},
                   gone={k: t for k, t in (ev.get('gone') or {}).items() if t and t <= stamp})
        signal = motor.classify_game(cut, kickoff, pd.utc(stamp))
        if not signal or signal.state == engine.IGNORE or not signal.direction or (signal.state, signal.direction) in seen:
            continue
        seen.add((signal.state, signal.direction))
        card = mkt.close_card(cut, kickoff, quedas._cov(cut, kickoff))
        out.append((stamp, '%s|%s' % (signal.state, signal.direction), menu(signal.direction, lambda k: motor._quote(cut, card, k))))
    return out


def build_history(events, games):
    """Somas por sinal e aposta, e o ensaio da escolha dia a dia (cada dia só conhece os resultados dos anteriores)."""
    days = {}
    for eid, ev in events.items():
        ft = quedas._score(games.get(eid))
        for stamp, group, ideas in replay(ev) if ft else ():
            days.setdefault(ev['starts'][:10], []).append((stamp, eid, group, ideas, ft))
    counts, bets = {}, []
    for day in sorted(days):
        done = set()
        for _, eid, group, ideas, _ft in sorted(days[day], key=lambda s: s[:3]):
            best = None if eid in done else choose(ideas, counts.get(group) or {})
            if best:
                done.add(eid)
                key, odd, fair = ideas[best[0]]
                bets.append({'odd': odd, 'fair': fair, 'units': mkt.settle(key, odd, *_ft)})
        for _, _, group, ideas, ft in days[day]:
            _add(counts.setdefault(group, {}), ideas, ft)
    return {'from': min(days), 'to': max(days), 'signals': sum(map(len, days.values())),
            'games': len({s[1] for rows in days.values() for s in rows}), 'trial': _score(bets), 'counts': counts}


def _events(path):
    if path.endswith('.gz'):
        with gzip.open(path, 'rt', encoding='utf-8') as f:
            return {e['event_id']: e for e in map(json.loads, f)}
    return json.loads(Path(path).read_text(encoding='utf-8'))['events']


def main(argv):
    state = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
    events, last = {}, lambda e: max((rows[-1][0] for rows in (e.get('mk') or {}).values() if rows), default='')
    for source in [state['events']] + [_events(p) for p in argv[2:]]:
        for eid, ev in source.items():
            if eid not in events or last(ev) > last(events[eid]):
                events[eid] = ev
    out = build_history(events, state['games'])
    Path(argv[1]).write_text(json.dumps(out, ensure_ascii=False, separators=(',', ':'), sort_keys=True) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in out.items() if k != 'counts'}, ensure_ascii=False))


if __name__ == '__main__':
    main(sys.argv[1:])
