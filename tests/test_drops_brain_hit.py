"""Modo acerto do cérebro (09/12/2026): padrões em que o Over acerta mais do que a média, sem exigir bater a odd."""
import datetime as dt
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import drops_brain as br     # noqa: E402
import markets as mkt         # noqa: E402

NOW = dt.datetime(2026, 12, 20, 12, 0, tzinfo=dt.timezone.utc)


def odds(p, margin=0.03):
    return round(1 / (p * (1 + margin)), 3), round(1 / ((1 - p) * (1 + margin)), 3)


def game(i, planted, rng, league='Liga', wanted=True, with_ft=True):
    p = rng.uniform(0.45, 0.6)
    under_drop = rng.random() < 0.3                     # o Under 3 cai >= 5 % desde a abertura
    lines = []
    for side, k in (('over', 0), ('under', 1)):
        o = odds(p)[k]
        lines.append({'line': 2.5, 'side': side, 'open': o, 'p6': o, 'p2': o, 'close': o, 'drop': 0, 'd6': 0, 'd2': 0})
    q = max(0.1, p - 0.2)
    for side, k in (('over', 0), ('under', 1)):
        o = odds(q)[k]
        now_ = round(o / 1.08, 3) if side == 'under' and under_drop else o
        lines.append({'line': 3.0, 'side': side, 'open': o, 'p6': now_, 'p2': now_, 'close': now_, 'drop': 0, 'd6': 0, 'd2': 0})
    p_true = 0.9 if planted and under_drop else p
    kick = NOW - dt.timedelta(days=60) + dt.timedelta(hours=1.2 * i)
    hg, ag = (2, 1) if rng.random() < p_true else (1, 0)
    g = {'fixtureId': 'g%d' % i, 'status': 'ok', 'home': 'H%d' % i, 'away': 'A%d' % i, 'league': league,
         'kickoff': kick.isoformat().replace('+00:00', 'Z'), 'lines': lines, 'score_wanted': wanted}
    if with_ft:
        g.update(goals=hg + ag, ft=[hg, ag])
    return g


def two_phases(games):
    st = {}
    mid = NOW - dt.timedelta(days=60) + dt.timedelta(hours=1.2 * len(games) * 0.5)
    br.learn(st, games, mid)
    out = br.learn(st, games, NOW + dt.timedelta(days=1))
    return st, out


class HitMode(unittest.TestCase):
    def test_finds_and_confirms_planted_under_drop_pattern(self):
        rng = random.Random(1)
        st, out = two_phases([game(i, True, rng) for i in range(1200)])
        reg = st['brain']['registry_hit']
        conf = [r for r in reg.values() if r['status'] == 'confirmado']
        self.assertTrue(conf)
        self.assertTrue(any(r['bet'] == 'o25_over' and any(c['f'] in ('qu', 'qu_alta') for c in r['conds']) for r in conf))
        for r in conf:
            self.assertEqual(r['conf']['n'], br.HIT_N_CONF)
            self.assertGreater(r['conf']['hit'], r['base'])
            self.assertGreater(r['conf']['at'], r['registered_at'])

    def test_noise_in_movements_confirms_no_movement_only_pattern(self):
        # sem padrão plantado, o nível da odd continua a explicar o acerto (é real: odd baixa no Over -> mais Overs);
        # o que não pode ser confirmado é um padrão feito só de movimentos
        rng = random.Random(3)
        st, out = two_phases([game(i, False, rng) for i in range(1200)])
        levels = {'over', 'fav', 'margem'}
        for r in st['brain'].get('registry_hit', {}).values():
            if r['status'] == 'confirmado':
                self.assertTrue(any(c['f'] in levels for c in r['conds']), r['text'])

    def test_price_drops_are_conditions(self):
        rng = random.Random(4)
        games = [game(i, True, rng) for i in range(300)]
        rows = br.dataset(games, '2h')
        self.assertTrue(any(r['f'].get('qu') for r in rows))
        self.assertTrue([c for c in br.conditions(rows) if c['f'] in br.HIT_ONLY])

    def test_registration_limit_per_day(self):
        rng = random.Random(5)
        st = {}
        br.learn(st, [game(i, True, rng) for i in range(800)], NOW + dt.timedelta(days=1))
        day = (NOW + dt.timedelta(days=1)).date().isoformat()
        self.assertLessEqual(sum(1 for r in st['brain']['registry_hit'].values() if r['registered_at'][:10] == day),
                             br.HIT_MAX_NEW_PER_DAY)

    def test_coverage_ignores_games_never_looked_up(self):
        rng = random.Random(6)
        games = [game(i, False, rng) for i in range(10)] + \
                [game(100 + i, False, rng, wanted=False, with_ft=False) for i in range(30)]
        cov = br.coverage_by_league(games, NOW)
        self.assertEqual(cov['Liga']['n'], 10)
        self.assertTrue(cov['Liga']['ok'])
        self.assertFalse(cov['Liga']['bad'])

    def test_raw_drops_need_open(self):
        card = {'tot|3|under': {'o': 2.0, 'p6': 1.8, 'p2': 1.8, 'c': 1.8}, 'tot|1.5|under': {'o': 3.0, 'p6': 3.1, 'p2': 3.1, 'c': 3.1}}
        f = br.raw_drops(card, 'p2', 48)
        self.assertAlmostEqual(f['qu'], 11.111, places=2)
        self.assertAlmostEqual(f['qu_alta'], 11.111, places=2)
        self.assertEqual(f['qu_baixa'], 0.0)
        self.assertEqual(f['qo'], 0.0)
        self.assertIsNone(br.raw_drops(card, 'p2', 5)['qu'])

if __name__ == '__main__':
    unittest.main()


class AllMarkets(unittest.TestCase):
    def test_covers_every_market_and_sends_nothing(self):
        self.assertEqual(set(br.HIT_BETS), set(br.BETS) | set(br.EXTRA_BETS))
        self.assertFalse(hasattr(br, 'notify'))
        rng = random.Random(7)
        st = {}
        br.learn(st, [game(i, True, rng) for i in range(600)], NOW + dt.timedelta(days=1))
        self.assertNotIn('registry', st['brain'])                 # o modo vantagem saiu a 28/12/2026
        self.assertTrue(st['brain'].get('registry_hit'))

    def test_planted_under_pattern_found(self):
        # a queda do Under 3 leva a muitos golos: aparece no Over 2,5 e, do outro lado, no Under 2,5 (menos acerto)
        rng = random.Random(8)
        rows = br.dataset([game(i, True, rng) for i in range(800)], '2h')
        cand, tested, base = br.discover_hit(rows, '2h')
        self.assertTrue(any(h['bet'] == 'o25_over' and any(c['f'] in ('qu', 'qu_alta') for c in h['conds']) for h in cand))
        for h in cand:
            self.assertGreater(h['disc']['low'], base[h['bet']])
            self.assertAlmostEqual(h['disc']['lift_low'], h['disc']['low'] - base[h['bet']], places=3)

class MoreHypotheses(unittest.TestCase):
    """10/12: quedas por linha nos golos por equipa e apostas extra (1X, X2, favorito, equipa marca, ambas marcam)."""
    def card(self):
        c = lambda o, p6, p2, cl: {'o': o, 'p6': p6, 'p2': p2, 'c': cl}
        return {'ml|home': c(1.8, 1.7, 1.65, 1.6), 'ml|draw': c(3.6, 3.7, 3.8, 3.9), 'ml|away': c(4.5, 5.0, 5.3, 5.6),
                'tt|home|0.5|over': c(1.2, 1.18, 1.17, 1.16), 'tt|home|0.5|under': c(4.3, 4.6, 4.8, 5.0),
                'tt|away|0.5|over': c(1.6, 1.7, 1.75, 1.8), 'tt|away|0.5|under': c(2.3, 2.15, 2.1, 2.05),
                'tt|home|2.5|over': c(3.0, 2.8, 2.7, 2.6), 'tt|home|2.5|under': c(1.38, 1.43, 1.46, 1.5)}

    def test_extra_keys_and_fair(self):
        k = br.extra_keys(self.card(), 'p2')
        self.assertEqual(k['fav_win'], 'ml|home')
        self.assertEqual(k['fav_nolose'], 'dc|1x')
        self.assertEqual(k['sc_home'], 'tt|home|0.5|over')
        self.assertEqual(k['btts_yes'], 'btts|yes')
        p1x = br.fair(self.card(), 'dc|1x', 'p2')
        self.assertTrue(0.6 < p1x < 1)
        self.assertAlmostEqual(br.price(self.card(), 'dc|1x', 'p2'), round(1 / p1x, 4))
        self.assertAlmostEqual(br.fair(self.card(), 'btts|yes', 'p2') + br.fair(self.card(), 'btts|no', 'p2'), 1)

    def test_tt_drops_feature_and_conditions(self):
        f = br.tt_drops(self.card(), 'p2', 48)
        self.assertAlmostEqual(f['qt:CO2.5'], 10.0)
        self.assertAlmostEqual(f['qt:FU0.5'], 8.696, places=2)
        self.assertIsNone(f['qt:FO1.5'])
        self.assertIsNone(br.tt_drops(self.card(), 'p2', 10)['qt:CO2.5'])
        rows = [{'f': {'qt:CO2.5': 10.0}} for _ in range(30)]
        hit = [c['id'] for c in br.conditions(rows)]
        self.assertEqual(hit, ['qt:CO2.5:cai3', 'qt:CO2.5:cai5', 'qt:CO2.5:cai8'])
        self.assertIn('Casa Over 2,5 caiu ≥ 5 %', br.describe_cond({'f': 'qt:CO2.5', 'op': '>=', 'thr': 5.0}))

    def test_settle_virtual(self):
        self.assertGreater(mkt.settle('dc|1x', 1.3, 1, 1), 0)
        self.assertEqual(mkt.settle('dc|x2', 1.3, 2, 1), -1.0)
        self.assertGreater(mkt.settle('btts|yes', 1.9, 1, 2), 0)
        self.assertEqual(mkt.settle('btts|no', 1.9, 1, 2), -1.0)
        self.assertEqual(mkt.opposite('btts|yes'), 'btts|no')
