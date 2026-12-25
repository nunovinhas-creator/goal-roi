"""Cruzamento com a Pinnacle: probabilidade sem margem, combinação com o modelo, EDGE, EV e filtro de odd."""
import math

EPS = 1e-6


def sem_margem(odds):
    """Normalização proporcional: p_i = (1/odd_i) / soma(1/odd)."""
    inv = [1 / o for o in odds]
    s = sum(inv)
    return tuple(x / s for x in inv)


def logit(p):
    p = min(max(p, EPS), 1 - EPS)
    return math.log(p / (1 - p))


def combinar2(p_pin, p_mod, coef):
    """logit p = α + b·logit p_Pin + c·(logit p_mod - logit p_Pin)."""
    a, b, c = coef
    z = logit(p_pin)
    return 1 / (1 + math.exp(-(a + b * z + c * (logit(p_mod) - z))))


def combinar3(p_pin, p_mod, coef):
    """O mesmo para casa/empate/fora: coef = (α_casa, α_fora, b, c); o empate tem α = 0."""
    ac, af, b, c = coef
    z = [al + b * math.log(max(p, EPS)) + c * (math.log(max(q, EPS)) - math.log(max(p, EPS))) for al, p, q in zip((ac, 0.0, af), p_pin, p_mod)]
    m = max(z)
    e = [math.exp(v - m) for v in z]
    return tuple(v / sum(e) for v in e)


def escolher(probs, odds, ev_min, odd_min):
    """A selecção com maior EV do mercado, se cumprir o EV e a odd mínimos. -> (índice, EV) ou None. No máximo uma por mercado e jogo."""
    v = [(p * o - 1, i) for i, (p, o) in enumerate(zip(probs, odds)) if o >= odd_min]
    if not v:
        return None
    e, i = max(v)
    return (i, e) if e >= ev_min else None


def comparar(p_mod, p_pin, odd):
    return {'edge': p_mod - p_pin, 'ev': p_mod * odd - 1}
