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
JOURNAL = 'polymarket_closes.jsonl'
BEFORE_KICKOFF = timedelta(minutes=1)     # alvo do fecho no pré-jogo
LIVE_AFTER_READ = timedelta(minutes=5)    # alvo do fecho ao vivo: 5 min depois da primeira leitura do sinal
DUE_AFTER = timedelta(minutes=5)          # só se pede depois do início (o histórico já tem o ponto)
MAX_POINT_AGE = timedelta(minutes=30)     # ponto mais antigo aceite antes do alvo
GIVE_UP_AFTER = timedelta(hours=48)       # sem histórico até aqui: regista no_data e não volta a pedir
MAX_PER_RUN = 10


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
    return record


def valid(record):
    return (isinstance(record, dict) and record.get('schema') == SCHEMA and isinstance(record.get('key'), str)
            and record['key'] == 'close:' + str(record.get('observation_key')) and record.get('orders_sent') == 0
            and record.get('status') in ('ok', 'no_data', 'unavailable'))


def run(observations, closes, get, now, *, limit=MAX_PER_RUN):
    """-> registos novos (no máximo `limit` pedidos)."""
    out = []
    for obs in pending(observations, closes, now)[:limit]:
        record = capture(obs, get, now)
        if record is not None:
            out.append(record)
    return out
