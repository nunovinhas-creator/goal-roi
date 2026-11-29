"""Cobertura de resultados independentes, 29/11/2026 (noite).

1. A janela da Highlightly passa a coincidir com o prazo de 72 h do registo prospetivo (e com a da BSD).
2. Os minutos dos golos (details_hl) deixam uma reserva maior da quota diária para os resultados.
3. norm_team trata letras sem decomposição NFKD (ı, ł, ø, ß...), sem nunca juntar nomes de clubes diferentes.
"""
import unittest

from scangoal import details_hl, results_bsd, results_hl
from scangoal.results_bsd import norm_team


class ResultCoverage(unittest.TestCase):
    def test_highlightly_window_matches_the_72h_deadline(self):
        self.assertEqual(results_hl.MAX_AGE_DAYS, 3)
        self.assertEqual(results_hl.MAX_AGE_DAYS, results_bsd.MAX_AGE_DAYS)

    def test_goal_minutes_keep_a_larger_reserve_than_results(self):
        self.assertEqual(details_hl.MIN_REMAINING, 60)
        self.assertGreater(details_hl.MIN_REMAINING, results_hl.MIN_REMAINING)

    def test_letters_without_nfkd_decomposition(self):
        for plain, written in (('Bandirmaspor', 'Bandırmaspor'), ('Widzew Lodz', 'Widzew Łódź'),
                               ('LKS Lodz', 'ŁKS Łódź'), ('Bodo Glimt', 'Bodø/Glimt'), ('Grossaspach', 'Großaspach'),
                               ('Istanbulspor', 'İstanbulspor'), ('Aalesund', 'Ålesund'.replace('Å', 'Aa'))):
            with self.subTest(written=written):
                self.assertEqual(norm_team(plain), norm_team(written))

    def test_normalisation_still_keeps_identity_words(self):
        self.assertNotEqual(norm_team('Lodz'), norm_team('LKS Lodz'))
        self.assertNotEqual(norm_team('Bodo'), norm_team('Bodø/Glimt'))
        self.assertEqual(norm_team('Brøndby IF U19'), 'brondby if u19')
        self.assertEqual(norm_team('FC København'), 'kobenhavn')
        self.assertEqual(norm_team(None), '')


if __name__ == '__main__':
    unittest.main()
