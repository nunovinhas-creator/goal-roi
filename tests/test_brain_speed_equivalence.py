"""Aceleração do cérebro exploratório (29/11/2026) sem mudar nenhum número.

report.build passou de ~235 s para ~115 s (mesmos dados, relógio fixo) e o report.json ficou igual byte a byte. Estes
testes fixam as três equivalências em que isso assenta, comparando com as implementações anteriores, escritas aqui.
"""
import random
import unittest

from scangoal import eligibility, insights


def old_totals(m):
    """Votes.totals() antes da aceleração: refaz todos os jogos a cada chamada."""
    hits = misses = 0.0
    priced = []
    for key in sorted(m, key=str):
        bets = [m[key][b] for b in sorted(m[key], key=str)]
        hits += sum(u[0] / u[2] for u in bets) / len(bets)
        misses += sum(u[1] / u[2] for u in bets) / len(bets)
        inv = [u[3] / u[4] for u in bets if u[4]]
        if inv:
            priced.append(sum(inv) / len(inv))
    return hits, misses, sum(priced) / len(priced) if priced else None, len(m)


def rows(rng, n):
    return [{'match_id': rng.choice(['a', 'b', ' c', '10', '9', 'z', None, '  ']),
             'market': rng.choice(['O', 'U', None]), 'selection': rng.choice(['x', 'y', ' ']),
             'w': rng.choice([1, -1, 0.5, -0.5, 0, None]), 'odds': rng.choice([1.5, 2.0, None, 1.9, 3.1])}
            for _ in range(n)]


class VotesTotals(unittest.TestCase):
    def test_incremental_totals_equal_full_recomputation(self):
        rng = random.Random(1)
        for _ in range(300):
            v, counted = insights.Votes(), []
            for r in rows(rng, rng.randint(0, 40)):
                v.add(r)
                if r['w'] not in (None, 0) and eligibility.game_identity(r) is not None:
                    counted.append(r)
                if counted and rng.random() < 0.2:
                    v.remove(counted.pop(rng.randrange(len(counted))))
                self.assertEqual(v.totals(), old_totals(v.m))


class PoolComplement(unittest.TestCase):
    def test_totals_without_equals_clustered_of_the_complement(self):
        rng = random.Random(7)
        for _ in range(400):
            pool = rows(rng, rng.randint(0, 60))
            votes = insights.PoolVotes(pool)
            for _ in range(4):
                part = [r for r in pool if rng.random() < 0.3]
                rest = [r for r in pool if not any(r is p for p in part)]
                expected = insights.clustered([r for r in rest if r['w'] is not None])
                got = votes.totals_without(part)
                self.assertEqual(got, expected)
                self.assertEqual(insights.prob_better_totals(insights.clustered([r for r in part if r['w'] is not None]), got),
                                 insights.prob_better(part, rest))


class BetaCache(unittest.TestCase):
    def test_beta_functions_are_pure(self):
        self.assertEqual(insights.beta_cdf(0.4, 3.5, 6.5), insights.beta_cdf.__wrapped__(0.4, 3.5, 6.5))
        self.assertEqual(insights.beta_ppf(0.05, 3.5, 6.5), insights.beta_ppf.__wrapped__(0.05, 3.5, 6.5))


class OutsideTheScientificManifest(unittest.TestCase):
    def test_prospective_code_manifest_is_untouched(self):
        # A aceleração só mexe em insights.py e brain.py, fora do manifesto do registo prospetivo: nenhum code_version novo.
        from scangoal import prospective
        self.assertNotIn('insights.py', prospective.CODE_V2)
        self.assertNotIn('brain.py', prospective.CODE_V2)


if __name__ == '__main__':
    unittest.main()
