"""Três aliases que ficaram em dúvida a 29/11/2026 e foram confirmados como o mesmo clube, com fonte pública.

- Al Jndal -> Al Jandal: Al-Jandal Sport Club (Dumat al-Jandal), segundo escalão saudita (FD League / Division 1).
- Tai Po FC -> Wofoo Tai Po: Tai Po Football Club, conhecido como Wofoo Tai Po por patrocínio (Hong Kong).
- Central PE -> Central SC: Central Sport Club (Caruaru), Série A2 do Campeonato Pernambucano em 2026.
Bekasi City -> Putra Sinar Giri continua rejeitado (outro clube).
"""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

from scangoal import results_bsd
from scangoal.results_bsd import norm_team

DATA = Path(__file__).resolve().parents[1] / 'data'


class ConfirmedAliases(unittest.TestCase):
    def test_three_confirmed_and_bekasi_still_rejected(self):
        with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(DATA)}):
            a = results_bsd.load_aliases()
        self.assertEqual(a[norm_team('Al Jndal')], ['Al Jandal'])
        self.assertEqual(a[norm_team('Tai Po FC')], ['Wofoo Tai Po'])
        self.assertEqual(a[norm_team('Central PE')], ['Central SC'])
        self.assertNotIn(norm_team('Bekasi City'), a)


if __name__ == '__main__':
    unittest.main()
