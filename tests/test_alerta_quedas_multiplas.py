import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import alerta_quedas_multiplas as q  # noqa: E402

NOW = dt.datetime(2026, 12, 20, 10, 0, tzinfo=dt.timezone.utc)


def ev(starts, mk, first_seen='2026-12-19T08:00:00Z'):
    """mk: {chave: (odd 24 h antes, odd agora)} -> série de duas fotografias."""
    return {'home': 'Casa FC', 'away': 'Fora FC', 'league': 'L', 'starts': starts, 'first_seen': first_seen,
            'mk': {k: [['2026-12-19T09:00:00Z', o], ['2026-12-20T09:40:00Z', c]] for k, (o, c) in mk.items()}}


class QuedasMultiplasTest(unittest.TestCase):
    def test_grupos_no_mesmo_sentido(self):
        e = ev('2026-12-20T20:00:00Z', {
            'tot|2.5|over': (2.0, 1.7), 'tot|3.25|over': (2.6, 2.2),        # duas linhas Over a cair
            'tot|2.5|under': (1.9, 2.2),                                     # sobe: não conta
            'ml|home': (2.2, 1.9), 'ah|-0.5|home': (2.2, 1.95),              # casa: 1X2 + handicap
            'ml|away': (3.5, 3.4), 'ah|-0.5|away': (1.7, 1.65),              # quedas pequenas: não contam
        })
        g = q.evaluate(e, NOW)
        self.assertEqual(set(g), {'over', 'home'})
        msg = q.message(e, g)
        self.assertEqual(msg, '<b>Casa FC – Fora FC</b> · 20:00\nQueda: Over 2,5, Over 3,25\nQueda: 1X2 casa, Handicap casa -0,5')

    def test_uma_so_queda_nao_chega_e_handicap_fora_usa_a_linha_oposta(self):
        e = ev('2026-12-20T20:00:00Z', {'tot|2.5|over': (2.0, 1.7), 'ah|-0.5|away': (2.0, 1.7), 'ah|0|away': (2.0, 1.7)})
        g = q.evaluate(e, NOW)
        self.assertEqual(set(g), {'away'})
        self.assertIn('Handicap fora 0, Handicap fora +0,5', q.message(e, g))

    def test_so_jogos_de_hoje_por_comecar(self):
        mk = {'tot|2.5|over': (2.0, 1.7), 'tot|3|over': (2.4, 2.0)}
        self.assertEqual(q.evaluate(ev('2026-12-21T12:00:00Z', mk), NOW), {})        # amanhã
        self.assertEqual(q.evaluate(ev('2026-12-20T09:30:00Z', mk), NOW), {})        # já começou
        self.assertEqual(q.evaluate(ev('2026-12-20T23:30:00Z', mk), NOW), {'over': q.evaluate(
            ev('2026-12-20T23:30:00Z', mk), NOW)['over']})                          # 23:30 de Lisboa ainda é hoje

    def test_envia_uma_vez_por_grupo_e_volta_a_tentar_se_falhar(self):
        state = {'events': {'1': ev('2026-12-20T20:00:00Z', {'tot|2.5|over': (2.0, 1.7), 'tot|3|over': (2.4, 2.0)})}}
        self.assertEqual(q.notify(state, NOW, lambda t: 'falhou'), 0)
        self.assertNotIn('1', state[q.BOX]['sent'])
        out = []
        self.assertEqual(q.notify(state, NOW, lambda t: out.append(t) or 'entregue'), 1)
        self.assertEqual(q.notify(state, NOW, lambda t: out.append(t) or 'entregue'), 0)
        self.assertEqual(len(out), 1)
        # um grupo novo mais tarde sai numa mensagem só com ele
        state['events']['1']['mk'].update({k: [['2026-12-19T09:00:00Z', 2.2], ['2026-12-20T09:40:00Z', 1.9]]
                                           for k in ('ml|home', 'ah|-1|home')})
        self.assertEqual(q.notify(state, NOW, lambda t: out.append(t) or 'entregue'), 1)
        self.assertNotIn('Over', out[-1])

    def test_marca_da_fase_1_falhada_liberta_o_grupo(self):
        state = {'events': {'1': ev('2026-12-20T20:00:00Z', {'tot|2.5|over': (2.0, 1.7), 'tot|3|over': (2.4, 2.0)})}}
        q.notify(state, NOW, lambda t: 'a_enviar:r:0')
        q.settle_mark(state, 'a_enviar:r:0', 'falhou')
        self.assertNotIn('1', state[q.BOX]['sent'])


if __name__ == '__main__':
    unittest.main()


class PaginaTest(unittest.TestCase):
    def _state(self):
        st = {'events': {}, 'games': {}, q.BOX: {'since': '2026-12-20T19:00:00Z', 'sent': {}}}
        for i, (grp, ft) in enumerate([('home', [1, 1]), ('over', [2, 0]), ('home', [0, 1]), ('over', [3, 1]),
                                       ('home', [2, 0]), ('away', [0, 2]), ('over', None)]):
            eid = 'e%d' % i
            st[q.BOX]['sent'][eid] = {'kickoff': '2026-12-21T%02d:00:00Z' % (10 + i), 'home': 'H%d' % i, 'away': 'A%d' % i,
                                      'league': 'L', 'groups': [grp], 'sends': [{
                                          'at': '2026-12-21T08:00:00Z', 'status': 'entregue',
                                          'groups': {grp: [['x', 12.0], ['y', 15.5]]},
                                          'odds': {grp: {b: 1.5 for b, _, _ in q.BETS[grp]}}}]}
            st['games'][eid] = {'ft': ft, 'mk': {}}
        return st

    def test_resultados_das_apostas(self):
        self.assertEqual(q.outcome('ah|0.5|home', 1, 1), 1)          # 1X com empate
        self.assertEqual(q.outcome('ah|-0.5|away', 1, 1), 1)         # X2 com empate
        self.assertEqual(q.outcome('ah|0|home', 1, 1), 0)            # empate anula
        self.assertEqual(q.outcome('tot|1.5|over', 1, 0), -1)
        self.assertEqual(q.outcome('tot|3.5|under', 2, 1), 1)
        self.assertEqual(q.outcome('ml|away', 0, 2), 1)

    def test_linhas_e_regra_pre_registada(self):
        P = q.public(self._state(), NOW)
        self.assertEqual(len(P['rows']), 7)
        r0 = P['rows'][0]
        self.assertEqual((r0['group'], r0['max_drop'], r0['n'], r0['bets']['dc']['r'], r0['bets']['dnb']['r']), ('home', 15.5, 2, 1, 0))
        pre = P['prereg']
        # fora não entra na regra; e2 (casa 0-1) perde o 1X; e6 sem resultado
        self.assertEqual([x['eid'] for x in pre['legs_list']], ['e0', 'e1', 'e2', 'e3', 'e4', 'e6'])
        self.assertEqual(pre['multiples'][0]['state'], 'perdida')
        self.assertEqual(pre['multiples'][0]['pl'], -1)
        self.assertEqual(pre['open_legs'], 2)

    def test_quadrupla_ganha_e_envios_antigos_usam_o_fecho(self):
        st = self._state()
        for eid in ('e2',):
            st['games'][eid]['ft'] = [1, 0]
        st[q.BOX]['sent']['e0']['sends'][0].pop('odds')
        st['games']['e0']['mk'] = {'ah|0.5|home': {'c': 1.2}}
        P = q.public(st, NOW)
        self.assertEqual(P['rows'][0]['bets']['dc'], {'odd': 1.2, 'src': 'fecho', 'r': 1.0, 'pl': 0.2})
        m = P['prereg']['multiples'][0]
        self.assertEqual(m['state'], 'ganha')
        self.assertAlmostEqual(m['pl'], 1.2 * 1.5 ** 3 - 1, places=3)

    def test_envio_guarda_a_odd_do_momento(self):
        state = {'events': {'1': ev('2026-12-20T20:00:00Z', {'tot|1.5|over': (1.3, 1.2), 'tot|2.5|over': (2.0, 1.7), 'tot|3|over': (2.4, 2.0)})}}
        q.notify(state, NOW, lambda t: 'entregue')
        self.assertEqual(state[q.BOX]['sent']['1']['sends'][0]['odds'], {'over': {'o15': 1.2, 'o25': 1.7}})
