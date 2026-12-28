"""«Pensador», padrão em foco (scripts/padrao_foco.py): que jogos contam, resultado, triplas, regra de decisão e página."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import padrao_foco as pf  # noqa: E402
import pinnapi_live as live  # noqa: E402

KO = dt.datetime(2026, 12, 30, 20, 0, tzinfo=dt.timezone.utc)


def z(minutes, ko=KO):
    return (ko - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')


def jogo(under=1.76, ko=KO, visto_h=25):
    """Under 2,5 a 2,00 na abertura e a `under` uma hora e meia antes do início (1,76 = queda de 12 %)."""
    return {'home': 'Casa', 'away': 'Fora', 'league': 'L', 'starts': z(0, ko), 'first_seen': z(visto_h * 60, ko),
            'lines': {'2.5': [[z(visto_h * 60, ko), 1.90, 2.00], [z(95, ko), 2.10, under]]}}


def estado(**jogos):
    return {'events': jogos or {'1': jogo()}, 'games': {}}


def recolha(state, minutes, ko=KO):
    now = ko - dt.timedelta(minutes=minutes)
    pf.register(state, now, live.lines_of)
    return pf.public(state, now, live.lines_of)


def linhas(n, acertos, odd=1.9, fair=.5):
    return [{'units': odd - 1 if i < acertos else -1, 'fair': fair, 'odd': odd} for i in range(n)]


class Jogos(unittest.TestCase):
    def test_regista_mais_de_2_5_quando_o_under_cai_12(self):
        row, = recolha(estado(), 60)['open']
        self.assertEqual((row['odd'], row['open'], row['now'], row['drop'], row['ft']), (2.10, 2.00, 1.76, 12.0, None))
        self.assertAlmostEqual(row['fair'], .456, places=3)

    def test_abaixo_de_12_nao_conta_mas_aparece_a_vigiar(self):
        page = recolha(estado(**{'1': jogo(1.77)}), 60)
        self.assertEqual(page['open'], [])
        row, = page['watch']
        self.assertEqual((row['drop'], row['trigger'], row['meets'], row['eligible']), (11.5, 1.76, False, True))
        self.assertEqual(recolha(estado(**{'1': jogo(1.91)}), 60)['watch'], [])

    def test_so_entre_15_e_90_minutos_e_visto_80_por_cento_da_janela(self):
        for minutes, n in ((91, 0), (90, 1), (16, 1), (15, 0)):
            self.assertEqual(len(recolha(estado(), minutes)['open']), n, minutes)
        page = recolha(estado(**{'1': jogo(visto_h=15)}), 60)
        self.assertEqual((page['open'], page['watch'][0]['eligible']), ([], False))

    def test_so_jogos_a_partir_do_inicio_do_teste(self):
        for ko, n in ((pf.START - dt.timedelta(minutes=1), 0), (pf.START, 1)):
            self.assertEqual(len(recolha(estado(**{'1': jogo(ko=ko)}), 60, ko)['open']), n)

    def test_o_registo_nao_muda(self):
        state = estado()
        recolha(state, 80)
        state['events']['1']['lines']['2.5'].append([z(70), 1.80, 2.05])
        row, = recolha(state, 60)['open']
        self.assertEqual((row['odd'], row['at']), (2.10, pf.pd.iso(KO - dt.timedelta(minutes=80))))

    def test_jogos_do_pensador_antes_do_teste_ficam_a_parte(self):
        state = estado()
        pick = {'event_id': '9', 'cell': pf.CELL, 'decided_at': z(85), 'kickoff': z(0, pf.START - dt.timedelta(hours=1)), 'odds': 2.05, 'units': None}
        state['thinker'] = {'picks': {'a': pick, 'b': dict(pick, cell='outro'), 'c': dict(pick, event_id='1', kickoff=z(0))}}
        page = recolha(state, 80)
        self.assertEqual(([r['eid'] for r in page['open']], page['before']['bets']), (['1'], 1))

    def test_resultado_clv_e_contas(self):
        state = estado(**{str(i): jogo() for i in range(3)})
        recolha(state, 60)
        state = json.loads(json.dumps(state))                                    # como no ramo de dados
        fecho = [{'line': 2.5, 'side': 'over', 'close': 2.0}, {'line': 2.5, 'side': 'under', 'close': 2.0}]
        state['games'] = {'0': {'ft': [2, 1], 'lines': fecho}, '1': {'ft': [1, 1], 'lines': fecho}}
        page = recolha(state, -240)
        self.assertEqual({r['eid']: r['units'] for r in page['past']}, {'0': 1.1, '1': -1, '2': None})
        s = page['score']
        self.assertEqual((s['bets'], s['settled'], s['hits'], s['units'], s['roi'], s['clv']), (3, 2, 1, .1, .05, .05))


class Alerta(unittest.TestCase):
    NOW = KO - dt.timedelta(minutes=60)

    def test_uma_mensagem_por_jogo_com_o_que_interessa(self):
        state, out = estado(**{'1': dict(jogo(), home='A & B')}), []
        for _ in range(2):
            pf.notify(state, self.NOW, lambda text: out.append(text) or 'entregue', live.lines_of)
        self.assertEqual(len(out), 1)
        for part in ('A &amp; B – Fora</b> · 20:00', 'Under 2,5: 2,00 → 1,76 (−12,0 % em 24 h)', 'Mais de 2,5 a 2,10', 'sem lucro provado'):
            self.assertIn(part, out[0])

    def test_abaixo_de_12_nao_avisa(self):
        self.assertEqual(pf.notify(estado(**{'1': jogo(1.77)}), self.NOW, self.fail, live.lines_of), 0)

    def test_falhou_volta_a_tentar_so_ate_ao_inicio(self):
        state = estado()
        pf.notify(state, self.NOW, lambda text: 'falhou', live.lines_of)
        self.assertEqual(pf.notify(state, self.NOW, lambda text: 'entregue', live.lines_of), 1)
        state[pf.BOX]['bets']['1']['status'] = 'falhou'
        self.assertEqual(pf.notify(state, KO, self.fail, live.lines_of), 0)

    def test_sem_telegram_regista_na_mesma(self):
        state = estado()
        pf.notify(state, self.NOW, pf.quedas.silent, live.lines_of)
        self.assertEqual(len(state[pf.BOX]['bets']), 1)

    def test_duas_fases_reserva_e_depois_envia_uma_vez(self):
        state, out = estado(), []
        pf.notify(state, self.NOW, live.claimer(state, 'r1'), live.lines_of)
        self.assertTrue(state[pf.BOX]['bets']['1']['status'].startswith('a_enviar:r1:'))
        live.send_outbox(state, 'r1', lambda text: out.append(text) or 'entregue', log=lambda *a: None)
        pf.notify(state, self.NOW, live.claimer(state, 'r2'), live.lines_of)
        self.assertEqual((len(out), state[pf.BOX]['bets']['1']['status'], state[live.OUTBOX]), (1, 'entregue', []))


class Triplas(unittest.TestCase):
    def test_de_tres_em_tres_sem_escolher(self):
        ok, mau, falta = {'odd': 2.0, 'units': 1.0}, {'odd': 2.0, 'units': -1}, {'odd': 2.0, 'units': None}
        t = pf.triples([ok, ok, ok, ok, mau, falta, ok, ok, falta, ok])
        self.assertEqual((t['total'], t['settled'], t['won'], t['units'], t['roi'], t['odd'], t['left']), (3, 2, 1, 6.0, 3.0, 8.0, 1))
        self.assertEqual((pf.triples([ok])['total'], pf.triples([])['roi']), (0, None))


class Regra(unittest.TestCase):
    def test_so_decide_aos_100_com_lucro_e_margem(self):
        self.assertIsNone(pf.verdict(linhas(99, 99) + [{'units': None, 'fair': .5}], KO))

        def passou(*a, **k):
            return pf.verdict(linhas(100, *a, **k), KO)['passed']
        self.assertTrue(passou(60))                                              # +10 pontos e lucro
        self.assertFalse(passou(59))                                             # lucro, mas só +9 pontos
        self.assertFalse(passou(60, odd=1.6))                                    # +10 pontos sem lucro
        self.assertTrue(pf.verdict(linhas(100, 60) + linhas(50, 0), KO)['passed'])

    def test_o_veredito_fica_gravado(self):
        state = estado()
        state[pf.BOX] = {'verdict': {'at': 'x', 'passed': False, 'roi': 0, 'above': 0}}
        self.assertEqual(recolha(state, 60)['verdict']['at'], 'x')


class Pagina(unittest.TestCase):
    def test_estado_vazio(self):
        page = pf.public({}, KO, live.lines_of)
        self.assertEqual((page['start'], page['open'], page['watch'], page['score']['settled'], page['verdict']), (pf.pd.iso(pf.START), [], [], 0, None))
        self.assertEqual(page['patterns'], 192)

    def test_a_definicao_e_a_do_pensador(self):
        self.assertEqual(pf.th.describe({'line': pf.LINE, 'side': pf.DROP_SIDE, 'window': pf.WINDOW, 'band': pf.BAND, 'direction': pf.DIRECTION}),
                         'Under 2,5 cai ≥ 12 % (24h) → Over 2,5')

    def test_a_pagina_usa_o_que_o_modulo_publica(self):
        html = (ROOT / 'docs' / 'pinnacle.html').read_text(encoding='utf-8')
        self.assertIn('renderPadrao(L.padrao_foco || {})', html)
        for box in ('verdict', 'watch', 'watch-title', 'kpis', 'games', 'games-title', 'before', 'rule'):
            self.assertEqual(html.count('id="pf-%s"' % box), 1, box)

    def test_liquidacao_da_prioridade_aos_jogos_do_teste(self):
        with mock.patch.object(live.st, 'settle_pass', side_effect=lambda *a, **kw: kw):
            prio = live.settle_now({pf.BOX: {'bets': {'7': {}}}, 'games': {}}, None, KO)['ss_priority']
        self.assertEqual([prio({'fixtureId': 'pinnapi-%d' % i}) for i in (7, 8)], [1, 2])


if __name__ == '__main__':
    unittest.main()
