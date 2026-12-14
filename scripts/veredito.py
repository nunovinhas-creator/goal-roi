"""Fase 1 — veredito estatístico a partir do ledger (data/ledger/picks_ledger.csv, fonte única).

  python3 scripts/veredito.py      # -> data/ledger/veredito.json e docs/veredito.json (separador "Veredito")

Só Python padrão (sem numpy), para correr igual na CI. Semente fixa: duas execuções dão o mesmo ficheiro.

Métodos
- IC 95 % por bootstrap POR JOGO (cluster = jogo + data): reamostram-se jogos com reposição e todos os picks do
  jogo vão juntos. Percentis 2,5 e 97,5 de B = 10 000 réplicas. Com menos de MIN_CLUSTERS jogos não há IC.
- ROI = Σ lucro / Σ stake (stake 1) dos picks em métricas (resultado independente; pendentes fora).
- CLV = média de clv_pct dos picks com fecho Pinnacle completo, excluindo os que não medem nada: odd tomada = fecho
  (regras R/B0) e odd tomada já justa calculada (cérebro, dupla hipótese/ambas marcam). Cobertura = n_clv / n_picks.
- Regras R contra B0: diferença de médias, com jogos reamostrados em conjunto (os mesmos jogos nas duas médias).
- PBO (CSCV, Bailey, Borwein, López de Prado e Zhu, 2014) sobre a matriz dias × estratégias: retorno diário =
  Σ lucro / Σ stake dos picks desse dia (data do sinal); dia sem apostas = 0. T é cortado nos dias mais antigos para
  ser múltiplo de S = 8. Métrica = Sharpe diário (desvio-padrão 0 -> Sharpe 0).
- Deflated Sharpe (Bailey e López de Prado, 2014): PSR(SR0), SR0 = √V[SR] · E[max de N normais];
  V[SR] = variância dos Sharpe diários da matriz; N = estratégias alguma vez testadas (ver N_TESTED).
- MinTRL (Bailey e López de Prado, 2012), alvo 0, 95 %: em picks, sobre a série por pick (lucro ou CLV).
Implementação própria a partir dos artigos (o pypbo não está no PyPI e tem licença AGPL); testes em
tests/test_veredito.py.
"""
import collections
import csv
import io
import itertools
import json
import math
import random
import statistics
import sys
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / 'data' / 'ledger' / 'picks_ledger.csv'
OUT = ROOT / 'data' / 'ledger' / 'veredito.json'
PAGE_DATA = ROOT / 'docs' / 'veredito.json'
B = 10_000
SEED = 20261213
MIN_CLUSTERS = 20
MIN_DAYS = 14
S = 8
NORMAL = statistics.NormalDist()
CLV_USELESS = {'odd_tomada_e_fecho', 'odd_tomada_justa_calculada'}
OBSERVATION_FAMILIES = {'PINNACLE_CEREBRO', 'PINNACLE_PENSADOR', 'PINNACLE_CONDICAO_A'}
RULES = ['PIN_R1', 'PIN_R2', 'PIN_R3', 'PIN_RC']
CONTROL = 'PIN_B0'


# ------------------------------------------------------------------------------------------------ bootstrap

def clusters_of(rows, value):
    """-> {cluster: (Σ valor, n)} para os picks com valor definido."""
    out = {}
    for r in rows:
        v = value(r)
        if v is None:
            continue
        k = r['jogo'] + '|' + r['data_jogo']
        s, n = out.get(k, (0.0, 0))
        out[k] = (s + v, n + 1)
    return out


def percentile(xs, q):
    xs = sorted(xs)
    pos = (len(xs) - 1) * q
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def bootstrap_mean(cl, b=B, seed=SEED):
    """Média por pick (Σ valor / Σ n) com IC 95 % por bootstrap de clusters. -> (média, lo, hi, n, jogos)."""
    keys = sorted(cl)
    sums = [cl[k][0] for k in keys]
    ns = [cl[k][1] for k in keys]
    n, g = sum(ns), len(keys)
    if not n:
        return None, None, None, 0, 0
    mean = sum(sums) / n
    if g < MIN_CLUSTERS:
        return mean, None, None, n, g
    rng = random.Random(seed)
    reps = []
    idx = range(g)
    for _ in range(b):
        pick = rng.choices(idx, k=g)
        tn = sum(ns[i] for i in pick)
        reps.append(sum(sums[i] for i in pick) / tn)
    return mean, percentile(reps, 0.025), percentile(reps, 0.975), n, g


def bootstrap_diff(cl_a, cl_b, b=B, seed=SEED):
    """Diferença de médias A − B, reamostrando os jogos da união (o mesmo jogo entra nas duas). -> (dif, lo, hi, jogos)."""
    keys = sorted(set(cl_a) | set(cl_b))
    a = [cl_a.get(k, (0.0, 0)) for k in keys]
    c = [cl_b.get(k, (0.0, 0)) for k in keys]
    na, nb = sum(x[1] for x in a), sum(x[1] for x in c)
    if not na or not nb:
        return None, None, None, len(keys)
    diff = sum(x[0] for x in a) / na - sum(x[0] for x in c) / nb
    if len(keys) < MIN_CLUSTERS:
        return diff, None, None, len(keys)
    rng = random.Random(seed)
    reps = []
    idx = range(len(keys))
    for _ in range(b):
        pick = rng.choices(idx, k=len(keys))
        sa = sum(a[i][1] for i in pick)
        sb = sum(c[i][1] for i in pick)
        if not sa or not sb:
            continue
        reps.append(sum(a[i][0] for i in pick) / sa - sum(c[i][0] for i in pick) / sb)
    return diff, percentile(reps, 0.025), percentile(reps, 0.975), len(keys)


# ------------------------------------------------------------------------------------------------ Sharpe, PBO, DSR

def sharpe(xs):
    if len(xs) < 2:
        return 0.0
    sd = statistics.stdev(xs)
    return statistics.fmean(xs) / sd if sd > 0 else 0.0


def moments(xs):
    """-> (assimetria, curtose não-excesso) amostrais (momentos centrais / σ^k)."""
    n = len(xs)
    m = statistics.fmean(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    if m2 == 0:
        return 0.0, 3.0
    m3 = sum((x - m) ** 3 for x in xs) / n
    m4 = sum((x - m) ** 4 for x in xs) / n
    return m3 / m2 ** 1.5, m4 / m2 ** 2


def cut_to_multiple(days, s=S):
    """Corta os dias mais antigos para que T seja múltiplo de S (como no CSCV de referência)."""
    r = len(days) % s
    return days[r:]


def pbo(matrix, s=S):
    """CSCV. matrix: lista de T linhas × N colunas (T múltiplo de S). -> dict(pbo, logits, combinacoes)."""
    t = len(matrix)
    if t % s or s % 2:
        raise ValueError('T tem de ser múltiplo de S e S par')
    n = len(matrix[0])
    size = t // s
    blocks = [matrix[i * size:(i + 1) * size] for i in range(s)]
    logits = []
    for combo in itertools.combinations(range(s), s // 2):
        train = [row for i in combo for row in blocks[i]]
        test = [row for i in range(s) if i not in combo for row in blocks[i]]
        r_is = [sharpe([row[j] for row in train]) for j in range(n)]
        r_oos = [sharpe([row[j] for row in test]) for j in range(n)]
        best = max(range(n), key=lambda j: (r_is[j], -j))          # empate: a primeira coluna
        rank = 1 + sum(1 for v in r_oos if v < r_oos[best]) + 0.5 * (sum(1 for v in r_oos if v == r_oos[best]) - 1)
        w = rank / (n + 1)
        logits.append(math.log(w / (1 - w)))
    return {'pbo': sum(1 for x in logits if x <= 0) / len(logits), 'combinacoes': len(logits),
            'logit_mediano': statistics.median(logits)}


def expected_max(n):
    """E[max de N normais padrão] (aproximação de Bailey e López de Prado)."""
    g = 0.5772156649015329
    return (1 - g) * NORMAL.inv_cdf(1 - 1 / n) + g * NORMAL.inv_cdf(1 - 1 / (n * math.e))


def psr(sr, t, skew, kurt, target=0.0):
    den = 1 - skew * sr + sr ** 2 * (kurt - 1) / 4
    if t < 2 or den <= 0:
        return None
    return NORMAL.cdf((sr - target) * math.sqrt(t - 1) / math.sqrt(den))


def dsr(sr, t, skew, kurt, sr_var, n):
    return psr(sr, t, skew, kurt, math.sqrt(sr_var) * expected_max(n))


def min_trl(xs, target=0.0, prob=0.95):
    """MinTRL em número de observações; None sem dados; inf se o Sharpe não supera o alvo."""
    if len(xs) < 3:
        return None
    sr = sharpe(xs)
    if sr <= target:
        return math.inf
    skew, kurt = moments(xs)
    den = 1 - skew * sr + sr ** 2 * (kurt - 1) / 4
    return 1 + den * (NORMAL.inv_cdf(prob) / (sr - target)) ** 2


# ------------------------------------------------------------------------------------------------ dados

def load(path=LEDGER):
    return list(csv.DictReader(io.StringIO(Path(path).read_text(encoding='utf-8'))))


def flags(r):
    return set(r['flags'].split(';')) - {''}


def lucro(r):
    return float(r['lucro']) if r['em_metricas'] == 'sim' and r['lucro'] != '' else None


def clv(r):
    if r['clv_pct'] == '' or flags(r) & (CLV_USELESS | {'fora_do_roi_dashboard'}):
        return None
    return float(r['clv_pct'])


def unit_of(r):
    """Estratégia do veredito: tipo de sinal no ScanGoal (9 tipos), estratégia nos restantes."""
    if r['familia'] == 'SCANGOAL':
        return r['estrategia'].split('/')[0]
    return r['estrategia']


def daily(rows, days):
    by = collections.defaultdict(lambda: [0.0, 0])
    for r in rows:
        v = lucro(r)
        if v is not None:
            d = by[r['ts_sinal'][:10]]
            d[0] += v
            d[1] += 1
    return [by[d][0] / by[d][1] if by.get(d) and by[d][1] else 0.0 for d in days]


def day_range(first, last):
    d0, d1 = date.fromisoformat(first), date.fromisoformat(last)
    return [(d0.fromordinal(d0.toordinal() + i)).isoformat() for i in range((d1 - d0).days + 1)]


# ------------------------------------------------------------------------------------------------ estados

def state(s):
    """Regras da Parte C, por esta ordem. Sem IC não há conclusão; nada sem dados aparece como positivo."""
    if s['familia'] in OBSERVATION_FAMILIES or s['dias_historico'] < MIN_DAYS:
        return 'Em observação', 'menos de %d dias de histórico' % MIN_DAYS if s['dias_historico'] < MIN_DAYS \
            else 'família em observação (cérebro, pensador, Condição A)'
    clv_hi, roi_hi = s['clv']['hi'], s['roi']['hi']
    if (clv_hi is not None and clv_hi < 0) or (roi_hi is not None and roi_hi < 0):
        return 'Rejeitada', 'limite superior do IC %s < 0' % ('do CLV' if clv_hi is not None and clv_hi < 0 else 'do ROI')
    clv_lo, trl = s['clv']['lo'], s['clv']['min_trl']
    approved = clv_lo is not None and clv_lo > 0 and trl is not None and s['clv']['n'] >= trl
    if approved and s.get('vs_b0') is not None:
        approved = s['vs_b0']['lo'] is not None and s['vs_b0']['lo'] > 0
    if approved:
        return 'Aprovada', 'IC do CLV acima de 0 e n ≥ MinTRL'
    roi_lo, p = s['roi']['lo'], s.get('pbo')
    if roi_lo is not None and roi_lo > 0 and p is not None and p < 0.5:
        return 'Promissora', 'IC do ROI acima de 0 e PBO < 0,5 (sem CLV suficiente; não conta como aprovada)'
    return 'Em observação', 'sem evidência suficiente para outro estado'


# ------------------------------------------------------------------------------------------------ principal

def summarise(rows, unit, familia, estado_estrategia):
    cl_roi = clusters_of(rows, lucro)
    cl_clv = clusters_of(rows, clv)
    m, lo, hi, n, g = bootstrap_mean(cl_roi)
    cm, clo, chi, cn, cg = bootstrap_mean(cl_clv)
    eligible = [r for r in rows if 'fora_do_roi_dashboard' not in flags(r) and not (flags(r) & CLV_USELESS)]
    ts = sorted(r['ts_sinal'][:10] for r in rows)
    pick_returns = [v for v in (lucro(r) for r in rows) if v is not None]
    pick_clv = [v for v in (clv(r) for r in rows) if v is not None]
    trl_roi, trl_clv = min_trl(pick_returns), min_trl(pick_clv)
    fmt = lambda x: None if x is None else ('inf' if x == math.inf else math.ceil(x))
    return {'estrategia': unit, 'familia': familia, 'estado_estrategia': estado_estrategia, 'picks': len(rows),
            'dias_historico': (date.fromisoformat(ts[-1]) - date.fromisoformat(ts[0])).days + 1 if ts else 0,
            'primeiro_dia': ts[0] if ts else None, 'ultimo_dia': ts[-1] if ts else None,
            'roi': {'n': n, 'jogos': g, 'valor': m, 'lo': lo, 'hi': hi, 'vitorias': sum(
                1 for r in rows if lucro(r) is not None and r['resultado'] == 'W'), 'min_trl': trl_roi},
            'clv': {'n': cn, 'jogos': cg, 'valor': cm, 'lo': clo, 'hi': chi, 'min_trl': trl_clv,
                    'cobertura': cn / len(eligible) if eligible else None,
                    'nao_aplicavel': bool(rows) and all(flags(r) & CLV_USELESS for r in rows)},
            'min_trl_txt': {'roi': fmt(trl_roi), 'clv': fmt(trl_clv)}}


def build(rows, n_tested, computed_at):
    units = collections.OrderedDict()
    for r in sorted(rows, key=lambda r: (r['familia'], unit_of(r))):
        units.setdefault(unit_of(r), []).append(r)
    out = {}
    for u, rs in units.items():
        out[u] = summarise(rs, u, rs[0]['familia'], rs[0]['estado_estrategia'])
    # Parte A — regras contra B0
    for rule in RULES:
        if rule in units and CONTROL in units:
            d, lo, hi, g = bootstrap_diff(clusters_of(units[rule], clv), clusters_of(units[CONTROL], clv))
            dr, rlo, rhi, rg = bootstrap_diff(clusters_of(units[rule], lucro), clusters_of(units[CONTROL], lucro))
            out[rule]['vs_b0'] = {'clv_dif': d, 'lo': lo, 'hi': hi, 'jogos_clv': g, 'jogos': rg, 'roi_dif': dr, 'roi_lo': rlo,
                                  'roi_hi': rhi, 'nota': 'CLV das regras = fecho contra fecho justo: só mede a margem'}
    # PBO e DSR — duas matrizes: ScanGoal + eliminadas; regras R + B0
    matrices = {}
    groups = {
        'scangoal_e_eliminadas': [u for u in units if (units[u][0]['familia'] in ('SCANGOAL', 'SCANGOAL_QUEDAS',
                                                                               'OVERS_FAVORITO'))
                                  and any(lucro(r) is not None for r in units[u])],
        'regras_pinnacle': [u for u in RULES + [CONTROL] if u in units],
    }
    all_sr = []
    for name, cols in groups.items():
        if len(cols) < 2:
            continue
        ts = sorted(r['ts_sinal'][:10] for u in cols for r in units[u])
        days = cut_to_multiple(day_range(ts[0], ts[-1]))
        series = {u: daily(units[u], days) for u in cols}
        matrix = [[series[u][i] for u in cols] for i in range(len(days))]
        res = pbo(matrix) if len(days) >= S else None
        srs = {u: sharpe(series[u]) for u in cols}
        all_sr += list(srs.values())
        matrices[name] = {'estrategias': cols, 'dias': [days[0], days[-1]] if days else None, 'T': len(days), 'S': S,
                          'pbo': res, 'sharpe_diario': srs, 'series': series}
        for u in cols:
            out[u]['pbo'] = res['pbo'] if res else None
            out[u]['matriz'] = name
    sr_var = statistics.variance(all_sr) if len(all_sr) > 1 else 0.0
    for name, m in matrices.items():
        for u in m['estrategias']:
            xs = m['series'][u]
            skew, kurt = moments(xs)
            out[u]['dsr'] = {k: dsr(m['sharpe_diario'][u], len(xs), skew, kurt, sr_var, n) for k, n in n_tested.items()}
        m.pop('series')
    for u, s in out.items():
        if s['familia'] in OBSERVATION_FAMILIES or s['dias_historico'] < MIN_DAYS:
            s['pbo_mostrado'] = False                       # "sem PBO" para as famílias em observação
        else:
            s['pbo_mostrado'] = s.get('pbo') is not None
        s['estado'], s['motivo'] = state(s)
    return {'calculado_em_utc': computed_at, 'metodo': {
        'bootstrap': 'por jogo, B=%d, semente %d, percentis 2,5/97,5; IC só com ≥ %d jogos' % (B, SEED, MIN_CLUSTERS),
        'resultado': 'só resultado independente (BSD/Highlightly; Pinnacle: BSD/ESPN/OddsPapi/HL); pendentes fora',
        'pbo': 'CSCV, S=%d, Sharpe diário; dia sem apostas = 0; T cortado nos dias mais antigos' % S,
        'dsr_n': n_tested, 'var_sharpe': sr_var, 'min_dias': MIN_DAYS},
        'matrizes': matrices, 'estrategias': out}


def n_tested_counts(rows):
    """N para o Deflated Sharpe. Principal: estratégias distintas do ledger. Alternativa: + hipóteses e células
    testadas pelos geradores do repositório (lidas dos relatórios), para mostrar a sensibilidade."""
    n_ledger = len({r['estrategia'] for r in rows})
    extra = {}
    try:
        rep = json.loads((ROOT / 'data' / 'report.json').read_text(encoding='utf-8'))
        extra['hipoteses_scangoal'] = int(sum((rep.get('brain') or {}).get('counts', {}).values()))
    except (OSError, ValueError, TypeError):
        extra['hipoteses_scangoal'] = 0
    extra['analise_p1p5'] = 745                     # estratégias testadas na análise de 29/11 (drop_patterns)
    return {'ledger': n_ledger, 'com_hipoteses': n_ledger + sum(extra.values())}, extra


def main():
    rows = load()
    n_tested, extra = n_tested_counts(rows)
    computed = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    res = build(rows, n_tested, computed)
    res['metodo']['dsr_n_detalhe'] = extra
    text = json.dumps(res, ensure_ascii=False, indent=1, sort_keys=True, default=lambda x: None) + '\n'
    text = text.replace('Infinity', '"inf"')
    OUT.write_text(text, encoding='utf-8')
    PAGE_DATA.write_text(text, encoding='utf-8')
    for u, s in res['estrategias'].items():
        r, c = s['roi'], s['clv']
        f = lambda x: '—' if x is None else '%+.3f' % x
        print('%-24s %-14s n=%-5d ROI %s [%s, %s]  CLV n=%-5d %s [%s, %s]  PBO %s' % (
            u, s['estado'], r['n'], f(r['valor']), f(r['lo']), f(r['hi']), c['n'], f(c['valor']), f(c['lo']),
            f(c['hi']), '—' if not s.get('pbo_mostrado') else '%.2f' % s['pbo']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
