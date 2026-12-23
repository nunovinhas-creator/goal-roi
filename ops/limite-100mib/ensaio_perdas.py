"""Prova 2: nenhum jogo ou campo se perde. Uso: ensaio_perdas.py FICHEIRO...  (NOME real a seguir a `=`, se for diferente)

Confere de duas formas: os bytes juntos são os originais; e um leitor à parte, que só abre os JSON das partes e não usa
nada de estado_partes.py, encontra os mesmos jogos, campos e valores. Depois estraga as partes e exige uma recusa.
"""
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import estado_partes as ep  # noqa: E402


def folhas(x):
    if isinstance(x, dict):
        return sum(folhas(v) for v in x.values())
    return sum(map(folhas, x)) if isinstance(x, list) else 1


def leitor_a_parte(pasta):
    topo = {p.stem: json.loads(p.read_text('utf-8')) for p in (pasta/'topo').glob('*.json')}
    jogos = {}
    for p in (pasta/'jogos').glob('*.json'):
        for k, g in json.loads(p.read_text('utf-8')).items():
            assert k not in jogos, 'jogo em dois dias: ' + k
            jogos[k] = g
    return dict(topo, games=jogos)


def recusa(f):
    try:
        f()
    except ep.Erro as e:
        return str(e)
    raise AssertionError('estrago aceite sem erro')


def main():
    print('Python', sys.version.split()[0])
    for arg in sys.argv[1:]:
        caminho, _, nome = arg.partition('=')
        nome, b = nome or Path(caminho).name, Path(caminho).read_bytes()
        with tempfile.TemporaryDirectory() as t:
            real, pasta, volta = Path(t)/nome, Path(t)/ep.raiz(nome), Path(t)/'volta'
            real.write_bytes(b)
            cli = [sys.executable, '-I', str(Path(ep.__file__))]
            subprocess.run([*cli, 'preparar', 'duplo', t], check=True)
            subprocess.run([*cli, 'ler', t, nome, str(volta)], check=True)
            assert volta.read_bytes() == b, 'bytes diferentes'
            fs = [p for p in pasta.rglob('*') if p.is_file()]
            print('%s: %.1f MiB, SHA-256 %s igual; %d partes, a maior %.2f MiB' % (
                Path(caminho).name, len(b)/2**20, ep.sha(b)[:12], len(fs), max(p.stat().st_size for p in fs)/2**20))
            if nome != ep.ARQUIVO:
                a, d = json.loads(b), leitor_a_parte(pasta)
                assert a == d
                campos = lambda s: sum(len(g) for g in s['games'].values())
                print('   leitor à parte: %d jogos, %d campos, %d valores, iguais um a um' % (len(d['games']), campos(d), folhas(d)))
                assert (len(a['games']), campos(a), folhas(a)) == (len(d['games']), campos(d), folhas(d))
            else:
                j = b''.join(p.read_bytes() for p in sorted((pasta/'fechos').glob('*.jsonl')))
                assert j == b
                print('   leitor à parte: %d fechos iguais, pela mesma ordem' % j.count(b'\n'))
            partes = {p.relative_to(pasta).as_posix(): p.read_bytes() for p in fs}
            rnd = random.Random(3)
            alvo = rnd.choice([k for k in partes if k.startswith(('jogos/', 'fechos/'))])
            n = 0
            for estrago in (lambda p: p.pop(alvo), lambda p: p.update({alvo: p[alvo][:-20]}),
                            lambda p: p.update({alvo: p[alvo].replace(b'1', b'2', 1)}), lambda p: p.pop('indice.json'),
                            lambda p: p.update({'indice.json': p['indice.json'][:-9]}),
                            lambda p: p.update({alvo: b''.join(p[alvo].splitlines(True)[:1] + p[alvo].splitlines(True)[2:])})):
                q = dict(partes)
                estrago(q)
                recusa(lambda: ep.juntar(q.__getitem__))
                n += 1
            # estrago com o SHA da parte refeito: apanhado pelo SHA do ficheiro inteiro ou pela lista de jogos
            q, ind = dict(partes), json.loads(partes['indice.json'])
            ls = q[alvo].splitlines(True)
            q[alvo] = b''.join(ls[:1] + ls[2:])
            ind['partes'][alvo]['sha256'] = ep.sha(q[alvo])
            q['indice.json'] = ep.compacto(ind)
            print('   %d estragos recusados; com o SHA da parte refeito: %s' % (n + 1, recusa(lambda: ep.juntar(q.__getitem__))))
    print('OK')


if __name__ == '__main__':
    main()
