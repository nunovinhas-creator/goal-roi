"""Pensador dos drops — aprende com os jogos já terminados e escolhe apostas nos jogos que vão começar.

Padrões (144): linha 1.5/2.5/3.5 × lado que caiu (Over/Under) × janela (24 h, 6 h, 2 h) × faixa de queda
(3–5, 5–8, 8–12, ≥ 12 %) × direção (seguir = apostar no lado que caiu; contra = apostar no lado oposto da mesma linha),
sempre à odd de fecho da Pinnacle.

Aprendizagem (uma vez por dia, só com jogos que começaram ANTES desse dia — histórico OddsPapi + recolha ao vivo):
  APOSTA   n >= 100 e limite inferior a 90 % do ROI por aposta > 0  (cenário pessimista positivo)
  INDÍCIO  n >= 50  e ROI > 0                                        (não validado)
Decisão (cada execução): jogos que começam entre 15 e 90 min; queda medida até agora; um padrão escolhido aplica-se
se a linha e o lado caíram na faixa. A escolha fica gravada com a odd da Pinnacle desse momento ANTES de qualquer
envio, e é liquidada depois do jogo: é assim que se mede se seguir o pensador ganha. Nada disto é validação.

Telegram: TG_BOT_TOKEN e TG_CHAT_ID (o token só vai no endereço do pedido; nunca é impresso nem gravado). Cada aviso
tem uma chave; a intenção grava-se antes do envio e uma entrega incerta nunca é repetida.
"""
import datetime as dt
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

import pinnacle_drops as pd

LISBON = ZoneInfo('Europe/Lisbon')
LINES = (1.5, 2.5, 3.5)
WINDOWS = (('24h', 'drop', 24), ('6h', 'd6', 6), ('2h', 'd2', 2), ('obs', 'dobs', 1.5))
EXPLORATORY = {'obs'}                    # janela desde a 1.ª fotografia: no máximo chega a indício
BANDS = ((3, 5), (5, 8), (8, 12), (12, 100))
DIRECTIONS = ('seguir', 'contra')
N_BET, N_HINT = 100, 50
Z90 = 1.645
DECIDE_MIN, DECIDE_MAX = 15, 90          # minutos antes do início
MAX_SENDS_PER_RUN = 6
SUMMARY_HOUR = 22                        # resumo diário às 22:00 de Lisboa
PAGE = 'https://nunovinhas-creator.github.io/goal-roi/pinnacle.html'


def cell_id(L, side, win, band, direction):
    return '%s|%s|%s|%s-%s|%s' % (L, side, win, band[0], band[1], direction)


def describe(c):
    L, side, win, band, direction = c['line'], c['side'], c['window'], c['band'], c['direction']
    lado = 'Over' if side == 'over' else 'Under'
    faixa = '≥ %d %%' % band[0] if band[1] >= 100 else '%d–%d %%' % tuple(band)
    bet_side = side if direction == 'seguir' else ('under' if side == 'over' else 'over')
    win = 'desde a 1.ª fotografia, exploratório' if win == 'obs' else win
    return '%s %s cai %s (%s) → %s %s' % (lado, str(L).replace('.', ','), faixa, win,
                                          'Over' if bet_side == 'over' else 'Under', str(L).replace('.', ','))


def _find(lines, L, side):
    return next((x for x in lines or [] if x['line'] == L and x['side'] == side), None)


def bet_of(lines, L, side, key, band, direction):
    """Se a linha/lado caiu na faixa nesta janela -> (lado apostado, odd de fecho) ; senão None."""
    x = _find(lines, L, side)
    if not x or x.get(key) is None or not (band[0] <= x[key] < band[1]):
        return None
    bet_side = side if direction == 'seguir' else ('under' if side == 'over' else 'over')
    y = x if bet_side == side else _find(lines, L, bet_side)
    if not y or not y.get('close') or y['close'] <= 1:
        return None
    return bet_side, y['close']


def learn(games, today, cutoff=None):
    """Estatística de cada padrão com os jogos liquidados que começaram antes de `cutoff` (ISO; por omissão `today`)."""
    cutoff = cutoff or today
    past = [g for g in games if g.get('goals') is not None and (g.get('kickoff') or '') < cutoff]
    cells = []
    for L in LINES:
        for side in ('over', 'under'):
            for win, key, _ in WINDOWS:
                for band in BANDS:
                    for direction in DIRECTIONS:
                        units, odds = [], []
                        for g in past:
                            b = bet_of(g.get('lines'), L, side, key, band, direction)
                            if b:
                                units.append(pd.settle_side(b[0], L, b[1], g['goals']))
                                odds.append(b[1])
                        n = len(units)
                        c = {'id': cell_id(L, side, win, band, direction), 'line': L, 'side': side, 'window': win,
                             'band': list(band), 'direction': direction, 'n': n}
                        if n:
                            mean = sum(units) / n
                            sd = math.sqrt(sum((u - mean) ** 2 for u in units) / (n - 1)) if n > 1 else 0.0
                            c.update(roi=round(mean, 4), low90=round(mean - Z90 * sd / math.sqrt(n), 4),
                                     hit=round(sum(1 for u in units if u > 0) / n, 4),
                                     need=round(sum(1 / o for o in odds) / n, 4))
                            c['level'] = ('aposta' if n >= N_BET and c['low90'] > 0 and win not in EXPLORATORY else
                                          'indicio' if n >= N_HINT and mean > 0 else None)
                        cells.append(c)
    return {'day': today, 'games': len(past), 'cells': cells,
            'chosen': [c for c in cells if c.get('level')]}


def decide(state, now, chosen, lines_of, log=print):
    """Jogos que começam daqui a 15–90 min: aplica os padrões escolhidos; grava cada escolha nova."""
    th = state.setdefault('thinker', {})
    picks = th.setdefault('picks', {})
    new = []
    for ev in state.get('events', {}).values():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or not (now + dt.timedelta(minutes=DECIDE_MIN) < kickoff <= now + dt.timedelta(minutes=DECIDE_MAX)):
            continue
        lines = lines_of(ev, now + dt.timedelta(seconds=1))
        seen = pd.utc(ev.get('first_seen'))
        for c in chosen:
            need_h = next(h for w, _, h in WINDOWS if w == c['window'])
            if c['window'] not in EXPLORATORY:
                need_h *= 0.8
            if not seen or (now - seen).total_seconds() / 3600 < need_h:
                continue                                       # não acompanhámos a janela inteira
            key = next(k for w, k, _ in WINDOWS if w == c['window'])
            b = bet_of(lines, c['line'], c['side'], key, c['band'], c['direction'])
            if not b:
                continue
            pid = '%s|%s|%s' % (ev['event_id'], c['line'], b[0])      # uma escolha por jogo, linha e lado
            if pid in picks:
                if c['level'] == 'aposta' and picks[pid]['level'] == 'indicio':
                    picks[pid]['level_upgrade'] = c['id']
                continue
            x = _find(lines, c['line'], c['side'])
            picks[pid] = {'id': pid, 'event_id': ev['event_id'], 'home': ev.get('home'), 'away': ev.get('away'),
                          'league': ev.get('league'), 'kickoff': pd.iso(kickoff), 'decided_at': pd.iso(now),
                          'line': c['line'], 'side': b[0], 'odds': b[1], 'level': c['level'], 'cell': c['id'],
                          'pattern': describe(c), 'cell_n': c['n'], 'cell_roi': c.get('roi'), 'cell_low90': c.get('low90'),
                          'drop': {'line': c['line'], 'side': c['side'], 'window': c['window'], 'pct': x[key] if x else None,
                                   'open': x.get('open') if x else None, 'now': x.get('close') if x else None},
                          'goals': None, 'units': None, 'telegram': 'pendente'}
            new.append(picks[pid])
    if new:
        log('pensador: %d escolhas novas' % len(new))
    return new


def settle_picks(state):
    games = {str(k): g for k, g in state.get('games', {}).items()}
    n = 0
    for p in state.get('thinker', {}).get('picks', {}).values():
        g = games.get(str(p['event_id']))
        if p.get('goals') is None and g and g.get('goals') is not None:
            p['goals'] = g['goals']
            p['units'] = pd.settle_side(p['side'], p['line'], p['odds'], g['goals'])
            n += 1
    return n


def follow_stats(state):
    out = {}
    for level in ('aposta', 'indicio'):
        ps = [p for p in state.get('thinker', {}).get('picks', {}).values() if p['level'] == level]
        done = [p for p in ps if p.get('units') is not None]
        u = sum(p['units'] for p in done)
        out[level] = {'picks': len(ps), 'settled': len(done), 'wins': sum(1 for p in done if p['units'] > 0),
                      'units': round(u, 3), 'roi': round(u / len(done), 4) if done else None,
                      'need': round(sum(1 / p['odds'] for p in done) / len(done), 4) if done else None}
    return out


# --------------------------------------------------------------------------------------------- Telegram

def fmt_pct(x):
    return ('%.1f' % x).replace('.', ',')


def message(p):
    t = pd.utc(p['kickoff']).astimezone(LISBON).strftime('%H:%M')
    lado = 'Over' if p['side'] == 'over' else 'Under'
    d = p['drop']
    head = ('📉 <b>Drops Pinnacle — APOSTA</b>' if p['level'] == 'aposta'
            else '🔎 <b>Drops Pinnacle — indício</b> <i>(não validado)</i>')
    lines = [head,
             '<b>%s – %s</b>' % (esc(p['home']), esc(p['away'])),
             '%s · %s (Lisboa)' % (esc(p['league']), t),
             '',
             '➡️ <b>%s %s</b> — Pinnacle agora %s' % (lado, str(p['line']).replace('.', ','), ('%.2f' % p['odds']).replace('.', ',')),
             'Queda: %s %s %s → %s (−%s %%, %s)' % ('Over' if d['side'] == 'over' else 'Under', str(d['line']).replace('.', ','),
                                                   ('%.2f' % (d['open'] or 0)).replace('.', ','),
                                                   ('%.2f' % (d['now'] or 0)).replace('.', ','),
                                                   fmt_pct(d['pct'] or 0), d['window']),
             'Padrão: %s' % esc(p['pattern']),
             'Histórico do padrão: %d jogos, ROI %s%s %% (pessimista %s%s %%)' % (
                 p['cell_n'], '+' if (p['cell_roi'] or 0) >= 0 else '', fmt_pct((p['cell_roi'] or 0) * 100),
                 '+' if (p['cell_low90'] or 0) >= 0 else '', fmt_pct((p['cell_low90'] or 0) * 100)),
             '',
             '<i>Só vale com odd igual ou melhor que a da Pinnacle. Rentabilidade não demonstrada.</i>']
    return '\n'.join(lines)


def summary_message(state, now):
    st = follow_stats(state)
    today = now.astimezone(LISBON).date().isoformat()
    ps = [p for p in state.get('thinker', {}).get('picks', {}).values()
          if pd.utc(p['decided_at']).astimezone(LISBON).date().isoformat() == today]
    rows = ['🧠 <b>Pensador dos drops — resumo de %s</b>' % now.astimezone(LISBON).strftime('%d/%m'),
            'Escolhas hoje: %d (%d apostas, %d indícios)' % (len(ps), sum(p['level'] == 'aposta' for p in ps),
                                                            sum(p['level'] == 'indicio' for p in ps))]
    for level, label in (('aposta', 'Apostas'), ('indicio', 'Indícios')):
        s = st[level]
        if s['settled']:
            rows.append('%s desde o início: %d liquidadas, %d ganhas, %s u (ROI %s %%)' % (
                label, s['settled'], s['wins'], ('%+.2f' % s['units']).replace('.', ','), fmt_pct(s['roi'] * 100)))
        else:
            rows.append('%s desde o início: ainda sem resultados' % label)
    chosen = state.get('thinker', {}).get('learned', {}).get('chosen', [])
    rows.append('Padrões ativos: %d apostas, %d indícios' % (sum(c['level'] == 'aposta' for c in chosen),
                                                            sum(c['level'] == 'indicio' for c in chosen)))
    rows.append('<a href="%s">Página Drops Pinnacle</a>' % PAGE)
    return '\n'.join(rows)


def esc(s):
    return str(s or '').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def send(token, chat, text, opener=urllib.request.urlopen):
    """-> 'entregue' | 'falhou' | 'incerta'. O token só vai no endereço do pedido."""
    data = urllib.parse.urlencode({'chat_id': chat, 'text': text, 'parse_mode': 'HTML',
                                   'disable_web_page_preview': 'true'}).encode()
    req = urllib.request.Request('https://api.telegram.org/bot%s/sendMessage' % token, data=data)
    try:
        with opener(req, timeout=30) as r:
            return 'entregue' if json.loads(r.read().decode('utf-8')).get('ok') else 'falhou'
    except urllib.error.HTTPError:
        return 'falhou'                    # o Telegram respondeu e recusou
    except urllib.error.URLError as e:
        return 'falhou' if isinstance(getattr(e, 'reason', None), ConnectionRefusedError) else 'incerta'
    except (TimeoutError, OSError):
        return 'incerta'


def notify(state, now, token, chat, opener=urllib.request.urlopen, log=print):
    """Envia as escolhas pendentes (no máximo uma vez cada) e o resumo diário às 22:00 de Lisboa."""
    th = state.setdefault('thinker', {})
    sent = 0
    for p in sorted(th.get('picks', {}).values(), key=lambda p: p['kickoff']):
        if p.get('telegram') != 'pendente' or sent >= MAX_SENDS_PER_RUN:
            continue
        if pd.utc(p['kickoff']) <= now:
            p['telegram'] = 'expirada'
            continue
        p['telegram'] = 'a_enviar'                # intenção gravada antes do envio
        p['telegram'] = send(token, chat, message(p), opener)
        sent += 1
    local = now.astimezone(LISBON)
    key = local.date().isoformat()
    if local.hour == SUMMARY_HOUR and th.get('summary_day') != key:
        th['summary_day'] = key
        th['summary_status'] = send(token, chat, summary_message(state, now), opener)
    if sent:
        log('telegram: %d avisos' % sent)
    return sent


def step(state, now, history_games, lines_of, token=None, chat=None, opener=urllib.request.urlopen, log=print):
    """Um passo completo do pensador numa execução da recolha ao vivo."""
    th = state.setdefault('thinker', {})
    today = now.date().isoformat()
    live_games = [g for g in state.get('games', {}).values() if g.get('status') == 'ok']
    settled = sum(1 for g in live_games if g.get('goals') is not None)
    learned = th.get('learned') or {}
    if learned.get('day') != today or learned.get('live_settled') != settled:   # reaprende quando chegam resultados
        seen, merged = set(), []
        for g in live_games + [g for g in history_games if g.get('status') == 'ok']:   # o mesmo jogo nas duas fontes conta uma vez
            k = (pd.core(g.get('home')), pd.core(g.get('away')), (g.get('kickoff') or '')[:10])
            if k not in seen:
                seen.add(k)
                merged.append(g)
        th['learned'] = learn(merged, today, cutoff=pd.iso(now))
        th['learned']['live_settled'] = settled
        log('pensador: aprendeu com %d jogos; %d padrões escolhidos' % (th['learned']['games'], len(th['learned']['chosen'])))
    decide(state, now, th['learned']['chosen'], lines_of, log)
    settle_picks(state)
    if token and chat:
        notify(state, now, token, chat, opener, log)
    return th


def public(state):
    th = state.get('thinker', {})
    learned = th.get('learned') or {}
    picks = sorted(th.get('picks', {}).values(), key=lambda p: p['kickoff'], reverse=True)
    return {'learned_day': learned.get('day'), 'learned_games': learned.get('games'),
            'chosen': learned.get('chosen', []),
            'top': sorted([c for c in learned.get('cells', []) if c.get('n', 0) >= 20],
                          key=lambda c: c.get('low90', -9), reverse=True)[:12],
            'follow': follow_stats(state), 'picks': picks[:100],
            'rules': {'n_bet': N_BET, 'n_hint': N_HINT, 'cells': len(LINES) * 2 * len(WINDOWS) * len(BANDS) * 2,
                      'decide_min': DECIDE_MIN, 'decide_max': DECIDE_MAX}}
