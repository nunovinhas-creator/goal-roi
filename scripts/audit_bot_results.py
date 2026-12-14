"""Fase 1, parte 0b — auditoria dos resultados do bot contra fontes independentes (BSD, Highlightly).

  python3 scripts/audit_bot_results.py amostra    # escolhe a amostra (sem rede) -> data/ledger/auditoria_amostra.csv
  python3 scripts/audit_bot_results.py consultar --out auditoria.json    # na GitHub Actions (BSD_API_KEY, HIGHLIGHTLY_KEY)
  python3 scripts/audit_bot_results.py relatorio --consulta auditoria.json   # -> data/ledger/auditoria_resultados.csv

Amostra: picks ScanGoal do ledger com marca ✅/❌ do bot e sem resultado independente, num mercado que o marcador
final liquida. Estratificada por tipo de sinal, ~200 no total (partes iguais por tipo), semente fixa.
Consulta: as mesmas regras de identidade da recolha (scangoal.results_bsd.match_events: as duas equipas, a hora e a
competição, um único candidato; aliases revistos à mão em data/team_aliases.json). Nunca por semelhança.
Divergência = o resultado liquidado pelo marcador independente (ganha/perde) é diferente da marca do bot. Picks sem
jogo encontrado ou com devolução ficam fora da taxa e são contados à parte.
Se a divergência global ou de algum tipo for > 2 %, `relatorio` termina com código 2.
"""
import argparse
import collections
import csv
import io
import json
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import build_ledger as bl  # noqa: E402
from scangoal import results_bsd, results_hl  # noqa: E402
from scangoal.parser import settle  # noqa: E402

SEED = 20261213
TOTAL = 200
LIMIT = 0.02
SAMPLE = bl.LEDGER_DIR / 'auditoria_amostra.csv'
RESULTS = bl.LEDGER_DIR / 'auditoria_resultados.csv'
SAMPLE_COLS = ['pick_id', 'tipo', 'match_id', 'casa', 'fora', 'liga', 'inicio_utc', 'ts_sinal', 'fase', 'minuto',
               'mercado', 'seleccao', 'marca_bot', 'resultado_dashboard', 'fonte_dashboard']


def eligible_rows():
    a = type('A', (), dict(report=None, pinnacle_estado=None, pinnacle=None, pinnapi_estado=None, pinnapi=None,
                           closes=None, fontes=str(bl.FONTES)))()
    raw, _ = bl.load_inputs(a)
    report = json.loads(raw['report'])
    closes = bl.Closes({'games': {}}, {}, [])
    out = []
    for r in bl.scangoal_rows(report, closes, {}):
        b = r.bet
        if not r['marca_bot'] or r['resultado'] != 'pendente' or len(b.get('teams') or []) != 2:
            continue
        if b.get('market') is None or settle(b['market'], b['selection'], [1, 1], b['teams']) is None:
            continue                                     # o marcador final não liquida este mercado
        if b['market'].strip().lower() == 'asian handicap' and b['phase'] == 'live':
            continue                                     # ao vivo conta a partir do resultado no momento da aposta
        out.append({'pick_id': r['pick_id'], 'tipo': b['type'], 'match_id': b['match_id'], 'casa': b['teams'][0],
                    'fora': b['teams'][1], 'liga': b.get('league') or '', 'inicio_utc': b.get('kickoff_utc') or '',
                    'ts_sinal': b['date_utc'], 'fase': b.get('phase') or '',
                    'minuto': '' if b.get('minute') is None else str(b['minute']), 'mercado': b['market'],
                    'seleccao': b['selection'], 'marca_bot': r['marca_bot'],
                    'resultado_dashboard': r['resultado_dashboard'], 'fonte_dashboard': r['fonte_dashboard']})
    return out


def stratified(rows, total=TOTAL, seed=SEED):
    by = collections.defaultdict(list)
    for r in sorted(rows, key=lambda r: r['pick_id']):
        by[r['tipo']].append(r)
    rng = random.Random(seed)
    types = sorted(by)
    left, quota, picked = total, {}, []
    for i, t in enumerate(sorted(types, key=lambda t: len(by[t]))):   # partes iguais; sobra passa aos maiores
        quota[t] = min(len(by[t]), left // (len(types) - i))
        left -= quota[t]
    for t in types:
        picked += rng.sample(by[t], quota[t])
    return sorted(picked, key=lambda r: (r['tipo'], r['pick_id']))


def target_of(r):
    return {'teams': [r['casa'], r['fora']], 'date_utc': r['ts_sinal'], 'kickoff_utc': r['inicio_utc'] or None,
            'league': r['liga'], 'phase': r['fase'], 'minute': int(r['minuto']) if r['minuto'] else None}


def days_of(r):
    ref = datetime.fromisoformat(r['inicio_utc'] or r['ts_sinal'])
    return sorted({ref.date().isoformat(), (ref - timedelta(minutes=150)).date().isoformat()})


def fetch_bsd(days, token, log):
    events, requests = [], 0
    for day in days:
        offset = 0
        while True:
            for attempt in range(3):
                try:
                    payload = results_bsd.request_json(results_bsd.ROOT + '?' + urlencode(
                        {'date_from': day, 'date_to': day, 'status': 'finished', 'limit': results_bsd.PAGE_SIZE,
                         'offset': offset}), token)
                    break
                except results_bsd.BSDError as e:
                    log('BSD %s offset %d: %s (tentativa %d)' % (day, offset, e, attempt + 1))
                    time.sleep(5 * (attempt + 1))
            else:
                return events, requests, 'erro em %s' % day
            requests += 1
            page = payload.get('results') if isinstance(payload, dict) else None
            if not isinstance(page, list):
                return events, requests, 'formato inesperado em %s' % day
            events.extend(page)
            offset += len(page)
            if not page or not payload.get('next'):
                break
            time.sleep(0.5)
    return events, requests, None


def fetch_hl(days, token, log, budget=40):
    events, requests, stopped = [], 0, None
    for day in days:
        offset = 0
        while True:
            if requests >= budget:
                return events, requests, 'orçamento HL (%d pedidos) esgotado' % budget
            try:
                payload, remaining = results_hl.request_json({'date': day, 'limit': results_hl.PAGE_SIZE,
                                                              'offset': offset}, token)
            except results_hl.HLError as e:
                log('HL %s: %s' % (day, e))
                return events, requests, 'erro HL em %s (%s)' % (day, e)   # 429 = quota do dia: não insistir
            requests += 1
            page = payload.get('data') if isinstance(payload, dict) else None
            if not isinstance(page, list):
                stopped = 'formato HL inesperado em %s' % day
                break
            events.extend(results_hl.to_event(m) for m in page if isinstance(m, dict))
            total = (payload.get('pagination') or {}).get('totalCount')
            offset += len(page)
            if remaining is not None and remaining < results_hl.MIN_REMAINING:
                return events, requests, 'quota HL baixa'
            if not page or not isinstance(total, int) or offset >= total:
                break
    return events, requests, stopped


def consult(sample, log=print):
    targets = {r['match_id']: target_of(r) for r in sample}
    days = sorted({d for r in sample for d in days_of(r)})
    aliases = results_bsd.load_aliases()
    out = {'consultado_em_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'dias': days,
           'jogos': len(targets), 'fontes': {}, 'resultados': {}}
    token = os.environ.get('BSD_API_KEY', '').strip()
    if token:
        events, req, stop = fetch_bsd(days, token, log)
        found, _ = results_bsd.match_events(targets, events, aliases)
        out['fontes']['BSD'] = {'pedidos': req, 'eventos': len(events), 'paragem': stop, 'encontrados': len(found)}
        for mid, row in found.items():
            out['resultados'][mid] = {'fonte': 'BSD', 'ft': list(row['ft']), 'id': row.get('bsd_id')}
    else:
        out['fontes']['BSD'] = {'paragem': 'BSD_API_KEY em falta'}
    left = {m: t for m, t in targets.items() if m not in out['resultados']}
    hl = os.environ.get('HIGHLIGHTLY_KEY', '').strip()
    if hl and left:
        hl_days = sorted({d for r in sample if r['match_id'] in left for d in days_of(r)})
        events, req, stop = fetch_hl(hl_days, hl, log)
        found, _ = results_bsd.match_events(left, events, aliases)
        out['fontes']['HL'] = {'pedidos': req, 'eventos': len(events), 'paragem': stop, 'encontrados': len(found)}
        for mid, row in found.items():
            out['resultados'][mid] = {'fonte': 'HL', 'ft': list(row['ft']), 'id': row.get('bsd_id')}
    elif not hl:
        out['fontes']['HL'] = {'paragem': 'HIGHLIGHTLY_KEY em falta'}
    return out


def upper95(k, n):
    """Limite superior unilateral a 95 % (Clopper-Pearson) da taxa de divergência com k em n; None se n = 0."""
    if not n:
        return None
    from math import comb
    cdf = lambda p: sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k + 1))
    lo, hi = k / n, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if cdf(mid) > 0.05 else (lo, mid)
    return hi


def evaluate(sample, consulta):
    rows = []
    for r in sample:
        res = consulta['resultados'].get(r['match_id'])
        row = dict(r, fonte_independente='', ft_independente='', resultado_independente='', estado='')
        if not res:
            row['estado'] = 'sem_resultado_independente'
        else:
            w = settle(r['mercado'], r['seleccao'], res['ft'], [r['casa'], r['fora']])
            row.update(fonte_independente=res['fonte'], ft_independente='%d-%d' % tuple(res['ft']))
            if w is None:
                row['estado'] = 'nao_liquidavel'
            elif w == 0:
                row.update(resultado_independente='P', estado='devolucao')
            else:
                row['resultado_independente'] = 'W' if w > 0 else 'L'
                bot = 'W' if r['marca_bot'] == '✅' else 'L'
                row['estado'] = 'concorda' if row['resultado_independente'] == bot else 'diverge'
        rows.append(row)
    summary = {}
    for t in sorted({r['tipo'] for r in rows}) + ['TOTAL']:
        mine = [r for r in rows if t == 'TOTAL' or r['tipo'] == t]
        comp = [r for r in mine if r['estado'] in ('concorda', 'diverge')]
        div = sum(r['estado'] == 'diverge' for r in comp)
        summary[t] = {'amostra': len(mine), 'comparaveis': len(comp), 'divergencias': div,
                      'taxa': div / len(comp) if comp else None, 'limite_sup_95': upper95(div, len(comp)),
                      'conclusivo': bool(comp) and upper95(div, len(comp)) <= LIMIT,
                      'sem_resultado': sum(r['estado'] == 'sem_resultado_independente' for r in mine),
                      'devolucoes': sum(r['estado'] == 'devolucao' for r in mine)}
    return rows, summary


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest='cmd', required=True)
    sub.add_parser('amostra')
    c = sub.add_parser('consultar')
    c.add_argument('--out', required=True)
    r = sub.add_parser('relatorio')
    r.add_argument('--consulta', required=True)
    a = cli.parse_args(argv)
    if a.cmd == 'amostra':
        rows = eligible_rows()
        picked = stratified(rows)
        SAMPLE.write_text(bl.to_csv(picked, SAMPLE_COLS), encoding='utf-8')
        print('elegíveis %d; amostra %d; por tipo %s' % (len(rows), len(picked),
                                                       dict(collections.Counter(p['tipo'] for p in picked))))
        return 0
    sample = list(csv.DictReader(io.StringIO(SAMPLE.read_text(encoding='utf-8'))))
    if a.cmd == 'consultar':
        out = consult(sample)
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True), encoding='utf-8')
        print(json.dumps(out['fontes']))
        return 0
    consulta = json.loads(Path(a.consulta).read_text(encoding='utf-8'))
    rows, summary = evaluate(sample, consulta)
    cols = SAMPLE_COLS + ['fonte_independente', 'ft_independente', 'resultado_independente', 'estado']
    RESULTS.write_text(bl.to_csv(rows, cols), encoding='utf-8')
    (bl.LEDGER_DIR / 'auditoria_resumo.json').write_text(json.dumps(
        {'consulta': {k: consulta[k] for k in ('consultado_em_utc', 'dias', 'jogos', 'fontes')}, 'semente': SEED,
         'limite': LIMIT, 'por_tipo': summary}, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    for t, s in summary.items():
        print('%-12s amostra %3d comparáveis %3d divergências %2d taxa %s lim.sup.95 %s sem resultado %d' % (
            t, s['amostra'], s['comparaveis'], s['divergencias'],
            '—' if s['taxa'] is None else '%.1f %%' % (100 * s['taxa']),
            '—' if s['limite_sup_95'] is None else '%.1f %%' % (100 * s['limite_sup_95']), s['sem_resultado']))
    over = [t for t, s in summary.items() if s['taxa'] is not None and s['taxa'] > LIMIT]
    if over:
        print('DIVERGENCIA_ACIMA_DE_2PCT: %s' % ', '.join(over))
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
