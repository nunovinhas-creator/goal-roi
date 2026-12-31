"""«Previsões»: lê os jogos do dia das 18 ligas europeias, prevê o que é mais provável em cada um e manda uma mensagem de manhã
(pedido do Nuno, 29/12/2026: «algo que leia os jogos do dia, faça a previsão e me envie»; a aposta é com ele).

Duas leituras de cada jogo, sempre à vista e nunca misturadas:
  Pinnacle  probabilidade da odd desse momento, sem a margem. É a previsão que conta.
  Perfil    o que aconteceu nos 800 jogos mais parecidos, pelos golos que cada equipa marca e sofre nos últimos 20 jogos de campeonato.
            Explica o jogo; quando discorda da Pinnacle, quem costuma ter razão é a Pinnacle.

Por jogo, no máximo uma sugestão de cada mercado (golos, handicap, ambas marcam, 1X2), a mais provável, e só com odd mínima de 1,40 ou
mais (pedido do Nuno, 29/12) e 50 % ou mais de probabilidade. No 1X2 só o favorito. Medidas do que previa e do que aconteceu: ADR 0013.
Odd mínima = 1 / probabilidade da Pinnacle: a partir daí a casa paga mais do que a Pinnacle acha justo. Não é lucro provado.

Ambas marcam: a recolha não traz essa odd. A probabilidade é calculada a partir do 1X2 e do Mais de 2,5 da Pinnacle, com uma correcção
medida em 26 171 jogos europeus até 2022/23, e vai sempre marcada como estimada.
Handicap: só linhas inteiras e meias até 1,5. Nas inteiras a aposta pode ser devolvida; a percentagem conta só quando não é. O 0 e o +0,5,
quando a Pinnacle não os oferece, saem do 1X2 dela, que diz o mesmo.

Os perfis vêm do football-data.co.uk (CSV públicos, época actual e anterior), uma vez por dia. Se falhar, ficam os últimos; sem nenhuns,
a previsão sai só com a Pinnacle. Corre dentro de scripts/pinnapi_live.py. Não aposta dinheiro e não gasta pedidos da pinnapi.

Há sempre mensagem (pedido do Nuno, 31/12/2026): em dias sem jogos das 18 ligas saem os das outras, assim identificados e sem perfil, com
registo à parte; se não houver nenhuns, uma linha a dizê-lo.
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
BOX, ODDS = 'previsoes', 'melhores_odds'    # ODDS: a odd mais alta de cada jogo, posta no estado por melhores_odds.py
SITE = 'https://nunovinhas-creator.github.io/goal-roi/pinnacle.html#previsoes'
FONTE = 'https://www.football-data.co.uk/mmz4281/%s/%s.csv'
HORA, ESPERA_ATE, FIM = 9, 10, 6         # mensagem a partir das 09:00; até às 10:00 espera por perfis novos; jogos até às 06:00 do dia seguinte
ANTES_MIN = 10                           # só jogos que começam daqui a mais de 10 min
FRESCA_MIN = 90                          # a odd tem de ter sido vista na última hora e meia
ODD_MIN, PROB_MIN, NA_MENSAGEM = 1.40, .5, 6          # NA_MENSAGEM: sugestões por mercado
ULTIMOS, MINIMO, ENCOLHE, LIGA_JOGOS = 20, 8, 3, 400
DIAS = 21                                # dias guardados jogo a jogo; os mais antigos ficam só somados
CORR_AMBAS = (.073, .921)                # logística sobre P(casa marca) × P(fora marca); verificada em 15 832 jogos desde 2023/24
LIMITE = 3900                            # o Telegram recusa mensagens com mais de 4096 caracteres

# família, nome, chave de liquidação. No handicap a chave leva sempre o da equipa da casa.
FAMILIAS = {'golos': 'Golos', 'handicap': 'Handicap', 'ambas': 'Ambas marcam', '1x2': '1X2'}
LINHAS = ('-1.5', '-1', '0', '0.5', '1', '1.5')              # -0,5 é o mesmo que vencer: já está no 1X2
MERCADOS = (('golos', 'Mais de 1,5', 'tot|1.5|over'), ('golos', 'Mais de 2,5', 'tot|2.5|over'), ('golos', 'Mais de 3,5', 'tot|3.5|over'),
            ('golos', 'Menos de 1,5', 'tot|1.5|under'), ('golos', 'Menos de 2,5', 'tot|2.5|under'), ('golos', 'Menos de 3,5', 'tot|3.5|under'),
            ('golos', 'Casa marca', 'tt|home|0.5|over'), ('golos', 'Fora marca', 'tt|away|0.5|over'),
            ('golos', 'Casa marca 2+', 'tt|home|1.5|over'), ('golos', 'Fora marca 2+', 'tt|away|1.5|over'),
            *(('handicap', '%s %s' % (nome, ('+' if x[0] not in '-0' or x == '0.5' else '') + x.replace('-', '−').replace('.', ',')),
               'ah|%s|%s' % (x if lado == 'home' else mkt.num(-float(x)), lado)) for lado, nome in (('home', 'Casa'), ('away', 'Fora')) for x in LINHAS),
            ('ambas', 'Ambas marcam', 'btts|yes'), ('ambas', 'Ambas não marcam', 'btts|no'),
            ('1x2', 'Casa vence', 'ml|home'), ('1x2', 'Empate', 'ml|draw'), ('1x2', 'Fora vence', 'ml|away'))
CHAVE = {nome: chave for _, nome, chave in MERCADOS}
FAMILIA = {nome: f for f, nome, _ in MERCADOS}
CONTA = {'Casa vence': lambda a, b: a > b, 'Empate': lambda a, b: a == b, 'Fora vence': lambda a, b: a < b,
         'Mais de 1,5': lambda a, b: a + b > 1, 'Mais de 2,5': lambda a, b: a + b > 2, 'Mais de 3,5': lambda a, b: a + b > 3,
         'Casa marca': lambda a, b: a > 0, 'Fora marca': lambda a, b: b > 0, 'Casa marca 2+': lambda a, b: a > 1, 'Fora marca 2+': lambda a, b: b > 1,
         'Ambas marcam': lambda a, b: a > 0 and b > 0, 'Casa vence por 2+': lambda a, b: a - b > 1, 'Fora vence por 2+': lambda a, b: b - a > 1}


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
    out.update({'Casa vence': casa, 'Empate': empate, 'Fora vence': fora, 'Ambas não marcam': 1 - out['Ambas marcam'],
                **{'Menos de ' + x: 1 - out['Mais de ' + x] for x in ('1,5', '2,5', '3,5')}})
    for eu, outra, ganha, perde in (('Casa', 'Fora', casa, fora), ('Fora', 'Casa', fora, casa)):
        por2 = min(out[eu + ' vence por 2+'], ganha)
        out.update({eu + ' −1,5': por2, outra + ' +1,5': 1 - por2, eu + ' −1': por2 / (por2 + 1 - ganha), outra + ' +1': (1 - ganha) / (por2 + 1 - ganha),
                    eu + ' 0': ganha / (ganha + perde), eu + ' +0,5': ganha + empate})
    return {n: round(out[n], 4) for n in CHAVE}


# ------------------------------------------------------------------------------- Pinnacle sem margem
def sem_margem(odds):
    """Método da potência: (1/odd)^k com k tal que as probabilidades somam 1."""
    a, b = .2, 5.
    for _ in range(60):
        k = (a + b) / 2
        a, b = (k, b) if sum((1 / o) ** k for o in odds) > 1 else (a, k)
    return [(1 / o) ** k for o in odds]


def golos_esperados(casa, fora, mais25):
    """Golos esperados de cada equipa (Poisson) que dão o Mais de 2,5 e a diferença casa − fora do 1X2."""
    def bissecta(f, a, b):                                     # f cresce com x
        for _ in range(45):
            x = (a + b) / 2
            a, b = (x, b) if f(x) < 0 else (a, x)
        return (a + b) / 2

    def saldo(h, a):
        ph, pa = ([math.exp(-m) * m ** i / math.factorial(i) for i in range(13)] for m in (h, a))
        return sum(ph[i] * pa[j] * ((i > j) - (i < j)) for i in range(13) for j in range(13))
    total = bissecta(lambda t: 1 - math.exp(-t) * (1 + t + t * t / 2) - mais25, .2, 9)
    parte = bissecta(lambda x: saldo(total * x, total * (1 - x)) - (casa - fora), .01, .99)
    return total * parte, total * (1 - parte)


def ambas(casa, fora, mais25):
    h, a = golos_esperados(casa, fora, mais25)
    p = (1 - math.exp(-h)) * (1 - math.exp(-a))
    return 1 / (1 + math.exp(-(CORR_AMBAS[0] + CORR_AMBAS[1] * math.log(p / (1 - p)))))


def probabilidades(odd):
    """{chave: odd} da Pinnacle no mesmo momento -> {mercado: probabilidade sem margem}."""
    out = {}
    if all('ml|' + s in odd for s in ('home', 'draw', 'away')):
        out['Casa vence'], out['Empate'], out['Fora vence'] = sem_margem([odd['ml|' + s] for s in ('home', 'draw', 'away')])
    for nome, chave in CHAVE.items():
        outro = mkt.opposite(chave) if chave[:2] in ('to', 'tt', 'ah') else None
        if outro and chave in odd and outro in odd:
            out[nome] = sem_margem([odd[chave], odd[outro]])[0]
    if 'Casa vence' in out:
        for eu, outra in (('Casa', 'Fora'), ('Fora', 'Casa')):
            v, d = out[eu + ' vence'], out[outra + ' vence']
            out.setdefault(eu + ' 0', v / (v + d))
            out.setdefault(eu + ' +0,5', 1 - d)
    if 'Casa vence' in out and 'Mais de 2,5' in out:
        out['Ambas marcam'] = ambas(out['Casa vence'], out['Fora vence'], out['Mais de 2,5'])
        out['Ambas não marcam'] = 1 - out['Ambas marcam']
    return {k: round(v, 4) for k, v in out.items()}


def pinnacle(ev, now):
    """As probabilidades pelas odds em vigor. Linhas retiradas, de um só lado ou por ver há muito tempo ficam de fora."""
    visto, gone = pd.utc(ev.get('last_seen')), ev.get('gone') or {}
    if not visto or now - visto > dt.timedelta(minutes=FRESCA_MIN):
        return {}
    return probabilidades({k: v[-1][1] for k, v in (ev.get('mk') or {}).items() if v and k not in gone})


POSSIVEIS = [(a, b) for a in range(8) for b in range(8)]


def escolhas(p):
    """No máximo uma sugestão por mercado, com PROB_MIN ou mais e odd mínima de ODD_MIN ou mais. Do maior acerto para o menor.

    As sugestões de um jogo nunca se contradizem: o handicap fica do lado do favorito do 1X2, e tem de haver pelo menos um resultado
    em que todas acertam. Os golos escolhem-se no fim, porque têm mais alternativas."""
    out, resta = [], POSSIVEIS
    for f in ('1x2', 'handicap', 'ambas', 'golos'):
        c = sorted(((v, n) for n, v in p.items() if FAMILIA[n] == f and v >= PROB_MIN), reverse=True)
        if f in ('1x2', 'ambas'):
            c = c[:1]                                          # se o mais provável paga menos de 1,40, o contrário não é sugestão
        if f == 'handicap' and out:
            c = [x for x in c if x[1][:4] == out[0][1][:4]]
        for v, n in c:
            cabem = [r for r in resta if mkt.settle(CHAVE[n], 2., *r) > 0]
            if v <= 1 / ODD_MIN and cabem:
                out.append((v, n))
                resta = cabem
                break
    return [n for _, n in sorted(out, reverse=True)]


# ------------------------------------------------------------------------------- registo do dia
def _equipa(perf, mapa, aliases, div, nome):
    t = (mapa['equipas'].get(div) or {}).get(nome)
    c = [e for e in perf.get('equipas') or [] if e['l'] == div and (e['t'] == t if t else rx.same_team(nome, e['t'], aliases))]
    return c[0] if len(c) == 1 else None


def chave_fd(mapa, div, ev):
    """'E0|Hull|Leeds': o jogo com os nomes do football-data, ou None se alguma equipa não estiver no mapa."""
    c = [(mapa['equipas'].get(div) or {}).get(ev[k]) for k in ('home', 'away')]
    return '|'.join([div, *c]) if all(c) else None


def linha_odds(state, chave, kickoff):
    """As odds mais altas vistas para este jogo, se a data bater certo."""
    x = ((state.get(ODDS) or {}).get('linhas') or {}).get(chave)
    return x if x and abs((dt.date.fromisoformat(x['dia']) - kickoff.date()).days) <= 1 else None


def mais_altas(state, g):
    """{sugestão: [mais alta, média, casa ou None, vista em]}; só 1X2, Mais/Menos de 2,5 e um handicap têm esta odd."""
    x = linha_odds(state, g.get('fd'), pd.utc(g['kickoff']))
    return {n: x['o'][CHAVE[n]] + [x['em']] for n in g['picks'] if CHAVE[n] in x['o']} if x else {}


def medidas(casa, fora, liga):
    return [100 * x for x in (*casa['g'][:2], *fora['g'][:2], math.log(sum(liga['golos']) / 2))]


def candidatos(state, now, ligas, outras=False):
    """[(id, jogo, liga)] das 18 ligas que começam entre agora e as 06:00 de amanhã (Lisboa). outras: os das restantes, com liga None."""
    dia = now.astimezone(quedas.LISBOA).date() + dt.timedelta(days=1)
    fim = dt.datetime.combine(dia, dt.time(FIM), quedas.LISBOA)
    out = []
    for eid, ev in (state.get('events') or {}).items():
        div, kickoff = ligas.get(ev.get('league')), pd.utc(ev.get('starts'))
        if bool(div) != outras and kickoff and now + dt.timedelta(minutes=ANTES_MIN) < kickoff < fim:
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
        out[eid] = {'kickoff': ev['starts'], 'home': ev['home'], 'away': ev['away'], 'league': ev['league'], 'div': div, 'picks': picks,
                    'p': {n: p[n] for n in picks}, 'h': {n: h[n] for n in picks if n in h}, 'fd': chave_fd(mapa, div, ev)}
        if casa and fora:
            out[eid]['eq'] = [casa['n'], fora['n']]
    return out


def por_extenso(nome, g):
    """'Casa −1' -> 'Arsenal −1'; os mercados sem equipa ficam como estão."""
    for lado, eq in (('Casa', g['home']), ('Fora', g['away'])):
        if nome.startswith(lado):
            return str(eq) + nome[4:]
    return nome


def mensagem(dia, d, altas=None):
    """altas: {id do jogo: resultado de `mais_altas`}"""
    altas = altas or {}
    num = lambda x, n=0: ('%.*f' % (n, x)).replace('.', ',')  # noqa: E731
    hora = lambda g: pd.utc(g['kickoff']).astimezone(quedas.LISBOA).strftime('%H:%M')  # noqa: E731
    titulo_dia = '<b>Previsões de %s</b>' % '/'.join(reversed(dia.split('-')[1:]))
    jogos, outras = list(d['jogos'].values()), d.get('outras')
    if not jogos:
        return '%s\nHoje não encontrei jogos por começar com odds que cheguem para uma previsão. A próxima mensagem sai amanhã, a partir das %dh00.' % (titulo_dia, HORA)
    quantos = '%d %s' % (len(jogos), 'jogo' if len(jogos) == 1 else 'jogos')
    dos = {id(g): altas.get(eid) or {} for eid, g in d['jogos'].items()}

    def ha(g, x):
        o = dos[id(g)].get(x)
        return '; há a %s' % num(o[0], 2) if o else ''

    def linhas(f, n):
        c = sorted(((g['p'][x], x, g) for g in jogos for x in g['picks'] if FAMILIA[x] == f), key=lambda t: (-t[0], t[2]['kickoff'], t[2]['home']))
        return ['%s %% (%s%s) <b>%s</b>, %s – %s, %s' % (num(100 * p), num(1 / p, 2), ha(g, x), html.escape(por_extenso(x, g)), html.escape(str(g['home'])), html.escape(str(g['away'])), hora(g) + (' (%s)' % html.escape(str(g['league'])) if outras else ''))
                for p, x, g in c[:n]]
    for n in range(NA_MENSAGEM, 0, -1):
        corpo = []
        for f, titulo in FAMILIAS.items():
            c = linhas(f, n)
            if c:
                corpo += ['<b>%s</b>%s' % (titulo, ' (estimada, sem odd da Pinnacle)' if f == 'ambas' else '')] + c + ['']
        texto = '\n'.join([titulo_dia, '%s. Em cada mercado, as mais prováveis com odd mínima de %s ou mais:' % (
                           'Hoje não há previsões das 18 ligas. <b>Outras ligas</b>: ' + quantos if outras else quantos, num(ODD_MIN, 2)), ''] + corpo +
                          ['Entre parênteses, a odd mínima: abaixo dela a casa paga de menos.' + (' «Há a» é a odd mais alta que vi entre várias casas.' if any(dos.values()) else ''), '<a href="%s">Todos os jogos%s</a>' % (SITE, '' if outras else ' e o perfil de cada um')])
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
    """Uma vez por dia, a partir das 09:00 de Lisboa: actualiza os perfis, prevê, regista e envia. Sem jogos das 18 ligas
    vale o que houver nas outras. Se faltarem os perfis ou não houver nada para prever, volta a ver na recolha seguinte até às 10:00.
    -> mensagens entregues"""
    box = state.setdefault(BOX, {})
    dias = box.setdefault('dias', {})
    local = now.astimezone(quedas.LISBOA)
    dia = local.date().isoformat()
    if local.hour < HORA:
        return 0
    if dia not in dias:
        mapa = carrega('data/perfil_equipas.json')
        jogos = candidatos(state, now, mapa['ligas'])
    actualiza(state, now, obter)                           # se falhou, volta a tentar mesmo depois de a mensagem sair
    if dia not in dias:
        cedo = local.hour < ESPERA_ATE
        if jogos and box.get('perfis_dia') != dia and cedo:
            return 0                                       # tenta outra vez na recolha seguinte, daqui a 20 min
        d = {'em': pd.iso(now), 'jogos': prever(state, now, jogos, mapa), 'status': None}
        if not d['jogos']:
            if cedo and jogos:
                return 0                                   # há jogos das 18 ligas, mas ainda sem odds frescas
            d['jogos'] = prever(state, now, candidatos(state, now, mapa['ligas'], True), mapa)
            if d['jogos']:
                d['outras'] = True
            elif cedo:
                return 0
        dias[dia] = d
        poda(state)
    d = dias[dia]
    if d['status'] not in (None, 'falhou'):
        return 0
    d['status'] = send(mensagem(dia, d, {eid: mais_altas(state, g) for eid, g in d['jogos'].items()}))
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
    """True, False ou None (aposta devolvida: handicap de linha inteira)."""
    u = mkt.settle(CHAVE[nome], 2., *ft)
    return None if u == 0 else u > 0


def _soma(state, dias):
    """{mercado: [sugestões com resultado, soma das probabilidades, certas]}; as devolvidas não contam."""
    s = {f: [0, 0., 0] for f in FAMILIAS}
    for d in dias:
        for eid, g in d['jogos'].items():
            ft = _ft(state, eid)
            for n in g['picks'] if ft else ():
                deu, x = _deu(n, ft), s[FAMILIA[n]]
                if deu is not None:
                    x[0], x[1], x[2] = x[0] + 1, x[1] + g['p'][n], x[2] + deu
    return s


def _junta(a, b):
    return {k: [x + y for x, y in zip(a.get(k) or [0, 0., 0], b[k])] for k in b}


def _registo(state, soma, dias, outras):
    """As outras ligas contam-se à parte: o registo das 18 fica comparável de um dia para o outro."""
    return _junta(soma or {}, _soma(state, [d for d in dias if bool(d.get('outras')) == outras]))


def poda(state):
    """Só os últimos DIAS dias ficam jogo a jogo; os outros passam para a soma."""
    box = state[BOX]
    velhos = sorted(box['dias'])[:-DIAS]
    if velhos:
        saem = [box['dias'].pop(d) for d in velhos]
        for k, outras in (('soma', False), ('soma_outras', True)):
            box[k] = _registo(state, box.get(k), saem, outras)


def public(state, now):
    box = state.get(BOX) or {}
    dias = box.get('dias') or {}
    out = {'hora': HORA, 'odd_min': ODD_MIN, 'desde': min(dias) if dias else None, 'dia': None, 'jogos': [], 'familias': FAMILIAS,
           'perfis': box.get('perfis'), 'erro': box.get('erro'), 'registo': None}
    if not dias:
        return out
    conta = lambda n, p, c: {'n': n, 'previsto': round(p / n, 4), 'certas': c} if n else {'n': 0}  # noqa: E731
    out['registo'] = {k: conta(*x) for k, x in _registo(state, box.get('soma'), dias.values(), False).items()}
    out['registo_outras'] = conta(*map(sum, zip(*_registo(state, box.get('soma_outras'), dias.values(), True).values())))
    out['dia'] = max(dias)
    d = dias[out['dia']]
    out.update(em=d['em'], outras=bool(d.get('outras')), status='entregue' if d['status'] == 'entregue' else 'reservado' if str(d['status']).startswith('a_enviar:') else d['status'])
    for eid, g in d['jogos'].items():
        ev = (state.get('events') or {}).get(eid) or {}
        kickoff = pd.utc(ev.get('starts') or g['kickoff'])
        agora = pinnacle(ev, now) if ev and kickoff > now else {}
        ft = _ft(state, eid)
        out['jogos'].append(dict(g, eid=eid, kickoff=pd.iso(kickoff), agora={n: agora[n] for n in g['p'] if n in agora}, altas=mais_altas(state, g), ft=ft,
                                 familia={n: FAMILIA[n] for n in g['picks']}, nomes={n: por_extenso(n, g) for n in g['picks']},
                                 deu={n: _deu(n, ft) for n in g['p']} if ft else None))
    out['jogos'].sort(key=lambda g: (g['kickoff'], g['home']))
    return out
