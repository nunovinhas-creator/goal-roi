"""Decide se a cadeia do pinnapi-live pede uma execução do workflow pinnacle-drops, e de que tipo.

Lê do stdin a resposta de GET /repos/{repo}/actions/workflows/pinnacle-drops.yml/runs e escreve uma palavra:
  full    histórico completo (o último tem mais de 11 h) e não há nenhum à espera;
  settle  só liquidação: nada a correr nem à espera e a última execução (de qualquer tipo) tem 55 min ou mais;
  none    nada a pedir.
No GitHub, num grupo de concorrência só fica UMA execução à espera e um pedido novo cancela-a. Por isso a liquidação
nunca é pedida com outra execução a correr ou à espera, e o histórico completo nunca é pedido com outra à espera.
As execuções de liquidação chamam-se "Liquidação Pinnacle" (run-name do workflow).
"""
import datetime as dt
import json
import sys

FULL_EVERY = dt.timedelta(hours=11)
SETTLE_EVERY = dt.timedelta(minutes=55)
WAITING = {'queued', 'pending', 'waiting', 'requested'}
SETTLE_TITLE = 'Liquidação Pinnacle'


def _t(s):
    try:
        return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None


def decide(runs, now):
    runs = [r for r in runs or [] if isinstance(r, dict) and _t(r.get('created_at'))]
    waiting = any(r.get('status') in WAITING for r in runs)
    running = any(r.get('status') == 'in_progress' for r in runs)
    full = [r for r in runs if not str(r.get('display_title') or r.get('name') or '').startswith(SETTLE_TITLE)]
    last_full = max((_t(r['created_at']) for r in full), default=None)
    last_any = max((_t(r['created_at']) for r in runs), default=None)
    if not waiting and (last_full is None or now - last_full > FULL_EVERY):
        return 'full'
    if not waiting and not running and (last_any is None or now - last_any >= SETTLE_EVERY):
        return 'settle'
    return 'none'


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        print('none')
        return
    print(decide((data or {}).get('workflow_runs'), dt.datetime.now(dt.timezone.utc)))


if __name__ == '__main__':
    main()
