"""Relatório do protocolo económico (scripts/economic_report.py). Offline."""
import unittest
from datetime import datetime, timezone

from scripts import economic_report as e


def row(**over):
    base = {'date_utc': '2026-12-01T20:00:00+00:00', 'type': 'OPEN_GAME', 'phase': 'live', 'home': 'A', 'away': 'B',
            'market': 'Asian Total', 'selection': 'Over 2.5', 'odds': '2,0', 'result': 'ganha', 'units': '1,0', 'in_roi': 'sim'}
    base.update(over)
    return base


class Groups(unittest.TestCase):
    def test_definitions(self):
        self.assertEqual(e.group_of(row()), 'OG18')
        self.assertIsNone(e.group_of(row(odds='1,7')))
        self.assertEqual(e.group_of(row(type='POLYMARKET')), 'P_LIVE')
        self.assertEqual(e.group_of(row(type='POLYMARKET', phase='pre')), 'PP_CONTRA')
        self.assertIsNone(e.group_of(row(type='POLYMARKET', phase='pre', market='Polymarket')))
        self.assertEqual(e.group_of(row(type='STAKE_LOAD', phase='pre')), 'STAKE')

    def test_population_starts_at_registration_and_first_signal_per_game(self):
        rows = [row(date_utc='2026-11-30T13:00:00+00:00'), row(), row(date_utc='2026-12-01T20:05:00+00:00', result='perdida', units='-1,0')]
        items = e.evaluate(rows, {})['OG18']
        self.assertEqual(len(items), 1)
        self.assertAlmostEqual(items[0]['units_exec'], 1.0 * (2.0 * 0.95 - 1) / 1.0)

    def test_pp_contra_needs_measured_price(self):
        sent = e.utc('2026-12-01T20:00:00+00:00')
        r = row(type='POLYMARKET', phase='pre', result='perdida', units='-1,0')
        obs = {'quote': {'best_bid': '0.49'}}
        close = {'clv_opposite_gross': '0.05'}
        item = e.evaluate([r], {('A', 'B', 'Over 2.5', sent): (obs, close)})['PP_CONTRA'][0]
        self.assertAlmostEqual(item['units_exec'], 1 / 0.51 - 1)
        self.assertEqual(item['clv'], 0.05)
        self.assertIsNone(e.evaluate([r], {})['PP_CONTRA'][0]['units_exec'])

    def test_states(self):
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        bad = [{'units_exec': 0.1, 'units_announced': 0.1, 'clv': -0.1, 'priced': True}] * 100
        self.assertTrue(e.summarise(bad, now)['state'].startswith('PARAR'))
        self.assertEqual(e.summarise(bad[:10], now)['state'], 'a recolher')
        self.assertEqual(e.summarise(bad[:10], datetime(2027, 2, 1, tzinfo=timezone.utc))['state'], 'PARAR')


if __name__ == '__main__':
    unittest.main()
