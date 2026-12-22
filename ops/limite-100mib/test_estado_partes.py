"""Casos difíceis e barreira do protótipo: python3 -m unittest discover -s ops/limite-100mib"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

import estado_partes as ep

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
            with self.assertRaises((ep.Erro, ValueError, IndexError, StopIteration), msg=b):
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
        for n, b in ((N, estado(jogos)), (ep.ARQUIVO, fechos)):
            for k, v in (ep.separar(n, b) if forma != 'inteiro' else {}).items():
                (d/ep.raiz(n)/k).parent.mkdir(parents=True, exist_ok=True)
                (d/ep.raiz(n)/k).write_bytes(v)
            d.mkdir(exist_ok=True)
            (d/n).write_bytes(ep.marcador(n) if forma == 'partes' else b)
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


if __name__ == '__main__':
    unittest.main()
