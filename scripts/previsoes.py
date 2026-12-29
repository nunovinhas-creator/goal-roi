"""«Previsões»: lê os jogos do dia das 18 ligas europeias, prevê o que é mais provável em cada um e manda uma mensagem de manhã
(pedido do Nuno, 29/12/2026: «algo que leia os jogos do dia, faça a previsão e me envie»; a aposta é com ele).

Duas leituras de cada jogo, sempre à vista e nunca misturadas:
  Pinnacle  probabilidade da odd desse momento, sem a margem. É a previsão que conta: em 15 499 jogos desde 2023/24 previu 71,5 %,
            76,3 % e 73,5 % nas três famílias de mercados e aconteceu 72,4 %, 76,5 % e 74,7 %.
  Perfil    o que aconteceu nos 800 jogos mais parecidos, pelos golos que cada equipa marca e sofre nos últimos 20 jogos de campeonato.
            Explica o jogo; quando discorda da Pinnacle, quem costuma ter razão é a Pinnacle.

Por jogo escolhe um mercado de cada família (resultado, golos, golos de uma equipa): o mais provável, com odd mínima de 1,20 ou mais.
Odd mínima = 1 / probabilidade da Pinnacle: a partir daí a casa paga mais do que a Pinnacle acha justo. Não é lucro provado.

Os perfis vêm do football-data.co.uk (CSV públicos, época actual e anterior), uma vez por dia. Se falhar, ficam os últimos; sem nenhuns,
a previsão sai só com a Pinnacle. Em dias sem jogos dessas ligas não há mensagem. Corre dentro de scripts/pinnapi_live.py. Não aposta dinheiro e não gasta pedidos da pinnapi.
"""
import collections
import csv
import datetime as dt
import html
import io
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

import alerta_quedas_multiplas as quedas
import markets as mkt
import pinnacle_drops as pd
import results_extra as rx

ROOT = Path(__file__).resolve().parents[1]
BOX = 'previsoes'
SITE = 'https://nunovinhas-creator.github.io/goal-roi/pinnacle.html#previsoes'
FONTE = 'https://www.football-data.co.uk/mmz4281/%s/%s.csv'
HORA, ESPERA_ATE, FIM = 9, 10, 6         # mensagem a partir das 09:00; até às 10:00 espera por perfis novos; jogos até às 06:00 do dia seguinte
ANTES_MIN = 10                           # só jogos que começam daqui a mais de 10 min
FRESCA_MIN = 90                          # a odd tem de ter sido vista na última hora e meia
ODD_MIN, NA_MENSAGEM, OVERS = 1.20, 12, 4
ULTIMOS, MINIMO, ENCOLHE, LIGA_JOGOS = 20, 8, 3, 400
DIAS = 21                                # dias guardados jogo a jogo; os mais antigos ficam só somados
LIMITE = 3900                            # o Telegram recusa mensagens com mais de 4096 caracteres

# família, nome, chave de liquidação
MERCADOS = (('resultado', 'Casa vence', 'ml|home'), ('resultado', 'Fora vence', 'ml|away'), ('resultado', '1X', 'dc|1x'), ('resultado', 'X2', 'dc|x2'),
            ('golos', 'Mais de 1,5', 'tot|1.5|over'), ('golos', 'Mais de 2,5', 'tot|2.5|over'), ('golos', 'Mais de 3,5', 'tot|3.5|over'),
            ('golos', 'Menos de 2,5', 'tot|2.5|under'), ('golos', 'Menos de 3,5', 'tot|3.5|under'),
            ('equipa', 'Casa marca', 'tt|home|0.5|over'), ('equipa', 'Fora marca', 'tt|away|0.5|over'),
            ('equipa', 'Casa marca 2+', 'tt|home|1.5|over'), ('equipa', 'Fora marca 2+', 'tt|away|1.5|over'))
CHAVE = {nome: chave for _, nome, chave in MERCADOS}
FAMILIA = {nome: f for f, nome, _ in MERCADOS}
CONTA = {'Casa vence': lambda a, b: a > b, 'Empate': lambda a, b: a == b, 'Fora vence': lambda a, b: a < b,
         'Mais de 1,5': lambda a, b: a + b > 1, 'Mais de 2,5': lambda a, b: a + b > 2, 'Mais de 3,5': lambda a, b: a + b > 3,
         'Casa marca': lambda a, b: a > 0, 'Fora marca': lambda a, b: b > 0, 'Casa marca 2+': lambda a, b: a > 1, 'Fora marca 2+': lambda a, b: b > 1}


# ------------------------------------------------------------------------------- perfis das equipas
def epoca(dia, atras=0):
    a = dia.year - (dia.month < 7) - atras
    return '%02d%02d' % (a % 100, (a + 1) % 100)


def ler_csv(texto, div):
    """CSV do football-data -> [(dia, div, casa, fora, golos, cantos, cartões)]; cada par é (casa, fora) ou None."""
    par = lambda r, *cs: tuple(sum(int(float(r[c])) for c in lado) for lado in cs)  # noqa: E731
    out = []
    for r in csv.DictReader(io.StringIO(texto)):
        r = {str(k).strip('\ufeff ï»¿'): (v or '').strip() for k, v in r.items() if k}
        try:
            d, m, a = (int(x) for x in r['Date'].split('/'))
            dia = dt.date(a + 2000 if a < 100 else a, m, d)
            golos = par(r, ('FTHG',), ('FTAG',))
        except (KeyError, ValueError):
            continue
        extra = []
        for cs in ((('HC',), ('AC',)), (('HY', 'HR'), ('AY', 'AR'))):
            try:
                extra.append(par(r, *cs))
            except (KeyError, ValueError):
                extra.append(None)
        out.append((dia, div, r['HomeTeam'], r['AwayTeam'], golos, *extra))
    return out


def _memoria(jogos, i):
    """Últimos 20 jogos de cada equipa numa estatística, a dividir pela média da liga antes de cada dia. -> (equipas, ligas)"""
    eq, ligas, dia, espera = collections.defaultdict(lambda: collections.deque(maxlen=ULTIMOS)), collections.defaultdict(lambda: collections.deque(maxlen=LIGA_JOGOS)), None, []

    def fecha():
        for j in espera:
            (c, f), liga, pais = j[i], ligas[j[1]], j[1].rstrip('0123456789')
            if len(liga) >= 60:
                mu = sum(a + b for a, b in liga) / len(liga) / 2
                eq[pais, j[2]].append((c / mu, f / mu, c, f))
                eq[pais, j[3]].append((f / mu, c / mu, f, c))
            liga.append((c, f))
    for j in jogos:
        if j[0] != dia:
            fecha()
            espera, dia = [], j[0]
        if j[i]:
            espera.append(j)
    fecha()
    return eq, ligas


def _indices(v):
    if not v or len(v) < MINIMO:
        return None
    s = [sum(x[k] for x in v) for k in range(4)]
    return [round(math.log((s[k] + ENCOLHE) / (len(v) + ENCOLHE)), 3) for k in (0, 1)] + [round(s[k] / len(v), 2) for k in (2, 3)] + [len(v)]


def perfis(jogos, actuais, nomes):
    """jogos: linhas de `ler_csv` das duas épocas. actuais: {div: equipas desta época}. nomes: {div: {football-data: Pinnacle}}."""
    jogos = sorted(jogos, key=lambda j: j[0])
    (g, lg), (c, lc), (k, lk) = (_memoria(jogos, i) for i in (4, 5, 6))
    media = lambda q: [round(sum(x[s] for x in q) / len(q), 3) for s in (0, 1)] if q else None  # noqa: E731
    ate = {}
    for j in jogos:
        ate[j[1]] = j[0].isoformat()
    ligas, equipas = [], []
    for div in sorted(actuais):
        if len(lg[div]) < 60:
            continue
        ligas.append({'id': div, 'golos': media(lg[div]), 'cantos': media(lc[div]), 'cartoes': media(lk[div]), 'ate': ate[div]})
        pais = div.rstrip('0123456789')
        for t in sorted(actuais[div]):
            x = _indices(g.get((pais, t)))
            if x:
                equipas.append({'l': div, 't': t, 'n': nomes.get(div, {}).get(t, t), 'g': x, 'c': (_indices(c.get((pais, t))) or [None])[:4],
                                'k': (_indices(k.get((pais, t))) or [None])[:4]})
    return {'ate': max(ate.values()) if ate else None, 'ligas': ligas, 'equipas': equipas}


def carrega(nome):
    return json.loads((ROOT / nome).read_text(encoding='utf-8'))


def descarrega(now, abrir=urllib.request.urlopen, pausa=time.sleep):
    """Resultados das duas épocas. A época actual é obrigatória em todas as ligas; levanta OSError se faltar alguma."""
    mapa = carrega('data/perfil_equipas.json')
    jogos, actuais = [], {}
    for div in sorted(set(mapa['ligas'].values())):
        for atras in (1, 0):
            url = FONTE % (epoca(now.date(), atras), div)
            req = urllib.request.Request(url, headers={'User-Agent': 'goal-roi/1.0 (+https://github.com/nunovinhas-creator/goal-roi)'})
            with abrir(req, timeout=20) as r:
                linhas = ler_csv(r.read().decode('latin-1'), div)
            if not atras:
                actuais[div] = {t for j in linhas for t in j[2:4]}
            jogos += linhas
            pausa(.2)
    nomes = {div: {v: k for k, v in eq.items()} for div, eq in mapa['equipas'].items()}
    return perfis(jogos, actuais, nomes)


# ------------------------------------------------------------------------------- o que costuma acontecer em jogos parecidos
def base():
    """docs/perfil-jogos.csv em colunas: cinco medidas e os golos de cada equipa."""
    linhas = (ln.split(',') for ln in (ROOT / 'docs/perfil-jogos.csv').read_text(encoding='utf-8').split('\n')[1:] if ln)
    return list(zip(*([int(x) for x in c[:5] + c[9:11]] for c in linhas)))


def historico(q, dados, modelo):
    """q: as cinco medidas do jogo (centésimos de logaritmo). -> {mercado: probabilidade}, já corrigida."""
    w = [1 / s ** 2 for s in modelo['dp'][0]]
    d = [w[0] * (a - q[0]) ** 2 + w[1] * (b - q[1]) ** 2 + w[2] * (c - q[2]) ** 2 + w[3] * (e - q[3]) ** 2 + w[4] * (f - q[4]) ** 2
         for a, b, c, e, f in zip(*dados[:5])]
    k = modelo['vizinhos']
    lim, perto = sorted(d)[k - 1], []
    for i, x in enumerate(d):
        if x <= lim:
            perto.append((dados[5][i], dados[6][i]))
            if len(perto) == k:
                break
    out = {}
    for nome, f in CONTA.items():
        p = min(.99, max(.01, sum(1 for a, b in perto if f(a, b)) / k))
        a, b = modelo['cal'][nome]
        out[nome] = 1 / (1 + math.exp(-(a + b * math.log(p / (1 - p)))))
    s = out['Casa vence'] + out['Empate'] + out['Fora vence']
    casa, empate, fora = (out[x] / s for x in ('Casa vence', 'Empate', 'Fora vence'))
    out.update({'Casa vence': casa, 'Empate': empate, 'Fora vence': fora, '1X': casa + empate, 'X2': empate + fora,
                'Menos de 2,5': 1 - out['Mais de 2,5'], 'Menos de 3,5': 1 - out['Mais de 3,5']})
    return {n: round(out[n], 4) for n in CHAVE}


# ------------------------------------------------------------------------------- Pinnacle sem margem
def sem_margem(odds):
    """Método da potência: (1/odd)^k com k tal que as probabilidades somam 1."""
    a, b = .2, 5.
    for _ in range(60):
        k = (a + b) / 2
        a, b = (k, b) if sum((1 / o) ** k for o in odds) > 1 else (a, k)
    return [(1 / o) ** k for o in odds]


def pinnacle(ev, now):
    """{mercado: probabilidade} pelas odds em vigor. Linhas retiradas, de um só lado ou por ver há muito tempo ficam de fora."""
    visto, gone = pd.utc(ev.get('last_seen')), ev.get('gone') or {}
    if not visto or now - visto > dt.timedelta(minutes=FRESCA_MIN):
        return {}
    odd = {k: v[-1][1] for k, v in (ev.get('mk') or {}).items() if v and k not in gone}
    out = {}
    if all('ml|' + s in odd for s in ('home', 'draw', 'away')):
        h, d, a = sem_margem([odd['ml|' + s] for s in ('home', 'draw', 'away')])
        out.update({'Casa vence': h, 'Fora vence': a, '1X': h + d, 'X2': d + a})
    for nome, chave in CHAVE.items():
        if chave[:2] not in ('to', 'tt'):
            continue
        outro = mkt.opposite(chave)
        if chave in odd and outro in odd:
            out[nome] = sem_margem([odd[chave], odd[outro]])[0]
    return {k: round(v, 4) for k, v in out.items()}


def escolhas(p):
    """O mercado mais provável de cada família, com odd mínima de ODD_MIN ou mais. Do maior acerto para o menor."""
    out = []
    for f in ('resultado', 'golos', 'equipa'):
        c = [(v, n) for n, v in p.items() if FAMILIA[n] == f and v <= 1 / ODD_MIN]
        if c:
            out.append(max(c))
    return [n for _, n in sorted(out, reverse=True)]


# ------------------------------------------------------------------------------- registo do dia
def _equipa(perf, mapa, aliases, div, nome):
    t = (mapa['equipas'].get(div) or {}).get(nome)
    c = [e for e in perf.get('equipas') or [] if e['l'] == div and (e['t'] == t if t else rx.same_team(nome, e['t'], aliases))]
    return c[0] if len(c) == 1 else None


def medidas(casa, fora, liga):
    return [100 * x for x in (*casa['g'][:2], *fora['g'][:2], math.log(sum(liga['golos']) / 2))]


def candidatos(state, now, ligas):
    """[(id, jogo, liga)] das 18 ligas que começam entre agora e as 06:00 de amanhã (Lisboa)."""
    dia = now.astimezone(quedas.LISBOA).date() + dt.timedelta(days=1)
    fim = dt.datetime.combine(dia, dt.time(FIM), quedas.LISBOA)
    out = []
    for eid, ev in (state.get('events') or {}).items():
        div, kickoff = ligas.get(ev.get('league')), pd.utc(ev.get('starts'))
        if div and kickoff and now + dt.timedelta(minutes=ANTES_MIN) < kickoff < fim:
            out.append((eid, ev, div))
    return out


def prever(state, now, jogos, mapa):
    aliases, perf = rx.load_aliases(), state[BOX].get('perfis') or {}
    dados, modelo, out = None, None, {}
    ligas = {x['id']: x for x in perf.get('ligas') or []}
    for eid, ev, div in jogos:
        p = pinnacle(ev, now)
        picks = escolhas(p)
        if not picks:
            continue
        casa, fora = (_equipa(perf, mapa, aliases, div, ev[k]) for k in ('home', 'away'))
        h = {}
        if casa and fora and div in ligas:
            if dados is None:
                dados, modelo = base(), carrega('docs/perfil-modelo.json')
            h = historico(medidas(casa, fora, ligas[div]), dados, modelo)
        guarda = picks + [n for n in ('Mais de 2,5',) if n in p and n not in picks]
        out[eid] = {'kickoff': ev['starts'], 'home': ev['home'], 'away': ev['away'], 'league': ev['league'], 'div': div, 'picks': picks,
                    'p': {n: p[n] for n in guarda}, 'h': {n: h[n] for n in guarda if n in h}}
        if casa and fora:
            out[eid]['eq'] = [casa['n'], fora['n']]
    return out


def overs(jogos):
    """Os quatro jogos com o Mais de 2,5 mais provável."""
    c = sorted(((g['p']['Mais de 2,5'], e) for e, g in jogos.items() if 'Mais de 2,5' in g['p']), reverse=True)
    return [e for _, e in c[:OVERS]] if len(c) >= OVERS else []


def mensagem(dia, d):
    num = lambda x, n=0: ('%.*f' % (n, x)).replace('.', ',')  # noqa: E731
    pct = lambda g, n: '%s %s %% (%s)' % (n, num(100 * g['p'][n]), num(1 / g['p'][n], 2))  # noqa: E731
    nome = lambda g: '%s – %s' % (html.escape(str(g['home'])), html.escape(str(g['away'])))  # noqa: E731
    hora = lambda g: pd.utc(g['kickoff']).astimezone(quedas.LISBOA).strftime('%H:%M')  # noqa: E731
    jogos = d['jogos']
    titulo = '<b>Previsões de %s</b>' % '/'.join(reversed(dia.split('-')[1:]))
    melhores = sorted(jogos.values(), key=lambda g: (-sum(g['p'][n] for n in g['picks']) / len(g['picks']), g['kickoff']))
    fim = []
    if d.get('overs'):
        fim += ['<b>Mais de 2,5 com mais acerto previsto</b>'] + ['%s %s %s' % (hora(jogos[e]), nome(jogos[e]), pct(jogos[e], 'Mais de 2,5')[12:]) for e in d['overs']] + ['']
    fim += ['Entre parênteses, a odd mínima: abaixo dela a casa paga de menos.', '<a href="%s">Todos os jogos e o perfil de cada um</a>' % SITE]
    for n in range(min(NA_MENSAGEM, len(jogos)), 0, -1):
        topo = '%s %s.' % (len(jogos), 'jogo' if len(jogos) == 1 else 'jogos') + (' Os %d mais previsíveis:' % n if n < len(jogos) else '')
        corpo = []
        for g in sorted(melhores[:n], key=lambda g: g['kickoff']):
            corpo += ['<b>%s %s</b>' % (hora(g), nome(g)), ' · '.join(pct(g, x) for x in g['picks']), '']
        texto = '\n'.join([titulo, topo, ''] + corpo + fim)
        if len(texto) <= LIMITE:
            break
    return texto


def actualiza(state, now, obter):
    """Perfis uma vez por dia. Uma falha fica escrita e não pára nada: os perfis anteriores continuam a servir."""
    box = state[BOX]
    hoje = now.astimezone(quedas.LISBOA).date().isoformat()
    if box.get('perfis_dia') == hoje:
        return
    try:
        novo = obter(now)
        if len(novo['equipas']) < 200:
            raise ValueError('só %d equipas com perfil' % len(novo['equipas']))
        box['perfis'], box['perfis_dia'] = novo, hoje
        box.pop('erro', None)
    except (OSError, ValueError, KeyError) as e:
        box['erro'] = '%s: %s' % (pd.iso(now), str(e)[:160] or type(e).__name__)


def notify(state, now, send, obter=descarrega):
    """Uma vez por dia, a partir das 09:00 de Lisboa: actualiza os perfis, prevê, regista e envia. Sem jogos das 18 ligas, ou sem
    odds frescas para eles, não faz nada e volta a ver na recolha seguinte. -> mensagens entregues"""
    box = state.setdefault(BOX, {})
    dias = box.setdefault('dias', {})
    local = now.astimezone(quedas.LISBOA)
    dia = local.date().isoformat()
    if local.hour < HORA:
        return 0
    if dia not in dias:
        mapa = carrega('data/perfil_equipas.json')
        jogos = candidatos(state, now, mapa['ligas'])
        if not jogos:
            return 0
    actualiza(state, now, obter)                           # se falhou, volta a tentar mesmo depois de a mensagem sair
    if dia not in dias:
        if box.get('perfis_dia') != dia and local.hour < ESPERA_ATE:
            return 0                                       # tenta outra vez na recolha seguinte, daqui a 20 min
        jogos = prever(state, now, jogos, mapa)
        if not jogos:
            return 0
        dias[dia] = {'em': pd.iso(now), 'jogos': jogos, 'overs': overs(jogos), 'status': None}
        poda(state)
    d = dias[dia]
    if d['status'] not in (None, 'falhou'):
        return 0
    d['status'] = send(mensagem(dia, d))
    return int(d['status'] == 'entregue')


def settle_mark(state, mark, result):
    for d in ((state.get(BOX) or {}).get('dias') or {}).values():
        if d.get('status') == mark:
            d['status'] = result
            return


# ------------------------------------------------------------------------------- aconteceu?
def _ft(state, eid):
    g = (state.get('games') or {}).get(str(eid)) or {}
    return quedas._score(g)


def _deu(nome, ft):
    return mkt.settle(CHAVE[nome], 2., *ft) > 0


def _soma(state, dias):
    """{família: [n, soma das probabilidades, certas]} e as quádruplas de Mais de 2,5 [dias, certas, soma das probabilidades]."""
    s = {f: [0, 0., 0] for f in ('resultado', 'golos', 'equipa')}
    s['quadrupla'] = [0, 0., 0]
    for d in dias:
        for eid, g in d['jogos'].items():
            ft = _ft(state, eid)
            for n in g['picks'] if ft else ():
                x = s[FAMILIA[n]]
                x[0], x[1], x[2] = x[0] + 1, x[1] + g['p'][n], x[2] + _deu(n, ft)
        fts = [_ft(state, e) for e in d.get('overs') or []]
        if fts and all(fts):
            x = s['quadrupla']
            x[0], x[1], x[2] = x[0] + 1, x[1] + math.prod(d['jogos'][e]['p']['Mais de 2,5'] for e in d['overs']), x[2] + all(sum(f) > 2 for f in fts)
    return s


def _junta(a, b):
    return {k: [x + y for x, y in zip(a.get(k) or [0, 0., 0], b[k])] for k in b}


def poda(state):
    """Só os últimos DIAS dias ficam jogo a jogo; os outros passam para a soma."""
    box = state[BOX]
    velhos = sorted(box['dias'])[:-DIAS]
    if velhos:
        box['soma'] = _junta(box.get('soma') or {}, _soma(state, [box['dias'].pop(d) for d in velhos]))


def public(state, now):
    box = state.get(BOX) or {}
    dias = box.get('dias') or {}
    out = {'hora': HORA, 'odd_min': ODD_MIN, 'desde': min(dias) if dias else None, 'dia': None, 'jogos': [], 'overs': [],
           'perfis': box.get('perfis'), 'erro': box.get('erro'), 'registo': None}
    if not dias:
        return out
    s = _junta(box.get('soma') or {}, _soma(state, dias.values()))
    out['registo'] = {k: {'n': n, 'previsto': round(p / n, 4), 'certas': c} if n else {'n': 0} for k, (n, p, c) in s.items()}
    out['dia'] = max(dias)
    d = dias[out['dia']]
    out.update(em=d['em'], overs=d['overs'], status='entregue' if d['status'] == 'entregue' else 'reservado' if str(d['status']).startswith('a_enviar:') else d['status'])
    for eid, g in d['jogos'].items():
        ev = (state.get('events') or {}).get(eid) or {}
        kickoff = pd.utc(ev.get('starts') or g['kickoff'])
        agora = pinnacle(ev, now) if ev and kickoff > now else {}
        ft = _ft(state, eid)
        out['jogos'].append(dict(g, eid=eid, kickoff=pd.iso(kickoff), agora={n: agora[n] for n in g['p'] if n in agora}, ft=ft,
                                 deu={n: _deu(n, ft) for n in g['p']} if ft else None))
    out['jogos'].sort(key=lambda g: (g['kickoff'], g['home']))
    return out
