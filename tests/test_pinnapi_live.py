import datetime as dt
import importlib.util
import io
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('pinnapi_live', ROOT/'scripts/pinnapi_live.py')
pl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pl)

KICK = dt.datetime(2026, 12, 10, 20, 0, tzinfo=dt.timezone.utc)


def event(eid, o25, u25, o35=3.2, u35=1.33, league='England - Championship', parent=None, starts=KICK):
    return {'event_id': eid, 'home': 'Alpha', 'away': 'Beta', 'league_name': league, 'parent_id': parent,
            'starts': starts.isoformat().replace('+00:00', 'Z'),
            'periods': {'num_0': {'totals': {'2.5': {'points': 2.5, 'over': o25, 'under': u25, 'max': 500},
                                             '3.5': {'points': 3.5, 'over': o35, 'under': u35, 'max': 500},
                                             '9.5': {'points': 9.5, 'over': 1.9, 'under': 1.9}}}}}


class FakeApi:
    def __init__(self, state):
        self.state, self.calls, self.events = state, [], []

    def get(self, path, **params):
        q = self.state['quota']
        if q['used'] >= pl.DAILY_CAP:
            raise RuntimeError('limite diário atingido')
        q['used'] += 1
        self.calls.append(path)
        if path == '/kit/v1/markets':
            return {'events': self.events}
        return {'total': 3, 'drops': [{'event_id': 1, 'drop_pct': 6.1, 'starts': '2030-01-01T00:00:00Z', 'market': 'total'},
                                      {'event_id': 3, 'drop_pct': 6.1, 'starts': '2030-01-01T00:00:00Z', 'parent_id': 1,
                                       'league': 'England - Championship Bookings'},
                                      {'event_id': 2, 'drop_pct': 4.0, 'starts': '2020-01-01T00:00:00Z'}]}


class Live(unittest.TestCase):
    def snap(self, st, api, hours_before, o25, u25, minute=40):
        api.events = [event(1, o25, u25), event(2, 1.9, 1.9, league='England - Championship Corners'),
                      event(3, 1.9, 1.9, parent=99)]
        now = KICK - dt.timedelta(hours=hours_before)
        now = now.replace(minute=minute)
        pl.run(st, api, now, log=lambda *a: None)
        return now

    def test_full_cycle(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        self.snap(st, api, 25, 2.00, 1.90)       # abertura
        self.snap(st, api, 5, 2.00, 1.80)
        self.snap(st, api, 2, 2.00, 1.70)        # Under 2.5 cai 10,5 % em 24 h
        self.assertEqual(list(st['events']), ['1'])          # cantos e especiais ignorados; linha 9.5 fora do intervalo
        self.assertEqual(sorted(st['events']['1']['lines']), ['2.5', '3.5'])
        live = pl.live_signals(st, KICK - dt.timedelta(hours=1))
        self.assertEqual([(x['line'], x['side']) for x in live[0]['lines']], [(2.5, 'under')])
        up = pl.upcoming(st, KICK - dt.timedelta(hours=1))
        self.assertEqual(len(up), 1)
        mv = {m['k']: m for m in up[0]['moves']}
        self.assertEqual(mv['tot|2.5|under']['drop'], 10.53)
        self.assertEqual(up[0]['total'], {'line': '2.5', 'over': 2.0, 'under': 1.7})
        self.snap(st, api, -4, 2.00, 1.70)       # 4 h depois do início: ficha fechada
        g = st['games']['1']
        u = next(x for x in g['lines'] if x['line'] == 2.5 and x['side'] == 'under')
        self.assertEqual((u['open'], u['close'], u['drop'], u['d6']), (1.9, 1.7, 10.53, 10.53))   # às 14:00 (6 h antes) ainda estava a 1,90
        self.assertNotIn('rules', g)
        self.assertEqual(st['events'], {})
        out = pl.public(st, KICK)
        self.assertEqual(out['counts']['closed'], 1)
        self.assertEqual(out['counts']['full_coverage'], 1)
        json.dumps(out)

    def test_finished_keeps_started_games_and_archives_pinnapi_drops(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        self.snap(st, api, 25, 2.00, 1.90)
        self.snap(st, api, 2, 2.00, 1.70)
        self.assertEqual(sorted(st['drops_archive']), ['1|None|None|None', '3|None|None|None'])   # jogo de 2020 descartado
        during = pl.finished(st, KICK + dt.timedelta(hours=1))                 # já começou, ficha ainda aberta
        self.assertEqual([(g['event_id'], g['status']) for g in during], [('1', 'em curso')])
        self.assertEqual(during[0]['moves'][0]['k'], 'tot|2.5|under')
        self.assertEqual(during[0]['n_api'], 2)                                # golos + cartões (evento-filho junta-se ao pai)
        self.assertEqual(pl.upcoming(st, KICK + dt.timedelta(hours=1)), [])   # e já não está em "próximos"
        self.snap(st, api, -4, 2.00, 1.70)                                     # ficha fechada
        after = pl.finished(st, KICK + dt.timedelta(hours=4))
        self.assertEqual([(g['event_id'], g['status']) for g in after], [('1', 'à espera de resultado')])
        self.assertEqual(after[0]['moves'][0]['max'], 10.53)
        self.assertEqual(pl.finished(st, KICK + dt.timedelta(days=8)), [])     # sai ao fim de 7 dias
        self.assertIn('finished', pl.public(st, KICK + dt.timedelta(hours=4)))

    def test_partial_coverage_does_not_count_24h_window(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        self.snap(st, api, 3, 2.0, 1.9)
        self.snap(st, api, 1, 2.0, 1.6)
        self.snap(st, api, -4, 2.0, 1.6)
        g = st['games']['1']
        u = next(x for x in g['lines'] if x['line'] == 2.5 and x['side'] == 'under')
        self.assertIsNone(u['drop'])
        self.assertIsNone(u['d6'])
        self.assertIsNotNone(u['d2'])

    def test_drops_endpoint_once_per_hour_and_daily_cap(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        self.snap(st, api, 10, 2.0, 1.9, minute=5)
        self.snap(st, api, 10, 2.0, 1.9, minute=25)
        self.assertEqual(api.calls.count('/api/drops'), 1)
        self.snap(st, api, 8, 2.0, 1.9, minute=35)             # 1 h 30 depois: nova consulta
        self.assertEqual(api.calls.count('/api/drops'), 2)
        self.assertEqual(st['drops_api']['total'], 3)
        self.assertIn('market', st['drops_api']['keys'])
        rows = pl.pinnapi_drops(st, KICK)['rows']                   # jogo passado fica de fora; cartões só para ver
        self.assertEqual([(r['event_id'], r['category']) for r in rows], [(1, 'golos'), (3, 'cartoes')])
        st['quota']['used'] = pl.DAILY_CAP
        with self.assertRaises(RuntimeError):
            self.snap(st, api, 10, 2.0, 1.9, minute=45)

    def test_api_header_and_no_key_in_outputs(self):
        st = pl.load_state('/nonexistent')
        st['quota'] = {'day': '2026-12-10', 'used': 0}
        seen = {}
        def opener(req, timeout=None):
            seen['hdr'] = req.get_header('X-portal-apikey')
            seen['url'] = req.full_url
            r = io.BytesIO(b'{"events": []}'); r.__enter__ = lambda *a: r; r.__exit__ = lambda *a: None
            return r
        api = pl.Api('SECRET', st, opener=opener)
        api.get('/kit/v1/markets', sport_id=1, event_type='prematch')
        self.assertEqual(seen['hdr'], 'SECRET')
        self.assertNotIn('SECRET', seen['url'])
        self.assertNotIn('SECRET', json.dumps(st) + json.dumps(pl.public(st, KICK)))


if __name__ == '__main__':
    unittest.main()


class Limpar(unittest.TestCase):
    """28/12/2026 (ADR 0011): o estado publicado perde os registos do que foi retirado e nada mais."""
    def state(self):
        cell = pl.padrao.CELL
        return {'alerta_a': {'sent': {'1': {}}}, 'over_provavel': {'sent': {'1': {}}}, 'quedas_multiplas': {'sent': {'1': {}}}, 'events': {},
                'brain': {'picks': {'a': 1}, 'registry': {'a': 1}, 'picks_hit': {'b': 1}, 'registry_hit': {'r': {'status': 'rejeitado'}}},
                'thinker': {'learned': {'day': '2026-12-28', 'cells': [{'window': 'obs', 'level': 'indicio'}]},
                            'picks': {'aposta': {'level': 'aposta', 'cell': 'x', 'event_id': '1'}, 'indicio': {'level': 'indicio', 'cell': 'x', 'event_id': '1'},
                                      'foco': {'level': 'indicio', 'cell': cell, 'event_id': '1'}}},
                'games': {'1': {'goals': 3, 'ft': [2, 1], 'mk': {'ml|home': {'c': 2.0}}, 'rules': {'R1': {}}, 'signals': {}, 'obs_done': True}}}

    def test_removes_only_what_was_retired(self):
        s = self.state()
        pl.limpar(s)
        self.assertEqual(sorted(s), ['brain', 'events', 'games', 'quedas_multiplas', 'thinker'])
        self.assertEqual(sorted(s['brain']), ['picks_hit', 'registry_hit'])               # os rejeitados contam para o Holm: ficam
        self.assertEqual(sorted(s['thinker']['picks']), ['aposta', 'foco'])               # o «antes do teste» do padrão em foco fica
        self.assertNotIn('learned', s['thinker'])                                         # aprendido com as janelas antigas
        self.assertEqual(s['games'], {'1': {'goals': 3, 'ft': [2, 1], 'mk': {'ml|home': {'c': 2.0}}}})

    def test_repeating_changes_nothing_and_an_empty_state_is_fine(self):
        s = self.state()
        pl.limpar(s)
        s['thinker']['learned'] = {'day': '2026-12-28', 'cells': [{'window': '24h', 'level': 'aposta'}]}
        antes = json.dumps(s, sort_keys=True)
        pl.limpar(s)
        self.assertEqual(json.dumps(s, sort_keys=True), antes)
        vazio = pl.load_state('/nonexistent')
        pl.limpar(vazio)
        self.assertEqual(vazio['games'], {})

    def test_first_collection_after_the_cleanup_runs_with_the_old_learning(self):
        """Sem deitar fora o que foi aprendido com a janela «obs», o Pensador rebentava na primeira recolha."""
        s = self.state()
        s['games'] = {}
        pl.limpar(s)
        pl.th.step(s, KICK, [], pl.lines_of, log=lambda *a: None)
        self.assertEqual({c['window'] for c in s['thinker']['learned']['cells']}, {'24h', '6h', '2h'})


class SettleNow(unittest.TestCase):
    class FakeBSD:
        def __init__(self):
            self.calls = []

        def finished(self, day):
            self.calls.append(day)
            if day != dt.date(2026, 12, 8):
                return []
            return [{'home_team': 'Alpha FC', 'away_team': 'Beta', 'event_date': '2026-12-08T19:00:00Z',
                     'home_score': 2, 'away_score': 1}]

    def state(self):
        st = pl.load_state('/x')
        st['games']['9'] = {'fixtureId': 'pinnapi-9', 'source': 'pinnapi', 'status': 'ok', 'kickoff': '2026-12-08T19:00:00Z',
                            'home': 'Alpha', 'away': 'Beta', 'coverage_h': 1.9, 'goals': None, 'score_wanted': True,
                            'lines': [{'line': 2.5, 'side': 'over', 'open': 2.0, 'close': 1.8, 'drop': None,
                                       'd6': None, 'd2': None}]}
        return st

    def test_settles_tonight_and_throttles(self):
        st, bsd = self.state(), self.FakeBSD()
        now = dt.datetime(2026, 12, 8, 22, 10, tzinfo=dt.timezone.utc)
        self.assertEqual(pl.settle_now(st, bsd, now, log=lambda *a: None), 1)
        self.assertEqual(st['games']['9']['goals'], 3)
        st['games']['9']['goals'] = None
        self.assertEqual(pl.settle_now(st, bsd, now + dt.timedelta(minutes=20), log=lambda *a: None), 0)   # ainda não passou 1 h
        self.assertEqual(pl.settle_now(st, bsd, now + dt.timedelta(minutes=60), log=lambda *a: None), 1)

class ClosesArchive(unittest.TestCase):
    """Fecho de todos os resultados de cada mercado arquivado antes de a série de fotografias ser largada."""

    def ev(self, home_ml, draw_ml=3.4, away=True):
        e = event(1, 2.0, 1.9)
        ml = {'home': home_ml, 'draw': draw_ml}
        if away:
            ml['away'] = 4.0
        e['periods']['num_0']['money_line'] = ml
        e['periods']['num_0']['spreads'] = {'-0.5': {'hdp': -0.5, 'home': 1.95, 'away': 1.95}}
        return e

    def run_at(self, st, api, now, closes=None):
        pl.run(st, api, now, log=lambda *a: None, closes=closes)

    def test_last_photo_before_kickoff_all_outcomes(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        api.events = [self.ev(2.10)]
        self.run_at(st, api, KICK - dt.timedelta(hours=5))
        api.events = [self.ev(2.00)]
        self.run_at(st, api, KICK - dt.timedelta(minutes=30))
        api.events = [self.ev(1.50)]                                # depois do início: não conta para o fecho
        self.run_at(st, api, KICK + dt.timedelta(minutes=10))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        by = {r['key']: r for r in closes}
        self.assertEqual(sorted(by), ['1|ah|-0.5', '1|ml|', '1|tot|2.5', '1|tot|3.5'])
        ml = by['1|ml|']
        self.assertEqual(ml['outcomes'], {'home': 2.0, 'draw': 3.4, 'away': 4.0})
        self.assertTrue(ml['complete'])
        self.assertEqual(ml['ts_by_outcome']['home'], pl.pd.iso(KICK - dt.timedelta(minutes=30)))
        self.assertEqual(ml['ts_photo'], pl.pd.iso(KICK - dt.timedelta(minutes=30)))
        self.assertEqual(ml['min_before_ko'], 30.0)
        self.assertEqual(by['1|tot|2.5']['outcomes'], {'over': 2.0, 'under': 1.9})
        self.assertEqual(by['1|ah|-0.5']['line'], -0.5)

    def test_incomplete_market_is_marked(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        api.events = [self.ev(2.10, away=False)]
        self.run_at(st, api, KICK - dt.timedelta(hours=2))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        ml = next(r for r in closes if r['market'] == 'ml')
        self.assertFalse(ml['complete'])
        self.assertNotIn('away', ml['outcomes'])

    def test_unchanged_odds_are_seen_until_the_last_photo(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        api.events = [self.ev(2.10)]
        for minutes in (300, 40, 20):                                # a odd nunca muda
            self.run_at(st, api, KICK - dt.timedelta(minutes=minutes))
        api.events = []                                              # o jogo começou: sai da lista
        self.run_at(st, api, KICK + dt.timedelta(minutes=5))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        for r in closes:
            self.assertEqual((r['min_before_ko'], r['seen_before_ko']), (300.0, 20.0), r['key'])
            self.assertEqual(r['last_seen'], pl.pd.iso(KICK - dt.timedelta(minutes=20)))
        game = st['games']['1']
        self.assertEqual(game['last_seen'], pl.pd.iso(KICK - dt.timedelta(minutes=20)))
        self.assertNotIn('gone', game)

    def test_withdrawn_line_is_not_reported_as_fresh(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        without = self.ev(2.10)
        del without['periods']['num_0']['totals']['3.5']
        for minutes, e in ((300, self.ev(2.10)), (120, without), (100, self.ev(2.10)), (80, self.ev(2.10)), (60, without), (20, without)):
            api.events = [e]                                         # retirada, volta, e é retirada de vez
            self.run_at(st, api, KICK - dt.timedelta(minutes=minutes))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        by = {r['key']: r['seen_before_ko'] for r in closes}
        self.assertEqual(by, {'1|ah|-0.5': 20.0, '1|ml|': 20.0, '1|tot|2.5': 20.0, '1|tot|3.5': 80.0})
        self.assertEqual(st['games']['1']['gone'], {k: pl.pd.iso(KICK - dt.timedelta(minutes=80)) for k in ('tot|3.5|over', 'tot|3.5|under')})

    def test_missed_photos_do_not_refresh_last_seen(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        api.events = [self.ev(2.10)]
        self.run_at(st, api, KICK - dt.timedelta(minutes=90))
        api.events = []                                              # fotografias sem o jogo
        self.run_at(st, api, KICK - dt.timedelta(minutes=20))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        self.assertEqual({r['seen_before_ko'] for r in closes}, {90.0})

    def test_state_from_before_last_seen_existed(self):
        st = pl.load_state('/nonexistent')
        api = FakeApi(st)
        api.events = [self.ev(2.10)]
        self.run_at(st, api, KICK - dt.timedelta(minutes=300))
        for k in ('last_seen', 'gone'):
            del st['events']['1'][k]                                 # estado gravado pelo código anterior
        old = json.loads(json.dumps(st))
        closes = []
        self.run_at(old, FakeApi(old), KICK + dt.timedelta(hours=4), closes)
        self.assertEqual({(r['last_seen'], r['seen_before_ko']) for r in closes}, {(None, None)})   # não se inventa
        without = self.ev(2.10)
        del without['periods']['num_0']['totals']['3.5']
        api.events = [without]
        self.run_at(st, api, KICK - dt.timedelta(minutes=20))
        closes = []
        self.run_at(st, api, KICK + dt.timedelta(hours=4), closes)
        by = {r['key']: r['seen_before_ko'] for r in closes}
        self.assertEqual((by['1|tot|2.5'], by['1|tot|3.5']), (20.0, None))

    def test_append_only_never_rewrites(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'closes_archive.jsonl'
            a = {'key': 'x|ml|', 'outcomes': {'home': 2.0}}
            self.assertEqual(pl.append_closes(path, [a]), 1)
            first = path.read_text(encoding='utf-8')
            self.assertEqual(pl.append_closes(path, [dict(a, outcomes={'home': 9.9}), {'key': 'y|ml|'}]), 1)
            text = path.read_text(encoding='utf-8')
            self.assertTrue(text.startswith(first))                  # linha antiga intacta
            self.assertEqual(len(text.splitlines()), 2)

    def test_refuses_when_archive_missing_but_state_says_it_exists(self):
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / 'st.json'
            st = pl.load_state('/nonexistent')
            st['closes_archive_since'] = '2026-12-13T00:00:00Z'
            state.write_text(json.dumps(st), encoding='utf-8')
            argv = ['pinnapi_live.py', '--state', str(state), '--out', str(Path(d) / 'o.json'),
                    '--closes', str(Path(d) / 'closes_archive.jsonl')]
            with mock.patch.object(sys, 'argv', argv), mock.patch.dict('os.environ', {'PINNAPI_KEY': ''}), \
                    mock.patch('sys.stdout', new=io.StringIO()):
                self.assertEqual(pl.main(), 2)
            self.assertFalse((Path(d) / 'closes_archive.jsonl').exists())
            self.assertFalse((Path(d) / 'o.json').exists())
