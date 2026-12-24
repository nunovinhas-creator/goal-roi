"""Motor de classificação quantitativa de alertas de odds (pedido de 24/12/2026).

Recebe eventos de odds (alertas em texto ou movimentos tirados das fotografias da Pinnacle), agrupa-os por jogo e
direção canónica e dá a cada jogo, dentro de uma janela de tempo, um destes estados:

  CONFIRMED_3_3  critérios A, B e C na mesma direção, sem reversão
  CONFIRMED_2_3  dois deles (ou alerta agregado com >= 4 mercados e queda >= 15 %), sem reversão
  REVERSAL       sinal numa direção e, depois, contra-movimento relevante na direção oposta
  SINGLE_PULSE   só o critério A
  IGNORE         o resto (incluindo só B ou só C)

Critérios:
  A  quebra em bloco: extra_lines_same_min >= 4 ou num_markets_dropping >= 4
  B  alinhamento: >= 2 mercados distintos na mesma direção (bónus: resultado/handicap + golos)
  C  persistência (novo mínimo na mesma seleção) ou magnitude (|pp| >= 2,0 ou queda >= 14 %)
  Reversão: depois do 1.º momento em que D1 cumpre A, B ou C, um evento na direção oposta com
  num_markets_dropping >= 3 ou pct_drop >= 10.

Sem dependências do resto do repositório e determinístico: a mesma entrada dá sempre a mesma saída.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata
from dataclasses import dataclass, field

HOME, AWAY, OVER, UNDER, UNKNOWN = 'HOME', 'AWAY', 'OVER', 'UNDER', 'UNKNOWN'
DIRECTIONS = (HOME, AWAY, OVER, UNDER)                       # ordem fixa: último critério de desempate
AXES = ((HOME, AWAY), (OVER, UNDER))
OPPOSITE = {HOME: AWAY, AWAY: HOME, OVER: UNDER, UNDER: OVER}
RESULT_OR_HC, GOALS_OR_TOTAL = 'RESULT_OR_HC', 'GOALS_OR_TOTAL'
FAMILIES = (RESULT_OR_HC, GOALS_OR_TOTAL, UNKNOWN)

CONFIRMED_3_3, CONFIRMED_2_3 = 'CONFIRMED_3_3', 'CONFIRMED_2_3'
REVERSAL, SINGLE_PULSE, IGNORE = 'REVERSAL', 'SINGLE_PULSE', 'IGNORE'
STATES = (CONFIRMED_3_3, CONFIRMED_2_3, REVERSAL, SINGLE_PULSE, IGNORE)
_RANK = {CONFIRMED_3_3: 3, CONFIRMED_2_3: 2, SINGLE_PULSE: 1, IGNORE: 0}

NOISE_TAGS = frozenset({'em teste', 'só indício'})
BASE_DAY = dt.date(1970, 1, 1)                               # dia usado quando só há 'HH:MM'


@dataclass(frozen=True)
class Config:
    """Janela e limiares. Os valores por omissão são os da especificação."""
    window_minutes: float = 60
    breadth_extra_lines: int = 4          # A
    breadth_markets: int = 4              # A
    cross_markets: int = 2                # B
    strong_pp: float = 2.0                # C
    strong_pct: float = 14.0              # C
    reversal_markets: int = 3
    reversal_pct: float = 10.0
    aggregate_markets: int = 4            # atalho para CONFIRMED_2_3
    aggregate_pct: float = 15.0


# --------------------------------------------------------------------------------------------------------- contas
def pct_drop(before: float, after: float) -> float:
    """Queda da odd em percentagem (negativa se a odd subiu)."""
    return (before - after) / before * 100


def implied_delta_pp(before: float, after: float) -> float:
    """Variação da probabilidade implícita (1/odd) em pontos percentuais; positiva quando a odd desce."""
    return (1 / after - 1 / before) * 100


def _at_least(value: float | None, limit: float) -> bool:
    return value is not None and round(value, 6) >= limit


def parse_timestamp(value: dt.datetime | str, day: dt.date | None = None) -> dt.datetime:
    """datetime, ISO 8601 ou 'HH:MM' -> datetime com fuso (sem fuso = UTC)."""
    if isinstance(value, str):
        text = value.strip()
        clock = re.fullmatch(r'(\d{1,2}):(\d{2})', text)
        if clock:
            value = dt.datetime.combine(day or BASE_DAY, dt.time(int(clock[1]), int(clock[2])))
        else:
            value = dt.datetime.fromisoformat(text.replace('Z', '+00:00'))
    return value if value.tzinfo else value.replace(tzinfo=dt.timezone.utc)


def normalize_match_id(name: str) -> str:
    """'Casa – Fora', 'Casa vs Fora' e espaços a mais -> 'Casa - Fora'."""
    text = re.sub(r'\s+', ' ', str(name)).strip()
    return re.sub(r' (?:–|—|vs\.?|v) ', ' - ', text, flags=re.IGNORECASE)


# ----------------------------------------------------------------------------------------------------- mercados
def _plain(text: str) -> str:
    """Minúsculas, sem acentos, espaços simples."""
    text = unicodedata.normalize('NFKD', str(text).replace('−', '-'))
    text = ''.join(c for c in text if not unicodedata.combining(c))
    return re.sub(r'\s+', ' ', text).strip().lower()


# (expressão, direção, família, tipo de mercado). A primeira que encaixa ganha: casa/fora antes do total do jogo.
_MARKETS = tuple((re.compile(pattern), *rest) for pattern, *rest in (
    (r'\bhandicap(?: asiatico)? (?:d[eo] )?(?:fora|visitante)\b', AWAY, RESULT_OR_HC, 'handicap_fora'),
    (r'\bhandicap(?: asiatico)? (?:d[ae] )?casa\b', HOME, RESULT_OR_HC, 'handicap_casa'),
    (r'\bvitoria (?:(?:de|da|do|em) )?(?:fora|visitante)\b', AWAY, RESULT_OR_HC, '1x2_fora'),
    (r'\bvitoria (?:(?:de|da|do|em) )?casa\b', HOME, RESULT_OR_HC, '1x2_casa'),
    (r'\bfora mais de\b', AWAY, GOALS_OR_TOTAL, 'golos_fora_mais'),
    (r'\bfora menos de\b', HOME, GOALS_OR_TOTAL, 'golos_fora_menos'),      # simétrico de «Casa menos de»
    (r'\bcasa mais de\b', HOME, GOALS_OR_TOTAL, 'golos_casa_mais'),
    (r'\bcasa menos de\b', AWAY, GOALS_OR_TOTAL, 'golos_casa_menos'),
    (r'\bmais (?:de|golos)\b', OVER, GOALS_OR_TOTAL, 'total_mais'),
    (r'\bmenos (?:de|golos)\b', UNDER, GOALS_OR_TOTAL, 'total_menos'),
    (r'(?<![\w.,+-])1x(?!\w)', HOME, RESULT_OR_HC, 'dupla_1x'),
    (r'(?<![\w.,+-])x2(?!\w)', AWAY, RESULT_OR_HC, 'dupla_x2'),            # simétrico de «1X»
    (r'(?<![\w.,+:/-])12(?![\w.,:%/])', HOME, RESULT_OR_HC, 'dupla_12'),   # HOME por especificação
))
# os dois lados do mesmo mercado não são dois mercados (ex.: odd da casa a subir e odd de fora a cair)
_BOOK = {'1x2_casa': '1x2', '1x2_fora': '1x2', 'handicap_casa': 'handicap', 'handicap_fora': 'handicap',
         'golos_casa_mais': 'golos_casa', 'golos_casa_menos': 'golos_casa', 'golos_fora_mais': 'golos_fora',
         'golos_fora_menos': 'golos_fora', 'total_mais': 'total', 'total_menos': 'total',
         'dupla_1x': 'dupla', 'dupla_x2': 'dupla', 'dupla_12': 'dupla'}
_AGGREGATE = re.compile(r'\b(\d+) mercados? a cair\b')
_DESTINATION = re.compile(r'\ba cair para (.*?)(?=,|;| a maior queda|$)')
_DESTINATIONS = (
    (re.compile(r'\b(?:menos golos|menos de|under)\b'), UNDER, GOALS_OR_TOTAL),
    (re.compile(r'\b(?:mais golos|mais de|over)\b'), OVER, GOALS_OR_TOTAL),
    (re.compile(r'\b(?:fora|visitante)\b'), AWAY, RESULT_OR_HC),
    (re.compile(r'\bcasa\b'), HOME, RESULT_OR_HC),
)


@dataclass(frozen=True)
class Market:
    direction: str = UNKNOWN
    family: str = UNKNOWN
    kind: str | None = None        # tipo de mercado (None num alerta agregado ou desconhecido)
    line: float | None = None


def classify_market(description: str) -> Market:
    """Descrição em português -> direção, família, tipo de mercado e linha."""
    text = _plain(description)
    if _AGGREGATE.search(text):                      # «N mercados a cair para …»: conta a direção, não um mercado
        destination = _DESTINATION.search(text)
        for pattern, direction, family in _DESTINATIONS:
            if destination and pattern.search(destination[1]):
                return Market(direction, family)
        return Market()
    for pattern, direction, family, kind in _MARKETS:
        found = pattern.search(text)
        if found:
            line = re.match(r' ?([+-]?\d+(?:[.,]\d+)?)', text[found.end():])
            return Market(direction, family, kind, float(line[1].replace(',', '.')) if line else None)
    return Market()


# ------------------------------------------------------------------------------------------------------ eventos
@dataclass(frozen=True)
class OddsEvent:
    timestamp: dt.datetime                       # também aceita ISO 8601 ou 'HH:MM'
    match_id: str
    raw_market: str
    direction: str = UNKNOWN
    market_family: str = UNKNOWN
    odd_before: float | None = None
    odd_after: float | None = None
    extra_lines_same_min: int = 0
    num_markets_dropping: int = 1
    pct_drop: float | None = None                # calculada das odds quando não vem no alerta
    implied_prob_delta_pp: float | None = None   # idem
    status_tag: str | None = None
    market: Market = field(init=False, repr=False, compare=False)

    def __post_init__(self):
        if self.direction not in DIRECTIONS + (UNKNOWN,):
            raise ValueError('direção desconhecida: %r' % self.direction)
        if self.market_family not in FAMILIES:
            raise ValueError('família desconhecida: %r' % self.market_family)
        for name in ('odd_before', 'odd_after'):
            value = getattr(self, name)
            if value is not None and not value > 1:
                raise ValueError('%s tem de ser > 1: %r' % (name, value))
        put = object.__setattr__
        put(self, 'timestamp', parse_timestamp(self.timestamp))
        put(self, 'match_id', normalize_match_id(self.match_id))
        put(self, 'market', classify_market(self.raw_market))
        if self.odd_before is not None and self.odd_after is not None:
            if self.pct_drop is None:
                put(self, 'pct_drop', pct_drop(self.odd_before, self.odd_after))
            if self.implied_prob_delta_pp is None:
                put(self, 'implied_prob_delta_pp', implied_delta_pp(self.odd_before, self.odd_after))

    @property
    def actionable(self) -> bool:
        return self.status_tag not in NOISE_TAGS and self.direction != UNKNOWN


# ----------------------------------------------------------------------------------------------- parser de alertas
_NUMBER = r'\d+(?:[.,]\d+)?'


def _float(text: str) -> float:
    return float(text.replace(' ', '').replace(',', '.'))


def parse_alert(text: str, match_id: str, timestamp: dt.datetime | str, *, day: dt.date | None = None) -> OddsEvent:
    """Um alerta em texto -> OddsEvent.

    Se o alerta diz que a probabilidade desceu (prob. −X pp ou odd a subir), o movimento foi para o lado contrário do
    escrito: a direção é invertida («Vitória da casa … prob. −2,5 pp» conta como AWAY).
    """
    rest = _plain(text)

    def take(pattern):
        nonlocal rest
        found = re.search(pattern, rest)
        if found:
            rest = (rest[:found.start()] + ' ' + rest[found.end():]).strip()
        return found

    status = None
    for needle, tag in ((r'\bem teste\b', 'em teste'), (r'\bso indicio\b', 'só indício')):
        if take(needle):
            status = tag
    extra = take(r'(?:\be )?\bmais (\d+) linhas? no mesmo minuto\b')
    pp = take(r'(?:\bprob(?:\.|abilidade(?: implicita)?)? ?)?([+-] ?%s|%s) ?pp\b' % (_NUMBER, _NUMBER))
    odds = take(r'(?<![\d.,])(%s) ?(?:->|→|=>) ?(%s)' % (_NUMBER, _NUMBER)) or \
        take(r'\bde (\d+[.,]\d+) para (\d+[.,]\d+)')
    markets = _AGGREGATE.search(rest)
    biggest = take(r'\bmaior queda(?: foi)? de (%s) ?%%' % _NUMBER)
    drop = biggest or take(r'\b(?:queda(?: de)?|caiu|desceu) (%s) ?%%' % _NUMBER)
    market = classify_market(rest)

    before, after = (_float(odds[1]), _float(odds[2])) if odds else (None, None)
    delta = _float(pp[1]) if pp else None
    direction = market.direction
    against = delta < 0 if delta is not None else bool(odds) and after > before
    if against and direction != UNKNOWN:
        direction = OPPOSITE[direction]
    return OddsEvent(timestamp=parse_timestamp(timestamp, day), match_id=match_id, raw_market=text.strip(),
                     direction=direction, market_family=market.family, odd_before=before, odd_after=after,
                     extra_lines_same_min=int(extra[1]) if extra else 0,
                     num_markets_dropping=int(markets[1]) if markets else 1,
                     pct_drop=_float(drop[1]) if drop else None, implied_prob_delta_pp=delta, status_tag=status)


# -------------------------------------------------------------------------------------------------------- regras
@dataclass(frozen=True)
class DirectionSignal:
    """Critérios cumpridos por uma direção de um jogo."""
    direction: str
    breadth: bool = False             # A
    cross_market: bool = False        # B
    cross_family: bool = False        # bónus de B
    new_low: bool = False             # C
    magnitude: bool = False           # C
    aggregate_strong: bool = False
    markets: tuple = ()
    last_time: dt.datetime | None = None
    max_pct: float = 0.0
    max_pp: float = 0.0

    @property
    def steam(self) -> bool:
        return self.new_low or self.magnitude

    @property
    def criteria(self) -> tuple:
        return (self.breadth, self.cross_market, self.steam)

    @property
    def state(self) -> str:
        met = sum(self.criteria)
        if met == 3:
            return CONFIRMED_3_3
        if met == 2 or self.aggregate_strong:
            return CONFIRMED_2_3
        return SINGLE_PULSE if self.breadth else IGNORE


def _new_low(events) -> bool:
    """A mesma seleção volta a cair, mais tarde, para uma odd abaixo de todas as anteriores."""
    lows, pending, moment = {}, [], None
    for e in events:                                  # já por ordem de tempo
        if e.market.kind is None or e.odd_after is None or (e.odd_before is not None and e.odd_after >= e.odd_before):
            continue
        if e.timestamp != moment:                     # só compara com momentos estritamente anteriores
            for key, odd in pending:
                lows[key] = min(odd, lows.get(key, odd))
            pending, moment = [], e.timestamp
        key = (e.market.kind, e.market.line)
        if key in lows and e.odd_after < lows[key]:
            return True
        pending.append((key, e.odd_after))
    return False


def evaluate_direction(direction: str, events, config: Config = Config()) -> DirectionSignal:
    """Critérios A, B e C para os eventos (acionáveis, por ordem de tempo) de uma direção."""
    if not events:
        return DirectionSignal(direction)
    identified = [e for e in events if e.market.kind]
    markets = tuple(sorted({e.market.kind for e in identified}))
    cross = len({_BOOK.get(kind, kind) for kind in markets}) >= config.cross_markets
    return DirectionSignal(
        direction=direction,
        breadth=any(e.extra_lines_same_min >= config.breadth_extra_lines or
                    e.num_markets_dropping >= config.breadth_markets for e in events),
        cross_market=cross,
        cross_family=cross and {RESULT_OR_HC, GOALS_OR_TOTAL} <= {e.market_family for e in identified},
        new_low=_new_low(events),
        magnitude=any(_at_least(abs(e.implied_prob_delta_pp or 0), config.strong_pp) or
                      _at_least(e.pct_drop, config.strong_pct) for e in events),
        aggregate_strong=any(e.num_markets_dropping >= config.aggregate_markets and
                             _at_least(e.pct_drop, config.aggregate_pct) for e in events),
        markets=markets,
        last_time=events[-1].timestamp,
        max_pct=max((e.pct_drop or 0) for e in events),
        max_pp=max(abs(e.implied_prob_delta_pp or 0) for e in events),
    )


def _first_signal(direction, events, config):
    """1.º momento em que a direção cumpre pelo menos um critério, ou None."""
    for moment in sorted({e.timestamp for e in events}):
        if any(evaluate_direction(direction, [e for e in events if e.timestamp <= moment], config).criteria):
            return moment
    return None


def _counter_move(event: OddsEvent, config: Config) -> bool:
    return event.num_markets_dropping >= config.reversal_markets or _at_least(event.pct_drop, config.reversal_pct)


def _reversal(by_direction, config):
    """-> (direção do último movimento ou None se os dois lados mexeram ao mesmo tempo, hora, lado contrariado)."""
    found = []
    for axis in AXES:
        hit = False
        for first in axis:
            start = _first_signal(first, by_direction[first], config)
            if start is not None and any(e.timestamp > start and _counter_move(e, config)
                                         for e in by_direction[OPPOSITE[first]]):
                hit = True
        if not hit:
            continue
        events = by_direction[axis[0]] + by_direction[axis[1]]
        moment = max(e.timestamp for e in events)
        strength = {}
        for e in events:
            if e.timestamp == moment:
                value = (e.num_markets_dropping, e.pct_drop or 0)
                strength[e.direction] = max(value, strength.get(e.direction, value))
        top = max(strength.values())
        winners = [d for d, value in strength.items() if value == top]
        last = winners[0] if len(winners) == 1 else None
        found.append((moment, last, OPPOSITE[last] if last else None))
    if not found:
        return None
    moment, last, against = max(found, key=lambda x: x[0])
    return last, moment, against


@dataclass(frozen=True)
class MatchSignal:
    match_id: str
    state: str
    direction: str | None = None          # em REVERSAL: a direção do último movimento
    criteria: tuple = (False, False, False)
    bonus: bool = False
    against: str | None = None            # em REVERSAL: o lado que foi contrariado
    last_move_at: dt.datetime | None = None
    window_end: dt.datetime | None = None
    directions: dict = field(default_factory=dict)
    ignored: tuple = ()                   # ruído («em teste», «só indício», sem direção), guardado para depuração


def classify_match(events, config: Config = Config(), as_of: dt.datetime | str | None = None) -> MatchSignal:
    """Estado de um jogo na janela [as_of − window, as_of]; sem `as_of`, termina no último evento acionável."""
    events = sorted(events, key=lambda e: (e.timestamp, e.raw_market, e.direction, e.odd_after or 0))
    if not events:
        raise ValueError('sem eventos')
    match_id = events[0].match_id
    if any(e.match_id != match_id for e in events):
        raise ValueError('classify_match recebe um só jogo; usa classify() para vários')
    valid = [e for e in events if e.actionable]
    end = parse_timestamp(as_of) if as_of is not None else (valid or events)[-1].timestamp
    start = end - dt.timedelta(minutes=config.window_minutes)
    window = [e for e in events if start <= e.timestamp <= end]
    ignored = tuple(e for e in window if not e.actionable)
    by_direction = {d: [e for e in window if e.actionable and e.direction == d] for d in DIRECTIONS}
    signals = {d: evaluate_direction(d, by_direction[d], config) for d in DIRECTIONS}
    common = {'match_id': match_id, 'window_end': end, 'directions': signals, 'ignored': ignored}

    reversal = _reversal(by_direction, config)
    if reversal:
        last, moment, against = reversal
        signal = signals[last] if last else None
        return MatchSignal(state=REVERSAL, direction=last, against=against, last_move_at=moment,
                           criteria=signal.criteria if signal else (False, False, False),
                           bonus=signal.cross_family if signal else False, **common)

    def order(d):
        s = signals[d]
        stamp = s.last_time.timestamp() if s.last_time else float('-inf')
        return (_RANK[s.state], sum(s.criteria), s.cross_family, stamp, s.max_pp, s.max_pct, -DIRECTIONS.index(d))

    best = signals[max(DIRECTIONS, key=order)]
    if best.state == IGNORE:
        return MatchSignal(state=IGNORE, **common)
    return MatchSignal(state=best.state, direction=best.direction, criteria=best.criteria, bonus=best.cross_family,
                       last_move_at=best.last_time, **common)


def classify(events, config: Config = Config(), as_of: dt.datetime | str | None = None) -> dict:
    """{match_id: MatchSignal} para eventos de vários jogos."""
    games = {}
    for e in events:
        games.setdefault(e.match_id, []).append(e)
    return {match_id: classify_match(games[match_id], config, as_of) for match_id in sorted(games)}
