"""Cross-Market Lab: contas. Só biblioteca padrão, sem rede e sem estado, para o histórico e o acompanhamento usarem o mesmo código.

Entrada: um jogo como a recolha o guarda, com `starts`, `mk` {selecção: [[hora, odd], ...]} (só quando muda) e `lines`
{linha: [[hora, over, under], ...]}. Tudo é lido «a uma hora T»: só contam preços vistos até T. Nada depois do início.

Unidades: probabilidades sem margem (0 a 1); movimentos em pontos percentuais (pp); expectativas em golos.
"""
import bisect
import datetime as dt
import math
import re
from functools import lru_cache

FAMILIAS = ('tot', 'tt_home', 'tt_away', 'ml', 'ah')
NOMES = {'tot': 'Total de golos', 'tt_home': 'Golos da casa', 'tt_away': 'Golos de fora', 'ml': '1X2', 'ah': 'Handicap'}
JANELA = 120                    # minutos do movimento recente
ALTA, INTERMEDIA = 30, 120      # idade da cotação, em minutos
MAX_GOLOS = 14


def ts(s):
    if isinstance(s, (int, float)):
        return float(s)
    return dt.datetime.fromisoformat(re.sub(r'(\.\d{6})\d*', r'\1', s).replace('Z', '+00:00')).timestamp()


# ------------------------------------------------------------------ probabilidades sem margem
def sem_margem(*odds):
    """Normalização proporcional: P(A) = (1/oA) / soma(1/o)."""
    inv = [1 / o for o in odds]
    s = sum(inv)
    return tuple(x / s for x in inv)


def margem(*odds):
    return sum(1 / o for o in odds) - 1


# ------------------------------------------------------------------ Poisson
def partes(linha):
    return (linha - .25, linha + .25) if round(linha * 4) % 2 else (linha,)


def poisson(lam):
    p, out = math.exp(-lam), []
    for k in range(MAX_GOLOS + 1):
        out.append(p)
        p *= lam / (k + 1)
    return out


def _justa(ganha, perde):
    """Probabilidade que corresponde à odd justa, com devoluções e meias apostas: 1/odd = W / (W + L)."""
    return ganha / (ganha + perde) if ganha + perde > 0 else .5


def prob_over(lam, linha):
    p = poisson(lam)
    w = perde = 0.0
    for x in partes(linha):
        w += sum(v for k, v in enumerate(p) if k > x)
        perde += sum(v for k, v in enumerate(p) if k < x)
    return _justa(w, perde)


@lru_cache(maxsize=200000)
def _lam(p, linha):
    a, b = .02, 9.0
    for _ in range(40):
        m = (a + b) / 2
        if prob_over(m, linha) < p:
            a = m
        else:
            b = m
    return (a + b) / 2


def lam_de(p, linha):
    """Expectativa de golos (Poisson) que dá a probabilidade `p` de Over na linha."""
    return _lam(round(p, 5), float(linha))


def diferenca(total, sup):
    """{golos casa - golos fora: probabilidade} com Poisson independentes."""
    h, a = poisson(max(.01, (total + sup) / 2)), poisson(max(.01, (total - sup) / 2))
    d = {}
    for i, x in enumerate(h):
        for j, y in enumerate(a):
            d[i - j] = d.get(i - j, 0) + x * y
    return d


@lru_cache(maxsize=200000)
def _sup(total, alvo, tipo, linha):
    a, b = -total + .02, total - .02
    for _ in range(22):
        m = (a + b) / 2
        d = diferenca(total, m)
        if tipo == 'ml':
            v = _justa(sum(p for k, p in d.items() if k > 0), sum(p for k, p in d.items() if k < 0))
        else:
            v = _justa(sum(p for x in partes(linha) for k, p in d.items() if k + x > 0),
                       sum(p for x in partes(linha) for k, p in d.items() if k + x < 0))
        if v < alvo:
            a = m
        else:
            b = m
    return (a + b) / 2


def sup_de(total, alvo, tipo, linha=0.0):
    """Vantagem da casa em golos que dá a probabilidade observada (1X2 sem empate, ou handicap na linha)."""
    return _sup(round(total, 2), round(alvo, 4), tipo, float(linha))


# ------------------------------------------------------------------ leitura do jogo a uma hora
class Jogo:
    def __init__(self, e, visto=False):
        """visto=True (só para mostrar): a última fotografia do jogo também confirma as linhas que ainda vinham nela."""
        self.id, self.inicio = str(e.get('event_id')), ts(e['starts'])
        self.casa, self.fora, self.liga = e.get('home'), e.get('away'), e.get('league')
        self.s, self.provas = {}, {}
        for k, rs in (e.get('mk') or {}).items():
            v = sorted((ts(r[0]), float(r[1])) for r in rs)
            v = [x for x in v if x[0] < self.inicio]              # nada depois do início
            if v:
                self.s[k] = ([x[0] for x in v], [x[1] for x in v])
                self.provas[k] = set(self.s[k][0])
        for linha, rs in (e.get('lines') or {}).items():          # a linha só é gravada com os dois lados presentes
            for lado in ('over', 'under'):
                k = 'tot|%g|%s' % (float(linha), lado)
                if k in self.s:
                    self.provas[k] |= {t for t in (ts(r[0]) for r in rs) if t < self.inicio}
        self.provas = {k: sorted(v) for k, v in self.provas.items()}
        self.mercados = {}
        for k in self.s:
            m, lado = k.rsplit('|', 1)
            self.mercados.setdefault(m, {})[lado] = k
        self.instantes = sorted({t for v in self.provas.values() for t in v})
        self.saidas = {k: (ts(v) if v else 0.0) for k, v in (e.get('gone') or {}).items()}      # última hora em que vinham
        if visto and e.get('last_seen'):
            u = min(ts(e['last_seen']), self.inicio - 1)
            for k in self.provas:
                if k not in self.saidas and u >= self.provas[k][-1]:
                    self.provas[k].append(u)

    def retirada(self, k, t):
        """A linha já tinha desaparecido a t? Só se sabe desde 22/12/2026; sem registo, considera-se que vinha."""
        if k not in self.saidas or self.saidas[k] >= t:
            return False
        i = bisect.bisect_right(self.instantes, self.saidas[k] + 1)
        return i < len(self.instantes) and self.instantes[i] <= t

    def odd(self, k, t):
        """(odd em vigor em t, hora da última mudança, nº de mudanças até t) ou None."""
        s = self.s.get(k)
        i = bisect.bisect_right(s[0], t) if s else 0
        return (s[1][i - 1], s[0][i - 1], i) if i else None

    def prova(self, k, t):
        """Última hora ≤ t em que se sabe que a selecção vinha na fotografia (mudou ou foi confirmada)."""
        p = self.provas.get(k) or ()
        i = bisect.bisect_right(p, t)
        return p[i - 1] if i else None

    def par(self, mercado, t):
        """Mercado a t: {'p': prob. sem margem do 1.º lado, 'odds', 'idade' (min), 'parada' (min), 'n', 'margem'}."""
        lados = self.mercados.get(mercado) or {}
        ordem = ('home', 'draw', 'away') if mercado == 'ml' else ('home', 'away') if mercado.startswith('ah') else ('over', 'under')
        if any(x not in lados or self.retirada(lados[x], t) for x in ordem):
            return None
        o = [self.odd(lados[x], t) for x in ordem]
        if any(x is None for x in o):
            return None
        odds = [x[0] for x in o]
        visto = max(self.prova(lados[x], t) for x in ordem)        # os lados de uma linha vêm sempre juntos
        return {'p': sem_margem(*odds)[0], 'odds': odds, 'idade': (t - visto) / 60, 'parada': (t - max(x[1] for x in o)) / 60,
                'n': max(x[2] for x in o), 'margem': margem(*odds)}

    def linha(self, prefixo, t):
        """Linha principal (probabilidade mais perto de 50 %) de tot, tt|home, tt|away ou ah."""
        melhor = None
        for m in self.mercados:
            if not m.startswith(prefixo + '|'):
                continue
            x = self.par(m, t)
            if x and (melhor is None or abs(x['p'] - .5) < abs(melhor[1]['p'] - .5)):
                melhor = (m, x)
        return melhor

    def familia(self, f, t):
        if f == 'ml':
            x = self.par('ml', t)
            return ('ml', x) if x else None
        return self.linha({'tot': 'tot', 'tt_home': 'tt|home', 'tt_away': 'tt|away', 'ah': 'ah'}[f], t)


def linha_de(mercado):
    return float(mercado.rsplit('|', 1)[1]) if '|' in mercado else 0.0


def expectativas(j, t):
    """Golos esperados a t: total (linha geral), casa e fora (golos por equipa) e vantagem da casa por três vias."""
    out = {}
    for f, nome in (('tot', 'total'), ('tt_home', 'casa'), ('tt_away', 'fora')):
        x = j.familia(f, t)
        out[nome] = lam_de(x[1]['p'], linha_de(x[0])) if x else None
    if out['casa'] is not None and out['fora'] is not None:
        out['soma'] = out['casa'] + out['fora']
        out['sup_tt'] = out['casa'] - out['fora']
    base = out['total'] or out.get('soma')
    if base:
        ml, ah = j.familia('ml', t), j.familia('ah', t)
        if ml:
            h, _, a = sem_margem(*ml[1]['odds'])
            out['sup_ml'] = sup_de(base, h / (h + a), 'ml')
        if ah:
            out['sup_ah'] = sup_de(base, ah[1]['p'], 'ah', linha_de(ah[0]))
    if out.get('total') and out.get('soma'):
        out['desvio'] = 100 * math.log(out['soma'] / out['total'])     # % de diferença entre golos por equipa e linha geral
    return out


def qualidade(idade):
    return 'alta' if idade <= ALTA else 'intermédia' if idade <= INTERMEDIA else 'baixa'


def frescura(j, t):
    """Market Freshness Score, 0 a 100, com as parcelas à vista. Separa «sem informação» de «sem movimento»."""
    fam = {f: j.familia(f, t) for f in FAMILIAS}
    com = {f: x[1] for f, x in fam.items() if x}
    if 'tot' not in com:
        return None
    idade = com['tot']['idade']
    linhas = [(m, j.par(m, t)) for m in j.mercados if m.startswith('tot|')]
    linhas = [(linha_de(m), x) for m, x in linhas if x]
    lam = lam_de(com['tot']['p'], linha_de(fam['tot'][0]))
    erro = [100 * abs(prob_over(lam, L) - x['p']) for L, x in linhas]
    ult = max((x['idade'] for x in com.values()), default=0)
    p = {'idade': max(0, 1 - idade / 180), 'familias': len(com) / 5, 'linhas': min(1, len(linhas) / 5),
         'coerencia': max(0, 1 - (sum(erro) / len(erro)) / 5), 'par': max(0, 1 - (ult - min(x['idade'] for x in com.values())) / 180)}
    nota = 100 * (.4 * p['idade'] + .2 * p['familias'] + .1 * p['linhas'] + .15 * p['coerencia'] + .15 * p['par'])
    return {'nota': round(nota, 1), 'parcelas': {k: round(v, 3) for k, v in p.items()}, 'idade': round(idade, 1),
            'parada': round(com['tot']['parada'], 1), 'mudancas': com['tot']['n'], 'linhas': len(linhas),
            'qualidade': qualidade(idade)}


def movimento(j, f, t, janela=JANELA):
    """Movimento da família em pp na linha principal a t, entre t-janela e t. Positivo = Over, casa ou favorito casa.
    Devolve (pp, mercado, a, b) ou None se não havia preço no início da janela."""
    b = j.familia(f, t)
    if not b:
        return None
    a = j.par(b[0], t - 60 * janela)
    return (100 * (b[1]['p'] - a['p']), b[0], a, b[1]) if a else None


def fecho(j, mercado):
    """Probabilidade justa do 1.º lado no último preço antes do início. Se a linha deixou de vir e as outras continuaram a mudar,
    usa a expectativa da linha principal ao fecho. -> (p, 'directo' | 'derivado')"""
    t = j.inicio - 1
    x = j.par(mercado, t)
    prefixo = mercado.rsplit('|', 1)[0]
    outras = [j.par(m, t) for m in j.mercados if m.startswith(prefixo + '|')]
    mais = min((o['parada'] for o in outras if o), default=0)
    if x and x['parada'] <= mais + 1:
        return x['p'], 'directo'
    principal = j.linha(prefixo, t)
    if x and x['idade'] <= min((o['idade'] for o in outras if o), default=0) + 1:
        return x['p'], 'directo'
    vivas = [(m, o) for m, o in ((m, j.par(m, t)) for m in j.mercados if m.startswith(prefixo + '|')) if o and o['parada'] <= mais + 1]
    if not vivas:
        return (x['p'], 'directo') if x else None
    principal = min(vivas, key=lambda z: abs(z[1]['p'] - .5))
    return prob_over(lam_de(principal[1]['p'], linha_de(principal[0])), linha_de(mercado)), 'derivado'


# ------------------------------------------------------------------ Cross-Market Echo
def percurso(j, mercado, t, janela=JANELA):
    """Percurso da probabilidade de um mercado na janela: (líquido em pp, persistência 0-1, hora do 1.º movimento ≥ 0,5 pp)."""
    t0 = t - 60 * janela
    a = j.par(mercado, t0)
    b = j.par(mercado, t)
    if not a or not b:
        return None
    horas = sorted({h for k in (j.mercados[mercado]).values() for h in j.s[k][0] if t0 < h <= t})
    ant, soma, primeiro = a['p'], 0.0, None
    for h in horas:
        p = j.par(mercado, h)['p']
        soma += abs(p - ant)
        if primeiro is None and abs(p - a['p']) >= .005:
            primeiro = h
        ant = p
    liq = b['p'] - a['p']
    return 100 * liq, (abs(liq) / soma if soma > 1e-9 else 0.0), primeiro


def eco(j, t):
    """Parcelas do Echo a t. Os mercados estão em dois blocos, para não contar a mesma informação duas vezes:
    golos por equipa (casa + fora) e resultado (1X2 + handicap). Cada bloco entra como média, com persistência e idade.
      golos      pp dos golos por equipa, na direcção de mais golos
      resultado  pp do favorito a ganhar força (1X2 e handicap)
      proprio    pp da própria linha geral
      concordam  quantas famílias de golos mexeram ≥ 0,5 pp no sentido da maioria
      avanco     minutos entre o 1.º movimento dos golos por equipa e o da linha geral (> 0: os golos por equipa vieram antes)"""
    fam = {f: j.familia(f, t) for f in FAMILIAS}
    if any(v is None for v in fam.values()):
        return None
    pc = {f: percurso(j, fam[f][0], t) for f in FAMILIAS}
    if any(v is None for v in pc.values()):
        return None
    q = {f: max(0.0, 1 - fam[f][1]['idade'] / 180) for f in FAMILIAS}
    golos = sum(pc[f][0] * pc[f][1] * q[f] for f in ('tt_home', 'tt_away'))
    ml = fam['ml'][1]
    h, _, a = sem_margem(*ml['odds'])
    sinal = 1 if h >= a else -1                                     # força do favorito: positivo quando o favorito sobe
    res = sinal * sum(pc[f][0] * pc[f][1] * q[f] for f in ('ml', 'ah')) / 2
    sentidos = [1 if pc[f][0] > 0 else -1 for f in ('tot', 'tt_home', 'tt_away') if abs(pc[f][0]) >= .5]
    eq = [pc[f][2] for f in ('tt_home', 'tt_away') if pc[f][2]]
    return {'golos': golos, 'resultado': res, 'proprio': pc['tot'][0],
            'concordam': max(sentidos.count(1), sentidos.count(-1)) if sentidos else 0,
            'avanco': (pc['tot'][2] - min(eq)) / 60 if eq and pc['tot'][2] else None,
            'familias': {f: {'mercado': fam[f][0], 'pp': round(pc[f][0], 2), 'persistencia': round(pc[f][1], 2),
                             'idade': round(fam[f][1]['idade'], 1), 'primeiro': pc[f][2]} for f in FAMILIAS}}
