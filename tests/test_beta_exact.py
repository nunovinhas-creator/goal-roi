"""P2: the faster beta_cdf/_betacf give bit-identical results to the previous implementation (copied here verbatim)."""
import math
import random
import unittest

from scangoal import insights


def ref_betacf(a, b, x):
    qab, qap, qam, c, d = a + b, a + 1.0, a - 1.0, 1.0, 1.0 - (a + b) * x / (a + 1.0)
    d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        for aa in (m * (b - m) * x / ((qam + m2) * (a + m2)), -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))):
            d = 1.0 + aa * d
            d = 1.0 / (d if abs(d) > 1e-30 else 1e-30)
            c = 1.0 + aa / c
            c = c if abs(c) > 1e-30 else 1e-30
            delta = d * c
            h *= delta
        if abs(delta - 1.0) < 1e-10:
            break
    return h


def ref_beta_cdf(x, a, b):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1.0 - x))
    if x < (a + 1.0) / (a + b + 2.0):
        return front * ref_betacf(a, b, x) / a
    return 1.0 - front * ref_betacf(b, a, 1.0 - x) / b


def ref_beta_ppf(q, a, b):
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ref_beta_cdf(mid, a, b) < q else (lo, mid)
    return (lo + hi) / 2


class BetaExact(unittest.TestCase):
    def cases(self, n, seed):
        rng = random.Random(seed)
        for _ in range(n):
            be = rng.uniform(0.05, 0.95)
            hits, misses = rng.randint(0, 2000) + rng.choice([0, 0.5]), rng.randint(0, 2000) + rng.choice([0, 0.5])
            yield rng.random(), be * insights.PRIOR_WEIGHT + hits, (1 - be) * insights.PRIOR_WEIGHT + misses

    def test_beta_cdf_bit_identical(self):
        for x, a, b in self.cases(4000, 1):
            self.assertEqual(insights.beta_cdf.__wrapped__(x, a, b), ref_beta_cdf(x, a, b), (x, a, b))
        for x in (0.0, 1.0, -0.1, 1e-12, 1 - 1e-12):
            self.assertEqual(insights.beta_cdf.__wrapped__(x, 3.0, 7.0), ref_beta_cdf(x, 3.0, 7.0))

    def test_beta_ppf_bit_identical(self):
        for i, (x, a, b) in enumerate(self.cases(600, 2)):
            q = (0.05, 0.95, x)[i % 3]
            insights.beta_cdf.cache_clear()
            self.assertEqual(insights.beta_ppf.__wrapped__(q, a, b), ref_beta_ppf(q, a, b), (q, a, b))


if __name__ == '__main__':
    unittest.main()
