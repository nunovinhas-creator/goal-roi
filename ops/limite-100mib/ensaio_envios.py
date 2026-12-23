"""Prova 5b: tamanho de cada publicação. Uso: ensaio_envios.py REPO_COM_AS_PUBLICACOES lista.json [RAMO [FORMATO]]

Repete publicações reais consecutivas, em cada formato, para um repositório local, e lê o que o `git push` envia.
O clone é raso (depth 1), como no actions/checkout: só assim o git deixa de reenviar o que o ramo já tem.
"""
import json
import re
import shutil
import statistics as st
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import estado_partes as ep  # noqa: E402

repo, lista = sys.argv[1], [x for x in json.load(open(sys.argv[2])) if len(sys.argv) < 4 or x[1] == sys.argv[3]]
formatos = sys.argv[4:] or ('atual', 'duplo', 'partes')
run = lambda *a, **k: subprocess.run(a, check=True, capture_output=True, text=True, **k)


def arvore(sha, destino, formato):
    o = {p.split('\t')[1]: p.split()[2] for p in run('git', '-C', repo, 'ls-tree', sha).stdout.splitlines()}
    for nome, blob in o.items():
        b = subprocess.run(['git', '-C', repo, 'cat-file', 'blob', blob], check=True, capture_output=True).stdout
        if nome in (*ep.ESTADOS, ep.ARQUIVO) and formato != 'atual':
            for k, v in ep.separar(nome, b).items():
                (destino/ep.raiz(nome)/k).parent.mkdir(parents=True, exist_ok=True)
                (destino/ep.raiz(nome)/k).write_bytes(v)
            b = b if formato == 'duplo' else ep.marcador(nome)
        (destino/nome).write_bytes(b)


for ramo in sorted({x[1] for x in lista}):
    for formato in formatos:
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            run('git', 'init', '-q', '--bare', str(t/'origem'))
            run('git', 'init', '-q', str(t/'c'))
            g = lambda *a: run('git', '-C', str(t/'c'), '-c', 'user.name=x', '-c', 'user.email=x@x', *a)
            g('remote', 'add', 'origin', 'file://' + str(t/'origem'))
            vazia = g('hash-object', '-t', 'tree', '-w', '/dev/null').stdout.strip()
            pai = g('commit-tree', vazia, '-m', '1').stdout.strip()
            g('push', '-q', 'origin', g('commit-tree', vazia, '-p', pai, '-m', '2').stdout.strip() + ':refs/heads/main')
            shutil.rmtree(t/'c'/'.git')
            run('git', 'init', '-q', str(t/'c'))
            g('remote', 'add', 'origin', 'file://' + str(t/'origem'))
            g('fetch', '-q', '--depth', '1', 'origin', 'main')
            assert g('rev-parse', '--is-shallow-repository').stdout.strip() == 'true'
            kib = []
            for _, _, sha in [x for x in lista if x[1] == ramo]:
                for p in (t/'c').iterdir():
                    if p.name != '.git':
                        shutil.rmtree(p) if p.is_dir() else p.unlink()
                arvore(sha, t/'c', formato)
                g('add', '-A', '.')
                c = g('commit-tree', g('write-tree').stdout.strip(), '-m', 'x').stdout.strip()
                e = subprocess.run(['git', '-C', str(t/'c'), 'push', '--progress', '-f', 'origin', c + ':refs/heads/d'],
                                   check=True, capture_output=True, text=True).stderr
                v, u = re.findall(r'Writing objects: 100%[^\r\n]*?([\d.]+) (bytes|KiB|MiB)[^\r\n]*done', e)[-1]
                kib.append(float(v) * {'bytes': 1/1024, 'KiB': 1, 'MiB': 1024}[u])
            print('%-15s %-7s 1.º envio %6.0f KiB; seguintes: mediana %5.0f KiB, máximo %5.0f (%d)' % (
                ramo, formato, kib[0], st.median(kib[1:]), max(kib[1:]), len(kib) - 1), flush=True)
