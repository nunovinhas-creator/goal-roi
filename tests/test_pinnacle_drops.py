import datetime as dt
import importlib.util
import io
import json
import unittest
import urllib.error
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('pinnacle_drops', ROOT/'scripts/pinnacle_drops.py')
pd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pd)

KICK = dt.datetime(2026, 12, 6, 15, 0, tzinfo=dt.timezone.utc)
CATALOG_RAW = [
    {'marketId': 1010, 'marketName': 'Over Under Full Time', 'marketType': 'totals', 'period': 'fulltime', 'handicap': 2.5,
     'sportId': 10, 'playerProp': False, 'outcomes': [{'outcomeId': 1010, 'outcomeName': 'Over'}, {'outcomeId': 1011, 'outcomeName': 'Under'}]},
    {'marketId': 1012, 'marketName': 'Over Under Full Time', 'marketType': 'totals', 'period': 'fulltime', 'handicap': 3.5,
     'sportId': 10, 'playerProp': False, 'outcomes': [{'outcomeId': 1012, 'outcomeName': 'Over'}, {'outcomeId': 1013, 'outcomeName': 'Under'}]},
    {'marketId': 1014, 'marketName': 'Over Under Full Time', 'marketType': 'totals', 'period': 'fulltime', 'handicap': 3.0,
     'sportId': 10, 'playerProp': False, 'outcomes': [{'outcomeId': 1014, 'outcomeName': 'Over'}, {'outcomeId': 1015, 'outcomeName': 'Under'}]},
    {'marketId': 2010, 'marketName': 'Over Under 1st Half', 'marketType': 'totals', 'period': 'p1', 'handicap': 1.5,
     'sportId': 10, 'outcomes': [{'outcomeId': 2010, 'outcomeName': 'Over'}, {'outcomeId': 2011, 'outcomeName': 'Under'}]},
    {'marketId': 3010, 'marketName': 'Corners Over Under', 'marketType': 'totals', 'period': 'fulltime', 'handicap': 9.5,
     'sportId': 10, 'outcomes': [{'outcomeId': 3010, 'outcomeName': 'Over'}, {'outcomeId': 3011, 'outcomeName': 'Under'}]},
]


def rows(*points, active=True):
    """(horas antes do início, odd) -> linhas no formato /historical-odds (mais recentes primeiro, como a API)."""
    out = [{'createdAt': (KICK - dt.timedelta(hours=h)).isoformat(), 'price': p, 'active': active, 'exchangeMeta': None} for h, p in points]
    return {'players': {'0': out[::-1]}}


def history(markets, slug='pinnacle'):
    return {'fixtureId': 'id1', 'bookmakers': {slug: {'markets': markets}}}


class Analysis(unittest.TestCase):
    def setUp(self):
        self.cat = pd.totals_catalog(CATALOG_RAW)

    def test_catalog_keeps_only_fulltime_goal_totals(self):
        self.assertEqual(sorted(self.cat), ['1010', '1012', '1014'])
        self.assertEqual(self.cat['1012'], {'line': 3.5, 'over': '1012', 'under': '1013'})

    def test_open_is_price_in_force_24h_before_and_close_is_last_before_kickoff(self):
        s = pd.series(rows((30, 2.00), (20, 1.95), (2, 1.80), (-1, 1.50)))
        self.assertEqual(pd.open_close(s, KICK), (2.00, 1.80))
        self.assertEqual(pd.drop_pct(2.00, 1.80), 10.0)
        self.assertEqual(pd.drop_pct(1.80, 2.00), 0.0)

    def test_inactive_rows_ignored_and_slug_variants_accepted(self):
        h = history({'1010': {'outcomes': {'1010': rows((30, 2.0), (1, 1.9)), '1011': rows((5, 1.0), active=False)}}}, slug='pinnacle+30')
        a = pd.analyse(h, self.cat, KICK)
        self.assertEqual([(x['side'], x['drop']) for x in a['lines']], [('over', 5.0)])
        self.assertEqual(a['close_o25'], 1.9)

    def test_rules(self):
        h = history({
            '1010': {'outcomes': {'1010': rows((30, 2.10), (1, 2.10)), '1011': rows((30, 1.80), (1, 1.62))}},   # Under 2.5 -10 %
            '1012': {'outcomes': {'1012': rows((30, 3.00), (1, 2.79))}},                                       # Over 3.5 -7 %
        })
        fired, sig = pd.rules(pd.analyse(h, self.cat, KICK))
        self.assertEqual(sorted(fired), ['B0', 'R1', 'R2', 'R3', 'RC'])
        self.assertEqual(fired['R3'], {'line': 3.5, 'odds': 2.79})
        self.assertEqual(fired['R1'], {'line': 2.5, 'odds': 2.10})
        self.assertEqual(sig['max_under'], 10.0)

    def test_combined_rule_avoids_over3_drop(self):
        h = history({
            '1010': {'outcomes': {'1010': rows((30, 2.0), (1, 2.0)), '1011': rows((30, 1.8), (1, 1.6))}},
            '1014': {'outcomes': {'1014': rows((30, 2.4), (1, 2.25))}},
        })
        fired, sig = pd.rules(pd.analyse(h, self.cat, KICK))
        self.assertIn('R1', fired)
        self.assertNotIn('RC', fired)
        self.assertTrue(sig['avoid'])

    def test_windows_6h_and_2h(self):
        h = history({'1010': {'outcomes': {'1011': rows((30, 2.00), (5, 1.90), (1, 1.71))}}})
        x = pd.analyse(h, self.cat, KICK)['lines'][0]
        self.assertEqual((x['drop'], x['d6'], x['d2']), (14.5, 14.5, 10.0))
        self.assertEqual((x['p6'], x['p2']), (2.0, 1.9))

    def test_under_settlement(self):
        self.assertEqual(pd.settle_side('under', 2.5, 1.8, 2), 0.8)
        self.assertEqual(pd.settle_side('under', 2.5, 1.8, 3), -1.0)
        self.assertEqual(pd.settle_side('under', 3.0, 1.8, 3), 0.0)

    def test_sweep_splits_exploratory_and_prospective(self):
        line = lambda d: [{'line': 2.5, 'side': 'under', 'open': 2.0, 'close': 1.8, 'drop': d, 'd6': d, 'd2': 0.0}]
        games = {
            'a': {'fixtureId': 'a', 'status': 'ok', 'day': '2026-12-06', 'goals': 1, 'lines': line(9.0)},
            'b': {'fixtureId': 'b', 'status': 'ok', 'day': '2026-12-08', 'goals': 4, 'lines': line(9.0)},
            'c': {'fixtureId': 'c', 'status': 'ok', 'day': '2026-12-08', 'goals': None, 'lines': line(9.0)},
        }
        sw = pd.sweep(games)
        cell = next(c for c in sw['cells'] if c['line'] == 2.5 and c['side'] == 'under' and c['window'] == '24h' and c['band'] == [8, 12])
        self.assertEqual((cell['exploratory']['n'], cell['exploratory']['units']), (1, 0.8))
        self.assertEqual((cell['prospective']['n'], cell['prospective']['units']), (1, -1.0))
        self.assertEqual(sw['cells_tested'], 72)
        two_h = next(c for c in sw['cells'] if c['line'] == 2.5 and c['side'] == 'under' and c['window'] == '2h' and c['band'] == [8, 12])
        self.assertEqual(two_h['prospective'], {'n': 0})

    def test_calibration_uses_control_sample_only(self):
        mk = lambda fid, goals: {'fixtureId': fid, 'status': 'ok', 'goals': goals, 'lines': [
            {'line': 2.5, 'side': 'over', 'close': 2.0}, {'line': 2.5, 'side': 'under', 'close': 2.0}]}
        ids = ['id%d' % i for i in range(400)]
        games = {i: mk(i, 3 if n % 2 else 1) for n, i in enumerate(ids)}
        cal = pd.calibration(games)
        self.assertEqual(cal['games'], sum(pd.in_sample(i) for i in ids))
        b = next(b for b in cal['bins'] if b['bin'] == [0.5, 0.6])
        self.assertEqual(b['implied'], 0.5)

    def test_settle_and_scores(self):
        self.assertEqual(pd.settle(2.5, 2.0, 3), 1.0)
        self.assertEqual(pd.settle(2.5, 2.0, 2), -1.0)
        self.assertEqual(pd.settle(3.0, 2.0, 3), 0.0)
        self.assertEqual(pd.settle(2.75, 2.0, 3), 0.5)
        self.assertEqual(pd.final_goals({'scores': {'periods': {'fulltime': {'participant1Score': 2, 'participant2Score': 1},
                                                                'result': {'participant1Score': 3, 'participant2Score': 1}}}}), (3, (2, 1)))
        self.assertEqual(pd.final_goals({'scores': {'1': {'participant1Score': 1, 'participant2Score': 0},
                                                    '2': {'participant1Score': 1, 'participant2Score': 2}}}), (4, (2, 2)))
        self.assertIsNone(pd.final_goals({'scores': {'0': {}, '1': {}, '2': {}, '3': {}}}))


class FakeApi:
    def __init__(self, count=0, fixtures_404_for_dates=False):
        self.calls, self.count, self.fixtures_404_for_dates = [], count, fixtures_404_for_dates
        self.books = []

    def __call__(self, req, timeout=None):
        u = urllib.parse.urlparse(req.full_url)
        path, q = u.path.rsplit('/', 1)[-1], dict(urllib.parse.parse_qsl(u.query))
        self.calls.append(path)
        assert q['apiKey'] == 'k'
        if path == 'account':
            body = {'current_subscription_id': 's1', 'subscriptions': [
                {'subscription_id': 's1', 'is_active': True, 'plan': 'free', 'request_limit': 250, 'request_count': self.count,
                 'bookmakers': {'pinnacle': {'has_live_odds': False}}}]}
        elif path == 'markets':
            body = CATALOG_RAW
        elif path == 'fixtures':
            if self.fixtures_404_for_dates and 'T' not in q['from']:
                raise urllib.error.HTTPError(req.full_url, 404, 'nf', {}, io.BytesIO(b'{"error":{"code":"FIXTURE_NOT_FOUND"}}'))
            body = [{'fixtureId': 'idA', 'startTime': KICK.isoformat(), 'statusId': 2, 'hasOdds': True, 'participant1Name': 'A', 'participant2Name': 'B', 'tournamentName': 'L'},
                    {'fixtureId': 'idB', 'startTime': KICK.isoformat(), 'statusId': 2, 'hasOdds': False, 'participant1Name': 'C', 'participant2Name': 'D', 'tournamentName': 'L'},
                    {'fixtureId': 'idC', 'startTime': KICK.isoformat(), 'statusId': 0, 'participant1Name': 'E', 'participant2Name': 'F'},
                    {'fixtureId': 'idD', 'startTime': (KICK + dt.timedelta(days=1)).isoformat(), 'statusId': 2, 'participant1Name': 'G', 'participant2Name': 'H'}]
        elif path == 'historical-odds':
            self.books.append(q.get('bookmakers'))
            if q['fixtureId'] == 'idA':
                body = history({'1010': {'outcomes': {'1010': rows((30, 2.1), (1, 2.1)), '1011': rows((30, 1.8), (1, 1.6))}}})
            else:
                body = history({})
        elif path == 'scores':
            body = {'fixtureId': q['fixtureId'], 'scores': {'periods': {'fulltime': {'participant1Score': 2, 'participant2Score': 2}}}}
        r = io.BytesIO(json.dumps(body).encode())
        r.__enter__ = lambda *a: r
        r.__exit__ = lambda *a: None
        return r


class Run(unittest.TestCase):
    def test_end_to_end_respects_quota_and_never_bills_history(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        now = dt.datetime(2026, 12, 7, 8, 0, tzinfo=dt.timezone.utc)
        pd.run(state, client, now, limit=250, reserve=10, backfill_from=dt.date(2026, 12, 6), max_days=2, max_fixtures=50,
               deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(state['days_done'], ['2026-12-06'])
        self.assertEqual(state['games']['idB']['status'], 'sem_totais')
        g = state['games']['idA']
        self.assertEqual(g['goals'], 4)
        self.assertIn('R1', g['rules'])
        # markets + fixtures + scores; account and historical-odds are free
        self.assertEqual(state['usage']['used'], 3)
        out = pd.public(state, now)
        self.assertEqual(out['rules']['R1']['settled'], 1)
        self.assertAlmostEqual(out['rules']['R1']['units'], 1.1)
        self.assertEqual(out['counts']['settled'], 1)
        expected = 1 if pd.in_sample('idA') else 0          # o controlo B0 só conta a amostra fixa
        self.assertEqual(out['rules']['B0']['bets'], expected)
        self.assertEqual(out['counts']['control_settled'], expected)
        json.dumps(out)

    def test_fixtures_fall_back_to_iso_dates_on_404_and_remember(self):
        api = FakeApi(fixtures_404_for_dates=True)
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 8, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=2, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(state['fixtures_variant'], 'iso')
        self.assertEqual(api.calls.count('fixtures'), 3)          # dia 7: datas (404) + iso; dia 6: só iso
        self.assertEqual(sorted(state['games']), ['idA', 'idB', 'idD'])   # idC (não terminado) fica de fora; idD conta no dia 7

    def test_wrapped_fixture_list_and_debug(self):
        api = FakeApi()
        orig = api.__call__
        def wrapped(req, timeout=None):
            r = orig(req, timeout)
            if '/fixtures?' in req.full_url:
                body = json.loads(r.read())
                r = io.BytesIO(json.dumps({'fixtures': body}).encode()); r.__enter__ = lambda *a: r; r.__exit__ = lambda *a: None
            return r
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=wrapped, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertIn('idA', state['games'])
        self.assertEqual(state['fixtures_debug']['raw'], 4)
        self.assertEqual(state['fixtures_debug']['kept'], 2)

    def test_day_with_no_accepted_games_is_not_marked_done(self):
        state = pd.load_state('/nonexistent')
        class Empty(FakeApi):
            def __call__(self, req, timeout=None):
                if '/fixtures?' in req.full_url:
                    r = io.BytesIO(b'[]'); r.__enter__ = lambda *a: r; r.__exit__ = lambda *a: None
                    return r
                return super().__call__(req, timeout)
        client = pd.Client('k', state, opener=Empty(), sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(state['days_done'], [])

    def test_429_waits_and_retries(self):
        api = FakeApi()
        hits = {'n': 0}
        def flaky(req, timeout=None):
            if '/scores?' in req.full_url and hits['n'] < 2:
                hits['n'] += 1
                raise urllib.error.HTTPError(req.full_url, 429, 'rl', {}, io.BytesIO(b'{"error":{"code":"RATE_LIMITED","retryMs":420}}'))
            return api(req, timeout)
        slept = []
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=flaky, sleep=slept.append)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(state['games']['idA']['goals'], 4)
        self.assertTrue(any(s >= 0.42 for s in slept))

    def test_day_sample_is_capped_and_marked_done(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=1, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(len(state['games']), 1)
        self.assertEqual(state['days_done'], ['2026-12-06'])

    def test_bsd_results_first_and_strict_matching(self):
        events = [
            {'home_team': 'FC Alpha', 'away_team': 'Beta SC', 'event_date': '2026-12-06T15:30:00Z', 'home_score': 2, 'away_score': 1},
            {'home_team': 'Gamma', 'away_team': 'Delta', 'event_date': '2026-12-06T15:00:00Z', 'home_score': 0, 'away_score': 0},
            {'home_team': 'Gamma', 'away_team': 'Delta', 'event_date': '2026-12-06T16:00:00Z', 'home_score': 1, 'away_score': 0},
            {'home_team': 'Epsilon', 'away_team': 'Zeta', 'event_date': '2026-12-06T22:00:00Z', 'home_score': 3, 'away_score': 0},
        ]
        g = lambda h, a: {'home': h, 'away': a, 'kickoff': KICK.isoformat()}
        self.assertEqual(pd.match_bsd(g('Alpha', 'Beta'), events), (3, (2, 1)))     # designações FC/SC ignoradas
        self.assertIsNone(pd.match_bsd(g('Gamma', 'Delta'), events))                  # dois candidatos: nada
        self.assertIsNone(pd.match_bsd(g('Epsilon', 'Zeta'), events))                 # hora a mais de 3 h
        self.assertIsNone(pd.match_bsd(g('Alpha United', 'Beta'), events))           # nunca por semelhança

        class FakeBSD:
            def __init__(self): self.days = []
            def finished(self, day):
                self.days.append(day)
                return events if day == KICK.date() else []
        api, bsd = FakeApi(), FakeBSD()
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        orig = api.__call__
        def renamed(req, timeout=None):
            r = orig(req, timeout)
            if '/fixtures?' in req.full_url:
                rows = json.loads(r.read())
                rows[0].update(participant1Name='Alpha', participant2Name='Beta')
                r = io.BytesIO(json.dumps(rows).encode()); r.__enter__ = lambda *a: r; r.__exit__ = lambda *a: None
            return r
        client.opener = renamed
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None, bsd=bsd)
        a = state['games']['idA']
        self.assertEqual((a['goals'], a['ft_source']), (3, 'bsd'))
        self.assertNotIn('scores', api.calls)                                      # não gastou quota com resultados

    def test_scores_spread_over_remaining_days_of_month(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        state['usage'] = {'month': '2026-12', 'used': 200}
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        # 250 - 10 - 200 = 40 por gastar; faltam 25 dias -> 1 por dia; a lista de jogos e o catálogo já gastam 2
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(state['usage']['day_allow'], 1)
        self.assertNotIn('scores', api.calls)

    def test_old_games_are_reanalysed_for_short_windows_for_free(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        state['catalog'] = pd.totals_catalog(CATALOG_RAW)
        state['usage'] = {'month': '2026-12', 'used': 240}           # sem quota: só pedidos grátis
        state['games']['idA'] = {'fixtureId': 'idA', 'status': 'ok', 'kickoff': KICK.isoformat(), 'goals': 3, 'ft': (2, 1),
                                 'lines': [{'line': 2.5, 'side': 'over', 'open': 2.1, 'close': 2.1, 'drop': 0.0}], 'rules': {}}
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertIn('d6', state['games']['idA']['lines'][0])
        self.assertIn('R1', state['games']['idA']['rules'])
        self.assertEqual(api.calls, ['account', 'historical-odds'])

    def test_history_asks_pinnacle_and_soft_book_together_and_backfills_free(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        state['catalog'] = pd.totals_catalog(CATALOG_RAW)
        state['mk_catalog'] = pd.mk_catalog(MK_RAW)
        state['usage'] = {'month': '2026-12', 'used': 240}           # sem quota: só pedidos grátis
        state['games']['idA'] = {'fixtureId': 'idA', 'status': 'ok', 'kickoff': KICK.isoformat(), 'goals': 3, 'ft': (2, 1), 'mk': {},
                                 'lines': [{'line': 2.5, 'side': 'over', 'open': 2.1, 'close': 2.1, 'drop': 0.0, 'd6': 0.0}], 'rules': {}}
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, 8, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(api.calls, ['account', 'historical-odds'])
        self.assertEqual(api.books, [pd.HIST_BOOKS])
        self.assertTrue(state['games']['idA']['x1_tried'])
        pd.run(state, client, dt.datetime(2026, 12, 7, 9, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=1, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(api.calls.count('historical-odds'), 1)      # já tentado: não volta a pedir

    def test_no_billable_calls_once_quota_reserve_is_reached(self):
        api = FakeApi()
        state = pd.load_state('/nonexistent')
        state['usage'] = {'month': '2026-12', 'used': 240}
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc), limit=250, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=2, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(api.calls, ['account'])

    def test_account_quota_overrides_local_counter(self):
        api = FakeApi(count=245)
        state = pd.load_state('/nonexistent')
        client = pd.Client('k', state, opener=api, sleep=lambda s: None)
        pd.run(state, client, dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc), limit=999, reserve=10,
               backfill_from=dt.date(2026, 12, 6), max_days=2, max_fixtures=50, deadline=float('inf'), log=lambda *a: None)
        self.assertEqual(api.calls, ['account'])
        self.assertEqual(state['usage']['limit'], 250)
        self.assertEqual(state['account'], {'request_limit': 250, 'request_count': 245})

    def test_account_secrets_never_reach_state_or_report(self):
        import tempfile, os
        leak = {'api_key': 'SECRET-KEY', 'email': 'x@y.z', 'request_limit': 250, 'request_count': 3}
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 's.json')
            st = pd.load_state('/nonexistent')
            st['account'] = leak
            open(path, 'w').write(json.dumps(st))
            st2 = pd.load_state(path)
        out = json.dumps(pd.public(st2, dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc))) + json.dumps(st2)
        self.assertNotIn('SECRET-KEY', out)
        self.assertNotIn('x@y.z', out)
        st2['account'] = leak                      # mesmo que algo volte a pôr a resposta completa no estado
        self.assertNotIn('SECRET-KEY', json.dumps(pd.public(st2, dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc))))


if __name__ == '__main__':
    unittest.main()


MK_RAW = CATALOG_RAW + [
    {'marketId': 101, 'marketName': 'Full Time Result', 'marketType': '1x2', 'period': 'fulltime', 'handicap': 0.0, 'sportId': 10,
     'outcomes': [{'outcomeId': 101, 'outcomeName': '1'}, {'outcomeId': 102, 'outcomeName': 'X'}, {'outcomeId': 103, 'outcomeName': '2'}]},
    {'marketId': 1030, 'marketName': 'Asian Handicap', 'marketType': 'spreads', 'period': 'fulltime', 'handicap': -0.75, 'sportId': 10,
     'outcomes': [{'outcomeId': 1030, 'outcomeName': '1'}, {'outcomeId': 1031, 'outcomeName': '2'}]},
    {'marketId': 1090, 'marketName': 'Asian Handicap', 'marketType': 'spreads', 'period': 'fulltime', 'handicap': -4.5, 'sportId': 10,
     'outcomes': [{'outcomeId': 1090, 'outcomeName': '1'}, {'outcomeId': 1091, 'outcomeName': '2'}]},
    {'marketId': 10226, 'marketName': 'Over Under Team 1', 'marketType': 'teamtotals-team1', 'period': 'fulltime', 'handicap': 1.5,
     'sportId': 10, 'outcomes': [{'outcomeId': 10226, 'outcomeName': 'Over'}, {'outcomeId': 10227, 'outcomeName': 'Under'}]},
]


class AllMarkets(unittest.TestCase):
    def test_catalog_maps_markets_to_live_keys(self):
        c = pd.mk_catalog(MK_RAW)
        self.assertEqual(c['101']['outcomes'], {'101': 'home', '102': 'draw', '103': 'away'})
        self.assertEqual(c['1030']['prefix'], 'ah|-0.75')
        self.assertNotIn('1090', c)                         # handicap fora do intervalo
        self.assertEqual(c['10226']['prefix'], 'tt|home|1.5')
        self.assertEqual(c['1010']['prefix'], 'tot|2.5')
        self.assertNotIn('2010', c)                         # 1.ª parte
        self.assertNotIn('3010', c)                         # cantos

    def test_card_has_windows_and_flip(self):
        c = pd.mk_catalog(MK_RAW)
        h = history({'1030': {'outcomes': {'1030': rows((30, 2.0), (5, 1.9), (1, 1.8)), '1031': rows((30, 1.85), (1, 2.0))}},
                     '101': {'outcomes': {'101': rows((30, 1.5), (1, 1.45)), '102': rows((30, 4.0)), '103': rows((30, 6.0))}}})
        card = pd.analyse_mk(h, c, KICK)
        self.assertEqual(card['ah|-0.75|home'], {'o': 2.0, 'c': 1.8, 'p6': 2.0, 'p2': 1.9})
        self.assertEqual(card['ml|draw']['c'], 4.0)
        self.assertIn('ah|0.75|home', pd.analyse_mk(h, c, KICK, ah_flip=True))

    def test_soft_book_card_read_from_same_history(self):
        c = pd.mk_catalog(MK_RAW)
        h = {'fixtureId': 'id1', 'bookmakers': {
            'pinnacle': {'markets': {'101': {'outcomes': {'101': rows((30, 1.5), (1, 1.45))}}}},
            '1xbet': {'markets': {'101': {'outcomes': {'101': rows((30, 1.55), (3, 1.52), (1, 1.47))}}}}}}
        self.assertEqual(pd.analyse_mk(h, c, KICK)['ml|home']['c'], 1.45)
        x1 = pd.analyse_mk(h, c, KICK, book=pd.SOFT_BOOK)
        self.assertEqual(x1['ml|home'], {'o': 1.55, 'c': 1.47, 'p6': 1.55, 'p2': 1.52})
        self.assertEqual(pd.analyse_mk(history({}), c, KICK, book=pd.SOFT_BOOK), {})

    def card(self, home_fav, line):
        mh, ma = (1.5, 6.0) if home_fav else (6.0, 1.5)
        return {'ml|home': {'c': mh}, 'ml|away': {'c': ma}, 'ah|%s|home' % pd._num(line): {'c': 1.9},
                'ah|%s|away' % pd._num(line): {'c': 1.95}}

    def test_orientation_decided_once_with_evidence(self):
        st = {'games': {str(i): {'mk': self.card(i % 2 == 0, -1.0 if i % 2 == 0 else 1.0)} for i in range(29)}}
        self.assertFalse(pd.settle_ah_orientation(st, log=lambda *a: None).get('decided'))
        st['games']['x'] = {'mk': self.card(True, -0.5)}
        ah = pd.settle_ah_orientation(st, log=lambda *a: None)
        self.assertEqual((ah['decided'], ah['use'], ah['flip']), (True, True, False))
        st = {'games': {str(i): {'mk': self.card(True, 1.0)} for i in range(30)}}
        ah = pd.settle_ah_orientation(st, log=lambda *a: None)
        self.assertTrue(ah['flip'])
        self.assertIn('ah|-1|home', st['games']['0']['mk'])
        st = {'games': {str(i): {'mk': self.card(True, 1.0 if i % 3 else -1.0)} for i in range(30)}}
        ah = pd.settle_ah_orientation(st, log=lambda *a: None)
        self.assertFalse(ah['use'])
        self.assertFalse(any(k.startswith('ah|') for k in st['games']['0']['mk']))
