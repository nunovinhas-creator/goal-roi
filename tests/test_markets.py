import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import markets as m          # noqa: E402

KICK = dt.datetime(2026, 12, 10, 20, 0, tzinfo=dt.timezone.utc)
EVENT = {'periods': {'num_0': {
    'money_line': {'home': 1.8, 'draw': 3.6, 'away': 4.5},
    'spreads': {'-0.75': {'hdp': -0.75, 'home': 2.02, 'away': 1.86}, '-0.5': {'hdp': -0.5, 'home': 1.82, 'away': 2.06},
                '-3.5': {'hdp': -3.5, 'home': 9.0, 'away': 1.05}},
    'totals': {'2.5': {'points': 2.5, 'over': 1.95, 'under': 1.9}, '9.5': {'points': 9.5, 'over': 1.9, 'under': 1.9}},
    'team_totals': {'home': {'1.5': {'points': 1.5, 'over': 2.1, 'under': 1.72}},
                    'away': {'0.5': {'points': 0.5, 'over': 1.5, 'under': 2.5}}}}}}


class Markets(unittest.TestCase):
    def test_snapshot_keys(self):
        s = m.snapshot(EVENT)
        self.assertEqual(s['ml|draw'], 3.6)
        self.assertEqual(s['ah|-0.75|home'], 2.02)
        self.assertNotIn('ah|-3.5|home', s)          # handicap fora de ±2
        self.assertEqual(s['tot|2.5|under'], 1.9)
        self.assertNotIn('tot|9.5|over', s)
        self.assertEqual(s['tt|home|1.5|over'], 2.1)
        self.assertEqual(s['tt|away|0.5|under'], 2.5)

    def test_team_total_single_line_fallback(self):
        e = {'periods': {'num_0': {'team_total': {'home': {'points': 1.5, 'over': 2.0, 'under': 1.8}}}}}
        self.assertEqual(m.snapshot(e), {'tt|home|1.5|over': 2.0, 'tt|home|1.5|under': 1.8})

    def test_settlement(self):
        self.assertEqual(m.settle('ml|home', 1.8, 2, 1), 0.8)
        self.assertEqual(m.settle('ml|draw', 3.6, 1, 1), 2.6)
        self.assertEqual(m.settle('ml|away', 4.5, 1, 1), -1.0)
        self.assertEqual(m.settle('ah|-0.75|home', 2.0, 1, 0), 0.5)    # ganha meia, devolve meia
        self.assertEqual(m.settle('ah|-0.75|away', 2.0, 1, 0), -0.5)
        self.assertEqual(m.settle('ah|0.25|away', 2.0, 0, 0), -0.5)    # casa +0,25 empatada: fora perde metade
        self.assertEqual(m.settle('ah|-1|home', 1.9, 2, 1), 0.0)
        self.assertEqual(m.settle('tot|2.75|over', 2.0, 2, 1), 0.5)
        self.assertEqual(m.settle('tt|away|0.5|under', 2.5, 3, 0), 1.5)
        self.assertEqual(m.settle('tt|home|1.5|over', 2.1, 1, 4), -1.0)

    def test_opposite_and_main_line(self):
        self.assertEqual(m.opposite('ah|-0.75|home'), 'ah|-0.75|away')
        self.assertEqual(m.opposite('tt|home|1.5|over'), 'tt|home|1.5|under')
        self.assertIsNone(m.opposite('ml|draw'))
        card = {k: {'c': v} for k, v in m.snapshot(EVENT).items()}
        self.assertEqual(m.main_line(card, 'ah', ('home', 'away')), '-0.75')
        self.assertEqual(m.check_ah_sign([card]), {'agree': 1, 'disagree': 0})

    def test_record_changes_and_close_card(self):
        ev = {}
        iso = lambda h: (KICK - dt.timedelta(hours=h)).isoformat()
        m.record(ev, {'ml|home': 2.0}, iso(25))
        m.record(ev, {'ml|home': 2.0}, iso(10))      # sem mudança: não grava
        m.record(ev, {'ml|home': 1.8}, iso(1))
        self.assertEqual(len(ev['mk']['ml|home']), 2)
        c = m.close_card(ev, KICK, coverage_h=25)['ml|home']
        self.assertEqual((c['o'], c['c'], c['drop'], c['d6'], c['d2']), (2.0, 1.8, 10.0, 10.0, 10.0))
        c = m.close_card(ev, KICK, coverage_h=8)['ml|home']
        self.assertIsNone(c['drop'])
        self.assertEqual(c['d6'], 10.0)


if __name__ == '__main__':
    unittest.main()
