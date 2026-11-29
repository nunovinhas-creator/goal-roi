"""Catálogo BSD alargado a 29/11/2026 (de 9 para 51 competições).

Os IDs vêm do catálogo público https://sports.bzzoiro.com/leagues/. Os eventos abaixo são SINTÉTICOS: só verificam
que as regras de identidade, que não mudam, aceitam a competição certa e rejeitam a errada, um ID desconhecido e as
designações deixadas de fora de propósito.
"""
import collections
import unittest
from datetime import datetime, timedelta, timezone

from scangoal import results_bsd as bsd
from scangoal.results_bsd import BSD_LEAGUES, bsd_league_matches, norm_team

KICKOFF = datetime(2026, 11, 29, 17, 30, tzinfo=timezone.utc)
ORIGINAL_NINE = {7: 'UEFA Champions League', 9: 'Brazilian BRAZIL SERIE A', 13: 'Scottish Premiership',
                 18: 'US Major League Soccer', 80: 'Colombian Primera Division', 86: 'England League 1',
                 91: 'England National League', 100: 'Italian Serie B', 101: 'Italian Serie C - Group A'}
ADDED = {1: 'England Premier League', 2: 'Portuguese Primeira Liga', 3: 'Spanish La Liga Primera',
         4: 'Italian Serie A', 5: 'German Bundesliga', 6: 'French Ligue 1', 8: 'UEFA Europa League',
         10: 'Dutch Eredivisie', 11: 'Turkish Turkiye Super Lig', 12: 'England Championship',
         14: 'Belgian First Division A', 15: 'Swiss Super League', 17: 'Saudi Arabia PRO LEAGUE',
         22: 'Bulgarian 1st Professional League', 23: 'Romanian Liga 1', 24: 'Greek Super League',
         25: 'Polish Ekstraklasa', 26: 'Swedish Allsvenskan', 28: 'Nigeria Premier League',
         29: 'Africa CAF Champions League', 32: 'America Copa Libertadores', 38: 'Spanish Segunda',
         44: 'French Cup', 47: 'Tunisia League 1', 49: 'Japanese J-League', 50: 'South Korean K-League',
         54: 'Norwegian Eliteserien', 83: 'UEFA Conference League', 84: 'Danish Super League',
         85: 'Argentinian Primera Division', 87: 'England League 2', 88: 'Portuguese Segunda Liga',
         94: 'German Bundesliga 2', 95: 'Portuguese Portugal Campeonato Nacional', 96: 'Austrian Bundesliga',
         97: 'Belgian First Division B', 99: 'Czech Synot Liga', 104: 'Australian A-League', 107: 'Turkish 1 Lig',
         111: 'Chile Primera Division', 112: 'Ecuador Primera Division', 113: 'Peru Primera Division'}
LEFT_OUT = ('Italian Serie C', 'Mexican Clausura', 'Japanese J-League 2', 'Asian AFC Champions League Two')


def target(league, **overrides):
    return dict({'match_id': 'm', 'teams': ['Alpha', 'Beta'], 'league': league, 'kickoff_utc': KICKOFF.isoformat(),
                 'date_utc': (KICKOFF - timedelta(hours=1)).isoformat(), 'phase': 'pre',
                 'days': [KICKOFF.date().isoformat()]}, **overrides)


def event(league_id, **overrides):
    return dict({'id': 720001, 'home_team_id': 1, 'home_team': 'Alpha', 'away_team_id': 2, 'away_team': 'Beta',
                 'event_date': KICKOFF.isoformat(), 'status': 'finished', 'home_score': 2, 'away_score': 1,
                 'league_id': league_id}, **overrides)


class ExtendedCatalog(unittest.TestCase):
    def test_catalog_is_the_original_nine_plus_the_reviewed_additions(self):
        self.assertEqual(set(BSD_LEAGUES), set(ORIGINAL_NINE) | set(ADDED))
        for league_id, label in {**ORIGINAL_NINE, **ADDED}.items():
            with self.subTest(league_id=league_id):
                self.assertTrue(bsd_league_matches(label, league_id))

    def test_each_bot_label_points_to_a_single_competition(self):
        labels = collections.Counter(norm_team(t) for _, targets in BSD_LEAGUES.values() for t in targets)
        self.assertEqual([k for k, n in labels.items() if n > 1], [])

    def test_left_out_labels_never_match_any_id(self):
        for label in LEFT_OUT:
            with self.subTest(label=label):
                self.assertFalse(any(bsd_league_matches(label, league_id) for league_id in BSD_LEAGUES))

    def test_right_competition_settles_and_wrong_or_unknown_does_not(self):
        found, _ = bsd.match_events({'m': target('Spanish La Liga Primera')}, [event(3)], {})
        self.assertEqual(found['m']['ft'], [2, 1])
        self.assertEqual(found['m']['league'], 'La Liga')
        self.assertEqual(found['m']['bsd_league_id'], 3)
        self.assertEqual(bsd.match_events({'m': target('Spanish Segunda')}, [event(3)], {})[0], {})
        self.assertEqual(bsd.match_events({'m': target('German Bundesliga')}, [event(96)], {})[0], {})
        self.assertEqual(bsd.match_events({'m': target('Spanish La Liga Primera')}, [event(999)], {})[0], {})

    def test_identity_still_needs_teams_kickoff_and_single_candidate(self):
        t = {'m': target('England Championship')}
        self.assertEqual(bsd.match_events(t, [event(12, away_team='Gamma')], {})[0], {})
        self.assertEqual(bsd.match_events(t, [event(12, event_date=(KICKOFF + timedelta(hours=2)).isoformat())], {})[0], {})
        self.assertEqual(bsd.match_events(t, [event(12), event(12, id=720002, home_score=0)], {})[0], {})


if __name__ == '__main__':
    unittest.main()
