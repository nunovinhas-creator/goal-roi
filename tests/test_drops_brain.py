import datetime as dt
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import drops_brain as br     # noqa: E402

NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)


def odds(p, margin=0.03):
    """Probabilidade justa do Over -> (odd Over, odd Under) com margem."""
    return round(1 / (p * (1 + margin)), 3), round(1 / ((1 - p) * (1 + margin)), 3)


def game(i, planted, rng):
    p0 = rng.uniform(0.4, 0.6)
    p6 = p0 + rng.gauss(0, 0.01)
    shift = rng.gauss(0, 0.02)
    p2 = p6 + shift
    drift = rng.gauss(0, 0.01)
    pc = min(0.9, max(0.1, p2 + drift))
    p_true = min(0.95, p2 + 0.3) if planted and shift > 0.02 else p2   # o Over acerta muito mais do que a Pinnacle diz
    lines = []
    for side, k in (('over', 0), ('under', 1)):
        lines.append({'line': 2.5, 'side': side, 'open': odds(p0)[k], 'p6': odds(p6)[k], 'p2': odds(p2)[k],
                      'close': odds(pc)[k], 'drop': 0, 'd6': 0, 'd2': 0})
    kick = NOW - dt.timedelta(days=60) + dt.timedelta(hours=1.2 * i)
    hg, ag = (2, 1) if rng.random() < p_true else (1, 0)
    return {'fixtureId': 'g%d' % i, 'status': 'ok', 'home': 'H%d' % i, 'away': 'A%d' % i, 'league': 'Liga',
            'kickoff': kick.isoformat().replace('+00:00', 'Z'), 'lines': lines, 'goals': hg + ag, 'ft': [hg, ag]}


def run_two_phases(games):
    """Aprende a meio (registo) e no fim (confirmação só com jogos posteriores ao registo)."""
    st = {}
    mid = NOW - dt.timedelta(days=60) + dt.timedelta(hours=1.2 * len(games) * 0.5)
    br.learn(st, games, mid)
    out = br.learn(st, games, NOW + dt.timedelta(days=1))
    return st, out


class Brain(unittest.TestCase):
    def setUp(self):          # o modo vantagem está desligado em produção (09/12); aqui testa-se o mecanismo
        self._edge = br.EDGE_ACTIVE
        br.EDGE_ACTIVE = True

    def tearDown(self):
        br.EDGE_ACTIVE = self._edge

    def test_finds_planted_pattern_prospectively(self):
        st, out = run_two_phases([game(i, True, random.Random(i)) for i in range(1200)])
        conf = [r for r in st['brain']['registry'].values() if r['status'] == 'confirmado']
        self.assertTrue(conf)
        self.assertTrue(any(r['bet'] == 'o25_over' for r in conf))
        r = next(r for r in conf if r['bet'] == 'o25_over')
        self.assertEqual(r['conf']['n'], br.N_CONF)
        self.assertGreater(r['conf']['hit'], r['conf']['imp'])
        for x in conf:      # a confirmação nunca usa jogos anteriores ao registo
            self.assertGreater(x['conf']['at'], x['registered_at'])

    def test_noise_confirms_nothing(self):
        rng = random.Random(2)
        st, out = run_two_phases([game(i, False, rng) for i in range(1200)])
        self.assertEqual([r['id'] for r in st['brain']['registry'].values() if r['status'] == 'confirmado'], [])

    def test_registration_limited_per_day(self):
        rng = random.Random(4)
        st = {}
        br.learn(st, [game(i, True, rng) for i in range(1200)], NOW + dt.timedelta(days=1))
        self.assertLessEqual(len(st['brain']['registry']), br.MAX_NEW_PER_DAY)

    def test_too_few_games_waits(self):
        rng = random.Random(3)
        out = br.learn({}, [game(i, True, rng) for i in range(30)], NOW + dt.timedelta(days=1))
        self.assertEqual(out['decisions']['2h']['status'], 'a recolher')

    def test_leagues_without_results_are_left_out(self):
        rng = random.Random(5)
        gs = [game(i, True, rng) for i in range(100)]
        for i, g in enumerate(gs[:50]):
            g['league'] = 'Sem resultados'
            if i % 4:
                g['ft'] = None
                g['score_wanted'] = True      # procurado e não encontrado (os nunca procurados não contam)
        cov = br.coverage_by_league(gs, NOW + dt.timedelta(days=1))
        self.assertFalse(cov['Sem resultados']['ok'])
        self.assertTrue(cov['Liga']['ok'])
        out = br.learn({}, gs, NOW + dt.timedelta(days=1))
        self.assertEqual(out['decisions']['2h']['games'], 50)

    def test_power_devig(self):
        card = {'tot|2.5|over': {'c': 1.9}, 'tot|2.5|under': {'c': 1.9}}
        self.assertAlmostEqual(br.fair(card, 'tot|2.5|over', 'c'), 0.5, places=6)
        fav, dog = br.devig_power([1.30, 3.60])
        self.assertAlmostEqual(fav + dog, 1, places=6)
        mult = (1 / 1.30) / (1 / 1.30 + 1 / 3.60)
        self.assertGreater(fav, mult)          # o azarão leva mais margem do que na normalização simples

    def test_movement_type(self):
        c = {'tot|2.5|over': {'o': 2.0, 'p6': 1.9, 'p2': 1.8, 'c': 1.8}, 'tot|2.5|under': {'o': 1.85, 'p6': 1.95, 'p2': 2.05, 'c': 2.05}}
        f, _ = br.features(c, 48, '2h')
        self.assertEqual(f['tipo_tot'], 1)                   # mesma linha, só o preço
        self.assertGreater(f['o25@o'], 0)
        c2 = dict(c, **{'tot|3|over': {'o': 2.6, 'p6': 2.0, 'p2': 1.95, 'c': 1.95}, 'tot|3|under': {'o': 1.5, 'p6': 1.85, 'p2': 1.9, 'c': 1.9}})
        c2['tot|2.5|over'] = {'o': 2.0, 'p6': 1.6, 'p2': 1.5, 'c': 1.5}
        c2['tot|2.5|under'] = {'o': 1.85, 'p6': 2.4, 'p2': 2.6, 'c': 2.6}
        f2, _ = br.features(c2, 48, '2h')
        self.assertEqual(f2['linha_tot'], 0.5)
        self.assertIn(f2['tipo_tot'], (2, 3))




class Live(unittest.TestCase):
    def setUp(self):
        self._edge = br.EDGE_ACTIVE
        br.EDGE_ACTIVE = True

    def tearDown(self):
        br.EDGE_ACTIVE = self._edge

    def state(self):
        kick = NOW + dt.timedelta(minutes=130)
        ts = lambda h: (kick - dt.timedelta(hours=h)).isoformat().replace('+00:00', 'Z')
        ev = {'event_id': '77', 'home': 'Alpha', 'away': 'Beta', 'league': 'Liga', 'starts': kick.isoformat().replace('+00:00', 'Z'),
              'first_seen': ts(30), 'lines': {},
              'mk': {'tot|2.5|over': [[ts(30), 2.0], [ts(6.5), 2.0], [ts(2.2), 1.80]],
                     'tot|2.5|under': [[ts(30), 1.85], [ts(6.5), 1.85], [ts(2.2), 2.05]]}}
        reg = {'2h|tot@p6:alto|tot_over': {'id': '2h|tot@p6:alto|tot_over', 'decision': '2h', 'bet': 'o25_over',
                                            'conds': [{'id': 'tot@p6:alto', 'f': 'tot@p6', 'op': '>=', 'thr': 2.0}],
                                            'text': 'x', 'registered_at': 'y', 'status': 'confirmado',
                                            'conf': {'n': 40, 'hit': 0.7, 'imp': 0.55}}}
        ev['league'] = 'Liga'
        return {'events': {'77': ev}, 'games': {}, 'brain': {'registry': reg, 'coverage': {'Liga': True}}}

    def test_decides_once_and_measures_clv_then_demotes(self):
        st = self.state()
        new = br.decide(st, NOW, log=lambda *a: None)
        self.assertEqual(len(new), 1)
        self.assertEqual((new[0]['key'], new[0]['odds']), ('tot|2.5|over', 1.80))
        self.assertEqual(br.decide(st, NOW + dt.timedelta(minutes=5), log=lambda *a: None), [])
        self.assertIn('Over 2,5', br.message(new[0]))
        self.assertIn('Acerto na confirmação', br.message(new[0]))
        st2 = self.state()
        st2['brain']['coverage'] = {'Liga': False}                     # liga sem resultados fiáveis: não aposta
        self.assertEqual(br.decide(st2, NOW, log=lambda *a: None), [])
        st['games']['77'] = {'fixtureId': 'pinnapi-77', 'source': 'pinnapi', 'coverage_h': 30, 'ft': [2, 1],
                             'mk': {'tot|2.5|over': {'o': 2.0, 'p6': 2.0, 'p2': 1.8, 'c': 1.70},
                                    'tot|2.5|under': {'o': 1.85, 'p6': 1.85, 'p2': 2.05, 'c': 2.20}}}
        br.settle_forward(st)
        p = new[0]
        self.assertGreater(p['ev_close'], 0)
        self.assertEqual((p['units'], p['hit']), (0.8, 1))
        reg = st['brain']['registry']['2h|tot@p6:alto|tot_over']
        self.assertEqual(reg['forward']['n'], 1)
        for i in range(br.FWD_MIN):            # 30 apostas falhadas -> acerto abaixo do implícito -> despromovido
            st['brain']['picks']['x%d' % i] = dict(p, id='x%d' % i, hit=0, units=-1)
        br.settle_forward(st)
        self.assertEqual(reg['status'], 'despromovido')
        self.assertEqual(br.active(st), [])


class Labels(unittest.TestCase):
    def test_margin_feature_and_bet_label(self):
        card = {'tot|2.5|over': {'o': 2.0, 'p6': 2.0, 'p2': 1.9, 'c': 1.9}, 'tot|2.5|under': {'o': 1.8, 'p6': 1.8, 'p2': 1.9, 'c': 1.9}}
        f, _ = br.features(card, 48, '2h')
        self.assertAlmostEqual(f['margem'], 5.26, places=2)
        h = {'decision': '2h', 'bet': 'tta_under', 'conds': [{'id': 'margem:baixo', 'f': 'margem', 'op': '<=', 'thr': 3.2}]}
        self.assertEqual(br.describe(h), '2h, margem da Pinnacle nos golos ≤ 3,2 % → Fora Under (linha principal) golos')


class Eco(unittest.TestCase):
    def test_isolated_early_move_confirmed_later_in_other_market(self):
        card = {
            # golos da casa: cai cedo (abertura -> 6 h) e fica
            'tt|home|1.5|over': {'o': 2.20, 'p6': 1.95, 'p2': 1.95, 'c': 1.95},
            'tt|home|1.5|under': {'o': 1.66, 'p6': 1.85, 'p2': 1.85, 'c': 1.85},
            # handicap da casa: parado até às 6 h, cai entre 6 h e 2 h
            'ah|-0.5|home': {'o': 2.00, 'p6': 2.00, 'p2': 1.85, 'c': 1.85},
            'ah|-0.5|away': {'o': 1.85, 'p6': 1.85, 'p2': 2.00, 'c': 2.00},
        }
        f, _ = br.features(card, 48, '2h')
        self.assertEqual(f['eco:tth>ah'], 1)
        self.assertEqual(f['eco:ah>tth'], 0)
        self.assertEqual(f['eco_casa'], 1)
        f6, _ = br.features(card, 48, '6h')
        self.assertNotIn('eco:tth>ah', f6)
        c = {'id': 'eco:tth>ah:sobe', 'f': 'eco:tth>ah', 'op': '==', 'thr': 1, 'eco': True}
        self.assertEqual(br.describe_cond(c), 'eco: golos da casa (Over) sobe sozinho até às 6 h e depois handicap da casa sobe entre 6 h e 2 h')
