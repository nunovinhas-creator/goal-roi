"""Leitura dos CSV do Football-Data (ficheiros locais, nunca versionados aqui).

Um valor em falta fica None. Nunca passa a zero: um remate vazio não é um jogo sem remates.
"""
import csv
import datetime as dt
import hashlib
from pathlib import Path

DIVISOES = ('B1', 'D1', 'D2', 'E0', 'E1', 'E2', 'E3', 'F1', 'F2', 'G1', 'I1', 'I2', 'N1', 'P1', 'SC0', 'SP1', 'SP2', 'T1')
ACIMA = {'E1': 'E0', 'E2': 'E1', 'E3': 'E2', 'D2': 'D1', 'I2': 'I1', 'SP2': 'SP1', 'F2': 'F1'}      # divisão imediatamente superior
ODDS = {'pin': {'1x2': ('PSH', 'PSD', 'PSA'), '1x2_f': ('PSCH', 'PSCD', 'PSCA'), 'ou': ('P>2.5', 'P<2.5'), 'ou_f': ('PC>2.5', 'PC<2.5'),
                'ah': ('PAHH', 'PAHA'), 'ah_f': ('PCAHH', 'PCAHA')},
        'bfe': {'1x2': ('BFEH', 'BFED', 'BFEA'), '1x2_f': ('BFECH', 'BFECD', 'BFECA'), 'ou': ('BFE>2.5', 'BFE<2.5'), 'ou_f': ('BFEC>2.5', 'BFEC<2.5')},
        'x1': {'1x2': ('1XBH', '1XBD', '1XBA')}}


def numero(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x and abs(x) != float('inf') else None


def odd(v):
    x = numero(v)
    return x if x and x > 1 else None


def data(s):
    for f in ('%d/%m/%Y', '%d/%m/%y'):
        try:
            return dt.datetime.strptime(s, f).date()
        except (TypeError, ValueError):
            pass
    return None


def corte(d):
    """Último dia cujos resultados já se conheciam quando a odd foi recolhida (sexta: jogos de sexta a segunda; terça: de terça a quinta)."""
    w = d.weekday()
    if w == 0:
        return d - dt.timedelta(4)
    return d - dt.timedelta(w - 3) if w >= 4 else d - dt.timedelta(w)


def _texto(p):
    b = Path(p).read_bytes()
    try:
        return b.decode('utf-8-sig')
    except UnicodeDecodeError:
        return b.decode('latin-1')


def _grupo(r, cols):
    v = tuple(odd(r.get(c)) for c in cols)
    return v if all(v) else None


def ler_csv(p, epoca):
    """Jogos de um CSV, por data. Só entram linhas com data, equipas e resultado."""
    out = []
    for r in csv.DictReader(_texto(p).splitlines()):
        d, gc, gf = data(r.get('Date')), numero(r.get('FTHG')), numero(r.get('FTAG'))
        casa, fora = (r.get('HomeTeam') or '').strip(), (r.get('AwayTeam') or '').strip()
        if d is None or gc is None or gf is None or not casa or not fora:
            continue
        par = lambda a, b: None if numero(r.get(a)) is None or numero(r.get(b)) is None else (numero(r.get(a)), numero(r.get(b)))
        out.append({'div': r.get('Div') or Path(p).stem, 'epoca': epoca, 'data': d, 'corte': corte(d), 'casa': casa, 'fora': fora,
                    'golos': (int(gc), int(gf)), 'enquadrados': par('HST', 'AST'), 'xg': par('HxG', 'AxG'), 'linha_ah': numero(r.get('AHh')), 'linha_ah_f': numero(r.get('AHCh')),
                    'odds': {f: {m: _grupo(r, c) for m, c in g.items()} for f, g in ODDS.items()}})
    return sorted(out, key=lambda j: (j['data'], j['casa'], j['fora']))


def ler(pasta, epocas):
    """{(divisão, época): [jogos]} a partir de PASTA/<época>/<divisão>.csv."""
    return {(d, e): ler_csv(Path(pasta) / e / (d + '.csv'), e) for e in epocas for d in DIVISOES}


def manifesto(pasta, epocas):
    """Um SHA-256 para o conjunto: muda se mudar um byte de qualquer ficheiro."""
    linhas = ['%s/%s.csv %s' % (e, d, hashlib.sha256((Path(pasta) / e / (d + '.csv')).read_bytes()).hexdigest()) for e in epocas for d in DIVISOES]
    return hashlib.sha256('\n'.join(linhas).encode()).hexdigest()
