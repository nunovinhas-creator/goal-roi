"""«Odds acima da mínima»: procura a odd mais alta entre várias casas e avisa quando paga mais do que a Pinnacle acha justo
(pedido do Nuno, 29/12/2026: «tenta sempre buscar a odd mais alta»).

Fonte: fixtures.csv do football-data.co.uk, público e sem chave. Traz os jogos seguintes das 18 ligas com a odd mais alta e a média do
mercado no 1X2, no Mais/Menos de 2,5 e num handicap. É actualizado à terça (até às 13h00) e à sexta (até às 17h00), por isso a odd tem
sempre a hora a que foi vista e pode já ter mudado. Ambas marcam e os outros golos não vêm no ficheiro.

Regra, medida em 18 529 apostas de 2019/20 a 2025/26 (ADR 0014): por jogo, a sugestão que mais paga acima da mínima, com 50 % ou mais e
odd mínima de 1,40 ou mais. A mínima vem da Pinnacle sem margem, na hora em que a odd foi vista e agora, contando a mais exigente das
duas. A recolha só tem a Pinnacle dos jogos das 26 h seguintes; nos outros a mínima vem da média do mercado sem margem, e a mensagem di-lo.
Só valem odds vistas há menos de três horas, e cada jogo sai uma vez. As que saem ficam registadas à odd vista e são liquidadas, para se
saber se dá lucro. Não aposta dinheiro.
"""
import csv
import datetime as dt
import email.utils
import html
import io
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

import alerta_quedas_multiplas as quedas
import markets as mkt
import pinnacle_drops as pd
import previsoes as pv

BOX = pv.ODDS
URL = 'https://www.football-data.co.uk/fixtures.csv'
DAS, ATE = 9, 21                         # horas de Lisboa em que se vai ver se há odds novas
FRESCA_H = 3
DIAS_A_FRENTE = 5
LONDRES = ZoneInfo('Europe/London')       # a hora dos jogos no ficheiro
NA_MENSAGEM, POR_DIA = 12, 2             # sugestões por mensagem; mensagens por dia, no máximo
TECTO = 1.25                             # odd mais alta acima de 1,25 × a média: provável engano do ficheiro
LOTES = 30                               # lotes guardados jogo a jogo; os mais antigos ficam só somados
CASAS = {'B365': 'Bet365', 'BW': 'bwin', 'BFD': 'Betfair', 'BF': 'Betfair', 'BV': 'BetVictor', 'PP': 'Paddy Power', 'SKB': 'Sky Bet', 'WH': 'William Hill',
         'LB': 'Ladbrokes', 'CL': 'Coral', 'BMGM': 'BetMGM', '1XB': '1xBet'}
# é a mesma aposta: vencer
IGUAIS = {'ah|-0.5|home': 'ml|home', 'ah|0.5|away': 'ml|away'}


# ------------------------------------------------------------------------------- o ficheiro
def _n(r, c):
    try:
        return float(r.get(c) or 0)
    except ValueError:
        return 0.


def ler(texto, divs, desde):
    """fixtures.csv -> {'E0|Hull|Leeds': {'dia', 'k': início, 'o': {chave de liquidação: [mais alta, média, casa ou None]}}}"""
    linhas = csv.DictReader(io.StringIO(texto.lstrip('\ufeff')))
    if not {'Div', 'Date', 'HomeTeam', 'AwayTeam', 'MaxH', 'AvgH'} <= set(linhas.fieldnames or ()):
        raise ValueError('fixtures.csv sem as colunas esperadas')
    out = {}
    for r in linhas:
        try:
            d, m, a = (int(x) for x in r['Date'].split('/'))
            dia = dt.date(a + 2000 if a < 100 else a, m, d)
        except (ValueError, AttributeError):
            continue
        if r['Div'] not in divs or dia < desde:
            continue
        cols = {'ml|home': 'H', 'ml|draw': 'D', 'ml|away': 'A', 'tot|2.5|over': '>2.5', 'tot|2.5|under': '<2.5'}
        try:
            linha = mkt.num(float(r.get('AHh') or 'x'))
            cols.update({'ah|%s|home' % linha: 'AHH', 'ah|%s|away' % linha: 'AHA'})
        except ValueError:
            pass
        o = {}
        for chave, c in cols.items():
            alta, media = _n(r, 'Max' + c), _n(r, 'Avg' + c)
            if 1 < media <= alta <= TECTO * media:
                casa = next((nome for sigla, nome in CASAS.items() if _n(r, sigla + c) == alta), None)
                k = IGUAIS.get(chave, chave)
                if k not in o:
                    o[k] = [alta, media, casa]
                elif alta > o[k][0]:
                    o[k] = [alta, o[k][1], casa]               # a média fica a do 1X2, para as três somarem certo
        try:
            inicio = pd.iso(dt.datetime.combine(dia, dt.time(*map(int, r['Time'].split(':'))), LONDRES))
        except (KeyError, ValueError, TypeError, AttributeError):
            continue
        if o:
            out['%s|%s|%s' % (r['Div'], r['HomeTeam'], r['AwayTeam'])] = {'dia': dia.isoformat(), 'k': inicio, 'o': o}
    return out


def actualiza(state, now, abrir=urllib.request.urlopen):
    """Vai ver se há ficheiro novo. Cada jogo guarda a hora em que as odds dele mudaram. Uma falha fica escrita e não pára nada."""
    box = state.setdefault(BOX, {})
    if not DAS <= now.astimezone(quedas.LISBOA).hour < ATE:
        return
    antes = pd.utc(box.get('visto'))
    pedido = urllib.request.Request(URL, headers={'User-Agent': 'goal-roi/1.0 (+https://github.com/nunovinhas-creator/goal-roi)',
                                                  **({'If-Modified-Since': box['modificado']} if box.get('modificado') and box.get('linhas') else {})})
    try:
        with abrir(pedido, timeout=20) as r:
            texto, modificado = r.read(5_000_000).decode('utf-8-sig', 'replace'), r.headers.get('Last-Modified')
        novas = ler(texto, set(pv.carrega('data/perfil_equipas.json')['ligas'].values()), now.date() - dt.timedelta(days=1))
    except urllib.error.HTTPError as e:
        if e.code == 304:
            box['visto'] = pd.iso(now)
            box.pop('erro', None)
        else:
            box['erro'] = '%s: HTTP %d' % (pd.iso(now), e.code)
        return
    except (OSError, ValueError) as e:
        box['erro'] = '%s: %s' % (pd.iso(now), str(e)[:160] or type(e).__name__)
        return
    try:
        em = email.utils.parsedate_to_datetime(modificado)
        em = em if em.tzinfo else em.replace(tzinfo=dt.timezone.utc)
        em = min(em, now) if em < now + dt.timedelta(hours=1) else None
    except (TypeError, ValueError):
        em = None
    if em is None and antes and now - antes <= dt.timedelta(hours=1):
        em = now                                               # sem hora no ficheiro: mudou desde a última vez que se viu
    velhas = box.get('linhas') or {}
    for k, x in novas.items():
        a = velhas.get(k)
        x['em'] = a['em'] if a and a['o'] == x['o'] else em and pd.iso(em)
    box['linhas'], box['visto'] = novas, pd.iso(now)
    box.pop('erro', None)
    box.pop('modificado', None)
    if modificado:
        box['modificado'] = modificado


# ------------------------------------------------------------------------------- acima da mínima
def _no_momento(ev, t):
    """Odds da Pinnacle em vigor na hora t."""
    out = {}
    for k, v in (ev.get('mk') or {}).items():
        c = [x for x in v or () if pd.utc(x[0]) <= t]
        if c and k not in (ev.get('gone') or {}):
            out[k] = c[-1][1]
    return pv.probabilidades(out)


def acima(linha, ev, now):
    """A sugestão do jogo que mais paga acima da mínima -> (nome, probabilidade, [mais alta, média, casa], conta com a Pinnacle?) ou
    None. ev: o jogo na recolha da Pinnacle, ou None se ela ainda não o segue."""
    em = pd.utc(linha.get('em'))
    if not em or now - em > dt.timedelta(hours=FRESCA_H):
        return None
    agora = pv.pinnacle(ev, now) if ev else {}
    contas = [agora, _no_momento(ev, em)] if agora else [pv.probabilidades({k: x[1] for k, x in linha['o'].items()})]
    melhor = None
    for n, k in pv.CHAVE.items():
        o = linha['o'].get(k)
        if not o or not all(n in c for c in contas):
            continue
        p = min(c[n] for c in contas)                          # a mais exigente
        if pv.PROB_MIN <= p <= 1 / pv.ODD_MIN and o[0] * p >= 1 and (melhor is None or o[0] * p > melhor[2][0] * melhor[1]):
            melhor = n, p, o, bool(agora)
    return melhor


def _seguidos(state, mapa):
    """{'E0|Hull|Leeds': [(id, jogo da recolha)]}"""
    out = {}
    for eid, ev in (state.get('events') or {}).items():
        div = mapa['ligas'].get(ev.get('league'))
        k = div and pv.chave_fd(mapa, div, ev)
        if k:
            out.setdefault(k, []).append((eid, ev))
    return out


def _este(seguidos, chave, kickoff):
    """(id, jogo) da recolha que é este jogo, ou (None, None)."""
    c = [x for x in seguidos.get(chave) or () if abs(pd.utc(x[1]['starts']) - kickoff) < dt.timedelta(hours=36)]
    return c[0] if len(c) == 1 else (None, None)


def novas(state, now, mapa, seguidos):
    """{chave: sugestão} dos jogos que ainda não saíram, no máximo NA_MENSAGEM: ficam as que mais pagam acima da mínima."""
    box = state.get(BOX) or {}
    ja = {(k, g['kickoff'][:7]) for x in (box.get('lotes') or {}).values() for k, g in x['jogos'].items()}
    nomes = {(div, fd): pin for div, eq in mapa['equipas'].items() for pin, fd in eq.items()}
    out = {}
    for chave, linha in (box.get('linhas') or {}).items():
        kickoff = pd.utc(linha['k'])
        if (chave, linha['k'][:7]) in ja or not now + dt.timedelta(minutes=pv.ANTES_MIN) < kickoff < now + dt.timedelta(days=DIAS_A_FRENTE):
            continue
        eid, ev = _este(seguidos, chave, kickoff)
        if ev and pd.utc(ev['starts']) <= now + dt.timedelta(minutes=pv.ANTES_MIN):
            continue
        x = acima(linha, ev, now)
        if x:
            n, p, o, pin = x
            div, casa, fora = chave.split('|')
            out[chave] = {'kickoff': ev['starts'] if ev else linha['k'], 'home': nomes.get((div, casa), casa), 'away': nomes.get((div, fora), fora), 'div': div,
                          'eid': eid, 'n': n, 'p': round(p, 4), 'odd': o[0], 'media': o[1], 'casa': o[2], 'vista': linha['em'], 'pin': pin}
    return dict(sorted(out.items(), key=lambda t: -t[1]['odd'] * t[1]['p'])[:NA_MENSAGEM])


def mensagem(lote, now):
    num = lambda x: ('%.2f' % x).replace('.', ',')  # noqa: E731
    hoje = now.astimezone(quedas.LISBOA).date()

    def quando(iso):
        t = pd.utc(iso).astimezone(quedas.LISBOA)
        return ('hoje' if t.date() == hoje else ('seg.', 'ter.', 'qua.', 'qui.', 'sex.', 'sáb.', 'dom.')[t.weekday()]) + t.strftime(' %H:%M')
    linhas = []
    for g in sorted(lote['jogos'].values(), key=lambda g: (-g['p'], g['kickoff'], g['home'])):
        linhas += ['%.0f %% <b>%s a %s</b>%s, mínima %s%s' % (100 * g['p'], html.escape(pv.por_extenso(g['n'], g)), num(g['odd']), ' na ' + g['casa'] if g['casa'] else '',
                                                              num(1 / g['p']), '' if g['pin'] else ' pela média do mercado'),
                   '%s – %s, %s' % (html.escape(str(g['home'])), html.escape(str(g['away'])), quando(g['kickoff'])), '']
    n = len(lote['jogos'])
    return '\n'.join(['<b>Odds acima da mínima</b>', '%s em que pelo menos uma casa paga acima da odd justa. Odds vistas %s.' % (
        '1 jogo' if n == 1 else '%d jogos' % n, quando(max(g['vista'] for g in lote['jogos'].values()))), ''] + linhas +
        ['As odds mudam: se a tua casa der menos do que a mínima, não vale.', '<a href="%s">Registo do que saiu e do que deu</a>' % pv.SITE])


def notify(state, now, send, abrir=urllib.request.urlopen):
    """Vê se há odds novas e avisa das que pagam acima da mínima. -> mensagens entregues"""
    actualiza(state, now, abrir)
    box, mapa = state[BOX], pv.carrega('data/perfil_equipas.json')
    lotes, seguidos = box.setdefault('lotes', {}), _seguidos(state, mapa)
    for x in lotes.values():
        for chave, g in x['jogos'].items():
            if not g['eid']:                                   # jogo que a recolha ainda não seguia quando saiu
                g['eid'] = _este(seguidos, chave, pd.utc(g['kickoff']))[0]
    dia = now.astimezone(quedas.LISBOA).date().isoformat()
    ultimo = lotes[max(lotes)] if lotes else None
    if ultimo and ultimo['status'] == 'falhou' and now - pd.utc(ultimo['em']) <= dt.timedelta(hours=FRESCA_H):
        ultimo['status'] = send(mensagem(ultimo, now))         # a mensagem não saiu: tenta outra vez enquanto as odds são recentes
        return int(ultimo['status'] == 'entregue')
    if sum(x['dia'] == dia for x in lotes.values()) >= POR_DIA:
        return 0
    jogos = novas(state, now, mapa, seguidos)
    if not jogos:
        return 0
    lote = lotes[pd.iso(now)] = {'em': pd.iso(now), 'dia': dia, 'jogos': jogos, 'status': None}
    poda(state)
    lote['status'] = send(mensagem(lote, now))
    return int(lote['status'] == 'entregue')


def settle_mark(state, mark, result):
    for x in ((state.get(BOX) or {}).get('lotes') or {}).values():
        if x.get('status') == mark:
            x['status'] = result
            return


# ------------------------------------------------------------------------------- registo
def _lucro(state, g):
    ft = pv._ft(state, g['eid'])
    return None if not ft else mkt.settle(pv.CHAVE[g['n']], g['odd'], *ft)


def _soma(state, lotes):
    """[com resultado, soma das probabilidades, certas, devolvidas, lucro em unidades]"""
    s = [0, 0., 0, 0, 0.]
    for x in lotes:
        for g in x['jogos'].values():
            u = _lucro(state, g)
            if u is not None:
                s = [s[0] + 1, s[1] + (g['p'] if u else 0), s[2] + (u > 0), s[3] + (u == 0), s[4] + u]
    return s


def poda(state):
    box = state[BOX]
    velhos = sorted(box['lotes'])[:-LOTES]
    if velhos:
        box['soma'] = [a + b for a, b in zip(box.get('soma') or [0, 0., 0, 0, 0.], _soma(state, [box['lotes'].pop(k) for k in velhos]))]


def public(state, now):
    box = state.get(BOX) or {}
    lotes = box.get('lotes') or {}
    n, p, certas, devolvidas, lucro = (a + b for a, b in zip(box.get('soma') or [0, 0., 0, 0, 0.], _soma(state, lotes.values())))
    jogos = []
    for x in sorted(lotes.values(), key=lambda x: x['em'], reverse=True)[:8]:
        for g in x['jogos'].values():
            ft, u = pv._ft(state, g['eid']), _lucro(state, g)
            ev = (state.get('events') or {}).get(g['eid']) or {}
            jogos.append(dict(g, saiu=x['em'], kickoff=ev.get('starts') or g['kickoff'], nome=pv.por_extenso(g['n'], g), ft=ft,
                              deu=None if u is None else 'devolvida' if u == 0 else u > 0))
    valem = n - devolvidas
    return {'visto': box.get('visto'), 'erro': box.get('erro'), 'jogos': jogos,
            'registo': {'n': n, 'certas': certas, 'devolvidas': devolvidas, 'previsto': round(p / valem, 4) if valem else None, 'lucro': round(lucro, 2)}}
