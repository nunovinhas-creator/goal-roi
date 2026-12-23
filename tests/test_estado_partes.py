"""scripts/estado_partes.py: separar e juntar dão os mesmos bytes, e a barreira recusa perdas em qualquer formato."""
import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import build_ledger as bl  # noqa: E402
import estado_partes as ep  # noqa: E402

N = 'pinnapi_estado.json'


def estado(jogos, **topo):
    return ep.compacto({'version': 1, **topo, 'games': jogos, 'runs': 3})


def fecho(dia, k):
    return ('{"archived_at":"%sT10:00:00Z","key":"%s"}\n' % (dia, k)).encode()


class IdaEVolta(unittest.TestCase):
    def test_estados_dificeis(self):
        g = {'kickoff': '2026-12-22T10:00:00Z', 'home': 'A\u2028"x"\\ \x85 {,}', 'n': [1, {'a': None}], 'x': 1.40160}
        for jogos in ({}, {'1': g}, {'b"\\': g, 'a': dict(g, kickoff=None), 'c': dict(g, kickoff='2026-12-20T1'), 'd': g}):
            b = estado(jogos, topo_novo={'games': {'falso': 1}})
            p = ep.separar(N, b)
            self.assertEqual(ep.juntar(p.__getitem__), b)
        self.assertEqual(sorted(k for k in p if k.startswith('jogos/')), ['jogos/2026-12-20.json', 'jogos/2026-12-22.json', 'jogos/sem-data.json'])

    def test_recusa_o_que_nao_sabe_guardar(self):
        for b in (b'', b'[]', b'{}', b'{"a":1}', b'{"games": {}}', b'{"games":{}} ', b'{"games":{"1":{},"1":{}}}', b'{"games":{},"../x":1}'):
            with self.assertRaises(ep.Erro, msg=b):
                ep.separar(N, b)

    def test_arquivo_com_relogio_atrasado_mantem_a_ordem(self):
        b = fecho('2026-12-20', 'a') + fecho('2026-12-22', 'b') + fecho('2026-12-21', 'c')
        self.assertEqual(ep.juntar(ep.separar(ep.ARQUIVO, b).__getitem__), b)
        self.assertEqual(ep.juntar(ep.separar(ep.ARQUIVO, b'').__getitem__), b'')
        with self.assertRaises(ep.Erro):
            ep.separar(ep.ARQUIVO, b[:-1])


class Barreira(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.t.name)
        subprocess.run(['git', 'init', '-q', '.'], check=True)
        self.g = {'1': {'kickoff': '2026-12-20T'}, '2': {'kickoff': '2026-12-21T'}}
        self.f = fecho('2026-12-20', 'a') + fecho('2026-12-21', 'b')

    def pasta(self, nome, jogos, fechos, forma):
        d = Path(nome)
        d.mkdir()
        for n, b in ((N, estado(jogos)), (ep.ARQUIVO, fechos)):
            (d/n).write_bytes(b)
        ep.preparar(forma, d)
        return d

    def commit(self, d):
        run = lambda *a: subprocess.run(['git', '-c', 'user.name=x', '-c', 'user.email=x@x', *a], check=True, capture_output=True, text=True).stdout.strip()
        run('--work-tree=' + str(d), 'add', '-A', '.')
        return run('commit-tree', run('write-tree'), '-m', 'x')

    def test_todas_as_passagens(self):
        formas = ('inteiro', 'duplo', 'partes')
        for a in formas:
            c = self.commit(self.pasta('v-' + a, self.g, self.f, a))
            for b in formas:
                x = a + b
                ep.verificar(c, self.pasta('ok' + x, dict(self.g, **{'3': {'kickoff': None}}), self.f + fecho('2026-12-21', 'c') + fecho('2026-12-22', 'd'), b))
                for nome, jogos, fechos, erro in (('jogo', {'1': self.g['1']}, self.f, 'perdia 1 de 2'), ('fecho', self.g, fecho('2026-12-20', 'a'), 'só pode crescer'),
                                                  ('troca', self.g, self.f.replace(b'"a"', b'"z"'), 'só pode crescer')):
                    with self.assertRaisesRegex(ep.Erro, erro, msg=x + nome):
                        ep.verificar(c, self.pasta(nome + x, jogos, fechos, b))

    def test_outros_estragos(self):
        c = self.commit(self.pasta('v', self.g, self.f, 'duplo'))
        d = self.pasta('a', self.g, self.f, 'duplo')
        (d/N).write_bytes(estado(dict(self.g, x={})))
        with self.assertRaisesRegex(ep.Erro, 'não são iguais'):
            ep.verificar(c, d)
        d = self.pasta('b', self.g, self.f, 'partes')
        (d/'pinnapi_estado/jogos/2020-01-01.json').write_text('{\n}\n')
        with self.assertRaisesRegex(ep.Erro, 'a mais ou a menos'):
            ep.verificar(c, d)
        d = self.pasta('c', self.g, self.f, 'inteiro')
        (d/ep.ARQUIVO).unlink()
        with self.assertRaisesRegex(ep.Erro, 'não vai nesta publicação'):
            ep.verificar(c, d)
        d = self.pasta('d', self.g, self.f, 'inteiro')
        (d/N).write_bytes(ep.marcador(N))
        with self.assertRaisesRegex(ep.Erro, 'marcador'):
            ep.verificar(c, d)
        with open(d/'grande.json', 'wb') as f:
            f.truncate(96 * 2**20)
        with self.assertRaisesRegex(ep.Erro, 'GitHub recusa'):
            ep.verificar(c, d)

    def test_arquivo_vazio_pode_comecar_a_crescer(self):
        for forma in ep.FORMAS:
            c = self.commit(self.pasta('vazio-' + forma, self.g, b'', forma))
            ep.verificar(c, self.pasta('cheio-' + forma, self.g, self.f, forma))

    def test_ramo_novo_tambem_e_conferido(self):
        ep.verificar('', self.pasta('n', self.g, self.f, 'duplo'))
        d = self.pasta('m', self.g, self.f, 'inteiro')
        (d/N).write_bytes(b'{"version":1}')
        with self.assertRaisesRegex(ep.Erro, 'sem jogos'):
            ep.verificar('', d)

    def test_ledger_le_as_duas_formas_e_nao_esconde_partes_estragadas(self):
        self.addCleanup(setattr, bl, 'ROOT', bl.ROOT)
        bl.ROOT = Path(self.t.name)
        for forma in ep.FORMAS:
            c = self.commit(self.pasta('l-' + forma, self.g, self.f, forma))
            self.assertEqual(bl.read_source(None, c + ':' + N)[0], estado(self.g), forma)
            self.assertEqual(bl.read_source(None, c + ':' + ep.ARQUIVO)[0], self.f, forma)
        d = self.pasta('estragado', self.g, self.f, 'partes')
        (d/'closes_archive/fechos/2026-12-20.jsonl').write_bytes(b'x\n')
        with self.assertRaises(ep.Erro):
            bl.read_source(None, self.commit(d) + ':' + ep.ARQUIVO)
        (d/ep.ARQUIVO).unlink()
        (d/'closes_archive/indice.json').unlink()
        with self.assertRaises(SystemExit):                          # não existe: o ledger aceita a falta do arquivo
            bl.read_source(None, self.commit(d) + ':' + ep.ARQUIVO)

    def test_ler_so_escreve_o_ficheiro_depois_de_o_conferir(self):
        d = self.pasta('p', self.g, self.f, 'partes')
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ep.main(['ler', str(d), N, 'saida']), 0)
            self.assertEqual(Path('saida').read_bytes(), estado(self.g))
            Path('saida').unlink()
            next((d/'pinnapi_estado/jogos').iterdir()).write_text('{\n}\n')
            self.assertEqual(ep.main(['ler', str(d), N, 'saida']), 1)
        self.assertFalse(Path('saida').exists())


class Workflows(unittest.TestCase):
    """Quem lê o ramo aceita as duas formas; quem publica deixa a variável do repositório escolher."""

    def test_ninguem_le_o_ficheiro_inteiro_directamente(self):
        for p in sorted((ROOT/'.github/workflows').glob('*.yml')):
            self.assertNotRegex(p.read_text('utf-8'), r'git (show|cat-file)[^\n]*(_estado\.json|closes_archive)', p.name)

    def test_leituras_e_formato(self):
        for nome, leituras, publicacoes in (('pinnacle-drops', 2, 1), ('pinnapi-live', 3, 2), ('oddspapi-recolha', 1, 0)):
            t = (ROOT/'.github/workflows'/(nome + '.yml')).read_text('utf-8')
            self.assertEqual(len(re.findall(r'estado_partes\.py"? ler FETCH_HEAD ', t)), leituras, nome)
            self.assertEqual(t.count('ESTADO_FORMATO: ${{ vars.ESTADO_FORMATO }}'), publicacoes, nome)
            self.assertEqual(len(re.findall(r'scripts/publish_data_branch\.sh ', t)), publicacoes, nome)
        t = (ROOT/'.github/workflows/pinnapi-live.yml').read_text('utf-8')       # o próprio estado é obrigatório
        self.assertRegex(t, r'ler FETCH_HEAD pinnapi_estado\.json "[^"]+"\n')


if __name__ == '__main__':
    unittest.main()
