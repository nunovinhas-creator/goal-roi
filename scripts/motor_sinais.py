"""Separador «Motor de sinais»: aplica scripts/odds_signal_engine.py às odds da recolha ao vivo (pedido de 24/12/2026).

Cada seleção cuja odd caiu pelo menos MIN_DROP % entre duas fotografias (de 20 em 20 min) é um evento. Para os eventos
da mesma fotografia e no mesmo sentido:
  extra_lines_same_min = as outras seleções a cair;
  num_markets_dropping = os mercados diferentes a cair (1X2, handicap, total, golos da casa, golos de fora).

Corre dentro de scripts/pinnapi_live.py. Guarda em state['motor_sinais'] o último estado diferente de IGNORE que cada
jogo teve antes do início (e se alguma vez esteve em reversão) e mede o resultado depois. Não envia Telegram, não aposta
e não altera outras regras.

Resultado medido pelo sentido: Casa = vitória da casa, Fora = vitória de fora, Mais/Menos golos = Over/Under 2,5.
Numa reversão segue-se o último movimento. Em jogos sem 1X2, a odd da vitória é a do handicap -0,5 (paga o mesmo).
"""
import datetime as dt

import alerta_quedas_multiplas as quedas
import drops_brain as br
import markets as mkt
import odds_signal_engine as engine
import pinnacle_drops as pd

BOX = 'motor_sinais'
MIN_DROP = 3.0           # % entre duas fotografias para a seleção contar (o mesmo mínimo pedido ao /api/drops da pinnapi)
KEEP_DAYS = 90
PAGE_UPCOMING = 150
PAGE_PAST = 200
CONFIG = engine.Config()
BETS = {engine.HOME: ('ml|home', 'ah|-0.5|home'), engine.AWAY: ('ml|away', 'ah|0.5|away'),   # a chave ah leva a linha da casa
        engine.OVER: ('tot|2.5|over',), engine.UNDER: ('tot|2.5|under',)}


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


def _record(ev, kickoff, signal, now):
    card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))
    gone = ev.get('gone') or {}
    key = next((k for k in BETS.get(signal.direction, ()) if k in card and k not in gone), None)
    odd = card[key]['c'] if key else None
    fair = br.fair(card, key, 'c') if key else None
    found = signal.directions.get(signal.direction)
    return {'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'),
            'at': pd.iso(now), 'state': signal.state, 'direction': signal.direction, 'against': signal.against,
            'criteria': ''.join(c for c, met in zip('ABC', signal.criteria) if met), 'bonus': signal.bonus,
            'markets': list(found.markets) if found else [], 'max_pct': round(found.max_pct, 1) if found else None,
            'last_move_at': pd.iso(signal.last_move_at) if signal.last_move_at else None,
            'odd': odd, 'fair': round(fair, 4) if fair else None, 'current': True}


def register(state, now):
    """Classifica os jogos por começar; guarda o último estado com sinal (current = ainda o tem nesta fotografia)."""
    box = state.setdefault(BOX, {'since': pd.iso(now), 'games': {}})
    games = box['games']
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, r in games.items() if (pd.utc(r.get('kickoff')) or now) < limit]:
        del games[eid]
    for eid, ev in (state.get('events') or {}).items():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or kickoff <= now:
            continue                                    # depois do início o registo fica como estava
        signal = classify_game(ev, kickoff, now)
        if signal and signal.state != engine.IGNORE:
            before = (games.get(eid) or {}).get('reversed')       # a janela anda: a reversão antiga não se perde
            games[eid] = dict(_record(ev, kickoff, signal, now), reversed=bool(before) or signal.state == engine.REVERSAL)
        elif eid in games:
            games[eid]['current'] = False
            games[eid]['kickoff'] = ev.get('starts')    # a hora pode mudar
    return box


def hit(direction, ft):
    """True/False conforme o sentido saiu; None sem resultado ou sem sentido."""
    if not ft or not direction:
        return None
    home, away = ft
    return {engine.HOME: home > away, engine.AWAY: away > home,
            engine.OVER: home + away > 2.5, engine.UNDER: home + away < 2.5}[direction]


def _summary(rows):
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
    out = []
    groups = [(name, [r for r in rows if r['state'] == name])
              for name in (engine.CONFIRMED_3_3, engine.CONFIRMED_2_3, engine.REVERSAL, engine.SINGLE_PULSE)]
    groups.append(('EVER_REVERSED', [r for r in rows if r.get('reversed')]))      # repete jogos das linhas acima
    for name, mine in groups:
        done = [r for r in mine if r['hit'] is not None]
        fair = [r for r in done if r['fair']]
        pl = [r['odd'] - 1 if r['hit'] else -1 for r in done if r['odd']]
        out.append({'state': name, 'games': len(mine), 'settled': len(done), 'hits': sum(r['hit'] for r in done),
                    'hit': mean([r['hit'] for r in done]), 'fair_n': len(fair), 'fair': mean([r['fair'] for r in fair]),
                    'hit_fair': mean([r['hit'] for r in fair]), 'priced': len(pl),
                    'units': round(sum(pl), 2) if pl else None, 'roi': mean(pl)})
    return out


def public(state, now):
    box, games = state.get(BOX) or {}, state.get('games') or {}
    upcoming, past = [], []
    for eid, rec in (box.get('games') or {}).items():
        kickoff = pd.utc(rec.get('kickoff'))
        if not kickoff:
            continue
        if kickoff > now:
            if rec.get('current'):
                upcoming.append(dict(rec, eid=eid))
            continue
        ft = quedas._score(games.get(eid))
        past.append(dict(rec, eid=eid, ft=ft, hit=hit(rec.get('direction'), ft)))
    upcoming.sort(key=lambda r: (r['kickoff'], r['eid']))
    past.sort(key=lambda r: (r['kickoff'], r['eid']), reverse=True)
    return {'since': box.get('since'), 'window_minutes': CONFIG.window_minutes, 'min_drop': MIN_DROP,
            'upcoming_total': len(upcoming), 'upcoming': upcoming[:PAGE_UPCOMING], 'past_total': len(past),
            'past': past[:PAGE_PAST], 'summary': _summary(past)}
