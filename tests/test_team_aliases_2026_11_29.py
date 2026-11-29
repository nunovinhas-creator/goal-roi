"""Aliases revistos a 29/11/2026: 27 nomes do bot com o mesmo clube num fornecedor (near_misses HL e BSD).

Proposta: claude/goal-roi-aliases-proposta-2026-11-29.md (projeto Scangoal). Ficam de fora, de propósito, 3 nomes
duvidosos (Al Jndal, Tai Po FC, Central PE) e um par rejeitado por ser outro clube (Bekasi City -> Putra Sinar Giri).
Os eventos abaixo são SINTÉTICOS: só verificam que as regras de identidade, que não mudam, aceitam o alias e continuam
a exigir as duas equipas e a hora compatível.
"""
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scangoal import results_bsd
from scangoal.results_bsd import match_events, norm_team

ROOT = Path(__file__).resolve().parents[1]
ALIASES_FILE = ROOT / 'data' / 'team_aliases.json'

REVIEWED = {
    'Dortmund': ['Borussia Dortmund'],
    'Atletico de Madrid': ['Atlético Madrid'],
    'Atletico De Madrid U19': ['Atlético Madrid U19'],
    'Roma': ['AS Roma'],
    'Sporting Lisbon': ['Sporting CP'],
    'Bayern Munchen': ['Bayern Munich'],
    'Leipzig': ['RB Leipzig'],
    'Lille': ['LOSC Lille'],
    'Inter Milan U19': ['Internazionale U19'],
    'Stoke': ['Stoke City'],
    'Yeovil': ['Yeovil Town'],
    'Sheff Wed': ['Sheffield Wednesday'],
    'Leeds U21': ['Leeds United U21'],
    'Nagoya': ['Nagoya Grampus'],
    'Kawasaki': ['Kawasaki Frontale'],
    'Urawa': ['Urawa Red Diamonds'],
    'Kofu': ['Ventforet Kofu'],
    'Niigata Albirex': ['Albirex Niigata'],
    'Atletico Nacional Medellin': ['Atlético Nacional'],
    'Los Millionarios': ['Millonarios'],
    'Rivadavia': ['Independ. Rivadavia', 'Independiente Rivadavia'],
    'Jeonbuk Hyundai Motors': ['Jeonbuk Motors'],
    'Al Muharraq': ['Muharraq'],
    'Chirundu United': ['Chirundu Utd'],
    'KF 2 Korriku': ['2 Korriku'],
    'Petrolina SFC': ['Petrolina'],
    'Sabah Baku': ['Sabah FA', 'Sabah FK'],
}
LEFT_OUT = ('Bekasi City',)   # os 3 duvidosos entraram a 29/11 depois de confirmados (ver test_team_aliases_confirmados)


def aliases():
    with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(ALIASES_FILE.parent)}):
        return results_bsd.load_aliases()


class ReviewedAliases(unittest.TestCase):
    def test_exactly_the_reviewed_entries_and_nothing_doubtful(self):
        a = aliases()
        for bot, names in REVIEWED.items():
            with self.subTest(bot=bot):
                self.assertEqual(a[norm_team(bot)], names)
                for name in names:
                    self.assertNotEqual(norm_team(name), norm_team(bot))   # só entra quando o nome difere de facto
        for bot in LEFT_OUT:
            self.assertNotIn(norm_team(bot), a)
        raw = json.loads(ALIASES_FILE.read_text(encoding='utf-8'))
        for kept in ('_comment', 'Macedonia U19', 'Wolfsburg', 'Trento Calcio 1921'):
            self.assertIn(kept, raw)

    def test_identity_rules_still_require_both_teams_and_time(self):
        target = {'m': {'teams': ['Arsenal', 'Dortmund'], 'date_utc': '2026-11-24T19:00:00+00:00',
                        'kickoff_utc': '2026-11-24T20:00:00+00:00', 'phase': 'pre', 'league': 'UEFA Champions League'}}
        ko = datetime(2026, 11, 24, 20, tzinfo=timezone.utc)

        def event(home, away, start=ko, i=1):
            return {'id': i, 'status': 'finished', 'home_team': {'name': home}, 'away_team': away,
                    'event_date': start.isoformat().replace('+00:00', 'Z'), 'league': 'UEFA Champions League',
                    'home_score': 1, 'away_score': 0}
        found, _ = match_events(target, [event('Arsenal', 'Borussia Dortmund')], aliases())
        self.assertEqual(found['m']['ft'], [1, 0])
        self.assertEqual(match_events(target, [event('Arsenal', 'Borussia Dortmund')], {})[0], {})   # sem alias, não
        self.assertEqual(match_events(target, [event('Chelsea', 'Borussia Dortmund')], aliases())[0], {})
        self.assertEqual(match_events(target, [event('Arsenal', 'Borussia Dortmund', ko + timedelta(hours=3))],
                                      aliases())[0], {})
        two = [event('Arsenal', 'Borussia Dortmund', i=1), event('Arsenal', 'Borussia Dortmund', ko + timedelta(minutes=5), i=2)]
        self.assertEqual(match_events(target, two, aliases())[0], {})


if __name__ == '__main__':
    unittest.main()
