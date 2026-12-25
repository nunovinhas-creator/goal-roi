"""A chave OddsPapi e a escrita no repositório nunca estão no mesmo workflow, e a recolha separada dá o mesmo resultado."""
import base64
import contextlib
import copy
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import urllib.error
import urllib.parse
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import oddspapi_recolha as rec  # noqa: E402
import pinnacle_delta as pdelta  # noqa: E402
import pinnacle_drops as pd  # noqa: E402

spec = importlib.util.spec_from_file_location('t_pinnacle_drops', ROOT/'tests/test_pinnacle_drops.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

WF = ROOT/'.github/workflows'
RECOLHA = re.sub(r'(?m)(^|\s)# [^\n]*', r'\1', (WF/'oddspapi-recolha.yml').read_text(encoding='utf-8'))      # sem comentários
KEY = '0a1b2c3d-1111-4222-8333-444455556666'
NOW = dt.datetime(2026, 12, 7, 8, 0, tzinfo=dt.timezone.utc)
QUIET = {'log': lambda *a: None}


def passo(texto, nome):
    """O `run:` de um passo do workflow, tal como está no ficheiro."""
    corpo = texto.split('- name: %s\n' % nome, 1)[1].split('\n      - ', 1)[0]
    return textwrap.dedent(corpo.split('run: |\n', 1)[1])


def codigo():
    linhas = re.findall(r'^\s+([0-9a-f]{64})  (\S+)$', RECOLHA, re.M)
    return linhas, ''.join('%s  %s\n' % x for x in linhas)


class Fronteira(unittest.TestCase):
    def test_only_one_workflow_can_reach_the_key(self):
        for path in sorted(WF.glob('*.yml')):
            text = path.read_text(encoding='utf-8')
            codigo_yaml = re.sub(r'(^|\s)#[^\n]*', r'\1', text)            # os comentários podem falar da chave
            if path.name in ('oddspapi-recolha.yml', 'oddspapi-leitura-unica.yml'):      # a 2.ª é temporária: test_oddspapi_leitura.py
                continue
            self.assertNotIn('ODDSPAPI_API_KEY', codigo_yaml, path.name)
            self.assertNotRegex(codigo_yaml, r'environment:', path.name)
            self.assertNotRegex(codigo_yaml, r'secrets\s*:\s*inherit|toJSON\(\s*secrets|secrets\[', path.name)

    def test_the_workflow_with_the_key_cannot_write(self):
        self.assertIn('\npermissions: {}\n', RECOLHA)
        self.assertNotIn(': write', RECOLHA)
        self.assertIn('persist-credentials: false', RECOLHA)
        self.assertIn("    if: github.ref == 'refs/heads/main'\n", RECOLHA)
        self.assertIn('    environment: oddspapi\n', RECOLHA)
        self.assertEqual(re.findall(r'secrets\.\w+', RECOLHA), ['secrets.ODDSPAPI_API_KEY'])
        for proibido in ('pull_request', 'workflow_run', 'actions/cache', 'pip install', 'npm ', 'publish_data_branch', 'git push', 'scripts/estado_partes'):
            self.assertNotIn(proibido, RECOLHA)
        self.assertEqual([x.split('@')[0] for x in re.findall(r'uses: (\S+)', RECOLHA)], ['actions/checkout', 'actions/upload-artifact'])
        for x in re.findall(r'uses: \S+@(\S+)', RECOLHA):
            self.assertRegex(x, r'^[0-9a-f]{40}$')

    def test_the_key_and_the_repository_token_are_never_in_the_same_step(self):
        for s in RECOLHA.split('\n      - ')[1:]:
            self.assertFalse('ODDSPAPI_API_KEY' in s and 'github.token' in s)

    def test_pinned_hashes_match_the_files(self):
        linhas, _ = codigo()
        self.assertEqual([f for _, f in linhas], ['estado_partes.py', 'oddspapi_recolha.py', 'pinnacle_delta.py', 'pinnacle_drops.py'])
        for h, f in linhas:
            self.assertEqual(hashlib.sha256((ROOT/'scripts'/f).read_bytes()).hexdigest(), h,
                             '%s mudou: atualizar o hash em oddspapi-recolha.yml nesta PR' % f)

    def test_nothing_else_of_the_project_runs_beside_the_key(self):
        """Carrega e corre a recolha inteira só com os ficheiros fixados; qualquer outro módulo do projeto falhava."""
        linhas, _ = codigo()
        with tempfile.TemporaryDirectory() as d:
            for _, f in linhas:
                shutil.copy(ROOT/'scripts'/f, d)
            prog = ('import sys, datetime as dt; import oddspapi_recolha as r, pinnacle_drops as pd\n'
                    's = pd.load_state("/nao"); s["usage"] = {"month": "2026-12", "used": 240}\n'
                    'class C:\n'
                    '    def get(self, *a, **k): return {}\n'
                    'r.recolher(s, C(), dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc), log=lambda *a: None)\n'
                    'r.recolher(s, C(), dt.datetime(2026, 12, 7, tzinfo=dt.timezone.utc), scores=3, log=lambda *a: None)\n'
                    'print(sorted(m for m, v in sys.modules.items() if (getattr(v, "__file__", None) or "").startswith(sys.argv[1])))')
            out = subprocess.run([sys.executable, '-E', '-s', '-c', prog, d], cwd=d, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(out.stdout.strip(), "['oddspapi_recolha', 'pinnacle_delta', 'pinnacle_drops']")


class Ataques(unittest.TestCase):
    """Alguém com `contents: write` (mas sem poder mudar workflows) altera o main antes da recolha."""

    def setUp(self):
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (self.tmp/'repo').mkdir()
        shutil.copytree(ROOT/'scripts', self.tmp/'repo/scripts', ignore=shutil.ignore_patterns('__pycache__'))
        (self.tmp/'runner').mkdir()

    def verificar(self):
        env = {'PATH': os.environ['PATH'], 'RUNNER_TEMP': str(self.tmp/'runner'), 'CODIGO': codigo()[1]}
        return subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', passo(RECOLHA, 'Código verificado')], cwd=self.tmp/'repo', env=env, capture_output=True, text=True)

    def test_clean_repository_passes(self):
        self.assertEqual(self.verificar().returncode, 0)
        self.assertEqual(sorted(p.name for p in (self.tmp/'runner/codigo').iterdir()), ['estado_partes.py', 'oddspapi_recolha.py', 'pinnacle_delta.py', 'pinnacle_drops.py'])

    def test_altered_or_missing_script_stops_before_the_key(self):
        for f in ('estado_partes.py', 'oddspapi_recolha.py', 'pinnacle_delta.py', 'pinnacle_drops.py'):
            with self.subTest(f):
                alvo = self.tmp/'repo/scripts'/f
                bom = alvo.read_bytes()
                alvo.write_bytes(bom + b'\nprint(__import__("os").environ)\n')
                self.assertNotEqual(self.verificar().returncode, 0)
                shutil.rmtree(self.tmp/'runner/codigo')
                alvo.unlink()
                self.assertNotEqual(self.verificar().returncode, 0)
                shutil.rmtree(self.tmp/'runner/codigo')
                alvo.write_bytes(bom)
        self.assertLess(RECOLHA.index('Código verificado'), RECOLHA.index('secrets.ODDSPAPI_API_KEY'))

    def test_planted_module_with_a_library_name_is_not_used(self):
        """Um scripts/json.py seria importado em vez do json do Python se a recolha corresse na pasta scripts."""
        (self.tmp/'repo/scripts/json.py').write_text('raise SystemExit("modulo plantado")\n')
        solto = subprocess.run([sys.executable, 'scripts/oddspapi_recolha.py', '--help'], cwd=self.tmp/'repo', capture_output=True, text=True)
        self.assertIn('modulo plantado', solto.stderr)                      # o ataque funciona sem a pasta limpa
        self.assertEqual(self.verificar().returncode, 0)
        limpo = subprocess.run([sys.executable, '-E', '-s', 'oddspapi_recolha.py', '--help'], cwd=self.tmp/'runner/codigo', capture_output=True, text=True)
        self.assertEqual(limpo.returncode, 0, limpo.stderr)


class Chave(unittest.TestCase):
    def test_every_form_of_the_key_is_found(self):
        b = KEY.encode()
        for texto in (KEY, KEY.upper(), KEY.replace('-', ''), KEY[::-1], b.hex(), base64.b64encode(b).decode(),
                      base64.b64encode(b'x' + b + b'yz').decode(), base64.b64encode(b'xy' + b).decode(), 'https://a/?apiKey=' + KEY):
            self.assertTrue(rec.tem_chave('{"a": "%s"}' % texto, KEY), texto)
        self.assertFalse(rec.tem_chave('{"fixtureId": "id1000035877498010", "o": 1.85}', KEY))

    def test_key_echoed_by_the_api_is_hidden(self):
        def api(req, timeout=None):
            corpo = json.dumps({'error': {'code': 'BAD', 'message': 'invalid apiKey ' + KEY}}).encode()
            raise urllib.error.HTTPError(req.full_url, 400, 'x', {}, io.BytesIO(corpo))
        with self.assertRaises(pd.ApiError) as e:
            pd.Client(KEY, {}, opener=api, sleep=lambda s: None).get('historical-odds', fixtureId='a')
        self.assertNotIn(KEY, e.exception.message)

    def correr(self, estado, efeito, key=KEY):
        with tempfile.TemporaryDirectory() as d:
            s, e = Path(d)/'s.json', Path(d)/'e.json'
            s.write_text(estado if isinstance(estado, str) else json.dumps(estado))
            out = io.StringIO()
            with mock.patch.dict(os.environ, {'ODDSPAPI_API_KEY': key}), mock.patch.object(rec, 'recolher', efeito), contextlib.redirect_stdout(out):
                rc = rec.main(['--state', str(s), '--delta', str(e)])
            return rc, e.read_text() if e.exists() else None, out.getvalue()

    def test_delivery_with_the_key_is_never_written(self):
        def fuga(estado, *a, **k):
            estado['games']['g1']['nota'] = base64.b64encode(KEY.encode()).decode()
        rc, entrega, log = self.correr({'version': 1, 'games': {'g1': {}}}, fuga)
        self.assertEqual((rc, entrega), (1, None))
        self.assertNotIn(KEY, log)

    def test_unreadable_state_makes_no_requests(self):
        def nunca(*a, **k):
            raise AssertionError('não podia pedir nada')
        for mau in ('', '{', '[]', '{"version": 1, "games": {}}'):
            self.assertEqual(self.correr(mau, nunca)[:2], (1, None))
        self.assertEqual(self.correr({'version': 1, 'games': {'g1': {}}}, nunca, key='')[:2], (1, None))


class ContaNaoLida(unittest.TestCase):
    """Sem a conta não se sabe se a chave vale: se nada foi recolhido, a execução tem de ficar vermelha."""

    def correr(self, recusados=(), *args, usados=0, conta=None):
        api = base.FakeApi(count=usados)

        def opener(req, timeout=None):
            caminho = urllib.parse.urlparse(req.full_url).path.rsplit('/', 1)[-1]
            if caminho in recusados:
                raise urllib.error.HTTPError(req.full_url, 401, 'x', {}, io.BytesIO(json.dumps(
                    {'error': {'code': 'UNAUTHORIZED', 'message': 'chave recusada ' + KEY}}).encode()))
            if caminho == 'account' and conta is not None:
                return io.BytesIO(json.dumps(conta).encode())
            return api(urllib.request.Request(req.full_url.replace(KEY, 'k')), timeout)

        # jogo já publicado que a recolha recalcula (score_wanted) sem pedir nada: não conta como recolhido
        velho = {'fixtureId': 'v', 'status': 'ok', 'goals': None, 'kickoff': '2026-12-01T10:00:00Z', 'rules': {'R1': {'line': 2.5, 'odds': 2}},
                 'score_wanted': '--scores' in args, 'lines': [{'d6': None}], 'mk': {}, 'x1_tried': True}
        estado = dict(pd.load_state('/nonexistent'), games={'v': velho}, account={'request_limit': 250, 'request_count': 1},
                      usage={'month': '2026-12', 'used': usados})
        cliente, out = pd.Client, io.StringIO()
        relogio = mock.Mock(wraps=dt, datetime=mock.Mock(wraps=dt.datetime, now=lambda tz: NOW))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(out), mock.patch.object(rec, 'dt', relogio), \
                mock.patch.object(pd, 'Client', lambda key, st: cliente(key, st, opener=opener, sleep=lambda x: None)), \
                mock.patch.dict(os.environ, {'ODDSPAPI_API_KEY': KEY, 'PINNACLE_BACKFILL_FROM': '2026-12-06'}):
            s, e = Path(d)/'s.json', Path(d)/'e.json'
            s.write_text(json.dumps(estado))
            rc = rec.main(['--state', str(s), '--delta', str(e), *args])
            entrega = json.loads(e.read_text()) if e.exists() else None
        self.assertNotIn(KEY, out.getvalue())
        return rc, entrega, out.getvalue()

    def test_refused_key_ends_red_without_a_delivery(self):
        tudo = ('account', 'markets', 'fixtures', 'historical-odds', 'scores')
        for nome, caso in {'chave recusada': dict(recusados=tudo), 'quota gasta e conta recusada': dict(recusados=('account',), usados=240),
                           'conta sem subscrição activa': dict(conta={'subscriptions': []}, usados=240),
                           'só o histórico recusado': dict(recusados=('account', 'historical-odds'))}.items():
            with self.subTest(nome):
                rc, entrega, log = self.correr(**caso)
                self.assertEqual((rc, entrega), (1, None), log)
                self.assertIn('::error::a conta da OddsPapi não foi lida e nada foi recolhido', log)
        self.assertEqual(self.correr(tudo, '--scores', '1')[:2], (1, None))

    def test_collected_days_are_delivered_with_a_warning(self):
        rc, entrega, log = self.correr(('account',))
        self.assertEqual((rc, entrega['days_done'], sorted(entrega['jogos'])), (0, ['2026-12-06'], ['idA', 'idB', 'v']), log)
        self.assertIn('::warning::a conta da OddsPapi não foi lida; seguem na mesma 1 dias', log)
        self.assertIsNone(entrega['topo']['set']['account']['request_limit'])

    def test_account_read_stays_green_even_with_nothing_to_collect(self):
        for args in ((), ('--scores', '1')):                     # quota do mês gasta: caso normal no fim do mês
            rc, entrega, log = self.correr((), *args, usados=240)
            self.assertEqual((rc, entrega['days_done']), (0, []), log)
            self.assertNotIn('::', log)
        rc, entrega, log = self.correr((), '--scores', '1')
        self.assertEqual((rc, entrega['jogos']['v']['set']['goals']), (0, 4), log)
        self.assertNotIn('::', log)


class Entrega(unittest.TestCase):
    def test_delivery_rebuilds_the_state_and_repeating_it_changes_nothing(self):
        antes = {'version': 1, 'games': {'a': {'x': 1, 'y': 2}, 'b': {'x': 1}}, 'days_done': ['1'], 'errors': [], 'usage': {'month': '2026-12', 'used': 3}, 'velho': 1}
        depois = copy.deepcopy(antes)
        depois['games']['a'] = {'x': 5}
        depois['games']['c'] = {'x': 9}
        depois.update(days_done=['1', '2'], usage={'month': '2026-12', 'used': 7}, novo=2)
        del depois['velho']
        d = json.loads(json.dumps(pdelta.diferencas(antes, depois)))
        self.assertEqual(sorted(d['jogos']), ['a', 'c'])
        s = copy.deepcopy(antes)
        self.assertTrue(pdelta.aplicar(s, d, 10))
        self.assertEqual({k: v for k, v in s.items() if k != 'recolhas'}, depois)
        igual = copy.deepcopy(s)
        self.assertFalse(pdelta.aplicar(s, d, 10))
        self.assertEqual(s, igual)

    def test_results_settled_meanwhile_survive(self):
        antes = {'games': {'a': {'goals': None, 'mk': {}}, 'b': {'goals': None}}}
        depois = {'games': {'a': {'goals': 2, 'ft': [1, 1], 'ft_source': 'oddspapi', 'mk': {'k': 1}}, 'b': {'goals': None}}}
        d = pdelta.diferencas(antes, depois)
        publicado = {'games': {'a': {'goals': 3, 'ft': [2, 1], 'ft_source': 'bsd', 'mk': {}}, 'b': {'goals': 1, 'ft': [1, 0]}}, 'bsd_last': 'x'}
        pdelta.aplicar(publicado, d, 1)
        self.assertEqual(publicado['games']['a'], {'goals': 3, 'ft': [2, 1], 'ft_source': 'bsd', 'mk': {'k': 1}})
        self.assertEqual(publicado['games']['b'], {'goals': 1, 'ft': [1, 0]})
        self.assertEqual(publicado['bsd_last'], 'x')

    def test_quota_counter_never_goes_back(self):
        self.assertEqual(pdelta._uso({'month': '2026-12', 'used': 9}, {'month': '2026-12', 'used': 7})['used'], 9)
        self.assertEqual(pdelta._uso({'month': '2026-12', 'used': 240}, {'month': '2027-01', 'used': 3}), {'month': '2027-01', 'used': 3})
        self.assertEqual(pdelta._uso({'month': '2027-01', 'used': 3}, {'month': '2026-12', 'used': 240}), {'month': '2027-01', 'used': 3})

    def test_a_collection_cannot_lose_games(self):
        with self.assertRaises(ValueError):
            pdelta.diferencas({'games': {'a': {}}}, {'games': {}})

    def test_pending_deliveries(self):
        def r(i, h, **k):
            return dict({'id': i, 'created_at': pd.iso(NOW - dt.timedelta(hours=h)), 'conclusion': 'success', 'head_branch': 'main'}, **k)
        runs = [r(5, 1), r(4, 13), r(3, 25), r(2, 2, conclusion='failure'), r(6, 2, head_branch='outro'), r(1, 200), {'id': 'x'}, None]
        runs = [x for x in runs if x is not None]
        self.assertEqual(pdelta.pendentes(runs, {'recolhas': ['4']}, NOW, 160), ['3', '5'])
        self.assertEqual(pdelta.pendentes(runs, {'recolhas': ['4', '5']}, NOW, 24), [])
        self.assertEqual(pdelta.pendentes(None, {}, NOW, 24), [])

    def test_the_workflow_step_applies_the_delivery(self):
        """O passo tal como está no workflow, com um `gh` simulado. O argparse do Python 3.12.3 (o do runner) recusa ID=FICHEIRO
        depois de --state; o 3.13 aceita. Por isso se corre o comando do ficheiro e não uma cópia dele."""
        tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        antes = {'games': {'a': {'x': 1}}, 'days_done': [], 'errors': [], 'usage': {'month': '2026-12', 'used': 3}}
        depois = copy.deepcopy(antes)
        depois['games']['b'] = {'x': 2}
        estado = tmp/'pinnacle/pinnacle_estado.json'
        estado.parent.mkdir()
        estado.write_text(json.dumps(antes), encoding='utf-8')
        (tmp/'entrega.json').write_text(json.dumps(pdelta.diferencas(antes, depois)), encoding='utf-8')
        runs = [{'id': 77, 'created_at': pd.iso(dt.datetime.now(dt.timezone.utc)), 'conclusion': 'success', 'head_branch': 'main'}]
        (tmp/'lista.json').write_text(json.dumps({'workflow_runs': runs}), encoding='utf-8')
        (tmp/'bin').mkdir()
        gh = tmp/'bin/gh'
        gh.write_text('#!/bin/sh\nif [ "$1" = api ]; then cat "$RUNNER_TEMP/lista.json"; exit; fi\n'
                      'mkdir -p "$RUNNER_TEMP/entrega-$3" && cp "$RUNNER_TEMP/entrega.json" "$RUNNER_TEMP/entrega-$3/"\n', encoding='utf-8')
        gh.chmod(0o755)
        (tmp/'bin/python3').symlink_to(sys.executable)
        (tmp/'env').touch()
        env = {'PATH': '%s:%s' % (tmp/'bin', os.environ['PATH']), 'RUNNER_TEMP': str(tmp), 'GITHUB_ENV': str(tmp/'env'), 'GITHUB_REPOSITORY': 'x/y'}
        texto = (WF/'pinnacle-drops.yml').read_text(encoding='utf-8')
        r = subprocess.run(['bash', '-e', '-o', 'pipefail', '-c', passo(texto, 'Juntar as recolhas OddsPapi por publicar')], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual((r.returncode, (tmp/'env').read_text()), (0, ''), r.stderr)
        final = json.loads(estado.read_text(encoding='utf-8'))
        self.assertEqual((sorted(final['games']), final['recolhas']), (['a', 'b'], ['77']))


class Equivalencia(unittest.TestCase):
    """O mesmo dia de jogos pelo caminho antigo (tudo junto) e pelo novo (recolher, entregar, liquidar)."""
    KW = dict(limit=250, reserve=10, backfill_from=dt.date(2026, 12, 6), max_days=2, max_fixtures=50, deadline=float('inf'))

    def estado(self):
        s = pd.load_state('/nonexistent')
        s['games']['velho'] = {'fixtureId': 'velho', 'status': 'sem_odds'}
        return s

    def test_same_games_same_requests(self):
        bsd = [base.FakeApi(), base.FakeApi()]
        fonte = lambda: mock.Mock(finished=lambda day: [])
        junto = self.estado()
        pd.run(junto, pd.Client('k', junto, opener=bsd[0], sleep=lambda s: None), NOW, bsd=fonte(), **self.KW, **QUIET)
        antes, sep = self.estado(), self.estado()
        pd.run(sep, pd.Client('k', sep, opener=bsd[1], sleep=lambda s: None), NOW, settle=False, **self.KW, **QUIET)
        publicado = self.estado()
        pdelta.aplicar(publicado, json.loads(json.dumps(pdelta.diferencas(antes, sep))), 1)
        pd.settle_only(publicado, NOW, bsd=fonte(), **QUIET)
        self.assertEqual(bsd[0].calls, bsd[1].calls)
        self.assertNotIn('scores', bsd[1].calls)                 # sem 24 h de tentativas grátis não gasta quota
        publicado.pop('recolhas')
        norm = lambda s: json.loads(json.dumps({k: v for k, v in s.items() if not k.startswith(('bsd', 'espn'))}))
        self.assertEqual(norm(publicado), norm(junto))

    def test_scores_mode_leaves_the_settlement_stamp_to_the_publisher(self):
        s = self.estado()
        s['games']['a'] = {'fixtureId': 'a', 'status': 'ok', 'goals': None, 'score_wanted': True, 'rules': {'R1': {}}, 'kickoff': pd.iso(NOW)}
        api = base.FakeApi()
        rec.recolher(s, pd.Client('k', s, opener=api, sleep=lambda x: None), NOW, scores=1, log=lambda *a: None)
        self.assertEqual((s['games']['a']['goals'], 'settled_at' in s['games']['a']), (4, False))
        pd.settle_only(s, NOW, **QUIET)
        self.assertIn('settled_at', s['games']['a'])


if __name__ == '__main__':
    unittest.main()
