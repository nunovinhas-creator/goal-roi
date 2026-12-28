"""Medição da regra «queda para mais golos na última hora → Mais de 2,5» (pedido de 23/12/2026).
Foi também alerta do Telegram até 28/12/2026; desde aí só regista (send = `quedas.silent`).

Regra: o registo de quedas múltiplas (>= 10 % em >= 2 linhas Over do mesmo jogo) aparece pela primeira vez na última hora
antes do início. Um jogo que já cumpria à entrada dessa hora fica de fora: a queda não é da última hora, só foi vista tarde
(jogos logo a seguir à meia-noite, porque o registo só olha para os jogos do próprio dia, ou recolhas em falta).

Fixada a 23/12/2026, depois de testar vários cortes nos jogos de 20 a 23/12 (ORIGEM). Só contam jogos com início desde
SINCE e a leitura faz-se aos TARGET jogos com resultado; até lá não se ajusta nada.

Corre dentro de scripts/pinnapi_live.py, logo a seguir a alerta_quedas_multiplas.notify, de onde vêm os registos. O jogo é
guardado para medição mesmo que a mensagem falhe. Cada jogo é enviado uma única vez, sempre antes do início.
"""
import datetime as dt
import html

import alerta_quedas_multiplas as quedas
import drops_brain as br
import markets as mkt
import pinnacle_drops as pd

NOME = 'queda para mais golos na última hora → Mais de 2,5'      # texto exacto pedido pelo Nuno: não mexer
BOX = 'ultima_hora'
SINCE = '2026-12-24T00:00:00Z'
LAST_H = 1.0
TARGET = 50
KEY = 'tot|2.5|over'
WATCH_H = 3              # página: jogos que ainda podem entrar
WATCH_MIN = 5.0          # % da maior queda Over para aparecer nessa lista
KEEP_DAYS = 180
TELEGRAM = {'entregue': 'enviado', 'incerta': 'incerto', quedas.SILENT: 'sem Telegram'}      # estados mostrados na página
# Jogos com resultado de 20 a 23/12, sem os registos da primeira leitura (20/12 às 11:14 UTC): nesses não se sabe quando
# a queda começou. [jogos, Mais de 1,5, Mais de 2,5]
ORIGEM = {'de': '2026-12-20', 'ate': '2026-12-23', 'ultima': [16, 15, 13], 'antes': [26, 22, 17]}


def _over(ev, kickoff):
    """Todas as linhas Over com a maior queda até agora, da que mais cai para a que menos cai."""
    card = mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff))
    out = []
    for key, c in card.items():
        vals = [c.get(k) for k in ('drop', 'd6') if c.get(k) is not None]
        if quedas.group_of(key) == 'over' and vals:
            out.append((key, max(vals)))
    return sorted(out, key=lambda x: -x[1])


def _met(lines):
    return sum(d >= quedas.DROP_MIN for _, d in lines) >= quedas.MIN_MARKETS


def met_before(ev, kickoff, at):
    """True se o jogo já cumpria à entrada da última hora (com as odds vistas até aí)."""
    limit = min(kickoff - dt.timedelta(hours=LAST_H), at)
    mk = {k: [r for r in rows if pd.utc(r[0]) < limit] for k, rows in (ev.get('mk') or {}).items()}
    return _met(_over(dict(ev, mk={k: r for k, r in mk.items() if r}), kickoff))


def message(ev, lines, odd):
    ko = pd.utc(ev.get('starts')).astimezone(quedas.LISBOA).strftime('%H:%M')
    rows = ['<b>%s</b>' % NOME,
            '<b>%s – %s</b> · %s' % (html.escape(str(ev.get('home'))), html.escape(str(ev.get('away'))), ko),
            'Queda: ' + ', '.join('Mais de %s' % quedas._num(mkt.parse(k)['line']) for k, _ in lines)]
    if odd:
        rows.append('Mais de 2,5 a %s' % ('%.2f' % odd).replace('.', ','))
    return '\n'.join(rows)


def register(state, now):
    """Passa os registos Over novos para a medição: 'jogos' (última hora) ou 'antes' (só para comparar)."""
    box = state.setdefault(BOX, {'since': SINCE, 'jogos': {}, 'antes': {}})
    for part in ('jogos', 'antes'):
        for eid in [e for e, a in box[part].items() if (pd.utc(a['kickoff']) or now) < now - dt.timedelta(days=KEEP_DAYS)]:
            del box[part][eid]
    since = pd.utc(SINCE)
    for eid, rec in ((state.get(quedas.BOX) or {}).get('sent') or {}).items():
        kickoff = pd.utc(rec.get('kickoff'))
        if not kickoff or kickoff < since:
            continue
        if eid in box['jogos']:
            box['jogos'][eid]['misto'] = 'under' in (rec.get('groups') or [])
            continue
        snd = next((s for s in rec.get('sends') or [] if 'over' in (s.get('groups') or {})), None)
        if eid in box['antes'] or not snd:
            continue
        at = pd.utc(snd['at'])
        lead = round((kickoff - at).total_seconds() / 3600, 2)
        ev = (state.get('events') or {}).get(eid)
        if lead <= LAST_H and not ev:
            continue                        # sem a série de odds não se confirma quando começou
        if lead > LAST_H or met_before(ev, kickoff, at):
            box['antes'][eid] = {'kickoff': rec['kickoff']}
            continue
        fair = br.fair(mkt.close_card(ev, kickoff, quedas._cov(ev, kickoff)), KEY, 'c')
        box['jogos'][eid] = {'kickoff': rec['kickoff'], 'home': rec.get('home'), 'away': rec.get('away'), 'league': rec.get('league'),
                             'at': snd['at'], 'lead_h': lead, 'lines': snd['groups']['over'],
                             'odd': ((snd.get('odds') or {}).get('over') or {}).get('o25'),
                             'fair': round(fair, 4) if fair else None, 'misto': 'under' in (rec.get('groups') or []), 'status': None}
    return box


def notify(state, now, send):
    """Regista os jogos novos e envia os que ainda não saíram. -> número de mensagens entregues."""
    n = 0
    for eid, a in sorted(register(state, now)['jogos'].items(), key=lambda kv: kv[1]['kickoff']):
        ev = (state.get('events') or {}).get(eid)
        if a.get('status') not in (None, 'falhou') or not ev or (pd.utc(ev.get('starts')) or now) <= now:
            continue
        a['status'] = send(message(ev, a['lines'], a['odd']))
        n += a['status'] == 'entregue'
    return n


def settle_mark(state, mark, result):
    """Troca a marca da caixa de saída (fase 1) pelo resultado real; um 'falhou' volta a tentar enquanto não começar."""
    for a in ((state.get(BOX) or {}).get('jogos') or {}).values():
        if a.get('status') == mark:
            a['status'] = result
            return


def watch(state, now):
    """Jogos de hoje que começam em breve, ainda sem registo Over e com alguma linha Over a cair."""
    sent, out = (state.get(quedas.BOX) or {}).get('sent') or {}, []
    for eid, ev in (state.get('events') or {}).items():
        kickoff = pd.utc(ev.get('starts'))
        if not kickoff or not now < kickoff <= now + dt.timedelta(hours=WATCH_H) or kickoff < pd.utc(SINCE):
            continue
        if 'over' in ((sent.get(eid) or {}).get('groups') or []):
            continue
        lines = _over(ev, kickoff)
        if not lines or lines[0][1] < WATCH_MIN or _met(lines):
            continue
        c = (ev.get('mk') or {}).get(KEY)
        out.append({'eid': eid, 'kickoff': ev['starts'], 'home': ev.get('home'), 'away': ev.get('away'), 'league': ev.get('league'),
                    'lines': [[mkt.parse(k)['line'], round(d, 1)] for k, d in lines[:3]], 'odd': c[-1][1] if c else None})
    return sorted(out, key=lambda r: (r['kickoff'], r['eid']))[:60]


def public(state, now):
    box, games, rows = state.get(BOX) or {}, state.get('games') or {}, []
    for eid, a in (box.get('jogos') or {}).items():
        ft = quedas._score(games.get(eid))
        rows.append(dict({k: a.get(k) for k in ('kickoff', 'home', 'away', 'league', 'at', 'lead_h', 'odd', 'fair', 'misto')}, eid=eid,
                         telegram=TELEGRAM.get(a.get('status'), 'por enviar'), lines=sorted(mkt.parse(k)['line'] for k, _ in a.get('lines') or []),
                         ft=ft, hit=None if ft is None else sum(ft) > 2.5))
    rows.sort(key=lambda r: (r['kickoff'], r['eid']), reverse=True)
    done = [r for r in rows if r['ft']]
    priced = [r for r in done if r['odd']]
    fair = [r for r in done if r['fair']]
    before = [ft for ft in (quedas._score(games.get(e)) for e in box.get('antes') or {}) if ft]
    count = lambda fts: [len(fts), sum(sum(f) > 1.5 for f in fts), sum(sum(f) > 2.5 for f in fts)]  # noqa: E731
    mean = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
    pl = [r['odd'] - 1 if r['hit'] else -1 for r in priced]
    return {'nome': NOME, 'since': SINCE, 'target': TARGET, 'last_h': LAST_H, 'watch_h': WATCH_H, 'watch_min': WATCH_MIN,
            'rows': rows, 'vigiar': watch(state, now), 'origem': ORIGEM,
            'teste': {'ultima': count([r['ft'] for r in done]), 'antes': count(before)},
            'summary': {'games': len(rows), 'settled': len(done), 'hits': sum(r['hit'] for r in done), 'hit': mean([r['hit'] for r in done]),
                        'fair_n': len(fair), 'fair': mean([r['fair'] for r in fair]), 'priced': len(priced),
                        'units': round(sum(pl), 2) if pl else None, 'roi': mean(pl)}}
