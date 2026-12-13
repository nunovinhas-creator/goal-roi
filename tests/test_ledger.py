"""Fase 0 — ledger de picks: idempotência, CLV, flags de fecho em falta e falha da reconciliação."""
import contextlib
import copy
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('build_ledger', ROOT / 'scripts/build_ledger.py')
bl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bl)
import drops_brain as br  # noqa: E402
import drops_thinker as th  # noqa: E402
import pinnacle_drops as pdr  # noqa: E402


def hist_game(fid, goals, over, under, rules=True):
    lines = [{'line': 2.5, 'side': 'over', 'open': over, 'close': over},
             {'line': 2.5, 'side': 'under', 'open': under, 'close': under}] if under else \
            [{'line': 2.5, 'side': 'over', 'open': over, 'close': over}]
    mk = {'tot|2.5|over': {'o': over, 'c': over}}
    if under:
        mk['tot|2.5|under'] = {'o': under, 'c': under}
    return {'fixtureId': fid, 'kickoff': '2026-12-05T15:00:00Z', 'home': 'Alpha %s' % fid, 'away': 'Beta',
            'league': 'Liga', 'status': 'ok', 'lines': lines, 'mk': mk, 'goals': goals,
            'ft': [goals, 0] if goals is not None else None, 'ft_source': 'bsd' if goals is not None else None,
            'rules': {'R1': {'line': 2.5, 'odds': over}} if rules else {}}


def fixtures():
    hist = {'games': {'a': hist_game('a', 3, 1.606, 2.30), 'b': hist_game('b', 1, 1.90, None),
                      'c': hist_game('c', None, 2.00, 1.85)}}
    hist_pub = {'rules': pdr.summary({k: g for k, g in hist['games'].items() if g['status'] == 'ok'})}
    live = {'games': {'7': {'fixtureId': 'pinnapi-7', 'status': 'ok', 'kickoff': '2026-12-10T20:00:00Z',
                            'home': 'Gama', 'away': 'Delta', 'league': 'L', 'goals': 3, 'ft': [2, 1],
                            'ft_source': 'espn',
                            'mk': {'tot|2.5|over': {'o': 2.0, 'c': 1.9}, 'tot|2.5|under': {'o': 1.8, 'c': 1.95},
                                   'ml|home': {'c': 2.0}, 'ml|draw': {'c': 3.5}, 'ml|away': {'c': 4.0}},
                            'lines': []}},
            'events': {},
            'thinker': {'picks': {'7|2.5|under': {'id': '7|2.5|under', 'event_id': '7', 'home': 'Gama', 'away': 'Delta',
                                                  'league': 'L', 'kickoff': '2026-12-10T20:00:00Z',
                                                  'decided_at': '2026-12-10T18:00:00Z', 'line': 2.5, 'side': 'under',
                                                  'odds': 1.95, 'level': 'indicio', 'cell': 'c1', 'goals': 3,
                                                  'units': -1.0}}},
            'brain': {'picks_hit': {'7|ml|home': {'id': '7|ml|home', 'event_id': '7', 'home': 'Gama', 'away': 'Delta',
                                                  'league': 'L', 'kickoff': '2026-12-10T20:00:00Z',
                                                  'decided_at': '2026-12-10T14:00:00Z', 'key': 'ml|home',
                                                  'bet': 'ml_home', 'odds': 2.1, 'pattern': 'p', 'level': 'em teste',
                                                  'telegram': 'não envia (em teste)', 'units': 1.1, 'hit': 1}}},
            'alerta_a': {'sent': {}}}
    live_pub = {'generated_at_utc': '2026-12-13T12:00:00Z',
                'thinker': {'follow': th.follow_stats(live)},
                'brain': {'hit': {'follow': br.public_hit(live['brain'], {})['follow']}}}
    report = {'generated_at_utc': '2026-12-13T12:00:00+00:00', 'groups': {}, 'accuracy': {}}
    return hist, hist_pub, live, live_pub, report


class Ledger(unittest.TestCase):
    def run_main(self, d, hist, hist_pub, live, live_pub, report):
        files = {'pinnacle_estado.json': hist, 'pinnacle.json': hist_pub, 'pinnapi_estado.json': live,
                 'pinnapi.json': live_pub, 'report.json': report}
        for name, data in files.items():
            (d / name).write_text(json.dumps(data), encoding='utf-8')
        (d / 'closes.jsonl').write_text('', encoding='utf-8')
        argv = ['--out-dir', str(d / 'out'), '--report', str(d / 'report.json'),
                '--pinnacle-estado', str(d / 'pinnacle_estado.json'), '--pinnacle', str(d / 'pinnacle.json'),
                '--pinnapi-estado', str(d / 'pinnapi_estado.json'), '--pinnapi', str(d / 'pinnapi.json'),
                '--closes', str(d / 'closes.jsonl')]
        with mock.patch.object(bl, 'scangoal_rows', lambda report, closes, extra: []), \
                contextlib.redirect_stdout(io.StringIO()):
            return bl.main(argv)

    def test_idempotent_and_reconciles(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            self.assertEqual(self.run_main(d, *fixtures()), 0)
            first = {p.name: p.read_bytes() for p in (d / 'out').iterdir()}
            self.assertEqual(self.run_main(d, *fixtures()), 0)
            second = {p.name: p.read_bytes() for p in (d / 'out').iterdir()}
            self.assertEqual(first, second)
            rows = list(bl.csv.DictReader(io.StringIO(first['picks_ledger.csv'].decode('utf-8'))))
            self.assertEqual(len({r['pick_id'] for r in rows}), len(rows))
            self.assertEqual(rows and list(rows[0])[:20], bl.COLUMNS[:20])

    def test_clv_known_case(self):
        r = bl.Row()
        info = {'outcomes': {'over': 1.606, 'under': 2.30}, 'side': 'under', 'tipo': 'real', 'min_antes_ko': None,
                'completo': True, 'flags': ['sem_hora_fecho'], 'need': ('over', 'under')}
        bl.apply_close(r, info, 2.5, 'tot|2.5|under')
        # p(under) = (1/2,30) / (1/1,606 + 1/2,30) -> odd justa 2,4321; CLV = 2,5 / 2,4321 − 1
        self.assertEqual(r['odd_justa_fecho'], '2.4321')
        self.assertEqual(r['clv_pct'], '0.027906')
        self.assertEqual((r['metodo_margem'], r['odds_fecho_mercado_completo'], r['fecho_tipo']), ('basic', 'sim', 'real'))

    def test_missing_close_side_is_flagged_not_imputed(self):
        hist, *_ = fixtures()
        closes = bl.Closes(hist, {}, [])
        rows = bl.rules_rows(hist, None, closes)
        b = next(r for r in rows if r['jogo'].startswith('Alpha b'))
        self.assertIn('sem_fecho_completo', b.flags)
        self.assertEqual((b['clv_pct'], b['odd_justa_fecho'], b['odds_fecho_mercado_completo']), ('', '', 'nao'))
        self.assertEqual(b['odd_fecho_pinnacle'], '1.9000')            # o lado conhecido fica, o justo não
        c = next(r for r in rows if r['jogo'].startswith('Alpha c'))
        self.assertEqual((c['resultado'], c['em_metricas'], c['lucro']), ('pendente', 'nao', ''))

    def test_scangoal_before_pinnacle_and_live_have_no_clv(self):
        closes = bl.Closes({'games': {}}, {}, [])
        self.assertEqual(closes.exact('2026-12-05', 'X', 'Y'), (None, None))
        self.assertEqual(bl.scangoal_key({'market': 'Asian Handicap', 'selection': 'Beta (0.25)', 'teams': ['Alpha', 'Beta']}),
                         'ah|-0.25|away')
        self.assertEqual(bl.scangoal_key({'market': '1X2', 'selection': '2', 'teams': ['Alpha', 'Beta']}), 'ml|away')
        self.assertEqual(bl.scangoal_key({'market': 'Asian Total', 'selection': 'Over 2.75', 'teams': ['A', 'B']}),
                         'tot|2.75|over')
        self.assertIsNone(bl.scangoal_key({'market': 'Both Teams to Score', 'selection': 'Yes', 'teams': ['A', 'B']}))

    def test_exact_match_only(self):
        hist = {'games': {'a': dict(hist_game('a', 3, 1.6, 2.3), home='Sporting CP', away='Benfica')}}
        closes = bl.Closes(hist, {}, [])
        self.assertEqual(closes.exact('2026-12-05', 'Sporting CP', 'Benfica'), (('real', 'a'), None))
        self.assertEqual(closes.exact('2026-12-05', 'Sporting', 'Benfica'), (None, None))    # sem fuzzy
        self.assertEqual(closes.exact('2026-12-06', 'Sporting CP', 'Benfica'), (None, None))

    def test_alias_keeps_match_exact(self):
        hist = {'games': {'a': dict(hist_game('a', 3, 1.6, 2.3), home='Sporting CP', away='SL Benfica')}}
        closes = bl.Closes(hist, {}, [], {('scangoal', 'benfica'): 'sl benfica'})
        self.assertEqual(closes.exact('2026-12-05', 'Sporting CP', 'Benfica', 'scangoal'), (('real', 'a'), 'via_alias'))
        self.assertEqual(closes.exact('2026-12-05', 'Sporting CP', 'Benfica', 'bsd'), (None, None))   # alias é por fonte
        self.assertEqual(closes.exact('2026-12-05', 'Sporting', 'Benfica', 'scangoal'), (None, None))  # o resto continua exato

    def test_alias_proposal_needs_anchor_team_and_kickoff(self):
        import importlib.util as iu
        sp = iu.spec_from_file_location('ledger_aliases', ROOT / 'scripts/ledger_aliases.py')
        la = iu.module_from_spec(sp)
        sp.loader.exec_module(la)
        k = bl.utc('2026-12-05T15:00:00Z')
        games = {('real', '1'): ('Sporting CP', 'SL Benfica', k), ('real', '2'): ('Porto B', 'Braga', k)}
        picks = [('scangoal', 'Sporting CP', 'Benfica', k),                          # casa igual -> alias de fora
                 ('scangoal', 'Porto', 'Braga', k),                                  # marcador B diferente -> nada
                 ('scangoal', 'Sporting CP', 'Benfica Lisboa', bl.utc('2026-12-05T16:00:00Z'))]   # hora longe -> nada
        aliases, evidence, conflicts = la.propose(picks, games)
        self.assertEqual(aliases, [{'nome_fonte': 'Benfica', 'fonte': 'scangoal', 'nome_canonico': 'SL Benfica'}])
        self.assertEqual(conflicts, [])

    def test_fails_when_reconciliation_does_not_match(self):
        hist, hist_pub, live, live_pub, report = fixtures()
        bad = copy.deepcopy(hist_pub)
        bad['rules']['R1']['wins'] += 1
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(self.run_main(Path(t), hist, bad, live, live_pub, report), 1)
            rec = (Path(t) / 'out' / 'reconciliacao.csv').read_text(encoding='utf-8')
            self.assertIn('PIN_R1,vitorias', rec)
            self.assertIn('falha', rec)
        bad = copy.deepcopy(live_pub)
        bad['thinker']['follow']['indicio']['roi'] = 0.5
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(self.run_main(Path(t), hist, hist_pub, live, bad, report), 1)


if __name__ == '__main__':
    unittest.main()
