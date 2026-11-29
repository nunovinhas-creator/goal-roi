"""Registo de metadados de cada ligação de leitura ao Telegram (reader e watch), para diagnosticar invalidações.

Objetivo: distinguir as hipóteses ainda em aberto sobre as invalidações de TG_SESSION (19/11 e 27/11/2026) — idade
da sessão, outro consumidor da mesma sessão e variação do runner. Guarda só campos controlados, NUNCA IP, credenciais,
conteúdo de mensagens nem texto de exceções (o repositório é público). Fica em data/telegram_session_log.jsonl,
append-only, publicado com os restantes dados. Nunca falha nem atrasa a leitura: um erro de escrita só é impresso.
"""
import json
import os
import re
from datetime import datetime, timezone

from .store import data_dir

NAME = 'telegram_session_log.jsonl'
SCHEMA = 1
_SAFE = re.compile(r'[A-Za-z0-9 ._:/-]{1,64}')
_ENV = {'workflow': 'GITHUB_WORKFLOW', 'job': 'GITHUB_JOB', 'run_id': 'GITHUB_RUN_ID', 'run_attempt': 'GITHUB_RUN_ATTEMPT',
        'event': 'GITHUB_EVENT_NAME', 'runner_os': 'RUNNER_OS', 'runner_arch': 'RUNNER_ARCH',
        'runner_name': 'RUNNER_NAME', 'runner_environment': 'RUNNER_ENVIRONMENT', 'image_os': 'ImageOS',
        'image_version': 'ImageVersion'}


def _safe(value):
    """Só texto curto de um alfabeto fixo; qualquer outra coisa fica None (nunca truncar texto desconhecido)."""
    return value if isinstance(value, str) and _SAFE.fullmatch(value) else None


def entry(step, outcome, fields=(), now=None):
    now = now or datetime.now(timezone.utc)
    name = fields[0] if fields else None
    code = None
    if len(fields) > 1 and isinstance(fields[1], str) and fields[1].startswith('code='):
        digits = fields[1][5:]
        code = int(digits) if digits.isdecimal() and 100 <= int(digits) <= 599 else None
    row = {'schema': SCHEMA, 'at_utc': now.isoformat(timespec='seconds'), 'step': step, 'outcome': outcome,
           'error_class': name if isinstance(name, str) and name.isascii() and name.isidentifier() else None,
           'rpc_code': code}
    row.update({key: _safe(os.environ.get(var)) for key, var in _ENV.items()})
    return row


WORKFLOW = 'Collect ScanGoal'   # só o workflow de recolha escreve (os testes e outros workflows nunca)


def record(step, outcome, fields=(), now=None):
    """Acrescenta uma linha. outcome: 'ok', 'error' ou 'authorization_lost'. Nunca levanta exceção."""
    if outcome not in ('ok', 'error', 'authorization_lost') or step not in ('reader', 'watch'):
        return None
    if os.environ.get('GITHUB_WORKFLOW') != WORKFLOW:
        return None
    try:
        row = entry(step, outcome, fields, now)
        path = data_dir() / NAME
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as stream:
            stream.write(json.dumps(row, sort_keys=True, ensure_ascii=True, separators=(',', ':')) + '\n')
        return row
    except Exception as exc:      # o tipo basta
        print('TELEGRAM_SESSION_LOG_FAILED', type(exc).__name__)
        return None
