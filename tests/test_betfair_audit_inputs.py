"""A3/F7: the Betfair audit reads exactly the production inputs (report.load_bet_inputs) at its own clock."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scangoal import betfair_audit, chronology, report

TEXT = "\n".join(("📈 🔷 Polymarket · 19 nov 2026 21:00", "A — B · Example", "Over 2.5 @1.85 · $9.9K",
                  "🧾 2 trades · market share 79%", "https://scangoal.com/match/game-1?lang=en"))


class BetfairAuditInputs(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.enterContext(patch.dict(os.environ, {'SCANGOAL_DATA_DIR': self.dir.name}))
        rows = [{'message_id': 42, 'date_utc': '2026-11-19T15:35:00Z', 'collected_at_utc': '2026-11-19T15:36:00Z', 'text': TEXT},
                {'message_id': 43, 'date_utc': '2026-11-19T22:35:00Z', 'collected_at_utc': '2026-11-19T22:36:00Z',
                 'text': TEXT.replace('game-1', 'game-2')}]
        (Path(self.dir.name) / 'messages.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows), encoding='utf-8')

    def test_snapshot_equals_production_bets_at_the_same_clock(self):
        now = chronology.parse_utc('2026-11-19T21:00:00Z')
        bets, states, audit = betfair_audit.snapshot(now)
        inputs = report.load_bet_inputs(now)
        self.assertEqual(bets, report.build_bets(inputs.identified, strict=False, **inputs.bet_options))
        self.assertEqual(set(states), {'hl', 'bsd'})
        self.assertEqual(audit, inputs.audit)
        self.assertEqual({b['match_id'] for b in bets}, {'game-1'})       # the later message is not visible yet

    def test_snapshot_goes_through_load_bet_inputs(self):
        now = chronology.parse_utc('2026-11-19T21:00:00Z')
        with patch.object(report, 'load_bet_inputs', wraps=report.load_bet_inputs) as spy:
            betfair_audit.snapshot(now)
        spy.assert_called_once_with(now)


if __name__ == '__main__':
    unittest.main()
