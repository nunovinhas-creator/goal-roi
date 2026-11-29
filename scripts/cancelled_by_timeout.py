"""Decide se uma recolha `cancelled` foi cortada pelo limite do job (e a cadeia deve ser reposta).

O GitHub marca como `cancelled`, e não `timed_out`, um job parado pelo seu `timeout-minutes`. Nesse caso o passo que
lança a recolha seguinte não corre e a cadeia pára até o agendamento do GitHub calhar (horas).

Só conta como corte por limite um job que arrancou e correu pelo menos MIN_SECONDS. Assim ficam de fora:
- as execuções pendentes substituídas pelo grupo de concorrência (nunca arrancam um job);
- um cancelamento manual a meio, feito para parar a cadeia.

Lê só metadados de execução (actions: read). Escreve `eligible=true|false` em GITHUB_OUTPUT. Nunca falha por isto:
perante um erro da API decide `false` (a cadeia fica como hoje, nunca pior).
"""
import json
import os
import sys
from datetime import datetime
from urllib.request import Request, urlopen

# collect.yml tem timeout-minutes: 18. Um job cortado pelo limite dura ~18 min; 17 dá folga ao arredondamento.
MIN_SECONDS = 17 * 60


def _seconds(started, completed):
    if not started or not completed:
        return None
    parse = lambda s: datetime.fromisoformat(s.replace('Z', '+00:00'))
    return (parse(completed) - parse(started)).total_seconds()


def eligible(jobs, min_seconds=MIN_SECONDS):
    """jobs: lista `jobs` da API. -> True só se um job `cancelled` arrancou e durou pelo menos min_seconds."""
    for job in jobs or []:
        if job.get('conclusion') != 'cancelled' or not job.get('steps'):
            continue
        duration = _seconds(job.get('started_at'), job.get('completed_at'))
        if duration is not None and duration >= min_seconds:
            return True
    return False


def fetch_jobs(repository, run_id, token, open_url=urlopen):
    url = f'https://api.github.com/repos/{repository}/actions/runs/{int(run_id)}/jobs?per_page=10'
    request = Request(url, headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json'})
    with open_url(request, timeout=10) as response:
        return json.load(response).get('jobs', [])


def main():
    try:
        jobs = fetch_jobs(os.environ['GITHUB_REPOSITORY'], os.environ['RUN_ID'], os.environ['GH_TOKEN'])
        decision = eligible(jobs)
    except Exception as exc:      # o tipo basta
        print('TIMEOUT_CLASSIFY_FAILED', type(exc).__name__)
        decision = False
    print('TIMEOUT_CANCELLED', 'eligible' if decision else 'not_eligible')
    out = os.environ.get('GITHUB_OUTPUT')
    if out:
        with open(out, 'a', encoding='utf-8') as fh:
            fh.write(f"eligible={'true' if decision else 'false'}\n")
    return 0


if __name__ == '__main__':
    sys.exit(main())
