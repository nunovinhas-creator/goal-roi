import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scangoal import atomic_io, brain


class LoadRegistry(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / 'hypotheses.json'

    def tearDown(self):
        self.dir.cleanup()

    def test_missing_file_is_an_empty_registry(self):
        self.assertEqual(brain.load_registry(self.path), {})

    def test_valid_registry_is_returned(self):
        self.path.write_text('{"h1": {"born_utc": "2026-01-01T00:00:00+00:00"}}', encoding='utf-8')
        self.assertEqual(list(brain.load_registry(self.path)), ['h1'])

    def test_corrupt_json_fails_instead_of_returning_empty(self):
        self.path.write_text('{"h1": {"born_utc": ', encoding='utf-8')
        with self.assertRaises(brain.RegistryError):
            brain.load_registry(self.path)

    def test_non_object_fails(self):
        self.path.write_text('[]', encoding='utf-8')
        with self.assertRaises(brain.RegistryError):
            brain.load_registry(self.path)

    def test_unreadable_path_fails(self):
        self.path.mkdir()
        with self.assertRaises(brain.RegistryError):
            brain.load_registry(self.path)


class AtomicWrite(unittest.TestCase):
    def test_replaces_content_and_leaves_no_temporaries(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'r.json'
            atomic_io.write_json(path, {'a': 1})
            atomic_io.write_json(path, {'a': 2}, sort_keys=True)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'a': 2})
            self.assertEqual(os.listdir(folder), ['r.json'])

    def test_failure_mid_write_keeps_previous_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'r.json'
            atomic_io.write_json(path, {'keep': True})
            with mock.patch('scangoal.atomic_io.os.replace', side_effect=OSError('disk full')):
                with self.assertRaises(OSError):
                    atomic_io.write_json(path, {'keep': False})
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'keep': True})
            self.assertEqual(os.listdir(folder), ['r.json'])

    def test_unserialisable_value_keeps_previous_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'r.json'
            atomic_io.write_json(path, {'keep': True})
            with self.assertRaises(ValueError):
                atomic_io.write_json(path, {'x': float('nan')}, allow_nan=False)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'keep': True})


if __name__ == '__main__':
    unittest.main()
