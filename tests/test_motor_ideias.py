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

VAZIO = {'from': '2026-12-08', 'to': '2026-12-24', 'signals': 0, 'games': 0, 'trial': {}, 'counts': {}}
GRUPO = 'CONFIRMED_3_3|HOME'


def historico(**contas):
    return mock.patch.object(mi, 'history', return_value=dict(VAZIO, counts={GRUPO: contas} if contas else {}))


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


class Escolha(unittest.TestCase):
    IDEIAS = {'mais_1.5': ('tot|1.5|over', 1.20, .80), 'mais_2.5': ('tot|2.5|over', 1.80, .54), 'b_vence': ('ml|away', 2.40, .40)}

    def test_so_com_valor_e_dentro_das_odds(self):
        bom = [100, 70, 54.0, 24.8, 0, 0]                                       # 16 acertos a mais em 100: +8 pontos
        self.assertEqual(mi.choose(self.IDEIAS, {'mais_2.5': bom}), ('mais_2.5', 0.62))
        self.assertIsNone(mi.choose(self.IDEIAS, {'mais_1.5': [100, 100, 80.0, 16, 0, 0]}))          # odd 1,20
        self.assertIsNone(mi.choose(self.IDEIAS, {'mais_2.5': [100, 55, 54.0, 24.8, 0, 0]}))         # não paga a margem
        self.assertIsNone(mi.choose(self.IDEIAS, {'mais_2.5': [49, 45, 26.5, 12, 0, 0]}))            # poucos jogos
        self.assertIsNone(mi.choose(self.IDEIAS, {}))

    def test_entre_candidatas_a_que_mais_deve_acertar(self):
        contas = {'mais_2.5': [100, 70, 54.0, 24.8, 0, 0], 'b_vence': [100, 70, 40.0, 24, 0, 0]}   # a segunda paga mais
        self.assertEqual(mi.choose(self.IDEIAS, contas)[0], 'mais_2.5')


class Recolha(unittest.TestCase):
    def test_guarda_o_sinal_e_so_uma_aposta_por_jogo(self):
        state = estado(jogo({'tot|2.5|over': [[z(600), 1.90]], 'tot|2.5|under': [[z(600), 1.95]]}))
        with historico(**{'mais_2.5': [100, 80, 50.0, 25, 0, 0]}):
            row, = regista(state, 25)['open']
            self.assertEqual((row['name'], row['side'], row['odd'], row['at'], row['state']),
                             ('Mais de 2,5', None, 1.90, iso(25), en.CONFIRMED_3_3))
            self.assertGreater(row['p'], row['fair'])
            mk = state['events']['1']['mk']
            mk['ml|away'] = [[z(600), 3.80], [z(10), 3.00]]                           # reversão: outro sinal, a mesma aposta
            mk['tot|2.5|over'].append([z(8), 1.80])
            row, = regista(state, 5)['open']
        self.assertEqual((row['odd'], row['close_odd'], row['at']), (1.90, 1.80, iso(25)))
        self.assertEqual(sorted(state[mi.BOX]['pending']), ['1|' + GRUPO, '1|REVERSAL|AWAY'])
        self.assertEqual(state[mi.BOX]['pending']['1|' + GRUPO]['menu']['mais_2.5'][1], 1.90)
        self.assertEqual(mi.bet_games(state), {'1'})

    def test_sem_nada_aprendido_nao_escolhe(self):
        with historico():
            self.assertEqual(regista(estado(), 25)['open'], [])

    def test_o_resultado_soma_uma_vez_a_todas_as_apostas(self):
        state = estado(jogo({'tot|2.5|over': [[z(600), 1.90]], 'tot|2.5|under': [[z(600), 1.95]]}))
        with historico(**{'mais_2.5': [100, 80, 50.0, 25, 0, 0]}):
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
        self.assertEqual((page['choice']['settled'], page['choice']['hits'], page['choice']['units']), (1, 1, 0.9))
        ideia = next(r for r in page['groups'][0]['ideas'] if r['name'] == 'Mais de 2,5')
        self.assertEqual((ideia['n'], ideia['new_n'], ideia['new_hits'], ideia['above']), (101, 1, 1, True))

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


class Historico(unittest.TestCase):
    def test_ensaio_so_usa_dias_anteriores(self):
        ideias = {'mais_2.5': ('tot|2.5|over', 1.9, .5)}
        eventos = {'%d-%d' % (d, i): {'starts': '2026-12-%02dT18:00:00Z' % d} for d in (10, 11) for i in range(60)}
        with mock.patch.object(mi, 'replay', return_value=[('2026-12-10T10:00:00Z', GRUPO, ideias)]):
            out = mi.build_history(eventos, {e: {'ft': [2, 2]} for e in eventos})
        self.assertEqual((out['signals'], out['games'], out['trial']['bets'], out['trial']['hits']), (120, 120, 60, 60))
        self.assertEqual(out['counts'][GRUPO]['mais_2.5'][:2], [120, 120])

    def test_ficheiro_publicado(self):
        h = mi.history()
        self.assertEqual(sorted(h), sorted(VAZIO))
        self.assertGreater(h['games'], 2000)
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
