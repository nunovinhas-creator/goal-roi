"""Aliases confirmados pelo Nuno a 30/11/2026, a partir dos candidatos da verificação diária das 09:41.

Fonte: near_misses de data/results_hl.json e data/results_bsd.json (um só candidato, mesmo adversário).
- Olympiacos -> Olympiakos Piraeus; Viktoria Plzen -> Plzen; FC Kuopio -> KuPS; AGF Aarhus -> Aarhus GF;
  AaB Aalborg -> Aalborg; Al-Mu Aidar -> Muaither SC.
- Chivas Guadalajara -> Guadalajara Chivas (Highlightly) e CD Guadalajara (BSD, nome oficial do clube mexicano,
  visto contra Cruz Azul e Pachuca). O "CD Guadalajara (Spain)" do bot é outro clube e não ganha alias.
Hearts, Celta Vigo e Tai Po FC já tinham alias (29/11). Os jogos já com outcome_missing continuam fora de H1/H2.
"""
import os
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scangoal import results_bsd
from scangoal.results_bsd import match_events, norm_team

DATA = Path(__file__).resolve().parents[1] / 'data'

CONFIRMED = {
    'Olympiacos': ['Olympiakos Piraeus'],
    'Viktoria Plzen': ['Plzen'],
    'FC Kuopio': ['KuPS'],
    'AGF Aarhus': ['Aarhus GF'],
    'AaB Aalborg': ['Aalborg'],
    'Chivas Guadalajara': ['Guadalajara Chivas', 'CD Guadalajara'],
    'Al-Mu Aidar': ['Muaither SC'],
}


class Aliases20261130(unittest.TestCase):
    def setUp(self):
        with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(DATA)}):
            self.aliases = results_bsd.load_aliases()

    def test_confirmed_aliases_present(self):
        for bot, names in CONFIRMED.items():
            self.assertEqual(self.aliases[norm_team(bot)], names, bot)

    def test_spanish_guadalajara_has_no_alias(self):
        self.assertNotIn(norm_team('CD Guadalajara (Spain)'), self.aliases)

    def test_alias_still_needs_both_teams_and_time(self):
        target = {'m': {'teams': ['Olympiacos', 'AC Milan'], 'date_utc': '2026-11-26T16:00:00+00:00',
                        'kickoff_utc': '2026-11-26T17:45:00+00:00', 'phase': 'pre', 'league': 'UEFA Europa League'}}
        ko = datetime(2026, 11, 26, 17, 45, tzinfo=timezone.utc)

        def event(home, away, start=ko):
            return {'id': 1, 'status': 'finished', 'home_team': {'name': home}, 'away_team': away,
                    'event_date': start.isoformat().replace('+00:00', 'Z'), 'league': 'UEFA Europa League',
                    'home_score': 2, 'away_score': 1}
        found, _ = match_events(target, [event('Olympiakos Piraeus', 'AC Milan')], self.aliases)
        self.assertEqual(found['m']['ft'], [2, 1])
        self.assertEqual(match_events(target, [event('Olympiakos Piraeus', 'AC Milan')], {})[0], {})
        self.assertEqual(match_events(target, [event('Olympiakos Piraeus', 'Inter')], self.aliases)[0], {})
        self.assertEqual(match_events(target, [event('Olympiakos Piraeus', 'AC Milan', ko + timedelta(hours=3))],
                                      self.aliases)[0], {})

if __name__ == '__main__':
    unittest.main()
