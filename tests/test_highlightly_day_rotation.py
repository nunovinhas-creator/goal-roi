"""Leitura dos dias da Highlightly em rotação: o dia mais antigo da janela de 72 h deixa de ficar sempre por ler."""
from contextlib import redirect_stdout
from datetime import datetime, timedelta, timezone
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scangoal import results_hl

NOW = datetime(2026, 11, 30, 9, 0, tzinfo=timezone.utc)
DAYS = ['2026-11-28', '2026-11-29', '2026-11-30']
PAGES = {'2026-11-28': 7, '2026-11-29': 6, '2026-11-30': 2}     # páginas de 100 vistas a 30/11


def targets():
    out = {}
    for day in DAYS:
        kickoff = datetime.fromisoformat(day + 'T15:00:00+00:00')
        out['fixture-' + day] = dict(teams=['Home ' + day, 'Away ' + day], league='L', phase='pre',
                                     kickoff_utc=kickoff.isoformat(), date_utc=kickoff.isoformat(), days=[day])
    return out


class ReadOrder(unittest.TestCase):
    def test_without_cursor_starts_at_the_oldest_day(self):
        self.assertEqual(results_hl.read_order(DAYS, None), DAYS)

    def test_rotates_from_the_cursor(self):
        self.assertEqual(results_hl.read_order(DAYS, '2026-11-29'), ['2026-11-29', '2026-11-30', '2026-11-28'])

    def test_cursor_that_left_the_window_starts_at_the_next_day(self):
        self.assertEqual(results_hl.read_order(DAYS, '2026-11-27'), DAYS)
        self.assertEqual(results_hl.read_order(DAYS, '2026-12-01'), DAYS)

    def test_next_start_is_the_interrupted_or_unread_day(self):
        complete = {'count_reported': 100, 'events_read': 100}
        self.assertEqual(results_hl.next_start(DAYS, {'2026-11-28': complete,
                                                      '2026-11-29': {'count_reported': 600, 'events_read': 100}},
                                               'max_requests'), '2026-11-29')
        self.assertEqual(results_hl.next_start(DAYS, {d: complete for d in DAYS}, None), None)


class Rotation(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(directory)}))
        self.enterContext(patch.object(results_hl, 'MAX_REQUESTS', 8))
        self.enterContext(patch.object(results_hl, 'MIN_INTERVAL_MIN', 0))
        self.enterContext(patch.object(results_hl, 'urlopen', side_effect=AssertionError('network forbidden')))
        self.enterContext(patch.object(results_hl, 'pending_targets', return_value=targets()))
        self.enterContext(patch('scangoal.prospective.registered_matches', return_value=set()))

    def collect(self, when):
        calls = []

        def fetch(params, token):
            calls.append((params['date'], params['offset']))
            total = PAGES[params['date']] * results_hl.PAGE_SIZE
            return {'data': [{'id': hash((params['date'], params['offset'], i)), 'state': {'description': 'Scheduled'}}
                             for i in range(results_hl.PAGE_SIZE)], 'pagination': {'totalCount': total}}, 90
        with redirect_stdout(StringIO()):
            state = results_hl.run(fetch=fetch, now=when, token='offline-fixture')
        return state, calls

    def test_every_day_is_read_in_full_within_a_few_runs(self):
        full = set()
        for i in range(3):
            state, calls = self.collect(NOW + timedelta(minutes=i))
            self.assertLessEqual(len(calls), 8)
            full |= {d for d, p in state['stats']['per_day'].items() if p['count_reported'] is not None and p['events_read'] >= p['count_reported']}
        self.assertEqual(full, set(DAYS))

    def test_first_run_reads_the_oldest_day_first(self):
        state, calls = self.collect(NOW)
        self.assertEqual(calls[0], ('2026-11-28', 0))
        self.assertEqual(state['stats']['per_day']['2026-11-28']['events_read'], 700)
        self.assertEqual(state['next_day'], '2026-11-29')
        _, calls = self.collect(NOW + timedelta(minutes=1))
        self.assertEqual(calls[0], ('2026-11-29', 0))


if __name__ == '__main__':
    unittest.main()
