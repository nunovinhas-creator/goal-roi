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
        self.addCleanup(brain._STEPS_CACHE.clear)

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
