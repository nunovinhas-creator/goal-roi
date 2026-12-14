import datetime as dt
import io
import json
import sys
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import results_sportscore as rss  # noqa: E402
import settlement as st  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 14, 18, 0, tzinfo=UTC)


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(routes, calls=None):
    """routes: função (path, params) -> objecto JSON, ou int (código HTTP de erro)."""
    def opener(req, timeout=None):
        u = urllib.parse.urlparse(req.full_url)
        params = dict(urllib.parse.parse_qsl(u.query))
        if calls is not None:
            calls.append((u.path, params))
        out = routes(u.path, params)
        if isinstance(out, int):
            raise urllib.error.HTTPError(req.full_url, out, 'x', {}, None)
        return Resp(json.dumps(out).encode())
    return opener


def game(home='Real Murcia', away='Real Jaen', league='Spain - Primera Federacion', hours_ago=5, **kw):
    g = {'status': 'ok', 'home': home, 'away': away, 'league': league, 'goals': None,
         'kickoff': (NOW - dt.timedelta(hours=hours_ago)).strftime('%Y-%m-%dT%H:%M:%SZ')}
    g.update(kw)
    return g


def match(home, away, hs, as_, when, status='finished', text='Finished'):
    return {'home': home, 'away': away, 'home_score': str(hs), 'away_score': str(as_), 'status': status,
            'status_text': text, 'time': when, 'competition': 'Primera Federacion'}


def routes_ok(path, p):
    if path.endswith('/search/'):
        return {'teams': [{'slug': p['q'].lower().replace(' ', '-')}], 'competitions': []}
    if path.endswith('/fixtures/'):
        if p['team'] == 'real-murcia':
            return {'matches': [match('Real Murcia', 'Real Jaén', 2, 1, (NOW - dt.timedelta(hours=5)).isoformat())]}
        return {'matches': []}
    return 404


class SportScoreTests(unittest.TestCase):
    def ss(self, routes, calls=None, **kw):
        state = {'games': {}}
        return state, rss.SportScore(state, NOW, opener=opener_for(routes, calls), sleep=lambda s: None, **kw)

    def test_settles_by_team(self):
        state, ss = self.ss(routes_ok)
        g = game()
        n = rss.settle(state, ss, [g], NOW, log=lambda *a: None)
        self.assertEqual(n, 1)
        self.assertEqual((g['goals'], list(g['ft']), g['ft_source']), (3, [2, 1], 'sportscore'))
        self.assertEqual(g['ss_tries'], 1)
        self.assertEqual(state['sportscore']['slugs']['Real Murcia'], ['real-murcia'])

    def test_cups_are_skipped(self):
        calls = []
        state, ss = self.ss(routes_ok, calls)
        g = game(league='Japan - Cup')
        self.assertEqual(rss.settle(state, ss, [g], NOW, log=lambda *a: None), 0)
        self.assertEqual(calls, [])
        self.assertTrue(rss.is_cup({'league': 'Spain - Copa del Rey'}))
        self.assertTrue(rss.is_cup({'league': 'Germany - DFB Pokal'}))
        self.assertFalse(rss.is_cup({'league': 'Spain - Tercera División RFEF'}))

    def test_extra_time_or_penalties_not_used(self):
        def routes(path, p):
            if path.endswith('/search/'):
                return {'teams': [{'slug': 'real-murcia'}]}
            return {'matches': [match('Real Murcia', 'Real Jaen', 3, 2, (NOW - dt.timedelta(hours=5)).isoformat(),
                                      text='Finished AET')]}
        state, ss = self.ss(routes)
        g = game()
        self.assertEqual(rss.settle(state, ss, [g], NOW, log=lambda *a: None), 0)
        self.assertIsNone(g['goals'])

    def test_not_before_end_and_retry_spacing(self):
        state, ss = self.ss(routes_ok)
        self.assertFalse(rss.wanted(game(hours_ago=1), NOW))
        g = game(ss_tries=1, ss_last=(NOW - dt.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ'))
        self.assertFalse(rss.wanted(g, NOW))
        g['ss_last'] = (NOW - dt.timedelta(hours=13)).strftime('%Y-%m-%dT%H:%M:%SZ')
        self.assertTrue(rss.wanted(g, NOW))
        g['ss_tries'] = rss.MAX_TRIES
        self.assertFalse(rss.wanted(g, NOW))

    def test_budget_and_429_stop(self):
        state, ss = self.ss(routes_ok, per_run=3)
        games = [game(home='Team %d' % i, away='Other %d' % i) for i in range(5)]
        rss.settle(state, ss, games, NOW, log=lambda *a: None)
        self.assertLessEqual(state['sportscore']['quota']['used'], 3)
        state, ss = self.ss(lambda path, p: 429)
        g = game()
        self.assertEqual(rss.settle(state, ss, [g], NOW, log=lambda *a: None), 0)
        self.assertNotIn('ss_tries', g)                   # parou antes de contar a tentativa

    def test_network_error_does_not_spend_attempt(self):
        state, ss = self.ss(lambda path, p: 503)
        g = game()
        rss.settle(state, ss, [g], NOW, log=lambda *a: None)
        self.assertNotIn('ss_tries', g)

    def test_day_cap_shared_across_runs(self):
        state, ss = self.ss(routes_ok, day_cap=10)
        state['sportscore']['quota']['used'] = 9
        ss2 = rss.SportScore(state, NOW, opener=opener_for(routes_ok), sleep=lambda s: None, day_cap=10)
        self.assertEqual(ss2.left, 1)

    def test_settle_pass_uses_sportscore_and_survives_errors(self):
        g = game()
        state = {'games': {'1': g}}
        ss = rss.SportScore(state, NOW, opener=opener_for(routes_ok), sleep=lambda s: None)
        n = st.settle_pass(state, NOW, ss=ss, log=lambda *a: None)
        self.assertEqual(n, 1)

        class Boom:
            box = {'quota': {'used': 0}}

            def events(self, g):
                raise KeyError('x')
        state = {'games': {'1': game()}}
        st.settle_pass(state, NOW, ss=Boom(), log=lambda *a: None)
        self.assertIn('SportScore', state['errors'][-1]['error'])


if __name__ == '__main__':
    unittest.main()
