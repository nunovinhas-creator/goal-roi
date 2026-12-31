"""O pedido da execução seguinte (último passo de pinnapi-live.yml e de cross-market-lab.yml) repete-se quando o GitHub responde com erro."""
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


# workflow -> (nome do passo, espera antes do pedido em segundos, tempo máximo do job em minutos)
CADEIAS = {'pinnapi-live.yml': ('Pedir a próxima fotografia', 1140, 30), 'cross-market-lab.yml': ('Pedir a próxima execução', 1700, 50)}


class Cadeia(unittest.TestCase):
    def corre(self, wf, falhas):
        """Corre o passo com um `gh` que falha `falhas` vezes e um `sleep` que só regista. -> (código, pedidos, pausas)"""
        t = (ROOT/'.github/workflows'/wf).read_text(encoding='utf-8')
        self.assertIn('timeout-minutes: %d\n' % CADEIAS[wf][2], t)
        passo = textwrap.dedent(t.split('- name: ' + CADEIAS[wf][0])[1].split('run: |\n')[1])
        with tempfile.TemporaryDirectory() as d:
            for nome, corpo in (('gh', 'echo "$*" >> "$D/gh.log"; [ "$(wc -l < "$D/gh.log")" -gt %d ]' % falhas), ('sleep', 'echo "$1" >> "$D/sleep.log"')):
                f = Path(d, nome)
                f.write_text('#!/bin/bash\n%s\n' % corpo, encoding='utf-8')
                f.chmod(0o755)
            r = subprocess.run(['bash', '-e', '-c', passo], env={**os.environ, 'PATH': d + ':' + os.environ['PATH'], 'D': d, 'GITHUB_REPOSITORY': 'x/y'},
                               capture_output=True, text=True)
            pedidos, pausas = (Path(d, n).read_text(encoding='utf-8').splitlines() for n in ('gh.log', 'sleep.log'))
        self.assertEqual(set(pedidos), {'workflow run %s --ref main --repo x/y' % wf})
        return r.returncode, len(pedidos), [int(x) for x in pausas]

    def test_um_pedido_quando_corre_bem(self):
        for wf, (_, espera, _) in CADEIAS.items():
            self.assertEqual(self.corre(wf, 0), (0, 1, [espera]), wf)

    def test_repete_quando_o_github_falha(self):
        for wf, (_, espera, _) in CADEIAS.items():
            self.assertEqual(self.corre(wf, 2), (0, 3, [espera, 15, 30]), wf)

    def test_desiste_com_erro_e_dentro_do_tempo_do_job(self):
        for wf, (_, _, maximo) in CADEIAS.items():
            codigo, pedidos, pausas = self.corre(wf, 99)
            self.assertEqual((codigo, pedidos), (1, 6), wf)
            self.assertLess(sum(pausas), (maximo - 4) * 60, wf)


if __name__ == '__main__':
    unittest.main()
