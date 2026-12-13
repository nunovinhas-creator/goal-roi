"""Alerta Telegram "Condição A" — Over 2,5 quando o Under 2,5 cai e há favorito.

Condição (análise de 11/12/2026, 858 jogos liquidados: 49/68 = 72 % de Over 2,5 contra 59 % implícito):
  - a odd Under 2,5 da Pinnacle caiu >= 3 % desde a abertura (preço 24 h antes do início, ou o primeiro visto);
  - o favorito tem probabilidade >= 55 % no 1X2 da Pinnacle (sem margem);
  - a odd Over 2,5 da Pinnacle é >= 1,70 (filtro pedido a 13/12/2026).
Aposta sugerida: Over 2,5.

Corre dentro de scripts/pinnapi_live.py (de 20 em 20 min). Só jogos que começam hoje (hora de Lisboa) e ainda não
começaram. Cada jogo é enviado uma única vez. Os enviados ficam em state['alerta_a'] para medir o acerto daqui para a
frente (resultado lido de state['games'] quando o jogo é liquidado).
Se, antes do início, a condição deixar de se cumprir, envia um aviso de anulação; se voltar a cumprir-se, envia de
novo. O registo de acertos só conta os jogos em que a condição se mantinha à hora do início.
"""
import datetime as dt
import html
from zoneinfo import ZoneInfo

import markets as mkt
import pinnacle_drops as pd

LISBOA = ZoneInfo('Europe/Lisbon')
MIN_UNDER_DROP = 3.0       # %
MIN_FAV_PROB = 0.55
MIN_OVER_ODDS = 1.70       # 13/12/2026: só alerta com odd Over 2,5 >= 1,70
KEEP_DAYS = 60


def _fav(card):
    odds = [(card.get('ml|' + s) or {}).get('c') for s in ('home', 'draw', 'away')]
    if not all(odds):
        return None
    inv = [1 / o for o in odds]
    tot = sum(inv)
    ph, pa = inv[0] / tot, inv[2] / tot
    return ('casa', ph) if ph >= pa else ('fora', pa)


def evaluate(ev, now):
    """-> dict com os números da condição se o jogo a cumpre agora, senão None."""
    kickoff = pd.utc(ev.get('starts'))
    if not kickoff or kickoff <= now:
        return None
    if kickoff.astimezone(LISBOA).date() != now.astimezone(LISBOA).date():
        return None
    card = mkt.close_card(ev, now + dt.timedelta(seconds=1), 0.0)
    under, over = card.get('tot|2.5|under'), card.get('tot|2.5|over')
    if not under or not over or not under.get('o') or not under.get('c') or not over.get('c'):
        return None
    drop = (1 - under['c'] / under['o']) * 100
    fav = _fav(card)
    if drop < MIN_UNDER_DROP or not fav or fav[1] < MIN_FAV_PROB or over['c'] < MIN_OVER_ODDS:
        return None
    p_over = (1 / over['c']) / (1 / over['c'] + 1 / under['c'])
    return {'kickoff': pd.iso(kickoff), 'under_o': under['o'], 'under_c': under['c'], 'under_drop': round(drop, 2),
            'over_c': over['c'], 'p_over': round(p_over, 4), 'fav_side': fav[0], 'fav_prob': round(fav[1], 4)}


def tally(state):
    """(acertos, liquidados) dos alertas já enviados."""
    hits = n = 0
    for eid, a in (state.get('alerta_a') or {}).get('sent', {}).items():
        ft = (state.get('games', {}).get(eid) or {}).get('ft')
        if ft and a.get('ativo', True):
            n += 1
            hits += (ft[0] + ft[1]) >= 3
    return hits, n


def message(ev, x, state):
    ko = pd.utc(x['kickoff']).astimezone(LISBOA).strftime('%H:%M')
    fav = ev['home'] if x['fav_side'] == 'casa' else ev['away']
    hits, n = tally(state)
    reg = 'Registo: %d/%d (%.0f %%)' % (hits, n, 100 * hits / n) if n else 'Registo: ainda sem jogos liquidados'
    return ('🔔 <b>Condição A — Over 2,5</b>\n'
            '%s – %s\n%s · %s (Lisboa)\n'
            'Under 2,5: %.2f → %.2f (−%.1f %%)\n'
            'Favorito: %s (%.0f %%)\n'
            'Over 2,5 Pinnacle: %.2f (prob. %.0f %%)\n'
            'Acerto histórico 72 %% → odd mínima 1,39.\n'
            '%s') % (
        html.escape(str(ev['home'])), html.escape(str(ev['away'])), html.escape(str(ev.get('league') or '')), ko,
        x['under_o'], x['under_c'], x['under_drop'], html.escape(str(fav)), 100 * x['fav_prob'],
        x['over_c'], 100 * x['p_over'], reg)


def cancel_message(ev, a, state):
    ko = pd.utc(a['kickoff']).astimezone(LISBOA).strftime('%H:%M')
    return ('❌ <b>Condição A anulada</b>\n'
            '%s – %s\n%s · %s (Lisboa)\n'
            'A condição deixou de se cumprir (%s). Não apostar por esta regra.') % (
        html.escape(str(ev['home'])), html.escape(str(ev['away'])), html.escape(str(ev.get('league') or '')), ko,
        html.escape(reason(ev, a)))


def reason(ev, a):
    card = mkt.close_card(ev, pd.utc(a['kickoff']), 0.0)
    under = card.get('tot|2.5|under') or {}
    fav = _fav(card)
    parts = []
    if under.get('o') and under.get('c'):
        d = (1 - under['c'] / under['o']) * 100
        if d < MIN_UNDER_DROP:
            parts.append('Under 2,5 agora %.2f, queda %.1f %%' % (under['c'], d))
    if fav and fav[1] < MIN_FAV_PROB:
        parts.append('favorito agora %.0f %%' % (100 * fav[1]))
    over = card.get('tot|2.5|over') or {}
    if over.get('c') and over['c'] < MIN_OVER_ODDS:
        parts.append('Over 2,5 agora %.2f, abaixo de 1,70' % over['c'])
    return '; '.join(parts) or 'odds em falta'


def notify(state, now, send):
    """Envia os jogos de hoje que passaram a cumprir a condição. -> número de alertas entregues."""
    box = state.setdefault('alerta_a', {'since': pd.iso(now), 'sent': {}})
    sent = box.setdefault('sent', {})
    limit = now - dt.timedelta(days=KEEP_DAYS)
    for eid in [e for e, a in sent.items() if (pd.utc(a.get('kickoff')) or now) < limit]:
        del sent[eid]
    n = 0
    for eid, ev in sorted(state.get('events', {}).items(), key=lambda kv: str(kv[1].get('starts'))):
        kickoff = pd.utc(ev.get('starts'))
        x = evaluate(ev, now)
        if eid in sent:
            a = sent[eid]
            if not kickoff or kickoff <= now:
                continue                    # já começou: o estado fica como estava à hora do início
            if a.get('ativo', True) and not x:
                a['kickoff'] = pd.iso(kickoff)
                status = send(cancel_message(ev, a, state))
                if status != 'falhou':
                    a.update(ativo=False, anulado_em=pd.iso(now))
                    n += status == 'entregue'
                continue
            if a.get('ativo', True) or not x:
                continue
        if not x:
            continue
        status = send(message(ev, x, state))
        if status == 'falhou':
            continue                        # tenta outra vez na próxima execução
        sent[eid] = dict(x, home=ev['home'], away=ev['away'], league=ev.get('league'), sent_at=pd.iso(now),
                         status=status, ativo=True, envios=(sent.get(eid) or {}).get('envios', 0) + 1)
        n += status == 'entregue'
    return n
