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
