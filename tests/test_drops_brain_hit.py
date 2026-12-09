"""Modo acerto do cérebro (09/12/2026): padrões em que o Over acerta mais do que a média, sem exigir bater a odd."""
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

    def test_edge_mode_ignores_hit_only_features(self):
        rng = random.Random(4)
        games = [game(i, True, rng) for i in range(300)]
        rows = br.dataset(games, '2h')
        self.assertTrue(any(r['f'].get('qu') for r in rows))
        self.assertFalse([c for c in br.conditions(rows) if c['f'] in br.HIT_ONLY])
        self.assertTrue([c for c in br.conditions(rows, skip=()) if c['f'] in br.HIT_ONLY])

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

    def test_message_hit_escapes(self):
        p = {'kickoff': '2026-12-20T18:00:00Z', 'home': 'A<b>', 'away': 'B&C', 'league': 'L', 'bet': 'o25_over', 'odds': 1.45,
             'text': 'x', 'hold': {'hit': 0.8, 'n': 60, 'base': 0.57}}
        m = br.message_hit(p)
        self.assertIn('A&lt;b&gt;', m)
        self.assertIn('B&amp;C', m)
        self.assertIn('Over 2,5', m)


if __name__ == '__main__':
    unittest.main()


class AllMarkets(unittest.TestCase):
    def test_hit_mode_covers_every_market_and_edge_is_off(self):
        self.assertEqual(set(br.HIT_BETS), set(br.BETS))
        self.assertFalse(br.EDGE_ACTIVE)
        rng = random.Random(7)
        st = {}
        br.learn(st, [game(i, True, rng) for i in range(600)], NOW + dt.timedelta(days=1))
        self.assertFalse(st['brain'].get('registry'))              # modo vantagem não regista nada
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

    def test_message_hit_any_market(self):
        p = {'kickoff': '2026-12-20T18:00:00Z', 'home': 'A', 'away': 'B', 'league': 'L', 'bet': 'ah_home',
             'key': 'ah|-1.5|home', 'odds': 2.1, 'text': 'x', 'hold': {'hit': 0.6, 'n': 60, 'base': 0.45}}
        self.assertIn('Handicap casa -1,5', br.message_hit(p))


class DailyOverride(unittest.TestCase):
    def test_override_day_allows_more_registrations(self):
        rng = random.Random(9)
        games = [game(i, True, rng) for i in range(800)]
        day = NOW + dt.timedelta(days=1)
        old = dict(br.HIT_MAX_NEW_BY_DAY)
        try:
            br.HIT_MAX_NEW_BY_DAY.clear()
            st = {}
            br.learn(st, games, day)
            base_n = len(st['brain']['registry_hit'])
            br.HIT_MAX_NEW_BY_DAY[day.date().isoformat()] = 30
            st2 = {}
            br.learn(st2, games, day)
            self.assertLessEqual(base_n, br.HIT_MAX_NEW_PER_DAY)
            self.assertLessEqual(len(st2['brain']['registry_hit']), 30)
            self.assertGreaterEqual(len(st2['brain']['registry_hit']), base_n)
        finally:
            br.HIT_MAX_NEW_BY_DAY.clear()
            br.HIT_MAX_NEW_BY_DAY.update(old)
