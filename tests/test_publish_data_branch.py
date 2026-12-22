"""D8: data branches are published without blind force pushes and without touching the working tree.
22/12/2026: nor can a publication drop games or closes that are already published."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'publish_data_branch.sh'


@unittest.skipUnless(shutil.which('git') and shutil.which('bash'), 'git and bash required')
class PublishDataBranch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.env = env
        self.git('init', '-q', '--bare', str(self.tmp / 'remote.git'), cwd=self.tmp)
        self.ws = self.tmp / 'ws'
        self.git('clone', '-q', str(self.tmp / 'remote.git'), str(self.ws), cwd=self.tmp)
        (self.ws / 'code.py').write_text('print(1)\n')
        self.git('add', 'code.py')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'code')
        self.lease = self.tmp / 'lease'
        self.lease.write_text('')

    def git(self, *args, cwd=None):
        return subprocess.run(['git', *args], cwd=cwd or self.ws, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def publish(self, lease, *files, message='m'):
        return subprocess.run(['bash', str(SCRIPT), 'dados', str(lease), message, *map(str, files)],
                              cwd=self.ws, env=self.env, capture_output=True, text=True)

    def remote_file(self, name):
        self.git('fetch', '-q', 'origin', 'dados')
        return self.git('show', 'FETCH_HEAD:' + name)

    def test_publishes_single_commit_and_keeps_working_tree(self):
        data = self.tmp / 'estado.json'
        data.write_text('{"v": 1}\n')
        first = self.publish(self.lease, data)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 1}')
        self.assertEqual(self.git('ls-tree', '--name-only', 'FETCH_HEAD'), 'estado.json')
        self.assertEqual(self.git('rev-list', '--count', 'FETCH_HEAD'), '1')
        self.assertTrue((self.ws / 'code.py').exists())
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.lease.read_text().strip(), self.git('rev-parse', 'FETCH_HEAD'))
        data.write_text('{"v": 2}\n')
        second = self.publish(self.lease, data)                 # same run, chained lease
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 2}')

    def test_refuses_to_overwrite_a_branch_that_moved(self):
        data = self.tmp / 'estado.json'
        data.write_text('{"v": 1}\n')
        self.assertEqual(self.publish(self.lease, data).returncode, 0)
        stale = self.tmp / 'stale'
        stale.write_text('')                                    # this run thought the branch did not exist
        data.write_text('{"v": "lost"}\n')
        refused = self.publish(stale, data)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 1}')

    def test_requires_files(self):
        self.assertEqual(self.publish(self.lease).returncode, 2)

    # ------------------------------------------------------------------ o que já está publicado não pode desaparecer
    def state(self, *ids, name='pinnapi_estado.json'):
        path = self.tmp / name
        path.write_text(json.dumps({'version': 1, 'games': {i: {'goals': 2} for i in ids}}, separators=(',', ':')))
        return path

    def assert_blocked(self, result, sha, reason):
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn('::error title=Publicação bloqueada::', result.stdout)
        self.assertIn(reason, result.stdout)
        self.git('fetch', '-q', 'origin', 'dados')
        self.assertEqual(self.git('rev-parse', 'FETCH_HEAD'), sha)       # o ramo fica como estava
        self.assertEqual(self.lease.read_text().strip(), sha)

    def test_state_may_grow_but_never_lose_published_games(self):
        for name in ('pinnapi_estado.json', 'pinnacle_estado.json'):
            with self.subTest(name):
                self.lease.write_text('')
                self.git('push', '-q', 'origin', '--delete', 'dados') if name.startswith('pinnacle') else None
                self.assertEqual(self.publish(self.lease, self.state('a', 'b', name=name)).returncode, 0)
                grown = self.publish(self.lease, self.state('a', 'b', 'c', name=name))
                self.assertEqual(grown.returncode, 0, grown.stderr)
                self.assertIn('2 -> 3 jogos', grown.stdout)
                sha = self.lease.read_text().strip()
                self.assert_blocked(self.publish(self.lease, self.state('a', 'c', 'd', name=name)), sha, 'perdia 1 de 3 jogos')
                self.assert_blocked(self.publish(self.lease, self.state(name=name)), sha, 'perdia 3 de 3 jogos')

    def test_unreadable_state_is_not_published(self):
        path = self.state('a')
        self.assertEqual(self.publish(self.lease, path).returncode, 0)
        sha = self.lease.read_text().strip()
        for broken in ('', '{"version": 1, "games": {"a"', '{"version": 1}', '[]'):
            with self.subTest(broken):
                path.write_text(broken)
                self.assert_blocked(self.publish(self.lease, path), sha, 'pinnapi_estado.json novo')
        path.unlink()
        self.assert_blocked(self.publish(self.lease, path), sha, 'pinnapi_estado.json')

    def test_empty_state_from_load_state_is_blocked(self):
        """O caso real: ficheiro de estado vazio -> load_state recomeça do zero sem erro."""
        import sys
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import pinnapi_live
        path = self.state('a', 'b')
        self.assertEqual(self.publish(self.lease, path).returncode, 0)
        path.write_text('')
        path.write_text(json.dumps(pinnapi_live.load_state(path), separators=(',', ':')))
        self.assert_blocked(self.publish(self.lease, path), self.lease.read_text().strip(), 'perdia 2 de 2 jogos')

    def test_closes_archive_is_append_only(self):
        state, closes = self.state('a'), self.tmp / 'closes_archive.jsonl'
        self.assertEqual(self.publish(self.lease, state).returncode, 0)
        linhas = lambda *ks: ''.join('{"archived_at":"2026-12-2%sT10:00:00Z","key":"%s"}\n' % (min(i, 2), k) for i, k in enumerate(ks))
        closes.write_text(linhas('1', '2'))
        first = self.publish(self.lease, state, closes)                   # ficheiro novo num ramo que já existe
        self.assertEqual(first.returncode, 0, first.stderr)
        closes.write_text(linhas('1', '2', '3'))
        self.assertEqual(self.publish(self.lease, state, closes).returncode, 0)
        sha = self.lease.read_text().strip()
        for broken in ('', linhas('1', '3'), linhas('1', 'X', '3', '4')):
            with self.subTest(broken):
                closes.write_text(broken)
                self.assert_blocked(self.publish(self.lease, state, closes), sha, 'só pode crescer')

    def test_unknown_published_version_blocks_guarded_files_only(self):
        """carteiras.yml só lê o SHA (ls-remote), sem descarregar o commit: os ficheiros sem regra continuam a publicar."""
        plain, guarded = self.tmp / 'carteiras.json', self.state('a')
        self.assertEqual(self.publish(self.lease, plain_file(plain, '{"v": 1}'), guarded).returncode, 0)
        sha = self.lease.read_text().strip()
        other = self.tmp / 'other'
        self.git('init', '-q', str(other), cwd=self.tmp)                  # clone sem o commit publicado
        self.ws = other
        self.git('remote', 'add', 'origin', str(self.tmp / 'remote.git'))
        blocked = self.publish(self.lease, guarded)
        self.assertEqual(blocked.returncode, 1)
        self.assertIn('não consegui ler a versão publicada', blocked.stdout)
        self.assertEqual(self.git('ls-remote', 'origin', 'refs/heads/dados').split()[0], sha)
        ok = self.publish(self.lease, plain_file(plain, '{"v": 2}'))
        self.assertEqual(ok.returncode, 0, ok.stderr)

    def test_formats_and_the_way_back(self):
        """duplo -> partes -> inteiro: o mesmo estado, sem perda, e uma perda é recusada em qualquer deles."""
        import sys
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import estado_partes as ep
        path = self.state('a', 'b')
        for formato in ('', 'partes', 'inteiro', 'partes', 'duplo'):
            with self.subTest(formato):
                self.env['ESTADO_FORMATO'] = formato                       # variável do repositório vazia = duplo
                r = self.publish(self.lease, path)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                sha = self.lease.read_text().strip()
                nomes = self.git('ls-tree', '-r', '--name-only', sha).split()
                self.assertEqual('pinnapi_estado/indice.json' in nomes, formato != 'inteiro')
                self.assertEqual(ep.e_marcador(self.git('show', sha + ':pinnapi_estado.json').encode()), formato == 'partes')
                self.assertEqual(ep.ler(ep.Ref(sha, self.ws), 'pinnapi_estado.json'), path.read_bytes())
                self.assert_blocked(self.publish(self.lease, self.state('a')), sha, 'perdia 1 de 2 jogos')
                self.state('a', 'b')
        self.env['ESTADO_FORMATO'] = 'outro'
        self.assert_blocked(self.publish(self.lease, path), sha, 'ESTADO_FORMATO desconhecido')

    def test_a_big_file_goes_to_parts_by_itself(self):
        """Sem mexer na variável: aos 80 MiB o ficheiro inteiro sai do ramo, e continua a ler-se e a voltar atrás."""
        import sys
        sys.path.insert(0, str(SCRIPT.parent))
        self.addCleanup(sys.path.remove, str(SCRIPT.parent))
        import estado_partes as ep
        path = self.state('a', 'b')
        pequeno = path.read_bytes()
        grande = pequeno[:-1] + b',"cheio":"' + b'x' * (ep.SO_PARTES - len(pequeno)) + b'"}'
        self.assertGreater(len(grande), ep.SO_PARTES)
        for conteudo, formato, marcador in ((pequeno, '', False), (grande, '', True), (grande, '', True), (grande, 'inteiro', False), (pequeno, 'duplo', False)):
            with self.subTest(formato=formato, bytes=len(conteudo)):
                self.env['ESTADO_FORMATO'] = formato
                path.write_bytes(conteudo)
                r = self.publish(self.lease, path)
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                sha = self.lease.read_text().strip()
                self.assertEqual(ep.e_marcador(self.git('show', sha + ':pinnapi_estado.json').encode()), marcador)
                self.assertEqual('vai só em partes' in r.stdout, marcador)
                self.assertEqual(ep.ler(ep.Ref(sha, self.ws), 'pinnapi_estado.json'), conteudo)
        path.write_bytes(grande.replace(b'"a":', b'"z":'))
        self.assert_blocked(self.publish(self.lease, path), sha, 'perdia 1 de 2 jogos')

    def test_a_published_file_cannot_be_left_out(self):
        self.assertEqual(self.publish(self.lease, self.state('a')).returncode, 0)
        sha = self.lease.read_text().strip()
        self.assert_blocked(self.publish(self.lease, plain_file(self.tmp / 'pinnapi.json', '{}')), sha, 'não vai nesta publicação')


def plain_file(path, text):
    path.write_text(text)
    return path


if __name__ == '__main__':
    unittest.main()
