"""C1: data/report.json follows the declared contract (scangoal/report_schema.py), and the doc is generated from it."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scangoal import chronology, report, report_schema

TEXT = "\n".join(("📈 🔷 Polymarket · 19 nov 2026 21:00", "A — B · Example", "Over 2.5 @1.85 · $9.9K",
                  "🧾 2 trades · market share 79%", "https://scangoal.com/match/game-1?lang=en"))


class ReportSchema(unittest.TestCase):
    def build(self, rows):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {'SCANGOAL_DATA_DIR': folder}):
            (Path(folder) / 'messages.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')
            return report.build(now=chronology.parse_utc('2026-11-19T21:00:00Z'))

    def test_built_report_follows_the_contract(self):
        rep = self.build([{'message_id': 42, 'date_utc': '2026-11-19T15:35:00Z', 'collected_at_utc': '2026-11-19T15:36:00Z', 'text': TEXT}])
        self.assertEqual(report_schema.problems(rep), [])
        self.assertEqual(rep['schema'], {'name': 'goal-roi/report', 'version': report_schema.SCHEMA_VERSION})

    def test_empty_report_follows_the_contract(self):
        self.assertEqual(report_schema.problems(self.build([])), [])

    def test_drift_is_reported(self):
        rep = self.build([])
        rep['new_key'] = 1
        del rep['daily']
        rep['brain']['tested'] = 'many'
        found = report_schema.problems(rep)
        self.assertIn('daily: missing', found)
        self.assertTrue(any(p.startswith('new_key: not declared') for p in found))
        self.assertTrue(any(p.startswith('brain.tested: str') for p in found))

    def test_doc_is_generated_from_the_contract(self):
        self.assertEqual(report_schema.DOC.read_text(encoding='utf-8'), report_schema.document(),
                         'run: python -m scangoal.report_schema --write-doc')


if __name__ == '__main__':
    unittest.main()
