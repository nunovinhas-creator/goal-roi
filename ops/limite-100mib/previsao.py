"""Prova 4: tamanho previsto. Uso: previsao.py PASTA_COM_OS_FICHEIROS_PUBLICADOS_EM_22-12

Central: jogos por dia e bytes por jogo medidos. Alto: OddsPapi com 250 jogos todos os dias (o máximo da recolha) e
pinnapi com a semana mais cheia já vista. Não conta com pausas de campeonatos nem com mudanças nas ligas seguidas.
"""
import collections
import datetime as dt
import json
import sys
from pathlib import Path

import estado_partes as ep

D, HOJE = Path(sys.argv[1]), dt.date(2026, 12, 22)
MIB = 2**20
tam = lambda o: len(ep.compacto(o))
dia = dt.date.fromisoformat


def por_dia(s):
    d = collections.defaultdict(lambda: [0, 0])
    for k, g in s['games'].items():
        d[g['kickoff'][:10]][0] += 1
        d[g['kickoff'][:10]][1] += tam(g) + len(k) + 4
    return d


odds, api = (json.loads((D/n).read_bytes()) for n in ep.ESTADOS)
o, a = por_dia(odds), por_dia(api)
f = collections.defaultdict(lambda: [0, 0])
for ln in (D/ep.ARQUIVO).read_bytes().split(b'\n')[:-1]:
    f[ln[16:26].decode()][0] += 1
    f[ln[16:26].decode()][1] += len(ln) + 1

# OddsPapi: um dia de jogos por dia de calendário, desde 01/11 (início da recolha para trás); recolhe até 4 dias por dia
cheios = [k for k in o if '2026-11-09' <= k <= '2026-12-17']
o_med = sum(o[k][1] for k in cheios)/len(cheios)
o_max = 250*max(o[k][1]/o[k][0] for k in cheios if o[k][0] > 200)
o_resto = tam(odds) - sum(v[1] for v in o.values())
# pinnapi: semanas completas 8-14/12 e 15-21/12
sem = lambda d, ini: sum(d[(dia(ini) + dt.timedelta(days=i)).isoformat()][1] for i in range(7))/7
a_med, a_max = (sem(a, '2026-12-08') + sem(a, '2026-12-15'))/2, max(sem(a, '2026-12-13'), sem(a, '2026-12-15'))
f_b = f['2026-12-22'][1]/f['2026-12-22'][0]                      # linhas maiores desde a #248 (last_seen)
f_med = sum(f[(dia('2026-12-15') + dt.timedelta(days=i)).isoformat()][0] for i in range(7))/7*f_b
# escolhas do cérebro e do pensador: crescem sempre; o resto do topo tem limite (drops_archive: 7 dias)
picks = len(ep.compacto(api['brain'])) + len(ep.compacto(api['thinker']))
p_med = picks/max(1, (HOJE - dia('2026-12-08')).days)
a_resto = tam(api) - sum(v[1] for v in a.values())


def odds_em(d, r):
    return o_resto + sum(v[1] for v in o.values()) + max(0, (d - dia('2026-11-01')).days - len(cheios))*r


def odds_no_calendario(d, r):
    """Até a recolha apanhar o calendário: a quota de Dezembro acabou, nada até 01/01; depois 4 dias de jogos por dia.

    Em atraso: 01 a 08/11 (8 dias, ainda por recolher) e de 18/12 até à véspera de `d`."""
    atraso = 8 + (d - dia('2026-12-18')).days
    return o_resto + sum(v[1] for v in o.values()) + r*min(max(0, 4*(d - dia('2026-12-31')).days), atraso)


def api_em(d, r):
    return a_resto + sum(v[1] for v in a.values()) + (d - HOJE).days*(r + p_med)


def fechos_em(d, r):
    return sum(v[1] for v in f.values()) + (d - HOJE).days*r


print('ritmos por dia: OddsPapi %.2f MB (alto %.2f), pinnapi %.2f + %.2f de escolhas (alto %.2f), fechos %.2f MB' % (
    o_med/1e6, o_max/1e6, a_med/1e6, p_med/1e6, a_max/1e6, f_med/1e6))
print('%-22s %8s %16s %16s   %s' % ('MiB', '22/12/26', '22/03/27', '22/12/27', '95 MiB (barreira) | 100 MiB (GitHub)'))
for nome, fn, m, x in (('pinnacle_estado.json', odds_em, o_med, o_max), ('pinnapi_estado.json', api_em, a_med, a_max),
                       ('closes_archive.jsonl', fechos_em, f_med, f_med*a_max/a_med)):
    v = [fn(d, r)/MIB for d in (dia('2027-03-22'), dia('2027-12-22')) for r in (m, x)]
    quando = lambda mib, r: next(d for d in (HOJE + dt.timedelta(days=i) for i in range(1, 999))
                                 if (odds_no_calendario if fn is odds_em else fn)(d, r) > mib*MIB)
    lim = ' | '.join('%s a %s' % tuple(quando(mib, r).strftime('%d/%m') for r in (x, m)) for mib in (95, 100))
    print('%-22s %8.0f %7.0f a %5.0f %7.0f a %6.0f   %s' % (nome, (D/nome).stat().st_size/MIB, v[0], v[1], v[2], v[3], lim))
print('maior dia de jogos: OddsPapi %.1f MiB, pinnapi %.1f MiB; maior dia de fechos %.1f MiB; maior topo %.1f MiB' % (
    max(v[1] for v in o.values())/MIB, max(v[1] for v in a.values())/MIB, max(v[1] for v in f.values())/MIB, tam(api['drops_archive'])/MIB))
print('brain.json %.0f MiB e thinker.json %.0f MiB em 22/12/27' % tuple((tam(api[k])*(1 + 365/14))/MIB for k in ('brain', 'thinker')))
for n, dias, tot in (('pinnacle_hist.json', len(cheios), (dia('2027-12-22') - dia('2026-11-01')).days), ('pinnapi_hist.json', 14, 14 + 365)):
    b = (D/n).stat().st_size
    print('%s (lido pelo telemóvel no Backtest): %.1f MiB hoje, %.0f em 22/03/27, %.0f em 22/12/27' % (n, b/MIB, b/dias*(tot - 275)/MIB, b/dias*tot/MIB))
