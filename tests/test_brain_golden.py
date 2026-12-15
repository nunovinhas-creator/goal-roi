"""F8: golden test of brain.evaluate before any optimisation (P1-P3).

Input: a fixed real-data sample (tests/fixtures/brain-golden/input.json.gz: 3236 signals of 1400 matches up to
15/12/2026 18:00 UTC and 300 registry hypotheses, 80 of them with at most one condition so that some reach the status
rules). Expected: the canonical JSON of the full output, by SHA-256, plus a readable per-hypothesis summary so that a
failure shows which hypothesis changed.

The exact hashes depend on the Python version family: since 3.12, sum() of floats uses compensated summation, which
moves a few values rounded to 4 decimals by one unit in the last digit. Production and CI run 3.11. The per-hypothesis
summary (rounded to 6 decimals before comparing) is the same for both. Regenerate ONLY for an intended change of results,
once with each interpreter:

    python3.11 tests/test_brain_golden.py --regenerate
    python3.13 tests/test_brain_golden.py --regenerate
"""
import gzip
import hashlib
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

from scangoal import brain

HERE = Path(__file__).parent / 'fixtures' / 'brain-golden'
MIN_SETTLED = 5
FAMILY = 'py3.11' if sys.version_info < (3, 12) else 'py3.12+'   # see the module docstring


def canon(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      default=lambda x: sorted(x, key=str) if isinstance(x, (set, frozenset)) else str(x))


def run():
    fx = json.loads(gzip.decompress((HERE / 'input.json.gz').read_bytes()))
    as_of = datetime.fromisoformat(fx['as_of'])
    full = brain.evaluate(fx['signals'], fx['registry'], MIN_SETTLED, as_of=as_of)
    exploratory = brain.evaluate(fx['signals'], fx['registry'], MIN_SETTLED, as_of=as_of, exploratory=True)
    summary = {r['id']: [r.get('games'), r.get('hits'), r.get('n'), r['status'], r.get('pending_status'),
                         None if r.get('roi') is None else round(r['roi'], 6),
                         None if r.get('prob_above') is None else round(r['prob_above'], 6)] for r in full[0]}
    return {'full_sha256': hashlib.sha256(canon(full).encode()).hexdigest(),
            'exploratory_sha256': hashlib.sha256(canon(exploratory).encode()).hexdigest(),
            'tested': full[1], 'summary': summary}


class BrainGolden(unittest.TestCase):
    def test_evaluate_output_is_unchanged(self):
        expected = json.loads((HERE / 'expected.json').read_text(encoding='utf-8'))
        got = run()
        self.assertEqual(got['tested'], expected['tested'])
        changed = {h: (expected['summary'].get(h), got['summary'].get(h))
                   for h in set(expected['summary']) | set(got['summary'])
                   if expected['summary'].get(h) != got['summary'].get(h)}
        self.assertEqual(changed, {})
        self.assertIn(FAMILY, expected['sha256'], 'regenerate the hashes with this Python version family')
        self.assertEqual([got['full_sha256'], got['exploratory_sha256']], expected['sha256'][FAMILY])

    def test_fixture_exercises_the_status_rules(self):
        expected = json.loads((HERE / 'expected.json').read_text(encoding='utf-8'))
        self.assertGreater(expected['tested'], 30)
        self.assertGreater(len({row[3] for row in expected['summary'].values()}), 1)


if __name__ == '__main__':
    if '--regenerate' in sys.argv:
        path = HERE / 'expected.json'
        old = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}
        got = run()
        if old.get('summary') not in (None, got['summary']) or old.get('tested') not in (None, got['tested']):
            old = {}                                       # results changed: start again, other family must regenerate
        hashes = dict(old.get('sha256') or {}, **{FAMILY: [got['full_sha256'], got['exploratory_sha256']]})
        path.write_text(json.dumps({'tested': got['tested'], 'summary': got['summary'], 'sha256': hashes},
                                   indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print('regenerated', path, FAMILY)
    else:
        unittest.main()
