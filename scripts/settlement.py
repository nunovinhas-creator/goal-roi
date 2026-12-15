"""Liquidação comum aos dois pipelines Pinnacle (histórico OddsPapi e ao vivo pinnapi).

Tentativas por jogo, não por dia: a primeira quando o jogo acaba (início + 2 h) e depois a 1, 2, 4, 8, 16, 24, 48, 72 h
e 7 dias da primeira. Esgotada a escada, o jogo fica `sem_resultado` (só a OddsPapi /scores ainda o pode liquidar).
Uma tentativa só conta se o dia do jogo foi mesmo lido na BSD (um erro de rede não gasta tentativas).

Cada pipeline só escreve no seu ramo. Resultados do outro pipeline são lidos (nunca escritos) e:
  - liquidam um jogo pendente se o mesmo jogo (as duas equipas, início a menos de 60 min) lá estiver liquidado e todos os
    candidatos tiverem o mesmo resultado;
  - se o mesmo jogo tiver resultados diferentes nas duas fontes, o jogo sai da liquidação (`conflito`) para revisão.
O LLM tem um limite diário único (200) para os dois pipelines: cada um desconta o que o outro já gastou hoje.
"""
import datetime as dt
import time
import urllib.error
from zoneinfo import ZoneInfo

import pinnacle_drops as pd
import results_extra as rx
import results_sportscore as rss

END_AFTER = dt.timedelta(hours=2)
LADDER_H = (0, 1, 2, 4, 8, 16, 24, 48, 72, 168)
BSD_MAX_DAYS_PER_RUN = 14
SAME_GAME_TOL = dt.timedelta(minutes=60)
LLM_DAY_TOTAL = rx.LLM_MAX_PER_DAY
ALERT_AFTER = dt.timedelta(hours=12)
ALERT_HOUR_LISBON = 9
LISBON = ZoneInfo('Europe/Lisbon')

# Lista fixa de ligas (escrita a 09/12/2026, antes de começar): país -> nomes da liga nas duas fontes (normalizados).
TOP = {
    'portugal': {'liga portugal', 'primeira liga', 'liga portugal betclic', 'liga portugal 2', 'segunda liga',
                 'liga portugal 2 meu super', 'liga portugal 2 sabseg'},
    'england': {'premier league', 'championship'},
    'spain': {'laliga', 'la liga', 'primera division'},
    'italy': {'serie a'},
    'germany': {'bundesliga'},
    'france': {'ligue 1'},
    'netherlands': {'eredivisie'},
    'brazil': {'brasileiro serie a', 'serie a', 'brasileirao serie a'},
}


def _t(s):
    return pd.utc(s)


def league_key(g):
    """(país, liga) normalizados. O ao vivo traz 'País - Liga'; o histórico traz liga e país à parte."""
    lg = str(g.get('league') or '')
    country = g.get('country')
    if not country and ' - ' in lg:
        country, lg = lg.split(' - ', 1)
    return pd.norm(country), pd.norm(lg)


def top_league(g):
    c, lg = league_key(g)
    return lg in TOP.get(c, ())


def game_end(g):
    k = _t(g.get('kickoff'))
    return k + END_AFTER if k else None


def is_due(g, now):
    if g.get('status') != 'ok' or g.get('goals') is not None or g.get('ft_conflict'):
        return False
    if g.get('settle_state') == 'sem_resultado':
        return False
    end = game_end(g)
    if not end or now < end:
        return False
    tries = g.get('settle_tries', 0)
    if tries == 0:
        return True
    if tries >= len(LADDER_H):
        return False
    first = _t(g.get('settle_first'))
    return first is None or now >= first + dt.timedelta(hours=LADDER_H[tries])


def record_attempt(g, now):
    if not g.get('settle_tries'):
        g['settle_first'] = pd.iso(now)
    g['settle_tries'] = g.get('settle_tries', 0) + 1
    g['settle_last'] = pd.iso(now)
    if g.get('goals') is None and g['settle_tries'] >= len(LADDER_H):
        g['settle_state'] = 'sem_resultado'


def stamp_settled(games, now):
    for g in games:
        if g.get('goals') is not None:
            g.pop('settle_state', None)
            if not g.get('settled_at'):
                g['settled_at'] = pd.iso(now)


def reason(g, now=None):
    if g.get('goals') is not None:
        return 'liquidado'
    if g.get('ft_conflict'):
        return 'conflito'
    if g.get('settle_state') == 'sem_resultado':
        return 'sem_resultado'
    if g.get('near_ev'):
        return 'candidato_por_confirmar'
    if g.get('settle_tries'):
        return 'sem_candidato'
    return 'a_espera'


def llm_used_today(state, now):
    q = (state or {}).get('llm_quota') or {}
    return q.get('used', 0) if q.get('day') == now.date().isoformat() else 0


def llm_cap(other_state, now):
    return max(0, LLM_DAY_TOTAL - llm_used_today(other_state, now))


# ------------------------------------------------------------------------------------------- BSD por dia

def settle_due_bsd(state, bsd, games, now, log=print, deadline=None, source='bsd'):
    """Lê um fornecedor por dia (dia anterior, o próprio e o seguinte) para os dias com jogos devidos e liquida
    estrita/aproximada. Serve para a BSD e para a ESPN. Devolve (liquidados, jogos cuja tentativa conta)."""
    if bsd is None or not games:
        return 0, []
    games = [g for g in games if g.get('goals') is None]
    if not games:
        return 0, []
    aliases = rx.load_aliases()
    # primeiro os dias com jogos ainda sem nenhuma tentativa (senão um dia antigo vindo de uma recuperação nunca entra),
    # depois os mais recentes
    fresh = {g['kickoff'][:10] for g in games if not g.get('settle_tries')}
    days = sorted({g['kickoff'][:10] for g in games}, key=lambda d: (d in fresh, d), reverse=True)[:BSD_MAX_DAYS_PER_RUN]
    cache, failed, n, attempted = {}, set(), 0, []
    for d in days:
        if deadline is not None and time.monotonic() > deadline:
            break
        day = dt.date.fromisoformat(d)
        events, ok = [], True
        for x in (day - dt.timedelta(days=1), day, day + dt.timedelta(days=1)):
            if x not in cache and x not in failed:
                try:
                    cache[x] = bsd.finished(x)
                except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
                    state.setdefault('errors', []).append({'at': pd.iso(now), 'error': '%s %s: %s' % (source.upper(), x, type(e).__name__)})
                    failed.add(x)
            if x in failed:
                ok = False
            events += cache.get(x, [])
        mine = [g for g in games if g['kickoff'][:10] == d]
        n += rx.settle_with(state, mine, events, source, aliases, log)
        if ok:
            attempted += mine
    log('%s: %d resultados em %d dias' % (source.upper(), n, len(days)))
    return n, attempted


# ------------------------------------------------------------------------- resultados do outro pipeline

def same_game(a, b, aliases):
    ta, tb = _t(a.get('kickoff')), _t(b.get('kickoff'))
    return bool(ta and tb and abs(ta - tb) <= SAME_GAME_TOL and rx.same_team(a.get('home'), b.get('home'), aliases)
                and rx.same_team(a.get('away'), b.get('away'), aliases))


def _ft(g):
    ft = g.get('ft')
    return tuple(ft) if isinstance(ft, (list, tuple)) and len(ft) == 2 else None


def adopt(state, other_games, now, label, log=print):
    """Lê os resultados do outro pipeline: adota-os nos pendentes e marca conflito quando as duas fontes divergem."""
    # um jogo em conflito do outro lado guarda o seu resultado em `ft`: serve para comparar, nunca para adotar
    others = [o for o in other_games or [] if isinstance(o, dict) and _ft(o)
              and (o.get('goals') is not None or o.get('ft_conflict'))]
    if not others:
        return 0, 0
    aliases = rx.load_aliases()
    by_day = {}
    for o in others:
        k = _t(o.get('kickoff'))
        if k:
            by_day.setdefault(k.date(), []).append(o)
    adopted = conflicts = 0
    for g in state['games'].values():
        if g.get('status') != 'ok' or g.get('ft_conflict'):
            continue
        k = _t(g.get('kickoff'))
        if not k:
            continue
        cands = [o for d in (k.date() - dt.timedelta(days=1), k.date(), k.date() + dt.timedelta(days=1))
                 for o in by_day.get(d, []) if same_game(g, o, aliases)]
        if not cands:
            continue
        results = {_ft(o) for o in cands}
        if g.get('goals') is not None:
            mine = _ft(g)
            if mine is not None and any(r != mine for r in results):
                g['ft_conflict'] = {'mine': list(mine), 'mine_source': g.get('ft_source'),
                                    'other': [list(r) for r in sorted(results)], 'other_label': label, 'at': pd.iso(now)}
                g['goals'] = None
                g['settle_state'] = 'conflito'
                conflicts += 1
            continue
        if len(results) == 1 and not any(o.get('ft_conflict') for o in cands):
            o = cands[0]
            ft = _ft(o)
            g['goals'], g['ft'], g['ft_source'], g['ft_match'] = sum(ft), list(ft), o.get('ft_source') or label, 'outro:' + label
            g.pop('near', None)
            g.pop('near_ev', None)
            adopted += 1
    log('%s: %d resultados lidos, %d conflitos' % (label, adopted, conflicts))
    return adopted, conflicts


# ---------------------------------------------------------------------------------------------- passagem

def settle_pass(state, now, *, bsd=None, espn=None, hl=None, llm=None, other_games=None, other_label='outro', other_state=None,
                eligible=None, hl_only=None, hl_opts=None, log=print, deadline=None, ss=None, ss_priority=None):
    """Uma passagem: resultados do outro pipeline, BSD e ESPN dos jogos devidos, SportScore (por equipa, sem taças),
    Highlightly (se houver), LLM, tentativas."""
    games = list(state['games'].values())
    n, _ = adopt(state, other_games, now, other_label, log)
    due = [g for g in games if is_due(g, now) and (eligible is None or eligible(g)) and g.get('kickoff')]
    m, attempted = settle_due_bsd(state, bsd, due, now, log, deadline)
    n += m
    m, seen = settle_due_bsd(state, espn, due, now, log, deadline, source='espn')   # ESPN para o que a BSD não deu
    n += m
    ids = {id(g) for g in attempted}
    attempted += [g for g in seen if id(g) not in ids]
    if ss is not None:                                   # tentativas próprias por jogo (não gasta a escada)
        try:
            n += rss.settle(state, ss, [g for g in games if eligible is None or eligible(g)], now, log, deadline, ss_priority)
        except Exception as e:                           # uma fonte de reserva nunca estraga a liquidação
            state.setdefault('errors', []).append({'at': pd.iso(now), 'error': 'SportScore: %s' % type(e).__name__})
    if hl is not None:
        n += rx.settle_hl(state, hl, now, rx.load_aliases(), log, only=hl_only, **(hl_opts or {}))
    if llm is not None:
        n += rx.settle_llm(state, llm, now, log, cap=llm_cap(other_state, now))
    for g in attempted:
        record_attempt(g, now)
    stamp_settled(games, now)
    return n


# --------------------------------------------------------------------------------------------- painel

def summary(games, now, limit_list=40):
    games = [g for g in games if g.get('status') == 'ok' and g.get('kickoff')]

    def block(sel):
        timed = [g for g in sel if g.get('added_at')]
        within = {}
        for h in (6, 24, 72):
            old = [g for g in timed if now - _t(g['added_at']) >= dt.timedelta(hours=h)]
            ok = [g for g in old if g.get('settled_at') and _t(g['settled_at']) - _t(g['added_at']) <= dt.timedelta(hours=h)]
            within['%dh' % h] = {'base': len(old), 'liquidados': len(ok), 'pct': round(len(ok) / len(old), 4) if old else None}
        reasons = {}
        for g in sel:
            r = reason(g, now)
            reasons[r] = reasons.get(r, 0) + 1
        sources = {}
        for g in sel:
            if g.get('goals') is not None:
                s = '%s/%s' % (g.get('ft_source') or '?', g.get('ft_match') or 'estrita')
                sources[s] = sources.get(s, 0) + 1
        return {'jogos': len(sel), 'liquidados': reasons.get('liquidado', 0), 'motivos': reasons, 'fontes': sources,
                'ate': within}

    top = [g for g in games if top_league(g)]
    late = []
    for g in top:
        if g.get('goals') is None and late_since(g, now) >= ALERT_AFTER:
            late.append({'home': g.get('home'), 'away': g.get('away'), 'league': g.get('league'), 'kickoff': g.get('kickoff'),
                          'horas': round(late_since(g, now).total_seconds() / 3600, 1), 'motivo': reason(g, now),
                          'perto': [x for v in (g.get('near') or {}).values() for x in v][:3]})
    late.sort(key=lambda x: x['kickoff'], reverse=True)
    return {'top': block(top), 'resto': block([g for g in games if not top_league(g)]), 'top_atrasados': late[:limit_list],
            'ligas_top': {k: sorted(v) for k, v in TOP.items()}, 'escada_h': list(LADDER_H)}


def late_since(g, now):
    """Tempo por liquidar, contado do fim do jogo ou da entrada no estado (o que for mais tarde)."""
    end = game_end(g)
    start = max([x for x in (end, _t(g.get('added_at'))) if x] or [now])
    return max(dt.timedelta(0), now - start)


def daily_alert(state, games, now, send, log=print):
    """Uma vez por dia, a partir das 09:00 de Lisboa: jogos da lista fixa por liquidar há mais de 12 h. Nada se não houver."""
    local = now.astimezone(LISBON)
    day = local.date().isoformat()
    if local.hour < ALERT_HOUR_LISBON or state.get('settle_alert_day') == day:
        return False
    late = [g for g in games if g.get('status') == 'ok' and top_league(g) and g.get('goals') is None
            and late_since(g, now) >= ALERT_AFTER]
    state['settle_alert_day'] = day
    if not late:
        return False
    aliases = rx.load_aliases()
    kept, rows = [], []
    for g in sorted(late, key=lambda g: g.get('kickoff') or ''):
        if any(same_game(g, k, aliases) for k in kept):    # o mesmo jogo nas duas fontes conta uma vez
            continue
        kept.append(g)
        rows.append('• %s – %s (%s, %s): %s' % (g.get('home'), g.get('away'), g.get('league'),
                                               _t(g['kickoff']).astimezone(LISBON).strftime('%d/%m %H:%M'), reason(g, now)))
    text = 'Drops Pinnacle — jogos das ligas principais sem resultado há mais de 12 h (%d):\n%s' % (len(rows), '\n'.join(rows[:25]))
    send(text)
    log('aviso de liquidação enviado (%d jogos)' % len(rows))
    return True
