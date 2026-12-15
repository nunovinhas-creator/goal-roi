"""A2/F6: one settlement policy (parser.payoff) for production, audits, shadow and scientific commitments."""
import itertools
import re
import unittest
from pathlib import Path

from scangoal import betfair_audit, parser, report

ROOT = Path(__file__).resolve().parents[1] / 'scangoal'
MARKETS = ('Asian Handicap', 'asian handicap', ' Asian Handicap ', 'ASIAN HANDICAP', 'Asian Total', ' asian total',
           '1X2', '1x2', 'Both Teams To Score', 'Double Chance', 'Correct Score')
SELECTIONS = {'asian handicap': ('A (-0.5)', 'B (+0.25)'), 'asian total': ('Over 2.5', 'Under 2.25'),
              '1x2': ('1', 'X', 'A'), 'both teams to score': ('Yes', 'No'), 'double chance': ('A or Draw',),
              'correct score': ('1-0',)}
SCORES = ((0, 0), (1, 0), (2, 2), (0, 3))


def cases():
    for market, phase, ft in itertools.product(MARKETS, ('live', 'pre', None), SCORES):
        for selection in SELECTIONS[market.strip().casefold()]:
            yield dict(market=market, selection=selection, phase=phase, teams=['A', 'B'], type='OPEN_GAME',
                       score_at_signal=[0, 0]), list(ft)


class SettlementParity(unittest.TestCase):
    def test_live_handicap_is_never_settled_by_the_final_score(self):
        for market in MARKETS:
            if market.strip().casefold() == 'asian handicap':
                with self.subTest(market=market):
                    self.assertTrue(parser.live_handicap(market, 'live'))
                    self.assertIsNone(parser.payoff(market, 'A (-0.5)', [3, 0], ['A', 'B'], 'live'))
                    self.assertIsNotNone(parser.payoff(market, 'A (-0.5)', [3, 0], ['A', 'B'], 'pre'))

    def test_production_and_audit_agree_with_parser_payoff(self):
        n = 0
        for bet, ft in cases():
            expected = parser.payoff(bet['market'], bet['selection'], ft, bet['teams'], bet['phase'])
            with self.subTest(market=bet['market'], selection=bet['selection'], phase=bet['phase'], ft=ft):
                self.assertEqual(report._payoff(bet, ft), expected)
                self.assertEqual(betfair_audit.factual_settle(bet, ft), expected)
            n += 1
        self.assertGreater(n, 250)

    def test_no_module_reimplements_the_live_handicap_rule(self):
        # The rule lives in parser.live_handicap. event_audit maps canonical names and returns early itself; allowed.
        pattern = re.compile(r"asian handicap['\"]\s*(and|\))|==\s*['\"]asian handicap['\"]", re.I)
        offenders = [f'{path.name}:{i}' for path in ROOT.glob('*.py') if path.name not in ('parser.py', 'event_audit.py')
                     for i, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1) if pattern.search(line)]
        self.assertEqual(offenders, [])


if __name__ == '__main__':
    unittest.main()
