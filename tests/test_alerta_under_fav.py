import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import alerta_under_fav as A        # noqa: E402

NOW = dt.datetime(2026, 12, 11, 12, 0, tzinfo=dt.timezone.utc)


def ev(eid, starts, under=(2.40, 2.25), over=(1.66, 1.72), ml=(1.40, 4.8, 7.5)):
    t0, t1 = '2026-12-10T15:00:00Z', '2026-12-11T11:00:00Z'
    mk = {'tot|2.5|under': [[t0, under[0]], [t1, under[1]]], 'tot|2.5|over': [[t0, over[0]], [t1, over[1]]],
          'ml|home': [[t0, ml[0]]], 'ml|draw': [[t0, ml[1]]], 'ml|away': [[t0, ml[2]]]}
    return {'event_id': eid, 'home': 'Casa%s' % eid, 'away': 'Fora%s' % eid, 'league': 'Liga', 'starts': starts, 'mk': mk}


class AlertaA(unittest.TestCase):
    def test_condicao(self):
        self.assertIsNotNone(A.evaluate(ev('1', '2026-12-11T19:00:00Z'), NOW))
        self.assertIsNone(A.evaluate(ev('2', '2026-12-11T19:00:00Z', under=(2.40, 2.36)), NOW))     # queda < 3 %
        self.assertIsNone(A.evaluate(ev('3', '2026-12-11T19:00:00Z', ml=(2.4, 3.3, 3.0)), NOW))    # sem favorito
        self.assertIsNone(A.evaluate(ev('4', '2026-12-12T19:00:00Z'), NOW))                       # amanhã
        self.assertIsNone(A.evaluate(ev('5', '2026-12-11T11:30:00Z'), NOW))                       # já começou
        self.assertIsNone(A.evaluate(ev('6', '2026-12-11T19:00:00Z', over=(1.66, 1.69)), NOW))     # Over 2,5 < 1,70
        self.assertIsNotNone(A.evaluate(ev('7', '2026-12-11T19:00:00Z', over=(1.66, 1.70)), NOW))  # 1,70 conta

    def test_anula_quando_over_desce_abaixo_de_170(self):
        e = ev('1', '2026-12-11T19:00:00Z')
        st = {'events': {'1': e}}
        out = []
        send = lambda t: (out.append(t), 'entregue')[1]
        A.notify(st, NOW, send)
        e['mk']['tot|2.5|over'].append(['2026-12-11T12:10:00Z', 1.65])
        self.assertEqual(A.notify(st, NOW + dt.timedelta(minutes=20), send), 1)
        self.assertIn('anulada', out[-1])
        self.assertIn('abaixo de 1,70', out[-1])

    def test_envia_uma_vez_e_conta_acertos(self):
        st = {'events': {'1': ev('1', '2026-12-11T19:00:00Z'), '2': ev('2', '2026-12-11T20:00:00Z', under=(2.4, 2.4))}}
        out = []
        send = lambda t: (out.append(t), 'entregue')[1]
        self.assertEqual(A.notify(st, NOW, send), 1)
        self.assertEqual(A.notify(st, NOW, send), 0)
        self.assertEqual(len(out), 1)
        self.assertIn('Condição A', out[0])
        st['games'] = {'1': {'ft': [2, 1]}}
        self.assertEqual(A.tally(st), (1, 1))

    def test_falha_tenta_outra_vez(self):
        st = {'events': {'1': ev('1', '2026-12-11T19:00:00Z')}}
        A.notify(st, NOW, lambda t: 'falhou')
        self.assertEqual(st['alerta_a']['sent'], {})

    def test_anula_e_volta(self):
        e = ev('1', '2026-12-11T19:00:00Z')
        st = {'events': {'1': e}}
        out = []
        send = lambda t: (out.append(t), 'entregue')[1]
        A.notify(st, NOW, send)
        e['mk']['tot|2.5|under'].append(['2026-12-11T12:10:00Z', 2.39])       # queda passa a < 3 %
        later = NOW + dt.timedelta(minutes=20)
        self.assertEqual(A.notify(st, later, send), 1)
        self.assertIn('anulada', out[-1])
        self.assertFalse(st['alerta_a']['sent']['1']['ativo'])
        self.assertEqual(A.notify(st, later, send), 0)                       # só um aviso
        e['mk']['tot|2.5|under'].append(['2026-12-11T12:30:00Z', 2.20])       # volta a cumprir
        self.assertEqual(A.notify(st, later + dt.timedelta(minutes=20), send), 1)
        self.assertIn('Condição A —', out[-1])
        self.assertTrue(st['alerta_a']['sent']['1']['ativo'])
        self.assertEqual(st['alerta_a']['sent']['1']['envios'], 2)
        st['games'] = {'1': {'ft': [0, 0]}}
        self.assertEqual(A.tally(st), (0, 1))

    def test_sem_aviso_depois_do_inicio(self):
        e = ev('1', '2026-12-11T12:30:00Z')
        st = {'events': {'1': e}}
        out = []
        A.notify(st, NOW, lambda t: (out.append(t), 'entregue')[1])
        e['mk']['tot|2.5|under'].append(['2026-12-11T12:20:00Z', 2.40])
        A.notify(st, NOW + dt.timedelta(minutes=40), lambda t: (out.append(t), 'entregue')[1])
        self.assertEqual(len(out), 1)


if __name__ == '__main__':
    unittest.main()
