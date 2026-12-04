"""Resultado final dos jogos das quedas de odds (drop_patterns): BSD primeiro, Highlightly como reserva. Só leitura.

Para cada jogo com aposta cujo início foi há mais de 2,5 h (e há menos de 14 dias), lê os eventos terminados desse dia e
aceita um único evento com as duas equipas iguais (normalização + aliases revistos) e início a menos de 2 h do início
anunciado na mensagem. O nome da competição não entra (as mensagens só dizem "Cup", "Apertura"...).

04/12/2026: antes lia os dias do mais recente para o mais antigo e recomeçava sempre na página 0 com 6 pedidos por
execução; o dia mais recente gastava o orçamento todo e os dias anteriores nunca eram lidos (122 jogos pendentes, 16
liquidados). Agora:
- os dias são lidos do mais antigo para o mais recente e a posição de leitura (offset) de cada dia fica guardada, de modo
  que cada execução continua onde a anterior parou; um dia lido até ao fim é relido passadas RESCAN horas se ainda tiver
  jogos por liquidar (resultados que chegam tarde);
- um jogo que a BSD não tenha depois de uma leitura completa do seu dia é procurado na Highlightly (mesmas regras), com
  orçamento próprio pequeno, para não tirar pedidos ao results_hl.
Grava data/drop_results.json {results: {game_key: {ft, source, ...}}, scan: {...}, scan_hl: {...}}.
Sem nenhuma chave, não faz nada; com uma só, usa essa.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from . import drop_patterns as dp
from . import results_bsd as bsd
from . import results_hl as hl
from .store import data_dir, message_rows

FILE = 'drop_results.json'
MAX_REQUESTS = int(os.environ.get('DROP_RESULTS_MAX_REQUESTS', '12'))
HL_MAX_REQUESTS = int(os.environ.get('DROP_RESULTS_HL_MAX_REQUESTS', '4'))
HL_MIN_REMAINING = 30            # deixa pedidos diários da Highlightly ao results_hl
MIN_INTERVAL = timedelta(minutes=int(os.environ.get('DROP_RESULTS_MIN_INTERVAL_MIN', '55')))
AFTER_KICKOFF = timedelta(hours=2, minutes=30)
MAX_AGE = timedelta(days=14)     # cobre o arquivo desde 25/11 e as ligas que publicam tarde
KICKOFF_TOLERANCE = timedelta(hours=2)
RESCAN = timedelta(hours=12)
UTC = timezone.utc


def load(path):
    try:
        state = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    state.setdefault('results', {})
    state.setdefault('last_run_utc', None)
    state.setdefault('scan', {})
    state.setdefault('scan_hl', {})
    return state


def pending(drops, results, now):
    out = {}
    for d in drops:
        if not d.get('bet'):
            continue
        key = dp.game_key(d)
        kick = datetime.fromisoformat(d['kickoff_utc'])
        if key in results or not (now - MAX_AGE <= kick <= now - AFTER_KICKOFF):
            continue
        out.setdefault(key, d)
    return out


def match(target, events, aliases):
    """-> evento único da BSD para a queda, ou None."""
    def keys(name):
        base = bsd.norm_team(name)
        return {base} | {bsd.norm_team(a) for a in aliases.get(base, ())}
    home, away = keys(target['home']), keys(target['away'])
    kick = datetime.fromisoformat(target['kickoff_utc'])
    found = {}
    for ev in events:
        if not isinstance(ev, dict) or type(ev.get('id')) is not int:
            continue
        ko = bsd.kickoff_of(ev)
        if ko is None or abs(ko - kick) > KICKOFF_TOLERANCE:
            continue
        if bsd.norm_team(bsd.name_of(ev, 'home_team')) in home and bsd.norm_team(bsd.name_of(ev, 'away_team')) in away:
            found[ev['id']] = ev
    return next(iter(found.values())) if len(found) == 1 else None


def _cursor(scans, day, now):
    """-> offset onde continuar a ler o dia, ou None se o dia foi lido até ao fim há menos de RESCAN."""
    cur = scans.get(day) or {}
    done = cur.get('complete_at')
    if done:
        if now - datetime.fromisoformat(done) < RESCAN:
            return None
        return 0
    return int(cur.get('offset') or 0)


def _settle_page(events, targets, day, state, source, now, aliases):
    matched = 0
    for key, target in targets.items():
        if target['kickoff_utc'][:10] != day or key in state['results']:
            continue
        ev = match(target, events, aliases)
        ft = bsd.score_of(ev) if ev else None
        if ft:
            state['results'][key] = {'ft': ft, 'source': source, 'bsd_id': ev['id'], 'event_date': ev.get('event_date'),
                                     'home': bsd.name_of(ev, 'home_team'), 'away': bsd.name_of(ev, 'away_team'),
                                     'matched_at_utc': now.isoformat(timespec='seconds')}
            matched += 1
    return matched


def _scan(days, targets, state, scans_key, source, page, budget, now, aliases):
    """Lê páginas dia a dia a partir do offset guardado. page(day, offset) -> (eventos, há_mais, parar)."""
    scans = state[scans_key]
    requests, matched, stopped = 0, 0, None
    for day in days:
        if not any(t['kickoff_utc'][:10] == day and k not in state['results'] for k, t in targets.items()):
            continue
        offset = _cursor(scans, day, now)
        if offset is None:
            continue
        scans[day] = {'offset': offset, 'complete_at': None}
        while True:
            if requests >= budget:
                stopped = 'max_requests'
                break
            events, more, stop = page(day, offset)
            if stop:
                stopped = stop
                break
            requests += 1
            matched += _settle_page(events, targets, day, state, source, now, aliases)
            offset += len(events)
            scans[day] = {'offset': offset, 'complete_at': None}
            if not events or not more:
                scans[day] = {'offset': offset, 'complete_at': now.isoformat(timespec='seconds')}
                break
        if stopped:
            break
    return {'requests': requests, 'matched': matched, 'stopped': stopped}


def run(fetch=bsd.request_json, now=None, token=None, rows=None, hl_fetch=hl.request_json, hl_token=None):
    now = now or datetime.now(UTC)
    token = (token if token is not None else os.environ.get('BSD_API_KEY', '')).strip()
    hl_token = (hl_token if hl_token is not None else os.environ.get('HIGHLIGHTLY_KEY', '')).strip()
    if not token and not hl_token:
        print('DROP_RESULTS_NOT_CONFIGURED')
        return None
    path = data_dir() / FILE
    state = load(path)
    if state['last_run_utc'] and now - datetime.fromisoformat(state['last_run_utc']) < MIN_INTERVAL:
        print('DROP_RESULTS_SKIPPED_TOO_SOON')
        return state
    if rows is None:
        rows = [r for _, r in message_rows(data_dir() / 'messages.jsonl')]
    targets = pending(dp.collect(rows), state['results'], now)
    aliases = bsd.load_aliases()
    oldest = (now - MAX_AGE).date().isoformat()
    for store in ('scan', 'scan_hl'):                          # esquece dias fora da janela
        state[store] = {d: v for d, v in state[store].items() if d >= oldest}
    days = sorted({t['kickoff_utc'][:10] for t in targets.values()})          # do mais antigo para o mais recente
    stats = {'targets': len(targets)}

    def save():
        state['last_run_utc'] = now.isoformat(timespec='seconds')
        state['stats'] = stats
        path.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')

    if token:
        def bsd_page(day, offset):
            payload = fetch(bsd.ROOT + '?' + urlencode({'date_from': day, 'date_to': day, 'status': 'finished',
                                                        'limit': bsd.PAGE_SIZE, 'offset': offset}), token)
            if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
                raise bsd.BSDError('unexpected list shape')
            return payload['results'], bool(payload.get('next')), None
        try:
            stats['bsd'] = _scan(days, targets, state, 'scan', 'BSD', bsd_page, MAX_REQUESTS, now, aliases)
        except bsd.BSDError as exc:                            # guarda o que já foi lido; a Highlightly ainda corre
            stats['bsd'] = {'error': str(exc)}

    if hl_token:
        remaining = {'n': None}
        def hl_page(day, offset):
            if remaining['n'] is not None and remaining['n'] < HL_MIN_REMAINING:
                return [], False, 'daily_quota_low'
            payload, remaining['n'] = hl_fetch({'date': day, 'limit': hl.PAGE_SIZE, 'offset': offset}, hl_token)
            data = payload.get('data') if isinstance(payload, dict) else None
            if not isinstance(data, list):
                raise hl.HLError('unexpected list shape')
            total = (payload.get('pagination') or {}).get('totalCount')
            events = [hl.to_event(m) for m in data if isinstance(m, dict)]
            return events, isinstance(total, int) and offset + len(data) < total, None
        # Só dias que a BSD já leu até ao fim (ou todos, sem chave BSD): a Highlightly é a reserva.
        hl_days = [d for d in days if not token or (state['scan'].get(d) or {}).get('complete_at')]
        try:
            stats['hl'] = _scan(hl_days, targets, state, 'scan_hl', 'Highlightly', hl_page, HL_MAX_REQUESTS, now, aliases)
        except hl.HLError as exc:
            stats['hl'] = {'error': str(exc)}

    stats['still_pending'] = sum(1 for k in targets if k not in state['results'])
    save()
    if all('error' in stats.get(s_, {'error': 1}) for s_ in ('bsd', 'hl') if s_ in stats):
        print('DROP_RESULTS_FAILED', json.dumps(stats))
        raise SystemExit(3)
    print('DROP_RESULTS_OK', json.dumps(stats))
    return state


def load_results():
    return load(data_dir() / FILE)['results']


def main():
    try:
        run()
    except (bsd.BSDError, hl.HLError) as exc:
        print('DROP_RESULTS_FAILED', exc)
        raise SystemExit(3)


if __name__ == '__main__':
    main()
