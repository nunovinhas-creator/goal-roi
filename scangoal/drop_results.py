"""Resultado final dos jogos das quedas de odds (drop_patterns), pela BSD. Só leitura da API; estado próprio.

Para cada jogo com aposta cujo início foi há mais de 2,5 h (e há menos de 3 dias), lê os eventos terminados da BSD
desse dia e aceita um único evento com as duas equipas iguais (normalização + aliases revistos) e início a menos de
2 h do início anunciado na mensagem. O nome da competição não entra (as mensagens só dizem "Cup", "Apertura"...).
Grava data/drop_results.json {game_key: {ft, source, bsd_id, event_date, home, away}}. Sem chave BSD, não faz nada.
"""
import json
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from . import drop_patterns as dp
from . import results_bsd as bsd
from .store import data_dir, message_rows

FILE = 'drop_results.json'
MAX_REQUESTS = int(os.environ.get('DROP_RESULTS_MAX_REQUESTS', '6'))
MIN_INTERVAL = timedelta(minutes=int(os.environ.get('DROP_RESULTS_MIN_INTERVAL_MIN', '55')))
AFTER_KICKOFF = timedelta(hours=2, minutes=30)
MAX_AGE = timedelta(days=7)          # inclui o arquivo desde 25/11 na primeira semana
KICKOFF_TOLERANCE = timedelta(hours=2)
UTC = timezone.utc


def load(path):
    try:
        state = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        state = {}
    state.setdefault('results', {})
    state.setdefault('last_run_utc', None)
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


def run(fetch=bsd.request_json, now=None, token=None, rows=None):
    now = now or datetime.now(UTC)
    token = (token if token is not None else os.environ.get('BSD_API_KEY', '')).strip()
    if not token:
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
    requests, matched, capped = 0, 0, False
    days = sorted({t['kickoff_utc'][:10] for t in targets.values()}, reverse=True)
    for day in days:
        events, offset = [], 0
        while True:
            if requests >= MAX_REQUESTS:
                capped = True
                break
            payload = fetch(bsd.ROOT + '?' + urlencode({'date_from': day, 'date_to': day, 'status': 'finished',
                                                        'limit': bsd.PAGE_SIZE, 'offset': offset}), token)
            requests += 1
            if not isinstance(payload, dict) or not isinstance(payload.get('results'), list):
                raise bsd.BSDError('unexpected list shape')
            events.extend(payload['results'])
            offset += len(payload['results'])
            if not payload['results'] or not payload.get('next'):
                break
        for key, target in targets.items():
            if target['kickoff_utc'][:10] != day:
                continue
            ev = match(target, events, aliases)
            ft = bsd.score_of(ev) if ev else None
            if ft:
                state['results'][key] = {'ft': ft, 'source': 'BSD', 'bsd_id': ev['id'], 'event_date': ev.get('event_date'),
                                         'home': bsd.name_of(ev, 'home_team'), 'away': bsd.name_of(ev, 'away_team'),
                                         'matched_at_utc': now.isoformat(timespec='seconds')}
                matched += 1
        if capped:
            break
    state['last_run_utc'] = now.isoformat(timespec='seconds')
    state['stats'] = {'targets': len(targets), 'matched_this_run': matched, 'requests': requests, 'page_cap_reached': capped}
    path.write_text(json.dumps(state, indent=1, ensure_ascii=False, sort_keys=True) + '\n', encoding='utf-8')
    print('DROP_RESULTS_OK', json.dumps(state['stats']))
    return state


def load_results():
    return load(data_dir() / FILE)['results']


def main():
    try:
        run()
    except bsd.BSDError as exc:
        print('DROP_RESULTS_FAILED', exc)
        raise SystemExit(3)


if __name__ == '__main__':
    main()
