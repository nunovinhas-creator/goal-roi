"""Indicador descritivo reference_decidable: a Q7 só com apostas decidíveis quando foram lidas (29/11/2026)."""
import unittest

from scangoal import chronology, report


def bet(i, seen, w, odds=2.0, phase='pre', kickoff='2026-11-29T12:00:00+00:00', kind='STAKE_LOAD'):
    return {'match_id': 'm%d' % i, 'type': kind, 'phase': phase, 'w': w, 'odds': odds,
            'date_utc': '2026-11-29T10:00:00+00:00', 'signal_seen_utc': seen, 'kickoff_utc': kickoff}


class ReferenceDecidable(unittest.TestCase):
    def setUp(self):
        self.bets = [bet(1, '2026-11-29T10:02:00+00:00', 1.0),                 # lida a tempo: ganha +1
                     bet(2, '2026-11-29T10:03:00+00:00', -1.0),                # lida a tempo: perde
                     bet(3, '2026-11-29T15:00:00+00:00', 1.0, odds=3.0),       # lida depois do início: +2
                     bet(4, '2026-11-29T15:00:00+00:00', None),                # sem resultado
                     bet(5, '2026-11-29T15:00:00+00:00', -1.0, kind='BETFAIR')]
        self.assertEqual([chronology.decidable(b) for b in self.bets], [True, True, False, False, False])

    def test_same_rule_as_q7_on_the_decidable_subset_only(self):
        r = report.reference_decidable(self.bets)
        q7 = report.block(self.bets)
        self.assertEqual((q7['settled'], q7['units']), (4, 1.0))
        self.assertEqual((r['bets'], r['settled'], r['units'], r['wins']), (2, 2, 0.0, 1))
        self.assertEqual((r['not_decidable_settled'], r['not_decidable_units']), (2, 1.0))
        self.assertAlmostEqual(r['units'] + r['not_decidable_units'], q7['units'])
        self.assertEqual(r['by_type'], {'BETFAIR/pre': {'settled': 1, 'not_decidable': 1, 'units_not_decidable': -1.0},
                                        'STAKE_LOAD': {'settled': 3, 'not_decidable': 1, 'units_not_decidable': 2.0}})
        self.assertEqual(r['status'], 'descriptive_only')
        self.assertNotIn('cumulative', r)
        self.assertFalse(r['conclusive'])
