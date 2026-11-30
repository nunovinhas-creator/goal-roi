"""Aliases da lista de pendentes, confirmados pelo Nuno a 30/11/2026 (jogos de 28 e 29/11 ainda dentro das 72 h).

- Brno -> FC Zbrojovka Brno (Brno–Viktoria Plzen, liga checa, H1). "SK Artis Brno" mantém a entrada própria.
- Charleroi -> RC Sporting Charleroi (Charleroi–SK Beveren; o bot rotula mal alguns jogos belgas).
- Majees -> Mjees (Omã); Aris Limassol -> Aris (Chipre); Rapid Vienna -> Rapid Wien / SK Rapid Wien.
O alias não dispensa a outra equipa, a hora nem a unicidade do candidato.
"""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from scangoal import results_bsd
from scangoal.results_bsd import norm_team

DATA = Path(__file__).resolve().parents[1] / 'data'

CONFIRMED = {
    'Brno': ['FC Zbrojovka Brno'],
    'Charleroi': ['RC Sporting Charleroi'],
    'Majees': ['Mjees'],
    'Aris Limassol': ['Aris'],
    'Rapid Vienna': ['Rapid Wien', 'SK Rapid Wien'],
}


class PendingAliases20261130(unittest.TestCase):
    def test_confirmed_and_artis_brno_kept_separate(self):
        with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(DATA)}):
            a = results_bsd.load_aliases()
        for bot, names in CONFIRMED.items():
            self.assertEqual(a[norm_team(bot)], names, bot)
        self.assertNotEqual(a.get(norm_team('SK Artis Brno')), ['FC Zbrojovka Brno'])


if __name__ == '__main__':
    unittest.main()
