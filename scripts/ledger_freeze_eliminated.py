"""Fase 0 — congela os picks das estratégias eliminadas, para o ledger não depender do histórico do Git.

Uso único (o resultado fica em data/ledger/fontes/ e é versionado):

  python3 scripts/ledger_freeze_eliminated.py

- Quedas P1–P5 (apagadas a 13/12, commit 4a76a6e): corre o módulo tal como estava (4a76a6e^:scangoal/drop_patterns.py)
  sobre data/messages.jsonl, com os resultados de 4a76a6e^:data/drop_results.json e o relógio do último relatório
  que ainda tinha o bloco (as_of_utc). Confirma que os totais por padrão batem com esse relatório; senão termina com erro.
- Overs — favorito forte (apagada a 13/12, commit 75fb60a): copia o registo de origin/overs-dados:overs.json e confirma
  que os totais batem com o bloco `resultado` desse ficheiro.
"""
import hashlib
import importlib.util
import json
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / 'data' / 'ledger' / 'fontes'
DROP_COMMIT = '4a76a6e^'
OVERS_REF = 'origin/overs-dados'


def git_show(ref_path):
    return subprocess.run(['git', '-C', str(ROOT), 'show', ref_path], check=True, capture_output=True).stdout


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_old_drop_patterns():
    src = git_show(DROP_COMMIT + ':scangoal/drop_patterns.py').decode('utf-8')
    src = src.replace('from .results_bsd import norm_team', 'from scangoal.results_bsd import norm_team')
    tmp = Path(tempfile.mkdtemp()) / 'drop_patterns_old.py'
    tmp.write_text(src, encoding='utf-8')
    spec = importlib.util.spec_from_file_location('drop_patterns_old', tmp)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, sha(src.encode('utf-8'))


def freeze_p1p5():
    from scangoal import chronology
    from scangoal.store import message_rows
    dp, code_sha = load_old_drop_patterns()
    raw_results = git_show(DROP_COMMIT + ':data/drop_results.json')
    results = json.loads(raw_results)['results']
    old_report = json.loads(git_show(DROP_COMMIT + ':data/report.json'))['drop_patterns']
    now = datetime.fromisoformat(old_report['as_of_utc'])
    rows = [r for _, r in message_rows(ROOT / 'data' / 'messages.jsonl')
            if (seen := chronology.parse_utc(r.get('collected_at_utc'))) is not None and seen <= now]
    block = dp.report_block(rows, results, now)
    for key in ('drops', 'with_bet', 'with_bet_archive', 'conflicts', 'settled', 'units', 'roi', 'patterns', 'patterns_archive'):
        if block[key] != old_report[key]:
            raise SystemExit('P1–P5: %s não bate (%r vs %r)' % (key, block[key], old_report[key]))
    games, counted = [], set()
    for d in dp.collect(rows):                       # a mesma passagem de report_block, guardando todos os jogos
        key = dp.game_key(d)
        res = results.get(key) or {}
        units = dp.settle(d['bet'], res.get('ft')) if d['bet'] else None
        first = d['bet'] is not None and key not in counted
        if first:
            counted.add(key)
        if not d['bet']:
            continue                                 # sem aposta (sem padrão ou conflito): não é pick
        games.append({k: d.get(k) for k in ('competition', 'home', 'away', 'sent_utc', 'kickoff_utc', 'first_read_utc',
                                             'edited_at_first_sight', 'message_id', 'market', 'side', 'line',
                                             'odds_before', 'odds_now', 'drop_pct', 'patterns', 'action', 'bet')}
                     | {'game_key': key, 'ft': res.get('ft'), 'result_source': res.get('source'), 'units': units,
                        'counts_for_roi': first and not d['edited_at_first_sight']})
    out = {'strategy': 'QUEDAS_P1P5', 'eliminated_utc': '2026-12-13', 'removed_in_commit': '4a76a6e',
           'as_of_utc': old_report['as_of_utc'], 'prospective_from_utc': old_report['prospective_from_utc'],
           'code_sha256': code_sha, 'results_sha256': sha(raw_results),
           'reference': {k: old_report[k] for k in ('with_bet', 'with_bet_archive', 'settled', 'units', 'roi',
                                                    'patterns', 'patterns_archive')},
           'picks': games}
    return out


def freeze_overs():
    raw = git_show(OVERS_REF + ':overs.json')
    d = json.loads(raw)
    reg = d['registo']
    done = [r for r in reg if r.get('resultado') in ('ganha', 'perde')]
    if len(done) != d['resultado']['jogos'] or sum(r['resultado'] == 'ganha' for r in done) != d['resultado']['ganhas']:
        raise SystemExit('Overs favorito: o registo não bate com o bloco resultado')
    commit = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', OVERS_REF], check=True, capture_output=True,
                            text=True).stdout.strip()
    return {'strategy': 'OVERS_FAVORITO', 'eliminated_utc': '2026-12-13', 'removed_in_commit': '75fb60a',
            'source': '%s (%s):overs.json' % (OVERS_REF, commit), 'source_sha256': sha(raw),
            'generated_utc': d['gerado_em'], 'condition': d['condicao'], 'reference': d['resultado'], 'picks': reg}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in (('quedas_p1p5.json', freeze_p1p5()), ('overs_favorito.json', freeze_overs())):
        (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print('%s: %d picks' % (name, len(data['picks'])))


if __name__ == '__main__':
    main()
