"""Padrões de quedas de odds do ScanGoal (Dropping Odds), decididos pelo Nuno a 30/11/2026.

Fonte das regras: análise "Padrões de dropping odds — ScanGoal" (629 jogos de 29/11/2026). A própria análise avisa que
são hipóteses de um só dia (745 estratégias testadas; o melhor ROI aparece em 46 % das simulações sem vantagem). Este
módulo aplica as regras tal como estão, regista cada jogo e mede o resultado daqui para a frente.

Padrões (queda = 1 − odd agora / odd antes, calculada a partir das odds da mensagem):
  P1  queda de 10–15 % num UNDERDOG (handicap com linha positiva; vitória com odd agora ≥ 2,20) -> contra
  P2  jogo com equipa de RESERVAS (nome com B, II ou Reserves)                                   -> contra
  P3  queda de 10–15 % no VISITANTE (handicap ou vitória da equipa de fora)                       -> contra
  P4  VITÓRIA (1X2) em séniores (sem sub-XX, jovens nem femininos)                               -> seguir
  P5  TOTAL OVER com linha 2.5–2.75                                                              -> seguir

"Contra" = lado oposto: handicap da outra equipa com a linha simétrica; total com o lado oposto; vitória -> dupla
hipótese das outras duas (equivale ao lay); empate -> dupla hipótese casa ou fora. A odd do lado oposto não vem na
mensagem: é estimada com margem de 5,5 % (como na análise) e tem de ser verificada na casa.
Se um jogo encaixar num padrão a seguir e noutro contra, há conflito: regista-se, mas não sai aviso.
"""
import re
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from .results_bsd import norm_team

REPORT_KEY = 'drop_patterns'
MARGIN = Decimal('1.055')
UNDERDOG_WIN_ODDS = Decimal('2.20')
P13_RANGE = (Decimal(10), Decimal(15))
P5_LINES = (Decimal('2.5'), Decimal('2.75'))
PROSPECTIVE_START = datetime(2026, 12, 1, tzinfo=timezone.utc)   # depois da análise de 29/11: ROI daqui para a frente
ALERT_MAX_AGE = timedelta(minutes=30)     # só avisa quedas lidas há pouco (nunca o arquivo antigo)
ALERT_BEFORE_KICKOFF = timedelta(minutes=1)
ALERT_MAX_LEAD = timedelta(hours=12)      # pedido do Nuno 30/11: só avisa jogos que começam nas próximas 12 h
PATTERNS = {
    'P1': ('contra', 'Queda de 10–15 % num underdog'),
    'P2': ('contra', 'Jogo com equipa de reservas'),
    'P3': ('contra', 'Queda de 10–15 % no visitante'),
    'P4': ('seguir', 'Vitória (1X2) em séniores'),
    'P5': ('seguir', 'Over com linha 2.5–2.75'),
}

NUM = r'[0-9]+(?:[.,][0-9]+)?'
MINUS = '−–-'
HEAD = re.compile(r'^(?:📉\s*)?Odds drop(?:\s*:\s*(.+?))?\s*$', re.I)
CONTEXT = re.compile(r'^(?:⚽\s*)?Football\s*·\s*(.+?)\s*·\s*starts in (?:(\d{1,4}) h(?: (\d{1,2}) min)?|(\d{1,5}) min)\s*$', re.I)
TEAMS = re.compile(r'\s+[–—-]\s+')
ODDS = rf'odds\s+({NUM})\s*→\s*({NUM})\s*\(\s*[{MINUS}]?\s*({NUM})\s*%\s*\)'
MARKETS = (
    ('handicap', re.compile(rf'^(?:Asian\s+)?Handicap\s+(.+?)\s*\(\s*([+{MINUS}]?\s*{NUM})\s*\)\s*[—–-]\s*{ODDS}\s*$', re.I)),
    ('total', re.compile(rf'^Total\s+(over|under)\s+({NUM})\s*[—–-]\s*{ODDS}\s*$', re.I)),
    ('win', re.compile(rf'^Win:\s*(.+?)\s*[—–-]\s*{ODDS}\s*$', re.I)),
    ('draw', re.compile(rf'^Draw\s*[—–-]\s*{ODDS}\s*$', re.I)),
)
LINK = re.compile(r'MySignals\.ashx\?go=(\d+)')
RESERVES = re.compile(r'(?:^|\s)(?:B|II|Reserves?)(?:\s|$)', re.I)
NOT_RESERVES = frozenset({'willem ii'})       # clubes séniores com "II" no nome
YOUTH = re.compile(r'\b(?:U-?\d{2}|Sub-?\d{2}|Women|Woman|Feminin\w*|Femenin\w*|Youth|Junior\w*|Juvenil\w*)\b|\(W\)', re.I)


def dec(text):
    try:
        return Decimal(str(text).replace(',', '.').replace(' ', '').translate({ord(c): '-' for c in '−–'}))
    except InvalidOperation:
        return None


def parse(text, sent_utc):
    """Mensagem 'Odds drop' -> dict, ou None se não for uma queda de futebol pré-jogo legível."""
    lines = [line.strip() for line in (text or '').split('\n') if line.strip()]
    if len(lines) < 4 or not HEAD.match(lines[0]):
        return None
    context = CONTEXT.match(lines[1])
    teams = TEAMS.split(lines[2])
    sent = sent_utc if isinstance(sent_utc, datetime) else None
    if not context or len(teams) != 2 or not all(teams) or sent is None:
        return None
    wait = timedelta(hours=int(context[2] or 0), minutes=int(context[3] or context[4] or 0))
    home, away = teams[0].strip(), teams[1].strip()
    out = {'competition': context[1].strip(), 'home': home, 'away': away, 'sent_utc': sent.isoformat(),
           'kickoff_utc': (sent + wait).isoformat(), 'header_team': (HEAD.match(lines[0])[1] or '').strip() or None}
    for kind, pattern in MARKETS:
        m = pattern.match(lines[3])
        if not m:
            continue
        g = m.groups()
        if kind == 'handicap':
            team, line, before, now, shown = g
            side = 'home' if norm_team(team) == norm_team(home) else 'away' if norm_team(team) == norm_team(away) else None
            if side is None:
                return None
            out.update(market='handicap', side=side, line=str(dec(line)))
        elif kind == 'total':
            direction, line, before, now, shown = g
            out.update(market='total', side=direction.lower(), line=str(dec(line)))
        elif kind == 'win':
            team, before, now, shown = g
            side = 'home' if norm_team(team) == norm_team(home) else 'away' if norm_team(team) == norm_team(away) else None
            if side is None:
                return None
            out.update(market='win', side=side)
        else:
            before, now, shown = g
            out.update(market='draw', side='draw')
        b, n = dec(before), dec(now)
        if not b or not n or b <= n or n <= 1:
            return None
        out.update(odds_before=str(b), odds_now=str(n), drop_shown=str(dec(shown)),
                   drop_pct=str(((1 - n / b) * 100).quantize(Decimal('0.01'))), market_text=lines[3])
        link = LINK.search(text)
        out['go'] = link[1] if link else None
        return out
    return None


def is_youth(drop):
    return bool(YOUTH.search(' '.join((drop['competition'], drop['home'], drop['away']))))


def is_reserves(drop):
    return any(RESERVES.search(t) and norm_team(t) not in NOT_RESERVES for t in (drop['home'], drop['away']))


def patterns(drop):
    """-> lista de ids de padrões que se aplicam (pela ordem P1..P5)."""
    out = []
    drop_pct, now = Decimal(drop['drop_pct']), Decimal(drop['odds_now'])
    in_range = P13_RANGE[0] <= drop_pct <= P13_RANGE[1]
    market = drop['market']
    underdog = ((market == 'handicap' and Decimal(drop['line']) > 0)
                or (market == 'win' and now >= UNDERDOG_WIN_ODDS))
    if in_range and underdog:
        out.append('P1')
    if is_reserves(drop):
        out.append('P2')
    if in_range and market in ('handicap', 'win') and drop['side'] == 'away':
        out.append('P3')
    if market == 'win' and not is_youth(drop):
        out.append('P4')
    if market == 'total' and drop['side'] == 'over' and P5_LINES[0] <= Decimal(drop['line']) <= P5_LINES[1]:
        out.append('P5')
    return out


def _fmt_line(value):
    v = Decimal(value)
    return ('+' if v > 0 else '') + format(v.normalize(), 'f') if v != 0 else '0'


def bet_for(drop, action):
    """-> {'market','side','line','label','odds','odds_estimated'} da aposta, seguindo ou contra a queda."""
    now = Decimal(drop['odds_now'])
    team = {'home': drop['home'], 'away': drop['away']}
    other = {'home': 'away', 'away': 'home'}
    if action == 'seguir':
        bet = {'market': drop['market'], 'side': drop['side'], 'line': drop.get('line'), 'odds': str(now), 'odds_estimated': False}
    else:
        opp = (1 / (MARGIN - 1 / now)) if MARGIN - 1 / now > 0 else None
        bet = {'odds': str(opp.quantize(Decimal('0.01'))) if opp else None, 'odds_estimated': True}
        if drop['market'] == 'handicap':
            bet.update(market='handicap', side=other[drop['side']], line=str(-Decimal(drop['line'])))
        elif drop['market'] == 'total':
            bet.update(market='total', side='under' if drop['side'] == 'over' else 'over', line=drop['line'])
        elif drop['market'] == 'win':
            bet.update(market='double_chance', side='X' + other[drop['side']], line=None)
        else:
            bet.update(market='double_chance', side='12', line=None)
    m, s = bet['market'], bet['side']
    if m == 'handicap':
        bet['label'] = 'Handicap %s (%s)' % (team[s], _fmt_line(bet['line']))
    elif m == 'total':
        bet['label'] = 'Total %s %s' % ('Over' if s == 'over' else 'Under', format(Decimal(bet['line']).normalize(), 'f'))
    elif m == 'win':
        bet['label'] = 'Vitória %s' % team[s]
    elif m == 'draw':
        bet['label'] = 'Empate'
    elif s == '12':
        bet['label'] = 'Dupla hipótese: %s ou %s (sem empate)' % (drop['home'], drop['away'])
    else:
        bet['label'] = 'Dupla hipótese: empate ou %s' % team[s[1:]]
    return bet


def decide(drop):
    """-> {'patterns', 'action', 'bet', 'conflict'}: uma aposta por jogo, ou conflito, ou nada."""
    found = patterns(drop)
    actions = {PATTERNS[p][0] for p in found}
    if not found:
        return {'patterns': [], 'action': None, 'bet': None, 'conflict': False}
    if len(actions) > 1:
        return {'patterns': found, 'action': None, 'bet': None, 'conflict': True}
    action = actions.pop()
    return {'patterns': found, 'action': action, 'bet': bet_for(drop, action), 'conflict': False}


# --------------------------------------------------------------------------------------------- liquidação

def _asian(margin):
    """Unidades por 1 apostado em função da margem ajustada (linha incluída): >0 ganha, 0 devolve, <0 perde."""
    return 1 if margin > 0 else 0 if margin == 0 else -1


def _split(value):
    v = Decimal(value)
    if abs(v * 4) % 2 == 1:                       # .25 / .75: metade em cada linha vizinha
        return [v - Decimal('0.25'), v + Decimal('0.25')]
    return [v]


def settle(bet, ft):
    """(odd, golos casa, golos fora) -> unidades por 1 apostado; None se não se puder liquidar."""
    if not bet or not bet.get('odds') or not ft or len(ft) != 2:
        return None
    odds, (h, a) = Decimal(bet['odds']), (Decimal(ft[0]), Decimal(ft[1]))
    m, s = bet['market'], bet['side']
    if m in ('handicap', 'total'):
        parts = []
        for line in _split(bet['line']):
            if m == 'handicap':
                margin = (h - a if s == 'home' else a - h) + line
            else:
                margin = (h + a - line) if s == 'over' else (line - h - a)
            parts.append(_asian(margin))
        per = [(odds - 1) if r > 0 else 0 if r == 0 else Decimal(-1) for r in parts]
        return float(sum(per) / len(per))
    if m == 'win':
        ok = h > a if s == 'home' else a > h
    elif m == 'draw':
        ok = h == a
    elif s == '12':
        ok = h != a
    else:
        ok = h == a or (a > h if s == 'Xaway' else h > a)
    return float(odds - 1) if ok else -1.0


# --------------------------------------------------------------------------------------------- relatório

def collect(rows):
    """Primeira versão de cada mensagem 'Odds drop' -> lista de quedas com a decisão (ordem de envio)."""
    seen, out = set(), []
    for row in rows:
        mid = row.get('message_id')
        if mid in seen or 'Odds drop' not in (row.get('text') or '')[:40]:
            continue
        seen.add(mid)
        try:
            sent = datetime.fromisoformat(str(row.get('date_utc')).replace('Z', '+00:00'))
        except ValueError:
            continue
        drop = parse(row.get('text'), sent)
        if drop is None:
            continue
        drop.update(message_id=mid, first_read_utc=row.get('collected_at_utc'), edited_at_first_sight=bool(row.get('edit_date_utc')))
        drop.update(decide(drop))
        out.append(drop)
    out.sort(key=lambda d: d['sent_utc'])
    return out


def game_key(drop):
    return '%s|%s|%s' % (norm_team(drop['home']), norm_team(drop['away']), drop['kickoff_utc'][:10])


def report_block(rows, results, now):
    """Bloco do relatório: jogos (futuros e passados) com aposta, resultado e ROI por padrão.
    Unidade: jogo — só a primeira queda com aposta de cada jogo conta para o ROI."""
    drops = collect(rows)
    games, counted = [], set()
    for d in drops:
        key = game_key(d)
        res = results.get(key) or {}
        units = settle(d['bet'], res.get('ft')) if d['bet'] else None
        first = d['bet'] is not None and key not in counted
        if first:
            counted.add(key)
        games.append(dict(d, game_key=key, ft=res.get('ft'), result_source=res.get('source'), units=units,
                          counts_for_roi=first and not d['edited_at_first_sight']))
    def table(rows):
        by = {p: {'description': PATTERNS[p][1], 'action': PATTERNS[p][0], 'bets': 0, 'settled': 0, 'units': 0.0, 'wins': 0}
              for p in PATTERNS}
        for g in rows:
            for p in g['patterns']:
                by[p]['bets'] += 1
                if g['units'] is not None:
                    by[p]['settled'] += 1
                    by[p]['units'] = round(by[p]['units'] + g['units'], 4)
                    by[p]['wins'] += 1 if g['units'] > 0 else 0
        for v in by.values():
            v['roi'] = round(v['units'] / v['settled'], 4) if v['settled'] else None
        return by

    selected = [g for g in games if g['counts_for_roi']]
    prospective = [g for g in selected if datetime.fromisoformat(g['sent_utc']) >= PROSPECTIVE_START]
    settled = [g for g in prospective if g['units'] is not None]
    kickoff = lambda g: datetime.fromisoformat(g['kickoff_utc'])
    return {
        'as_of_utc': now.isoformat(), 'drops': len(drops),
        'with_bet': len(prospective), 'with_bet_archive': len(selected) - len(prospective), 'conflicts': sum(1 for g in games if g['conflict']),
        'settled': len(settled), 'units': round(sum(g['units'] for g in settled), 4),
        'roi': round(sum(g['units'] for g in settled) / len(settled), 4) if settled else None,
        'prospective_from_utc': PROSPECTIVE_START.isoformat(),
        'patterns': table(prospective),
        'patterns_archive': table([g for g in selected if datetime.fromisoformat(g['sent_utc']) < PROSPECTIVE_START]),
        'upcoming': [g for g in games if (g['bet'] or g['conflict']) and kickoff(g) > now][:60],
        'recent': [g for g in games if (g['bet'] or g['conflict']) and kickoff(g) <= now][::-1][:150],
        'note': ('Hipóteses de um só dia (análise de 29/11/2026): ROI medido a partir de 30/11. Odds "contra" estimadas '
                 'com margem de 5,5 %; verificar na casa.'),
    }


def alert_candidates(block, now):
    """Quedas com aposta, sem conflito, lidas há menos de ALERT_MAX_AGE, ainda antes do início e com início nas próximas
    ALERT_MAX_LEAD (12 h). As restantes continuam no painel e no ROI."""
    out = []
    for g in (block or {}).get('upcoming') or []:
        read = g.get('first_read_utc')
        try:
            read_dt = datetime.fromisoformat(str(read).replace('Z', '+00:00'))
            kick = datetime.fromisoformat(g['kickoff_utc'])
        except (TypeError, ValueError):
            continue
        if (g.get('bet') and not g.get('conflict') and not g.get('edited_at_first_sight') and g.get('counts_for_roi')
                and now - read_dt <= ALERT_MAX_AGE and now < kick - ALERT_BEFORE_KICKOFF and kick - now <= ALERT_MAX_LEAD):
            out.append(g)
    return out
