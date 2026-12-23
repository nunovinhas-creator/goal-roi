"""Fase 0 — registo único de picks (ledger) e reconciliação com o dashboard.

  python3 scripts/build_ledger.py            # escreve data/ledger/picks_ledger.csv e data/ledger/reconciliacao.csv

Uma linha por pick. Famílias (decisão do Nuno, 13/12/2026):
  ScanGoal (9 tipos, dashboard principal), regras R1/R2/R3/RC + controlo B0 (pinnacle-dados), pensador e cérebro em
  modo acerto e Condição A (pinnapi-dados), e as eliminadas Quedas P1–P5 e Overs — favorito forte (congeladas em
  data/ledger/fontes/ por scripts/ledger_freeze_eliminated.py).

Invariante: nenhum erro parece sucesso. Dados em falta ficam vazios com uma flag; nunca se imputam nem estimam.
  - odd_tomada: a odd do sinal (ScanGoal: a anunciada pelo bot, nunca uma edição posterior).
  - clv_pct = odd_tomada / odd_justa_fecho − 1, só com o fecho Pinnacle de TODOS os resultados do mercado
    (normalização simples, metodo_margem = basic). Sem isso: vazio + flag.
  - Sinais ScanGoal: Pinnacle só por correspondência exata (data UTC do início + equipas normalizadas + mercado + linha);
    antes de 25/11 não há Pinnacle (flag sem_pinnacle). Sem correspondência fuzzy.
  - fecho_tipo: real (OddsPapi, pinnacle-dados) | ultima_foto (pinnapi-dados); min_antes_ko quando a hora é conhecida.
  - resultado (ScanGoal): só fonte independente (BSD/Highlightly). O resultado do dashboard e a marca ✅/❌ do bot
    ficam em colunas à parte.
  - Picks pendentes: resultado = pendente e em_metricas = nao.

Reconciliação: por estratégia, n, vitórias, ROI e CLV médio do ledger contra os valores que o dashboard mostra.
n e vitórias exatos; ROI e CLV a ±0,01. Qualquer diferença não explicada -> código de saída 1.
"""
import argparse
import csv
import hashlib
import io
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import estado_partes as ep  # noqa: E402
import markets as mkt  # noqa: E402
import pinnacle_drops as pdr  # noqa: E402
from scangoal import report as rep  # noqa: E402
from scangoal.parser import selection_1x2  # noqa: E402
from scangoal.results_bsd import norm_team  # noqa: E402

LEDGER_DIR = ROOT / 'data' / 'ledger'
ALIASES = LEDGER_DIR / 'team_aliases.csv'   # (nome_fonte, fonte, nome_canonico): troca o nome antes da comparação exata
FONTES = LEDGER_DIR / 'fontes'
PINNACLE_FROM = '2026-11-25'          # antes disto não há odds da Pinnacle guardadas
METHOD = 'basic'
TOL = 0.01

COLUMNS = ['pick_id', 'ts_sinal', 'data_jogo', 'liga', 'jogo', 'estrategia', 'estado_estrategia', 'mercado', 'seleccao',
           'casa', 'odd_tomada', 'odd_fecho_pinnacle', 'odds_fecho_mercado_completo', 'odd_justa_fecho', 'metodo_margem',
           'clv_pct', 'resultado', 'stake', 'lucro', 'flags',
           # colunas adicionais (decisões de 13/12)
           'familia', 'padrao', 'nivel', 'telegram', 'chave_pinnacle', 'fecho_tipo', 'min_antes_ko', 'match_pinnacle',
           'fonte_resultado', 'resultado_dashboard', 'lucro_dashboard', 'fonte_dashboard', 'marca_bot', 'em_metricas']

ACTIVE, ELIMINATED = 'ativa', 'eliminada'
BOOK = {'BETFAIR': 'Betfair', 'STAKE_LOAD': 'Stake', 'POLYMARKET': 'Polymarket'}
SIDES = {'ml': ('home', 'draw', 'away'), 'ah': ('home', 'away'), 'tot': ('over', 'under'), 'tt': ('over', 'under')}
INDEPENDENT = ('resultado BSD', 'resultado HL', 'minutos dos golos (Highlightly)')


# ---------------------------------------------------------------------------------------------------- utilidades

def git_show(ref_path):
    r = subprocess.run(['git', '-C', str(ROOT), 'show', ref_path], capture_output=True)
    if r.returncode:
        raise SystemExit('não consegui ler %s (faça git fetch origin <ramo>): %s' % (ref_path, r.stderr.decode()[:200]))
    return r.stdout


def read_source(path, ref):
    """-> (bytes, origem). path explícito ganha; senão git show <ref> (ramo de dados). Os estados e o arquivo de fechos podem
    estar em partes; nos ramos ledger-fonte-* continuam inteiros."""
    if path:
        return Path(path).read_bytes(), str(path)
    ramo, nome = ref.split(':', 1)
    if nome in (*ep.ESTADOS, ep.ARQUIVO):
        try:
            return ep.ler(ep.Ref(ramo, ROOT), nome), ref
        except ep.Falta as e:                  # partes estragadas não são «em falta»: aí o erro segue
            raise SystemExit('não consegui ler %s (faça git fetch origin <ramo>): %s' % (ref, e)) from e
    return git_show(ref), ref


def sha(b):
    return hashlib.sha256(b).hexdigest()


def utc(s):
    if not s:
        return None
    try:
        d = datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def iso(d):
    return d.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ') if d else ''


def pick_id(jogo, estrategia, mercado, seleccao, ts_sinal):
    raw = '\x1f'.join(str(x) for x in (jogo, estrategia, mercado, seleccao, ts_sinal))
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()[:20]


def result_of(units):
    if units is None:
        return 'pendente'
    return 'W' if units > 0 else 'L' if units < 0 else 'P'


def fair_basic(outcomes, side):
    """Normalização simples: p_i = (1/o_i) / Σ(1/o_j). -> odd justa do lado, ou None."""
    if side not in outcomes or any(not o or o <= 1 for o in outcomes.values()):
        return None
    inv = {k: 1 / o for k, o in outcomes.items()}
    return 1 / (inv[side] / sum(inv.values()))


def market_of_key(key):
    """'tot|2.5|over' -> ('tot|2.5', 'over', ['tot|2.5|over', 'tot|2.5|under']); None se o mercado não tem par."""
    p = key.split('|')
    if p[0] == 'ml':
        return 'ml', p[1], ['ml|%s' % s for s in SIDES['ml']]
    if p[0] in ('ah', 'tot'):
        base = '%s|%s' % (p[0], p[1])
        return base, p[2], ['%s|%s' % (base, s) for s in SIDES[p[0]]]
    if p[0] == 'tt':
        base = 'tt|%s|%s' % (p[1], p[2])
        return base, p[3], ['%s|%s' % (base, s) for s in SIDES['tt']]
    return None


class Row(dict):
    def __init__(self, **kw):
        super().__init__({c: '' for c in COLUMNS})
        self.flags = []
        self.update(kw)

    def flag(self, *names):
        for n in names:
            if n and n not in self.flags:
                self.flags.append(n)


# ---------------------------------------------------------------------------------------------------- fechos Pinnacle

class Closes:
    """Fechos Pinnacle por jogo: pinnacle-dados (real, sem hora), pinnapi-dados (última fotografia)."""

    def __init__(self, hist, live, archive, aliases=None):
        self.aliases = aliases or {}                 # (fonte, nome normalizado) -> nome Pinnacle normalizado
        self.hist = {str(g['fixtureId']): g for g in (hist or {}).get('games', {}).values()}
        self.live = live or {}
        self.archive = {}
        for r in archive:
            self.archive[r['key']] = r
        self.index = {}
        for g in self.hist.values():
            if g.get('status') == 'ok':
                self._add(('real', g['fixtureId']), g)
        for eid, g in (self.live.get('games') or {}).items():
            if g.get('status') == 'ok':
                self._add(('ultima_foto', str(eid)), g)
        for eid, ev in (self.live.get('events') or {}).items():
            self._add(('ultima_foto', str(eid)), dict(ev, kickoff=ev.get('starts')))

    def _add(self, ref, g):
        k = ((g.get('kickoff') or '')[:10], norm_team(g.get('home')), norm_team(g.get('away')))
        refs = self.index.setdefault(k, [])
        if ref not in refs:
            refs.append(ref)

    def exact(self, date, home, away, fonte=None):
        """Correspondência exata: -> (ref, motivo). Prefere pinnacle-dados (fecho real).

        Com `fonte`, os nomes passam primeiro pela tabela de aliases; a comparação continua a ser de igualdade.
        motivo = 'via_alias' quando só correspondeu por causa de um alias."""
        h, a = norm_team(home), norm_team(away)
        ah, aa = self.aliases.get((fonte, h), h), self.aliases.get((fonte, a), a)
        for names, why in (((h, a), None), ((ah, aa), 'via_alias')):
            if why and names == (h, a):
                break
            refs = self.index.get((date, *names), [])
            for kind in ('real', 'ultima_foto'):
                mine = [r for r in refs if r[0] == kind]
                if len(mine) == 1:
                    return mine[0], why
                if len(mine) > 1:
                    return None, 'pinnacle_ambiguo'
        return None, None

    def close(self, ref, key):
        """-> dict(outcomes, chosen, tipo, min_antes_ko, completo, flags) para a chave do pick; None se não há jogo."""
        kind, eid = ref
        m = market_of_key(key)
        if m is None:
            return {'flags': ['mercado_sem_odd_pinnacle']}
        base, side, keys = m
        flags = []
        if kind == 'real':
            g = self.hist.get(eid) or {}
            card = g.get('mk') or {}
            outcomes = {k.rsplit('|', 1)[1]: (card.get(k) or {}).get('c') for k in keys}
            if base.startswith('tot|') and not all(outcomes.values()):          # fichas antigas: só em `lines`
                line = float(base.split('|')[1])
                for x in g.get('lines') or []:
                    if x['line'] == line and not outcomes.get(x['side']):
                        outcomes[x['side']] = x.get('close')
            kickoff, mins = utc(g.get('kickoff')), None
            flags.append('sem_hora_fecho')
        else:
            arc = self.archive.get('%s|%s' % (eid, 'ml|' if base == 'ml' else base))   # chave do closes_archive
            g = (self.live.get('games') or {}).get(eid)
            ev = (self.live.get('events') or {}).get(eid)
            kickoff = utc((g or ev or {}).get('kickoff') or (ev or {}).get('starts'))
            asof = utc(self.live.get('_generated'))
            mins = None
            if arc and not base.startswith('tt|'):
                outcomes = {s: arc['outcomes'].get(s) for s in SIDES[base.split('|')[0]]}
                mins = arc.get('min_before_ko')
            elif ev is not None and kickoff and asof and asof > kickoff:
                outcomes, last = {}, []
                for k in keys:
                    before = [r for r in (ev.get('mk') or {}).get(k, []) if utc(r[0]) and utc(r[0]) < kickoff]
                    outcomes[k.rsplit('|', 1)[1]] = before[-1][1] if before else None
                    if before:
                        last.append(utc(before[-1][0]))
                if last and all(outcomes.values()):
                    mins = round((kickoff - max(last)).total_seconds() / 60, 1)
            elif g is not None:
                card = g.get('mk') or {}
                outcomes = {k.rsplit('|', 1)[1]: (card.get(k) or {}).get('c') for k in keys}
                flags.append('sem_hora_fecho')
            else:
                return {'flags': ['fecho_por_vir']}
        outcomes = {k: v for k, v in outcomes.items() if v}
        need = SIDES[base.split('|')[0]]
        complete = all(s in outcomes for s in need)
        return {'outcomes': outcomes, 'side': side, 'tipo': kind, 'min_antes_ko': mins, 'completo': complete,
                'flags': flags, 'need': need}


def load_aliases(path=ALIASES):
    if not Path(path).exists():
        return {}
    out = {}
    for r in csv.DictReader(io.StringIO(Path(path).read_text(encoding='utf-8'))):
        out[(r['fonte'], norm_team(r['nome_fonte']))] = norm_team(r['nome_canonico'])
    return out


def apply_close(row, info, odd_tomada, key):
    row['chave_pinnacle'] = key
    if not info:
        return
    row.flag(*info.get('flags', []))
    if 'outcomes' not in info:
        return
    row['fecho_tipo'] = info['tipo']
    if info['min_antes_ko'] is not None:
        row['min_antes_ko'] = '%.1f' % info['min_antes_ko']
    side = info['side']
    if side in info['outcomes']:
        row['odd_fecho_pinnacle'] = '%.4f' % info['outcomes'][side]
    row['odds_fecho_mercado_completo'] = 'sim' if info['completo'] else 'nao'
    if not info['completo']:
        row.flag('sem_fecho_completo')
        return
    fair = fair_basic({s: info['outcomes'][s] for s in info['need']}, side)
    row['odd_justa_fecho'] = '%.4f' % fair
    row['metodo_margem'] = METHOD
    if odd_tomada:
        row['clv_pct'] = '%.6f' % (odd_tomada / fair - 1)
    else:
        row.flag('sem_odd')


def fair_dc(row, info_ml, side, odd_tomada):
    """Dupla hipótese: odd justa a partir do 1X2 completo (p1+pX, pX+p2, p1+p2). Marcado como derivado."""
    row.flag('justa_derivada_1x2')
    if not info_ml or 'outcomes' not in info_ml:
        row.flag(*(info_ml or {}).get('flags', []), 'sem_fecho_completo')
        return
    o = info_ml['outcomes']
    row['fecho_tipo'] = info_ml['tipo']
    if info_ml['min_antes_ko'] is not None:
        row['min_antes_ko'] = '%.1f' % info_ml['min_antes_ko']
    row.flag(*info_ml.get('flags', []))
    if not all(s in o for s in SIDES['ml']):
        row['odds_fecho_mercado_completo'] = 'nao'
        row.flag('sem_fecho_completo')
        return
    inv = {s: 1 / o[s] for s in SIDES['ml']}
    tot = sum(inv.values())
    parts = {'1x': ('home', 'draw'), 'x2': ('draw', 'away'), '12': ('home', 'away')}[side]
    fair = 1 / (sum(inv[s] for s in parts) / tot)
    row['odds_fecho_mercado_completo'] = 'sim'
    row['odd_justa_fecho'] = '%.4f' % fair
    row['metodo_margem'] = METHOD
    if odd_tomada:
        row['clv_pct'] = '%.6f' % (odd_tomada / fair - 1)


# ---------------------------------------------------------------------------------------------------- ScanGoal

def scangoal_key(b):
    """Mercado/seleção do ScanGoal -> chave Pinnacle (mesmo formato de markets.py), ou None."""
    market = (b.get('market') or '').strip()
    sel = (b.get('selection') or '').strip()
    teams = b.get('teams') or []
    low = market.casefold()
    if low in ('asian total', 'total goals'):
        p = sel.split()
        if len(p) == 2 and p[0].lower() in ('over', 'under'):
            try:
                return 'tot|%s|%s' % (mkt.num(float(p[1])), p[0].lower())
            except ValueError:
                return None
        return None
    if len(teams) != 2:
        return None
    if low in ('1x2', 'match result'):
        s = selection_1x2(sel, teams)
        return {'1': 'ml|home', 'X': 'ml|draw', '2': 'ml|away'}.get(s)
    if low in ('asian handicap', 'draw no bet'):
        if low == 'draw no bet':
            name, line = sel, 0.0
        else:
            if not sel.endswith(')') or '(' not in sel:
                return None
            name, _, rest = sel.rpartition('(')
            try:
                line = float(rest[:-1])
            except ValueError:
                return None
        name = norm_team(name.strip())
        if name == norm_team(teams[0]):
            return 'ah|%s|home' % mkt.num(line)
        if name == norm_team(teams[1]):
            return 'ah|%s|away' % mkt.num(-line)
        return None
    if low == 'double chance':
        parts = [x.strip() for x in sel.split(' or ')]
        if len(parts) != 2:
            return None
        code = set()
        for x in parts:
            if x.casefold() == 'draw':
                code.add('x')
            elif norm_team(x) == norm_team(teams[0]):
                code.add('1')
            elif norm_team(x) == norm_team(teams[1]):
                code.add('2')
        key = ''.join(c for c in '1x2' if c in code)
        return 'dc|%s' % key if len(key) == 2 else None
    return None


def cohort(b):
    return (b.get('canonical_match_id') or b['match_id'], tuple(b['key']), b.get('match_identity_exclusion'))


def scangoal_rows(report, closes, flags_out):
    now = datetime.fromisoformat(report['generated_at_utc'])
    inputs = rep.load_bet_inputs(now)
    opts = inputs.bet_options
    signals = rep.build_bets(inputs.identified, strict=False, **opts)
    strict = rep.build_bets(inputs.identified, **opts)
    chron = dict(opts['chronology'], telegram={}, ft={}, mark_versions={})
    indep_bsd = {m: r for m, r in opts['bsd'].items() if r.get('provider') != 'manual'}
    indep = rep.build_bets(inputs.identified, strict=False, **dict(opts, ft={}, marks={}, notes=(), chronology=chron,
                                                                     bsd=indep_bsd))
    in_roi = {cohort(b) for b in strict}
    ind = {cohort(b): b for b in indep}
    if len(ind) != len(indep) or len({cohort(b) for b in signals}) != len(signals):
        raise SystemExit('ScanGoal: coortes repetidas — a chave do ledger não é única')
    marks = opts['chronology'].get('mark_versions') or {}
    flags_out['scangoal_strict'] = strict
    rows = []
    for b in signals:
        c = cohort(b)
        i = ind.get(c) or {}
        teams = b.get('teams') or []
        odd = b.get('odds') if b.get('market') is not None and b['type'] != 'GOAL_BREWING' else None
        strat = rep.group(b) if odd else b['type']
        ts = utc(b['date_utc'])
        kickoff = utc(b.get('kickoff_utc'))
        jogo = ' — '.join(teams) if teams else b['match_id']
        sel = rep.label(b) if b['type'] == 'GOAL_BREWING' or b.get('market') is None else (b.get('selection') or '')
        mercado = b.get('market') or ('golo na janela' if b['type'] == 'GOAL_BREWING' else 'mais um golo')
        r = Row(ts_sinal=iso(ts), data_jogo=(kickoff or ts).date().isoformat(), liga=b.get('league') or '', jogo=jogo,
                estrategia=strat, estado_estrategia=ACTIVE, mercado=mercado, seleccao=sel,
                casa=BOOK.get(b['type'], 'odd anunciada (ScanGoal)'), familia='SCANGOAL', stake='1')
        r['pick_id'] = pick_id(b['match_id'], strat, mercado, sel, r['ts_sinal'])
        r.bet = b                                       # só em memória (auditorias); não vai para o CSV
        if odd:
            r['odd_tomada'] = '%.4f' % odd
        else:
            r.flag('sem_odd')
        # resultado independente vs dashboard
        w_dash, w_ind = b.get('w'), i.get('w')
        src_ind = i.get('settled_by') or ''
        if w_ind is not None and not (src_ind.startswith(INDEPENDENT) or src_ind == 'regra: mais um golo'):
            w_ind = None                                    # ex.: marca do bot validada pelo marcador da BSD
        r['resultado'] = result_of(w_ind)
        r['fonte_resultado'] = src_ind if w_ind is not None else ''
        r['resultado_dashboard'] = result_of(w_dash)
        r['fonte_dashboard'] = b.get('settled_by') or ''
        if w_ind is not None and odd:
            r['lucro'] = '%.6f' % rep.pl(w_ind, odd)
        if w_dash is not None and odd:
            r['lucro_dashboard'] = '%.6f' % rep.pl(w_dash, odd)
        if w_ind is not None and abs(w_ind) == 0.5:
            r.flag('meio_resultado')
        if w_ind is None and w_dash is not None:
            r.flag('sem_resultado_independente')
        if w_ind is not None and w_dash is not None and w_ind != w_dash:
            r.flag('resultado_diverge_dashboard')
        mv = marks.get(b['key']) or ()
        if mv:
            latest = max(mv, key=lambda x: (x[0].available_at or x[0].observed_at, x[0].record_id))
            r['marca_bot'] = '✅' if latest[1] else '❌'
            if w_ind not in (None, 0) and (w_ind > 0) != bool(latest[1]):
                r.flag('marca_bot_diverge')
        if c not in in_roi:
            r.flag('fora_do_roi_dashboard')
        # fecho Pinnacle
        if b.get('phase') != 'pre':
            r.flag('ao_vivo')
            r['match_pinnacle'] = 'nenhum'
        elif r['ts_sinal'][:10] < PINNACLE_FROM:
            r.flag('sem_pinnacle')
            r['match_pinnacle'] = 'nenhum'
        else:
            key = scangoal_key(b) if odd else None
            ref, why = (closes.exact(kickoff.date().isoformat(), teams[0], teams[1], 'scangoal')
                        if kickoff and len(teams) == 2 else (None, 'sem_hora_inicio'))
            r['match_pinnacle'] = 'exato' if ref else 'nenhum'
            if why:
                r.flag(why)
            if not ref:
                r.flag('sem_fecho_completo')
            elif key is None:
                r.flag('mercado_sem_par_pinnacle', 'sem_fecho_completo')
            elif key.startswith('dc|'):
                r['chave_pinnacle'] = key
                fair_dc(r, closes.close(ref, 'ml|home'), key[3:], odd)
            else:
                apply_close(r, closes.close(ref, key), odd, key)
        r['em_metricas'] = 'sim' if (r['resultado'] != 'pendente' and odd and c in in_roi) else 'nao'
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------------------------------- Pinnacle

def rules_rows(hist, hist_pub, closes):
    rows = []
    for g in hist.get('games', {}).values():
        if g.get('status') != 'ok':
            continue
        for rule, bet in sorted((g.get('rules') or {}).items()):
            if rule not in pdr.RULES:
                continue
            control = rule == 'B0'
            if control and not pdr.in_sample(g['fixtureId']):
                continue                                  # o B0 do dashboard só conta a amostra fixa
            line, odd = bet.get('line'), bet.get('odds')
            key = 'tot|%s|over' % mkt.num(line)
            kickoff = utc(g['kickoff'])
            jogo = '%s — %s' % (g['home'], g['away'])
            r = Row(ts_sinal=iso(kickoff), data_jogo=kickoff.date().isoformat(), liga=g.get('league') or '', jogo=jogo,
                    estrategia='PIN_%s' % rule, estado_estrategia=ACTIVE, mercado='Total golos', seleccao='Over %g' % line,
                    casa='Pinnacle', familia='PINNACLE_REGRAS', padrao=pdr.RULES[rule][0], stake='1',
                    match_pinnacle='exato')
            r['pick_id'] = pick_id(g['fixtureId'], r['estrategia'], 'tot', key, r['ts_sinal'])
            r.flag('ts_sinal_e_inicio', 'odd_tomada_e_fecho')
            units = None
            if odd:
                r['odd_tomada'] = '%.4f' % odd
                if g.get('goals') is not None:
                    units = pdr.settle(line, odd, g['goals'])
            else:
                r.flag('sem_odd')
            r['resultado'] = result_of(units)
            r['resultado_dashboard'] = r['resultado']
            if units is not None:
                r['lucro'] = r['lucro_dashboard'] = '%.6f' % units
                r['fonte_resultado'] = r['fonte_dashboard'] = g.get('ft_source') or ''
                if not g.get('ft_source'):
                    r.flag('fonte_resultado_desconhecida')
            apply_close(r, closes.close(('real', g['fixtureId']), key), odd, key)
            r['em_metricas'] = 'sim' if units is not None else 'nao'
            rows.append(r)
    return rows


def _live_game(live, eid):
    g = (live.get('games') or {}).get(str(eid)) or {}
    return g


def thinker_rows(live, closes):
    rows = []
    for p in (live.get('thinker') or {}).get('picks', {}).values():
        key = 'tot|%s|%s' % (mkt.num(p['line']), p['side'])
        kickoff, dec = utc(p['kickoff']), utc(p['decided_at'])
        r = Row(ts_sinal=iso(dec), data_jogo=kickoff.date().isoformat(), liga=p.get('league') or '',
                jogo='%s — %s' % (p['home'], p['away']), estrategia='PENSADOR', estado_estrategia=ACTIVE,
                mercado='Total golos', seleccao='%s %g' % (p['side'].capitalize(), p['line']), casa='Pinnacle',
                familia='PINNACLE_PENSADOR', padrao=p.get('cell') or '', nivel=p.get('level') or '', stake='1',
                match_pinnacle='exato')
        r['pick_id'] = pick_id(p['event_id'], 'PENSADOR', 'tot', key, r['ts_sinal'])
        if p.get('level') == 'indicio':
            r.flag('indicio')
        r['odd_tomada'] = '%.4f' % p['odds']
        units = p.get('units')
        r['resultado'] = r['resultado_dashboard'] = result_of(units)
        if units is not None:
            r['lucro'] = r['lucro_dashboard'] = '%.6f' % units
            r['fonte_resultado'] = r['fonte_dashboard'] = _live_game(live, p['event_id']).get('ft_source') or ''
        apply_close(r, closes.close(('ultima_foto', str(p['event_id'])), key), p['odds'], key)
        r['em_metricas'] = 'sim' if units is not None else 'nao'
        rows.append(r)
    return rows


BRAIN_MARKET = {'tot': 'Total golos', 'ml': '1X2', 'ah': 'Handicap asiático', 'tt': 'Golos equipa',
                'dc': 'Dupla hipótese', 'btts': 'Ambas marcam'}


def brain_rows(live, closes):
    rows = []
    for p in ((live.get('brain') or {}).get('picks_hit') or {}).values():
        key = p['key']
        kickoff, dec = utc(p['kickoff']), utc(p['decided_at'])
        kind = key.split('|')[0]
        r = Row(ts_sinal=iso(dec), data_jogo=kickoff.date().isoformat(), liga=p.get('league') or '',
                jogo='%s — %s' % (p['home'], p['away']), estrategia='CEREBRO_ACERTO', estado_estrategia=ACTIVE,
                mercado=BRAIN_MARKET.get(kind, kind), seleccao=p.get('bet') or key, casa='Pinnacle',
                familia='PINNACLE_CEREBRO', padrao=p.get('pattern') or '',
                nivel='teste' if p.get('level') == 'em teste' else p.get('level') or '',
                telegram='entregue' if p.get('telegram') == 'entregue' else 'nao', stake='1', match_pinnacle='exato')
        r['pick_id'] = pick_id(p['event_id'], 'CEREBRO_ACERTO', kind, key, r['ts_sinal'])
        r['odd_tomada'] = '%.4f' % p['odds']
        if kind in ('dc', 'btts'):
            r.flag('odd_tomada_justa_calculada')
        units = p.get('units')
        r['resultado'] = r['resultado_dashboard'] = result_of(units)
        if units is not None:
            r['lucro'] = r['lucro_dashboard'] = '%.6f' % units
            r['fonte_resultado'] = r['fonte_dashboard'] = _live_game(live, p['event_id']).get('ft_source') or ''
        ref = ('ultima_foto', str(p['event_id']))
        if kind == 'dc':
            r['chave_pinnacle'] = key
            fair_dc(r, closes.close(ref, 'ml|home'), key.split('|')[1], p['odds'])
        elif kind == 'btts':
            r['chave_pinnacle'] = key
            r.flag('mercado_sem_odd_pinnacle', 'sem_fecho_completo')
        else:
            apply_close(r, closes.close(ref, key), p['odds'], key)
        r['em_metricas'] = 'sim' if units is not None else 'nao'
        rows.append(r)
    return rows


def condition_a_rows(live, closes):
    rows = []
    for eid, a in ((live.get('alerta_a') or {}).get('sent') or {}).items():
        key = 'tot|2.5|over'
        kickoff, sent = utc(a['kickoff']), utc(a['sent_at'])
        r = Row(ts_sinal=iso(sent), data_jogo=kickoff.date().isoformat(), liga=a.get('league') or '',
                jogo='%s — %s' % (a['home'], a['away']), estrategia='CONDICAO_A', estado_estrategia=ACTIVE,
                mercado='Total golos', seleccao='Over 2.5', casa='Pinnacle', familia='PINNACLE_CONDICAO_A',
                telegram='entregue' if a.get('status') == 'entregue' else a.get('status') or '', stake='1',
                match_pinnacle='exato')
        r['pick_id'] = pick_id(eid, 'CONDICAO_A', 'tot', key, r['ts_sinal'])
        odd = a.get('over_c')
        units = None
        g = _live_game(live, eid)
        if odd:
            r['odd_tomada'] = '%.4f' % odd
            if g.get('goals') is not None:
                units = pdr.settle(2.5, odd, g['goals'])
        else:
            r.flag('sem_odd')
        r['resultado'] = result_of(units)
        r['resultado_dashboard'] = ''
        if units is not None:
            r['lucro'] = '%.6f' % units
            r['fonte_resultado'] = g.get('ft_source') or ''
        apply_close(r, closes.close(('ultima_foto', str(eid)), key), odd, key)
        r['em_metricas'] = 'sim' if units is not None else 'nao'
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------------------------------- eliminadas

def p1p5_rows(frozen, closes):
    rows = []
    prospective_from = utc(frozen['prospective_from_utc'])
    for p in frozen['picks']:
        bet = p['bet']
        sent, kickoff = utc(p['sent_utc']), utc(p['kickoff_utc'])
        odd = float(bet['odds']) if bet.get('odds') else None
        m, s, line = bet['market'], bet['side'], bet.get('line')
        if m == 'total':
            key = 'tot|%s|%s' % (mkt.num(float(line)), s)
        elif m == 'handicap':
            L = float(line)
            key = 'ah|%s|%s' % (mkt.num(L if s == 'home' else -L), s)
        elif m == 'win':
            key = 'ml|%s' % s
        elif m == 'draw':
            key = 'ml|draw'
        else:
            key = 'dc|%s' % {'Xhome': '1x', 'Xaway': 'x2', '12': '12'}[s]
        jogo = '%s — %s' % (p['home'], p['away'])
        r = Row(ts_sinal=iso(sent), data_jogo=kickoff.date().isoformat(), liga=p.get('competition') or '', jogo=jogo,
                estrategia='QUEDAS_P1P5', estado_estrategia=ELIMINATED, mercado=m, seleccao=bet.get('label') or key,
                casa='odd anunciada (ScanGoal)' if not bet.get('odds_estimated') else 'odd estimada (margem 5,5 %)',
                familia='SCANGOAL_QUEDAS', padrao='+'.join(p['patterns']), stake='1')
        r['pick_id'] = pick_id(p['game_key'], 'QUEDAS_P1P5', m, key, r['ts_sinal'])
        r.flag('prospetivo' if sent >= prospective_from else 'arquivo')
        if bet.get('odds_estimated'):
            r.flag('odd_estimada')
        if odd:
            r['odd_tomada'] = '%.4f' % odd
        else:
            r.flag('sem_odd')
        units = p.get('units')
        r['resultado'] = r['resultado_dashboard'] = result_of(units)
        if units is not None:
            r['lucro'] = r['lucro_dashboard'] = '%.6f' % units
            r['fonte_resultado'] = r['fonte_dashboard'] = p.get('result_source') or ''
        if not p['counts_for_roi']:
            r.flag('fora_do_roi_dashboard')
        if r['ts_sinal'][:10] < PINNACLE_FROM:
            r.flag('sem_pinnacle')
            r['match_pinnacle'] = 'nenhum'
        else:
            ref, why = closes.exact(kickoff.date().isoformat(), p['home'], p['away'], 'scangoal')
            r['match_pinnacle'] = 'exato' if ref else 'nenhum'
            r.flag(why)
            if not ref:
                r.flag('sem_fecho_completo')
            elif key.startswith('dc|'):
                r['chave_pinnacle'] = key
                fair_dc(r, closes.close(ref, 'ml|home'), key[3:], odd)
            else:
                apply_close(r, closes.close(ref, key), odd, key)
        r['em_metricas'] = 'sim' if units is not None and p['counts_for_roi'] else 'nao'
        rows.append(r)
    return rows


def overs_rows(frozen, closes):
    rows = []
    for p in frozen['picks']:
        kickoff, seen = utc(p['inicio']), utc(p['visto_em'])
        home, _, away = p['jogo'].partition(' — ')
        key = 'tot|2.5|over'
        r = Row(ts_sinal=iso(seen), data_jogo=kickoff.date().isoformat(), liga=p.get('liga') or '', jogo=p['jogo'],
                estrategia='OVERS_FAVORITO', estado_estrategia=ELIMINATED, mercado='Total golos', seleccao='Over 2.5',
                casa='odd da lista (BSD)', familia='OVERS_FAVORITO', stake='1')
        r['pick_id'] = pick_id(p['event_id'], 'OVERS_FAVORITO', 'tot', key, r['ts_sinal'])
        odd = p.get('odd_lista')
        r['odd_tomada'] = '%.4f' % odd if odd else ''
        units = None
        if p.get('resultado') in ('ganha', 'perde') and odd:
            units = (odd - 1) if p['resultado'] == 'ganha' else -1.0
        r['resultado'] = r['resultado_dashboard'] = result_of(units)
        if units is not None:
            r['lucro'] = r['lucro_dashboard'] = '%.6f' % units
            r['fonte_resultado'] = r['fonte_dashboard'] = 'BSD'
        ref, why = closes.exact(kickoff.date().isoformat(), home, away, 'bsd')
        r['match_pinnacle'] = 'exato' if ref else 'nenhum'
        r.flag(why)
        if not ref:
            r.flag('sem_fecho_completo')
        else:
            apply_close(r, closes.close(ref, key), odd, key)
        r['em_metricas'] = 'sim' if units is not None else 'nao'
        rows.append(r)
    return rows


# ---------------------------------------------------------------------------------------------------- escrita

def finalize(rows):
    """Ordena, remove duplicados exatos (mesmo pick_id e mesmo conteúdo) e falha se o mesmo id tiver conteúdo diferente."""
    out, seen, dup = [], {}, 0
    for r in rows:
        r['flags'] = ';'.join(sorted(r.flags))
        pid = r['pick_id']
        if pid in seen:
            if dict(seen[pid]) != dict(r):
                raise SystemExit('pick_id repetido com conteúdo diferente: %s (%s)' % (pid, r['jogo']))
            dup += 1
            continue
        seen[pid] = r
        out.append(r)
    out.sort(key=lambda r: (r['ts_sinal'], r['familia'], r['pick_id']))
    return out, dup


def to_csv(rows, columns):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=columns, lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue()


# ---------------------------------------------------------------------------------------------------- reconciliação

REC_COLUMNS = ['familia', 'estrategia', 'metrica', 'ledger', 'dashboard', 'diferenca', 'tolerancia', 'estado',
               'explicacao']


def _f(x):
    return '' if x is None else ('%d' % x if isinstance(x, int) else '%.6f' % x)


class Rec:
    def __init__(self):
        self.rows, self.failed = [], []

    def add(self, fam, strat, metric, mine, dash, tol=0, note='', explained=False):
        if dash is None and mine is None:
            state, diff = 'ok', None
        elif dash is None or mine is None:
            state, diff = ('explicada' if explained else 'falha'), None
        else:
            diff = mine - dash
            ok = abs(diff) <= tol + 1e-9
            state = 'ok' if ok else ('explicada' if explained else 'falha')
        row = {'familia': fam, 'estrategia': strat, 'metrica': metric, 'ledger': _f(mine), 'dashboard': _f(dash),
               'diferenca': _f(diff), 'tolerancia': ('%g' % tol) if tol else '0', 'estado': state, 'explicacao': note}
        self.rows.append(row)
        if state == 'falha':
            self.failed.append(row)


def _metrics(rows, units_key='lucro', result_key='resultado'):
    done = [r for r in rows if r[result_key] in ('W', 'L', 'P') and r[units_key] != '']
    n = len(done)
    wins = sum(1 for r in done if r[result_key] == 'W')
    units = sum(float(r[units_key]) for r in done)
    clv = [float(r['clv_pct']) for r in done if r['clv_pct'] != '']
    return {'n': n, 'wins': wins, 'units': units, 'roi': units / n if n else None,
            'clv': sum(clv) / len(clv) if clv else None, 'clv_n': len(clv), 'pushes': sum(r[result_key] == 'P' for r in done)}


def reconcile(rows, report, hist_pub, live_pub, frozen_p, frozen_o):
    rec = Rec()
    by = lambda fam: [r for r in rows if r['familia'] == fam]
    # --- ScanGoal: mesmas apostas e o mesmo resultado que o dashboard (groups de report.json)
    sg = [r for r in by('SCANGOAL') if 'fora_do_roi_dashboard' not in r['flags'] and 'sem_odd' not in r['flags']]
    for name, g in sorted(report['groups'].items()):
        mine = [r for r in sg if r['estrategia'] == name]
        m = _metrics(mine, 'lucro_dashboard', 'resultado_dashboard')
        dash_roi = g['units'] / g['settled'] if g['settled'] else None
        rec.add('SCANGOAL', name, 'n_apostas', len(mine), g['bets'])
        rec.add('SCANGOAL', name, 'n_liquidadas', m['n'], g['settled'])
        rec.add('SCANGOAL', name, 'vitorias', m['wins'], g['wins'])
        rec.add('SCANGOAL', name, 'roi', m['roi'], dash_roi, TOL)
        rec.add('SCANGOAL', name, 'clv_medio', m['clv'], None, note='o dashboard não mostra CLV destes sinais',
                explained=True)
        ind = _metrics(mine)                            # o mesmo grupo só com resultado independente
        lost = sum(1 for r in mine if r['resultado_dashboard'] != 'pendente' and r['resultado'] == 'pendente')
        div = sum(1 for r in mine if 'resultado_diverge_dashboard' in r['flags'])
        gain = sum(1 for r in mine if r['resultado_dashboard'] == 'pendente' and r['resultado'] != 'pendente')
        rec.add('SCANGOAL', name, 'n_liquidadas_independente', ind['n'], g['settled'],
                note='%d só com resultado do bot/marca (pendentes no ledger), %d com resultado independente que o '
                     'dashboard ainda não tem, %d com resultado diferente' % (lost, gain, div),
                explained=ind['n'] == g['settled'] - lost + gain)
        rec.add('SCANGOAL', name, 'roi_independente', ind['roi'], dash_roi, TOL,
                note='ROI só com resultados BSD/Highlightly; a diferença vem das linhas acima', explained=True)
    extra = sorted({r['estrategia'] for r in sg} - set(report['groups']))
    for name in extra:
        rec.add('SCANGOAL', name, 'n_apostas', len([r for r in sg if r['estrategia'] == name]), None,
                note='grupo sem linha no dashboard')
    for t, a in sorted(report['accuracy'].items()):           # sinais sem odd: só taxa de acerto no dashboard
        if not t.endswith('_NO_ODDS') and t != 'GOAL_BREWING':
            continue
        mine = [r for r in by('SCANGOAL') if r['estrategia'] == t]
        done = [r for r in mine if r['resultado_dashboard'] in ('W', 'L', 'P')]
        rec.add('SCANGOAL', t, 'n_sinais', len(mine), a['signals'])
        rec.add('SCANGOAL', t, 'n_com_resultado', len(done), a['hits'] + a['misses'] + a['pushes'],
                note='inclui sinais fora do ROI (taxa de acerto do dashboard)')
        rec.add('SCANGOAL', t, 'acertos', sum(r['resultado_dashboard'] == 'W' for r in done), a['hits'])
    # --- Regras R/B0 (pinnacle.json rules)
    for rule, s in sorted(hist_pub['rules'].items()):
        mine = [r for r in by('PINNACLE_REGRAS') if r['estrategia'] == 'PIN_%s' % rule]
        m = _metrics(mine)
        rec.add('PINNACLE_REGRAS', 'PIN_%s' % rule, 'n_apostas', len(mine), s['bets'])
        rec.add('PINNACLE_REGRAS', 'PIN_%s' % rule, 'n_liquidadas', m['n'], s['settled'])
        rec.add('PINNACLE_REGRAS', 'PIN_%s' % rule, 'vitorias', m['wins'], s['wins'])
        rec.add('PINNACLE_REGRAS', 'PIN_%s' % rule, 'roi', m['roi'], s['roi'], TOL)
        rec.add('PINNACLE_REGRAS', 'PIN_%s' % rule, 'clv_medio', m['clv'], None,
                note='o dashboard não mostra CLV; a odd tomada é o próprio fecho (CLV = −margem)', explained=True)
    # --- Pensador (pinnapi.json thinker.follow)
    for level, s in sorted(live_pub['thinker']['follow'].items()):
        mine = [r for r in by('PINNACLE_PENSADOR') if r['nivel'] == level]
        m = _metrics(mine)
        rec.add('PINNACLE_PENSADOR', 'PENSADOR/%s' % level, 'n_picks', len(mine), s['picks'])
        rec.add('PINNACLE_PENSADOR', 'PENSADOR/%s' % level, 'n_liquidadas', m['n'], s['settled'])
        rec.add('PINNACLE_PENSADOR', 'PENSADOR/%s' % level, 'vitorias', m['wins'], s['wins'])
        rec.add('PINNACLE_PENSADOR', 'PENSADOR/%s' % level, 'roi', m['roi'], s['roi'], TOL)
        rec.add('PINNACLE_PENSADOR', 'PENSADOR/%s' % level, 'clv_medio', m['clv'], None,
                note='o dashboard não mostra CLV do pensador', explained=True)
    # --- Cérebro modo acerto (pinnapi.json brain.hit.follow): liquidadas = sem devolução (hit definido)
    for level, s in sorted(live_pub['brain']['hit']['follow'].items()):
        lv = 'teste' if level == 'em teste' else level
        mine = [r for r in by('PINNACLE_CEREBRO') if r['nivel'] == lv]
        m = _metrics(mine)
        nopush = m['n'] - m['pushes']
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'n_picks', len(mine), s['picks'])
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'n_liquidadas_sem_devolucao', nopush, s['settled'],
                note='o dashboard exclui as %d devoluções' % m['pushes'] if m['pushes'] else '')
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'vitorias', m['wins'],
                round(s['hit'] * s['settled']) if s['hit'] is not None else (0 if s['settled'] == 0 else None))
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'taxa_acerto', m['wins'] / nopush if nopush else None, s['hit'],
                TOL)
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'unidades', m['units'] if m['n'] else None, s['units'], TOL)
        rec.add('PINNACLE_CEREBRO', 'CEREBRO/%s' % lv, 'clv_medio', m['clv'], None,
                note='o dashboard não mostra CLV do cérebro', explained=True)
    # --- Condição A: o dashboard não mostra métricas
    m = _metrics(by('PINNACLE_CONDICAO_A'))
    rec.add('PINNACLE_CONDICAO_A', 'CONDICAO_A', 'n_liquidadas', m['n'], None,
            note='o dashboard só envia alertas; não mostra n, acerto nem ROI desta estratégia', explained=True)
    # --- Quedas P1–P5 (último relatório antes de apagar)
    rows_p = by('SCANGOAL_QUEDAS')
    for part, table in (('prospetivo', frozen_p['reference']['patterns']),
                        ('arquivo', frozen_p['reference']['patterns_archive'])):
        for pat, s in sorted(table.items()):
            mine = [r for r in rows_p if part in r['flags'].split(';') and pat in r['padrao'].split('+')
                    and 'fora_do_roi_dashboard' not in r['flags']]
            m = _metrics(mine)
            name = 'QUEDAS_%s/%s' % (pat, part)
            rec.add('SCANGOAL_QUEDAS', name, 'n_apostas', len(mine), s['bets'])
            rec.add('SCANGOAL_QUEDAS', name, 'n_liquidadas', m['n'], s['settled'])
            rec.add('SCANGOAL_QUEDAS', name, 'vitorias', m['wins'], s['wins'])
            rec.add('SCANGOAL_QUEDAS', name, 'roi', m['roi'], s['roi'], TOL)
    # --- Overs favorito (overs-dados, bloco resultado)
    ref = frozen_o['reference']
    m = _metrics(by('OVERS_FAVORITO'))
    rec.add('OVERS_FAVORITO', 'OVERS_FAVORITO', 'n_liquidadas', m['n'], ref['jogos'])
    rec.add('OVERS_FAVORITO', 'OVERS_FAVORITO', 'vitorias', m['wins'], ref['ganhas'])
    rec.add('OVERS_FAVORITO', 'OVERS_FAVORITO', 'roi', m['roi'], ref['roi'] / 100, TOL)
    rec.add('OVERS_FAVORITO', 'OVERS_FAVORITO', 'clv_medio', m['clv'], None,
            note='o CLV do dashboard (%s %%) era contra a odd de fecho da BSD, não a Pinnacle' % ref['clv_medio'],
            explained=True)
    return rec


# ---------------------------------------------------------------------------------------------------- principal

def load_inputs(a):
    src = {}
    def get(name, path, ref, optional=False):
        try:
            data, origin = read_source(path, ref)
        except SystemExit:
            if optional:
                src[name] = {'origem': ref, 'sha256': None, 'nota': 'em falta'}
                return None
            raise
        src[name] = {'origem': origin, 'sha256': sha(data)}
        return data
    raw = {
        'report': get('report.json', a.report, None) if a.report else None,
        'pinnacle_estado': get('pinnacle_estado.json', a.pinnacle_estado, 'origin/pinnacle-dados:pinnacle_estado.json'),
        'pinnacle': get('pinnacle.json', a.pinnacle, 'origin/pinnacle-dados:pinnacle.json'),
        'pinnapi_estado': get('pinnapi_estado.json', a.pinnapi_estado, 'origin/pinnapi-dados:pinnapi_estado.json'),
        'pinnapi': get('pinnapi.json', a.pinnapi, 'origin/pinnapi-dados:pinnapi.json'),
        'closes': get('closes_archive.jsonl', a.closes, 'origin/pinnapi-dados:closes_archive.jsonl', optional=True),
    }
    if raw['report'] is None:
        p = ROOT / 'data' / 'report.json'
        raw['report'] = p.read_bytes()
        src['report.json'] = {'origem': 'data/report.json', 'sha256': sha(raw['report'])}
    for name in ('quedas_p1p5.json', 'overs_favorito.json'):
        b = (Path(a.fontes) / name).read_bytes()
        src[name] = {'origem': str(Path(a.fontes).relative_to(ROOT) / name)
                     if Path(a.fontes).is_relative_to(ROOT) else str(Path(a.fontes) / name), 'sha256': sha(b)}
        raw[name] = b
    for name in ('messages.jsonl', 'results_bsd.json', 'results_hl.json', 'details_hl.json'):
        b = (ROOT / 'data' / name).read_bytes()
        src[name] = {'origem': 'data/' + name, 'sha256': sha(b)}
    return raw, src


def build(raw, aliases=None):
    report = json.loads(raw['report'])
    hist = json.loads(raw['pinnacle_estado'])
    live = json.loads(raw['pinnapi_estado'])
    hist_pub = json.loads(raw['pinnacle'])
    live_pub = json.loads(raw['pinnapi'])
    live['_generated'] = live_pub.get('generated_at_utc')
    archive = [json.loads(x) for x in (raw['closes'] or b'').decode('utf-8').splitlines() if x.strip()]
    closes = Closes(hist, live, archive, aliases)
    fp = json.loads(raw['quedas_p1p5.json'])
    fo = json.loads(raw['overs_favorito.json'])
    extra = {}
    rows = (scangoal_rows(report, closes, extra) + rules_rows(hist, hist_pub, closes) + thinker_rows(live, closes)
            + brain_rows(live, closes) + condition_a_rows(live, closes) + p1p5_rows(fp, closes) + overs_rows(fo, closes))
    rows, dup = finalize(rows)
    rec = reconcile(rows, report, hist_pub, live_pub, fp, fo)
    return rows, rec, dup


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument('--out-dir', default=str(LEDGER_DIR))
    cli.add_argument('--fontes', default=str(FONTES))
    cli.add_argument('--report', help='report.json (por omissão data/report.json)')
    cli.add_argument('--pinnacle-estado')
    cli.add_argument('--pinnacle')
    cli.add_argument('--pinnapi-estado')
    cli.add_argument('--pinnapi')
    cli.add_argument('--aliases', default=str(ALIASES), help='tabela de aliases (nome_fonte, fonte, nome_canonico)')
    cli.add_argument('--closes', help='closes_archive.jsonl (por omissão origin/pinnapi-dados, se existir)')
    a = cli.parse_args(argv)
    raw, src = load_inputs(a)
    aliases = load_aliases(a.aliases)
    if Path(a.aliases).exists():
        b = Path(a.aliases).read_bytes()
        src['team_aliases.csv'] = {'origem': 'data/ledger/team_aliases.csv', 'sha256': sha(b)}
    rows, rec, dup = build(raw, aliases)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / 'picks_ledger.csv').write_text(to_csv(rows, COLUMNS), encoding='utf-8')
    (out / 'reconciliacao.csv').write_text(to_csv(rec.rows, REC_COLUMNS), encoding='utf-8')
    manifest = {'fontes': src, 'linhas': len(rows), 'duplicados_removidos': dup,
                'reconciliacao': {'linhas': len(rec.rows), 'falhas': len(rec.failed)}}
    (out / 'fontes_manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1, sort_keys=True) + '\n',
                                              encoding='utf-8')
    print('ledger: %d picks (%d duplicados removidos); reconciliação: %d linhas, %d falhas'
          % (len(rows), dup, len(rec.rows), len(rec.failed)))
    for r in rec.failed:
        print('FALHA  %(familia)s %(estrategia)s %(metrica)s: ledger=%(ledger)s dashboard=%(dashboard)s' % r)
    return 1 if rec.failed else 0


if __name__ == '__main__':
    sys.exit(main())
