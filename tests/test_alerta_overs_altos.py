import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import alerta_overs_altos as oa  # noqa: E402
import alerta_quedas_multiplas as q  # noqa: E402
import melhores_odds  # noqa: E402
import padrao_foco as pf  # noqa: E402
import previsoes  # noqa: E402
import pinnapi_live as pl  # noqa: E402

NOW = dt.datetime(2026, 12, 20, 10, 0, tzinfo=dt.timezone.utc)


def ev(over, starts='2026-12-20T20:00:00Z', extra=None):
    """over: linhas Over que caem 15 %; a linha 2,5 existe sempre, parada, para haver odd."""
    mk = {'tot|2.5|over': (1.6, 1.6), 'tot|2.5|under': (2.4, 2.4)}
    mk.update({'tot|%s|over' % L: (2.0, 1.7) for L in over})
    mk.update(extra or {})
    return {'home': 'Casa', 'away': 'Fora', 'league': 'L', 'starts': starts, 'first_seen': '2026-12-19T08:00:00Z',
            'mk': {k: [['2026-12-19T09:00:00Z', o], ['2026-12-20T09:40:00Z', c]] for k, (o, c) in mk.items()}}


class Regra(unittest.TestCase):
    def ok(self, *lines):
        return bool(oa.evaluate(ev(lines), NOW))

    def test_os_oito_jogos_de_20_e_21_de_dezembro(self):
        bons = {'Bilbao': (3, 3.25, 3.5, 3.75), 'Rio Ave': (3.75, 4, 4.25, 5.5), 'Craiova': (2.75, 3, 3.25, 3.5, 4.5),
                'Venezia': (3, 3.25, 3.5), 'Atalanta': (3.75, 4, 4.25), 'Heidenheim': (3.75, 4.5, 5.5)}
        for nome, linhas in bons.items():
            self.assertTrue(self.ok(*linhas), nome)
        self.assertFalse(self.ok(2, 2.25, 2.5, 2.75, 3, 3.25), 'Getafe')
        self.assertFalse(self.ok(3, 4.5), 'Andorra')

    def test_quedas_noutros_mercados_nao_contam(self):
        e = ev((3, 3.25), extra={'ml|home': (2.0, 1.6), 'ah|-1|home': (2.0, 1.6), 'tot|3|under': (2.0, 1.6), 'tot|3.5|under': (2.0, 1.6)})
        self.assertEqual(oa.evaluate(e, NOW), [])

    def test_so_jogos_de_hoje_por_comecar(self):
        self.assertFalse(oa.evaluate(ev((3, 3.25, 3.5), '2026-12-21T12:00:00Z'), NOW))
        self.assertFalse(oa.evaluate(ev((3, 3.25, 3.5), '2026-12-20T09:30:00Z'), NOW))


class Envio(unittest.TestCase):
    def test_uma_mensagem_por_jogo_e_nova_tentativa_se_falhar(self):
        state, out = {'events': {'1': ev((3, 3.25, 3.5)), '2': ev((2, 3, 3.25))}}, []
        self.assertEqual(oa.notify(state, NOW, lambda t: 'falhou'), 0)
        self.assertEqual(state[oa.BOX]['sent'], {})
        for _ in range(2):
            oa.notify(state, NOW, lambda t: out.append(t) or 'entregue')
        self.assertEqual(out, ['<b>Casa – Fora</b> · 20:00\nQueda: Over 3, Over 3,25, Over 3,5'])
        rec = state[oa.BOX]['sent']['1']
        self.assertEqual(rec['odd'], 1.6)
        self.assertAlmostEqual(rec['fair'], 0.6, delta=0.01)

    def test_as_duas_fases_do_telegram(self):
        state = {'events': {'1': ev((3, 3.25, 3.5))}}
        q.notify(state, NOW, q.silent)
        oa.notify(state, NOW, pl.claimer(state, 'r1'))
        self.assertEqual(len(state[pl.OUTBOX]), 1)                     # só o alerta novo vai para a caixa de saída
        self.assertEqual(pl.send_outbox(state, 'r1', lambda t: 'entregue', log=lambda *_: None), 1)
        self.assertEqual(state[oa.BOX]['sent']['1']['status'], 'entregue')
        self.assertEqual(state[q.BOX]['sent']['1']['sends'][0]['status'], q.SILENT)
        state = {'events': {'1': ev((3, 3.25, 3.5))}}
        oa.notify(state, NOW, pl.claimer(state, 'r1'))
        pl.send_outbox(state, 'r1', lambda t: 'falhou', log=lambda *_: None)
        self.assertEqual(state[oa.BOX]['sent'], {})                    # falha confirmada: volta a tentar

    def test_quedas_multiplas_sem_mensagem_continuam_na_pagina(self):
        state = {'events': {'1': ev((2, 2.25), extra={'ml|home': (2.0, 1.6), 'ah|-1|home': (2.0, 1.6)})}, 'games': {}}
        self.assertEqual(q.notify(state, NOW, q.silent), 0)
        self.assertEqual({r['group'] for r in q.public(state, NOW)['rows']}, {'over', 'home'})

    def test_so_o_padrao_as_odds_e_as_previsoes_enviam_para_o_telegram(self):
        send = lambda t: 'entregue'  # noqa: E731
        self.assertEqual([m for _, m, how in pl.alert_plan(send, True) if how is not q.silent], [pf, melhores_odds, previsoes])
        self.assertTrue(all(how is q.silent for _, _, how in pl.alert_plan(send, False)))

    def test_sem_mensagem_continua_a_ser_medido(self):
        state = {'events': {'1': ev((3, 3.25, 3.5))}, 'games': {'1': {'ft': [2, 1]}}}
        self.assertEqual(oa.notify(state, NOW, q.silent), 0)
        r = oa.public(state, NOW)
        self.assertEqual((r['summary']['alerts'], r['summary']['hits'], r['rows'][0]['telegram']), (1, 1, False))


class Pagina(unittest.TestCase):
    def test_acerto_e_rendimento(self):
        a = {'kickoff': '2026-12-20T20:00:00Z', 'home': 'H', 'away': 'A', 'league': 'L', 'at': 'x', 'status': 'entregue', 'lines': [['tot|3|over', 12.0]]}
        state = {'games': {'1': {'ft': [2, 1]}, '2': {'ft': [1, 0]}, '3': {'ft': [4, 0]}, '4': {}},
                 oa.BOX: {'since': 'x', 'sent': {'1': dict(a, odd=1.5, fair=0.65), '2': dict(a, odd=1.5, fair=0.61), '3': dict(a, odd=None, fair=None),
                                                 '4': dict(a, odd=1.5, fair=0.6), '5': dict(a, status='incerta', odd=1.5, fair=0.6)}}}
        s = oa.public(state, NOW)['summary']
        self.assertEqual((s['alerts'], s['settled'], s['hits'], s['priced']), (4, 3, 2, 2))
        self.assertEqual((s['hit'], s['hit_priced'], s['fair'], s['roi']), (0.6667, 0.5, 0.63, -0.25))
        self.assertEqual(oa.public({}, NOW)['summary']['alerts'], 0)


if __name__ == '__main__':
    unittest.main()
