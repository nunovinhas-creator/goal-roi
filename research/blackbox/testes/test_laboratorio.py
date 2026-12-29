"""python3 -m unittest discover -s research/blackbox/testes"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    import polars  # noqa: F401
except ImportError:                                  # a produção não tem estas bibliotecas; os testes só correm onde houver
    raise unittest.SkipTest('sem numpy ou polars')

R = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(R / 'research' / 'blackbox'), str(R / 'scripts')]
import casas  # noqa: E402
import perguntas  # noqa: E402
import relatorios  # noqa: E402


class Tabelas(unittest.TestCase):
    def test_texto_entre_tabelas_fica(self):
        """Uma marca ainda vazia não pode engolir o texto até à tabela seguinte."""
        s = '# T\n<!-- tabela:a -->\n<!-- fim -->\ntexto\n<!-- tabela:b -->\nvelho\n<!-- fim -->\nfim\n'
        n = relatorios.preencher(s, {'a': '|A|', 'b': '|B|'})
        self.assertEqual(n, '# T\n<!-- tabela:a -->\n|A|\n<!-- fim -->\ntexto\n<!-- tabela:b -->\n|B|\n<!-- fim -->\nfim\n')
        self.assertEqual(relatorios.preencher(n, {'a': '|A|', 'b': '|B|'}), n)


class CompararCasas(unittest.TestCase):
    def test_aposta_valor_e_lucro(self):
        """Pinnacle a 1,90/1,90 (justo 50 %): a melhor odd de 2,10 vale +5 %; o fecho a 1,80/2,02 e o resultado liquidam-na."""
        jogos = [dict(Div='E0', Date='05/08/2023', HomeTeam='A', AwayTeam='B', FTHG='2', FTAG='1', **{'P>2.5': '1.90', 'P<2.5': '1.90', 'Max>2.5': '2.10', 'Max<2.5': '1.92', 'PC>2.5': '1.80', 'PC<2.5': '2.02'}),
                 dict(Div='E0', Date='06/08/2023', HomeTeam='C', AwayTeam='D', FTHG='0', FTAG='0', **{'P>2.5': '1.90', 'P<2.5': '1.90', 'Max>2.5': '1.95', 'Max<2.5': '1.95', 'PC>2.5': '1.90', 'PC<2.5': '1.90'})]
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / '2324').mkdir()
            with open(Path(t) / '2324' / 'E0.csv', 'w', newline='') as f:
                w = csv.DictWriter(f, jogos[0])
                w.writeheader()
                w.writerows(jogos)
            C = casas.Casas(t)
        a = C.apostas(mercados=('ou',))
        self.assertEqual(len(a), 1)                                          # 1,95 não chega a 2 % acima do justo
        self.assertAlmostEqual(a[0, 2], .05, places=6)
        p = C.justa('ou', 'PS', True, 'potência')[0, 0]
        self.assertGreater(p, .5)
        self.assertAlmostEqual(a[0, 3], 2.10 * p - 1, places=9)
        self.assertAlmostEqual(a[0, 5], 1.10, places=9)                      # três golos: Mais de 2,5 ganha
        self.assertEqual(len(C.apostas(mercados=('ou',), lim=.06)), 0)
        b = C.apostas(mercados=('ou',), comissao=.05)                        # a bolsa fica com 5 % do ganho: 2,10 passa a 2,045
        np.testing.assert_allclose(b[0, [1, 2, 5]], [2.045, .0225, 1.045], atol=1e-9)
        self.assertEqual(len(C.apostas(mercados=('ou',), comissao=.1)), 0)
        self.assertTrue(np.isnan(a[0, 4]))                                   # sem média das casas não há segundo juiz


class Interaccoes(unittest.TestCase):
    def test_contraste(self):
        """Só a soma das duas condições dá zero; o que aparece apenas com as duas juntas dá o valor plantado."""
        a, b = (np.tile(x, 50).astype(np.float32) for x in ([1, 1, 0, 0], [1, 0, 1, 0]))
        W, um = np.stack([a, b], 1), np.ones(200, np.float32)
        N = perguntas.celulas(W, um, um.sum())
        self.assertEqual([x[0, 1] for x in N], [50, 50, 50, 50])
        for e, certo in ((.3 * a - .2 * b, 0.), (.3 * a - .2 * b + .1 * a * b, .1)):
            d, z = perguntas.contraste(perguntas.celulas(W, e, e.sum()), N, N)
            self.assertAlmostEqual(d[0, 1], certo, places=5)
            self.assertAlmostEqual(z[0, 1], certo / np.sqrt(4 / 50), places=4)


if __name__ == '__main__':
    unittest.main()
