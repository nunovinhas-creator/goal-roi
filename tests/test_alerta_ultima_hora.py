import datetime as dt
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import alerta_overs_altos as oa  # noqa: E402
import alerta_quedas_multiplas as q  # noqa: E402
import alerta_ultima_hora as uh  # noqa: E402
import pinnapi_live as pl  # noqa: E402

KO = dt.datetime(2026, 12, 24, 20, 0, tzinfo=dt.timezone.utc)
NOME = 'queda para mais golos na última hora → Mais de 2,5'


def z(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


def ev(drop_min=30, over=(2, 2.25), ko=KO, extra=None):
    """As linhas `over` caem 15 % `drop_min` minutos antes do início; a 2,5 está parada em 1,60."""
    t0, t1 = z(ko - dt.timedelta(hours=25)), z(ko - dt.timedelta(minutes=drop_min))
    mk = {'tot|2.5|over': [[t0, 1.6]], 'tot|2.5|under': [[t0, 2.4]]}
    mk.update({'tot|%s|over' % L: [[t0, 2.0], [t1, 1.7]] for L in over})
    mk.update({k: [[t0, o], [t1, c]] for k, (o, c) in (extra or {}).items()})
    return {'home': 'Casa', 'away': 'Fora & Cia', 'league': 'L', 'starts': z(ko), 'first_seen': t0, 'mk': mk}


def corre(state, now, send):
    q.notify(state, now, q.silent)
    return uh.notify(state, now, send)


class Regra(unittest.TestCase):
    def entra(self, e, now=KO - dt.timedelta(minutes=30)):
        state = {'events': {'1': e}}
        corre(state, now, lambda t: 'entregue')
        return '1' in state[uh.BOX]['jogos'], '1' in state[uh.BOX]['antes']

    def test_so_quedas_que_aparecem_na_ultima_hora(self):
        self.assertEqual(self.entra(ev()), (True, False))
        self.assertEqual(self.entra(ev(60), KO - dt.timedelta(minutes=60)), (True, False))      # 1 h exacta conta
        self.assertEqual(self.entra(ev(120), KO - dt.timedelta(minutes=110)), (False, True))
        self.assertEqual(self.entra(ev(120)), (False, True))                                    # vista tarde: recolha em falta
        self.assertEqual(self.entra(ev(over=(2,))), (False, False))                             # uma linha não chega
        self.assertEqual(self.entra(ev(over=(), extra={'tot|2|under': (2.0, 1.7), 'tot|3|under': (2.0, 1.7)})), (False, False))

    def test_registo_antigo_nao_passa_a_ultima_hora(self):
        state = {'events': {'1': ev(120)}}
        for m in (110, 50, 10):
            corre(state, KO - dt.timedelta(minutes=m), lambda t: self.fail('não devia enviar'))
        self.assertEqual(state[uh.BOX]['jogos'], {})

    def test_depois_da_meia_noite_conta_a_hora_real_da_queda(self):
        ko = dt.datetime(2026, 12, 25, 0, 40, tzinfo=dt.timezone.utc)
        now = ko - dt.timedelta(minutes=30)
        self.assertEqual(self.entra(ev(300, ko=ko), now), (False, True))
        self.assertEqual(self.entra(ev(35, ko=ko), now), (True, False))

    def test_so_jogos_desde_24_de_dezembro(self):
        ko = dt.datetime(2026, 12, 23, 23, 50, tzinfo=dt.timezone.utc)
        self.assertEqual(self.entra(ev(ko=ko), ko - dt.timedelta(minutes=20)), (False, False))


class Envio(unittest.TestCase):
    NOW = KO - dt.timedelta(minutes=30)

    def test_mensagem_com_o_nome_exacto_uma_vez_por_jogo(self):
        state, out = {'events': {'1': ev()}}, []
        for m in (30, 10):
            corre(state, KO - dt.timedelta(minutes=m), lambda t: out.append(t) or 'entregue')
        self.assertEqual(out, ['<b>%s</b>\n<b>Casa – Fora &amp; Cia</b> · 20:00\nQueda: Mais de 2, Mais de 2,25\nMais de 2,5 a 1,60' % NOME])

    def test_falha_volta_a_tentar_so_antes_do_inicio_e_fica_medida(self):
        state = {'events': {'1': ev()}, 'games': {}}
        corre(state, self.NOW, pl.claimer(state, 'r1'))
        self.assertEqual(len(state[pl.OUTBOX]), 1)
        pl.send_outbox(state, 'r1', lambda t: 'falhou', log=lambda *_: None)
        self.assertEqual(state[uh.BOX]['jogos']['1']['status'], 'falhou')
        self.assertEqual(corre(state, KO + dt.timedelta(minutes=1), lambda t: self.fail('já começou')), 0)
        self.assertEqual(corre(state, KO - dt.timedelta(minutes=10), lambda t: 'entregue'), 1)
        self.assertEqual(uh.public(state, self.NOW)['summary']['games'], 1)

    def test_reserva_de_outra_execucao_fica_incerta_e_nao_repete(self):
        state = {'events': {'1': ev()}}
        corre(state, self.NOW, pl.claimer(state, 'r1'))
        pl.expire_stale(state, 'r2')
        self.assertEqual(state[uh.BOX]['jogos']['1']['status'], 'incerta')
        self.assertEqual(corre(state, KO - dt.timedelta(minutes=10), lambda t: self.fail('não repete')), 0)

    def test_o_alerta_overs_altos_continua_igual(self):
        state = {'events': {'1': ev(over=(3, 3.25, 3.5))}}
        q.notify(state, self.NOW, q.silent)
        send = pl.claimer(state, 'r1')
        oa.notify(state, self.NOW, send)
        uh.notify(state, self.NOW, send)
        out = []
        pl.send_outbox(state, 'r1', lambda t: out.append(t) or 'entregue', log=lambda *_: None)
        self.assertEqual(out[0], '<b>Casa – Fora &amp; Cia</b> · 20:00\nQueda: Over 3, Over 3,25, Over 3,5')
        self.assertTrue(out[1].startswith('<b>%s</b>\n' % NOME))
        self.assertEqual((state[oa.BOX]['sent']['1']['status'], state[uh.BOX]['jogos']['1']['status']), ('entregue', 'entregue'))


class Pagina(unittest.TestCase):
    def test_contas(self):
        a = {'kickoff': z(KO), 'home': 'H', 'away': 'A', 'league': 'L', 'at': 'x', 'lead_h': .5, 'lines': [['tot|3|over', 12.0]], 'misto': False, 'status': 'entregue'}
        jogos = {'1': dict(a, odd=1.5, fair=.6), '2': dict(a, odd=1.5, fair=.64), '3': dict(a, odd=None, fair=None, status='incerta'), '4': dict(a, odd=1.5, fair=.6)}
        state = {uh.BOX: {'jogos': jogos, 'antes': {'5': {'kickoff': z(KO)}, '6': {'kickoff': z(KO)}}},
                 'games': {'1': {'ft': [2, 1]}, '2': {'ft': [1, 1]}, '3': {'ft': [4, 0]}, '5': {'ft': [1, 0]}}}
        p = uh.public(state, KO)
        self.assertEqual(p['summary'], {'games': 4, 'settled': 3, 'hits': 2, 'hit': .6667, 'fair_n': 2, 'fair': .62, 'priced': 2, 'units': -.5, 'roi': -.25})
        self.assertEqual([r['telegram'] for r in p['rows']], ['enviado', 'incerto', 'enviado', 'enviado'])
        self.assertEqual(p['teste'], {'ultima': [3, 3, 2], 'antes': [1, 0, 0]})
        self.assertEqual(uh.public({}, KO)['summary']['games'], 0)

    def test_vigiar(self):
        now = KO - dt.timedelta(minutes=90)
        state = {'events': {'1': ev(100, over=(2,)), '2': ev(100), '3': ev(100, over=()), '4': ev(100, over=(2,), ko=KO + dt.timedelta(hours=5))}}
        corre(state, now, q.silent)
        self.assertEqual([(r['eid'], r['lines'][0], r['odd']) for r in uh.public(state, now)['vigiar']], [('1', [2.0, 15.0], 1.6)])

    def test_nome_exacto_na_pagina(self):
        self.assertEqual(uh.NOME, NOME)
        self.assertIn('<h2>%s</h2>' % NOME, (ROOT / 'docs/pinnacle.html').read_text(encoding='utf-8'))
        self.assertIn('<b>%s</b>' % NOME, (ROOT / 'docs/index.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
