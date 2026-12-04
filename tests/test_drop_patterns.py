"""Padrões de quedas de odds (drop_patterns, drop_results e aviso no notify). Offline."""
import unittest
from datetime import datetime, timedelta, timezone

from scangoal import drop_patterns as dp
from scangoal import drop_results as dr
from scangoal import notify

SENT = datetime(2026, 12, 1, 17, 0, tzinfo=timezone.utc)


def msg(market_line, teams='Sao Paulo Women U20 – Fluminense U20 Women', comp='Brazil U20 Copa', wait='20 min', head=''):
    return ('📉 Odds drop%s\n⚽ Football · %s · starts in %s\n%s\n%s\nStrategy: drop from 10%%\n'
            'https://scangoal.com/MySignals.ashx?go=31758\n\n⚠️ Not a bet and not a forecast.' % (head, comp, wait, teams, market_line))


def drop(market_line, **kw):
    return dp.parse(msg(market_line, **kw), SENT)


class Parse(unittest.TestCase):
    def test_handicap_example(self):
        d = drop('Handicap Sao Paulo Women U20 (−0.75) — odds 2.31 → 1.96 (−15%)', head=': Sao Paulo Women U20')
        self.assertEqual((d['market'], d['side'], d['line'], d['odds_before'], d['odds_now']), ('handicap', 'home', '-0.75', '2.31', '1.96'))
        self.assertEqual(d['drop_pct'], '15.15')
        self.assertEqual(d['kickoff_utc'], (SENT + timedelta(minutes=20)).isoformat())
        self.assertEqual(d['go'], '31758')

    def test_total_win_draw_and_hours(self):
        self.assertEqual(drop('Total under 2 — odds 2.52 → 2.01 (−20%)')['side'], 'under')
        w = drop('Win: Riga FC — odds 2.28 → 1.92 (−16%)', teams='Kauno Zalgiris – Riga FC', wait='1 h 6 min')
        self.assertEqual((w['market'], w['side'], w['kickoff_utc']), ('win', 'away', (SENT + timedelta(minutes=66)).isoformat()))
        self.assertEqual(drop('Draw — odds 3.15 → 2.64 (−16%)')['market'], 'draw')

    def test_rejects_unknown_team_and_rising_odds(self):
        self.assertIsNone(drop('Handicap Outra Equipa (−0.75) — odds 2.31 → 1.96 (−15%)'))
        self.assertIsNone(drop('Handicap Sao Paulo Women U20 (−0.75) — odds 1.90 → 1.96 (−3%)'))


class Patterns(unittest.TestCase):
    T = 'Casa FC – Fora FC'

    def test_p1_p3_contra_handicap_away_underdog(self):
        d = drop('Handicap Fora FC (+0.25) — odds 2.20 → 1.90 (−14%)', teams=self.T, comp='Liga')
        dec = dp.decide(d)
        self.assertEqual((dec['patterns'], dec['action']), (['P1', 'P3'], 'contra'))
        self.assertEqual((dec['bet']['label'], dec['bet']['line']), ('Handicap Casa FC (-0.25)', '-0.25'))
        self.assertTrue(dec['bet']['odds_estimated'])

    def test_drop_above_15_is_not_p1_p3(self):
        d = drop('Handicap Fora FC (+0.25) — odds 2.40 → 1.90 (−21%)', teams=self.T, comp='Liga')
        self.assertEqual(dp.decide(d)['patterns'], [])

    def test_p2_reserves_but_not_willem_ii(self):
        self.assertEqual(dp.patterns(drop('Total over 3 — odds 2.40 → 2.00 (−17%)', teams='Athletic Bilbao B – Leonesa', comp='Liga')), ['P2'])
        self.assertEqual(dp.patterns(drop('Total over 3 — odds 2.40 → 2.00 (−17%)', teams='Groningen – Willem II', comp='Eredivisie')), [])

    def test_p4_follow_seniors_only(self):
        d = drop('Win: Casa FC — odds 2.10 → 1.80 (−14%)', teams=self.T, comp='Liga')
        self.assertEqual((dp.decide(d)['patterns'], dp.decide(d)['bet']['label']), (['P4'], 'Vitória Casa FC'))
        self.assertEqual(dp.patterns(drop('Win: Casa FC — odds 2.10 → 1.80 (−14%)', teams=self.T, comp='Liga U19')), [])

    def test_p4_vs_p3_conflict(self):
        d = drop('Win: Fora FC — odds 2.10 → 1.85 (−12%)', teams=self.T, comp='Liga')
        dec = dp.decide(d)
        self.assertTrue(dec['conflict'])
        self.assertIsNone(dec['bet'])

    def test_p5_over_lines(self):
        for line, expected in (('2.5', ['P5']), ('2.75', ['P5']), ('3', []), ('2.25', [])):
            self.assertEqual(dp.patterns(drop('Total over %s — odds 2.20 → 1.85 (−16%%)' % line, teams=self.T, comp='Liga')), expected, line)

    def test_contra_win_is_double_chance(self):
        d = drop('Win: Fora FC — odds 2.60 → 2.25 (−13%)', teams='Casa FC – Fora FC', comp='Liga U21')
        self.assertEqual(dp.bet_for(d, 'contra')['label'], 'Dupla hipótese: empate ou Casa FC')


class Settle(unittest.TestCase):
    def test_asian_quarter_lines(self):
        bet = {'market': 'handicap', 'side': 'home', 'line': '-0.75', 'odds': '2.0'}
        self.assertEqual(dp.settle(bet, [2, 0]), 1.0)
        self.assertEqual(dp.settle(bet, [1, 0]), 0.5)          # meia vitória
        self.assertEqual(dp.settle(bet, [1, 1]), -1.0)
        away = {'market': 'handicap', 'side': 'away', 'line': '0.25', 'odds': '2.0'}
        self.assertEqual(dp.settle(away, [1, 1]), 0.5)
        self.assertEqual(dp.settle(away, [1, 0]), -1.0)

    def test_totals_and_double_chance(self):
        self.assertEqual(dp.settle({'market': 'total', 'side': 'over', 'line': '2.75', 'odds': '2.0'}, [2, 1]), 0.5)
        self.assertEqual(dp.settle({'market': 'total', 'side': 'under', 'line': '2', 'odds': '1.9'}, [1, 1]), 0.0)
        self.assertAlmostEqual(dp.settle({'market': 'double_chance', 'side': 'Xhome', 'line': None, 'odds': '1.5'}, [0, 0]), 0.5)
        self.assertEqual(dp.settle({'market': 'double_chance', 'side': '12', 'line': None, 'odds': '1.3'}, [1, 1]), -1.0)


class ReportAndAlert(unittest.TestCase):
    def rows(self):
        return [{'message_id': 1, 'date_utc': SENT.isoformat(), 'collected_at_utc': (SENT + timedelta(minutes=1)).isoformat(),
                 'text': msg('Total over 2.5 — odds 2.20 → 1.85 (−16%)', teams='Casa FC – Fora FC', comp='Liga', wait='1 h')},
                {'message_id': 2, 'date_utc': SENT.isoformat(), 'collected_at_utc': SENT.isoformat(),
                 'text': msg('Total over 2.5 — odds 2.10 → 1.80 (−14%)', teams='Casa FC – Fora FC', comp='Liga', wait='1 h')}]

    def test_one_bet_per_game_and_roi(self):
        key = dp.game_key(dp.parse(self.rows()[0]['text'], SENT))
        block = dp.report_block(self.rows(), {key: {'ft': [2, 1], 'source': 'BSD'}}, SENT + timedelta(hours=4))
        self.assertEqual((block['with_bet'], block['settled']), (1, 1))
        self.assertEqual(block['patterns']['P5']['bets'], 1)
        self.assertAlmostEqual(block['roi'], 0.85)
        self.assertEqual(len(block['recent']), 2)

    def test_alert_only_fresh_and_before_kickoff(self):
        now = SENT + timedelta(minutes=5)
        block = dp.report_block(self.rows(), {}, now)
        notices = notify.drop_notices({dp.REPORT_KEY: block}, now)
        self.assertEqual(len(notices), 1)
        n = notices[0]
        self.assertIn('Aposta: Total Over 2.5 · odd 1.85', n.text)
        self.assertTrue(notify.guard_claims(n.text, {}, n.claims))
        self.assertTrue(n.still_current(now))
        self.assertFalse(n.still_current(SENT + timedelta(minutes=60)))
        self.assertEqual(notify.drop_notices({dp.REPORT_KEY: dp.report_block(self.rows(), {}, SENT + timedelta(minutes=45))},
                                             SENT + timedelta(minutes=45)), [])


class Lead(unittest.TestCase):
    def test_no_alert_for_games_more_than_12h_away(self):
        def rows(wait):
            return [{'message_id': 5, 'date_utc': SENT.isoformat(), 'collected_at_utc': SENT.isoformat(),
                     'text': msg('Total over 2.5 — odds 2.20 → 1.85 (−16%)', teams='Casa FC – Fora FC', comp='Liga', wait=wait)}]
        now = SENT + timedelta(minutes=5)
        far = dp.report_block(rows('12 h 53 min'), {}, now)
        self.assertEqual(notify.drop_notices({dp.REPORT_KEY: far}, now), [])
        self.assertEqual(len(far['upcoming']), 1)                 # continua no painel
        near = dp.report_block(rows('11 h 50 min'), {}, now)
        self.assertEqual(len(notify.drop_notices({dp.REPORT_KEY: near}, now)), 1)


class Results(unittest.TestCase):
    def test_match_unique_event_by_teams_and_time(self):
        target = {'home': 'Casa FC', 'away': 'Fora FC', 'kickoff_utc': SENT.isoformat()}
        ev = {'id': 7, 'home_team': {'name': 'Casa FC'}, 'away_team': {'name': 'Fora FC'}, 'event_date': SENT.isoformat(),
              'status': 'finished', 'home_score': 2, 'away_score': 1}
        far = dict(ev, id=8, event_date=(SENT + timedelta(hours=5)).isoformat())
        self.assertEqual(dr.match(target, [ev, far], {})['id'], 7)
        self.assertIsNone(dr.match(target, [ev, dict(ev, id=9)], {}))

    def test_run_without_key_does_nothing(self):
        self.assertIsNone(dr.run(token='', hl_token=''))

    def _rows(self):
        # dois jogos P5 (Over 2.5) em dias diferentes, já terminados
        out = []
        for i, (teams, day) in enumerate((('Velho FC – Antigo FC', 1), ('Novo FC – Recente FC', 3))):
            sent = datetime(2026, 12, day, 10, 0, tzinfo=timezone.utc)
            out.append({'message_id': 900 + i, 'date_utc': sent.isoformat(), 'collected_at_utc': sent.isoformat(),
                        'text': msg('Total over 2.5 — odds 2.10 → 1.85 (−12%)', teams=teams, wait='1 h')})
        return out

    def _ev(self, i, home, away, day, h=2, a=1):
        return {'id': i, 'home_team': {'name': home}, 'away_team': {'name': away}, 'status': 'finished',
                'event_date': datetime(2026, 12, day, 11, 0, tzinfo=timezone.utc).isoformat(), 'home_score': h, 'away_score': a}

    def test_reads_oldest_day_first_and_resumes_offset(self):
        import tempfile
        from unittest import mock
        now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
        filler = [self._ev(100 + i, 'X%d' % i, 'Y%d' % i, 1) for i in range(3)]
        pages = {('2026-12-01', 0): (filler, True), ('2026-12-01', 3): ([self._ev(1, 'Velho FC', 'Antigo FC', 1)], False),
                 ('2026-12-03', 0): ([self._ev(2, 'Novo FC', 'Recente FC', 3, 0, 0)], False)}
        calls = []
        def fetch(url, token):
            from urllib.parse import urlparse, parse_qs
            q = parse_qs(urlparse(url).query)
            key = (q['date_from'][0], int(q['offset'][0]))
            calls.append(key)
            events, more = pages[key]
            return {'results': events, 'next': 'x' if more else None}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dr, 'data_dir', lambda: __import__('pathlib').Path(tmp)), \
                mock.patch.object(dr, 'MAX_REQUESTS', 1), mock.patch.object(dr.bsd, 'load_aliases', lambda: {}):
            s1 = dr.run(fetch=fetch, now=now, token='k', hl_token='', rows=self._rows())
            self.assertEqual(calls, [('2026-12-01', 0)])                  # começa pelo dia mais antigo
            self.assertEqual(s1['scan']['2026-12-01']['offset'], 3)
            s2 = dr.run(fetch=fetch, now=now + timedelta(hours=1), token='k', hl_token='', rows=self._rows())
            self.assertEqual(calls[-1], ('2026-12-01', 3))                # continua onde parou
            self.assertEqual(len(s2['results']), 1)
            s3 = dr.run(fetch=fetch, now=now + timedelta(hours=2), token='k', hl_token='', rows=self._rows())
            self.assertEqual(calls[-1], ('2026-12-03', 0))
            self.assertEqual(len(s3['results']), 2)
            self.assertEqual(s3['stats']['still_pending'], 0)

    def test_highlightly_only_after_full_bsd_day(self):
        import tempfile
        from unittest import mock
        now = datetime(2026, 12, 4, 8, 0, tzinfo=timezone.utc)
        rows = self._rows()[:1]
        bsd_fetch = lambda url, token: {'results': [], 'next': None}
        hl_calls = []
        def hl_fetch(params, token):
            hl_calls.append(params['date'])
            m = {'id': 55, 'date': '2026-12-01T11:00:00Z', 'homeTeam': {'name': 'Velho FC'}, 'awayTeam': {'name': 'Antigo FC'},
                 'state': {'description': 'Finished', 'score': {'current': '1 - 3'}}}
            return {'data': [m], 'pagination': {'totalCount': 1}}, 90
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(dr, 'data_dir', lambda: __import__('pathlib').Path(tmp)), \
                mock.patch.object(dr.bsd, 'load_aliases', lambda: {}):
            s = dr.run(fetch=bsd_fetch, now=now, token='k', hl_token='h', rows=rows, hl_fetch=hl_fetch)
        self.assertEqual(hl_calls, ['2026-12-01'])
        res = next(iter(s['results'].values()))
        self.assertEqual((res['ft'], res['source']), ([1, 3], 'Highlightly'))
        self.assertEqual(dp.settle({'market': 'total', 'side': 'over', 'line': '2.5', 'odds': '1.85'}, res['ft']), 0.85)


if __name__ == '__main__':
    unittest.main()
