"""Decide o que a cadeia do pinnapi-live pede: uma recolha OddsPapi, uma liquidação, ou nada.

    python3 scripts/pinnacle_dispatch.py LIQUIDACOES.json RECOLHAS.json

Lê as respostas de GET /repos/{repo}/actions/workflows/{pinnacle-drops,oddspapi-recolha}.yml/runs e escreve uma palavra:
  full    recolha: a última tem mais de 11 h e não há nenhuma a correr nem à espera;
  settle  liquidação: nada a correr nem à espera e a última tem 55 min ou mais;
  none    nada a pedir.
No GitHub, num grupo de concorrência só fica UMA execução à espera e um pedido novo cancela-a. Por isso nunca se pede com
outra à espera. São dois workflows e dois grupos: a liquidação já não fica parada durante a recolha.
"""
import datetime as dt
import json
import sys

FULL_EVERY = dt.timedelta(hours=11)
SETTLE_EVERY = dt.timedelta(minutes=55)
WAITING = {'queued', 'pending', 'waiting', 'requested'}


def _t(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None


def _estado(runs):
    """-> (há alguma ativa ou à espera, hora do último pedido)"""
    runs = [r for r in runs or [] if isinstance(r, dict) and _t(r.get('created_at'))]
    ativa = any(r.get('status') in WAITING or r.get('status') == 'in_progress' for r in runs)
    return ativa, max((_t(r['created_at']) for r in runs), default=None)


def decide(liquidacoes, recolhas, now):
    ativa, ultima = _estado(recolhas)
    if not ativa and (ultima is None or now - ultima > FULL_EVERY):
        return 'full'
    ativa, ultima = _estado(liquidacoes)
    if not ativa and (ultima is None or now - ultima >= SETTLE_EVERY):
        return 'settle'
    return 'none'


def main(argv=None):
    listas = []
    for path in (argv if argv is not None else sys.argv[1:])[:2]:
        try:
            with open(path, encoding='utf-8') as f:
                listas.append(json.load(f)['workflow_runs'])
        except (OSError, ValueError, KeyError, TypeError):
            listas.append(None)
    if len(listas) != 2 or None in listas:              # sem as duas listas não se pede nada
        print('none')
        return
    print(decide(listas[0], listas[1], dt.datetime.now(dt.timezone.utc)))


if __name__ == '__main__':
    main()
