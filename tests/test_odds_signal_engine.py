"""Motor de classificação de alertas de odds (scripts/odds_signal_engine.py). Corre com pytest ou unittest.

O log original das 10:06 às 11:02 não veio com o pedido: o LOG abaixo é SINTÉTICO e reproduz as situações descritas
para os quatro jogos. As odds reais desses jogos são testadas em test_motor_sinais.py.
"""
import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import odds_signal_engine as en  # noqa: E402

MOKA = 'Al Mokawloon Al Arab - El Masry SC'
KECI = 'Keciorengucu - Kocaelispor'
JAZ = 'Al-Jazeera Amman - Al Arabi Irbid'
MACC = 'Maccabi Ironi Kiryat Malakhi - Ironi Tiberias'

LOG = [
    ('10:06', MOKA, 'Handicap fora +0,25, 2,18 -> 2,11'),
    ('10:09', MACC, 'Vitória da casa 2,40 -> 2,05'),
    ('10:12', KECI, 'Vitória de fora 3,40 -> 2,90'),
    ('10:20', JAZ, '4 mercados a cair para Vitória da casa, a maior queda foi de 20 %'),
    ('10:31', MOKA, 'Handicap fora +0,25, 2,11 -> 2,02 e mais 4 linhas no mesmo minuto'),
    ('10:47', MOKA, 'Fora mais de 1,5, prob. +2,2 pp'),
    ('10:50', KECI, 'Handicap fora +0,5, prob. +1,4 pp'),
    ('10:55', MOKA, 'Só indício: 5 mercados a cair para Vitória da casa, a maior queda foi de 30 %'),
    ('10:58', JAZ, 'Em teste: 5 mercados a cair para Vitória de fora, a maior queda foi de 30 %'),
    ('11:02', MACC, '3 mercados a cair para Vitória de fora, a maior queda foi de 11 %'),
]


def log_events(rows=LOG):
    return [en.parse_alert(text, match, at) for at, match, text in rows]


def ev(at, market, **kw):
    """Evento já classificado (sem passar pelo parser de texto)."""
    m = en.classify_market(market)
    return en.OddsEvent(timestamp=at, match_id='A - B', raw_market=market, direction=m.direction, market_family=m.family, **kw)


class ExemploPedido(unittest.TestCase):
    def setUp(self):
        self.out = en.classify(log_events(), as_of='11:02')

    def test_estados_dos_quatro_jogos(self):
        self.assertEqual({k: v.state for k, v in self.out.items()},
                         {MOKA: en.CONFIRMED_3_3, KECI: en.CONFIRMED_2_3, JAZ: en.CONFIRMED_2_3, MACC: en.REVERSAL})

    def test_direcoes_criterios_e_bonus(self):
        moka, keci, jaz, macc = (self.out[k] for k in (MOKA, KECI, JAZ, MACC))
        self.assertEqual((moka.direction, moka.criteria, moka.bonus), (en.AWAY, (True, True, True), True))
        self.assertEqual((keci.direction, keci.criteria, keci.bonus), (en.AWAY, (False, True, True), False))
        self.assertEqual((jaz.direction, jaz.criteria), (en.HOME, (True, False, True)))
        self.assertEqual((macc.direction, macc.against), (en.AWAY, en.HOME))           # o último movimento é o de fora
        self.assertEqual(macc.last_move_at, en.parse_timestamp('11:02'))

    def test_em_teste_e_so_indicio_nao_disparam(self):
        self.assertEqual([e.status_tag for e in self.out[MOKA].ignored], ['só indício'])
        self.assertEqual([e.status_tag for e in self.out[JAZ].ignored], ['em teste'])
        # sem a etiqueta, os mesmos alertas teriam invertido os dois jogos
        limpo = [(a, m, t.split(': ', 1)[1] if ': ' in t else t) for a, m, t in LOG]
        out = en.classify(log_events(limpo), as_of='11:02')
        self.assertEqual((out[MOKA].state, out[JAZ].state), (en.REVERSAL, en.REVERSAL))

    def test_determinismo(self):
        self.assertEqual(en.classify(list(reversed(log_events())), as_of='11:02'), self.out)


class Contas(unittest.TestCase):
    def test_probabilidade_implicita_e_queda(self):
        e = en.parse_alert('Vitória de fora 2,18 -> 2,11', 'A - B', '10:00')
        self.assertAlmostEqual(e.implied_prob_delta_pp, (1 / 2.11 - 1 / 2.18) * 100, places=9)
        self.assertAlmostEqual(e.implied_prob_delta_pp, 1.5218, places=4)
        self.assertAlmostEqual(e.pct_drop, 3.2110, places=4)
        self.assertEqual((e.odd_before, e.odd_after), (2.18, 2.11))

    def test_novo_minimo(self):
        a = ev('10:00', 'Handicap fora +0,25', odd_before=2.30, odd_after=2.18)
        b = ev('10:20', 'Handicap fora +0,25', odd_before=2.18, odd_after=2.11)
        self.assertTrue(en.evaluate_direction(en.AWAY, [a, b]).new_low)
        self.assertFalse(en.evaluate_direction(en.AWAY, [a]).new_low)                  # uma só queda não é persistência
        outra = ev('10:20', 'Handicap fora +0,5', odd_before=2.18, odd_after=2.11)
        self.assertFalse(en.evaluate_direction(en.AWAY, [a, outra]).new_low)           # linha diferente
        mesma_hora = ev('10:00', 'Handicap fora +0,25', odd_before=2.18, odd_after=2.11)
        self.assertFalse(en.evaluate_direction(en.AWAY, [a, mesma_hora]).new_low)

    def test_limiares_de_magnitude(self):
        for kw, strong in (({'implied_prob_delta_pp': 2.0}, True), ({'implied_prob_delta_pp': 1.9}, False),
                           ({'pct_drop': 14.0}, True), ({'pct_drop': 13.9}, False)):
            self.assertEqual(en.evaluate_direction(en.HOME, [ev('10:00', 'Vitória da casa', **kw)]).magnitude, strong, kw)


class Parser(unittest.TestCase):
    def test_direcao_e_familia(self):
        casos = {
            'Handicap fora -0,25': (en.AWAY, en.RESULT_OR_HC), 'Vitória de fora': (en.AWAY, en.RESULT_OR_HC),
            'Fora mais de 1,5': (en.AWAY, en.GOALS_OR_TOTAL), 'Casa menos de 1,5': (en.AWAY, en.GOALS_OR_TOTAL),
            'Handicap casa +1': (en.HOME, en.RESULT_OR_HC), 'Vitória da casa': (en.HOME, en.RESULT_OR_HC),
            'Casa mais de 0,5': (en.HOME, en.GOALS_OR_TOTAL), '1X': (en.HOME, en.RESULT_OR_HC), '12': (en.HOME, en.RESULT_OR_HC),
            'Mais de 2,5': (en.OVER, en.GOALS_OR_TOTAL), 'Menos de 2,5': (en.UNDER, en.GOALS_OR_TOTAL),
            'menos golos': (en.UNDER, en.GOALS_OR_TOTAL), 'Empate': (en.UNKNOWN, en.UNKNOWN),
        }
        for text, expected in casos.items():
            e = en.parse_alert(text, 'A - B', '10:00')
            self.assertEqual((e.direction, e.market_family), expected, text)

    def test_campos_do_alerta(self):
        e = en.parse_alert('Mais de 2,5 e mais 3 linhas no mesmo minuto, prob. +2,2 pp', 'A  –  B', '10:07')
        self.assertEqual((e.match_id, e.extra_lines_same_min, e.num_markets_dropping, e.implied_prob_delta_pp),
                         ('A - B', 3, 1, 2.2))
        e = en.parse_alert('4 mercados a cair para Menos de 2,5, a maior queda foi de 20,0 %', 'A - B', '10:07')
        self.assertEqual((e.direction, e.num_markets_dropping, e.pct_drop, e.market.kind), (en.UNDER, 4, 20.0, None))
        self.assertEqual(en.parse_alert('Mais de 2,5 (em teste)', 'A - B', '10:00').status_tag, 'em teste')
        self.assertEqual(en.parse_alert('Só indício: Mais de 2,5', 'A - B', '10:00').status_tag, 'só indício')
        self.assertEqual(e.timestamp, dt.datetime(1970, 1, 1, 10, 7, tzinfo=dt.timezone.utc))

    def test_probabilidade_a_descer_conta_para_o_lado_contrario(self):
        e = en.parse_alert('Vitória da casa, prob. −2,5 pp', 'A - B', '10:00')
        self.assertEqual((e.direction, e.implied_prob_delta_pp), (en.AWAY, -2.5))
        self.assertEqual(en.parse_alert('Mais de 2,5, 1,80 -> 1,95', 'A - B', '10:00').direction, en.UNDER)

    def test_os_dois_lados_do_mesmo_mercado_nao_sao_dois_mercados(self):
        events = [en.parse_alert('Vitória de fora 3,00 -> 2,80', 'A - B', '10:00'),
                  en.parse_alert('Vitória da casa, prob. −2,5 pp', 'A - B', '10:00')]
        self.assertFalse(en.evaluate_direction(en.AWAY, events).cross_market)

    def test_modelo_recusa_valores_impossiveis(self):
        with self.assertRaises(ValueError):
            en.OddsEvent(timestamp='10:00', match_id='A - B', raw_market='x', direction='CIMA')
        with self.assertRaises(ValueError):
            en.OddsEvent(timestamp='10:00', match_id='A - B', raw_market='x', odd_before=1.0, odd_after=2.0)


class Estados(unittest.TestCase):
    def estado(self, *events, **kw):
        return en.classify_match(list(events), **kw)

    def test_pulso_unico_e_ignore(self):
        a = ev('10:00', 'Vitória da casa', extra_lines_same_min=4)
        self.assertEqual(self.estado(a).state, en.SINGLE_PULSE)
        fraco = ev('10:00', 'Vitória da casa', pct_drop=5.0)
        self.assertEqual((self.estado(fraco).state, self.estado(fraco).direction), (en.IGNORE, None))
        so_c = ev('10:00', 'Vitória da casa', pct_drop=20.0)
        self.assertEqual(self.estado(so_c).state, en.IGNORE)
        so_b = [fraco, ev('10:20', 'Handicap casa -0,5', pct_drop=5.0)]
        self.assertEqual(self.estado(*so_b).state, en.IGNORE)

    def test_atalho_do_alerta_agregado(self):
        a = en.parse_alert('4 mercados a cair para Vitória da casa, a maior queda foi de 15 %', 'A - B', '10:00')
        self.assertEqual(self.estado(a).state, en.CONFIRMED_2_3)

    def test_janela(self):
        antigo = ev('09:00', 'Vitória da casa', extra_lines_same_min=4, pct_drop=20.0)
        novo = ev('10:30', 'Handicap casa -0,5', pct_drop=4.0)
        self.assertEqual(self.estado(antigo, novo).state, en.IGNORE)
        self.assertEqual(self.estado(antigo, novo, config=en.Config(window_minutes=120)).state, en.CONFIRMED_3_3)

    def test_reversao_exige_contra_movimento_relevante_e_posterior(self):
        sinal = ev('10:00', 'Vitória da casa', extra_lines_same_min=4, pct_drop=15.0)
        pequeno = ev('10:30', 'Vitória de fora', pct_drop=9.9, num_markets_dropping=2)
        self.assertEqual(self.estado(sinal, pequeno).state, en.CONFIRMED_2_3)
        for grande in (ev('10:30', 'Vitória de fora', pct_drop=10.0), ev('10:30', 'Vitória de fora', num_markets_dropping=3)):
            out = self.estado(sinal, grande)
            self.assertEqual((out.state, out.direction, out.against), (en.REVERSAL, en.AWAY, en.HOME))
        antes = ev('09:30', 'Vitória de fora', pct_drop=12.0)
        self.assertEqual(self.estado(antes, sinal).state, en.CONFIRMED_2_3)

    def test_reversao_no_total_e_empate_de_horas(self):
        sinal = ev('10:00', 'Mais de 2,5', pct_drop=15.0, extra_lines_same_min=4)
        contra = ev('10:30', 'Menos de 2,5', pct_drop=11.0)
        self.assertEqual(self.estado(sinal, contra).direction, en.UNDER)
        junto = ev('10:30', 'Mais de 2,5', pct_drop=11.0)
        out = self.estado(sinal, contra, junto)                       # os dois lados mexem igual à mesma hora
        self.assertEqual((out.state, out.direction), (en.REVERSAL, None))

    def test_um_jogo_de_cada_vez(self):
        with self.assertRaises(ValueError):
            en.classify_match([en.parse_alert('1X', 'A - B', '10:00'), en.parse_alert('1X', 'C - D', '10:00')])
        with self.assertRaises(ValueError):
            en.classify_match([])


if __name__ == '__main__':
    unittest.main()
