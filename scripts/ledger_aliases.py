"""Fase 1, parte 0a — propõe aliases de equipas a partir dos pares fonte↔Pinnacle sem correspondência exata.

  python3 scripts/ledger_aliases.py     # escreve data/ledger/team_aliases.csv e data/ledger/team_aliases_evidencia.csv

Uma proposta só nasce quando TUDO se verifica (não há semelhança de texto em lado nenhum):
  - o pick não tem correspondência exata (data UTC + equipas normalizadas);
  - na mesma data há um único jogo Pinnacle que começa a ≤ 5 min do início do pick e em que UMA das equipas é igual
    depois de normalizar (mesma posição: casa com casa, fora com fora);
  - os marcadores de equipa (B, II, U19…, Women, Reserves) são os mesmos dos dois lados.
A outra equipa passa a alias: (nome_fonte, fonte, nome_canonico = nome Pinnacle). Se o mesmo nome da fonte apontar
para dois nomes Pinnacle diferentes, nenhum dos dois entra. Depois disto a correspondência continua EXATA: o alias
só troca o nome antes de comparar.
"""
import collections
import csv
import io
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import build_ledger as bl  # noqa: E402
from scangoal import report as rep  # noqa: E402
from scangoal.results_bsd import norm_team  # noqa: E402

MAX_KICKOFF_DIFF_MIN = 5
MARKERS = {'b', 'ii', 'iii', 'u17', 'u18', 'u19', 'u20', 'u21', 'u22', 'u23', 'women', 'w', 'reserves', 'reserve',
           'youth', 'academy', 'res'}
OUT = bl.LEDGER_DIR / 'team_aliases.csv'
EVIDENCE = bl.LEDGER_DIR / 'team_aliases_evidencia.csv'


def markers(name):
    return set(norm_team(name).split()) & MARKERS


def utc(s):
    return bl.utc(s)


def pinnacle_games(hist, live):
    out = {}
    for g in hist.get('games', {}).values():
        if g.get('status') == 'ok':
            out[('real', g['fixtureId'])] = (g['home'], g['away'], utc(g['kickoff']))
    for eid, g in (live.get('games') or {}).items():
        if g.get('status') == 'ok':
            out[('foto', eid)] = (g['home'], g['away'], utc(g['kickoff']))
    for eid, e in (live.get('events') or {}).items():
        out.setdefault(('foto', eid), (e['home'], e['away'], utc(e.get('starts'))))
    return out


def source_picks(report, fp, fo):
    """-> [(fonte, casa, fora, início UTC)] dos picks que podem ter fecho Pinnacle (pré-jogo, desde 25/11)."""
    now = datetime.fromisoformat(report['generated_at_utc'])
    inputs = rep.load_bet_inputs(now)
    out = []
    for b in rep.build_bets(inputs.identified, strict=False, **inputs.bet_options):
        if (b.get('phase') == 'pre' and b.get('kickoff_utc') and len(b.get('teams') or []) == 2
                and b['date_utc'][:10] >= bl.PINNACLE_FROM):
            out.append(('scangoal', b['teams'][0], b['teams'][1], utc(b['kickoff_utc'])))
    for p in fp['picks']:
        if p['sent_utc'][:10] >= bl.PINNACLE_FROM:
            out.append(('scangoal', p['home'], p['away'], utc(p['kickoff_utc'])))
    for p in fo['picks']:
        home, _, away = p['jogo'].partition(' — ')
        out.append(('bsd', home, away, utc(p['inicio'])))
    return out


def propose(picks, games):
    by_day = collections.defaultdict(list)
    for ref, (h, a, k) in games.items():
        if k:
            by_day[k.date().isoformat()].append((ref, h, a, k))
    exact = {(k.date().isoformat(), norm_team(h), norm_team(a)) for h, a, k in games.values() if k}
    found = collections.defaultdict(set)          # (fonte, nome) -> {nome pinnacle}
    evidence = []
    seen = set()
    for fonte, h, a, k in picks:
        day = k.date().isoformat()
        if (day, norm_team(h), norm_team(a)) in exact or (fonte, h, a, day) in seen:
            continue
        seen.add((fonte, h, a, day))
        cands = {}
        for ref, ph, pa, pk in by_day.get(day, ()):
            if abs((pk - k).total_seconds()) > MAX_KICKOFF_DIFF_MIN * 60:
                continue
            same_home, same_away = norm_team(ph) == norm_team(h), norm_team(pa) == norm_team(a)
            if same_home != same_away:
                cands[(norm_team(ph), norm_team(pa))] = (ref, ph, pa, pk, same_home)
        if len(cands) != 1:
            continue
        ref, ph, pa, pk, same_home = next(iter(cands.values()))
        src, dst = (a, pa) if same_home else (h, ph)
        if markers(src) != markers(dst):
            continue
        found[(fonte, src)].add(dst)
        evidence.append({'nome_fonte': src, 'fonte': fonte, 'nome_canonico': dst, 'jogo_fonte': '%s — %s' % (h, a),
                         'jogo_pinnacle': '%s — %s' % (ph, pa), 'inicio_fonte': bl.iso(k), 'inicio_pinnacle': bl.iso(pk),
                         'pinnacle': '%s:%s' % ref})
    aliases, conflicts = [], []
    for (fonte, src), dsts in sorted(found.items()):
        if len({norm_team(d) for d in dsts}) == 1:
            aliases.append({'nome_fonte': src, 'fonte': fonte, 'nome_canonico': sorted(dsts)[0]})
        else:
            conflicts.append((fonte, src, sorted(dsts)))
    ok = {(r['fonte'], r['nome_fonte']) for r in aliases}
    evidence = sorted({json.dumps(e, sort_keys=True) for e in evidence if (e['fonte'], e['nome_fonte']) in ok})
    return aliases, [json.loads(e) for e in evidence], conflicts


def main():
    a = type('A', (), dict(report=None, pinnacle_estado=None, pinnacle=None, pinnapi_estado=None, pinnapi=None,
                           closes=None, fontes=str(bl.FONTES)))()
    raw, _ = bl.load_inputs(a)
    games = pinnacle_games(json.loads(raw['pinnacle_estado']), json.loads(raw['pinnapi_estado']))
    picks = source_picks(json.loads(raw['report']), json.loads(raw['quedas_p1p5.json']),
                         json.loads(raw['overs_favorito.json']))
    aliases, evidence, conflicts = propose(picks, games)
    cols = ['nome_fonte', 'fonte', 'nome_canonico']
    OUT.write_text(bl.to_csv(sorted(aliases, key=lambda r: (r['fonte'], r['nome_fonte'])), cols), encoding='utf-8')
    ecols = ['nome_fonte', 'fonte', 'nome_canonico', 'jogo_fonte', 'jogo_pinnacle', 'inicio_fonte', 'inicio_pinnacle',
             'pinnacle']
    EVIDENCE.write_text(bl.to_csv(sorted(evidence, key=lambda r: (r['fonte'], r['nome_fonte'], r['inicio_fonte'])),
                                  ecols), encoding='utf-8')
    print('aliases: %d; conflitos descartados: %d' % (len(aliases), len(conflicts)))
    for c in conflicts:
        print('CONFLITO', c)


if __name__ == '__main__':
    main()
