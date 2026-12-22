"""Prova 1: a passagem e o regresso, com os dois estados reais e os passos dos workflows tal como estão.

    ensaio_passagem.py REPO_COM_OS_RAMOS_DE_DADOS PASTA_DE_TRABALHO

Repositório local, sem rede e sem chaves (`unshare -rn`). Em cada etapa correm as duas publicações ao mesmo tempo, como no
GitHub. "antigo" é o código e os passos de hoje; "novo" troca só a leitura do ramo e o script de publicação.
"""
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import estado_partes as ep

AQUI = Path(__file__).resolve().parent
RAIZ = AQUI.parents[1]
FONTE, T = sys.argv[1], Path(sys.argv[2]).resolve()
ORIGEM = T/'origem.git'
WF = {n: (RAIZ/'.github/workflows'/f).read_text('utf-8') for n, f in (('pinnacle', 'pinnacle-drops.yml'), ('pinnapi', 'pinnapi-live.yml'))}


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k).stdout.strip()


def passo(wf, nome):
    c = WF[wf].split('- name: %s\n' % nome, 1)[1].split('\n      - ', 1)[0]
    c = re.split(r'\n {6}#', c)[0]
    if 'run: |\n' in c:
        return textwrap.dedent(c.split('run: |\n', 1)[1])
    return c.split('run: ', 1)[1]


def ramo(n):
    return sh('git', '-C', str(ORIGEM), 'rev-parse', n + '-dados')


def novo_ler(texto):
    """A única mudança no passo «Estado anterior»: `git show REF:NOME > SAIDA` passa a `estado_partes.py ler REF NOME SAIDA`."""
    s, n = re.subn(r'git show FETCH_HEAD:(\S+) > ("[^"]+")', r'python3 -I scripts/estado_partes.py ler FETCH_HEAD \1 \2', texto)
    assert n in (2, 3)
    return s


def ciclo(wf, codigo, formato):
    d, tmp = T/('c-%s-%s' % (wf, codigo)), T/('tmp-' + wf)
    shutil.rmtree(d, ignore_errors=True)
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    sh('git', 'clone', '-q', '--depth', '1', '-b', 'main', 'file://%s' % ORIGEM, str(d))
    if codigo == 'novo':
        shutil.copy(AQUI/'estado_partes.py', d/'scripts/estado_partes.py')
        shutil.copy(AQUI/'publicar.sh', d/'scripts/publish_data_branch.sh')
    nomes = {'pinnacle': ['Estado anterior', 'Liquidar', 'Extracto do histórico para o separador Backtest', 'Publicar no ramo pinnacle-dados'],
             'pinnapi': ['Estado anterior', 'Fotografia das odds', 'Extracto do histórico para o separador Backtest', 'Publicar no ramo pinnapi-dados',
                         'Enviar os avisos reservados', 'Publicar o resultado dos envios']}[wf]
    env = {'PATH': os.environ['PATH'], 'HOME': str(tmp), 'RUNNER_TEMP': str(tmp), 'ESTADO_FORMATO': formato, 'RUN_ID': 'ensaio',
           'TELEGRAM_ENABLED': 'false', 'LANG': 'C.UTF-8'}
    antes, tempos = ramo(wf), []
    for n in nomes:
        t = passo(wf, n)
        if codigo == 'novo' and n == 'Estado anterior':
            t = novo_ler(t)
        t0 = time.time()
        p = subprocess.run(['unshare', '-rn', 'bash', '-e', '-o', 'pipefail', '-c', t], cwd=d, env=env, capture_output=True, text=True)
        tempos.append(round(time.time() - t0, 1))
        if p.returncode:
            erro = [x for x in (p.stdout + p.stderr).splitlines() if 'error' in x.lower() or 'fatal' in x] or ['?']
            return 'PAROU em «%s»: %s' % (n, erro[0][:170]), ramo(wf) == antes, tempos
    return 'publicou', ramo(wf) == antes, tempos


def forma(wf):
    fs = sh('git', '-C', str(ORIGEM), 'ls-tree', '-r', '--name-only', wf + '-dados').splitlines()
    n = wf + '_estado'
    inteiro = n + '.json' in fs and int(sh('git', '-C', str(ORIGEM), 'cat-file', '-s', '%s-dados:%s.json' % (wf, n))) > 1000
    return '+'.join((['inteiro'] if inteiro else ['marcador']) + (['partes'] if n + '/indice.json' in fs else []))


def estado(wf, nome):
    os.chdir(ORIGEM)
    return ep.ler(ep.Ref(wf + '-dados'), nome)


def main():
    shutil.rmtree(T, ignore_errors=True)
    T.mkdir(parents=True)
    sh('git', 'init', '-q', '--bare', str(ORIGEM))
    sh('git', '-C', FONTE, 'push', '-q', str(ORIGEM), 'refs/remotes/origin/pinnacle-dados:refs/heads/pinnacle-dados',
       'refs/remotes/origin/pinnapi-dados:refs/heads/pinnapi-dados')
    # main do ensaio: o código de hoje, sem histórico, com dois commits para o clone ser raso
    c = ''
    for _ in range(2):
        c = sh('git', '-C', FONTE, '-c', 'user.name=x', '-c', 'user.email=x@x', 'commit-tree', 'HEAD^{tree}', '-m', 'x', *(['-p', c] if c else []))
    sh('git', '-C', FONTE, 'push', '-q', str(ORIGEM), c + ':refs/heads/main')
    inicio = {n: json.loads(estado(n, n + '_estado.json'))['games'] for n in WF}
    arquivo = estado('pinnapi', ep.ARQUIVO)
    print('Python', sh('python3', '-V'), '|', {n: len(g) for n, g in inicio.items()}, 'jogos no início', flush=True)
    etapas = [('hoje', 'antigo', '', 'publicou'), ('A: passa a escrever as duas formas', 'novo', 'duplo', 'publicou'),
              ('A: execução antiga ainda na fila', 'antigo', '', 'publicou'), ('A: a seguinte recompõe', 'novo', 'duplo', 'publicou'),
              ('B: só partes', 'novo', 'partes', 'publicou'), ('B: segunda, a ler partes', 'novo', 'partes', 'publicou'),
              ('B: execução antiga atrasada', 'antigo', '', 'PAROU'), ('B: continua', 'novo', 'partes', 'publicou'),
              ('regresso: ficheiro inteiro', 'novo', 'inteiro', 'publicou'), ('regresso: código antigo', 'antigo', '', 'publicou')]
    for titulo, codigo, formato, espera in etapas:
        with cf.ThreadPoolExecutor(2) as p:
            fs = {n: p.submit(ciclo, n, codigo, formato) for n in WF}
        for n, f in fs.items():
            r, igual, tempos = f.result()
            print('%-36s %-8s %s | ramo: %s%s | s por passo %s' % (titulo, n, r, forma(n), ' (intacto)' if igual else '', tempos), flush=True)
            assert r.startswith(espera) and igual == (espera == 'PAROU'), (titulo, n)
        if titulo.startswith('B: execução'):
            tmp = T/'recolha'
            tmp.mkdir()
            (tmp/'estado.json').write_bytes(subprocess.run(['git', '-C', str(ORIGEM), 'show', 'pinnacle-dados:pinnacle_estado.json'],
                                                          check=True, capture_output=True).stdout)
            p = subprocess.run([sys.executable, '-E', '-s', str(RAIZ/'scripts/oddspapi_recolha.py'), '--state', str(tmp/'estado.json'), '--delta',
                                str(tmp/'e.json')], env={'ODDSPAPI_API_KEY': 'chave-de-ensaio'}, capture_output=True, text=True)
            assert p.returncode and 'sem pedidos' in p.stdout, p.stdout
            print('%-36s recolha  PAROU: %s' % (titulo, p.stdout.strip()))
        for n in WF:
            falta = set(inicio[n]) - set(json.loads(estado(n, n + '_estado.json'))['games'])
            assert not falta, (titulo, n, len(falta))
        assert estado('pinnapi', ep.ARQUIVO).startswith(arquivo)
    for n in WF:
        fim, mud = json.loads(estado(n, n + '_estado.json'))['games'], {}
        for k, g in inicio[n].items():
            for c in set(g) | set(fim[k]):
                if g.get(c, '∅') != fim[k].get(c, '∅'):
                    mud[c] = mud.get(c, 0) + 1
        print('%s: %d -> %d jogos ao fim de %d etapas; campos que os programas mudaram: %s' % (n, len(inicio[n]), len(fim), len(etapas), mud or 'nenhum'))
    print('OK')


if __name__ == '__main__':
    main()
