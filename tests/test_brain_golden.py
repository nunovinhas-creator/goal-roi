"""F8: golden test of brain.evaluate before any optimisation (P1-P3).

Input: a fixed real-data sample (tests/fixtures/brain-golden/input.json.gz: 3236 signals of 1400 matches up to
15/12/2026 18:00 UTC and 300 registry hypotheses, 80 of them with at most one condition so that some reach the status
rules). Expected: the canonical JSON of the full output, by SHA-256, plus a readable per-hypothesis summary so that a
failure shows which hypothesis changed. Regenerate ONLY for an intended change of results:

    python3 tests/test_brain_golden.py --regenerate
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
        self.assertEqual(got['full_sha256'], expected['full_sha256'])
        self.assertEqual(got['exploratory_sha256'], expected['exploratory_sha256'])

    def test_fixture_exercises_the_status_rules(self):
        expected = json.loads((HERE / 'expected.json').read_text(encoding='utf-8'))
        self.assertGreater(expected['tested'], 30)
        self.assertGreater(len({row[3] for row in expected['summary'].values()}), 1)


if __name__ == '__main__':
    if '--regenerate' in sys.argv:
        (HERE / 'expected.json').write_text(json.dumps(run(), indent=1, sort_keys=True) + '\n', encoding='utf-8')
        print('regenerated', HERE / 'expected.json')
    else:
        unittest.main()
