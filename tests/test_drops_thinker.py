import datetime as dt
import io
import json
import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import drops_thinker as th          # noqa: E402
import pinnapi_live as pl           # noqa: E402

NOW = dt.datetime(2026, 12, 20, 18, 0, tzinfo=dt.timezone.utc)


def past_game(i, goals, under_drop=9.0, over_close=2.0, under_close=1.8):
    return {'fixtureId': 'h%d' % i, 'status': 'ok', 'home': 'H%d' % i, 'away': 'A%d' % i,
            'kickoff': '2026-12-1%dT15:00:00Z' % (i % 9), 'goals': goals,
            'lines': [{'line': 2.5, 'side': 'under', 'open': 2.0, 'close': under_close, 'drop': under_drop, 'd6': 0.0, 'd2': 0.0},
                      {'line': 2.5, 'side': 'over', 'open': 1.9, 'close': over_close, 'drop': 0.0, 'd6': 0.0, 'd2': 0.0}]}


class Learn(unittest.TestCase):
    def test_levels_and_contrarian(self):
        games = [past_game(i, 3 if i % 5 else 1) for i in range(120)]          # 80 % dos jogos com 3+ golos
        L = th.learn(games, '2026-12-20')
        contra = next(c for c in L['cells'] if c['id'] == '2.5|under|24h|8-12|contra')
        follow = next(c for c in L['cells'] if c['id'] == '2.5|under|24h|8-12|seguir')
        self.assertEqual(contra['n'], 120)
        self.assertEqual(contra['level'], 'aposta')                            # apostar Over quando o Under cai
        self.assertIsNone(follow['level'])
        self.assertEqual(th.describe(contra), 'Under 2,5 cai 8–12 % (24h) → Over 2,5')
        self.assertEqual(len(L['cells']), 192)

    def test_only_games_before_today_and_hint_level(self):
        games = [past_game(i, 3 if i % 5 else 1) for i in range(60)]
        games[0]['kickoff'] = '2026-12-20T10:00:00Z'                            # do próprio dia: não conta
        L = th.learn(games, '2026-12-20')
        c = next(c for c in L['cells'] if c['id'] == '2.5|under|24h|8-12|contra')
        self.assertEqual((c['n'], c['level']), (59, 'indicio'))


class Decide(unittest.TestCase):
    def state_with_event(self, minutes_to_start, seen_hours=30, drop_to=1.62):
        st = pl.load_state('/x')
        k = NOW + dt.timedelta(minutes=minutes_to_start)
        st['events']['7'] = {'event_id': '7', 'home': 'Alpha', 'away': 'Beta', 'league': 'Liga', 'starts': pl.pd.iso(k),
                             'first_seen': pl.pd.iso(NOW - dt.timedelta(hours=seen_hours)),
                             'lines': {'2.5': [[pl.pd.iso(NOW - dt.timedelta(hours=seen_hours)), 1.95, 1.80],
                                               [pl.pd.iso(NOW - dt.timedelta(hours=1)), 2.10, drop_to]]}}
        return st

    def chosen(self):
        return [{'id': '2.5|under|24h|8-12|contra', 'line': 2.5, 'side': 'under', 'window': '24h', 'band': [8, 12],
                 'direction': 'contra', 'n': 140, 'roi': 0.06, 'low90': 0.01, 'level': 'aposta'}]

    def test_pick_recorded_once_with_current_odds(self):
        st = self.state_with_event(60)
        new = th.decide(st, NOW, self.chosen(), pl.lines_of, log=lambda *a: None)
        self.assertEqual(len(new), 1)
        p = new[0]
        self.assertEqual((p['side'], p['line'], p['odds'], p['level']), ('over', 2.5, 2.1, 'aposta'))
        self.assertEqual(p['drop']['pct'], 10.0)
        self.assertEqual(th.decide(st, NOW + dt.timedelta(minutes=20), self.chosen(), pl.lines_of, log=lambda *a: None), [])

    def test_outside_window_or_short_coverage_no_pick(self):
        self.assertEqual(th.decide(self.state_with_event(200), NOW, self.chosen(), pl.lines_of, log=lambda *a: None), [])
        self.assertEqual(th.decide(self.state_with_event(60, seen_hours=10), NOW, self.chosen(), pl.lines_of, log=lambda *a: None), [])
        self.assertEqual(th.decide(self.state_with_event(60, drop_to=1.75), NOW, self.chosen(), pl.lines_of, log=lambda *a: None), [])

    def test_settle_and_follow_stats(self):
        st = self.state_with_event(60)
        th.decide(st, NOW, self.chosen(), pl.lines_of, log=lambda *a: None)
        st['games']['7'] = {'status': 'ok', 'goals': 3}
        self.assertEqual(th.settle_picks(st), 1)
        f = th.follow_stats(st)['aposta']
        self.assertEqual((f['settled'], f['wins'], f['units']), (1, 1, 1.1))


class Telegram(unittest.TestCase):
    def setUp(self):
        self.st = Decide().state_with_event(60)
        th.decide(self.st, NOW, Decide().chosen(), pl.lines_of, log=lambda *a: None)
        self.sent = []

    def opener(self, ok=True, exc=None):
        def f(req, timeout=None):
            if exc:
                raise exc
            body = dict(urllib.parse.parse_qsl(req.data.decode()))
            self.sent.append((req.full_url, body))
            r = io.BytesIO(json.dumps({'ok': ok}).encode()); r.__enter__ = lambda *a: r; r.__exit__ = lambda *a: None
            return r
        return f

    def test_sends_once_and_token_never_stored(self):
        th.notify(self.st, NOW, 'TOKEN123', 'CHAT', opener=self.opener(), log=lambda *a: None)
        th.notify(self.st, NOW + dt.timedelta(minutes=20), 'TOKEN123', 'CHAT', opener=self.opener(), log=lambda *a: None)
        self.assertEqual(len(self.sent), 1)
        url, body = self.sent[0]
        self.assertIn('TOKEN123', url)
        self.assertIn('Over 2,5', body['text'])
        self.assertIn('APOSTA', body['text'])
        self.assertIn('Alpha – Beta', body['text'])
        self.assertNotIn('TOKEN123', json.dumps(self.st))
        p = next(iter(self.st['thinker']['picks'].values()))
        self.assertEqual(p['telegram'], 'entregue')

    def test_uncertain_delivery_is_not_retried(self):
        th.notify(self.st, NOW, 'T', 'C', opener=self.opener(exc=TimeoutError()), log=lambda *a: None)
        p = next(iter(self.st['thinker']['picks'].values()))
        self.assertEqual(p['telegram'], 'incerta')
        th.notify(self.st, NOW + dt.timedelta(minutes=20), 'T', 'C', opener=self.opener(), log=lambda *a: None)
        self.assertEqual(self.sent, [])

    def test_daily_summary_once_at_22_lisbon(self):
        at = dt.datetime(2026, 12, 20, 22, 5, tzinfo=dt.timezone.utc)     # inverno: Lisboa = UTC
        th.notify(self.st, at, 'T', 'C', opener=self.opener(), log=lambda *a: None)
        th.notify(self.st, at + dt.timedelta(minutes=20), 'T', 'C', opener=self.opener(), log=lambda *a: None)
        summaries = [b for _, b in self.sent if 'resumo' in b['text']]
        self.assertEqual(len(summaries), 1)

    def test_hint_message_says_not_validated(self):
        p = next(iter(self.st['thinker']['picks'].values()))
        p['level'] = 'indicio'
        self.assertIn('não validado', th.message(p))


if __name__ == '__main__':
    unittest.main()


class Exploratory(unittest.TestCase):
    def test_obs_window_never_reaches_bet_level(self):
        games = [past_game(i, 3 if i % 5 else 1) for i in range(120)]
        for g in games:
            for x in g['lines']:
                x['dobs'] = x['drop']
        L = th.learn(games, '2026-12-20')
        c = next(c for c in L['cells'] if c['id'] == '2.5|under|obs|8-12|contra')
        self.assertEqual((c['n'], c['level']), (120, 'indicio'))
        self.assertIn('exploratório', th.describe(c))

    def test_cutoff_lets_same_day_settled_games_count(self):
        games = [past_game(i, 3) for i in range(10)]
        games[0]['kickoff'] = '2026-12-20T10:00:00Z'
        L = th.learn(games, '2026-12-20', cutoff='2026-12-20T18:00:00Z')
        self.assertEqual(L['games'], 10)

    def test_relearns_when_new_results_arrive(self):
        st = pl.load_state('/x')
        st['games']['1'] = dict(past_game(1, 3), goals=None)
        th.step(st, NOW, [], pl.lines_of, log=lambda *a: None)
        self.assertEqual(st['thinker']['learned']['games'], 0)
        st['games']['1']['goals'] = 3
        th.step(st, NOW, [], pl.lines_of, log=lambda *a: None)
        self.assertEqual(st['thinker']['learned']['games'], 1)
