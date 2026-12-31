"""O pedido da recolha seguinte (último passo de pinnapi-live.yml) repete-se quando o GitHub responde com erro."""
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Cadeia(unittest.TestCase):
    def corre(self, falhas):
        """Corre o passo com um `gh` que falha `falhas` vezes e um `sleep` que só regista. -> (código, pedidos, pausas)"""
        t = (ROOT/'.github/workflows/pinnapi-live.yml').read_text(encoding='utf-8')
        passo = textwrap.dedent(t.split('- name: Pedir a próxima fotografia')[1].split('run: |\n')[1])
        with tempfile.TemporaryDirectory() as d:
            for nome, corpo in (('gh', 'echo "$*" >> "$D/gh.log"; [ "$(wc -l < "$D/gh.log")" -gt %d ]' % falhas), ('sleep', 'echo "$1" >> "$D/sleep.log"')):
                f = Path(d, nome)
                f.write_text('#!/bin/bash\n%s\n' % corpo, encoding='utf-8')
                f.chmod(0o755)
            r = subprocess.run(['bash', '-e', '-c', passo], env={**os.environ, 'PATH': d + ':' + os.environ['PATH'], 'D': d, 'GITHUB_REPOSITORY': 'x/y'},
                               capture_output=True, text=True)
            pedidos, pausas = (Path(d, n).read_text(encoding='utf-8').splitlines() for n in ('gh.log', 'sleep.log'))
        self.assertEqual(set(pedidos), {'workflow run pinnapi-live.yml --ref main --repo x/y'})
        return r.returncode, len(pedidos), [int(x) for x in pausas]

    def test_um_pedido_quando_corre_bem(self):
        self.assertEqual(self.corre(0), (0, 1, [1140]))

    def test_repete_quando_o_github_falha(self):
        self.assertEqual(self.corre(2), (0, 3, [1140, 15, 30]))

    def test_desiste_com_erro_e_dentro_do_tempo_do_job(self):
        codigo, pedidos, pausas = self.corre(99)
        self.assertEqual((codigo, pedidos), (1, 6))
        self.assertLess(sum(pausas), 26 * 60)


if __name__ == '__main__':
    unittest.main()
