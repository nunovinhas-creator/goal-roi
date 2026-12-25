#!/usr/bin/env python3
"""Leitura única de jogos terminados: que linhas estavam abertas (e não suspensas) 2 h antes do início. Nunca escreve odds.

    oddspapi_leitura.py ler --jogos JOGOS --state ESTADO --out SAIDA     # o único passo com a chave
    oddspapi_leitura.py mostrar SAIDA                                    # sem a chave: o resultado em anotações da execução

Só /v4/historical-odds, que não gasta quota. O estado guardado diz a última odd activa às 2 h, mas não se a linha já estava
suspensa. A saída tem, por jogo, um bit por linha (aberta ou não), se a odd coincide com a guardada e minutos; nenhuma odd.
Fonte: OddsPapi. Casas: Pinnacle e 1xBet.
"""
import argparse
import base64
import json
import os
import sys
import zlib

import pinnacle_drops as pd

HORAS = 2
MAX_SEGUIDAS = 8
TETO = 9999                 # minutos
CASAS = (('pinnacle', 'mk'), (pd.SOFT_BOOK, 'x1'))


def linhas(mercado, oid):
    """[(minuto, odd, activa)] por ordem, com as linhas suspensas (que `pinnacle_drops.series` deita fora)."""
    out = []
    for rs in ((((mercado or {}).get('outcomes') or {}).get(oid) or {}).get('players') or {}).values():
        for r in rs or []:
            t = pd.utc(r.get('createdAt'))
            if t:
                p = r.get('price')
                out.append((t.timestamp() / 60, float(p) if p else 0.0, r.get('active', True) is not False))
    return sorted(out, key=lambda x: x[0])


def em(rows, t):
    antes = [r for r in rows if r[0] <= t]
    return antes[-1] if antes else None


def duracao(rows, t, odd):
    """Minutos seguidos, antes e depois de t, com a linha aberta e a odd igual ou melhor do que `odd`."""
    boa = [(r[0], r[2] and r[1] >= odd - 1e-9) for r in rows]
    antes, depois = [b for b in boa if b[0] <= t], [b for b in boa if b[0] > t]
    if not antes or not antes[-1][1]:
        return 0, 0
    ini = t
    for b in reversed(antes):
        if not b[1]:
            break
        ini = b[0]
    fim = next((b[0] for b in depois if not b[1]), t + HORAS * 60)
    return min(TETO, round(t - ini)), min(TETO, round(min(fim, t + HORAS * 60) - t))


def ficha(hist, catalogo, jogo, chave):
    """{'a': {casa: [linhas abertas às 2 h]}, 'ig': [iguais, comparadas], 'k': [aberta, antes, depois]} sem odds."""
    t = pd.utc(jogo['kickoff']).timestamp() / 60 - HORAS * 60
    out, iguais, comparadas, k = {}, 0, 0, [0, 0, 0]
    for casa, campo in CASAS:
        guardado, abertas = jogo.get(campo) or {}, []
        for mid, mercado in pd.book_markets(hist, casa).items():
            meta = catalogo.get(str(mid))
            for oid, lado in (meta or {}).get('outcomes', {}).items():
                nome = meta['prefix'] + '|' + lado
                rows = linhas(mercado, oid)
                u = em(rows, t)
                if not (u and u[2] and u[1] > 1):
                    continue
                abertas.append(nome)
                p2 = (guardado.get(nome) or {}).get('p2')
                if p2:
                    comparadas += 1
                    iguais += abs(p2 - u[1]) < 1e-6
                if campo == 'x1' and nome == chave and p2:
                    k = [1, *duracao(rows, t, p2)]
        out[campo] = sorted(abertas)
    return {'a': out, 'ig': [iguais, comparadas], 'k': k}


def ler(cliente, jogos, estado, log=print):
    out, falhas, seguidas = [], {}, 0
    for n, (fid, chave) in enumerate(jogos):
        try:
            hist = cliente.get('historical-odds', fixtureId=fid, bookmakers=pd.HIST_BOOKS)
            out.append([n, ficha(hist, estado['mk_catalog'], estado['games'][fid], chave)])
            seguidas = 0
        except (pd.ApiError, OSError, ValueError) as e:
            nome = str(e.status) if isinstance(e, pd.ApiError) else type(e).__name__
            falhas[nome] = falhas.get(nome, 0) + 1
            seguidas += 1
            if seguidas >= MAX_SEGUIDAS:
                log('parou: %d falhas seguidas' % seguidas)
                break
        if n % 50 == 49:
            log('%d de %d' % (n + 1, len(jogos)))
    return compactar(out, len(jogos), falhas)


def compactar(fichas, pedidos, falhas):
    nomes = {c: sorted({x for _, f in fichas for x in f['a'][c]}) for _, c in CASAS}
    pos = {c: {x: i for i, x in enumerate(v)} for c, v in nomes.items()}
    jogos = [[n, *('%x' % sum(1 << pos[c][x] for x in f['a'][c]) for _, c in CASAS), *f['ig'], *f['k']] for n, f in fichas]
    return {'pedidos': pedidos, 'falhas': falhas, 'linhas': nomes, 'jogos': jogos}


def anotacoes(dados, tamanho=3900):
    """O GitHub aceita 10 anotações por passo, com 4096 caracteres cada."""
    b = base64.b64encode(zlib.compress(json.dumps(dados, separators=(',', ':')).encode(), 9)).decode()
    partes = [b[i:i + tamanho] for i in range(0, len(b), tamanho)]
    if len(partes) > 10:
        raise SystemExit('resultado grande de mais: %d partes' % len(partes))
    return ['::notice title=leitura %d/%d::%s' % (i + 1, len(partes), p) for i, p in enumerate(partes)]


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('ler')
    for x in ('--jogos', '--state', '--out'):
        a.add_argument(x, required=True)
    sub.add_parser('mostrar').add_argument('saida')
    args = ap.parse_args()
    if args.cmd == 'mostrar':
        with open(args.saida, encoding='utf-8') as f:
            print('\n'.join(anotacoes(json.load(f))))
        return
    chave = os.environ.get('ODDSPAPI_API_KEY', '').strip()
    if not chave:
        sys.exit('sem chave')
    with open(args.jogos, encoding='utf-8') as f:
        jogos = json.load(f)['jogos']
    with open(args.state, encoding='utf-8') as f:
        estado = json.load(f)
    d = ler(pd.Client(chave, {}), jogos, estado)
    texto = json.dumps(d, separators=(',', ':'))
    if chave in texto:
        sys.exit('a chave apareceu na saída: nada gravado')
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write(texto)
    print('lidos %d de %d; falhas %s' % (len(d['jogos']), d['pedidos'], d['falhas']))
    if not d['jogos']:
        sys.exit('nenhum jogo lido')


if __name__ == '__main__':
    main()
