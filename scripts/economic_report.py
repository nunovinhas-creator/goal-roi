"""Relatório do protocolo económico pré-registado (protocol/economico-2026-11-30.json). Só leitura.

Por grupo (P_LIVE, STAKE, OG18, PP_CONTRA): jogos desde o início do protocolo, liquidados, ROI à odd anunciada,
ROI ao preço executável (Polymarket medido pela sombra; resto à odd anunciada x 0,95), CLV (só onde há preço de
fecho medido) com IC bootstrap agrupado por jogo ao nível de Bonferroni, e o estado face às regras de decisão.
Não altera dados nem critérios. Uso: python -m scripts.economic_report [--json saída.json]
"""
import argparse
import csv
import json
import random
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / 'protocol' / 'economico-2026-11-30.json'
START = datetime(2026, 11, 30, 13, 36, 32, tzinfo=timezone.utc)      # merge da #134 (fbe266ae)
DECISION_DATE = datetime(2027, 1, 31, 23, 59, 59, tzinfo=timezone.utc)
HAIRCUT = 0.95
ALPHA = 0.05 / 4
DECISION_GAMES, EARLY_GAMES, EARLY_CLV = 300, 100, -0.05
OPPOSITE = {'Over': 'Under', 'Under': 'Over'}


def num(value):
    try:
        return float(str(value).replace(',', '.'))
    except (TypeError, ValueError):
        return None


def utc(value):
    try:
        dt = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def jsonl(path):
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def group_of(row):
    t, phase, odds = row['type'], row['phase'], num(row['odds'])
    if t == 'POLYMARKET' and phase == 'live':
        return 'P_LIVE'
    if t == 'STAKE_LOAD' and phase in ('pre', 'live'):
        return 'STAKE'
    if t == 'OPEN_GAME' and phase == 'live' and odds is not None and odds >= 1.80:
        return 'OG18'
    if t == 'POLYMARKET' and phase == 'pre' and row['market'] == 'Asian Total':
        return 'PP_CONTRA'
    return None


def game_key(row):
    return (row['home'], row['away'], row['date_utc'][:10])


def price_index(data):
    """(casa, fora, seleção, envio) -> (observação contemporânea, fecho)."""
    closes = {c['observation_key']: c for c in jsonl(data / 'polymarket_closes.jsonl')
              if c.get('status') == 'ok' and c.get('schema', 'goal-roi/polymarket-close/v1') == 'goal-roi/polymarket-close/v1'}
    out = {}
    for o in jsonl(data / 'polymarket_observations.jsonl'):
        if o.get('status') != 'contemporaneous' or not o.get('teams'):
            continue
        sent = utc(o.get('signal_sent_utc'))
        key = (o['teams'][0], o['teams'][1], o.get('selection'), sent)
        out[key] = (o, closes.get(o['key']))
    return out


def evaluate(rows, prices):
    """-> {grupo: [linhas por jogo]} com resultado, odd anunciada, odd executável e CLV."""
    groups = {g: {} for g in ('P_LIVE', 'STAKE', 'OG18', 'PP_CONTRA')}
    for row in rows:
        sent = utc(row['date_utc'])
        group = group_of(row)
        if group is None or sent is None or sent < START or row['in_roi'] != 'sim' or num(row['odds']) is None:
            continue
        key = game_key(row)
        if key in groups[group]:                      # só o primeiro sinal de cada jogo em cada grupo
            continue
        odds, units = num(row['odds']), num(row['units'])
        settled = row['result'] in ('ganha', 'perdida', 'devolvida') and units is not None
        obs, close = prices.get((row['home'], row['away'], row['selection'], sent), (None, None))
        item = {'game': key, 'sent': row['date_utc'], 'settled': settled, 'odds': odds, 'result': row['result'],
                'units_announced': units if settled else None, 'units_exec': None, 'clv': None, 'priced': False}
        if group == 'PP_CONTRA':
            # Lado oposto: só com preço medido (ask oposto = 1 - bid); sem medição não há odd para o outro lado.
            opp_ask = num((obs or {}).get('quote', {}).get('best_bid')) if obs else None
            if opp_ask is not None and 0 <= opp_ask < 1:
                opp_odds = 1 / (1 - opp_ask)
                item['priced'] = True
                if settled:
                    item['units_exec'] = {'ganha': -1.0, 'perdida': opp_odds - 1, 'devolvida': 0.0}[row['result']]
                    item['units_announced'] = item['units_exec']
            else:
                item['units_announced'] = None
            if close is not None and close.get('clv_opposite_gross') is not None:
                item['clv'] = num(close['clv_opposite_gross'])
        else:
            net = num(((obs or {}).get('quote') or {}).get('fills', [{}])[0].get('net_decimal_odds')) if obs else None
            if settled:
                if net:
                    item['priced'] = True
                    item['units_exec'] = {'ganha': net - 1, 'perdida': -1.0, 'devolvida': 0.0}[row['result']]
                elif units > 0 and odds > 1:
                    item['units_exec'] = units * (odds * HAIRCUT - 1) / (odds - 1)
                else:
                    item['units_exec'] = units
            if close is not None and close.get('clv_selected_net') is not None:
                item['clv'] = num(close['clv_selected_net'])
        groups[group][key] = item
    return {g: list(v.values()) for g, v in groups.items()}


def bootstrap_ci(values, level, reps=4000, seed=7):
    if len(values) < 2:
        return None
    rnd = random.Random(seed)
    means = sorted(sum(rnd.choice(values) for _ in values) / len(values) for _ in range(reps))
    lo, hi = (1 - level) / 2, 1 - (1 - level) / 2
    return [round(means[int(lo * (reps - 1))], 4), round(means[int(hi * (reps - 1))], 4)]


def summarise(items, now):
    settled = [i for i in items if i['units_exec'] is not None]
    ann = [i['units_announced'] for i in settled if i['units_announced'] is not None]
    exe = [i['units_exec'] for i in settled]
    clv = [i['clv'] for i in items if i['clv'] is not None]
    mean = lambda v: round(sum(v) / len(v), 4) if v else None
    clv_ci = bootstrap_ci(clv, 1 - ALPHA)
    roi_ci = bootstrap_ci(exe, 0.90)
    n = len(settled)
    if n >= EARLY_GAMES and clv and mean(clv) < EARLY_CLV:
        state = 'PARAR (corte aos 100 jogos: CLV < -5 %)'
    elif n >= DECISION_GAMES or now >= DECISION_DATE:
        ok_clv = bool(clv) and mean(clv) > 0 and clv_ci and clv_ci[0] > 0
        halves = [exe[:len(exe) // 2], exe[len(exe) // 2:]]
        ok_roi = mean(exe) is not None and mean(exe) > 0 and all(h and sum(h) > 0 for h in halves)
        state = 'CANDIDATO' if ok_clv and ok_roi else 'PARAR'
    else:
        state = 'a recolher'
    return {'signals_games': len(items), 'settled_games': n, 'priced_games': sum(1 for i in items if i['priced']),
            'roi_announced': mean(ann), 'roi_exec': mean(exe), 'roi_exec_ci90': roi_ci,
            'clv_games': len(clv), 'clv_mean': mean(clv), 'clv_ci_bonferroni': clv_ci, 'state': state}


def build(root=ROOT, now=None):
    now = now or datetime.now(timezone.utc)
    with (root / 'docs' / 'bets.csv').open(encoding='utf-8') as f:
        rows = list(csv.DictReader(f, delimiter=';'))
    groups = evaluate(rows, price_index(root / 'data'))
    return {'protocol': 'protocol/economico-2026-11-30.json', 'start_utc': START.isoformat(), 'as_of_utc': now.isoformat(),
            'groups': {g: summarise(v, now) for g, v in groups.items()},
            'verdict': 'RENTABILIDADE NÃO DEMONSTRADA — NENHUMA ESTRATÉGIA VALIDADA.'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--json')
    args = parser.parse_args(argv)
    report = build()
    text = json.dumps(report, ensure_ascii=False, indent=1)
    if args.json:
        Path(args.json).write_text(text + '\n', encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
