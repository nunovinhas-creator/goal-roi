"""«Motor de sinais», aposta em foco (scripts/motor_foco.py): que jogos contam, resultado, regra de decisão e página."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import motor_foco as mf  # noqa: E402
import motor_ideias as mi  # noqa: E402
import pinnapi_live as live  # noqa: E402

KO = dt.datetime(2026, 12, 26, 18, 0, tzinfo=dt.timezone.utc)
KEY = 'tt|home|0.5|over'


def z(minutes, ko=KO):
    return (ko - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')


def jogo(ko=KO, linha=True):
    """Fora a cair em cinco seleções ao mesmo tempo, menos de 14 % e sem nova mínima: A e B, ou seja 2/3 para fora."""
    mk = {k: [[z(600, ko), 5.0], [z(50, ko), 4.8]] for k in
          ('ah|1.5|away', 'ah|1.25|away', 'ah|1.75|away', 'tt|away|2.5|over', 'tt|home|1.5|under')}
    mk.update({'ml|home': [[z(600, ko), 1.7]], 'ml|draw': [[z(600, ko), 3.6]], 'ml|away': [[z(600, ko), 4.5]]})
    if linha:
        mk.update({KEY: [[z(600, ko), 1.50]], 'tt|home|0.5|under': [[z(600, ko), 2.50]]})
    return {'home': 'Casa', 'away': 'Fora', 'league': 'L', 'starts': z(0, ko), 'mk': mk}


def estado(**jogos):
    return {'events': jogos or {'1': jogo()}, 'games': {}}


def recolha(state, minutes, ko=KO):
    """Uma recolha completa, pela ordem de pinnapi_live: primeiro os sinais, depois a aposta em foco."""
    now = ko - dt.timedelta(minutes=minutes)
    for ev in state['events'].values():
        ev['last_seen'] = z(minutes, ko)
    mi.register(state, now)
    mf.register(state, now)
    return mf.public(state, now)


def linhas(n, acertos, odd=1.5, fair=.65):
    return [{'units': odd - 1 if i < acertos else -1, 'fair': fair} for i in range(n)]


class Jogos(unittest.TestCase):
    def test_o_primeiro_sinal_regista_a_casa_a_marcar(self):
        state = estado()
        row, = recolha(state, 45)['open']
        self.assertEqual((row['key'], row['odd'], row['home'], row['at'], row['ft']), (KEY, 1.5, 'Casa', mf.pd.iso(KO - dt.timedelta(minutes=45)), None))
        self.assertAlmostEqual(row['fair'], .625, delta=.02)
        self.assertEqual(list(state[mi.BOX]['pending']), ['1|' + mf.GROUP])

    def test_o_registo_nao_muda_e_o_fecho_acompanha(self):
        state = estado()
        recolha(state, 45)
        state['events']['1']['mk'][KEY].append([z(10), 1.40])
        row, = recolha(state, 5)['open']
        self.assertEqual((row['odd'], row['close_odd']), (1.5, 1.40))
        state['events']['1']['mk'][KEY].append([z(-5), 1.10])                   # ao vivo: já não conta
        recolha(state, -10)
        self.assertEqual(state[mf.BOX]['bets']['1']['close_odd'], 1.40)

    def test_so_jogos_a_partir_de_26_12_com_a_linha_e_com_este_sinal(self):
        vespera = dt.datetime(2026, 12, 25, 23, 59, tzinfo=dt.timezone.utc)
        self.assertEqual(recolha(estado(**{'1': jogo(vespera)}), 45, vespera)['open'], [])
        meia_noite = mf.START
        self.assertEqual(len(recolha(estado(**{'1': jogo(meia_noite)}), 45, meia_noite)['open']), 1)
        self.assertEqual(recolha(estado(**{'1': jogo(linha=False)}), 45)['open'], [])
        outro = jogo()
        outro['mk'] = {k.replace('away', 'x').replace('home', 'away').replace('x', 'home'): v for k, v in outro['mk'].items()}
        self.assertEqual(recolha(estado(**{'1': outro}), 45)['open'], [])

    def test_a_linha_que_so_aparece_depois_do_primeiro_sinal_nao_conta(self):
        state = estado(**{'1': jogo(linha=False)})
        recolha(state, 45)
        state['events']['1']['mk'].update({KEY: [[z(30), 1.50]], 'tt|home|0.5|under': [[z(30), 2.50]]})
        self.assertEqual(recolha(state, 25)['open'], [])

    def test_ligado_a_meio_nao_vai_buscar_jogos_ja_comecados(self):
        state = estado()
        recolha(state, 45)
        del state[mf.BOX]
        mf.register(state, KO + dt.timedelta(minutes=5))
        self.assertEqual(state[mf.BOX]['bets'], {})

    def test_resultado_e_contas(self):
        state = estado(**{str(i): jogo() for i in range(3)})
        recolha(state, 45)
        state = json.loads(json.dumps(state))                                    # como no ramo de dados
        state['games'] = {'0': {'ft': [1, 3]}, '1': {'ft': [0, 0]}}
        now = KO + dt.timedelta(hours=4)
        mi.register(state, now)
        mf.register(state, now)
        page = mf.public(state, now)
        self.assertEqual((page['open'], page['past_total']), ([], 3))
        self.assertEqual({r['eid']: r['units'] for r in page['past']}, {'0': .5, '1': -1, '2': None})
        s = page['score']
        self.assertEqual((s['settled'], s['hits'], s['units'], s['roi'], s['odd']), (2, 1, -.5, -.25, 1.5))


class Regra(unittest.TestCase):
    NOW = dt.datetime(2027, 1, 30, tzinfo=dt.timezone.utc)

    def test_so_decide_aos_300(self):
        self.assertIsNone(mf.verdict(linhas(299, 299) + [{'units': None, 'fair': .65}], self.NOW))

    def test_precisa_de_lucro_e_de_5_4_pontos(self):
        def passou(*a, **k):
            return mf.verdict(linhas(300, *a, **k), self.NOW)['passed']
        self.assertTrue(passou(212))                                             # 70,7 %: +5,7 pontos e lucro
        self.assertFalse(passou(209))                                            # 69,7 %: lucro, mas só +4,7 pontos
        self.assertFalse(passou(212, odd=1.4))                                   # +5,7 pontos sem lucro

    def test_conta_os_primeiros_300(self):
        v = mf.verdict(linhas(300, 212) + linhas(200, 0), self.NOW)
        self.assertEqual((v['passed'], v['roi']), (True, .06))

    def test_o_veredito_fica_gravado_e_sem_passar_deixa_de_registar(self):
        for passed in (True, False):
            state = estado()
            state[mf.BOX] = {'verdict': {'at': 'x', 'passed': passed, 'roi': 0, 'above': 0}}
            page = recolha(state, 45)
            self.assertEqual((page['verdict']['at'], len(page['open'])), ('x', int(passed)))


class Pagina(unittest.TestCase):
    def test_historico_da_escolha(self):
        h = mf.public({}, KO)['history']
        self.assertEqual((h['from'], h['to']), ('2026-12-08', '2026-12-25'))
        self.assertTrue(h['n'] > 150 and h['hit'] > h['fair'] and h['roi'] > 0)
        self.assertEqual(mi.describe(mf.IDEA, 'AWAY')[0], 'Casa marca mais de 0,5')

    def test_estado_vazio_e_inicio(self):
        page = mf.public({}, KO)
        self.assertEqual((page['start'], page['open_total'], page['score']['settled'], page['verdict']), (mf.pd.iso(mf.START), 0, 0, None))
        tarde = mf.START + dt.timedelta(days=1)
        self.assertEqual(mf.public({mf.BOX: {'since': mf.pd.iso(tarde)}}, KO)['start'], mf.pd.iso(tarde))

    def test_liquidacao_da_prioridade_aos_jogos_do_teste(self):
        with mock.patch.object(live.st, 'settle_pass', side_effect=lambda *a, **kw: kw):
            prio = live.settle_now({mf.BOX: {'bets': {'7': {}}}, 'games': {}}, None, KO)['ss_priority']
        self.assertEqual([prio({'fixtureId': 'pinnapi-%d' % i}) for i in (7, 8)], [1, 2])


if __name__ == '__main__':
    unittest.main()
