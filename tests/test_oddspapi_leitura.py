"""Leitura única da OddsPapi: não pode escrever, não deixa sair odds nem a chave e corre uma só vez. Apagar com o workflow."""
import base64
import datetime as dt
import hashlib
import json
import re
import sys
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import oddspapi_leitura as le  # noqa: E402
import pinnacle_drops as pd  # noqa: E402

WF = re.sub(r'(?m)(^|\s)# [^\n]*', r'\1', (ROOT/'.github/workflows/oddspapi-leitura-unica.yml').read_text(encoding='utf-8'))
KO = dt.datetime(2026, 12, 10, 20, 0, tzinfo=dt.timezone.utc)
CAT = {'101': {'prefix': 'ml', 'outcomes': {'101': 'home'}}, '9': {'prefix': 'tt|home|1.25', 'outcomes': {'90': 'over', '91': 'under'}}}


def r(horas, odd, activa=True):
    return {'createdAt': (KO - dt.timedelta(hours=horas)).strftime('%Y-%m-%dT%H:%M:%S.123Z'), 'price': odd, 'active': activa}


def hist(over, casa='1xbet'):
    return {'bookmakers': {casa: {'markets': {'9': {'outcomes': {'90': {'players': {'0': over}}}}}}}}


class Workflow(unittest.TestCase):
    def test_key_step_cannot_write_and_runs_once(self):
        self.assertIn('\npermissions: {}\n', WF)
        self.assertNotIn(': write', WF)
        self.assertIn('persist-credentials: false', WF)
        self.assertIn("if: github.ref == 'refs/heads/main' && github.run_attempt == 1", WF)
        self.assertEqual(re.findall(r'secrets\.\w+', WF), ['secrets.ODDSPAPI_API_KEY'])
        self.assertEqual([x.split('@')[0] for x in re.findall(r'uses: (\S+)', WF)], ['actions/checkout'])
        for proibido in ('schedule', 'pull_request', 'workflow_run', 'workflow_dispatch', 'upload-artifact', 'pip install', 'git push', 'github.token'):
            self.assertNotIn(proibido, WF)
        self.assertLess(WF.index('Código verificado'), WF.index('secrets.ODDSPAPI_API_KEY'))

    def test_pinned_hashes_match(self):
        for h, f in re.findall(r'^\s+([0-9a-f]{64})  (\S+)$', WF, re.M):
            self.assertEqual(hashlib.sha256((ROOT/'scripts'/f).read_bytes()).hexdigest(), h, f)
        self.assertEqual(hashlib.sha256((ROOT/'ops/leitura-unica/jogos.json').read_bytes()).hexdigest(), re.search(r'JOGOS: ([0-9a-f]{64})', WF)[1])


class Leitura(unittest.TestCase):
    def ficha(self, rows, p2=1.8):
        return le.ficha(hist(rows), CAT, {'kickoff': '2026-12-10T20:00:00Z', 'x1': {'tt|home|1.25|over': {'p2': p2}}}, 'tt|home|1.25|over')

    def test_open_line_with_minutes(self):
        f = self.ficha([r(30, 2.0), r(5, 1.8), r(1.5, 1.6)])
        self.assertEqual((f['a']['x1'], f['ig'], f['k']), (['tt|home|1.25|over'], [1, 1], [1, 1680, 30]))      # 2.0 também servia

    def test_suspended_line_does_not_count_even_with_a_stored_price(self):
        f = self.ficha([r(5, 1.8), r(3, 1.8, False), r(1, 1.7)])
        self.assertEqual((f['a']['x1'], f['k']), ([], [0, 0, 0]))

    def test_line_that_only_appears_later_does_not_count(self):
        self.assertEqual(self.ficha([r(1, 1.8)])['a']['x1'], [])

    def test_different_price_breaks_integrity(self):
        self.assertEqual(self.ficha([r(5, 1.9)])['ig'], [0, 1])

    def test_no_price_and_no_key_in_the_output(self):
        class C:
            def get(self, path, **k):
                if k['fixtureId'] == 'b':
                    raise pd.ApiError(404, 'X')
                return hist([r(5, 1.837)])
        jogo = {'kickoff': '2026-12-10T20:00:00Z', 'x1': {'tt|home|1.25|over': {'p2': 1.837}}}
        d = le.ler(C(), [['a', 'tt|home|1.25|over'], ['b', 'x']], {'mk_catalog': CAT, 'games': {'a': jogo, 'b': jogo}}, log=lambda *a: None)
        self.assertEqual((d['falhas'], d['jogos']), ({'404': 1}, [[0, '0', '1', 1, 1, 1, 180, 120]]))
        self.assertNotIn('1.837', json.dumps(d))
        linhas = le.anotacoes(d, 40)
        self.assertEqual(json.loads(zlib.decompress(base64.b64decode(''.join(x.split('::', 2)[2] for x in linhas)))), d)

    def test_stops_after_repeated_failures(self):
        class C:
            n = 0

            def get(self, *a, **k):
                C.n += 1
                raise pd.ApiError(401, 'X')
        le.ler(C(), [['a', 'x']] * 50, {'mk_catalog': CAT, 'games': {'a': {'kickoff': '2026-12-10T20:00:00Z'}}}, log=lambda *a: None)
        self.assertEqual(C.n, le.MAX_SEGUIDAS)


if __name__ == '__main__':
    unittest.main()
