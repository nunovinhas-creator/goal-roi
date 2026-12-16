"""P10 (3rd step): brain memory saved between runs is JSON with the code version; anything doubtful is ignored."""
import gzip
import json
import os
import tempfile
import unittest
from pathlib import Path

from scangoal import brain
from test_brain_golden import MIN_SETTLED, canon
from test_brain_steps_memory import fixture


class MemoryFile(unittest.TestCase):
    def setUp(self):
        brain._STEPS_CACHE.clear()
        brain._TOUCHED.clear()
        brain.MEMORY = True
        self.addCleanup(brain._STEPS_CACHE.clear)
        self.addCleanup(brain._TOUCHED.clear)
        self.addCleanup(setattr, brain, 'MEMORY', False)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / 'memory.json.gz'

    def fresh_process(self):
        brain._STEPS_CACHE.clear()
        brain._TOUCHED.clear()

    def test_round_trip_gives_identical_output_from_memory_only(self):
        signals, registry, as_of = fixture()
        expected = canon(brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of))
        saved = brain.save_memory(self.path)
        self.assertGreater(saved, 30)
        self.fresh_process()
        self.assertEqual(brain.load_memory(self.path), saved)
        calls = []
        real = brain.game_steps
        brain.game_steps = lambda *a, **k: calls.append(1) or real(*a, **k)
        try:
            got = canon(brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of))
        finally:
            brain.game_steps = real
        self.assertEqual(got, expected)
        self.assertEqual(calls, [])

    def test_values_keep_their_types(self):
        from datetime import datetime, timezone
        value = [(31, 0.5, '2026-01-01T00:00:00+00:00', {'at': datetime(2026, 1, 1, tzinfo=timezone.utc), 'prospective_games': 2})]
        self.assertEqual(brain._decode(json.loads(json.dumps(brain._encode(value)))), value)
        self.assertIsInstance(brain._decode(json.loads(json.dumps(brain._encode(value))))[0], tuple)

    def write(self, **data):
        with gzip.open(self.path, 'wt', encoding='utf-8') as handle:
            json.dump(data, handle)

    def test_other_code_version_is_ignored(self):
        self.write(format=brain.MEMORY_FORMAT, code='0' * 64, entries={'summary|x': {'n': 1}})
        self.assertEqual(brain.load_memory(self.path), 0)
        self.assertEqual(len(brain._STEPS_CACHE), 0)

    def test_other_format_corrupt_or_missing_file_is_ignored(self):
        self.write(format='other', code=brain.code_version(), entries={})
        self.assertEqual(brain.load_memory(self.path), 0)
        self.path.write_bytes(b'not gzip')
        self.assertEqual(brain.load_memory(self.path), 0)
        self.assertEqual(brain.load_memory(Path(self.dir.name) / 'absent.json.gz'), 0)
        self.assertEqual(len(brain._STEPS_CACHE), 0)

    def test_only_entries_used_by_this_process_are_saved(self):
        self.write(format=brain.MEMORY_FORMAT, code=brain.code_version(), entries={'summary|stale': {'n': 1}})
        self.assertEqual(brain.load_memory(self.path), 1)
        signals, registry, as_of = fixture()
        brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)
        brain.save_memory(self.path)
        with gzip.open(self.path, 'rt', encoding='utf-8') as handle:
            self.assertNotIn('summary|stale', json.load(handle)['entries'])

    def test_process_that_evaluated_nothing_keeps_the_file(self):
        """Production on 16/12: the report step saved the memory, then watch (no new messages, no rebuild) saved it
        again with nothing touched and wiped it; every collection started cold."""
        signals, registry, as_of = fixture()
        brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)
        saved = brain.save_memory(self.path)                    # report step
        self.fresh_process()                                     # watch: loads, never rebuilds
        self.assertEqual(brain.load_memory(self.path), saved)
        self.assertEqual(brain.save_memory(self.path), 0)
        self.fresh_process()                                     # next collection
        self.assertEqual(brain.load_memory(self.path), saved)

    def test_save_is_atomic(self):
        signals, registry, as_of = fixture()
        brain.evaluate(signals, registry, MIN_SETTLED, as_of=as_of)
        brain.save_memory(self.path)
        self.assertEqual(sorted(os.listdir(self.dir.name)), ['memory.json.gz'])


if __name__ == '__main__':
    unittest.main()
