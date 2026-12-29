"""python3 -m unittest discover -s research/blackbox/testes"""
import sys
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:                                  # a produção não tem numpy; estes testes só correm onde houver
    raise unittest.SkipTest('sem numpy')

R = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(R / 'research' / 'blackbox'), str(R / 'scripts')]
import markets  # noqa: E402
import nucleo as n  # noqa: E402


class Liquidacao(unittest.TestCase):
    def test_igual_a_producao(self):
        """A liquidação em vector dá o mesmo que scripts/markets.settle em todas as chaves e marcadores 0-6."""
        hg, ag = (x.ravel() for x in np.meshgrid(range(7), range(7), indexing='ij'))
        casos = [('ml', None, s, 'ml|' + s) for s in ('home', 'draw', 'away')]
        casos += [('ah', q / 4, s, 'ah|%s|%s' % (markets.num(q / 4), s)) for q in range(-8, 9) for s in ('home', 'away')]
        casos += [('tot', q / 4, s, 'tot|%s|%s' % (markets.num(q / 4), s)) for q in range(2, 23) for s in ('over', 'under')]
        casos += [('tt_' + e, q / 4, s, 'tt|%s|%s|%s' % (e, markets.num(q / 4), s)) for e in ('home', 'away') for q in range(2, 15)
                  for s in ('over', 'under')]
        for fam, L, s, k in casos:
            v = n.lucro(n.fraccao(fam, L, s, hg, ag), 2.37)
            w = [markets.settle(k, 2.37, h, a) for h, a in zip(hg, ag)]
            np.testing.assert_allclose(v, w, atol=1e-4, err_msg=k)

    def test_residuo_tem_media_zero_a_odd_justa(self):
        """Com o resultado sorteado da matriz, a média do resíduo é zero em qualquer mercado."""
        M = n.matriz(np.array([1.6]), np.array([1.1]))[0]
        hg, ag = (x.ravel() for x in np.meshgrid(range(11), range(11), indexing='ij'))
        for fam, L, s in (('ml', None, 'home'), ('ah', -.75, 'home'), ('ah', -1., 'away'), ('tot', 2.25, 'over'), ('tot', 3., 'under'),
                          ('tt_home', 1.5, 'over')):
            f = n.fraccao(fam, L, s, hg, ag)
            w, d = (np.clip(f, 0, None) * M.ravel()).sum(), (np.clip(-f, 0, None) * M.ravel()).sum()
            p = w / (w + d)
            self.assertAlmostEqual((n.residuo(f, p) * M.ravel()).sum(), 0, places=9)
            self.assertAlmostEqual((n.lucro(f, 1 / p) * M.ravel()).sum(), 0, places=9)


class Margem(unittest.TestCase):
    def test_potencia(self):
        p = n.potencia([[2., 3.5, 4.], [1.9, 1.9, np.nan]])
        self.assertAlmostEqual(p[0].sum(), 1)
        self.assertTrue(np.isnan(p[1]).all())
        np.testing.assert_allclose(n.potencia([[1.9, 1.9]]), [[.5, .5]])

    def test_golos_ida_e_volta(self):
        for L in (1.5, 2.25, 2.5, 3.):
            np.testing.assert_allclose(n.lam_de(n.p_over(np.array([1.8, 2.7]), L), L), [1.8, 2.7], atol=1e-3)

    def test_vantagem_ida_e_volta(self):
        t, s = np.array([2.6, 3.1]), np.array([.6, -.9])
        M = n.matriz((t + s) / 2, (t - s) / 2)
        D = np.subtract.outer(range(11), range(11))
        w, d = (M * (D > 0)).sum((1, 2)), (M * (D < 0)).sum((1, 2))
        np.testing.assert_allclose(n.vantagem_de(t, w / (w + d), 'ml'), s, atol=1e-3)
        z = D[None] + np.array([-.5, 1.])[:, None, None]
        w, d = (M * (z > 0)).sum((1, 2)), (M * (z < 0)).sum((1, 2))
        np.testing.assert_allclose(n.vantagem_de(t, w / (w + d), 'ah', np.array([-.5, 1.])), s, atol=1e-3)


class Correccoes(unittest.TestCase):
    def test_bh_e_holm(self):
        p = [.001, .01, .03, .04, .8]
        np.testing.assert_allclose(n.bh(p)[1], [.005, .025, .05, .05, .8])
        np.testing.assert_allclose(n.holm(p)[1], [.005, .04, .09, .09, .8])


if __name__ == '__main__':
    unittest.main()
