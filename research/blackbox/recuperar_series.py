"""Recupera as séries completas de odds da recolha própria de 22 a 28/12/2026 a partir de versões antigas do ramo pinnapi-dados.

  python3 research/blackbox/recuperar_series.py REPOSITORIO SAIDA.jsonl.gz

A produção só guarda a série dos jogos em aberto: quando o jogo acaba, ficam quatro valores. As versões anteriores do ramo ainda se
conseguem pedir ao GitHub pelo identificador, enquanto ele não as apagar. versoes_lidas.json tem as 91 usadas, uma a cada duas horas.
Só lê. Os 1 086 jogos recuperados batem certo com os valores publicados em 197 482 de 197 549 casos.
"""
import gzip
import json
import subprocess
import sys
import time
from pathlib import Path


def git(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True)


def ler(repo, sha):
    for _ in range(3):
        git(repo, 'fetch', '-q', '--filter=blob:none', '--depth', '1', 'origin', sha)
        r = git(repo, 'show', sha + ':pinnapi_estado/topo/events.json')
        if r.returncode == 0 and r.stdout:
            return json.loads(r.stdout)
        r = git(repo, 'show', sha + ':pinnapi_estado.json')
        if r.returncode == 0 and r.stdout:
            e = json.loads(r.stdout)
            if 'events' in e:
                return e['events']
        time.sleep(3)
    return None


def main(repo, saida):
    V = json.load(open(Path(__file__).with_name('versoes_lidas.json')))
    ev, falhas = {}, 0
    for i, (quando, sha) in enumerate(V):
        d = ler(repo, sha)
        if d is None:
            falhas += 1
            print('não consegui ler', quando, sha, file=sys.stderr)
            continue
        for k, e in d.items():                                    # fica a versão com mais observações de cada jogo
            n = sum(len(x) for x in (e.get('mk') or {}).values()) + sum(len(x) for x in (e.get('lines') or {}).values())
            if k not in ev or n >= ev[k]['_n']:
                ev[k] = dict(e, _n=n, _v=quando, _sha=sha)
        if i % 10 == 0:
            print(i, quando, len(ev), flush=True)
    texto = ''.join(json.dumps(ev[k], ensure_ascii=False, separators=(',', ':')) + '\n' for k in sorted(ev, key=lambda x: (ev[x]['starts'], x)))
    with open(saida, 'wb') as f:
        f.write(gzip.compress(texto.encode('utf-8'), mtime=0))    # sem nome nem data, para dar sempre o mesmo ficheiro
    print('jogos', len(ev), 'versões', len(V), 'falhas', falhas)
    if falhas:
        sys.exit('Faltam %d versões: as séries ficam incompletas e os resultados mudam.' % falhas)


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
