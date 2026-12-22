"""Cross-Market Lab — análise do piloto OddsPapi. Só imprime contagens e estatísticas agregadas (nunca séries nem odds por jogo).

    python3 cross_market/oddspapi_analise.py piloto.json.gz cross-market-series-2026-12-22.jsonl.gz

Perguntas: há dados? o que é cada linha? o que significa createdAt? que cobertura existe em cada momento? uma odd que a
recolha própria deixou de ver mudar estava parada, tinha mudado ou tinha sido retirada? dá para saber quem mexe primeiro?
Só usa odds anteriores à hora marcada. Não usa resultados.
"""
import bisect
import collections
import datetime as dt
import gzip
import json
import statistics as S
import sys
from pathlib import Path

C = collections.Counter
FAM = ('tot', 'tt_home', 'tt_away', 'ml', 'ah')
LADOS = {'tot': ('over', 'under'), 'tt_home': ('over', 'under'), 'tt_away': ('over', 'under'), 'ah': ('home', 'away'),
         'ml': ('home', 'draw', 'away')}
MOMENTOS = (360, 240, 120, 60, 30)
AQUI = Path(__file__).resolve().parent


def seg(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()


def familia(k):
    p = k.split('|')
    return 'tt_' + p[1] if p[0] == 'tt' else p[0]


def mercado(k):
    return k.rsplit('|', 1)[0]


def q(v, *ps):
    v = sorted(v)
    return [round(v[min(len(v) - 1, int(p * len(v)))], 2) for p in ps] if v else None


def pct(a, b):
    return round(100 * a / b, 1) if b else None


def igual(a, b):
    return abs(a - b) <= 0.003 + 0.0015 * b      # a pinnapi dá 4 casas decimais, a OddsPapi 3


class Serie:
    """Estado de uma selecção no tempo: em cada instante vale a última linha com createdAt <= t."""
    def __init__(self, rows):
        self.r = [(seg(a), p, li, bool(ac)) for a, p, li, ac in rows if a and p]
        self.r.sort(key=lambda x: x[0])
        self.t = [x[0] for x in self.r]

    def em(self, t):
        i = bisect.bisect_right(self.t, t) - 1
        return self.r[i] if i >= 0 else None

    def desde(self, t):
        """Início do período com o preço actual em `t` (para trás, enquanto o preço é o mesmo)."""
        i = bisect.bisect_right(self.t, t) - 1
        while i > 0 and self.r[i - 1][1] == self.r[i][1]:
            i -= 1
        return self.r[i][0]


def activos(sx, m, t):
    """Probabilidades sem margem do mercado `m` em `t`, só se todos os lados estiverem activos."""
    lados = LADOS[familia(m + '|x')]
    v = []
    for lado in lados:
        s = sx.get(m + '|' + lado)
        e = s.em(t) if s else None
        if not e or not e[3] or e[1] <= 1:
            return None
        v.append(1 / e[1])
    return [x / sum(v) for x in v]


def main(piloto, series):
    P = json.load(gzip.open(piloto, 'rt', encoding='utf-8'))
    info = {j['fixtureId']: j for j in json.loads((AQUI / 'piloto_jogos.json').read_text(encoding='utf-8'))['jogos']}
    quer = {j['pinnapi'] for j in info.values() if j['pinnapi']}
    prop = {}
    for ln in gzip.open(series, 'rt', encoding='utf-8'):
        e = json.loads(ln)
        if e['event_id'] in quer:
            prop[e['event_id']] = e
    out = lambda nome, v: print('ANALISE %s %s' % (nome, json.dumps(v, ensure_ascii=False)))
    ok = [r for r in P['jogos'] if r['estado'] == 'ok']
    out('resumo', {'jogos': len(P['jogos']), 'ok': len(ok), 'motivo': P['motivo'], 'pedidos': [P['pedidos_antes'], P['pedidos_depois']],
                   'estratos': C(info[r['fixtureId']]['estrato'] for r in ok), 'campos': sorted({c for r in ok for c in r['campos']}),
                   'topo': sorted({c for r in ok for c in r['topo']}), 'segundos': q([r['segundos'] for r in ok], .5, .95),
                   'mercados_na_resposta': q([r['mercados_total'] for r in ok], .1, .5, .9)})
    tipo, sufixo, micro, n_ini, n_fim, ant = C(), C(), C(), [], [], []
    rep_gap, chg_gap, pre_rows, mud_rows = [], [], [], []
    cob = {d: C() for d in MOMENTOS}
    com_todos, est5 = 0, C()
    fam_jogo, lin_jogo = C(), collections.defaultdict(list)
    lim, act = collections.defaultdict(list), collections.defaultdict(C)
    clus_fam, clus_dist, clus_span = C(), [], []
    prim, prim_gap = C(), []
    lag, casos = [], C()
    verdade, parada = collections.defaultdict(C), collections.defaultdict(C)
    fecho, verd_ini = C(), C()
    controlo, princ, difs, dur = C(), collections.defaultdict(C), collections.defaultdict(list), collections.defaultdict(list)
    for r in ok:
        j = info[r['fixtureId']]
        real = seg(j['inicio_oddspapi'])
        ko = seg(j['inicio_marcado']) if j['inicio_marcado'] else (real // 300) * 300
        sx = {k: Serie(v) for k, v in r['mk'].items()}
        fams = collections.defaultdict(set)
        for k in sx:
            fams[familia(k)].add(mercado(k))
        comp = {f: [m for m in ms if all(m + '|' + x in sx for x in LADOS[f])] for f, ms in fams.items()}
        for f in FAM:
            fam_jogo[f] += bool(comp.get(f))
            lin_jogo[f].append(len(comp.get(f, [])))
        todos = [t for s in sx.values() for t in s.t]
        n_ini.append((ko - min(todos)) / 3600)
        n_fim.append((max(todos) - ko) / 60)
        ant.append((real - ko) / 60)
        pre = mud = 0
        for k, raw in r['mk'].items():
            for x in raw[:3]:
                sufixo[str(x[0])[-6:] if '+' in str(x[0]) else str(x[0])[-1:]] += 1
                micro['com fracção de segundo' if '.' in str(x[0]) else 'sem fracção'] += 1
            s = sx[k].r
            for a, b in zip(s, s[1:]):
                if b[0] >= ko:
                    break
                pre += 1
                d = (a[1] != b[1], a[2] != b[2], a[3] != b[3])
                nome = '+'.join(n for n, z in zip(('odd', 'limite', 'activo'), d) if z) or 'nada muda'
                tipo[nome] += 1
                (chg_gap if d[0] else rep_gap if not any(d) else []).append(b[0] - a[0])
                mud += d[0]
        pre_rows.append(pre)
        mud_rows.append(mud)
        # cobertura efectiva: mercado com todos os lados activos nesse instante, deste jogo
        bons = 0
        for d in MOMENTOS:
            t = ko - d * 60
            tem = [f for f in FAM if any(activos(sx, m, t) for m in comp.get(f, []))]
            for f in tem:
                cob[d][f] += 1
            cob[d]['5 famílias'] += len(tem) == 5
            bons += len(tem) == 5
            for k, s in sx.items():
                e = s.em(t)
                act[(d, familia(k))]['activa' if e and e[3] else 'inactiva' if e else 'ainda sem registo'] += 1
        com_todos += bons == 5
        est5[j['estrato']] += bons == 5
        # quanto dura uma inactividade nas últimas 24 h: suspensão que volta ou retirada até ao início
        for k, s in sx.items():
            ini = None
            for x in s.r:
                if x[0] >= ko:
                    break
                if x[0] < ko - 86400:
                    continue
                if not x[3] and ini is None:
                    ini = x[0]
                elif x[3] and ini is not None:
                    dur['volta'].append((x[0] - ini) / 60)
                    ini = None
            if ini is not None:
                dur['até ao início'].append((ko - ini) / 60)
        # limite de aposta na linha mais equilibrada
        for d in (360, 60, 1):
            for f in FAM:
                c = [(abs(p[0] - .5), m) for m in comp.get(f, []) for p in [activos(sx, m, ko - d * 60)] if p]
                if c:
                    m = min(c)[1]
                    lim[('principal' if 'principal' in j['estrato'] else 'resto', f, d)].append(sx[m + '|' + LADOS[f][0]].em(ko - d * 60)[2])
        # rajadas: mudanças de odd nas últimas 6 h, agrupadas quando distam <= 1 s
        ev = sorted((b[0], familia(k)) for k, s in sx.items() for a, b in zip(s.r, s.r[1:]) if a[1] != b[1] and ko - 21600 <= b[0] < ko)
        g = []
        for x in ev + [(1e18, None)]:
            if g and x[0] - g[-1][0] > 1:
                clus_fam[len({y[1] for y in g})] += 1
                clus_dist.append(len({y[0] for y in g}))
                clus_span.append(g[-1][0] - g[0][0])
                g = []
            g.append(x)
        # quem mexe primeiro: 2 pp face ao valor das 6 h, na linha mais equilibrada de cada família
        t6, quando = ko - 21600, {}
        for f in FAM:
            c = [(abs(p[0] - .5), m, p) for m in comp.get(f, []) for p in [activos(sx, m, t6)] if p]
            if not c:
                continue
            _, m, p6 = min(c, key=lambda z: z[0])
            for t in sorted({t for lado in LADOS[f] for t in sx[m + '|' + lado].t if t6 < t < ko}):
                p = activos(sx, m, t)
                if p and max(abs(a - b) for a, b in zip(p, p6)) >= .02:
                    quando[f] = t
                    break
        if len(quando) >= 2:
            v = sorted(quando.values())
            prim['jogos'] += 1
            prim_gap.append(v[1] - v[0])
            for lim_s in (0, 1, 5, 60, 1200):
                prim['empate <= %d s' % lim_s] += v[1] - v[0] <= lim_s
            go = [quando[f] for f in ('tot', 'tt_home', 'tt_away') if f in quando]
            re = [quando[f] for f in ('ml', 'ah') if f in quando]
            if go and re:
                prim['blocos: jogos'] += 1
                for lim_s in (1, 60, 1200):
                    prim['blocos: empate <= %d s' % lim_s] += abs(min(go) - min(re)) <= lim_s
        # confronto com a recolha própria
        e = prop.get(j['pinnapi'])
        if not e:
            continue
        visto = sorted({seg(a) for rows in e['mk'].values() for a, _ in rows if seg(a) < ko})   # instantes em que ESTE jogo foi visto
        # linha principal de cada família no último instante em que o jogo foi visto antes de cada momento
        own = collections.defaultdict(dict)
        for k, rows in e['mk'].items():
            own[mercado(k)][k.rsplit('|', 1)[1]] = [(seg(a), o) for a, o in rows if seg(a) < ko]
        for d in MOMENTOS + (0,):
            t = ko - d * 60 - (d == 0)
            i = bisect.bisect_right(visto, t) - 1
            if i < 0:
                continue
            g = visto[i]
            for f in FAM:
                c = []
                for m, ld in own.items():
                    if familia(m + '|x') != f or set(ld) != set(LADOS[f]):
                        continue
                    v = [[x for x in ld[z] if x[0] <= g] for z in LADOS[f]]
                    if all(v):
                        pr = [1 / x[-1][1] for x in v]
                        c.append((abs(pr[0] / sum(pr) - .5), m, [x / sum(pr) for x in pr], max(x[-1][0] for x in v)))
                if not c:
                    continue
                _, m, po, mudou = min(c)
                pa = activos(sx, m, g)
                nome = 'mudou agora' if mudou == g else 'não mudou'
                princ[(f, nome)]['sem mercado activo' if pa is None else 'igual (<= 0,1 pp)' if max(abs(a - b) for a, b in zip(pa, po)) <= .001 else 'diferente'] += 1
                if d == 0 and activos(sx, m, ko - 1):
                    difs[f].append(100 * max(abs(a - b) for a, b in zip(activos(sx, m, ko - 1), po)))
        for k, rows in e['mk'].items():
            s = sx.get(k)
            rr = [(seg(a), o) for a, o in rows if seg(a) < ko]
            if s is None:
                casos['selecção só na recolha própria'] += 1
                continue
            casos['selecção nas duas'] += 1
            for a, _ in rr[1:]:                            # a recolha própria prova que a odd estava à venda neste instante
                x = s.em(a)
                controlo['activa' if x and x[3] else 'inactiva' if x else 'sem registo'] += 1
            for a, b in zip(rr, rr[1:]):
                x = s.em(b[0])
                if x and igual(x[1], b[1]):
                    lag.append(b[0] - s.desde(b[0]))
                    casos['mudança: OddsPapi já a tinha'] += 1
                else:
                    i = bisect.bisect_right(s.t, b[0])
                    dep = next((y[0] for y in s.r[i:] if y[0] <= b[0] + 1800 and igual(y[1], b[1])), None)
                    casos['mudança: OddsPapi só depois (<= 30 min)' if dep else 'mudança: OddsPapi nunca a teve'] += 1
            for d in MOMENTOS:
                t = ko - d * 60
                v = [x for x in rr if x[0] <= t]
                if not v:
                    continue
                idade = (t - v[-1][0]) / 60
                cl = '<=30' if idade <= 30 else '30-60' if idade <= 60 else '60-120' if idade <= 120 else '120-360' if idade <= 360 else '>360'
                x = s.em(t)
                verdade[cl]['sem registo' if not x else 'retirada ou suspensa' if not x[3] else 'inalterada' if igual(x[1], v[-1][1]) else 'tinha mudado'] += 1
                # no último instante em que este jogo foi visto antes do momento, a odd que não mudou estava parada ou retirada?
                g = visto[bisect.bisect_right(visto, t) - 1]
                if v[-1][0] < g:
                    x, h = s.em(g), (g - v[-1][0]) / 60
                    cl = '<=60' if h <= 60 else '60-240' if h <= 240 else '>240'
                    parada[(d, cl)]['sem registo' if not x else 'retirada ou suspensa' if not x[3] else 'inalterada' if igual(x[1], v[-1][1]) else 'tinha mudado'] += 1
                    parada['total']['sem registo' if not x else 'retirada ou suspensa' if not x[3] else 'inalterada' if igual(x[1], v[-1][1]) else 'tinha mudado'] += 1
            if rr:
                x, y = s.em(ko - 1), s.em(real - 1)
                fecho['igual' if x and igual(x[1], rr[-1][1]) else 'diferente'] += 1
                if x and y:
                    verd_ini['fecho igual à hora marcada e à real' if x[1] == y[1] else 'fecho muda entre a hora marcada e a real'] += 1
    out('timestamps', {'sufixo': sufixo, 'fracção': micro, 'primeira linha, h antes do início (p10,p50,p90)': q(n_ini, .1, .5, .9),
                       'última linha, min depois do início (p10,p50,p90)': q(n_fim, .1, .5, .9),
                       'início real - marcado, min (p10,p50,p90)': q(ant, .1, .5, .9)})
    out('tipos_de_linha', {'pré-jogo': sum(tipo.values()), '%': {k: pct(v, sum(tipo.values())) for k, v in tipo.most_common()},
                           'linhas por jogo (p10,p50,p90)': q(pre_rows, .1, .5, .9), 'mudanças de odd por jogo': q(mud_rows, .1, .5, .9),
                           's entre mudanças de odd (p10,p50,p90)': q(chg_gap, .1, .5, .9), 's até uma repetição sem mudança (p10,p50,p90)': q(rep_gap, .1, .5, .9)})
    out('familias', {'% jogos com mercado completo': {f: pct(fam_jogo[f], len(ok)) for f in FAM}, 'linhas por jogo (p10,p50,p90)': {f: q(lin_jogo[f], .1, .5, .9) for f in FAM}})
    out('cobertura', {d: {k: pct(v, len(ok)) for k, v in c.items()} for d, c in cob.items()})
    out('cobertura_todos', {'jogos com as 5 famílias nos 5 momentos': com_todos, 'de': len(ok), 'por estrato': est5})
    out('selecoes', {'%s %s' % k: v for k, v in sorted(act.items(), key=str)})
    out('limites', {'%s %s %d min' % k: {'n': len(v), 'com limite': sum(x is not None for x in v), 'mediana': S.median([x for x in v if x is not None] or [0])} for k, v in sorted(lim.items(), key=str)})
    n = sum(clus_fam.values())
    out('rajadas', {'n': n, '% por nº de famílias': {k: pct(v, n) for k, v in sorted(clus_fam.items())}, 'horas distintas na rajada (p50,p90)': q(clus_dist, .5, .9),
                    'duração s (p50,p90,p99)': q(clus_span, .5, .9, .99)})
    out('primeiro', dict(prim, **{'s entre 1.º e 2.º (p10,p25,p50,p75,p90)': q(prim_gap, .1, .25, .5, .75, .9)}))
    out('confronto', {'casos': casos, 'atraso da recolha própria, s (p10,p50,p90,p99)': q(lag, .1, .5, .9, .99),
                      '% atraso <= 20,5 min': pct(sum(x <= 1230 for x in lag), len(lag))})
    out('verdade_por_idade', {k: dict(v, n=sum(v.values()), **{'% inalterada': pct(v['inalterada'], sum(v.values()))}) for k, v in sorted(verdade.items())})
    out('odd_que_nao_mudou', {str(k): dict(v) for k, v in sorted(parada.items(), key=str)})
    out('controlo_active', dict(controlo, **{'% activa': pct(controlo['activa'], sum(controlo.values()))}))
    out('linha_principal', {'%s, %s' % k: v for k, v in sorted(princ.items())})
    out('inactividade_min', {k: {'n': len(v), 'p10,p50,p90': q(v, .1, .5, .9)} for k, v in dur.items()})
    out('fecho_dif_pp', {f: {'n': len(v), 'p50,p90': q(v, .5, .9)} for f, v in difs.items()})
    out('fecho', {'recolha própria vs OddsPapi na hora marcada': fecho, 'hora marcada vs real': verd_ini})


if __name__ == '__main__':
    main(*sys.argv[1:3])
