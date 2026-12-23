#!/usr/bin/env python3
"""Estados e arquivo de fechos nos ramos de dados: em partes por dia, porque o GitHub recusa ficheiros de 100 MiB.

    estado_partes.py ler ORIGEM NOME SAIDA             # ORIGEM = ref do git ou pasta; aceita partes ou o ficheiro inteiro
    estado_partes.py preparar FORMATO PASTA            # PASTA com os ficheiros inteiros -> as formas que vão para o ramo
    estado_partes.py verificar SHA PASTA               # barreira: PASTA é tudo o que vai ser publicado; SHA '' = ramo novo

FORMATO (docs/adr/0009): duplo = inteiro + partes; partes = marcador + partes; inteiro = só o ficheiro inteiro, para voltar
atrás. Em duplo, um ficheiro acima de 80 MiB passa sozinho a marcador + partes: ninguém tem de se lembrar de mudar a variável. O marcador fica no lugar do ficheiro inteiro e faz o código anterior às partes recusar publicar.

NOME: pinnacle_estado.json, pinnapi_estado.json ou closes_archive.jsonl. As partes ficam em NOME sem extensão:
  indice.json          ordem dos jogos, SHA-256 de cada parte e do ficheiro inteiro
  topo/CHAVE.json      cada chave do estado que não é `games`
  jogos/DIA.json       os jogos com início nesse dia, um por linha
  fechos/DIA.jsonl     (arquivo) as linhas arquivadas nesse dia

Os programas continuam a ler e a escrever o ficheiro inteiro: só mudam a leitura do ramo e a publicação. As partes guardam
os bytes originais, sem voltar a escrever o JSON; `ler` só entrega o ficheiro se o SHA-256 do inteiro for o mesmo.

Barreira: o que está publicado não pode desaparecer. Um estado vazio ou ilegível faz `load_state` recomeçar do zero sem erro,
e o ramo não tem histórico. Os jogos publicados têm de continuar todos e o arquivo só pode crescer. Na dúvida (a versão
publicada não se lê), não se publica. Uma poda de jogos feita de propósito tem de alterar esta regra na mesma PR.

Só biblioteca padrão e sem rede: corre também no oddspapi-recolha.yml, com o SHA-256 fixado.
"""
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

FORMATO = 2
FORMAS = ('duplo', 'partes', 'inteiro')
AVISO, LIMITE = 50 * 2**20, 95 * 2**20      # o GitHub avisa aos 50 MiB e recusa aos 100 MiB
SO_PARTES = 80 * 2**20                      # em duplo, acima disto o ficheiro inteiro deixa de ir para o ramo
ESTADOS = ('pinnacle_estado.json', 'pinnapi_estado.json')
ARQUIVO = 'closes_archive.jsonl'
DIA = re.compile(r'\d{4}-\d\d-\d\d')
ARQ = b'{"archived_at":"'
_ler = json.JSONDecoder().raw_decode


class Erro(Exception):
    pass


class Falta(Erro):
    """O ramo ou o ficheiro não existe (diferente de existir e estar estragado)."""


def sha(b):
    return hashlib.sha256(b).hexdigest()


def compacto(x):
    return json.dumps(x, ensure_ascii=False, separators=(',', ':')).encode()


def raiz(nome):
    return nome.rsplit('.', 1)[0]


# ---------------------------------------------------------------------------------------------------- separar

def pares(t, i):
    """Pares de um objecto JSON compacto que começa em t[i]: (chave, início do par, início do valor, saltar)."""
    if t[i] != '{':
        raise Erro('esperava um objecto')
    i += 1
    while t[i] != '}':
        chave, j = _ler(t, i)
        if t[j] != ':':
            raise Erro('JSON com espaços: só se separa o formato compacto dos programas')
        fim = yield chave, i, j + 1
        if t[fim] not in ',}':
            raise Erro('JSON com espaços: só se separa o formato compacto dos programas')
        i = fim + (t[fim] == ',')
    yield None, i + 1, None


def percorrer(t, i, usar):
    """Chama usar(chave, início, início do valor) -> fim do valor, para cada par. -> posição a seguir ao objecto."""
    g = pares(t, i)
    chave, a, v = next(g)
    while chave is not None:
        chave, a, v = g.send(usar(chave, a, v))
    return a


def separar_estado(inteiro):
    t = inteiro.decode()
    topo, ordem, vistos, dias, partes = [], [], set(), {}, {}

    def jogo(gid, a, v):
        g, fim = _ler(t, v)
        dia = str(g.get('kickoff') or g.get('day') or '')[:10]
        if gid in vistos:
            raise Erro('jogo repetido: %s' % gid)
        vistos.add(gid)
        ordem.append(gid)
        dias.setdefault(dia if DIA.fullmatch(dia) else 'sem-data', []).append(t[a:fim])
        return fim

    def chave(k, a, v):
        if k in topo or not re.fullmatch(r'\w+', k, re.A):
            raise Erro('chave inesperada no estado: %r' % k)
        topo.append(k)
        if k == 'games':
            return percorrer(t, v, jogo)
        fim = _ler(t, v)[1]
        partes['topo/%s.json' % k] = t[v:fim].encode()
        return fim

    if percorrer(t, 0, chave) != len(t) or 'games' not in topo:
        raise Erro('não é um estado')
    for dia, js in dias.items():
        partes['jogos/%s.json' % dia] = ('{\n' + ',\n'.join(js) + '\n}\n').encode()
    return partes, {'topo': topo, 'ordem': ordem}


def separar_arquivo(inteiro):
    dias, atual = {}, ''
    if inteiro and not inteiro.endswith(b'\n'):
        raise Erro('arquivo cortado a meio de uma linha')
    for ln in (x + b'\n' for x in inteiro.split(b'\n')[:-1]):
        dia = (ln[len(ARQ):len(ARQ) + 10].decode() if ln.startswith(ARQ) else json.loads(ln)['archived_at'][:10])
        atual = max(atual, dia)                    # nunca volta a um dia fechado: juntar por ordem dá os mesmos bytes
        dias.setdefault(atual, []).append(ln)
    return {'fechos/%s.jsonl' % d: b''.join(x) for d, x in dias.items()}, {}


def separar(nome, inteiro):
    """-> {caminho: bytes}, já com indice.json. Confirma que juntar as partes dá exactamente o ficheiro inteiro."""
    try:
        partes, extra = (separar_arquivo if nome == ARQUIVO else separar_estado)(inteiro)
    except (ValueError, LookupError, TypeError, AttributeError, RuntimeError) as e:
        raise Erro('%s novo: vazio, cortado ou com um formato inesperado (%s)' % (nome, type(e).__name__)) from e
    except Erro as e:
        raise Erro('%s novo: %s' % (nome, e)) from e
    indice = {'formato': FORMATO, 'nome': nome, 'bytes': len(inteiro), 'sha256': sha(inteiro),
              'partes': {k: {'bytes': len(v), 'sha256': sha(v)} for k, v in sorted(partes.items())}, **extra}
    partes['indice.json'] = compacto(indice)
    if juntar(partes.__getitem__) != inteiro:
        raise Erro('%s: juntar as partes não dá o ficheiro original' % nome)
    return partes


# ---------------------------------------------------------------------------------------------------- juntar

def conferidas(obter):
    """-> (índice, {caminho: bytes}); erro se faltar uma parte ou se alguma não tiver o SHA-256 do índice."""
    try:
        ind = json.loads(obter('indice.json'))
    except (KeyError, OSError, ValueError) as e:
        raise Erro('índice em falta ou ilegível') from e
    if not isinstance(ind, dict) or ind.get('formato') != FORMATO:
        raise Erro('formato desconhecido')
    partes = {}
    for k, m in ind['partes'].items():
        try:
            partes[k] = obter(k)
        except (KeyError, OSError) as e:
            raise Erro('parte em falta: %s' % k) from e
        if sha(partes[k]) != m['sha256']:
            raise Erro('parte alterada: %s' % k)
    return ind, partes


def juntar(obter):
    ind, partes = conferidas(obter)
    if ind['nome'] == ARQUIVO:
        out = b''.join(partes[k] for k in sorted(partes))
    else:
        jogos = {}
        for k in sorted(partes):
            if k.startswith('jogos/'):
                for ln in partes[k].split(b'\n')[1:-2]:
                    fim = ln.index(b'":{') + 1
                    jogos[json.loads(ln[:fim])] = ln[:-1] if ln.endswith(b',') else ln
        if len(jogos) != len(ind['ordem']) or any(g not in jogos for g in ind['ordem']):
            raise Erro('os jogos das partes não são os do índice')
        out = b'{' + b','.join(
            b'"games":{' + b','.join(jogos[g] for g in ind['ordem']) + b'}' if k == 'games'
            else compacto(k) + b':' + partes['topo/%s.json' % k] for k in ind['topo']) + b'}'
    if len(out) != ind['bytes'] or sha(out) != ind['sha256']:
        raise Erro('%s: o ficheiro junto não tem o SHA-256 do original' % ind['nome'])
    return out


# ---------------------------------------------------------------------------------------------------- git e pastas

def git(*args, **kw):
    return subprocess.run(['git', *args], capture_output=True, **kw)


class Ref:
    """Ficheiros de um commit, lidos com um só `git cat-file --batch`."""
    def __init__(self, ref, raiz_git='.'):
        self.raiz = str(raiz_git)
        r = git('-C', self.raiz, 'ls-tree', '-r', '--full-tree', '-z', ref)
        if r.returncode:
            raise Falta('não consegui ler a versão publicada (%s)' % ref)
        self.blobs = {ln.split('\t', 1)[1]: ln.split()[2] for ln in r.stdout.decode().split('\0') if ln}
        self.p = None

    def __contains__(self, k):
        return k in self.blobs

    def __call__(self, k):
        self.p = self.p or subprocess.Popen(['git', '-C', self.raiz, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.p.stdin.write(self.blobs[k].encode() + b'\n')
        self.p.stdin.flush()
        n = int(self.p.stdout.readline().split()[2])
        b = self.p.stdout.read(n)
        self.p.stdout.read(1)
        return b

    def __del__(self):
        if getattr(self, 'p', None):
            self.p.communicate()


class Pasta:
    def __init__(self, base):
        self.base = Path(base)

    def __contains__(self, k):
        return (self.base / k).is_file()

    def __call__(self, k):
        return (self.base / k).read_bytes()


def abrir(origem):
    return Pasta(origem) if Path(origem).is_dir() else Ref(origem)


def ler(origem, nome):
    """O ficheiro inteiro, venha em partes ou não. As partes mandam quando existem as duas formas no mesmo commit."""
    base = raiz(nome) + '/'
    if base + 'indice.json' in origem:
        return juntar(lambda k: origem(base + k))
    if nome not in origem:
        raise Falta('%s não existe nesta origem' % nome)
    b = origem(nome)
    if e_marcador(b):
        raise Erro('%s é um marcador e as partes não estão no ramo' % nome)
    return b


def marcador(nome):
    """Sem `version` nem `games`: o código antigo não o aceita como estado e a barreira antiga recusa publicar."""
    return compacto({'formato': FORMATO, 'partes': raiz(nome) + '/indice.json'}) + b'\n'


def e_marcador(b):
    return len(b) < 1000 and b.startswith(b'{"formato":')


# ---------------------------------------------------------------------------------------------------- barreira

def ids(b, onde):
    try:
        g = json.loads(b)['games']
    except (ValueError, KeyError, TypeError) as e:
        raise Erro('%s: estado ilegível ou sem jogos' % onde) from e
    if not isinstance(g, dict):
        raise Erro('%s: estado sem a lista de jogos' % onde)
    return g


def verificar_um(nome, velho, novo):
    """velho: origem publicada; novo: Pasta com o que se vai publicar. Compara sem abrir os jogos todos."""
    base = raiz(nome) + '/'
    em_partes = lambda o: base + 'indice.json' in o
    if em_partes(novo):
        ind, partes = conferidas(lambda k: novo(base + k))
        extra = {p.relative_to(novo.base / raiz(nome)).as_posix() for p in (novo.base / raiz(nome)).rglob('*') if p.is_file()}
        if extra != set(partes) | {'indice.json'}:
            raise Erro('%s: ficheiros a mais ou a menos na pasta das partes' % nome)
    if nome == ARQUIVO:
        if em_partes(novo) and em_partes(velho):
            antes = json.loads(velho(base + 'indice.json'))['partes']
            ultimo = max(antes, default='')
            for k in sorted(antes):
                igual = ind['partes'].get(k, {}).get('sha256') == antes[k]['sha256']
                if not igual and not (k == ultimo and partes.get(k, b'').startswith(velho(base + k))):
                    raise Erro('%s: o arquivo só pode crescer (%s mudou)' % (nome, k))
            if any(k < ultimo and k not in antes for k in partes):
                raise Erro('%s: o arquivo só pode crescer no fim' % nome)
            return '%s: %d -> %d dias' % (nome, len(antes), len(partes))
        a = ler(velho, nome)
        b = ler(novo, nome)
        if not b.startswith(a):
            raise Erro('%s: o arquivo só pode crescer' % nome)
        return '%s: %d -> %d bytes' % (nome, len(a), len(b))
    antes = json.loads(velho(base + 'indice.json'))['ordem'] if em_partes(velho) else ids(ler(velho, nome), nome + ' publicado')
    depois = ind['ordem'] if em_partes(novo) else ids(ler(novo, nome), nome + ' novo')
    falta = set(antes) - set(depois)
    if falta:
        raise Erro('%s: perdia %d de %d jogos já publicados (ex.: %s)' % (nome, len(falta), len(antes), sorted(falta)[0]))
    return '%s: %d -> %d jogos' % (nome, len(antes), len(depois))


def verificar(commit, pasta):
    """Mensagens, ou Erro. `pasta` é exactamente o que vai para o ramo."""
    novo, out = Pasta(pasta), []
    for p in sorted(Path(pasta).rglob('*')):
        if p.is_file() and p.stat().st_size > LIMITE:
            raise Erro('%s tem %.1f MiB: o GitHub recusa a partir de 100' % (p.name, p.stat().st_size / 2**20))
        if p.is_file() and p.stat().st_size > AVISO:
            out.append('::warning::%s já tem %.1f MiB' % (p.name, p.stat().st_size / 2**20))
    vigiados = [n for n in (*ESTADOS, ARQUIVO) if n in novo or raiz(n) + '/indice.json' in novo]
    try:
        velho = Ref(commit) if commit else ()
    except Erro:
        if vigiados:
            raise
        return out                                 # carteiras-dados: só ficheiros sem regra, e o commit não está no clone
    for nome in (*ESTADOS, ARQUIVO):
        base = raiz(nome) + '/indice.json'
        publicado, vai = (nome in velho or base in velho), (nome in novo or base in novo)
        if publicado and not vai:
            raise Erro('%s: está no ramo e não vai nesta publicação' % nome)
        if vai and nome in novo and base in novo and not e_marcador(novo(nome)) and ler(novo, nome) != novo(nome):
            raise Erro('%s: o ficheiro inteiro e as partes não são iguais' % nome)
        if vai and base not in novo and nome != ARQUIVO:
            ids(ler(novo, nome), nome + ' novo')
        if vai:
            out.append('publicação: ' + (verificar_um(nome, velho, novo) if publicado else nome + ': ficheiro novo no ramo'))
    return out


def escrever(partes, destino):
    shutil.rmtree(destino, ignore_errors=True)
    for k, v in partes.items():
        (Path(destino) / k).parent.mkdir(parents=True, exist_ok=True)
        (Path(destino) / k).write_bytes(v)


def preparar(formato, pasta):
    if formato not in FORMAS:
        raise Erro('ESTADO_FORMATO desconhecido: %s (usar %s)' % (formato, ', '.join(FORMAS)))
    for f in (Path(pasta) / n for n in (*ESTADOS, ARQUIVO)):
        if formato != 'inteiro' and f.is_file():
            grande = f.stat().st_size > SO_PARTES
            escrever(separar(f.name, f.read_bytes()), f.with_suffix(''))
            if formato == 'partes' or grande:
                f.write_bytes(marcador(f.name))
                if formato == 'duplo':
                    print('::notice::%s passou dos %d MiB: vai só em partes' % (f.name, SO_PARTES // 2**20))


def main(argv):
    acao, *a = argv or ['']
    try:
        if acao == 'preparar' and len(a) == 2:
            preparar(*a)
        elif acao == 'ler' and len(a) == 3:
            b = ler(abrir(a[0]), a[1])             # só escreve depois de conferir tudo
            Path(a[2]).write_bytes(b)
        elif acao == 'verificar' and len(a) == 2:
            print('\n'.join(verificar(*a)))
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except (Erro, OSError, ValueError, KeyError) as e:
        titulo = 'Estado ilegível' if acao == 'ler' else 'Publicação bloqueada'
        print('::error title=%s::%s.%s' % (titulo, e, '' if acao == 'ler' else ' O ramo fica como estava.'))
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
