"""P10 (first step): game_steps is remembered by the content fingerprint of the hypothesis's signals, never approximately."""
import gzip
import json
import unittest
from datetime import datetime

from scangoal import brain
from test_brain_golden import HERE, MIN_SETTLED, canon


def fixture():
    fx = json.loads(gzip.decompress((HERE / 'input.json.gz').read_bytes()))
    return fx['signals'], fx['registry'], datetime.fromisoformat(fx['as_of'])


class StepsMemory(unittest.TestCase):
    def setUp(self):
        brain._STEPS_CACHE.clear()
        brain.MEMORY = True
        self.addCleanup(brain._STEPS_CACHE.clear)
        self.addCleanup(setattr, brain, 'MEMORY', False)

    def test_memory_is_off_by_default_and_stores_nothing(self):
        brain.MEMORY = False
        signals, registry, as_of = fixture()
        brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)
        self.assertEqual(len(brain._STEPS_CACHE), 0)

    def test_second_evaluation_hits_the_memory_and_gives_the_same_output(self):
        signals, registry, as_of = fixture()
        first = canon(brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of))
        stored = len(brain._STEPS_CACHE)
        self.assertGreater(stored, 30)
        calls = []
        real = brain.game_steps
        brain.game_steps = lambda *a, **k: calls.append(1) or real(*a, **k)
        try:
            second = canon(brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of))
        finally:
            brain.game_steps = real
        self.assertEqual(first, second)
        self.assertEqual(calls, [])                                   # every hypothesis came from memory

    def test_changed_signal_content_is_a_miss(self):
        signals, registry, as_of = fixture()
        brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)
        changed = [dict(b, w=None) if b.get('w') is not None else b for b in signals]
        fresh_cache = dict(brain._STEPS_CACHE)
        brain._STEPS_CACHE.clear()
        expected = canon(brain.evaluate(changed, registry, MIN_SETTLED, as_of=as_of))
        brain._STEPS_CACHE.clear()
        brain._STEPS_CACHE.update(fresh_cache)                       # memory full of the old content
        self.assertEqual(canon(brain.evaluate(changed, registry, MIN_SETTLED, as_of=as_of)), expected)

    def test_change_outside_the_hypothesis_but_in_its_family_refreshes_prob_adds(self):
        """The case measured on 15/12: same signals for the hypothesis, another signal of the family changed."""
        signals, registry, as_of = fixture()
        core = brain.evaluate_core(signals, registry, as_of=as_of)
        rows = {r['id']: r for r in core.rows}
        key = lambda b: json.dumps(b.get('key'), default=str)
        target = next(h for h in sorted(core.matches) if rows[h]['conditions'] and rows[h].get('prob_adds') is not None
                      and rows[h]['n'] >= 10)
        inside = {key(b) for b in core.matches[target]}
        other = next(b for h in sorted(core.matches) if rows[h]['family'] == rows[target]['family']
                     for b in core.matches[h] if key(b) not in inside and b.get('w') in (1.0, -1.0))
        flip = next(i for i, b in enumerate(signals) if key(b) == key(other))
        changed = list(signals)
        changed[flip] = dict(signals[flip], w=-signals[flip]['w'])
        brain._STEPS_CACHE.clear()
        expected = brain.evaluate(changed, registry, MIN_SETTLED, as_of=as_of)
        brain._STEPS_CACHE.clear()
        before = brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)    # memory filled with the original family
        adds = lambda out: {r['id']: r['prob_adds'] for r in out[0]}
        self.assertNotEqual(adds(before)[target], adds(expected)[target])       # the target's prob_adds really depends on it
        self.assertEqual(canon(brain.evaluate(changed, registry, MIN_SETTLED, as_of=as_of)), canon(expected))

    def test_returned_steps_are_copies(self):
        b = {'match_id': 'm', 'w': 1.0, 'date_utc': '2026-01-01T00:00:00+00:00'}
        steps = brain.remembered_game_steps([b], None, [], {})
        steps.append('mutated')
        self.assertNotIn('mutated', brain.remembered_game_steps([b], None, [], {}))

    def test_value_without_reliable_fingerprint_is_computed_without_memory(self):
        class Opaque:
            pass
        b = {'match_id': 'm', 'w': 1.0, 'opaque': Opaque()}
        brain.remembered_game_steps([b], None, [], {})
        self.assertEqual(len(brain._STEPS_CACHE), 0)


if __name__ == '__main__':
    unittest.main()
