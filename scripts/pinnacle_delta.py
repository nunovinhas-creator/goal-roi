"""Entrega da recolha OddsPapi: só as diferenças, aplicadas depois por quem publica.

A recolha (oddspapi-recolha.yml) tem a chave e não pode escrever no repositório: deixa um ficheiro com o que mudou.
A publicação (pinnacle-drops.yml) pode escrever e nunca recebe a chave: aplica as diferenças ao estado mais recente.
Entre as duas pode ter havido liquidações, por isso a entrega é campo a campo e não substitui o estado inteiro.

    python3 scripts/pinnacle_delta.py pendentes --state ESTADO --horas 168 < runs.json     # execuções por juntar
    python3 scripts/pinnacle_delta.py aplicar --state ESTADO ID=FICHEIRO...                # junta e regista as execuções

Só biblioteca padrão: este ficheiro corre também ao lado da chave (hash fixado em oddspapi-recolha.yml).
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

VERSION = 1
RESULTADO = ('goals', 'ft', 'ft_source', 'ft_match')      # um resultado já publicado nunca é trocado pela recolha
MISTOS = ('days_done', 'errors', 'usage')                 # listas e contadores: juntam-se em vez de se substituírem
GUARDAR = 40                                              # execuções juntas que ficam registadas no estado


def _campos(antes, depois):
    return {'set': {k: v for k, v in depois.items() if k not in antes or antes[k] != v},
            'del': sorted(k for k in antes if k not in depois)}


def diferencas(antes, depois):
    """O que a recolha mudou no estado -> {'version', 'jogos': {id: {'set', 'del'}}, 'topo': {'set', 'del'}, ...}."""
    a, d = antes.get('games') or {}, depois.get('games') or {}
    if any(k not in d for k in a):
        raise ValueError('a recolha perdeu jogos do estado')
    jogos = {k: _campos(a.get(k) or {}, g) for k, g in d.items() if k not in a or a[k] != g}
    fora = ('games', 'recolhas') + MISTOS
    topo = _campos({k: v for k, v in antes.items() if k not in fora}, {k: v for k, v in depois.items() if k not in fora})
    feitos, erros = set(antes.get('days_done') or []), antes.get('errors') or []
    return {'version': VERSION, 'jogos': jogos, 'topo': topo, 'usage': depois.get('usage') or {},
            'days_done': [x for x in depois.get('days_done') or [] if x not in feitos],
            'errors': [e for e in depois.get('errors') or [] if e not in erros]}


def _uso(atual, novo):
    """O mês mais recente manda; no mesmo mês e dia, o contador nunca anda para trás."""
    if (novo.get('month') or '') != (atual.get('month') or ''):
        return novo if (novo.get('month') or '') > (atual.get('month') or '') else atual
    out = dict(atual, **novo)
    out['used'] = max(atual.get('used') or 0, novo.get('used') or 0)
    return out


def aplicar(estado, delta, run_id):
    """Junta uma entrega ao estado atual. Repetir a mesma entrega não muda nada. -> True se juntou."""
    if not isinstance(delta, dict) or delta.get('version') != VERSION:
        raise ValueError('entrega com formato desconhecido')
    juntas = estado.setdefault('recolhas', [])
    if str(run_id) in juntas:
        return False
    jogos = estado.setdefault('games', {})
    for gid, d in delta['jogos'].items():
        g = jogos.setdefault(gid, {})
        fechado = g.get('goals') is not None
        for k, v in d['set'].items():
            if not (fechado and k in RESULTADO):
                g[k] = v
        for k in d['del']:
            if not (fechado and k in RESULTADO):
                g.pop(k, None)
    estado.update(delta['topo']['set'])
    for k in delta['topo']['del']:
        estado.pop(k, None)
    feitos = estado.setdefault('days_done', [])
    feitos.extend(x for x in delta['days_done'] if x not in feitos)
    estado['usage'] = _uso(estado.get('usage') or {}, delta['usage'])
    erros = estado.setdefault('errors', [])
    erros.extend(e for e in delta['errors'] if e not in erros)
    estado['errors'] = erros[-50:]
    juntas.append(str(run_id))
    estado['recolhas'] = juntas[-GUARDAR:]
    return True


def pendentes(runs, estado, agora, horas):
    """Recolhas com sucesso no main, das últimas `horas`, que ainda não estão no estado; a mais antiga primeiro."""
    juntas = set(estado.get('recolhas') or [])
    out = []
    for r in runs or []:
        try:
            quando = dt.datetime.fromisoformat(str(r['created_at']).replace('Z', '+00:00'))
            if (r.get('conclusion') == 'success' and r.get('head_branch') == 'main' and str(int(r['id'])) not in juntas
                    and agora - quando <= dt.timedelta(hours=horas)):
                out.append((quando, str(int(r['id']))))
        except (KeyError, TypeError, ValueError):
            continue
    return [i for _, i in sorted(out)]


def ler(path):
    """Estado publicado. Ao contrário de load_state, um ficheiro ilegível ou sem jogos é um erro, não um recomeço."""
    s = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(s, dict) or not isinstance(s.get('games'), dict) or not s['games']:
        raise ValueError('estado sem jogos')
    return s


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('acao', choices=('pendentes', 'aplicar'))
    cli.add_argument('--state', required=True)
    cli.add_argument('--horas', type=float, default=168)
    cli.add_argument('entregas', nargs='*', help='ID=FICHEIRO')
    a = cli.parse_args(argv)
    estado = ler(a.state)
    if a.acao == 'pendentes':
        runs = json.load(sys.stdin).get('workflow_runs')
        print('\n'.join(pendentes(runs, estado, dt.datetime.now(dt.timezone.utc), a.horas)))
        return 0
    for item in a.entregas:
        run_id, path = item.split('=', 1)
        delta = json.loads(Path(path).read_text(encoding='utf-8'))
        novo = aplicar(estado, delta, run_id)
        print('recolha %s: %s (%d jogos mudados)' % (run_id, 'junta' if novo else 'já estava', len(delta['jogos'])))
    Path(a.state).write_text(json.dumps(estado, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
