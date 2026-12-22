"""Barreira antes de publicar um ramo de dados: o que já está publicado não pode desaparecer.

Os ramos de dados são um único commit sem histórico (docs/adr/0002). O lease impede que uma execução atrasada apague o
trabalho de outra, mas não olha para o conteúdo: um estado vazio ou ilegível faz `load_state` recomeçar do zero sem erro,
e publicá-lo apagava todos os jogos. Chamado por scripts/publish_data_branch.sh com o SHA do lease:

    python3 -I scripts/check_data_publication.py SHA FICHEIRO...

Só olha para os ficheiros de GUARDED; os outros passam. Código 0 = pode publicar; 1 = não publicar. Na dúvida (a versão
publicada não se consegue ler), não publica. Uma poda de jogos feita de propósito tem de alterar esta regra na mesma PR.
"""
import json
import subprocess
import sys
from pathlib import Path


class Blocked(Exception):
    pass


def games(raw, origin):
    try:
        state = json.loads(raw)
    except ValueError as e:                       # inclui UnicodeDecodeError
        raise Blocked('%s: JSON ilegível ou vazio' % origin) from e
    found = state.get('games') if isinstance(state, dict) else None
    if not isinstance(found, dict):
        raise Blocked('%s: sem a lista de jogos' % origin)
    return found


def check_state(name, old, new):
    before, after = games(old, name + ' publicado'), games(new, name + ' novo')
    lost = [k for k in before if k not in after]
    if lost:
        raise Blocked('%s: perdia %d de %d jogos já publicados (ex.: %s)' % (name, len(lost), len(before), ', '.join(lost[:3])))
    return '%s: %d -> %d jogos' % (name, len(before), len(after))


def check_archive(name, old, new):
    if not new.startswith(old):
        raise Blocked('%s: o arquivo só pode crescer e o novo não começa pelo que já está publicado (%d -> %d bytes)'
                      % (name, len(old), len(new)))
    return '%s: %d -> %d bytes' % (name, len(old), len(new))


GUARDED = {
    'pinnapi_estado.json': check_state,
    'pinnacle_estado.json': check_state,
    'closes_archive.jsonl': check_archive,
}


def git(*args):
    return subprocess.run(['git', *args], capture_output=True)


def published(sha, name):
    """Conteúdo publicado, ou None se o ficheiro ainda não existia nesse commit."""
    tree = git('ls-tree', '--name-only', sha, '--', ':(top)' + name)
    if tree.returncode:
        raise Blocked('%s: não consegui ler a versão publicada (%s)' % (name, sha))
    if not tree.stdout.strip():
        return None
    blob = git('cat-file', 'blob', '%s:%s' % (sha, name))
    if blob.returncode:
        raise Blocked('%s: não consegui ler a versão publicada (%s)' % (name, sha))
    return blob.stdout


def main(argv):
    if len(argv) < 2:
        print('uso: check_data_publication.py SHA FICHEIRO...', file=sys.stderr)
        return 2
    sha, blocked = argv[0], False
    for path in map(Path, argv[1:]):
        rule = GUARDED.get(path.name)
        if rule is None:
            continue
        try:
            old = published(sha, path.name)
            print('publicação: ' + (rule(path.name, old, path.read_bytes()) if old is not None else path.name + ': ficheiro novo no ramo'))
        except (Blocked, OSError) as e:
            blocked = True
            print('::error title=Publicação bloqueada::%s. O ramo fica como estava.' % e)
    return int(blocked)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
