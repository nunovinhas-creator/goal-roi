"""Cross-Market Lab — piloto OddsPapi (22/12/2026). Isolado: só lê, não escreve em nenhum ramo, não toca na produção.

Pede /v4/historical-odds (Pinnacle) dos jogos de piloto_jogos.json e guarda, por selecção do tempo regulamentar, as
linhas [createdAt, price, limit, active] tal como vêm. O ficheiro fica no disco temporário da execução e apaga-se com ela:
os termos da OddsPapi não permitem redistribuir os dados e este repositório é público. No registo só aparecem contagens.

Travões: pára se o contador de pedidos da conta subir (o histórico é suposto não gastar quota), se houver 429
persistentes ou se 5 pedidos seguidos falharem. A chave nunca é impressa.
"""
import collections
import datetime as dt
import gzip
import json
import os
import sys
import time
import urllib.error
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'scripts'))
import pinnacle_drops as pd  # noqa: E402

AQUI = Path(__file__).resolve().parent
MAX_JOGOS = 100


def linhas(resposta, catalogo):
    """-> ({chave: [[createdAt, price, limit, active], ...]}, mercados na resposta, campos vistos)."""
    out, campos = {}, collections.Counter()
    mercados = pd.pinnacle_markets(resposta)
    for mid, m in mercados.items():
        meta = catalogo.get(str(mid))
        if not meta:
            continue
        for oid, lado in meta['outcomes'].items():
            rows = []
            for lista in (((m.get('outcomes') or {}).get(oid) or {}).get('players') or {}).values():
                for r in lista or []:
                    campos.update(r.keys())
                    rows.append([r.get('createdAt'), r.get('price'), r.get('limit'), r.get('active')])
            if rows:
                out[meta['prefix'] + '|' + lado] = sorted(rows, key=lambda r: str(r[0]))
    return out, len(mercados), campos


def pedidos_da_conta(client):
    """Só o contador de pedidos: a resposta de /account traz a chave e o email e nunca é guardada nem impressa."""
    return pd.account_quota(client.get('account'))[1]


def main(saida):
    chave = os.environ.get('ODDSPAPI_API_KEY', '').strip()
    if not chave:
        sys.exit('ODDSPAPI_API_KEY em falta')
    jogos = json.loads((AQUI / 'piloto_jogos.json').read_text(encoding='utf-8'))['jogos'][:MAX_JOGOS]
    catalogo = json.loads((AQUI / 'piloto_catalogo.json').read_text(encoding='utf-8'))
    client = pd.Client(chave, {})
    antes = pedidos_da_conta(client)
    print('pedidos do mês antes:', antes)
    res, erros, seguidos, motivo = [], collections.Counter(), 0, 'completo'
    for i, j in enumerate(jogos):
        t0, r = time.monotonic(), {'fixtureId': j['fixtureId'], 'pedido_utc': pd.iso(dt.datetime.now(dt.timezone.utc))}
        try:
            resp = client.get('historical-odds', fixtureId=j['fixtureId'], bookmakers='pinnacle')
            r['mk'], r['mercados_total'], campos = linhas(resp, catalogo)
            r['topo'] = {k: v for k, v in resp.items() if k != 'bookmakers' and not isinstance(v, (dict, list))}
            r['campos'], r['estado'], seguidos = sorted(campos), 'ok' if r['mk'] else 'vazio', 0
        except pd.ApiError as e:
            r['estado'], r['codigo'] = 'erro', '%s %s' % (e.status, e.code)
            erros[r['codigo']] += 1
            seguidos += e.code != 'NOT_FOUND'
        except (urllib.error.URLError, TimeoutError, ValueError) as e:
            r['estado'], r['codigo'] = 'erro', type(e).__name__
            erros[r['codigo']] += 1
            seguidos += 1
        r['segundos'] = round(time.monotonic() - t0, 1)
        res.append(r)
        print('%2d/%d %s %s selecções=%d linhas=%d %.1fs' % (i + 1, len(jogos), r['estado'], r.get('codigo', ''),
              len(r.get('mk') or {}), sum(map(len, (r.get('mk') or {}).values())), r['segundos']))
        if i in (0, 4, 24, 49) and pedidos_da_conta(client) != antes:
            motivo = 'PARADO: o histórico gastou quota'
            break
        if seguidos >= 5:
            motivo = 'PARADO: 5 falhas seguidas'
            break
    depois = pedidos_da_conta(client)
    print('pedidos do mês depois:', depois, '|', motivo, '| erros', dict(erros))
    with gzip.open(saida, 'wt', encoding='utf-8') as f:
        json.dump({'gerado_utc': pd.iso(dt.datetime.now(dt.timezone.utc)), 'motivo': motivo, 'pedidos_antes': antes,
                   'pedidos_depois': depois, 'jogos': res}, f, ensure_ascii=False)


if __name__ == '__main__':
    main(sys.argv[1])
