"""Recolha OddsPapi: o único programa que recebe a chave (workflow oddspapi-recolha.yml).

    python3 oddspapi_recolha.py --state ESTADO --delta ENTREGA [--scores N]

Lê o estado publicado, faz os pedidos à OddsPapi e escreve só o que mudou. Não liquida, não publica e não usa outras
chaves: isso é da publicação (pinnacle-drops.yml), que não recebe esta. Antes de escrever, procura a chave na entrega.
Se a conta não for lida (chave recusada, por exemplo) e nada for recolhido, termina com erro; se algo foi, entrega e avisa.
Corre a partir de uma pasta só com os ficheiros de hash fixado no workflow; dos outros três, importa pinnacle_drops e pinnacle_delta.
"""
import argparse
import base64
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
from pathlib import Path

import pinnacle_delta as pdelta
import pinnacle_drops as pd


def formas(key):
    """A chave e as formas em que poderia aparecer sem ser reconhecida (o GitHub só esconde o valor exato)."""
    b = key.encode()
    out = {key, key.replace('-', ''), key[::-1], urllib.parse.quote(key, safe=''), b.hex()}
    for i in range(3):                               # base64 em qualquer posição de um texto maior
        out.add(base64.b64encode(b'\0' * i + b).decode()[4 * (i > 0):].rstrip('=')[:-2])
    return {x.lower() for x in out if len(x) >= 8}


def tem_chave(texto, key):
    baixo = texto.lower()
    return any(f in baixo for f in formas(key))


def recolher(estado, client, now, *, scores=0, env=os.environ.get, log=print):
    if scores > 0:
        pd.spend_scores(estado, client, now, scores, log=log, carimbar=False)
        return
    pd.run(estado, client, now, limit=int(env('ODDSPAPI_MONTHLY_LIMIT') or 250), reserve=int(env('ODDSPAPI_RESERVE') or 10),
           backfill_from=dt.date.fromisoformat(env('PINNACLE_BACKFILL_FROM') or '2026-11-01'),
           max_days=int(env('PINNACLE_MAX_DAYS') or 2), max_fixtures=int(env('PINNACLE_MAX_FIXTURES') or 250),
           deadline=time.monotonic() + 60 * float(env('PINNACLE_MINUTES') or 75), log=log, settle=False)


def recolhido(antes, estado, delta):
    """(dias, jogos novos, resultados pagos). Um dia em que todos os pedidos falharam não conta, nem recalcular `score_wanted`."""
    a, d = antes['games'], estado['games']
    novos = [g.get('status') for k, g in d.items() if k not in a]
    bons = sum(x != 'erro' for x in novos)
    return (len(delta['days_done']) if bons or not novos else 0, bons,
            sum(g.get('ft_source') == 'oddspapi' and (a.get(k) or {}).get('goals') is None for k, g in d.items()))


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--state', required=True)
    cli.add_argument('--delta', required=True)
    cli.add_argument('--scores', type=int, default=0, help='só /scores: gastar até N pedidos da quota do mês')
    a = cli.parse_args(argv)
    key = os.environ.get('ODDSPAPI_API_KEY', '').strip()
    if len(key) < 8:
        print('::error::ODDSPAPI_API_KEY em falta no ambiente oddspapi')
        return 1
    try:
        antes, estado = pdelta.ler(a.state), pdelta.ler(a.state)
    except (OSError, ValueError) as e:              # nunca recomeçar do zero: repetia os pedidos todos
        print('::error::estado publicado ilegível, sem pedidos à OddsPapi (%s)' % type(e).__name__)
        return 1
    now = dt.datetime.now(dt.timezone.utc)
    estado['account'] = {'request_limit': None, 'request_count': None}      # só fica preenchida se a conta for lida agora
    try:
        recolher(estado, pd.Client(key, estado), now, scores=a.scores)
    except (pd.ApiError, urllib.error.URLError, ValueError, RuntimeError) as e:
        estado.setdefault('errors', []).append({'at': pd.iso(now), 'error': ('%s' % e)[:200].replace(key, '***')})
        print('erro: %s' % str(e)[:200].replace(key, '***'))
    delta = pdelta.diferencas(antes, estado)
    texto = json.dumps(delta, ensure_ascii=False, separators=(',', ':'))
    if tem_chave(texto, key):
        print('::error::a entrega continha a chave; nada foi escrito')
        return 1
    if not estado['account']['request_limit']:
        dias, novos, golos = recolhido(antes, estado, delta)
        if not (dias or novos or golos):
            print('::error::a conta da OddsPapi não foi lida e nada foi recolhido: ver se a chave do ambiente oddspapi ainda é válida')
            return 1
        print('::warning::a conta da OddsPapi não foi lida; seguem na mesma %d dias, %d jogos novos e %d resultados' % (dias, novos, golos))
    Path(a.delta).write_text(texto, encoding='utf-8')
    print('entrega: %d jogos mudados, %d dias novos, quota %s de %s' % (
        len(delta['jogos']), len(delta['days_done']), delta['usage'].get('used'), delta['usage'].get('limit')))
    return 0


if __name__ == '__main__':
    sys.exit(main())
