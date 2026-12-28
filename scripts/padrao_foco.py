"""«Pensador», padrão em foco: o Under 2,5 cai 12 % ou mais em 24 h → apostar Mais de 2,5 (28/12/2026).

É um dos 192 padrões do Pensador (scripts/drops_thinker.py), escolhido por ser o que mais lucro tinha até 28/12. Por isso o que
já se conhecia fica à parte («antes») e só contam para a decisão os jogos registados aqui, com início a partir das 19h00 de 28/12/2026.

A definição é a do Pensador: decide 15 a 90 min antes do início, com a queda medida nas últimas 24 h e a odd da Pinnacle
desse momento. O registo próprio existe porque o Pensador larga um padrão quando o rendimento desce e guarda uma só escolha por
linha: num caso e noutro a amostra ficava enviesada. Uma aposta simulada de 1 unidade por jogo; o registo não muda.

Regra fixada antes do teste: aos TARGET jogos com resultado, passa se tiver lucro e acertar pelo menos MARGIN acima do que a
Pinnacle dava. O veredito fica gravado.

Triplas: juntam-se as apostas de três em três pela hora de início, sem escolher. Os três jogos raramente estão disponíveis ao
mesmo tempo, por isso a conta equivale a passar o retorno de uma aposta para a seguinte, não a um boletim que se pudesse sempre fazer.

Alerta (pedido a 28/12/2026): uma mensagem no Telegram por jogo, quando entra no registo e sempre antes do início. O jogo fica
registado para medição mesmo que a mensagem falhe ou o Telegram esteja desligado.

Corre dentro de scripts/pinnapi_live.py. Não aposta dinheiro.
"""
import datetime as dt
import html
import math

import alerta_quedas_multiplas as quedas
import drops_thinker as th
import markets as mkt
import pinnacle_drops as pd

BOX = 'padrao_foco'
LINE, DROP_SIDE, WINDOW, BAND, DIRECTION = 2.5, 'under', '24h', (12, 100), 'contra'
CELL = th.cell_id(LINE, DROP_SIDE, WINDOW, BAND, DIRECTION)
KEY = 'tot|2.5|over'
START = dt.datetime(2026, 12, 28, 19, tzinfo=dt.timezone.utc)
TARGET, MARGIN = 100, 0.098             # 9,8 pontos: 1,96 erros-padrão em 100 jogos
COVER_H = 24 * 0.8                      # a mesma exigência do Pensador: ver o jogo durante 80 % da janela
WATCH_DROP = 5.0                        # na página, mostra os jogos por começar a partir desta queda
SIZE = 3
PATTERNS = 192                          # quantos padrões o Pensador comparava quando este foi escolhido
PAGE = 60


def _pair(lines):
    return th._find(lines, LINE, 'over'), th._find(lines, LINE, 'under')


def _fair(over, under):
    """Probabilidade do Mais de 2,5 sem a margem da casa (repartição proporcional)."""
    return round(under / (over + under), 4) if over and under else None


def _old(state):
    """Escolhas do Pensador em jogos que começaram antes deste registo."""
    since = pd.utc((state.get(BOX) or {}).get('since'))
    limit = max(START, since) if since else START
    picks = ((state.get('thinker') or {}).get('picks') or {}).values()
    return [p for p in picks if p.get('cell') == CELL and pd.utc(p['kickoff']) < limit]


def register(state, now, lines_of):
    """Em cada recolha: guarda os jogos que cumprem o padrão a 15–90 min do início e aplica a regra no fim."""
    box = state.setdefault(BOX, {})
    box.setdefault('since', pd.iso(now))
    bets = box.setdefault('bets', {})
    for eid, ev in (state.get('events') or {}).items():
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('first_seen'))
        if eid in bets:
            if kickoff and kickoff > now:
                bets[eid]['kickoff'] = ev['starts']         # a hora pode mudar
            continue
        if not kickoff or kickoff < START or not seen or (now - seen).total_seconds() / 3600 < COVER_H:
            continue
        if not now + dt.timedelta(minutes=th.DECIDE_MIN) < kickoff <= now + dt.timedelta(minutes=th.DECIDE_MAX):
            continue
        lines = lines_of(ev, now + dt.timedelta(seconds=1))
        hit = th.bet_of(lines, LINE, DROP_SIDE, 'drop', BAND, DIRECTION)
        if not hit:
            continue
        over, under = _pair(lines)
        bets[eid] = {'eid': eid, 'odd': hit[1], 'fair': _fair(over['close'], under['close']), 'open': under['open'],
                     'now': under['close'], 'drop': under['drop'], 'at': pd.iso(now), 'kickoff': ev['starts'],
                     'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'), 'status': None}
    if not box.get('verdict'):
        box['verdict'] = verdict(_rows(state, now), now)
    return box


def message(bet):
    dec = lambda x, d=2: ('%.*f' % (d, x)).replace('.', ',')  # noqa: E731
    return '\n'.join([
        '<b>Under 2,5 a cair → Mais de 2,5</b>',
        '<b>%s – %s</b> · %s' % (html.escape(str(bet['home'])), html.escape(str(bet['away'])),
                                 pd.utc(bet['kickoff']).astimezone(quedas.LISBOA).strftime('%H:%M')),
        html.escape(str(bet['league'] or '')),
        'Under 2,5: %s → %s (−%s %% em 24 h)' % (dec(bet['open']), dec(bet['now']), dec(bet['drop'], 1)),
        'Mais de 2,5 a %s na Pinnacle' % dec(bet['odd']),
        '<i>Em teste, sem lucro provado.</i>'])


def notify(state, now, send, lines_of):
    """Regista os jogos novos e envia os que ainda não saíram. -> número de mensagens entregues."""
    n = 0
    for bet in sorted(register(state, now, lines_of)['bets'].values(), key=lambda b: (b['kickoff'], b['eid'])):
        if bet.get('status') not in (None, 'falhou') or pd.utc(bet['kickoff']) <= now:
            continue
        bet['status'] = send(message(bet))
        n += bet['status'] == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real; um 'falhou' volta a tentar enquanto não começar."""
    for bet in ((state.get(BOX) or {}).get('bets') or {}).values():
        if bet.get('status') == mark:
            bet['status'] = result
            return


def bet_games(state):
    """Jogos do teste (a liquidação procura-os logo a seguir aos jogos com alerta)."""
    return set((state.get(BOX) or {}).get('bets') or {})


def _result(state, eid, odd):
    game = (state.get('games') or {}).get(str(eid)) or {}
    ft = quedas._score(game)
    over, under = _pair(game.get('lines'))
    close = _fair(over['close'], under['close']) if over and under else None
    return ft, round(mkt.settle(KEY, odd, *ft), 4) if ft else None, round(odd * close - 1, 4) if close else None


def _rows(state, now):
    rows = []
    for bet in ((state.get(BOX) or {}).get('bets') or {}).values():
        started = pd.utc(bet['kickoff']) <= now
        ft, units, clv = _result(state, bet['eid'], bet['odd']) if started else (None, None, None)
        rows.append(dict(bet, started=started, ft=ft, units=units, clv=clv))
    return sorted(rows, key=lambda r: (r['kickoff'], r['eid']))


def _old_rows(state):
    rows = []
    for p in _old(state):
        clv = _result(state, p['event_id'], p['odds'])[2]
        rows.append({'eid': str(p['event_id']), 'odd': p['odds'], 'fair': None, 'units': p.get('units'), 'clv': clv, 'kickoff': p['kickoff']})
    return sorted(rows, key=lambda r: (r['kickoff'], r['eid']))


def score(rows):
    done = [r for r in rows if r['units'] is not None]
    n, units, clv = len(done), [r['units'] for r in done], [r['clv'] for r in rows if r['clv'] is not None]
    fair = [r['fair'] for r in done if r['fair'] is not None]
    out = {'bets': len(rows), 'settled': n, 'hits': sum(u > 0 for u in units), 'units': round(sum(units), 2), 'roi': None, 'roi_ci': None,
           'odd': None, 'fair': round(sum(fair) / len(fair), 4) if fair else None, 'clv': round(sum(clv) / len(clv), 4) if clv else None}
    if n:
        mean = sum(units) / n
        out.update(roi=round(mean, 4), odd=round(sum(r['odd'] for r in done) / n, 2))
        if n >= 30:
            out['roi_ci'] = round(1.96 * math.sqrt(sum((u - mean) ** 2 for u in units) / (n - 1) / n), 4)
    return out


def triples(rows):
    """Triplas pela hora de início, 1 unidade cada. Uma perna perdida fecha a tripla mesmo com outras por liquidar."""
    out = {'total': 0, 'settled': 0, 'won': 0, 'units': 0.0, 'odd': None, 'left': len(rows) % SIZE}
    odds = []
    for i in range(0, len(rows) - SIZE + 1, SIZE):
        legs = rows[i:i + SIZE]
        price = math.prod(r['odd'] for r in legs)
        out['total'] += 1
        odds.append(price)
        if any(r['units'] is not None and r['units'] < 0 for r in legs):
            out['settled'] += 1
            out['units'] -= 1
        elif all(r['units'] is not None for r in legs):
            out['settled'] += 1
            out['won'] += 1
            out['units'] += price - 1
    out['units'] = round(out['units'], 2)
    out['odd'] = round(sum(odds) / len(odds), 2) if odds else None
    out['roi'] = round(out['units'] / out['settled'], 4) if out['settled'] else None
    return out


def verdict(rows, now):
    """Aplica a regra aos primeiros TARGET jogos com resultado; None enquanto não os houver."""
    done = [r for r in rows if r['units'] is not None][:TARGET]
    if len(done) < TARGET:
        return None
    units, above = sum(r['units'] for r in done), sum((r['units'] > 0) - r['fair'] for r in done) / TARGET
    return {'at': pd.iso(now), 'passed': units > 0 and above >= MARGIN, 'roi': round(units / TARGET, 4), 'above': round(above, 4)}


def watch(state, now, lines_of):
    """Jogos por começar com o Under 2,5 em queda: quanto caiu e a que odd cumpre o padrão."""
    out = []
    for eid, ev in (state.get('events') or {}).items():
        kickoff, seen = pd.utc(ev.get('starts')), pd.utc(ev.get('first_seen'))
        if not kickoff or kickoff <= now or not seen:
            continue
        over, under = _pair(lines_of(ev, now + dt.timedelta(seconds=1)))
        if not over or not under or under['drop'] < WATCH_DROP:
            continue
        out.append({'eid': eid, 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'), 'kickoff': ev['starts'],
                    'open': under['open'], 'now': under['close'], 'drop': under['drop'], 'over': over['close'],
                    'trigger': math.floor(under['open'] * (100 - BAND[0]) + 1e-9) / 100, 'meets': under['drop'] >= BAND[0],
                    # às 15 min do início o jogo tem de ter sido visto durante 80 % das 24 h; se não, nunca entra
                    'eligible': (kickoff - dt.timedelta(minutes=th.DECIDE_MIN) - seen).total_seconds() / 3600 >= COVER_H})
    return sorted(out, key=lambda r: (-r['drop'], r['kickoff']))


def public(state, now, lines_of):
    box, rows, old = state.get(BOX) or {}, _rows(state, now), _old_rows(state)
    waiting, gone = [r for r in rows if not r['started']], [r for r in rows if r['started']][::-1]
    since = pd.utc(box.get('since'))
    cell = next((c for c in ((state.get('thinker') or {}).get('learned') or {}).get('cells', []) if c.get('id') == CELL), {})
    return {'start': pd.iso(max(START, since) if since else START), 'target': TARGET, 'margin': MARGIN, 'drop': BAND[0],
            'decide': [th.DECIDE_MIN, th.DECIDE_MAX], 'patterns': PATTERNS,
            'history': {k: cell.get(k) for k in ('n', 'hit', 'roi')}, 'before': score(old), 'score': score(rows),
            'triples': {'before': triples(old), 'score': triples(rows)}, 'verdict': box.get('verdict'),
            'watch': watch(state, now, lines_of)[:PAGE], 'open': waiting[:PAGE], 'past_total': len(gone), 'past': gone[:PAGE]}
