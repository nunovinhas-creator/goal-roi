"""Fase 1 — bootstrap por jogo, PBO (CSCV), MinTRL/DSR, corte de T e regras de estado."""
import importlib.util
import math
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('veredito', ROOT / 'scripts/veredito.py')
V = importlib.util.module_from_spec(spec)
spec.loader.exec_module(V)


def row(jogo, lucro=None, clv=None, flags='', fam='SCANGOAL', strat='STAKE_LOAD/pre', day='2026-12-01'):
    return {'jogo': jogo, 'data_jogo': day, 'ts_sinal': day + 'T12:00:00Z', 'lucro': '' if lucro is None else str(lucro),
            'em_metricas': 'sim' if lucro is not None else 'nao', 'clv_pct': '' if clv is None else str(clv),
            'flags': flags, 'familia': fam, 'estrategia': strat, 'estado_estrategia': 'ativa',
            'resultado': 'W' if (lucro or 0) > 0 else 'L'}


class Bootstrap(unittest.TestCase):
    def test_cluster_bootstrap_known_case(self):
        # 20 jogos com 5 picks cada: 10 jogos só +1, 10 jogos só −1. Média 0.
        # Por jogo, a média reamostrada é (2k − 20)/20 com k ~ Binomial(20, ½): IC 95 % ≈ [−0,4; +0,4].
        # Por pick (100 independentes) daria ≈ ±0,2 — o bootstrap tem de ver os jogos, não os picks.
        rows = [row('J%02d' % g, 1.0 if g < 10 else -1.0) for g in range(20) for _ in range(5)]
        m, lo, hi, n, g = V.bootstrap_mean(V.clusters_of(rows, V.lucro), b=4000, seed=1)
        self.assertEqual((m, n, g), (0.0, 100, 20))
        self.assertAlmostEqual(lo, -0.4, delta=0.05)
        self.assertAlmostEqual(hi, 0.4, delta=0.05)

    def test_no_ci_with_few_games(self):
        rows = [row('J%d' % g, 1.0) for g in range(V.MIN_CLUSTERS - 1)]
        m, lo, hi, n, g = V.bootstrap_mean(V.clusters_of(rows, V.lucro))
        self.assertEqual((m, lo, hi), (1.0, None, None))

    def test_diff_resamples_same_games(self):
        a = [row('J%02d' % g, clv=0.01 * g) for g in range(30)]
        d, lo, hi, g = V.bootstrap_diff(V.clusters_of(a, V.clv), V.clusters_of(a, V.clv), b=500)
        self.assertEqual((d, lo, hi, g), (0.0, 0.0, 0.0, 30))

    def test_deterministic(self):
        rows = [row('J%02d' % g, random.Random(g).choice([1.0, -1.0])) for g in range(40)]
        cl = V.clusters_of(rows, V.lucro)
        self.assertEqual(V.bootstrap_mean(cl, b=300), V.bootstrap_mean(cl, b=300))

    def test_clv_ignores_close_as_taken_odds(self):
        self.assertIsNone(V.clv(row('J', clv=-0.05, flags='odd_tomada_e_fecho;sem_hora_fecho')))
        self.assertEqual(V.clv(row('J', clv=0.02, flags='sem_hora_fecho')), 0.02)


class PboAndRatios(unittest.TestCase):
    def test_cut_t_to_multiple_of_s(self):
        days = ['d%02d' % i for i in range(33)]
        cut = V.cut_to_multiple(days, 8)
        self.assertEqual((len(cut), cut[0], cut[-1]), (32, 'd01', 'd32'))     # sai o dia mais antigo
        self.assertEqual(V.cut_to_multiple(days[:16], 8), days[:16])
        with self.assertRaises(ValueError):
            V.pbo([[0.0, 1.0]] * 33)

    def test_pbo_zero_when_best_stays_best(self):
        rng = random.Random(3)
        m = [[rng.gauss(0, 0.1) + (1.0 if j == 0 else 0.0) for j in range(4)] for _ in range(16)]
        self.assertEqual(V.pbo(m)['pbo'], 0.0)

    def test_pbo_one_when_in_sample_winner_always_loses_out_of_sample(self):
        # 8 estratégias, 8 blocos de 2 dias: a estratégia j só ganha no bloco j. A melhor dentro da amostra tem o seu
        # bloco no treino e é nula fora dele, enquanto outras têm o bloco no teste: fica sempre abaixo da mediana.
        m = [[1.0 if j == blk else 0.0 for j in range(8)] for blk in range(8) for _ in range(2)]
        self.assertEqual(V.pbo(m)['pbo'], 1.0)

    def test_min_trl_normal_case(self):
        xs = [1.0, -0.5, 0.8, -0.2, 0.6, -0.7, 0.9, 0.1, -0.3, 0.4]
        sr = V.sharpe(xs)
        sk, ku = V.moments(xs)
        expected = 1 + (1 - sk * sr + sr ** 2 * (ku - 1) / 4) * (V.NORMAL.inv_cdf(0.95) / sr) ** 2
        self.assertAlmostEqual(V.min_trl(xs), expected)
        self.assertEqual(V.min_trl([-1.0, -0.5, 0.2, -0.3]), math.inf)       # Sharpe ≤ 0: nunca chega

    def test_dsr_penalises_more_trials(self):
        a = V.dsr(0.2, 100, 0.0, 3.0, 0.01, 10)
        b = V.dsr(0.2, 100, 0.0, 3.0, 0.01, 10_000)
        self.assertGreater(a, b)
        self.assertAlmostEqual(V.psr(0.0, 100, 0.0, 3.0), 0.5)


class States(unittest.TestCase):
    def base(self, **kw):
        s = {'familia': 'SCANGOAL', 'dias_historico': 30, 'pbo': 0.3,
             'roi': {'lo': None, 'hi': None}, 'clv': {'lo': None, 'hi': None, 'n': 0, 'min_trl': None}}
        for k, v in kw.items():
            if isinstance(v, dict) and k in s:
                s[k] = dict(s[k], **v)
            else:
                s[k] = v
        return s

    def test_observation_for_short_history_and_listed_families(self):
        self.assertEqual(V.state(self.base(dias_historico=13, roi={'lo': 0.1, 'hi': 0.2}))[0], 'Em observação')
        self.assertEqual(V.state(self.base(familia='PINNACLE_CEREBRO', roi={'lo': -0.5, 'hi': -0.1}))[0],
                         'Em observação')

    def test_rejected_when_upper_bound_below_zero(self):
        self.assertEqual(V.state(self.base(clv={'lo': -0.03, 'hi': -0.01}))[0], 'Rejeitada')
        self.assertEqual(V.state(self.base(roi={'lo': -0.2, 'hi': -0.01}))[0], 'Rejeitada')

    def test_approved_needs_clv_ci_and_min_trl(self):
        ok = self.base(clv={'lo': 0.01, 'hi': 0.03, 'n': 500, 'min_trl': 300})
        self.assertEqual(V.state(ok)[0], 'Aprovada')
        self.assertNotEqual(V.state(self.base(clv={'lo': 0.01, 'hi': 0.03, 'n': 100, 'min_trl': 300}))[0], 'Aprovada')
        rule = dict(ok, vs_b0={'lo': -0.01})
        self.assertNotEqual(V.state(rule)[0], 'Aprovada')                 # regras R: também acima do B0
        self.assertEqual(V.state(dict(ok, vs_b0={'lo': 0.002}))[0], 'Aprovada')

    def test_promising_needs_roi_ci_and_pbo(self):
        self.assertEqual(V.state(self.base(roi={'lo': 0.01, 'hi': 0.2}, pbo=0.3))[0], 'Promissora')
        self.assertEqual(V.state(self.base(roi={'lo': 0.01, 'hi': 0.2}, pbo=0.6))[0], 'Em observação')
        self.assertEqual(V.state(self.base(roi={'lo': 0.01, 'hi': 0.2}, pbo=None))[0], 'Em observação')

    def test_no_data_is_never_positive(self):
        self.assertEqual(V.state(self.base())[0], 'Em observação')


if __name__ == '__main__':
    unittest.main()
