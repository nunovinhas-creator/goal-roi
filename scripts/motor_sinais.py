"""Separador «Motor de sinais»: scripts/odds_signal_engine.py sobre a recolha ao vivo, com apostas simuladas (24/12/2026).

Cada seleção cuja odd caiu pelo menos MIN_DROP % entre duas fotografias (de 20 em 20 min) é um evento. Para os eventos
da mesma fotografia e no mesmo sentido:
  extra_lines_same_min = as outras seleções a cair;
  num_markets_dropping = os mercados diferentes a cair (1X2, handicap, total, golos da casa, golos de fora).

Aposta simulada: o primeiro sinal de um jogo regista 1 unidade no sentido do sinal, à odd dessa recolha (se nessa
recolha não houver odd, na primeira em que houver e o sinal se mantiver). Cada jogo tem no máximo uma aposta no
resultado (casa ou fora) e uma nos golos (mais ou menos): se o sinal mudar de lado ou de estado, não se aposta outra
vez. Conta no estado que o jogo tinha nesse momento. O registo não muda; só se vai guardando o último preço antes do
início, para o CLV. Casa = vitória da casa, Fora = vitória de fora (sem 1X2, o handicap -0,5, que paga o mesmo), Mais/Menos
golos = Over/Under 2,5 (se não houver, a linha de meio golo principal). Numa reversão segue-se o último movimento.

Corre dentro de scripts/pinnapi_live.py. Não envia Telegram, não aposta dinheiro e não altera outras regras.
"""
import datetime as dt
import math

import alerta_quedas_multiplas as quedas
import drops_brain as br
import markets as mkt
import odds_signal_engine as engine
import pinnacle_drops as pd

BOX = 'motor_sinais'
RULES = 2                               # subir se mudar um limiar ou a regra de aposta: o teste recomeça
MIN_DROP = 3.0                          # % entre duas fotografias para a seleção contar (o mesmo do /api/drops da pinnapi)
FRESH = dt.timedelta(minutes=25)        # só se aposta em odds vistas nesta recolha
TARGET = 300                            # apostas com resultado, por estado, antes de concluir
CI_MIN = 30                             # abaixo disto o intervalo do ROI não diz nada
KEEP_DAYS = 400
PAGE_OPEN = 100
PAGE_PAST = 50
STATES = (engine.CONFIRMED_3_3, engine.CONFIRMED_2_3, engine.REVERSAL, engine.SINGLE_PULSE)
CONFIG = engine.Config()
BETS = {engine.HOME: ('ml|home', 'ah|-0.5|home'), engine.AWAY: ('ml|away', 'ah|0.5|away'),   # a chave ah leva a linha da casa
        engine.OVER: ('tot|2.5|over',), engine.UNDER: ('tot|2.5|under',)}
SIDES = {engine.OVER: 'over', engine.UNDER: 'under'}
AXIS = {engine.HOME: 'resultado', engine.AWAY: 'resultado', engine.OVER: 'golos', engine.UNDER: 'golos'}


def _line(x):
    return ('%g' % x).replace('.', ',')


def _signed(x):
    return ('+' if x > 0 else '') + _line(x or 0.0)


def label(key):
    """Chave de mercado -> descrição em português que o motor reconhece."""
    m = mkt.parse(key)
    if m['type'] == 'ml':
        return {'home': 'Vitória da casa', 'draw': 'Empate', 'away': 'Vitória de fora'}[m['side']]
    if m['type'] == 'ah':                      # a chave guarda o handicap da casa; o de fora é o simétrico
        return 'Handicap casa %s' % _signed(m['line']) if m['side'] == 'home' else 'Handicap fora %s' % _signed(-m['line'])
    over = 'Mais de' if m['side'] == 'over' else 'Menos de'
    if m['type'] == 'tot':
        return '%s %s' % (over, _line(m['line']))
    return '%s %s %s' % ('Casa' if m['team'] == 'home' else 'Fora', over.lower(), _line(m['line']))


def events_from_series(ev, kickoff, min_drop=MIN_DROP, since=None):
    """Séries ev['mk'] = {chave: [[hora, odd], ...]} -> lista de OddsEvent (só quedas, só antes do início).

    `since` salta os movimentos anteriores a essa hora (poupa trabalho: ficam fora da janela do motor)."""
    moments = {}
    for key, rows in (ev.get('mk') or {}).items():
        if key.split('|')[0] not in ('ml', 'ah', 'tot', 'tt'):
            continue
        for (_, before), (at, after) in zip(rows, rows[1:]):
            if after >= before or round(engine.pct_drop(before, after), 6) < min_drop:
                continue
            moment = pd.utc(at)
            if not moment or moment >= kickoff or (since and moment < since):
                continue
            moments.setdefault(moment, []).append((key, before, after))
    match_id = '%s - %s' % (ev.get('home'), ev.get('away'))
    out = []
    for moment in sorted(moments):
        groups = {}
        for key, before, after in sorted(moments[moment]):
            text = label(key)
            market = engine.classify_market(text)
            groups.setdefault(market.direction, []).append((text, market, before, after))
        for rows in groups.values():
            kinds = len({market.kind for _, market, _, _ in rows if market.kind})
            for text, market, before, after in rows:
                out.append(engine.OddsEvent(timestamp=moment, match_id=match_id, raw_market=text,
                                            direction=market.direction, market_family=market.family,
                                            odd_before=before, odd_after=after, extra_lines_same_min=len(rows) - 1,
                                            num_markets_dropping=max(1, kinds)))
    return out


def classify_game(ev, kickoff, as_of, config=CONFIG):
    """MatchSignal do jogo com a janela a terminar em `as_of`, ou None se não houve quedas nessa janela."""
    since = as_of - dt.timedelta(minutes=config.window_minutes)
    events = events_from_series(ev, kickoff, since=since)
    return engine.classify_match(events, config, as_of=as_of) if events else None


def _quote(ev, card, key):
    """(odd, probabilidade sem margem) da seleção nesta recolha; (None, None) se não é oferecida."""
    if key not in card or key in (ev.get('gone') or {}):
        return None, None
    fair = br.fair(card, key, 'c')
    return card[key]['c'], round(fair, 4) if fair else None


def _pick(ev, card, direction):
    """Seleção a apostar no sentido do sinal: (chave, odd, probabilidade justa), ou None se não há odd.

    Over/Under sem a linha 2,5: a linha de meio golo com as duas odds mais parecidas (a principal)."""
    keys = list(BETS[direction])
    if direction in SIDES:
        main = []
        for key in card:
            m = mkt.parse(key)
            if m['type'] == 'tot' and m['side'] == 'over' and m['line'] % 1 == 0.5:
                over, under = _quote(ev, card, key)[0], _quote(ev, card, key[:-4] + 'under')[0]
                if over and under:
                    main.append((abs(over - under), m['line'], key[:-4] + SIDES[direction]))
        if main:
            keys.append(min(main)[2])
    for key in keys:
        odd, fair = _quote(ev, card, key)
        if odd:
            return key, odd, fair
    return None


def _bet(eid, ev, signal, pick, now):
    key, odd, fair = pick
    return {'eid': eid, 'rules': RULES, 'state': signal.state, 'direction': signal.direction, 'against': signal.against,
            'criteria': ''.join(c for c, met in zip('ABC', signal.criteria) if met), 'bonus': signal.bonus,
            'at': pd.iso(now), 'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'),
            'league': ev.get('league'), 'key': key, 'odd': odd, 'fair': fair, 'close_odd': odd, 'close_fair': fair}


def _one_side(bets):
    """No máximo uma aposta por jogo e tipo (resultado, golos): fica a primeira.

    A regra 1 (só na noite de 24/12/2026) apostava em cada estado, e o mesmo jogo podia ter casa e fora. A primeira
    aposta é a que a regra 2 teria feito, por isso passa; as outras saem."""
    out = {}
    for bet in sorted(bets.values(), key=lambda b: b['at']):
        if bet.get('rules') in (1, RULES):
            out.setdefault('%s|%s' % (bet['eid'], AXIS[bet['direction']]), dict(bet, rules=RULES))
    return out


def register(state, now):
    """Em cada recolha: atualiza o preço de fecho das apostas por começar e aposta nos jogos com sinal ainda sem aposta."""
    box = state.setdefault(BOX, {})
    box.setdefault('since', pd.iso(now))
    bets = box['bets'] = _one_side(box.get('bets') or {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for ident in [i for i, b in bets.items() if (pd.utc(b.get('kickoff')) or now) < limit]:
        del bets[ident]
    mine = {}
    for bet in bets.values():
        mine.setdefault(bet['eid'], []).append(bet)
    current = box['current'] = {}                       # estado de cada jogo por começar nesta recolha
    for eid, ev in (state.get('events') or {}).items():
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('last_seen'))
        if not kickoff or kickoff <= now:
            continue                                    # depois do início nada muda
        for bet in mine.get(eid, []):
            bet['kickoff'] = ev.get('starts')           # a hora pode mudar
        if not seen or now - seen > FRESH:
            continue                                    # sem odds desta recolha: não se aposta nem se atualiza
        card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))
        for bet in mine.get(eid, []):
            if bet.get('key'):
                bet['close_odd'], bet['close_fair'] = _quote(ev, card, bet['key'])
        signal = classify_game(ev, kickoff, now)
        if not signal or signal.state == engine.IGNORE:
            continue
        current[eid] = {'state': signal.state, 'direction': signal.direction}
        if not signal.direction:
            continue                                    # reversão com os dois lados a mexer ao mesmo tempo
        ident = '%s|%s' % (eid, AXIS[signal.direction])
        if ident not in bets:
            pick = _pick(ev, card, signal.direction)
            if pick:
                bets[ident] = _bet(eid, ev, signal, pick, now)
    return box


def bet_games(state):
    """Jogos com aposta simulada (a liquidação procura-os logo a seguir aos jogos com alerta)."""
    return {b['eid'] for b in ((state.get(BOX) or {}).get('bets') or {}).values()}


def hit(key, ft):
    """True/False conforme a aposta ganhou (1X2, handicap de meio golo ou total de meio golo); None sem resultado."""
    if not ft:
        return None
    m, (home, away) = mkt.parse(key), ft
    if m['type'] == 'tot':
        return home + away > m['line'] if m['side'] == 'over' else home + away < m['line']
    return home > away if m['side'] == 'home' else away > home


def _mean(values):
    return round(sum(values) / len(values), 4) if values else None


def _interval(values):
    """Meia largura do intervalo de 95 % da média (aproximação normal), a partir de CI_MIN apostas."""
    if len(values) < CI_MIN:
        return None
    mean = sum(values) / len(values)
    var = sum((v - mean) ** 2 for v in values) / (len(values) - 1)
    return round(1.96 * math.sqrt(var / len(values)), 4)


def _summary(rows):
    out = []
    for name in STATES:
        mine = [r for r in rows if r['state'] == name]
        done = [r for r in mine if r['hit'] is not None]
        fair = [r for r in done if r['fair']]
        pl = [r['pl'] for r in done]
        clv = [r['clv'] for r in mine if r['clv'] is not None]
        still = [r['still'] for r in mine if r['still'] is not None]
        out.append({'state': name, 'bets': len(mine), 'settled': len(done), 'hits': sum(r['hit'] for r in done),
                    'hit': _mean([r['hit'] for r in done]), 'fair_n': len(fair), 'fair': _mean([r['fair'] for r in fair]),
                    'hit_fair': _mean([r['hit'] for r in fair]),
                    'odd': _mean([r['odd'] for r in done]), 'units': round(sum(pl), 2) if pl else None,
                    'roi': _mean(pl), 'roi_ci': _interval(pl), 'clv': _mean(clv), 'clv_n': len(clv), 'clv_still': _mean(still)})
    return out


def public(state, now):
    box, games = state.get(BOX) or {}, state.get('games') or {}
    current = box.get('current') or {}
    rows = []
    for bet in (box.get('bets') or {}).values():
        kickoff = pd.utc(bet.get('kickoff'))
        if not kickoff or bet.get('rules') != RULES:
            continue
        started = kickoff <= now
        ft = quedas._score(games.get(bet['eid'])) if started else None
        won, odd, close = hit(bet['key'], ft), bet['odd'], bet.get('close_fair')
        clv = round(odd * close - 1, 4) if started and close else None
        rows.append(dict(bet, started=started, ft=ft, hit=won,
                         pl=None if won is None else round(odd - 1 if won else -1, 4), clv=clv,
                         still=round(odd * bet['fair'] - 1, 4) if clv is not None and bet.get('fair') else None,
                         now=None if started else current.get(bet['eid'])))
    order = lambda r: (r['kickoff'], r['eid'], r['at'])      # noqa: E731
    waiting = sorted((r for r in rows if not r['started']), key=order)
    past = sorted((r for r in rows if r['started']), key=order, reverse=True)
    return {'since': box.get('since'), 'rules': RULES, 'target': TARGET, 'window_minutes': CONFIG.window_minutes,
            'min_drop': MIN_DROP, 'open_total': len(waiting), 'open': waiting[:PAGE_OPEN], 'past_total': len(past),
            'past': past[:PAGE_PAST], 'summary': _summary(rows)}
