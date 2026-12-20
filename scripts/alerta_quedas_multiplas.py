"""Alerta Telegram "Quedas múltiplas" — várias quedas no mesmo jogo, no mesmo sentido (pedido de 20/12/2026).

Substitui todos os alertas anteriores (cérebro e Over provável deixaram de ir para o Telegram).

Grupos (cada um precisa de pelo menos MIN_MARKETS mercados a cair, cada queda >= DROP_MIN %):
  - Golos Over:  linhas Over dos totais (ex.: Over 2,5 e Over 3,25)
  - Golos Under: linhas Under dos totais
  - Casa:        1X2 casa e handicaps da casa (todas as linhas) — o mesmo sentido: a casa
  - Fora:        1X2 fora e handicaps de fora
Queda = a maior das janelas de 24 h e de 6 h até agora (uma janela só conta se a acompanhámos desde o início, como no
resto da recolha). Só jogos de hoje (hora de Lisboa) que ainda não começaram.

Corre dentro de scripts/pinnapi_live.py (de 20 em 20 min). Cada grupo de cada jogo é enviado uma única vez; se mais
tarde aparecer outro grupo no mesmo jogo, sai uma mensagem só com o novo. Os enviados ficam em state['quedas_multiplas'].
"""
import datetime as dt
import html
from zoneinfo import ZoneInfo

import markets as mkt
import pinnacle_drops as pd

LISBOA = ZoneInfo('Europe/Lisbon')
BOX = 'quedas_multiplas'
DROP_MIN = 10.0         # % por mercado (escolhido a 20/12: ~76 jogos num domingo com 5 % eram 165)
MIN_MARKETS = 2         # mercados a cair no mesmo sentido
KEEP_DAYS = 30
GROUPS = ('over', 'under', 'home', 'away')


def _cov(ev, kickoff):
    first = pd.utc(ev.get('first_seen'))
    return (kickoff - first).total_seconds() / 3600 if first else 0.0


def _num(x):
    return ('%g' % x).replace('.', ',')


def label(key):
    m = mkt.parse(key)
    if m['type'] == 'tot':
        return '%s %s' % ('Over' if m['side'] == 'over' else 'Under', _num(m['line']))
    if m['type'] == 'ml':
        return '1X2 %s' % ('casa' if m['side'] == 'home' else 'fora')
    # a linha guardada é a da casa; o lado fora joga com a oposta
    line = m['line'] if m['side'] == 'home' else -m['line']
    line = line or 0.0                           # sem «-0»
    return 'Handicap %s %s%s' % ('casa' if m['side'] == 'home' else 'fora', '+' if line > 0 else '', _num(line))


def group_of(key):
    try:
        m = mkt.parse(key)
    except ValueError:
        return None
    if m['type'] == 'tot':
        return m['side']
    if m['type'] in ('ml', 'ah') and m['side'] in ('home', 'away'):
        return m['side']
    return None


def drops(card):
    """{grupo: [(chave, queda %)]} só com os mercados que caíram >= DROP_MIN."""
    out = {g: [] for g in GROUPS}
    for key, c in card.items():
        g = group_of(key)
        vals = [c.get(k) for k in ('drop', 'd6') if c.get(k) is not None]
        if g and vals and max(vals) >= DROP_MIN:
            out[g].append((key, max(vals)))
    return out


def _sort_key(item):
    m = mkt.parse(item[0])
    line = m.get('line', 0)
    return (0 if m['type'] == 'ml' else 1, -line if m['type'] == 'ah' and m['side'] == 'away' else line)


def evaluate(ev, now):
    """-> {grupo: [(chave, queda)]} com os grupos que cumprem a regra agora (jogo de hoje por começar), senão {}."""
    kickoff = pd.utc(ev.get('starts'))
    if not kickoff or kickoff <= now:
        return {}
    if kickoff.astimezone(LISBOA).date() != now.astimezone(LISBOA).date():
        return {}
    card = mkt.close_card(ev, kickoff, _cov(ev, kickoff))
    return {g: sorted(rows, key=_sort_key) for g, rows in drops(card).items() if len(rows) >= MIN_MARKETS}


def message(ev, groups):
    ko = pd.utc(ev.get('starts')).astimezone(LISBOA).strftime('%H:%M')
    rows = ['<b>%s – %s</b> · %s' % (html.escape(str(ev.get('home'))), html.escape(str(ev.get('away'))), ko)]
    for g in GROUPS:
        if g in groups:
            rows.append('Queda: ' + ', '.join(label(k) for k, _ in groups[g]))
    return '\n'.join(rows)


def notify(state, now, send):
    """Envia os grupos que passaram a cumprir a regra. -> número de mensagens entregues."""
    box = state.setdefault(BOX, {'since': pd.iso(now), 'sent': {}})
    sent = box.setdefault('sent', {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, a in sent.items() if (pd.utc(a.get('kickoff')) or now) < limit]:
        del sent[eid]
    n = 0
    for eid, ev in sorted(state.get('events', {}).items(), key=lambda kv: str(kv[1].get('starts'))):
        groups = evaluate(ev, now)
        done = set((sent.get(eid) or {}).get('groups') or [])
        new = {g: rows for g, rows in groups.items() if g not in done}
        if not new:
            continue
        status = send(message(ev, new))
        if status == 'falhou':
            continue                        # tenta outra vez na próxima execução
        rec = sent.setdefault(eid, {'kickoff': ev.get('starts'), 'home': ev.get('home'), 'away': ev.get('away'),
                                    'league': ev.get('league'), 'groups': [], 'sends': []})
        rec['groups'] = sorted(done | set(new))
        rec['sends'].append({'at': pd.iso(now), 'status': status,
                             'groups': {g: [[k, round(d, 2)] for k, d in rows] for g, rows in new.items()}})
        n += status == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real."""
    sent = (state.get(BOX) or {}).get('sent') or {}
    for eid, rec in list(sent.items()):
        for s in rec.get('sends') or []:
            if s.get('status') != mark:
                continue
            if result == 'falhou':          # volta a tentar: tira os grupos desse envio
                rec['groups'] = sorted(set(rec.get('groups') or []) - set(s.get('groups') or {}))
                rec['sends'].remove(s)
                if not rec['sends']:
                    del sent[eid]
            else:
                s['status'] = result
            return
