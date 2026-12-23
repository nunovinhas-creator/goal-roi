"""Prova 1: a passagem e o regresso, com os dois estados reais e os passos dos workflows tal como estão.

    ensaio_passagem.py REPO_COM_OS_RAMOS_DE_DADOS PASTA_DE_TRABALHO COMMIT_ANTIGO

Repositório local, sem rede e sem chaves (`unshare -rn`). Em cada etapa correm as duas publicações ao mesmo tempo, como no
GitHub. "antigo" é o código e os workflows de COMMIT_ANTIGO (antes das partes); "novo" é o HEAD, tal como está no commit.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import estado_partes as ep  # noqa: E402

FONTE, T = sys.argv[1], Path(sys.argv[2]).resolve()
ORIGEM = T/'origem.git'
COMMITS = {'novo': 'HEAD', 'antigo': sys.argv[3]}
FICHEIROS = {'pinnacle': 'pinnacle-drops.yml', 'pinnapi': 'pinnapi-live.yml'}


def sh(*a, **k):
    return subprocess.run(a, check=True, capture_output=True, text=True, **k).stdout.strip()


def passo(d, wf, nome):
    """O `run:` do passo, lido do workflow que está no próprio clone."""
    c = (d/'.github/workflows'/FICHEIROS.get(wf, wf)).read_text('utf-8').split('- name: %s\n' % nome, 1)[1].split('\n      - ', 1)[0]
    c = re.split(r'\n {6}#', c)[0]
    if 'run: |\n' in c:
        return textwrap.dedent(c.split('run: |\n', 1)[1])
    return c.split('run: ', 1)[1]


def ramo(n):
    return sh('git', '-C', str(ORIGEM), 'rev-parse', n + '-dados')


def clonar(d, codigo):
    shutil.rmtree(d, ignore_errors=True)
    sh('git', 'clone', '-q', '--depth', '1', '-b', codigo, 'file://%s' % ORIGEM, str(d))


def recolha(codigo):
    """Os passos do oddspapi-recolha.yml até à chave, e a recolha com uma chave falsa e sem rede."""
    d, tmp = T/('r-' + codigo), T/'tmp-recolha'
    clonar(d, codigo)
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    wf = (d/'.github/workflows/oddspapi-recolha.yml').read_text('utf-8')
    env = {'PATH': os.environ['PATH'], 'HOME': str(tmp), 'RUNNER_TEMP': str(tmp), 'LANG': 'C.UTF-8', 'ODDSPAPI_API_KEY': 'chave-de-ensaio',
           'CODIGO': ''.join(x + '\n' for x in re.findall(r'[0-9a-f]{64}  \S+\.py', wf)), 'MODE': 'full'}
    for n in ('Código verificado', 'Estado publicado', 'Recolher (o único passo com a chave)'):
        p = subprocess.run(['unshare', '-rn', 'bash', '-e', '-o', 'pipefail', '-c', passo(d, 'oddspapi-recolha.yml', n)], cwd=d, env=env,
                           capture_output=True, text=True)
        if p.returncode:
            return n, [x for x in (p.stdout + p.stderr).splitlines() if '::error' in x or 'fatal' in x][0][:170]
    return 'entregou', p.stdout.strip().splitlines()[-1]


def ciclo(wf, codigo, formato):
    d, tmp = T/('c-%s-%s' % (wf, codigo)), T/('tmp-' + wf)
    clonar(d, codigo)
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir()
    nomes = {'pinnacle': ['Estado anterior', 'Liquidar', 'Extracto do histórico para o separador Backtest', 'Publicar no ramo pinnacle-dados'],
             'pinnapi': ['Estado anterior', 'Fotografia das odds', 'Extracto do histórico para o separador Backtest', 'Publicar no ramo pinnapi-dados',
                         'Enviar os avisos reservados', 'Publicar o resultado dos envios']}[wf]
    env = {'PATH': os.environ['PATH'], 'HOME': str(tmp), 'RUNNER_TEMP': str(tmp), 'ESTADO_FORMATO': formato, 'RUN_ID': 'ensaio',
           'TELEGRAM_ENABLED': 'false', 'LANG': 'C.UTF-8'}
    antes, tempos = ramo(wf), []
    for n in nomes:
        t = passo(d, wf, n)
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
    for ramo_codigo, commit in COMMITS.items():     # sem histórico, com dois commits para o clone ser raso
        c = ''
        for _ in range(2):
            c = sh('git', '-C', FONTE, '-c', 'user.name=x', '-c', 'user.email=x@x', 'commit-tree', commit + '^{tree}', '-m', 'x', *(['-p', c] if c else []))
        sh('git', '-C', FONTE, 'push', '-q', str(ORIGEM), c + ':refs/heads/' + ramo_codigo)
    inicio = {n: json.loads(estado(n, n + '_estado.json'))['games'] for n in FICHEIROS}
    arquivo = estado('pinnapi', ep.ARQUIVO)
    print('Python', sh('python3', '-V'), '|', {n: len(g) for n, g in inicio.items()}, 'jogos no início', flush=True)
    etapas = [('hoje', 'antigo', '', 'publicou'), ('A: passa a escrever as duas formas', 'novo', 'duplo', 'publicou'),
              ('A: execução antiga ainda na fila', 'antigo', '', 'publicou'), ('A: a seguinte recompõe', 'novo', 'duplo', 'publicou'),
              ('B: só partes', 'novo', 'partes', 'publicou'), ('B: segunda, a ler partes', 'novo', 'partes', 'publicou'),
              ('B: execução antiga atrasada', 'antigo', '', 'PAROU'), ('B: continua', 'novo', 'partes', 'publicou'),
              ('regresso: ficheiro inteiro', 'novo', 'inteiro', 'publicou'), ('regresso: código antigo', 'antigo', '', 'publicou')]
    for titulo, codigo, formato, espera in etapas:
        with cf.ThreadPoolExecutor(2) as p:
            fs = {n: p.submit(ciclo, n, codigo, formato) for n in FICHEIROS}
        for n, f in fs.items():
            r, igual, tempos = f.result()
            print('%-36s %-8s %s | ramo: %s%s | s por passo %s' % (titulo, n, r, forma(n), ' (intacto)' if igual else '', tempos), flush=True)
            assert r.startswith(espera) and igual == (espera == 'PAROU'), (titulo, n)
        onde, porque = recolha(codigo)               # sem rede e com a chave falsa nunca entrega: importa onde pára
        esperado = 'nada foi recolhido' if codigo == 'novo' else 'sem pedidos' if espera == 'PAROU' else 'entrega:'
        print('%-36s recolha  %s: %s' % (titulo, onde, porque), flush=True)
        assert esperado in porque, titulo
        for n in FICHEIROS:
            falta = set(inicio[n]) - set(json.loads(estado(n, n + '_estado.json'))['games'])
            assert not falta, (titulo, n, len(falta))
        assert estado('pinnapi', ep.ARQUIVO).startswith(arquivo)
    for n in FICHEIROS:
        fim, mud = json.loads(estado(n, n + '_estado.json'))['games'], {}
        for k, g in inicio[n].items():
            for c in set(g) | set(fim[k]):
                if g.get(c, '∅') != fim[k].get(c, '∅'):
                    mud[c] = mud.get(c, 0) + 1
        print('%s: %d -> %d jogos ao fim de %d etapas; campos que os programas mudaram: %s' % (n, len(inicio[n]), len(fim), len(etapas), mud or 'nenhum'))
    print('OK')


if __name__ == '__main__':
    main()
