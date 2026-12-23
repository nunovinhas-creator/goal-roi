"""Cross-Market Lab: acompanhamento. Lê o estado público da recolha ao vivo e escreve o que o painel mostra.

    python3 cross_market/acompanhar.py --lab ESTADO.json --painel PAINEL.json PINNAPI_ESTADO.json [VERSAO_ANTIGA.json ...]

Só leitura dos dados de produção: não pede odds, não usa chaves, não envia mensagens e não aposta. Faz duas coisas:
1. Retrato dos jogos por começar: probabilidades sem margem, golos esperados, frescura das cotações e Echo.
2. Teste final das seis estratégias congeladas (protocolo.json), só com jogos desde `teste_final_desde`. O sinal fica gravado
   antes do início (`registado`); depois do início mede-se o CLV e, quando há resultado, o lucro.
As versões antigas (se a execução anterior foi há horas) servem para não perder jogos que a recolha já arrumou.
"""
import argparse
import bisect
import datetime as dt
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
sys.path.insert(0, str(AQUI.parent / 'scripts'))
import estrategias as es  # noqa: E402
import nucleo as n  # noqa: E402

JOVENS = re.compile(r'\bU ?-?\d\d\b|Youth|Reserve|Primavera|Junior', re.I)
LINHAS = (1.5, 2.0, 2.25, 2.5, 2.75, 3.0, 3.25, 3.5)
HORIZONTE_H, MAX_JOGOS, SERIE_H = 30, 150, 24


def iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def vazio(prot):
    return {'versao': 1, 'protocolo': prot['sha256'], 'desde': prot['teste_final_desde'], 'sinais': {}, 'abertos': {}, 'avaliados': {},
            'total_avaliados': 0, 'perdidos': 0, 'corridas': 0}


def percentil(tabela, x):
    return min(100, bisect.bisect_right(tabela, abs(x)) * 100 // len(tabela)) if tabela and x is not None else None


# ------------------------------------------------------------------ teste final
def seguir(lab, eventos, prot, agora):
    """Regista os sinais de cada jogo e, depois do início, mede-os. Um jogo medido não volta a ser tocado."""
    desde = n.ts(prot['teste_final_desde'])
    for eid, e in eventos.items():
        eid = str(eid)
        if not e.get('starts') or not e.get('mk') or eid in lab['avaliados'] or n.ts(e['starts']) < desde:
            continue
        j = n.Jogo(dict(e, event_id=eid))
        if not j.s:
            continue
        fechado = agora >= j.inicio
        novos = {s['e'] + '|' + eid: s for s in es.sinais(j, prot) if s['t'] <= agora}
        for k in [k for k in lab['sinais'] if k.endswith('|' + eid) and k not in novos]:
            del lab['sinais'][k]                           # a hora do jogo mudou e o sinal deixou de existir
        for k, s in novos.items():
            velho = lab['sinais'].get(k)
            igual = velho and all(velho[c] == s[c] for c in ('mercado', 'lado', 'odd'))
            linha = {'e': s['e'], 'jogo': eid, 'casa': j.casa, 'fora': j.fora, 'liga': j.liga, 'inicio': iso(j.inicio), 'hora': iso(s['t']),
                     'mercado': s['mercado'], 'lado': s['lado'], 'odd': s['odd'], 'p': round(s['p'], 4), 'previsto': round(s['previsto'], 3),
                     'idade': round(s['idade']), 'qualidade': s['qualidade'], 'registado': velho['registado'] if igual else iso(agora)}
            if fechado:
                m = es.medir(j, s)
                if m:
                    linha.update(clv=round(m['clv'], 2), mov=round(m['mov'], 2), fecho=m['fecho'])
                linha['antes'] = n.ts(linha['registado']) < j.inicio
            lab['sinais'][k] = linha
        if fechado:
            lab['avaliados'][eid] = iso(j.inicio)
            lab['total_avaliados'] += 1
            lab['abertos'].pop(eid, None)
        else:
            lab['abertos'][eid] = iso(j.inicio)


def arrumar(lab, eventos, agora):
    """Jogos que a recolha já apagou sem os termos medido: contam como perdidos e os seus sinais saem."""
    for eid, inicio in list(lab['abertos'].items()):
        if eid not in eventos and agora > n.ts(inicio) + 4 * 3600:
            del lab['abertos'][eid]
            lab['perdidos'] += 1
            for k in [k for k in lab['sinais'] if k.endswith('|' + eid)]:
                del lab['sinais'][k]
    for eid, inicio in list(lab['avaliados'].items()):
        if agora > n.ts(inicio) + 3 * 86400:               # a recolha guarda os eventos 3 h; 3 dias chegam
            del lab['avaliados'][eid]


def liquidar(lab, jogos):
    import markets as mk
    for s in lab['sinais'].values():
        if 'clv' not in s or 'golos' in s:
            continue
        g = jogos.get(s['jogo']) or jogos.get('pinnapi-' + s['jogo']) or {}
        if g.get('ft'):
            s['golos'] = list(g['ft'])
            s['fr'] = [g.get('ft_source'), g.get('ft_match')]
            if not JOVENS.search(' '.join(map(str, (s['liga'], s['casa'], s['fora'])))):
                s['pl'] = mk.settle('%s|%s' % (s['mercado'], s['lado']), s['odd'], *g['ft'])


# ------------------------------------------------------------------ retrato dos jogos por começar
def serie(j, mercado, t):
    """[[minuto, probabilidade em milésimas], ...] do 1.º lado do mercado, nas últimas 24 h; só quando muda."""
    horas = sorted({h for k in j.mercados[mercado].values() for h in j.s[k][0] if h <= t})
    corte, out = t - SERIE_H * 3600, []
    antes = [h for h in horas if h <= corte]
    for h in antes[-1:] + [h for h in horas if h > corte]:
        x = j.par(mercado, h)
        if x and (not out or out[-1][1] != round(1000 * x['p'])):
            out.append([round(max(h, corte) / 60), round(1000 * x['p'])])
    return out


def retrato(j, t, ref, prot):
    fam = {f: j.familia(f, t) for f in n.FAMILIAS}
    if not fam['tot']:
        return None
    quadro = {}
    for f, x in fam.items():
        if not x:
            continue
        m, b = x
        t0 = max(j.s[k][0][0] for k in j.mercados[m].values())
        a, r = j.par(m, t0) or b, j.par(m, t - 60 * n.JANELA)
        quadro[f] = {'m': m, 'p': round(b['p'], 4), 'p0': round(a['p'], 4), 'd120': round(100 * (b['p'] - r['p']), 2) if r else None,
                     'odds': b['odds'], 'idade': round(b['idade']), 'parada': round(b['parada']), 'n': b['n'], 's': serie(j, m, t)}
    linhas = []
    for L in LINHAS:
        m = 'tot|%g' % L
        b = j.par(m, t)
        if b:
            t0 = max(j.s[k][0][0] for k in j.mercados[m].values())
            linhas.append([L, round(b['p'], 4), round((j.par(m, t0) or b)['p'], 4), round(b['parada']), b['n']])
    e = n.expectativas(j, t)
    hist = []
    for h in (24, 12, 8, 6, 4, 3, 2, 1, 0):
        x = n.expectativas(j, t - 3600 * h) if min(v[0][0] for v in j.s.values()) <= t - 3600 * h else None
        if x and x.get('total'):
            hist.append([h, round(x['total'], 2), x.get('casa') and round(x['casa'], 2), x.get('fora') and round(x['fora'], 2)])
    dev = e['desvio'] - prot['mediana_desvio'] if e.get('desvio') is not None else None
    eco = n.eco(j, t)
    y = None
    if eco:
        est = prot['estrategias']['E']
        y = es.previsao({'x_golos': eco['golos'], 'x_res': eco['resultado'], 'idade': 0}, est)
    return {'id': j.id, 'casa': j.casa, 'fora': j.fora, 'liga': j.liga, 'inicio': iso(j.inicio), 'fam': quadro, 'linhas': linhas,
            'golos': {k: round(v, 2) for k, v in e.items() if v is not None and k != 'desvio'}, 'hist': hist,
            'over': [round(n.prob_over(e['total'], L), 4) for L in (1.5, 2.5, 3.5)],
            'desvio': None if dev is None else round(dev, 1), 'desvio_pct': percentil(ref.get('desvio'), dev),
            'eco': eco and {'nota': percentil(ref.get('eco'), y), 'golos': round(eco['golos'], 2), 'resultado': round(eco['resultado'], 2),
                            'proprio': round(eco['proprio'], 2), 'concordam': eco['concordam'],
                            'avanco': None if eco['avanco'] is None else round(eco['avanco'])},
            'fresc': n.frescura(j, t)}


def resumo(sinais):
    m = [s for s in sinais if 'clv' in s]
    r = [s['pl'] for s in m if s.get('pl') is not None]
    media = lambda v: round(sum(v) / len(v), 2) if v else None
    return {'sinais': len(sinais), 'medidos': len(m), 'clv': media([s['clv'] for s in m]), 'mov': media([s['mov'] for s in m]),
            'antes': sum(bool(s.get('antes')) for s in m), 'com_resultado': len(r), 'roi': media([100 * x for x in r]), 'lucro': round(sum(r), 2)}


def painel(lab, estado, prot, ref, agora):
    jogos, visto = [], None
    ev = sorted((e for e in estado['events'].values() if e.get('starts') and e.get('mk')), key=lambda e: e['starts'])
    for e in ev:
        if e.get('last_seen'):
            visto = max(visto or '', e['last_seen'])
        if agora < n.ts(e['starts']) <= agora + HORIZONTE_H * 3600 and len(jogos) < MAX_JOGOS:
            j = n.Jogo(e, visto=True)
            x = retrato(j, agora, ref, prot) if j.s else None
            if x:
                jogos.append(x)
    s = sorted(lab['sinais'].values(), key=lambda s: (s['inicio'], s['jogo'], s['e']), reverse=True)
    return {'versao': 1, 'gerado': iso(agora), 'odds_ate': visto, 'fonte': estado.get('fonte'), 'protocolo': prot['sha256'],
            'jogos': jogos, 'teste': {'desde': prot['teste_final_desde'], 'avaliados': lab['total_avaliados'], 'perdidos': lab['perdidos'],
                                      'estrategias': {k: resumo([x for x in s if x['e'] == k]) for k in prot['estrategias']}, 'sinais': s}}


def escrever(caminho, dados):
    Path(caminho).write_text(json.dumps(dados, ensure_ascii=False, separators=(',', ':')), encoding='utf-8')


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('estados', nargs='+', help='o mais recente primeiro')
    cli.add_argument('--lab', required=True)
    cli.add_argument('--painel', required=True)
    cli.add_argument('--agora')
    a = cli.parse_args(argv)
    prot, ref = es.protocolo(), json.loads((AQUI / 'referencia.json').read_text(encoding='utf-8'))
    agora = n.ts(a.agora) if a.agora else dt.datetime.now(dt.timezone.utc).timestamp()
    lab = json.loads(Path(a.lab).read_text(encoding='utf-8')) if Path(a.lab).is_file() and Path(a.lab).stat().st_size else vazio(prot)
    if lab['protocolo'] != prot['sha256']:
        print('::error::o protocolo mudou a meio do teste (%s -> %s): não se misturam regras' % (lab['protocolo'][:12], prot['sha256'][:12]))
        return 1
    estados = [json.loads(Path(p).read_text(encoding='utf-8')) for p in a.estados]
    if not isinstance(estados[0].get('events'), dict) or not isinstance(estados[0].get('games'), dict):
        print('::error::estado da recolha sem jogos')
        return 1
    for x in estados:                                      # o mais recente ganha; os antigos só trazem jogos que já saíram
        seguir(lab, {k: e for k, e in x['events'].items() if x is estados[0] or k not in estados[0]['events']}, prot, agora)
    arrumar(lab, estados[0]['events'], agora)
    liquidar(lab, estados[0]['games'])
    lab['corridas'] += 1
    lab['ultima'] = iso(agora)
    p = painel(lab, estados[0], prot, ref, agora)
    escrever(a.lab, lab)
    escrever(a.painel, p)
    print('jogos no painel %d; teste final: %d avaliados, %d perdidos, %d sinais' % (
        len(p['jogos']), lab['total_avaliados'], lab['perdidos'], len(lab['sinais'])))
    return 0


if __name__ == '__main__':
    sys.exit(main())
