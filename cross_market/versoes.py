"""Se o acompanhamento esteve parado, escolhe versões antigas do estado da recolha para não perder jogos.

    python3 cross_market/versoes.py ESTADO_LAB.json ACTIVIDADE.json   -> um SHA por linha, do mais recente para o mais antigo

A recolha guarda cada jogo até 3 h depois do início. Com uma pausa maior, os jogos intermédios já não estão no estado actual,
mas estavam nas versões que a recolha publicou entretanto. ACTIVIDADE é a resposta de /repos/…/activity para esse ramo.
"""
import datetime as dt
import json
import sys
from pathlib import Path

PASSO_H, MAXIMO = 2.5, 12


def hora(s):
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp()


def escolher(ultima, actividade, agora):
    if not ultima or agora - hora(ultima) < PASSO_H * 3600:
        return []
    pubs = sorted(((hora(a['timestamp']), a['after']) for a in actividade
                   if a.get('after') and a.get('timestamp') and set(a['after']) != {'0'}), reverse=True)
    out, alvo = [], agora - PASSO_H * 3600
    for h, sha in pubs:
        if h <= hora(ultima) or len(out) == MAXIMO:
            break
        if h <= alvo:
            out.append(sha)
            alvo = h - PASSO_H * 3600
    return out


def main(argv):
    try:
        lab = json.loads(Path(argv[0]).read_text(encoding='utf-8'))
        act = json.loads(Path(argv[1]).read_text(encoding='utf-8'))
    except (OSError, ValueError, IndexError):
        return 0                                            # primeira execução ou sem lista: segue só com o estado actual
    if isinstance(lab, dict) and isinstance(act, list):
        print('\n'.join(escolher(lab.get('ultima'), act, dt.datetime.now(dt.timezone.utc).timestamp())))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
