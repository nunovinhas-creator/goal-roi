"""Preço de fecho Polymarket para o CLV (plano de 30/11/2026, protocolo económico pré-registado).

Para cada observação contemporânea da sombra (livro fresco), lê no CLOB público o histórico de preços do token
observado (`/prices-history`, só GET, sem credenciais) e grava o último ponto até ao alvo: 1 min antes do início no
pré-jogo, 5 min depois da primeira leitura do sinal ao vivo. Daí sai o CLV na seleção do sinal e na seleção oposta (grupo PP_CONTRA):

    clv_selected_gross = p_fecho / ask_entrada - 1            (odd de entrada 1/ask contra odd de fecho 1/p)
    clv_selected_net   = odd_líquida_entrada * p_fecho - 1     (comissão da 1.ª ordem simulada)
    clv_opposite_gross = (1 - p_fecho) / (1 - bid_entrada) - 1 (o ask do lado oposto é 1 - bid no CLOB binário)

O preço de fecho é o do histórico (último negócio/meio), não um ask executável: é a referência do mercado no fecho.
Nunca envia ordens. Escreve só no spool; o `ingest` do observador acrescenta ao diário append-only.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode

from . import chronology
from . import polymarket_shadow as ps

SCHEMA = 'goal-roi/polymarket-close/v1'
BOOK_SCHEMA = 'goal-roi/polymarket-close-book/v1'     # livro real no fecho ao vivo (ask executável)
JOURNAL = 'polymarket_closes.jsonl'
BEFORE_KICKOFF = timedelta(minutes=1)     # alvo do fecho no pré-jogo
LIVE_AFTER_READ = timedelta(minutes=5)    # alvo do fecho ao vivo: 5 min depois da primeira leitura do sinal
DUE_AFTER = timedelta(minutes=5)          # só se pede depois do início (o histórico já tem o ponto)
MAX_POINT_AGE = timedelta(minutes=30)     # ponto mais antigo aceite antes do alvo
GIVE_UP_AFTER = timedelta(hours=48)       # sem histórico até aqui: regista no_data e não volta a pedir
MAX_PER_RUN = 10
# Latência (auditoria externa de 30/11): preço do histórico no envio do sinal, na leitura e 2, 5 e 10 min depois.
LATENCY_MARKS = (('sent', None), ('read', timedelta(0)), ('read_2m', timedelta(minutes=2)),
                 ('read_5m', timedelta(minutes=5)), ('read_10m', timedelta(minutes=10)))
LATENCY_POINT_AGE = timedelta(minutes=10)


def _dec(value):
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return d if d.is_finite() else None


def _iso(dt):
    return dt.isoformat().replace('+00:00', 'Z')


def target_of(obs):
    """Pré-jogo: 1 min antes do início. Ao vivo: 5 min depois da primeira leitura do sinal (protocolo económico)."""
    if obs.get('phase') == 'live':
        read = chronology.parse_utc(obs.get('first_read_utc'))
        return read + LIVE_AFTER_READ if read else None
    kickoff = chronology.parse_utc(obs.get('kickoff_utc'))
    return kickoff - BEFORE_KICKOFF if kickoff else None


def key_for(observation):
    return 'close:' + observation['key']


def pending(observations, closes, now):
    """Observações contemporâneas com token e início, já com o fecho no passado e ainda sem registo de fecho."""
    done = {row.get('key') for row in closes}
    out = []
    for obs in observations:
        if obs.get('status') != 'contemporaneous' or not obs.get('token_selected') or key_for(obs) in done:
            continue
        target = target_of(obs)
        if target is None or now < target + BEFORE_KICKOFF + DUE_AFTER:
            continue
        out.append(obs)
    out.sort(key=lambda o: target_of(o))
    return out


def _entry(obs):
    quote = obs.get('quote') or {}
    fills = quote.get('fills') or []
    return (_dec(quote.get('best_ask')), _dec(quote.get('best_bid')),
            _dec(fills[0].get('net_decimal_odds')) if fills and isinstance(fills[0], dict) else None)


def _history(get, token, start, end):
    url = ps.CLOB + '/prices-history?' + urlencode({'market': token, 'startTs': int(start.timestamp()),
                                                    'endTs': int(end.timestamp()), 'fidelity': 1})
    response = get(url)
    payload = response.get('payload')
    points = []
    for point in (payload.get('history') if isinstance(payload, dict) else None) or ():
        if isinstance(point, dict):
            t, p = point.get('t'), _dec(point.get('p'))
            if isinstance(t, (int, float)) and p is not None and 0 < p < 1:
                points.append((t, p))
    return url, response, sorted(points)


def _at(points, when, max_age):
    """Último ponto até `when`, no máximo `max_age` antes. -> (t, p) ou None."""
    ok = [(t, p) for t, p in points if when.timestamp() - max_age.total_seconds() <= t <= when.timestamp()]
    return max(ok) if ok else None


def latency(obs, get):
    """Preço do token do sinal em cada marca de LATENCY_MARKS (descritivo; não decide nada). None se não der."""
    sent, read = chronology.parse_utc(obs.get('signal_sent_utc')), chronology.parse_utc(obs.get('first_read_utc'))
    if sent is None or read is None:
        return None
    try:
        url, _, points = _history(get, obs['token_selected'], sent - LATENCY_POINT_AGE, read + LATENCY_MARKS[-1][1])
    except ps.Refusal as exc:
        return {'status': 'unavailable', 'reason': exc.code}
    out = {'status': 'ok', 'source': url}
    for label, offset in LATENCY_MARKS:
        when = sent if offset is None else read + offset
        hit = _at(points, when, LATENCY_POINT_AGE)
        out[label] = ({'price': str(hit[1]), 'point_utc': _iso(datetime.fromtimestamp(hit[0], timezone.utc))}
                      if hit else None)
    return out


def capture(obs, get, now):
    """-> registo de fecho, ou None para tentar de novo mais tarde."""
    target = target_of(obs)
    kickoff = target                       # referência dos prazos de nova tentativa
    start = target - MAX_POINT_AGE
    url = ps.CLOB + '/prices-history?' + urlencode({'market': obs['token_selected'], 'startTs': int(start.timestamp()),
                                                    'endTs': int(target.timestamp()), 'fidelity': 1})
    record = {'schema': SCHEMA, 'key': key_for(obs), 'observation_key': obs['key'], 'message_id': obs.get('message_id'),
              'match_id': obs.get('match_id'), 'selection': obs.get('selection'), 'token_id': obs['token_selected'],
              'kickoff_utc': obs.get('kickoff_utc'), 'phase': obs.get('phase') or 'pre', 'target_utc': _iso(target),
              'requested_utc': _iso(now),
              'source': url, 'orders_sent': 0, 'credentials_used': False}
    try:
        response = get(url)
    except ps.Refusal as exc:
        if now - kickoff > GIVE_UP_AFTER:
            return dict(record, status='unavailable', reason=exc.code)
        return None
    history = (response.get('payload') or {}).get('history') if isinstance(response.get('payload'), dict) else None
    points = []
    for point in history or ():
        if not isinstance(point, dict):
            continue
        t, p = point.get('t'), _dec(point.get('p'))
        if isinstance(t, (int, float)) and p is not None and 0 < p < 1 and start.timestamp() <= t <= target.timestamp():
            points.append((t, p))
    if not points:
        if now - kickoff > GIVE_UP_AFTER:
            return dict(record, status='no_data', reason='no_point_in_window')
        return None
    t, p = max(points)
    record.update(status='ok', point_utc=_iso(datetime.fromtimestamp(t, timezone.utc)),
        close_price=str(p), close_odds_selected=str(round(1 / p, 4)), close_odds_opposite=str(round(1 / (1 - p), 4)),
        response_sha256=response.get('sha256'))
    ask, bid, net = _entry(obs)
    if ask and 0 < ask < 1:
        record['entry_ask'] = str(ask)
        record['clv_selected_gross'] = str(round(p / ask - 1, 4))
    if net:
        record['entry_net_odds'] = str(net)
        record['clv_selected_net'] = str(round(net * p - 1, 4))
    if bid is not None and 0 <= bid < 1:
        record['entry_opposite_ask'] = str(1 - bid)
        record['clv_opposite_gross'] = str(round((1 - p) / (1 - bid) - 1, 4))
    record['close_basis'] = 'prices-history (último ponto: negócio/meio, não ask)'
    read = chronology.parse_utc(obs.get('first_read_utc'))
    if read is not None and now >= read + LATENCY_MARKS[-1][1] + DUE_AFTER:
        record['latency'] = latency(obs, get)
    return record


def book_close(obs, get, now):
    """Ao vivo: livro real do token do sinal no alvo do fecho (5 min depois da leitura). CLV pelo ask executável."""
    token = obs.get('token_selected')
    record = {'schema': BOOK_SCHEMA, 'key': 'closebook:' + obs['key'], 'observation_key': obs['key'],
              'message_id': obs.get('message_id'), 'match_id': obs.get('match_id'), 'selection': obs.get('selection'),
              'token_id': token, 'phase': 'live', 'requested_utc': _iso(now), 'orders_sent': 0, 'credentials_used': False}
    try:
        response = get(ps.CLOB + '/book?' + urlencode({'token_id': token}))
        book = response.get('payload')
        if not isinstance(book, dict) or book.get('asset_id') != token or book.get('market') != obs.get('condition_id'):
            raise ps.Refusal('book_identity_mismatch')
        asks = [_dec(level.get('price')) for level in book.get('asks') or [] if isinstance(level, dict)]
        bids = [_dec(level.get('price')) for level in book.get('bids') or [] if isinstance(level, dict)]
        asks, bids = [a for a in asks if a and 0 < a < 1], [b for b in bids if b and 0 < b < 1]
        if not asks:
            raise ps.Refusal('book_no_asks')
    except ps.Refusal as exc:
        return dict(record, status='unavailable', reason=exc.code)
    ask, bid = min(asks), (max(bids) if bids else None)
    record.update(status='ok', best_ask=str(ask), best_bid=str(bid) if bid is not None else None,
                  received_utc=_iso(response['received_utc']) if hasattr(response.get('received_utc'), 'isoformat')
                  else response.get('received_utc'), book_hash=book.get('hash'), source_ms=book.get('timestamp'))
    entry = _dec((obs.get('quote') or {}).get('best_ask'))
    if entry and 0 < entry < 1:
        record['entry_ask'] = str(entry)
        record['clv_ask_gross'] = str(round(ask / entry - 1, 4))      # odd de entrada / odd de compra no fecho - 1
    return record


def valid(record):
    if not isinstance(record, dict) or record.get('orders_sent') != 0 or not isinstance(record.get('key'), str):
        return False
    prefix = {SCHEMA: 'close:', BOOK_SCHEMA: 'closebook:'}.get(record.get('schema'))
    return (prefix is not None and record['key'] == prefix + str(record.get('observation_key'))
            and record.get('status') in ('ok', 'no_data', 'unavailable'))


def run(observations, closes, get, now, *, limit=MAX_PER_RUN):
    """-> registos novos (no máximo `limit` pedidos)."""
    out = []
    for obs in pending(observations, closes, now)[:limit]:
        record = capture(obs, get, now)
        if record is not None:
            out.append(record)
    return out
