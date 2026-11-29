"""O relatório tem um só formato, seja gravado pela recolha completa (report.main) ou pelas leituras rápidas (watch)."""
import json
import os
import pathlib
import tempfile
import unittest
from unittest.mock import patch

from scangoal import report, watch

SAMPLE = {'generated_at_utc': '2026-11-29T18:00:00+00:00', 'messages': 1, 'unparsed': 0, 'unique_bets': 1, 'settled_bets': 1, 'audit': {},
          'groups': {'OPEN_GAME': {'units': 1.5, 'nome': 'ação'}},
          'questions': {'Q7 Todas as apostas (referência)': {'settled': 2}}, 'lista': [1, 2.5, None]}


class SameFormat(unittest.TestCase):
    def test_watch_writes_exactly_like_report_main(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = pathlib.Path(d, 'watch.json'), pathlib.Path(d, 'data', 'report.json')
            watch.write_report(a, SAMPLE)
            with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(b.parent)}), \
                 patch.object(report, 'build', return_value=SAMPLE), patch('builtins.print'):
                cwd = os.getcwd()
                os.chdir(d)
                try:
                    report.main()
                finally:
                    os.chdir(cwd)
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertGreater(a.read_text(encoding='utf-8').count('\n'), 1)     # indentado, não numa linha
            self.assertFalse(a.with_suffix('.tmp').exists())

    def test_refresh_uses_the_shared_format(self):
        source = pathlib.Path(watch.__file__).read_text(encoding='utf-8')
        body = source[source.index('def refresh('):source.index('async def watch(')]
        self.assertIn('write_report(out, rep)', body)
        self.assertNotIn('reader.write_json(out', body)


if __name__ == '__main__':
    unittest.main()
