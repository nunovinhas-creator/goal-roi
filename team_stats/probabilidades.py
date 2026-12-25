"""Da matriz de resultados para os mercados. As chaves e a liquidação são as de scripts/markets.py: não há fórmulas por mercado."""
import sys
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import markets  # noqa: E402

SEM_ODD_PINNACLE = ('btts', 'dc')           # só probabilidade: não há odd Pinnacle recolhida, por isso não há EDGE nem EV


@lru_cache(maxsize=4096)
def _paga(key, n):
    """Para cada resultado: (parte ganha, parte perdida) de uma unidade; o resto é devolvido.

    À odd 2 o lucro é a parte ganha menos a perdida. Nas linhas ,25 e ,75 as duas metades são vizinhas: nunca uma ganha e a outra perde."""
    u = [markets.settle(key, 2.0, x, y) for x in range(n) for y in range(n)]
    return tuple((max(v, 0.0), max(-v, 0.0)) for v in u)


def partes(M, key):
    """(W, L): fracção esperada da aposta que ganha e que perde. W + L < 1 quando há devoluções."""
    n = len(M)
    P = [v for linha in M for v in linha]
    pg = _paga(key, n)
    return sum(p * g for p, (g, _) in zip(P, pg)), sum(p * q for p, (_, q) in zip(P, pg))


def probabilidade(M, key):
    """Probabilidade que corresponde à odd justa: W / (W + L). Igual à do acontecimento quando não há devoluções."""
    w, q = partes(M, key)
    return w / (w + q)


def ev(M, key, odd):
    """Lucro esperado por unidade, à odd dada."""
    if key.split('|')[0] in SEM_ODD_PINNACLE:
        raise ValueError('%s não tem odd Pinnacle recolhida' % key)
    w, q = partes(M, key)
    return w * (odd - 1) - q


def um_x_dois(M):
    return tuple(probabilidade(M, 'ml|' + s) for s in ('home', 'draw', 'away'))
