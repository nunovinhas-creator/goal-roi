"""Separador «Motor de sinais» (scripts/motor_sinais.py): das odds recolhidas ao estado de cada jogo."""
import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import motor_sinais as m  # noqa: E402
import odds_signal_engine as en  # noqa: E402

KO = dt.datetime(2026, 12, 25, 18, 0, tzinfo=dt.timezone.utc)
REAIS = json.loads((ROOT / 'tests' / 'fixtures' / 'motor_sinais_2026-12-24.json').read_text(encoding='utf-8'))


def z(minutes):
    """Hora `minutes` minutos antes do início."""
    return (KO - dt.timedelta(minutes=minutes)).strftime('%Y-%m-%dT%H:%M:%SZ')


def jogo(extra=None, ml=True):
    """Casa a cair: cinco seleções há 50 min (quebra em bloco) e duas outra vez há 30 min (novo mínimo)."""
    mk = {
        'ah|-0.5|home': [[z(600), 2.00], [z(50), 1.85], [z(30), 1.75]],
        'ah|-0.25|home': [[z(600), 1.80], [z(50), 1.65]],
        'ah|-0.75|home': [[z(600), 2.30], [z(50), 2.10]],
        'tt|home|1.5|over': [[z(600), 2.20], [z(50), 2.05], [z(30), 1.90]],
        'tt|away|0.5|under': [[z(600), 2.50], [z(50), 2.30]],
        'ah|-0.5|away': [[z(600), 1.85], [z(50), 2.00], [z(30), 2.10]],       # a subir: não conta
    }
    if ml:
        mk['ml|home'] = [[z(600), 2.00]]
        mk['ml|draw'] = [[z(600), 3.40]]
        mk['ml|away'] = [[z(600), 3.80]]
    mk.update(extra or {})
    return {'home': 'Casa', 'away': 'Fora & Cia', 'league': 'L', 'starts': z(0), 'mk': mk}


def regista(state, minutes):
    now = KO - dt.timedelta(minutes=minutes)
    m.register(state, now)
    return m.public(state, now)


class Adaptador(unittest.TestCase):
    def test_nomes_das_selecoes(self):
        casos = {'ml|home': 'Vitória da casa', 'ml|draw': 'Empate', 'ml|away': 'Vitória de fora',
                 'ah|-0.25|home': 'Handicap casa -0,25', 'ah|-0.25|away': 'Handicap fora +0,25', 'ah|0|away': 'Handicap fora 0',
                 'tot|2.5|over': 'Mais de 2,5', 'tot|2.25|under': 'Menos de 2,25', 'tt|home|1.5|under': 'Casa menos de 1,5',
                 'tt|away|0.5|over': 'Fora mais de 0,5'}
        for key, text in casos.items():
            self.assertEqual(m.label(key), text, key)

    def test_so_quedas_de_3_por_cento_antes_do_inicio(self):
        ev = {'home': 'A', 'away': 'B', 'mk': {
            'tot|2.5|over': [[z(120), 2.00], [z(90), 1.95], [z(60), 1.89], [z(30), 2.10], [z(-10), 1.50]],
            'ml|draw': [[z(120), 3.50], [z(30), 3.00]]}}
        out = m.events_from_series(ev, KO)
        self.assertEqual([(e.raw_market, e.direction, e.odd_after) for e in out],
                         [('Mais de 2,5', en.OVER, 1.89), ('Empate', en.UNKNOWN, 3.0)])

    def test_linhas_e_mercados_por_fotografia_e_sentido(self):
        out = m.events_from_series(jogo(), KO)
        primeira = [e for e in out if e.timestamp == KO - dt.timedelta(minutes=50)]
        self.assertEqual(len(primeira), 5)
        self.assertEqual({(e.direction, e.extra_lines_same_min, e.num_markets_dropping) for e in primeira}, {(en.HOME, 4, 3)})


class Registo(unittest.TestCase):
    def test_classifica_guarda_e_mede(self):
        state = {'events': {'1': jogo()}, 'games': {}}
        page = regista(state, 25)
        row, = page['upcoming']
        self.assertEqual((row['state'], row['direction'], row['criteria'], row['bonus'], row['odd'], row['reversed']),
                         (en.CONFIRMED_3_3, en.HOME, 'ABC', True, 2.0, False))
        self.assertTrue(0.4 < row['fair'] < 0.6)
        state['games']['1'] = {'ft': [2, 0]}
        after = m.public(state, KO + dt.timedelta(hours=4))
        self.assertEqual(after['upcoming'], [])
        self.assertEqual((after['past'][0]['ft'], after['past'][0]['hit']), ([2, 0], True))
        top = after['summary'][0]
        self.assertEqual((top['state'], top['games'], top['settled'], top['hits'], top['units'], top['roi']),
                         (en.CONFIRMED_3_3, 1, 1, 1, 1.0, 1.0))

    def test_depois_do_inicio_o_registo_nao_muda(self):
        state = {'events': {'1': jogo()}, 'games': {}}
        regista(state, 25)
        guardado = dict(state[m.BOX]['games']['1'])
        state['events']['1']['mk']['ml|away'] = [[z(600), 3.80], [z(-5), 2.00]]
        regista(state, -10)
        self.assertEqual(state[m.BOX]['games']['1'], guardado)

    def test_sem_1x2_usa_o_handicap_de_meio_golo(self):
        state = {'events': {'1': jogo(ml=False)}, 'games': {}}
        row, = regista(state, 25)['upcoming']
        self.assertEqual(row['odd'], 1.75)                        # ah|-0.5|home: paga se a casa vencer
        self.assertTrue(0 < row['fair'] < 1)

    def test_selecao_retirada_nao_tem_odd(self):
        ev = dict(jogo(), gone={'ml|home': z(30), 'ah|-0.5|home': z(30)})
        row, = regista({'events': {'1': ev}}, 25)['upcoming']
        self.assertEqual((row['odd'], row['fair']), (None, None))

    def test_reversao_fica_marcada_depois_de_sair_da_janela(self):
        state = {'events': {'1': jogo()}, 'games': {}}
        state['events']['1']['mk']['ml|away'] = [[z(600), 3.80], [z(10), 3.00]]           # fora cai 21 %
        row, = regista(state, 5)['upcoming']
        self.assertEqual((row['state'], row['direction'], row['against'], row['reversed']), (en.REVERSAL, en.AWAY, en.HOME, True))
        state['events']['1']['starts'] = (KO + dt.timedelta(hours=3)).strftime('%Y-%m-%dT%H:%M:%SZ')   # jogo adiado
        for key in ('ah|-0.5|home', 'ah|-0.25|home', 'ah|-0.75|home', 'tt|home|1.5|over', 'tt|away|0.5|under'):
            rows = state['events']['1']['mk'][key]
            rows.append([z(-60), round(rows[-1][1] * 0.9, 3)])       # uma hora depois só a casa volta a cair
        page = regista(state, -90)
        row, = page['upcoming']
        self.assertEqual((row['state'] == en.REVERSAL, row['reversed']), (False, True))
        ever = page['summary'][-1]
        self.assertEqual((ever['state'], ever['games']), ('EVER_REVERSED', 0))             # só conta depois de começar

    def test_sem_sinal_na_janela_sai_da_lista_mas_fica_o_registo(self):
        state = {'events': {'1': jogo()}, 'games': {}}
        regista(state, 25)
        state['events']['1']['starts'] = (KO + dt.timedelta(hours=5)).strftime('%Y-%m-%dT%H:%M:%SZ')
        page = regista(state, -120)
        self.assertEqual(page['upcoming'], [])
        self.assertFalse(state[m.BOX]['games']['1']['current'])

    def test_apaga_ao_fim_de_90_dias(self):
        state = {'events': {'1': jogo()}, 'games': {}}
        regista(state, 25)
        state['events'] = {}
        m.register(state, KO + dt.timedelta(days=91))
        self.assertEqual(state[m.BOX]['games'], {})


class OddsReais(unittest.TestCase):
    """Os quatro jogos do pedido, com as odds recolhidas até às 11:02 UTC de 24/12.

    O exemplo esperava 3/3 no primeiro e 2/3 no segundo; com estas odds sai o contrário. O log original não veio.
    """

    def test_estados_as_11h02(self):
        as_of = dt.datetime(2026, 12, 24, 11, 2, tzinfo=dt.timezone.utc)
        out = {}
        for eid, ev in REAIS['events'].items():
            sig = m.classify_game(ev, m.pd.utc(ev['starts']), as_of)
            out[eid] = (sig.state, sig.direction, ''.join(c for c, ok in zip('ABC', sig.criteria) if ok), sig.against)
        self.assertEqual(out, {
            '1642333441': (en.CONFIRMED_2_3, en.AWAY, 'BC', None),       # Al Mokawloon - El Masry
            '1642333424': (en.CONFIRMED_3_3, en.AWAY, 'ABC', None),      # Keciorengucu - Kocaelispor
            '1642324294': (en.CONFIRMED_2_3, en.UNDER, 'AC', None),      # Al-Jazeera - Al Arabi
            '1642327013': (en.REVERSAL, en.HOME, 'ABC', en.AWAY),        # Maccabi Kiryat Malakhi - Ironi Tiberias
        })


if __name__ == '__main__':
    unittest.main()
