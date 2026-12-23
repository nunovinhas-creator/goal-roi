"""Prova 5c: o que cresce com qualquer formato. Uso: ensaio_calculo.py PASTA MULTIPLO_ODDSPAPI MULTIPLO_PINNAPI

Tempo do pensador, do cérebro, dos relatórios públicos e do extracto do Backtest com os estados aumentados. Sem rede.
"""
import datetime as dt
import json
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'scripts'))
import backtest_hist as bh  # noqa: E402
import pinnacle_drops as pd  # noqa: E402
import pinnapi_live as lv  # noqa: E402
from ensaio_tempos import aumentar  # noqa: E402

D, xo, xa = Path(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
now = dt.datetime(2026, 12, 22, 19, 40, tzinfo=dt.timezone.utc)
r = []


def passo(nome, f):
    t = time.time()
    v = f()
    r.append('%s %.1f s' % (nome, time.time() - t))
    return v


txt = [(D/n).read_bytes() if x == 1 else aumentar((D/n).read_bytes(), n, x) for n, x in (('pinnacle_estado.json', xo), ('pinnapi_estado.json', xa))]
odds, api = passo('abrir os dois', lambda: [json.loads(t) for t in txt])
hist = list(odds['games'].values())
passo('pensador', lambda: lv.th.step(api, now, hist, lv.lines_of, log=lambda *a: None))
passo('cérebro', lambda: lv.br.step(api, now, hist, log=lambda *a: None))
passo('público pinnapi', lambda: lv.public(api, now))
passo('público OddsPapi', lambda: pd.public(odds, now))
passo('extractos', lambda: (bh.build(odds, 'pinnacle'), bh.build(api, 'pinnapi')))
print('×%g/×%g (%d + %d jogos): %s | pico %.1f GiB' % (xo, xa, len(hist), len(api['games']), ' | '.join(r),
                                                       resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/2**20))
