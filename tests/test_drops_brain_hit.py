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

    def test_message_hit_shows_market_odds_and_target(self):
        p = {'kickoff': '2026-12-20T18:00:00Z', 'home': 'Kyoto', 'away': 'Chiba', 'league': 'J League', 'bet': 'o25_under',
             'key': 'tot|2.5|under', 'odds': 1.93, 'text': 'x', 'hold': {'hit': 0.63, 'n': 60, 'base': 0.42}}
        m = br.message_hit(p)
        self.assertIn('Odd Pinnacle agora do Under 2,5: 1,93', m)
        self.assertIn('Apostar só com odd ≥ 1,85', m)


if __name__ == '__main__':
    unittest.main()


class AllMarkets(unittest.TestCase):
    def test_hit_mode_covers_every_market_and_edge_is_off(self):
        self.assertEqual(set(br.HIT_BETS), set(br.BETS) | set(br.EXTRA_BETS))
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
        hit = [c['id'] for c in br.conditions(rows, skip=())]
        self.assertEqual(hit, ['qt:CO2.5:cai3', 'qt:CO2.5:cai5', 'qt:CO2.5:cai8'])
        self.assertEqual(br.conditions(rows), [])                 # modo vantagem: não entra
        self.assertIn('Casa Over 2,5 caiu ≥ 5 %', br.describe_cond({'f': 'qt:CO2.5', 'op': '>=', 'thr': 5.0}))

    def test_hit_alerts_only_with_odds_from_170(self):
        def pick(pid, odds):
            return {'id': pid, 'home': 'A', 'away': 'B', 'league': 'L', 'kickoff': br.pd.iso(NOW + dt.timedelta(hours=6)),
                    'key': 'tot|2.5|under', 'bet': 'o25_under', 'odds': odds, 'text': 'padrão', 'level': 'confirmado',
                    'hold': {'n': 60, 'hit': 0.63, 'base': 0.47}, 'telegram': 'pendente'}
        state = {'brain': {'picks_hit': {'baixa': pick('baixa', 1.69), 'limite': pick('limite', 1.70), 'alta': pick('alta', 1.85)}}}
        sent = []
        self.assertEqual(br.notify(state, NOW, lambda text: sent.append(text) or 'entregue', log=lambda *a: None), 2)
        hits = state['brain']['picks_hit']
        self.assertEqual(hits['baixa']['telegram'], 'não envia (odd < 1,70)')
        self.assertEqual((hits['limite']['telegram'], hits['alta']['telegram']), ('entregue', 'entregue'))

    def test_settle_virtual(self):
        self.assertGreater(mkt.settle('dc|1x', 1.3, 1, 1), 0)
        self.assertEqual(mkt.settle('dc|x2', 1.3, 2, 1), -1.0)
        self.assertGreater(mkt.settle('btts|yes', 1.9, 1, 2), 0)
        self.assertEqual(mkt.settle('btts|no', 1.9, 1, 2), -1.0)
        self.assertEqual(mkt.opposite('btts|yes'), 'btts|no')
