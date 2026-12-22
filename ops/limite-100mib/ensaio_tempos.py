"""Prova 5a: tempo e memória. Uso: ensaio_tempos.py ESTADO=NOME MULTIPLO [passo]

Aumenta o ficheiro real MULTIPLO vezes, com jogos copiados para dias seguintes, e mede cada passo num processo à parte.
"""
import datetime as dt
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import estado_partes as ep  # noqa: E402


def aumentar(b, nome, x):
    """Repete os jogos (ou os fechos) x vezes, cada cópia num período seguinte. x pode ter decimais."""
    out, n = [], int(x) + (x % 1 > 0)
    if nome == ep.ARQUIVO:
        ls = b.split(b'\n')[:-1]
        dias = sorted({ln[16:26].decode() for ln in ls})
    else:
        s = json.loads(b)
        gs = [(k, json.dumps(g, ensure_ascii=False, separators=(',', ':'))) for k, g in s['games'].items()]
        dias = sorted({g['kickoff'][:10] for g in s['games'].values()})
    passo = (dt.date.fromisoformat(dias[-1]) - dt.date.fromisoformat(dias[0])).days + 1
    for i in range(n):
        m = {d: (dt.date.fromisoformat(d) + dt.timedelta(days=passo*i)).isoformat() for d in dias}
        quota = min(1.0, x - i)
        if nome == ep.ARQUIVO:
            out += [ln[:16] + m[ln[16:26].decode()].encode() + ln[26:].replace(b'"key":"', b'"key":"%d-' % i, 1) for ln in ls[:int(len(ls)*quota)]]
        else:
            out += ['"%s%s":%s' % ('%d-' % i if i else '', k, re.sub(r'"kickoff":"(.{10})', lambda z: '"kickoff":"' + m[z[1]], g, count=1))
                    for k, g in gs[:int(len(gs)*quota)]]
    if nome == ep.ARQUIVO:
        return b'\n'.join(out) + b'\n'
    return ('{' + ','.join('"games":{' + ','.join(out) + '}' if k == 'games' else ep.compacto(k).decode() + ':' + ep.compacto(v).decode()
                           for k, v in s.items()) + '}').encode()


def medir(rotulo, *cmd):
    t = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    saida = p.stdout.read().decode()
    _, st, ru = __import__('os').wait4(p.pid, 0)
    assert st == 0, saida[-2000:]
    return '%s %.1f s/%.1f GiB' % (rotulo, time.time() - t, ru.ru_maxrss/2**20)


def main():
    (caminho, nome), x = sys.argv[1].split('='), float(sys.argv[2])
    with tempfile.TemporaryDirectory() as t:
        f = Path(t)/nome
        f.write_bytes(aumentar(Path(caminho).read_bytes(), nome, x) if x != 1 else Path(caminho).read_bytes())
        py = [sys.executable, '-I', str(Path(ep.__file__))]
        r = ['%s ×%g = %.0f MiB:' % (nome, x, f.stat().st_size/2**20)]
        ler = ("import json,sys;json.loads(open(sys.argv[1],encoding='utf-8').read())" if nome != ep.ARQUIVO else
               "import json,sys;{json.loads(x)['key'] for x in open(sys.argv[1],encoding='utf-8').read().splitlines()}")
        r.append(medir('abrir como hoje', sys.executable, '-c', ler, str(f)))
        r.append(medir('separar', *py, 'preparar', 'duplo', t))
        r.append(medir('ler', *py, 'ler', t, nome, str(Path(t)/'volta')))
        fs = [p for p in (Path(t)/ep.raiz(nome)).rglob('*') if p.is_file()]
        r.append('maior parte %.1f MiB em %d' % (max(p.stat().st_size for p in fs)/2**20, len(fs)))
        r.append('zlib %.0f MiB' % (len(__import__('zlib').compress(f.read_bytes(), 1))/2**20))
        print(' | '.join(r), flush=True)


if __name__ == '__main__':
    main()
