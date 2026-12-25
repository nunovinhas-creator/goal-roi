"""«Motor de sinais», comparação de apostas (scripts/motor_ideias.py): menu por sinal, somas, escolha e página."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import motor_ideias as mi  # noqa: E402
import odds_signal_engine as en  # noqa: E402
import pinnapi_live as live  # noqa: E402
from test_motor_sinais import KO, estado, iso, jogo, z  # noqa: E402

VAZIO = {'from': '2026-12-08', 'to': '2026-12-25', 'games': 0, 'settled': 0, 'weights': [0.0] * 8, 'trial': {}, 'counts': {}}
GRUPO = 'CONFIRMED_3_3|HOME'
PROVADA = [200, 150, 100.0, 50.0, 80.0, 380.0]                                   # 150 acertos onde a Pinnacle dava 100


def historico(pesos=None, **contas):
    return mock.patch.object(mi, 'history', return_value=dict(VAZIO, weights=pesos or [0.0] * 8, counts={GRUPO: contas} if contas else {}))


def regista(state, minutes):
    for ev in state['events'].values():
        ev['last_seen'] = z(minutes)
    now = KO - dt.timedelta(minutes=minutes)
    mi.register(state, now)
    return mi.public(state, now)


class Menu(unittest.TestCase):
    ODDS = {'ml|home': (2.0, .48), 'ml|draw': (3.4, .28), 'ml|away': (3.8, .24), 'ah|0.5|home': (1.3, .75), 'ah|-0.5|away': (1.85, .52),
            'tot|2.5|over': (1.9, .51), 'tot|2.5|under': (1.95, .49), 'tt|away|0.5|over': (1.5, .65)}

    def quote(self, key):
        return self.ODDS.get(key, (None, None))

    def test_a_favor_e_ao_contrario_conforme_o_lado_do_sinal(self):
        casa, fora = mi.menu(en.HOME, self.quote), mi.menu(en.AWAY, self.quote)
        self.assertEqual((casa['a_vence'][0], casa['b_vence'][0], casa['a_rede'][0], casa['b_rede'][0]),
                         ('ml|home', 'ml|away', 'ah|0.5|home', 'ah|-0.5|away'))
        self.assertEqual((fora['a_vence'][0], fora['b_vence'][0], fora['a_mais_0.5'][0]), ('ml|away', 'ml|home', 'tt|away|0.5|over'))
        self.assertEqual(casa['b_mais_0.5'][0], 'tt|away|0.5|over')

    def test_nos_sinais_de_golos_conta_o_favorito(self):
        self.assertEqual(mi.menu(en.UNDER, self.quote)['a_vence'][0], 'ml|home')
        self.assertEqual(sorted(mi.menu(en.OVER, lambda k: (1.9, .5) if k == 'tot|2.5|over' else (None, None))), ['mais_2.5'])

    def test_nomes_e_sentido(self):
        casos = {('a_vence', en.HOME): ('Casa vence', 'favor'), ('b_vence', en.HOME): ('Fora vence', 'contra'),
                 ('a_rede', en.AWAY): ('Fora não perde', 'favor'), ('b_mais_1.5', en.AWAY): ('Casa marca mais de 1,5', None),
                 ('mais_2.5', en.HOME): ('Mais de 2,5', None), ('mais_2.5', en.OVER): ('Mais de 2,5', 'favor'),
                 ('menos_3.5', en.OVER): ('Menos de 3,5', 'contra'), ('menos_3.5', en.UNDER): ('Menos de 3,5', 'favor'),
                 ('b_por2', en.UNDER): ('Não favorito vence por 2 ou mais', None), ('empate', en.HOME): ('Empate', None)}
        for args, esperado in casos.items():
            self.assertEqual(mi.describe(*args), esperado, args)

    def test_dupla_hipotese_liquida_com_o_empate(self):
        self.assertGreater(mi.mkt.settle('ah|0.5|home', 1.3, 1, 1), 0)
        self.assertGreater(mi.mkt.settle('ah|-0.5|away', 1.85, 1, 1), 0)
        self.assertLess(mi.mkt.settle('ah|-0.5|away', 1.85, 1, 0), 0)


class Provas(unittest.TestCase):
    IDEIAS = {'mais_1.5': ('tot|1.5|over', 1.20, .80), 'mais_2.5': ('tot|2.5|over', 1.80, .54), 'b_vence': ('ml|away', 2.40, .40)}

    def test_so_e_provada_acima_do_acaso_com_lucro_e_confirmada_nos_jogos_novos(self):
        novo = [30, 20, 15.0, 7.5, 3.0, 57.0]
        def provas(c, n):  # noqa: E306
            return mi.proofs({GRUPO: {'mais_2.5': c}}, {GRUPO: {'mais_2.5': n}} if n else {})
        self.assertEqual(provas(PROVADA, novo), {GRUPO: ['mais_2.5']})
        self.assertEqual(provas(PROVADA, None), {})                              # só histórico não chega
        self.assertEqual(provas(PROVADA, [29] + novo[1:]), {})
        self.assertEqual(provas(PROVADA, [30, 14, 15.0, 7.5, -3.0, 57.0]), {})   # os jogos novos não confirmam
        self.assertEqual(provas(PROVADA[:4] + [-1.0, 380.0], novo), {})          # sem lucro
        self.assertEqual(provas([200, 110, 100.0, 50.0, 8.0, 380.0], novo), {})  # dentro do acaso

    def test_a_exigencia_sobe_com_o_numero_de_comparacoes(self):
        uma = {'g': {'a': PROVADA}}
        muitas = {'g': {str(i): PROVADA for i in range(200)}}
        self.assertLess(mi.limit(uma), 2.4)
        self.assertGreater(mi.limit(muitas), 3.7)

    def test_escolhe_so_provadas_com_valor_e_a_que_mais_deve_acertar(self):
        contas = {k: [200, 150, 100.0, 50.0, 80.0, 380.0] for k in self.IDEIAS}
        self.assertIsNone(mi.choose(self.IDEIAS, contas, []))
        self.assertIsNone(mi.choose(self.IDEIAS, contas, ['mais_1.5']))                              # odd 1,20
        self.assertEqual(mi.choose(self.IDEIAS, contas, ['b_vence', 'mais_2.5'])[0], 'mais_2.5')


class Preco(unittest.TestCase):
    PESOS = [0.0, -1.0] + [0.0] * 6                                               # o movimento desde a abertura volta atrás

    def linhas(self, minutes=25, **extra):
        ev = jogo(extra)
        now = KO - dt.timedelta(minutes=minutes)
        card, quote = mi._quoter(mi._cut(ev, now), KO)
        return {r[0]: r for r in mi.price_rows(ev, KO, now, en.HOME, quote, card)}

    def test_variaveis_so_com_o_que_ja_se_via(self):
        futuro = {'tot|2.5|over': [[z(5), 1.90]], 'tot|2.5|under': [[z(5), 1.95]]}
        antes, depois = self.linhas(), self.linhas(**futuro)
        self.assertEqual(antes, depois)
        x = antes['ah|-0.5|home'][3]
        self.assertGreater(x[1], 0)                                                 # a odd da casa caiu desde a abertura
        self.assertEqual(x[1], x[0])                                                # há 62 min ainda era a de abertura
        self.assertEqual((x[3], antes['ah|-0.5|away'][3][3], antes['ml|draw'][3][3]), (0.01, -0.01, 0.0))
        self.assertEqual((x[4:6], x[6:8]), (x[:2], [0, 0]))                         # menos de 2 h: pesos de perto

    def test_aposta_se_a_odd_paga_mais_do_que_a_previsao(self):
        rows = [('a', 2.0, .48, [.03]), ('b', 2.0, .47, [.06]), ('c', 1.9, .50, [0.0])]
        self.assertEqual(mi.choose_price(rows, [1.0]), ('b', 2.0, .47, .53))
        self.assertIsNone(mi.choose_price(rows, [0.0]))

    def test_pesos_recuperam_uma_relacao_conhecida(self):
        fit = mi.Fit(2)
        for i in range(400):
            a, b = ((i * 37) % 41 - 20) / 200, ((i * 17) % 29 - 14) / 200
            fit.add([('t', [('k', 2.0, .5, [a, b], .5 + .4 * a - .2 * b)] * 50)])
        a, b = fit.weights()
        self.assertAlmostEqual(a, .4, delta=.06)
        self.assertAlmostEqual(b, -.2, delta=.06)


class Vantagem(unittest.TestCase):
    def linhas(self, clv, n=100, settled=60, units=.1):
        return [{'clv': c, 'units': units if i < settled else None} for i, c in enumerate((clv * n)[:n])]

    def test_condicoes(self):
        bom = [.05, .01, .04]
        self.assertTrue(mi.edge(self.linhas(bom)))
        self.assertFalse(mi.edge(self.linhas(bom, n=99)))
        self.assertFalse(mi.edge(self.linhas(bom, settled=49)))
        self.assertFalse(mi.edge(self.linhas(bom, units=-.1)))
        self.assertFalse(mi.edge(self.linhas([.30, -.28])))                         # média positiva, mas dentro do ruído

    def test_fecha_quando_as_ultimas_100_deixam_de_bater_o_fecho(self):
        rows = self.linhas([.05], n=150) + self.linhas([.001], n=100)
        self.assertTrue(mi.edge(rows, open_now=True))
        self.assertFalse(mi.edge(rows + self.linhas([-.02], n=100), open_now=True))


class Recolha(unittest.TestCase):
    PRECO = [0.0, -2.0] + [0.0] * 6

    def test_uma_aposta_por_jogo_mesmo_que_o_sinal_mude(self):
        state = estado()
        with historico(self.PRECO):
            row, = regista(state, 25)['open']
            self.assertEqual((row['how'], row['side'], row['at'], row['state']), (mi.PRICE, 'contra', iso(25), en.CONFIRMED_3_3))
            self.assertGreater(row['odd'] * row['p'], 1)
            state['events']['1']['mk']['ml|away'] = [[z(600), 3.80], [z(10), 3.00]]    # reversão: outro sinal, a mesma aposta
            novo, = regista(state, 5)['open']
        self.assertEqual((novo['key'], novo['odd'], novo['at']), (row['key'], row['odd'], row['at']))
        self.assertEqual(sorted(state[mi.BOX]['pending']), ['1|' + GRUPO, '1|REVERSAL|AWAY'])
        self.assertEqual(mi.bet_games(state), {'1'})

    def test_sem_previsao_nem_prova_nao_aposta(self):
        with historico(None, **{'a_vence': PROVADA}):
            self.assertEqual(regista(estado(), 25)['open'], [])

    def test_aposta_provada_pelos_resultados(self):
        state = estado()
        state[mi.BOX] = {'counts': {GRUPO: {'a_vence': [30, 25, 15.0, 7.5, 20.0, 57.0]}}}
        with historico(None, **{'a_vence': PROVADA}):
            row, = regista(state, 25)['open']
        self.assertEqual((row['how'], row['key'], row['name'], row['side']), (mi.RESULTS, 'ml|home', 'Casa vence', 'favor'))

    def test_o_resultado_soma_uma_vez_a_todas_as_apostas(self):
        state = estado(jogo({'tot|2.5|over': [[z(600), 1.90]], 'tot|2.5|under': [[z(600), 1.95]]}))
        with historico(None, **{'mais_2.5': PROVADA}):
            regista(state, 25)
            state = json.loads(json.dumps(state))                                  # como no ramo de dados
            state['games']['1'] = {'ft': [2, 1]}
            for hours in (4, 5):
                mi.register(state, KO + dt.timedelta(hours=hours))
            page = mi.public(state, KO + dt.timedelta(hours=5))
        contas = state[mi.BOX]['counts'][GRUPO]
        self.assertEqual({k: v[:2] for k, v in contas.items() if k in ('a_vence', 'b_vence', 'empate', 'mais_2.5', 'menos_2.5')},
                         {'a_vence': [1, 1], 'b_vence': [1, 0], 'empate': [1, 0], 'mais_2.5': [1, 1], 'menos_2.5': [1, 0]})
        self.assertEqual(state[mi.BOX]['pending'], {})
        ideia = next(r for r in page['groups'][0]['ideas'] if r['name'] == 'Mais de 2,5')
        self.assertEqual((ideia['n'], ideia['new_n'], ideia['new_hits'], ideia['above']), (201, 1, 1, True))

    def test_sem_resultado_acaba_por_sair(self):
        state = estado()
        with historico():
            regista(state, 25)
            mi.register(state, KO + dt.timedelta(days=9))
            self.assertEqual(len(state[mi.BOX]['pending']), 1)
            mi.register(state, KO + dt.timedelta(days=11))
        self.assertEqual((state[mi.BOX]['pending'], state[mi.BOX]['counts']), ({}, {}))

    def test_depois_do_inicio_nao_ha_sinais_novos(self):
        with historico():
            state = estado()
            regista(state, -5)
        self.assertEqual(state[mi.BOX]['pending'], {})


class Telegram(unittest.TestCase):
    def corre(self, state, minutes, abre):
        out = []
        for ev in state['events'].values():
            ev['last_seen'] = z(minutes)
        with historico(Recolha.PRECO), mock.patch.object(mi, 'edge', return_value=abre), \
                mock.patch.object(mi, '_score', return_value={'bets': 120, 'settled': 90, 'hits': 50, 'fair': .5, 'clv': .031, 'roi': .042}):
            mi.notify(state, KO - dt.timedelta(minutes=minutes), lambda t: out.append(t) or 'entregue')
        return out

    def test_so_avisa_quando_a_vantagem_e_apanhada_e_uma_vez(self):
        state = estado()
        self.assertEqual(self.corre(state, 25, False), [])
        aviso, = self.corre(state, 20, True)                                         # a aposta das 25 é anterior ao aviso
        self.assertIn('vantagem apanhada', aviso)
        self.assertIn('acertou 56 % (a Pinnacle dava 50 %)', aviso)
        self.assertIn('CLV +3,1 % · ROI +4,2 %', aviso)
        self.assertEqual(self.corre(state, 15, True), [])
        perdida, = self.corre(state, 10, False)
        self.assertIn('vantagem perdida', perdida)
        self.assertEqual(self.corre(state, 5, False), [])

    def test_envia_cada_aposta_nova_com_a_odd_minima(self):
        state = estado()
        state[mi.BOX] = {'edge': {mi.PRICE: {'open': True, 'at': iso(60), 'status': 'entregue'}}}
        texto, = self.corre(state, 25, True)
        self.assertIn('<b>Casa – Fora &amp; Cia</b> · 18:00', texto)
        self.assertIn('Não apostar abaixo de', texto)
        self.assertEqual(self.corre(state, 20, True), [])

    def test_prova_pelos_resultados_diz_qual(self):
        texto = mi.edge_message(mi.RESULTS, True, {}, [('REVERSAL|OVER', 'mais_2.5', [100, 75, 58.0, 24.0, 20.0, 170.0])])
        self.assertIn('Reversão, mais golos → Mais de 2,5: acertou 75 de 100 (a Pinnacle dava 58 %)', texto)

    def test_marca_da_caixa_de_saida(self):
        state = {mi.BOX: {'edge': {mi.PRICE: {'status': 'm1'}}, 'bets': {'1': {'status': 'm2'}}}}
        live.settle_mark(state, 'm2', 'entregue')
        live.settle_mark(state, 'm1', 'falhou')
        self.assertEqual((state[mi.BOX]['bets']['1']['status'], state[mi.BOX]['edge'][mi.PRICE]['status']), ('entregue', 'falhou'))


class Historico(unittest.TestCase):
    def test_ensaio_so_usa_dias_anteriores(self):
        vistos = []
        def escolhe(rows, weights):  # noqa: E306
            vistos.append(tuple(weights))
            return ('k', 2.0, .5, .55)
        eventos = {'%d-%d' % (d, i): {'starts': '2026-12-%02dT18:00:00Z' % d} for d in (10, 11, 12) for i in range(5)}
        def jogado(ev):  # noqa: E306  cada dia fecha de maneira diferente
            fecho = .5 + int(ev['starts'][8:10]) / 1000
            return [('t', GRUPO, {'mais_2.5': ('tot|2.5|over', 1.9, .5)})], [('t', [('k', 2.0, .5, [.1] + [0.0] * 7, fecho)])]
        with mock.patch.object(mi, 'replay', side_effect=jogado), \
                mock.patch.object(mi, 'choose_price', side_effect=escolhe), mock.patch.object(mi.mkt, 'settle', return_value=1.0):
            out = mi.build_history(eventos, {e: {'ft': [2, 2]} for e in eventos}, warm=1)
        self.assertEqual((out['games'], out['settled'], out['trial']['bets'], out['trial']['clv']), (15, 15, 10, .023))
        self.assertEqual(len(set(vistos)), 2)                                        # um conjunto de pesos por dia
        self.assertEqual(out['counts'][GRUPO]['mais_2.5'][:2], [15, 15])

    def test_ficheiro_publicado(self):
        h = mi.history()
        self.assertEqual(sorted(h), sorted(VAZIO))
        self.assertEqual(len(h['weights']), 8)
        self.assertGreater(h['settled'], 2000)
        self.assertEqual(mi.proofs(h['counts'], {}), {})
        for group, ideias in h['counts'].items():
            state, direction = group.split('|')
            self.assertIn(state, mi.motor.STATES)
            for ideia, c in ideias.items():
                self.assertTrue(mi.describe(ideia, direction)[0])
                self.assertTrue(0 <= c[1] <= c[0] and 0 < c[2] < c[0], (group, ideia))


class Pagina(unittest.TestCase):
    def test_liquidacao_da_prioridade_aos_jogos_escolhidos(self):
        with mock.patch.object(live.st, 'settle_pass', side_effect=lambda *a, **kw: kw):
            prio = live.settle_now({mi.BOX: {'bets': {'7': {}}}, 'games': {}}, None, KO)['ss_priority']
        self.assertEqual([prio({'fixtureId': 'pinnapi-%d' % i}) for i in (7, 8)], [1, 2])


if __name__ == '__main__':
    unittest.main()
