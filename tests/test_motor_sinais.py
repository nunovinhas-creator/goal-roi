"""Separador «Motor de sinais» (scripts/motor_sinais.py): das odds recolhidas ao estado de cada jogo."""
import datetime as dt
import json
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import motor_sinais as m  # noqa: E402
import odds_signal_engine as en  # noqa: E402
import pinnapi_live as live  # noqa: E402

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


def iso(minutes):
    return m.pd.iso(KO - dt.timedelta(minutes=minutes))


def regista(state, minutes, visto=True):
    """Uma recolha `minutes` minutos antes do início; `visto` = os jogos vieram nesta recolha."""
    now = KO - dt.timedelta(minutes=minutes)
    if visto:
        for ev in state['events'].values():
            ev['last_seen'] = z(minutes)
    m.register(state, now)
    return m.public(state, now)


def depois(state):
    return m.public(state, KO + dt.timedelta(hours=4))


def estado(ev=None):
    return {'events': {'1': ev or jogo()}, 'games': {}}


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

    def test_ganhou_ou_perdeu(self):
        chaves = ('ml|home', 'ml|away', 'ah|-0.5|home', 'ah|0.5|away', 'tot|2.5|over', 'tot|2.5|under', 'tot|3.5|under')
        self.assertEqual([m.hit(k, [2, 1]) for k in chaves], [True, False, True, False, True, False, True])
        self.assertFalse(m.hit('ml|home', [1, 1]))
        self.assertIsNone(m.hit('ml|home', None))


class Apostas(unittest.TestCase):
    def test_sinal_novo_regista_a_aposta_a_odd_do_momento(self):
        row, = regista(estado(), 25)['open']
        self.assertEqual((row['state'], row['direction'], row['criteria'], row['bonus'], row['key'], row['odd'], row['at']),
                         (en.CONFIRMED_3_3, en.HOME, 'ABC', True, 'ml|home', 2.0, iso(25)))
        self.assertTrue(0.4 < row['fair'] < 0.6)
        self.assertEqual((row['close_odd'], row['clv'], row['ft'], row['pl']), (2.0, None, None, None))

    def test_a_aposta_nao_muda_e_o_fecho_acompanha(self):
        state = estado()
        regista(state, 25)
        state['events']['1']['mk']['ml|home'].append([z(10), 1.80])
        row, = regista(state, 5)['open']
        self.assertEqual((row['odd'], row['at'], row['close_odd']), (2.0, iso(25), 1.80))
        state['events']['1']['mk']['ml|home'].append([z(-5), 1.30])          # ao vivo: já não conta
        regista(state, -10)
        state['games']['1'] = {'ft': [2, 0]}
        page = depois(state)
        self.assertEqual(page['open'], [])
        row, = page['past']
        self.assertEqual((row['odd'], row['close_odd'], row['ft'], row['hit'], row['pl']), (2.0, 1.80, [2, 0], True, 1.0))
        self.assertEqual((row['clv'], row['still']), (round(2.0 * row['close_fair'] - 1, 4), round(2.0 * row['fair'] - 1, 4)))
        self.assertGreater(row['clv'], row['still'])                          # o mercado continuou no mesmo sentido

    def test_sinal_que_muda_de_lado_nao_aposta_o_contrario(self):
        state = estado()
        regista(state, 45)                                                     # 3/3 para a casa
        mk = state['events']['1']['mk']
        for key in ('ah|-0.5|away', 'ah|-0.25|away', 'ah|-0.75|away', 'tt|away|0.5|over', 'tt|home|1.5|under'):
            mk[key] = [[z(600), 2.0], [z(-70), 1.8], [z(-80), 1.6]]                # duas horas depois: tudo para fora
        state['events']['1']['starts'] = m.pd.iso(KO + dt.timedelta(hours=3))
        row, = regista(state, -90)['open']
        self.assertEqual((row['direction'], row['now']), (en.HOME, {'state': en.CONFIRMED_3_3, 'direction': en.AWAY}))

    def test_mudar_de_estado_nao_repete_a_aposta(self):
        mk = {k: [[z(600), 5.0], [z(50), 4.8]] for k in
              ('ah|-1.5|home', 'ah|-1.25|home', 'ah|-1.75|home', 'tt|home|2.5|over', 'tt|away|1.5|under')}   # quedas de 4 %
        mk.update({'ml|home': [[z(600), 4.5]], 'ml|draw': [[z(600), 3.6]], 'ml|away': [[z(600), 1.7]]})
        state = estado(dict(jogo(), mk=mk))
        row, = regista(state, 45)['open']
        self.assertEqual((row['state'], row['criteria'], row['odd']), (en.CONFIRMED_2_3, 'AB', 4.5))
        mk['ah|-1.5|home'].append([z(30), 4.6])                                # nova mínima: passa a 3/3
        mk['ml|home'].append([z(35), 4.4])
        row, = regista(state, 25)['open']
        self.assertEqual((row['state'], row['odd'], row['at']), (en.CONFIRMED_2_3, 4.5, iso(45)))
        self.assertEqual(row['now'], {'state': en.CONFIRMED_3_3, 'direction': en.HOME})

    def test_reversao_nao_aposta_contra_a_aposta_do_jogo(self):
        state = estado()
        regista(state, 25)
        state['events']['1']['mk']['ml|away'] = [[z(600), 3.80], [z(10), 3.00]]           # fora cai 21 %
        row, = regista(state, 5)['open']
        self.assertEqual((row['state'], row['direction'], row['at']), (en.CONFIRMED_3_3, en.HOME, iso(25)))
        self.assertEqual(row['now'], {'state': en.REVERSAL, 'direction': en.AWAY})

    def test_reversao_sem_aposta_anterior_segue_o_ultimo_movimento(self):
        ev = jogo({'ml|away': [[z(600), 3.80], [z(10), 3.00]]})
        row, = regista(estado(ev), 5)['open']
        self.assertEqual((row['state'], row['direction'], row['against'], row['key'], row['odd']),
                         (en.REVERSAL, en.AWAY, en.HOME, 'ml|away', 3.0))

    def test_resultado_e_golos_sao_apostas_diferentes(self):
        state = estado()
        regista(state, 45)
        mk = state['events']['1']['mk']
        mk.update({'tot|2.5|under': [[z(600), 1.80]], 'tot|2.5|over': [[z(600), 2.10], [z(-70), 1.95], [z(-80), 1.80]]})
        mk.update({'tot|%s|over' % L: [[z(600), 2.5], [z(-70), 2.3], [z(-80), 2.1]] for L in ('2.75', '3', '3.25', '3.5')})
        state['events']['1']['starts'] = m.pd.iso(KO + dt.timedelta(hours=3))
        self.assertEqual([(r['direction'], r['key']) for r in regista(state, -90)['open']],
                         [(en.HOME, 'ml|home'), (en.OVER, 'tot|2.5|over')])

    def test_sem_sinal_nao_aposta(self):
        mk = {'ml|home': [[z(600), 2.00], [z(30), 1.93]], 'ml|draw': [[z(600), 3.40]], 'ml|away': [[z(600), 3.80]]}
        self.assertEqual(regista(estado(dict(jogo(), mk=mk)), 25)['open'], [])

    def test_so_aposta_com_odds_desta_recolha(self):
        state = estado(dict(jogo(), last_seen=z(60)))
        self.assertEqual(regista(state, 25, visto=False)['open'], [])

    def test_sem_odd_a_aposta_espera_pela_recolha_com_odd(self):
        ev = dict(jogo(), gone={'ml|home': z(60), 'ah|-0.5|home': z(60)})
        state = estado(ev)
        self.assertEqual(regista(state, 25)['open'], [])
        ev['gone'] = {}
        row, = regista(state, 5)['open']
        self.assertEqual((row['at'], row['odd']), (iso(5), 2.0))

    def test_sem_1x2_usa_o_handicap_de_meio_golo(self):
        row, = regista(estado(jogo(ml=False)), 25)['open']
        self.assertEqual((row['key'], row['odd']), ('ah|-0.5|home', 1.75))
        self.assertTrue(0 < row['fair'] < 1)

    def test_total_sem_linha_2_5_usa_a_linha_de_meio_golo_principal(self):
        mk = {'tot|%s|over' % L: [[z(600), a], [z(50), b]] for L, a, b in
              (('3.25', 1.70, 1.60), ('3.5', 1.95, 1.80), ('3.75', 2.20, 2.05), ('4', 2.60, 2.40), ('4.25', 2.90, 2.70))}
        mk.update({'tot|3.5|under': [[z(600), 2.0]], 'tot|4.5|over': [[z(600), 3.4]], 'tot|4.5|under': [[z(600), 1.3]]})
        state = estado(dict(jogo(), mk=mk))
        row, = regista(state, 25)['open']
        self.assertEqual((row['direction'], row['key'], row['odd']), (en.OVER, 'tot|3.5|over', 1.80))
        state['games']['1'] = {'ft': [2, 2]}
        self.assertEqual(depois(state)['past'][0]['hit'], True)
        mk.update({'tot|2.5|over': [[z(600), 1.30]], 'tot|2.5|under': [[z(600), 3.5]]})   # havendo 2,5, é essa
        row, = regista(estado(dict(jogo(), mk=mk)), 25)['open']
        self.assertEqual((row['key'], row['odd']), ('tot|2.5|over', 1.30))

    def test_jogo_adiado_muda_a_hora_da_aposta(self):
        state = estado()
        regista(state, 25)
        state['events']['1']['starts'] = m.pd.iso(KO + dt.timedelta(hours=5))
        row, = regista(state, -120)['open']
        self.assertEqual((row['kickoff'], row['now']), (m.pd.iso(KO + dt.timedelta(hours=5)), None))

    def test_regra_1_fica_so_a_primeira_aposta_de_cada_jogo_e_tipo(self):
        state = estado()
        regista(state, 25)
        base = state[m.BOX]['bets']['1|resultado']
        state[m.BOX]['bets'] = {
            '1|REVERSAL|resultado': dict(base, rules=1, state=en.REVERSAL, direction=en.AWAY, key='ml|away', odd=3.8, at=iso(10)),
            '1|CONFIRMED_3_3|resultado': dict(base, rules=1),
            '1|CONFIRMED_2_3|golos': dict(base, rules=1, state=en.CONFIRMED_2_3, direction=en.OVER, key='tot|2.5|over', at=iso(15))}
        rows = regista(state, 5)['open']
        self.assertEqual([(r['state'], r['direction'], r['odd'], r['at'], r['rules']) for r in rows],
                         [(en.CONFIRMED_3_3, en.HOME, 2.0, iso(25), m.RULES), (en.CONFIRMED_2_3, en.OVER, 2.0, iso(15), m.RULES)])
        self.assertEqual(sorted(state[m.BOX]['bets']), ['1|golos', '1|resultado'])

    def test_regra_nova_recomeca(self):
        state = estado()
        regista(state, 25)
        state[m.BOX]['bets']['1|resultado'].update(rules=0, odd=9.0)
        self.assertEqual(m.public(state, KO - dt.timedelta(minutes=20))['open'], [])
        self.assertEqual(regista(state, 20)['open'][0]['odd'], 2.0)

    def test_apaga_ao_fim_do_prazo(self):
        state = estado()
        regista(state, 25)
        state['events'] = {}
        m.register(state, KO + dt.timedelta(days=m.KEEP_DAYS + 1))
        self.assertEqual(state[m.BOX]['bets'], {})


class Resumo(unittest.TestCase):
    def test_acerto_lucro_intervalo_e_clv(self):
        bets, games = {}, {}
        for i in range(41):
            bets['%d|resultado' % i] = {
                'eid': str(i), 'rules': m.RULES, 'state': en.CONFIRMED_2_3, 'direction': en.HOME, 'key': 'ml|home', 'odd': 2.0,
                'fair': 0.48, 'close_odd': 1.85, 'close_fair': 0.52, 'at': z(60), 'kickoff': z(0), 'home': 'C', 'away': 'F'}
            if i < 40:                                                          # o último fica por liquidar
                games[str(i)] = {'ft': [1, 0] if i < 24 else [0, 1]}
        page = depois({m.BOX: {'bets': bets}, 'games': games})
        row = next(x for x in page['summary'] if x['state'] == en.CONFIRMED_2_3)
        self.assertEqual((row['bets'], row['settled'], row['hits'], row['hit'], row['units'], row['roi']), (41, 40, 24, 0.6, 8.0, 0.2))
        self.assertEqual((row['odd'], row['fair'], row['clv'], row['clv_still'], row['clv_n']), (2.0, 0.48, 0.04, -0.04, 41))
        sd = math.sqrt((24 * 0.8 ** 2 + 16 * 1.2 ** 2) / 39)
        self.assertAlmostEqual(row['roi_ci'], 1.96 * sd / math.sqrt(40), places=3)
        self.assertEqual((page['past_total'], page['target']), (41, m.TARGET))


class Liquidacao(unittest.TestCase):
    def test_jogos_apostados_procurados_logo_a_seguir_aos_do_padrao_com_alerta(self):
        state = {live.padrao.BOX: {'bets': {'1': {}}}, m.BOX: {'bets': {'x': {'eid': '2'}}}, 'games': {}}
        with mock.patch.object(live.st, 'settle_pass', side_effect=lambda *a, **kw: kw):
            prio = live.settle_now(state, None, KO)['ss_priority']
        self.assertEqual([prio({'fixtureId': 'pinnapi-%d' % i}) for i in (1, 2, 3)], [0, 1, 2])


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

    def test_apostas_repetindo_as_recolhas(self):
        state = {'events': {}, 'games': {}}
        for stamp in sorted({r[0] for e in REAIS['events'].values() for rows in e['mk'].values() for r in rows}):
            state['events'] = {eid: dict(ev, last_seen=stamp, mk={k: [r for r in rows if r[0] <= stamp] for k, rows in ev['mk'].items()})
                               for eid, ev in REAIS['events'].items()}
            m.register(state, m.pd.utc(stamp))
        bets = sorted(state[m.BOX]['bets'].values(), key=lambda b: b['at'])
        self.assertEqual([(b['eid'][-3:], b['state'][-3:], b['key'], b['odd'], b['at'][5:16]) for b in bets], [
            ('424', '3_3', 'ml|home', 3.33, '12-23T18:28'), ('294', '3_3', 'ml|away', 2.81, '12-23T18:49'),
            ('013', '3_3', 'ml|home', 4.37, '12-23T23:06'), ('441', 'SAL', 'ah|-0.5|home', 1.5076, '12-24T09:17'),
            ('294', '2_3', 'tot|2.5|under', 1.5882, '12-24T10:40')])


if __name__ == '__main__':
    unittest.main()
