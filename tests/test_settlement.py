import contextlib
import datetime as dt
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import pinnacle_drops as pd  # noqa: E402
import results_extra as rx  # noqa: E402
import settlement as st  # noqa: E402
import pinnacle_dispatch as disp  # noqa: E402

UTC = dt.timezone.utc
KICK = dt.datetime(2026, 12, 7, 20, 15, tzinfo=UTC)


def game(fid='g1', home='FC Alverca SAD', away='Moreirense FC', kick=KICK, **kw):
    g = {'fixtureId': fid, 'status': 'ok', 'kickoff': pd.iso(kick), 'home': home, 'away': away, 'league': 'Liga Portugal',
         'country': 'Portugal', 'goals': None, 'score_wanted': True}
    g.update(kw)
    return g


def ev(home, away, hs, as_, t=KICK):
    return {'home_team': home, 'away_team': away, 'event_date': pd.iso(t), 'home_score': hs, 'away_score': as_}


class FakeBSD:
    def __init__(self, events=(), fail=()):
        self.events, self.fail, self.days = list(events), set(fail), []

    def finished(self, day):
        self.days.append(day)
        if day in self.fail:
            raise OSError('rede')
        return [e for e in self.events if pd.utc(e['event_date']).date() == day]


def state_with(*games):
    return {'games': {g['fixtureId']: g for g in games}, 'errors': []}


class Ladder(unittest.TestCase):
    def test_not_due_before_end_then_due_and_spaced(self):
        g = game()
        self.assertFalse(st.is_due(g, KICK + dt.timedelta(minutes=100)))
        t0 = KICK + dt.timedelta(hours=2)
        self.assertTrue(st.is_due(g, t0))
        st.record_attempt(g, t0)
        self.assertFalse(st.is_due(g, t0 + dt.timedelta(minutes=50)))
        self.assertTrue(st.is_due(g, t0 + dt.timedelta(hours=1)))
        st.record_attempt(g, t0 + dt.timedelta(hours=1))
        self.assertFalse(st.is_due(g, t0 + dt.timedelta(hours=1, minutes=30)))
        self.assertTrue(st.is_due(g, t0 + dt.timedelta(hours=2)))

    def test_ladder_exhausts_to_sem_resultado(self):
        g, t = game(), KICK + dt.timedelta(hours=3)
        for _ in st.LADDER_H:
            st.record_attempt(g, t)
        self.assertEqual(g['settle_state'], 'sem_resultado')
        self.assertFalse(st.is_due(g, t + dt.timedelta(days=30)))

    def test_old_day_is_never_closed_for_good(self):
        """O contador por dia antigo fechava um dia para sempre; agora cada jogo tem a sua escada."""
        a = game('a')
        s = state_with(a)
        now = KICK + dt.timedelta(days=2)
        st.settle_pass(s, now, bsd=FakeBSD([]), log=lambda *x: None)
        b = game('b', home='Benfica', away='Porto')
        s['games']['b'] = b
        st.settle_pass(s, now + dt.timedelta(minutes=5), bsd=FakeBSD([ev('Benfica', 'Porto', 2, 2)]), log=lambda *x: None)
        self.assertEqual(b['goals'], 4)


class Matching(unittest.TestCase):
    def test_alverca_sad_settles_by_loose_match(self):
        s = state_with(game())
        bsd = FakeBSD([ev('Alverca', 'Moreirense', 1, 2)])
        n = st.settle_pass(s, KICK + dt.timedelta(hours=26), bsd=bsd, log=lambda *x: None)
        g = s['games']['g1']
        self.assertEqual((n, g['goals'], g['ft'], g['ft_match']), (1, 3, (1, 2), 'aproximada'))
        self.assertTrue(g['settled_at'])
        self.assertNotIn('settle_state', g)

    def test_two_candidates_only_when_same_result(self):
        g = game(home='Alpha', away='Beta')
        same = [ev('Alpha', 'Beta', 1, 0), ev('FC Alpha', 'Beta', 1, 0, KICK + dt.timedelta(minutes=30))]
        diff = [ev('Alpha', 'Beta', 1, 0), ev('FC Alpha', 'Beta', 2, 0, KICK + dt.timedelta(minutes=30))]
        self.assertEqual(pd.match_bsd(g, same), (1, (1, 0)))
        self.assertIsNone(pd.match_bsd(g, diff))
        self.assertEqual(rx.match_loose(g, same), (1, (1, 0)))
        self.assertIsNone(rx.match_loose(g, diff))

    def test_reserve_team_never_matches_first_team(self):
        s = state_with(game(home='FC Alverca B', away='Os Marialvas'))
        st.settle_pass(s, KICK + dt.timedelta(hours=5), bsd=FakeBSD([ev('Alverca', 'Marialvas', 3, 0)]), log=lambda *x: None)
        self.assertIsNone(s['games']['g1']['goals'])

    def test_network_error_does_not_spend_an_attempt(self):
        s = state_with(game())
        st.settle_pass(s, KICK + dt.timedelta(hours=5), bsd=FakeBSD([], fail={KICK.date()}), log=lambda *x: None)
        g = s['games']['g1']
        self.assertEqual(g.get('settle_tries', 0), 0)
        self.assertTrue(s['errors'])

    def test_attempt_counted_and_reason(self):
        s = state_with(game())
        st.settle_pass(s, KICK + dt.timedelta(hours=5), bsd=FakeBSD([]), log=lambda *x: None)
        g = s['games']['g1']
        self.assertEqual(g['settle_tries'], 1)
        self.assertEqual(st.reason(g), 'sem_candidato')


class Other(unittest.TestCase):
    def test_adopts_other_pipeline_result(self):
        s = state_with(game())
        live = [game('pinnapi-1', home='Alverca', away='Moreirense', kick=KICK + dt.timedelta(minutes=2), goals=3,
                     ft=[1, 2], ft_source='bsd')]
        n = st.settle_pass(s, KICK + dt.timedelta(hours=3), other_games=live, other_label='ao vivo', log=lambda *x: None)
        g = s['games']['g1']
        self.assertEqual((n, g['goals'], g['ft_match']), (1, 3, 'outro:ao vivo'))

    def test_conflict_takes_game_out_on_both_sides(self):
        a = game(goals=3, ft=[1, 2], ft_source='bsd')
        b = game('pinnapi-1', home='Alverca', away='Moreirense', goals=2, ft=[1, 1], ft_source='highlightly')
        sa, sb = state_with(a), state_with(b)
        now = KICK + dt.timedelta(hours=4)
        st.adopt(sa, [b], now, 'ao vivo', log=lambda *x: None)
        self.assertIsNone(a['goals'])
        self.assertEqual(st.reason(a), 'conflito')
        st.adopt(sb, [a], now, 'histórico', log=lambda *x: None)       # o outro lado vê o conflito pelo `ft` guardado
        self.assertIsNone(b['goals'])
        self.assertFalse(st.is_due(a, now + dt.timedelta(days=1)))

    def test_conflicted_game_is_never_adopted(self):
        a = game(goals=None, ft=[1, 2], ft_conflict={'mine': [1, 2]})
        s = state_with(game('x', home='Alverca', away='Moreirense'))
        st.adopt(s, [a], KICK + dt.timedelta(hours=4), 'h', log=lambda *x: None)
        self.assertIsNone(s['games']['x']['goals'])


class Limits(unittest.TestCase):
    def test_llm_cap_discounts_other_pipeline(self):
        now = KICK + dt.timedelta(hours=5)
        other = {'llm_quota': {'day': now.date().isoformat(), 'used': 190}}
        self.assertEqual(st.llm_cap(other, now), st.LLM_DAY_TOTAL - 190)
        self.assertEqual(st.llm_cap({'llm_quota': {'day': '2000-01-01', 'used': 190}}, now), st.LLM_DAY_TOTAL)

        class LLM:
            calls = 0

            def same(self, a, b):
                LLM.calls += 1
                return True
        s = state_with(*[game('g%d' % i, home='H%d' % i, away='A%d' % i,
                              near_ev={'bsd': [{'home': 'X%d' % i, 'away': 'Y', 'date': pd.iso(KICK), 'hs': 1, 'as': 0}]})
                         for i in range(20)])
        s['llm_quota'] = {'day': now.date().isoformat(), 'used': 5}
        rx.settle_llm(s, LLM(), now, log=lambda *x: None, cap=st.llm_cap(other, now))
        self.assertEqual(LLM.calls, 5)                         # 190 do outro + 5 já gastos + 5 = 200


class Panel(unittest.TestCase):
    def test_top_league_both_formats(self):
        self.assertTrue(st.top_league({'league': 'Liga Portugal', 'country': 'Portugal'}))
        self.assertTrue(st.top_league({'league': 'England - Championship'}))
        self.assertFalse(st.top_league({'league': 'Premier League', 'country': 'Egypt'}))
        self.assertFalse(st.top_league({'league': 'Premier League Cup', 'country': 'England Amateur'}))

    def test_summary_measures_from_entry(self):
        now = KICK + dt.timedelta(hours=30)
        fast = game('f', added_at=pd.iso(KICK + dt.timedelta(hours=3)), goals=2, settled_at=pd.iso(KICK + dt.timedelta(hours=4)))
        slow = game('s', home='Benfica', away='Porto', added_at=pd.iso(KICK + dt.timedelta(hours=3)), settle_tries=3)
        legacy = game('l', home='Braga', away='Gil Vicente')
        S = st.summary([fast, slow, legacy], now)
        self.assertEqual(S['top']['ate']['6h'], {'base': 2, 'liquidados': 1, 'pct': 0.5})
        self.assertEqual(S['top']['motivos'], {'liquidado': 1, 'sem_candidato': 1, 'a_espera': 1})
        self.assertEqual(len(S['top_atrasados']), 2)

    def test_daily_alert_once_after_nine_lisbon(self):
        sent = []
        s = {}
        g = game()
        early = dt.datetime(2026, 12, 9, 8, 30, tzinfo=UTC)
        self.assertFalse(st.daily_alert(s, [g], early, sent.append, log=lambda *x: None))
        nine = dt.datetime(2026, 12, 9, 9, 5, tzinfo=UTC)
        self.assertTrue(st.daily_alert(s, [g, dict(g, fixtureId='dup', home='Alverca')], nine, sent.append, log=lambda *x: None))
        self.assertFalse(st.daily_alert(s, [g], nine + dt.timedelta(hours=2), sent.append, log=lambda *x: None))
        self.assertEqual(len(sent), 1)
        self.assertIn('Moreirense', sent[0])
        self.assertEqual(sent[0].count('•'), 1)                # o mesmo jogo das duas fontes conta uma vez

    def test_no_alert_when_nothing_late(self):
        sent = []
        self.assertFalse(st.daily_alert({}, [game(goals=3)], dt.datetime(2026, 12, 9, 10, tzinfo=UTC), sent.append))
        self.assertEqual(sent, [])


class SettleOnly(unittest.TestCase):
    def test_settle_only_never_touches_oddspapi(self):
        s = pd.load_state('/nonexistent')
        s['games']['g1'] = game()
        pd.settle_only(s, KICK + dt.timedelta(hours=26), bsd=FakeBSD([ev('Alverca', 'Moreirense', 1, 2)]), log=lambda *x: None)
        self.assertEqual(s['games']['g1']['goals'], 3)
        out = pd.public(s, KICK + dt.timedelta(hours=26))
        self.assertIn('settlement', out)
        json.dumps(out)


class Dispatch(unittest.TestCase):
    NOW = dt.datetime(2026, 12, 9, 12, tzinfo=UTC)

    def run_(self, mins_ago, status='completed'):
        return {'created_at': pd.iso(self.NOW - dt.timedelta(minutes=mins_ago)), 'status': status}

    def test_full_when_history_old_and_nothing_waiting(self):
        self.assertEqual(disp.decide([], [self.run_(12 * 60)], self.NOW), 'full')
        self.assertEqual(disp.decide([], [], self.NOW), 'full')
        for status in ('queued', 'in_progress'):
            self.assertNotEqual(disp.decide([], [self.run_(12 * 60, status)], self.NOW), 'full')

    def test_settle_hourly_only_when_idle(self):
        full = [self.run_(5 * 60)]
        self.assertEqual(disp.decide([self.run_(60)], full, self.NOW), 'settle')
        self.assertEqual(disp.decide([self.run_(30)], full, self.NOW), 'none')
        self.assertEqual(disp.decide([self.run_(70, 'in_progress')], full, self.NOW), 'none')
        self.assertEqual(disp.decide([self.run_(70, 'queued')], full, self.NOW), 'none')

    def test_settle_is_not_held_by_a_running_collection(self):
        self.assertEqual(disp.decide([self.run_(60)], [self.run_(50, 'in_progress')], self.NOW), 'settle')

    def test_bad_input_asks_for_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            bom, mau = Path(d)/'bom.json', Path(d)/'mau.json'
            bom.write_text('{"workflow_runs": []}')
            mau.write_text('{"message": "Not Found"}')
            for args in ([], [str(bom)], [str(bom), str(mau)], [str(mau), str(bom)], [str(bom), str(Path(d)/'falta.json')]):
                out = io.StringIO()
                with contextlib.redirect_stdout(out):
                    disp.main(args)
                self.assertEqual(out.getvalue().strip(), 'none', args)


if __name__ == '__main__':
    unittest.main()


class HistoricalHighlightly(unittest.TestCase):
    def test_hl_only_after_a_bsd_attempt_top_first(self):
        asked = []

        class HL:
            remaining = 50

            def by_home(self, day, home):
                asked.append(home)
                return [{'home_team': 'Alverca', 'away_team': 'Moreirense', 'event_date': pd.iso(KICK),
                         'home_score': 1, 'away_score': 2, 'status': 'Finished'}]
        s = pd.load_state('/nonexistent')
        s['games']['g1'] = game()
        s['games']['g2'] = game('g2', home='Alpha', away='Beta', league='Liga Alef', country='Israel')
        now = KICK + dt.timedelta(hours=26)
        pd.settle_only(s, now, bsd=FakeBSD([]), hl=HL(), log=lambda *x: None)
        self.assertEqual(asked, [])                              # primeiro a BSD
        pd.settle_only(s, now + dt.timedelta(hours=1, minutes=1), bsd=FakeBSD([]), hl=HL(), log=lambda *x: None)
        self.assertEqual(s['games']['g1']['goals'], 3)
        self.assertEqual(asked[0], 'FC Alverca SAD')            # ligas principais primeiro


class HistoricalHighlightlyPriority(unittest.TestCase):
    def test_priority_top_then_rules_and_floor_kept_for_live(self):
        asked = []

        class HL:
            remaining = 100

            def by_home(self, day, home):
                asked.append(home)
                HL.remaining -= 1
                return []
        s = pd.load_state('/nonexistent')
        s['games']['a'] = game('a', home='Alpha', away='Beta', league='Liga Alef', country='Israel', settle_tries=1)
        s['games']['b'] = game('b', home='Gamma', away='Delta', league='Liga Alef', country='Israel', settle_tries=1,
                               rules={'R1': {}})
        s['games']['c'] = game('c', home='Benfica', away='Porto', settle_tries=1)
        pd.settle_only(s, KICK + dt.timedelta(hours=30), hl=HL(), log=lambda *x: None)
        self.assertEqual([x for x in asked if x in ('Benfica', 'Gamma', 'Alpha')][:3], ['Benfica', 'Gamma', 'Alpha'])
        asked.clear()
        HL.remaining = pd.HL_HIST_FLOOR - 1
        s['hl_last'] = None
        pd.settle_only(s, KICK + dt.timedelta(hours=32), hl=HL(), log=lambda *x: None)
        self.assertEqual(asked, [])


class SpendScores(unittest.TestCase):
    def test_rules_first_within_month_room(self):
        calls = []

        class C:
            def get(self, path, **kw):
                calls.append((path, kw.get('fixtureId')))
                if path == 'account':
                    return {'current_subscription_id': 's', 'subscriptions': [
                        {'subscription_id': 's', 'is_active': True, 'request_limit': 250, 'request_count': 237}]}
                return {'scores': {'periods': {'fulltime': {'participant1Score': 1, 'participant2Score': 1}}}}
        s = pd.load_state('/nonexistent')
        s['games']['old'] = game('old', home='A', away='B', kick=KICK - dt.timedelta(days=3))
        s['games']['rule'] = game('rule', home='C', away='D', rules={'R1': {}})
        s['games']['rule2'] = game('rule2', home='E', away='F', rules={'R3': {}})
        s['games']['done'] = game('done', home='G', away='H', goals=2, ft=[1, 1])
        got = pd.spend_scores(s, C(), KICK + dt.timedelta(days=1), 70, log=lambda *x: None)
        self.assertEqual(got, 3)                                 # 250 - 10 - 237 = 3
        self.assertEqual([f for p, f in calls if p == 'scores'], ['rule', 'rule2', 'old'])
        self.assertEqual(s['games']['rule']['ft_match'], 'scores')
        self.assertTrue(s['games']['rule']['settled_at'])


class Espn(unittest.TestCase):
    BOARD = {'events': [
        {'date': '2026-12-07T20:15Z', 'competitions': [{'status': {'type': {'completed': True, 'name': 'STATUS_FULL_TIME'}},
         'competitors': [{'homeAway': 'home', 'score': '1', 'team': {'displayName': 'Alverca'}},
                         {'homeAway': 'away', 'score': '2', 'team': {'displayName': 'Moreirense'}}]}]},
        {'date': '2026-12-07T19:00Z', 'competitions': [{'status': {'type': {'completed': True, 'name': 'STATUS_FINAL_AET'}},
         'competitors': [{'homeAway': 'home', 'score': '3', 'team': {'displayName': 'X'}},
                         {'homeAway': 'away', 'score': '2', 'team': {'displayName': 'Y'}}]}]},
        {'date': '2026-12-07T21:00Z', 'competitions': [{'status': {'type': {'completed': False, 'name': 'STATUS_POSTPONED'}},
         'competitors': []}]}]}

    def opener(self, calls):
        def op(req, timeout=None):
            calls.append(req.full_url)
            body = {'items': [{'$ref': 'http://sports.core.api.espn.com/v2/sports/soccer/leagues/por.1?lang=en'}]} \
                if 'leagues?' in req.full_url else self.BOARD
            r = io.BytesIO(json.dumps(body).encode())
            r.__enter__ = lambda *a: r
            r.__exit__ = lambda *a: None
            return r
        return op

    def test_only_full_time_counts(self):
        import results_espn as re_
        evs = re_.parse(self.BOARD, 'por.1')
        self.assertEqual([(e['home_team'], e['home_score'], e['away_score']) for e in evs], [('Alverca', 1, 2)])

    def test_untried_old_days_go_before_recent_retries(self):
        games = []
        for i in range(st.BSD_MAX_DAYS_PER_RUN):           # dias recentes, já tentados e devidos de novo
            games.append(game('r%d' % i, kick=KICK - dt.timedelta(days=i), settle_tries=1,
                              settle_first=pd.iso(KICK - dt.timedelta(days=i) + dt.timedelta(hours=3))))
        games.append(game('old', kick=KICK - dt.timedelta(days=30)))   # vindo de uma recuperação, nunca tentado
        s = state_with(*games)
        now = KICK + dt.timedelta(days=3)
        bsd = FakeBSD([])
        _, attempted = st.settle_due_bsd(s, bsd, list(s['games'].values()), now, log=lambda *x: None)
        self.assertIn('old', [g['fixtureId'] for g in attempted])
        self.assertIn((KICK - dt.timedelta(days=30)).date(), bsd.days)

    def test_espn_settles_after_bsd_and_caches_leagues(self):
        import results_espn as re_
        calls = []
        s = state_with(game())
        now = KICK + dt.timedelta(hours=5)
        espn = re_.ESPN(s, now, opener=self.opener(calls), sleep=lambda x: None)
        st.settle_pass(s, now, bsd=FakeBSD([]), espn=espn, log=lambda *x: None)
        g = s['games']['g1']
        self.assertEqual((g['goals'], g['ft_source']), (3, 'espn'))
        self.assertEqual(g['settle_tries'], 1)
        self.assertEqual(sum('leagues?' in c for c in calls), 1)
        self.assertEqual(s['espn']['leagues'], ['por.1'])
        re_.ESPN(s, now + dt.timedelta(days=1), opener=self.opener(calls), sleep=lambda x: None).slugs()
        self.assertEqual(sum('leagues?' in c for c in calls), 1)    # lista de ligas guardada por uma semana
