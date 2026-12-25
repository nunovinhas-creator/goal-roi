"""Team Stats × Pinnacle: fugas de informação, contas do modelo, liquidação, sinal plantado e ruído. Só dados inventados."""
import copy
import datetime as dt
import hashlib
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

import markets  # noqa: E402
from team_stats import compare, features, model, probabilidades, provider  # noqa: E402

try:                                                    # o CI não tem numpy: lá correm só os testes da parte diária
    import numpy as np
    from team_stats import backtest
except ImportError:
    np = backtest = None

PAR = {'w': 0.5, 'kappa': 10, 'delta': 0.35, 'rho_p2': -0.05, 'B': {'n': 10, 'beta': 0.6, 'k': 10}, 'C': {'n': 5, 'beta': 0.5, 'k': 10},
       'D': {'n': 10, 'beta': 0.2, 'k': 10}, 'E': {'n': 5, 'beta': 0.2, 'k': 10}, 'F': {'n': 10, 'beta': 0.2, 'k': 10, 'beta_v': 0.1, 'k_v': 20}}
EPOCAS = ('1920', '2021', '2122', '2223', '2324', '2425')


def mundo(semente=1, divisoes=('E0', 'E1', 'N1'), epocas=EPOCAS, equipas=16, sabe=1.0, ruido=0.0, fecho=0.5):
    """Campeonatos inventados. A força tem uma parte que toda a gente conhece e outra, independente, de que o mercado só vê a fracção `sabe`;
    o fecho corrige a parte `fecho` do que falta. (Se o mercado visse só uma fracção de tudo, bastava à referência recalibrar a odd.)"""
    r = np.random.default_rng(semente)
    out, forca = {}, {}
    for e in epocas:
        for d in divisoes:
            nomes = ['%s-%02d' % (d, i) for i in range(equipas)]
            for q in nomes:
                forca[q] = 0.6 * forca.get(q, np.zeros((2, 2))) + r.normal(0, .17, (2, 2))        # [conhecida, escondida] × [ataque, defesa]
            voltas = [[(nomes[i], nomes[-1 - i]) for i in range(equipas // 2)]]
            for _ in range(equipas - 2):                # todos contra todos, a uma volta; a segunda troca o campo
                nomes = [nomes[0], nomes[-1]] + nomes[1:-1]
                voltas.append([(nomes[i], nomes[-1 - i]) for i in range(equipas // 2)])
            voltas += [[(b, a) for a, b in v] for v in voltas]
            J, dia = [], dt.date(2000 + int(e[:2]), 8, 14)
            while dia.weekday() != 5:
                dia += dt.timedelta(1)
            for n, v in enumerate(voltas):
                for i, (c, f) in enumerate(v):
                    quando = dia + dt.timedelta(7 * n + (i % 3) - (4 if n % 7 == 6 else 0))
                    def lam(s, C=forca[c], F=forca[f]):
                        (ac, dc), (af, df) = C[0] + s * C[1], F[0] + s * F[1]
                        return math.exp(.25 + .2 + ac - df), math.exp(.25 + af - dc)
                    g = tuple(int(x) for x in r.poisson(lam(1)))
                    o = {}
                    for nome, s in (('', sabe), ('_f', sabe + fecho * (1 - sabe))):
                        M = model.matriz(*lam(s))
                        p2 = probabilidades.probabilidade(M, 'tot|2.5|over')
                        z = 1 / (1 + math.exp(-(compare.logit(p2) + r.normal(0, ruido))))
                        t3 = np.array(probabilidades.um_x_dois(M)) * np.exp(r.normal(0, ruido, 3))
                        o['1x2' + nome] = tuple(1 / (q * 1.03) for q in (t3 / t3.sum()).tolist())
                        o['ou' + nome] = (1 / (z * 1.03), 1 / ((1 - z) * 1.03))
                        o['ah' + nome] = tuple(1 / (q * 1.03) for q in (probabilidades.probabilidade(M, 'ah|-0.25|home'), probabilidades.probabilidade(M, 'ah|-0.25|away')))
                    J.append({'div': d, 'epoca': e, 'data': quando, 'corte': provider.corte(quando), 'casa': c, 'fora': f, 'golos': g,
                              'enquadrados': tuple(float(x) for x in r.poisson([3 * lam(1)[0], 3 * lam(1)[1]])), 'xg': None, 'linha_ah': -0.25, 'linha_ah_f': -0.25,
                              'odds': {'pin': o, 'bfe': o, 'x1': {'1x2': o['1x2']}}})
            out[(d, e)] = sorted(J, key=lambda j: (j['data'], j['casa'], j['fora']))
    return out


class Leitura(unittest.TestCase):
    def test_corte_de_sexta_e_terca(self):
        for dia, ate in (('2024-03-01', '2024-02-29'), ('2024-03-02', '2024-02-29'), ('2024-03-03', '2024-02-29'), ('2024-03-04', '2024-02-29'),
                         ('2024-03-05', '2024-03-04'), ('2024-03-06', '2024-03-04'), ('2024-03-07', '2024-03-04')):
            self.assertEqual(provider.corte(dt.date.fromisoformat(dia)), dt.date.fromisoformat(ate), dia)

    def test_valor_em_falta_fica_vazio(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'E0.csv'
            p.write_text('Div,Date,HomeTeam,AwayTeam,FTHG,FTAG,HST,AST,PSH,PSD,PSA\nE0,01/03/2024,A,B,1,0,,4,2.0,3.4,\nE0,02/03/2024,C,D,,,,,,,\n', encoding='utf-8')
            J = provider.ler_csv(p, '2324')
        self.assertEqual(len(J), 1)                      # sem resultado, a linha não entra
        self.assertIsNone(J[0]['enquadrados'])           # um dos dois em falta: vazio, nunca zero
        self.assertIsNone(J[0]['xg'])
        self.assertIsNone(J[0]['odds']['pin']['1x2'])
        self.assertEqual(features.efectivos(J[0], .5, .3), (1.0, 0.0))

    def test_descritivas(self):
        j = lambda c, f, g, e=None: {'casa': c, 'fora': f, 'golos': g, 'enquadrados': e}
        x = features.descritivas([j('A', 'B', (2, 1), (5.0, 2.0)), j('C', 'A', (0, 0)), j('A', 'C', (0, 3))], 'A')
        self.assertEqual((x['epoca']['jogos'], x['casa']['jogos'], x['fora']['jogos']), (3, 2, 1))
        self.assertAlmostEqual(x['epoca']['pontos'], 4 / 3)
        self.assertAlmostEqual(x['epoca']['btts'], 1 / 3)
        self.assertEqual(x['epoca']['enquadrados'], 5.0)  # média só do jogo em que o valor existe


class Contas(unittest.TestCase):
    def test_matriz(self):
        M = model.matriz(1.4, 1.1)
        self.assertAlmostEqual(sum(map(sum, M)), 1)
        self.assertAlmostEqual(M[2][1], math.exp(-2.5) * 1.4**2 / 2 * 1.1, places=8)
        self.assertAlmostEqual(probabilidades.probabilidade(M, 'tot|2.5|under'), math.exp(-2.5) * (1 + 2.5 + 2.5**2 / 2), places=8)
        N = model.matriz(1.4, 1.1, -0.1)
        self.assertGreater(N[0][0], M[0][0])
        self.assertGreater(N[1][1], M[1][1])
        self.assertLess(N[1][0], M[1][0])
        self.assertAlmostEqual(N[0][0] / N[3][3], M[0][0] / M[3][3] * (1 + 1.4 * 1.1 * .1), places=8)
        self.assertTrue(all(v >= 0 for linha in model.matriz(4.5, 3.9, .25) for v in linha))

    def test_mercados_coerentes(self):
        M = model.matriz(1.7, .9, -.05)
        p = lambda k: probabilidades.probabilidade(M, k)
        self.assertAlmostEqual(sum(probabilidades.um_x_dois(M)), 1)
        self.assertAlmostEqual(p('ah|-0.5|home'), p('ml|home'))
        self.assertAlmostEqual(p('ah|0.5|home'), p('dc|1x'))
        self.assertAlmostEqual(p('tot|2.5|over') + p('tot|2.5|under'), 1)
        self.assertAlmostEqual(p('ah|0|home'), p('ml|home') / (p('ml|home') + p('ml|away')))
        self.assertAlmostEqual(p('btts|yes'), sum(M[x][y] for x in range(1, 13) for y in range(1, 13)))

    def test_ev_igual_a_liquidacao(self):
        M = model.matriz(1.6, 1.2, -.04)
        for k in ('ml|draw', 'ah|-0.75|home', 'ah|-0.75|away', 'ah|1.25|away', 'ah|0|home', 'tot|2.25|over', 'tot|2.75|under', 'tot|3|over', 'tt|home|1.5|over'):
            for odd in (1.5, 1.93, 3.2):
                esperado = sum(M[x][y] * markets.settle(k, odd, x, y) for x in range(13) for y in range(13))
                self.assertAlmostEqual(probabilidades.ev(M, k, odd), esperado, places=4, msg=k)      # settle arredonda a 4 casas
        for k in ('btts|yes', 'dc|1x'):
            with self.assertRaises(ValueError):
                probabilidades.ev(M, k, 1.9)

    def test_combinacao_e_escolha(self):
        self.assertAlmostEqual(compare.combinar2(.6, .7, (0, 1, 0)), .6)
        self.assertAlmostEqual(compare.combinar2(.6, .7, (0, 1, 1)), .7)
        self.assertAlmostEqual(sum(compare.sem_margem((2.1, 3.4, 3.6))), 1)
        for a, b in zip(compare.combinar3((.5, .3, .2), (.4, .3, .3), (0, 0, 1, 1)), (.4, .3, .3)):
            self.assertAlmostEqual(a, b)
        self.assertEqual(compare.escolher((.8, .3), (1.4, 3.5), .02, 1.5)[0], 1)      # 1,40 dá mais EV mas fica abaixo da odd mínima
        self.assertIsNone(compare.escolher((.5, .5), (1.95, 1.95), .02, 1.5))

    def test_forma(self):
        self.assertEqual(features.forma([], 5, 10), 0)
        self.assertEqual(features.forma([(1.2, 1.2)] * 9, 5, 10), 0)
        self.assertAlmostEqual(features.forma([(9, 1)] + [(2, 1)] * 5, 5, 10), math.log(20 / 15))


@unittest.skipIf(np is None, 'sem numpy')
class Backtest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pr = json.loads((ROOT / 'team_stats' / 'protocol.json').read_text(encoding='utf-8'))
        cls.pr = {**cls.pr, 'reamostras': 1000}
        cls.pr['p1'] = {**cls.pr['p1'], 'economia': {**cls.pr['p1']['economia'], 'minimo_apostas': 50}}
        cls.D = mundo(sabe=1.0, ruido=.1)
        cls.L = backtest.prever(cls.D, EPOCAS, PAR['w'], PAR['kappa'], PAR['delta'])

    def test_as_duas_contas_da_forca_sao_iguais(self):
        r = np.random.default_rng(3)
        J = [(int(a), int(b), float(x), float(y), float(w)) for a, b, x, y, w in zip(*r.integers(0, 12, (2, 200)), *r.gamma(2, .7, (2, 200)), r.choice([.3, 1], 200)) if a != b]
        P = {i: (.05 * (i % 3), -.02 * i) for i in range(12)}
        f = model.ajustar(J, P, 10)
        c = [np.array(z) for z in zip(*J)]
        m, h, a, d = backtest.ajustar_np(c[0], c[1], c[2], c[3], c[4], np.array([P[i][0] for i in P]), np.array([P[i][1] for i in P]), 10)
        self.assertAlmostEqual(f['m'], m, places=6)
        self.assertAlmostEqual(f['h'], h, places=6)
        self.assertLess(max(abs(f['a'][i] - a[i]) + abs(f['d'][i] - d[i]) for i in P), 1e-6)

    def test_um_jogo_pela_segunda_via(self):
        """A previsão de backtest.prever é a de features.lambdas, escrita à parte e sem numpy."""
        ultima, primeira = '2021', '1920'                 # na segunda época não há equipas novas nas divisões inventadas
        for i in [n for n, j in enumerate(self.L.j) if j['epoca'] == ultima][5::83]:
            j = self.L.j[i]
            for v in 'ABDF':
                x = features.lambdas(j, self.D[(j['div'], ultima)], self.D[(j['div'], primeira)], {}, PAR, v)
                for a, b in zip(x, self.L.lam(v, PAR)[i]):
                    self.assertAlmostEqual(a, b, places=6, msg='%s %s' % (v, j['data']))

    def test_mudar_o_futuro_nao_muda_o_passado(self):
        D, dia = copy.deepcopy(self.D), dt.date(2023, 1, 13)
        for J in D.values():
            for j in J:
                if j['data'] >= dia:
                    j['golos'], j['enquadrados'] = (9, 0), (20.0, 0.0)
        L = backtest.prever(D, EPOCAS, PAR['w'], PAR['kappa'], PAR['delta'])
        antes = np.array([j['corte'] < dia for j in self.L.j])
        self.assertGreater(antes.sum(), 1000)
        for v in 'ABCDEF':
            np.testing.assert_array_equal(L.lam(v, PAR)[antes], self.L.lam(v, PAR)[antes])
        self.assertGreater(np.abs(L.lam('A', PAR) - self.L.lam('A', PAR))[~antes].max(), .1)

    def test_domingo_nao_ve_sabado(self):
        D = copy.deepcopy(self.D)
        J = D[('E0', '2122')]
        sab = next(j for j in J if j['data'].weekday() == 5 and j['data'] > dt.date(2021, 11, 1))
        sab['golos'] = (9, 0)
        L = backtest.prever(D, EPOCAS, PAR['w'], PAR['kappa'], PAR['delta'])
        mudou = {j['data'] for j, a, b in zip(L.j, L.lam('A', PAR), self.L.lam('A', PAR)) if j['div'] == 'E0' and np.abs(a - b).max() > 1e-9}
        self.assertTrue(mudou)
        self.assertGreater(min(mudou), sab['data'] + dt.timedelta(2))

    def test_matrizes_iguais_as_da_parte_diaria(self):
        lam = np.array([[1.3, 1.1], [2.6, .4], [.5, 3.1]])
        P = backtest.mercados(lam, -.08)
        for i, (a, b) in enumerate(lam):
            M = model.matriz(a, b, -.08)
            np.testing.assert_allclose(P['1x2'][i], probabilidades.um_x_dois(M), atol=1e-9)
            self.assertAlmostEqual(P['ou'][i, 0], probabilidades.probabilidade(M, 'tot|2.5|over'))
        for coef, p, q in (((.1, .9, .3), (.55, .45), (.6, .4)),):
            X = backtest.desenho(np.array([p]), np.array([q]))
            self.assertAlmostEqual(backtest.aplicar(X, np.array(coef))[0, 0], compare.combinar2(p[0], q[0], coef))
        X = backtest.desenho(np.array([(.5, .3, .2)]), np.array([(.4, .3, .3)]))
        np.testing.assert_allclose(backtest.aplicar(X, np.array((.1, -.1, .9, .4)))[0], compare.combinar3((.5, .3, .2), (.4, .3, .3), (.1, -.1, .9, .4)))

    def test_ruido_nao_passa_e_sinal_plantado_passa(self):
        r = backtest.p1(self.D, PAR, self.pr)            # o mercado sabe tudo o que há para saber
        self.assertEqual(r['veredicto'], 'FALHA')
        s = backtest.p1(mundo(semente=5, sabe=0, fecho=.6), PAR, self.pr)      # o mercado não vê metade da força das equipas
        self.assertEqual(s['veredicto'], 'PASSA')
        self.assertIn('1x2', s['mercados_que_passam'])
        self.assertGreater(s['principal']['1x2']['movimento']['coef'], 0)

    def test_equipas_trocadas_apagam_o_sinal(self):
        D = mundo(semente=5, sabe=0, fecho=.6)
        L = backtest.prever(D, EPOCAS, PAR['w'], PAR['kappa'], PAR['delta'])
        bom = backtest.p1_mercado(L, 'F', PAR, self.pr, '1x2', False)['ganho']
        r = np.random.default_rng(0)
        for e in EPOCAS:
            for d in ('E0', 'E1', 'N1'):
                k = np.where((L.epoca == e) & (L.div == d))[0]
                q = r.permutation(k)
                L.base[k] = L.base[q]
                for f in backtest.FORMAS:
                    L.soma[f][k] = L.soma[f][q]
        mau = backtest.p1_mercado(L, 'F', PAR, self.pr, '1x2', False)['ganho']
        self.assertGreater(bom['inferior'], 0)
        self.assertLessEqual(mau['inferior'], 0)

    def test_ruido_puro_fica_abaixo_de_5_por_cento(self):
        """200 mundos sem sinal: resultados sorteados com a probabilidade do mercado. O critério 1 não pode passar mais do que o prometido."""
        r = np.random.default_rng(11)
        n, passou = 4000, 0
        for _ in range(200):
            p = 1 / (1 + np.exp(-r.normal(0, .4, n)))
            q = 1 / (1 + np.exp(-(np.log(p / (1 - p)) + r.normal(0, .3, n))))
            y = (r.random(n) > p).astype(int)
            P, Q = np.stack([p, 1 - p], 1), np.stack([q, 1 - q], 1)
            A, B = backtest.desenho(P), backtest.desenho(P, Q)
            t = np.arange(n) >= n // 2
            g = backtest.perda(backtest.aplicar(A[t], backtest.ajustar_escolha(A[~t], y[~t])), y[t]) - backtest.perda(backtest.aplicar(B[t], backtest.ajustar_escolha(B[~t], y[~t])), y[t])
            passou += backtest.por_semana(g, np.arange(t.sum()) // 40, 1000, 1)['inferior'] > 0
        self.assertLessEqual(passou, 10)

    def test_combinacao_encontra_coeficientes(self):
        r = np.random.default_rng(2)
        P = r.dirichlet((4, 3, 3), 60000)
        Q = r.dirichlet((4, 3, 3), 60000)
        X = backtest.desenho(P, Q)
        v = np.array((.2, -.1, .9, .4))
        y = (backtest.aplicar(X, v).cumsum(1) < r.random((60000, 1))).sum(1)
        np.testing.assert_allclose(backtest.ajustar_escolha(X, y), v, atol=.05)

    def test_estatistica(self):
        self.assertAlmostEqual(backtest.t_critico(17), 2.1098, places=3)
        self.assertAlmostEqual(backtest.t_critico(120), 1.9799, places=3)
        self.assertEqual(backtest.holm([.01, .04, .03]), [.03, .06, .06])
        self.assertEqual(backtest.drawdown(np.array([1, -1, -1, 2, -1.5])), 2)
        L = model.matriz(1.5, 1.2, -.1)
        r = np.random.default_rng(4)
        i = r.choice(169, 40000, p=np.array(L).ravel())
        g = np.stack([i // 13, i % 13], 1).astype(float)
        self.assertAlmostEqual(backtest.estimar_rho(np.tile((1.5, 1.2), (40000, 1)), g), -.1, delta=.02)

    def test_reproduz_byte_a_byte(self):
        a, b = (json.dumps(backtest.arredondar(backtest.p1_mercado(self.L, 'F', PAR, self.pr, 'ou')), sort_keys=True) for _ in range(2))
        self.assertEqual(a, b)

    def test_afinacao_nao_ve_odds_nem_epocas_de_teste(self):
        E = self.pr['epocas']
        D = {k: copy.deepcopy(v) for k, v in self.D.items() if k[1] in E['arranque'] + E['desenvolvimento']}
        for J in D.values():
            for j in J:
                j.pop('odds')
        pr = {**self.pr, 'grelha': {'w': [0, .5], 'kappa': [10], 'delta': [.35], 'beta': [0, .3], 'k': [10]}}
        r = backtest.afinar(D, pr)
        self.assertEqual(set(r['parametros']), {'w', 'kappa', 'delta', 'rho_p2', *'BCDEF'})

    def test_xg_entra_so_onde_existe(self):
        ep = tuple(self.pr['p2']['epocas'])
        D = mundo(semente=8, divisoes=('E0', 'N1'), epocas=ep, sabe=.2, fecho=.6)
        r = np.random.default_rng(1)
        for (d, e), J in D.items():
            for j in J:
                if e == ep[-1]:
                    j['xg'] = tuple(float(x) for x in r.gamma(4, .35, 2))
        s = backtest.p2(D, PAR, self.pr)
        self.assertEqual(s['veredicto'], 'FALHA')          # xG inventado, sem relação com os jogos
        a = backtest.prever(D, ep, .5, 10, .35, 'xg')
        b = backtest.prever(D, ep, .5, 10, .35)
        k = a.epoca != ep[-1]
        np.testing.assert_array_equal(a.base[k], b.base[k])
        self.assertGreater(np.abs(a.base - b.base)[~k].max(), .01)


class Protocolo(unittest.TestCase):
    def test_congelado(self):
        b = (ROOT / 'team_stats' / 'protocol.json').read_bytes()
        texto = (ROOT / 'team_stats' / 'backtest.py').read_text(encoding='utf-8')
        self.assertIn("PROTOCOLO_SHA = '%s'" % hashlib.sha256(b).hexdigest(), texto)

    def test_separacao_do_resto(self):
        """O módulo não avisa, não aposta, não tem chaves e não traz dados de fornecedores."""
        for p in (ROOT / 'team_stats').rglob('*'):
            if p.suffix == '.py':
                s = p.read_text(encoding='utf-8')
                for x in ('urllib', 'requests', 'TG_BOT', 'os.environ', 'subprocess'):
                    self.assertNotIn(x, s, p.name)
            self.assertNotIn(p.suffix, ('.csv', '.gz', '.jsonl'), p.name)


if __name__ == '__main__':
    unittest.main()
