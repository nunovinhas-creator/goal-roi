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
    kick = NOW - dt.timedelta(days=30) + dt.timedelta(hours=3 * i)
    hg, ag = (2, 1) if rng.random() < p_true else (1, 0)
    return {'fixtureId': 'g%d' % i, 'status': 'ok', 'home': 'H%d' % i, 'away': 'A%d' % i,
            'kickoff': kick.isoformat().replace('+00:00', 'Z'), 'lines': lines, 'goals': hg + ag, 'ft': [hg, ag]}


class Brain(unittest.TestCase):
    def test_finds_planted_pattern(self):
        rng = random.Random(1)
        games = [game(i, True, rng) for i in range(1000)]
        L = br.learn(games, NOW)
        d = L['decisions']['2h']
        conf = [h for h in d['top'] if h['confirmed']]
        self.assertTrue(conf)
        self.assertEqual(conf[0]['bet'], 'o25_over')
        self.assertGreater(conf[0]['hold']['hit'], conf[0]['hold']['imp'])
        self.assertIn('tot@p6:alto', conf[0]['id'])
        self.assertIn('Over', conf[0]['text'])

    def test_noise_confirms_nothing(self):
        rng = random.Random(2)
        games = [game(i, False, rng) for i in range(400)]
        d = br.learn(games, NOW)['decisions']['2h']
        self.assertEqual([h['id'] for h in d['top'] if h['confirmed']], [])

    def test_too_few_games_waits(self):
        rng = random.Random(3)
        d = br.learn([game(i, True, rng) for i in range(30)], NOW)['decisions']['2h']
        self.assertEqual(d['status'], 'a recolher')

    def test_fair_probability_removes_margin(self):
        card = {'tot|2.5|over': {'c': 1.9}, 'tot|2.5|under': {'c': 1.9}}
        self.assertAlmostEqual(br.fair(card, 'tot|2.5|over', 'c'), 0.5)
        card = {'ml|home': {'c': 2.0}, 'ml|draw': {'c': 4.0}, 'ml|away': {'c': 4.0}}
        self.assertAlmostEqual(br.fair(card, 'ml|home', 'c'), 0.5)


class Live(unittest.TestCase):
    def state(self):
        kick = NOW + dt.timedelta(minutes=130)
        ts = lambda h: (kick - dt.timedelta(hours=h)).isoformat().replace('+00:00', 'Z')
        ev = {'event_id': '77', 'home': 'Alpha', 'away': 'Beta', 'league': 'Liga', 'starts': kick.isoformat().replace('+00:00', 'Z'),
              'first_seen': ts(30), 'lines': {},
              'mk': {'tot|2.5|over': [[ts(30), 2.0], [ts(6.5), 2.0], [ts(2.2), 1.80]],
                     'tot|2.5|under': [[ts(30), 1.85], [ts(6.5), 1.85], [ts(2.2), 2.05]]}}
        reg = {'2h|tot@p6:alto|tot_over': {'id': '2h|tot@p6:alto|tot_over', 'decision': '2h', 'bet': 'o25_over',
                                            'conds': [{'id': 'tot@p6:alto', 'f': 'tot@p6', 'op': '>=', 'thr': 2.0}],
                                            'text': 'x', 'confirmed_at': 'y', 'status': 'ativo'}}
        return {'events': {'77': ev}, 'games': {}, 'brain': {'registry': reg, 'learned': {'decisions': {}}}}

    def test_decides_once_and_measures_clv_then_demotes(self):
        st = self.state()
        new = br.decide(st, NOW, log=lambda *a: None)
        self.assertEqual(len(new), 1)
        self.assertEqual((new[0]['key'], new[0]['odds']), ('tot|2.5|over', 1.80))
        self.assertEqual(br.decide(st, NOW + dt.timedelta(minutes=5), log=lambda *a: None), [])
        self.assertIn('Over 2,5', br.message(new[0]))
        self.assertIn('Acerto na confirmação', br.message(new[0]))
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
