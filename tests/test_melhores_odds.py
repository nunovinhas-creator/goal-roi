import datetime as dt
import email.message
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import melhores_odds as mo  # noqa: E402
import previsoes as pv  # noqa: E402

AGORA = dt.datetime(2026, 12, 29, 11, 30, tzinfo=dt.timezone.utc)
CAB = 'Div,Date,Time,HomeTeam,AwayTeam,B365H,B365D,B365A,BWH,BWD,BWA,MaxH,MaxD,MaxA,AvgH,AvgD,AvgA,B365>2.5,B365<2.5,Max>2.5,Max<2.5,Avg>2.5,Avg<2.5,AHh,B365AHH,B365AHA,MaxAHH,MaxAHA,AvgAHH,AvgAHA\n'
LEEDS = 'E0,29/12/2026,19:30,Hull,Leeds,4.75,3.6,1.8,4.6,3.5,1.95,4.75,3.6,1.95,4.56,3.54,1.79,2.1,1.73,2.1,1.8,2.01,1.75,0.5,1.8,2.05,1.85,2.05,1.8,2.01\n'
CITY = 'E0,30/12/2026,20:15,Everton,Man City,5,4.33,1.57,5,4.2,1.61,5.3,4.35,1.70,5.04,4.24,1.59,1.57,2.38,1.6,2.4,1.55,2.36,1,1.85,2,1.85,2,1.8,1.96\n'
OUTRA = 'EC,29/12/2026,19:00,Forest Green,Solihull,1.67,4,4.1,1.7,4,4,1.7,4,4.1,1.66,3.9,4,1.8,2,1.8,2,1.75,1.95,-0.75,1.9,1.9,1.9,1.9,1.85,1.85\n'
PINNACLE = {'ml|home': 4.70, 'ml|draw': 3.65, 'ml|away': 1.82, 'tot|2.5|over': 2.05, 'tot|2.5|under': 1.80}


def resposta(texto, modificado='Tue, 29 Dec 2026 11:11:00 GMT', pedidos=None):
    class R(io.BytesIO):
        headers = email.message.Message()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass
    R.headers = email.message.Message()
    if modificado:
        R.headers['Last-Modified'] = modificado

    def abrir(req, timeout=0):
        if pedidos is not None:
            pedidos.append(req)
        return R(texto.encode())
    return abrir


def falha(codigo):
    def abrir(req, timeout=0):
        raise urllib.error.HTTPError(req.full_url, codigo, 'x', email.message.Message(), None)
    return abrir


def jogo(odds=None, casa='Hull City', fora='Leeds United', inicio='2026-12-29T19:30:00Z', visto='2026-12-29T11:25:00Z', depois=None):
    mk = {k: [['2026-12-29T08:00:00Z', v]] + ([['2026-12-29T11:20:00Z', depois[k]]] if depois and k in depois else []) for k, v in (odds or PINNACLE).items()}
    return {'home': casa, 'away': fora, 'league': 'England - Premier League', 'starts': inicio, 'last_seen': visto, 'mk': mk, 'gone': {}}


class Ficheiro(unittest.TestCase):
    def test_odd_mais_alta_media_e_casa(self):
        x = mo.ler(CAB + LEEDS + OUTRA, {'E0'}, AGORA.date())
        self.assertEqual(list(x), ['E0|Hull|Leeds'])
        o = x['E0|Hull|Leeds']['o']
        self.assertEqual(o['ml|home'], [4.75, 4.56, 'Bet365'])
        self.assertEqual(o['tot|2.5|over'], [2.1, 2.01, 'Bet365'])
        self.assertEqual(x['E0|Hull|Leeds']['k'], '2026-12-29T19:30:00Z')

    def test_vencer_e_handicap_de_meio_golo_sao_a_mesma_aposta(self):
        o = mo.ler(CAB + LEEDS, {'E0'}, AGORA.date())['E0|Hull|Leeds']['o']
        self.assertEqual(o['ml|away'], [2.05, 1.79, 'Bet365'])        # a mais alta das duas; a média fica a do 1X2
        self.assertNotIn('ah|0.5|away', o)
        self.assertEqual(o['ah|0.5|home'], [1.85, 1.8, None])

    def test_engano_do_ficheiro_e_jogos_antigos_ficam_de_fora(self):
        torto = LEEDS.replace('4.75,3.6,1.95,4.56', '9.75,3.6,1.95,4.56')
        self.assertNotIn('ml|home', mo.ler(CAB + torto, {'E0'}, AGORA.date())['E0|Hull|Leeds']['o'])
        self.assertEqual(mo.ler(CAB + LEEDS, {'E0'}, dt.date(2026, 12, 30)), {})
        with self.assertRaises(ValueError):
            mo.ler('<html>em manutenção</html>', {'E0'}, AGORA.date())


class Actualiza(unittest.TestCase):
    def test_a_hora_e_a_do_ficheiro_e_so_muda_com_a_odd(self):
        s = {}
        mo.actualiza(s, AGORA, resposta(CAB + LEEDS))
        self.assertEqual(s[mo.BOX]['linhas']['E0|Hull|Leeds']['em'], '2026-12-29T11:11:00Z')
        pedidos = []
        mo.actualiza(s, AGORA + dt.timedelta(minutes=20), resposta(CAB + LEEDS + CITY, 'Tue, 29 Dec 2026 11:45:00 GMT', pedidos))
        self.assertEqual(pedidos[0].get_header('If-modified-since'), 'Tue, 29 Dec 2026 11:11:00 GMT')
        self.assertEqual({k: x['em'][11:16] for k, x in s[mo.BOX]['linhas'].items()}, {'E0|Hull|Leeds': '11:11', 'E0|Everton|Man City': '11:45'})

    def test_sem_hora_no_ficheiro_so_e_recente_se_mudou_agora(self):
        s = {}
        mo.actualiza(s, AGORA, resposta(CAB + LEEDS, None))
        self.assertIsNone(s[mo.BOX]['linhas']['E0|Hull|Leeds']['em'])
        mo.actualiza(s, AGORA + dt.timedelta(minutes=20), resposta(CAB + LEEDS + CITY, None))
        self.assertIsNone(s[mo.BOX]['linhas']['E0|Hull|Leeds']['em'])
        self.assertEqual(s[mo.BOX]['linhas']['E0|Everton|Man City']['em'], '2026-12-29T11:50:00Z')

    def test_falha_fica_escrita_e_guarda_o_que_havia(self):
        s = {}
        mo.actualiza(s, AGORA, resposta(CAB + LEEDS))
        for abrir, erro in ((falha(500), True), (resposta('<html>'), True), (falha(304), False)):
            mo.actualiza(s, AGORA, abrir)
            self.assertEqual('erro' in s[mo.BOX], erro)
            self.assertEqual(len(s[mo.BOX]['linhas']), 1)

    def test_de_noite_nao_pede_nada(self):
        s = {}
        mo.actualiza(s, dt.datetime(2026, 12, 29, 23, tzinfo=dt.timezone.utc), falha(500))
        self.assertEqual(s, {mo.BOX: {}})


class Acima(unittest.TestCase):
    def linha(self, em='2026-12-29T11:11:00Z', texto=LEEDS, chave='E0|Hull|Leeds'):
        return dict(mo.ler(CAB + texto, {'E0'}, AGORA.date())[chave], em=em)

    def test_a_que_mais_paga(self):
        n, p, o, pin = mo.acima(self.linha(), jogo(), AGORA)
        self.assertEqual((n, o[0], o[2], pin), ('Fora vence', 2.05, 'Bet365', True))
        self.assertGreaterEqual(p * o[0], 1)

    def test_conta_a_mais_exigente_das_duas_horas(self):
        calmo = mo.acima(self.linha(), jogo(), AGORA)[1]
        subiu = mo.acima(self.linha(), jogo(depois={'ml|home': 4.4, 'ml|away': 1.88}), AGORA)[1]
        desceu = mo.acima(self.linha(), jogo(depois={'ml|home': 5.4, 'ml|away': 1.70}), AGORA)[1]
        self.assertLess(subiu, calmo)
        self.assertEqual(desceu, calmo)

    def test_odd_velha_ou_sem_hora_nao_serve(self):
        self.assertIsNone(mo.acima(self.linha('2026-12-29T08:00:00Z'), jogo(), AGORA))
        self.assertIsNone(mo.acima(self.linha(None), jogo(), AGORA))

    def test_sem_pinnacle_usa_a_media_do_mercado(self):
        for ev in (None, jogo(visto='2026-12-29T05:00:00Z')):
            n, p, o, pin = mo.acima(self.linha(texto=CITY, chave='E0|Everton|Man City'), ev, AGORA)
            self.assertEqual((n, o[0], pin), ('Fora vence', 1.7, False))

    def test_nunca_abaixo_da_minima_nem_de_50(self):
        caro = {'ml|home': 6.5, 'ml|draw': 4.2, 'ml|away': 2.9, 'tot|2.5|over': 1.5, 'tot|2.5|under': 2.7}
        x = mo.acima(self.linha(), jogo(caro), AGORA)
        self.assertTrue(x is None or (x[1] >= pv.PROB_MIN and x[1] <= 1 / pv.ODD_MIN and x[1] * x[2][0] >= 1))


class Aviso(unittest.TestCase):
    def estado(self):
        return {'events': {'7': jogo()}, 'games': {}}

    def test_sai_uma_vez_liga_o_id_depois_e_liquida(self):
        s, saiu = self.estado(), []
        envia = lambda t: saiu.append(t) or 'a_enviar:1:0'  # noqa: E731
        mo.notify(s, AGORA, envia, resposta(CAB + LEEDS + CITY))
        mo.settle_mark(s, 'a_enviar:1:0', 'entregue')
        self.assertEqual(len(saiu), 1)
        for t in ('Leeds United vence a 2,05', 'na Bet365', 'hoje 19:30', 'Manchester City vence a 1,70', 'pela média do mercado', 'qua. 20:15', 'Odds vistas hoje 11:11'):
            self.assertIn(t, saiu[0])
        mo.notify(s, AGORA + dt.timedelta(minutes=20), envia, falha(304))
        self.assertEqual(len(saiu), 1)
        (lote,) = s[mo.BOX]['lotes'].values()
        self.assertEqual((lote['status'], lote['jogos']['E0|Hull|Leeds']['eid'], lote['jogos']['E0|Everton|Man City']['eid']), ('entregue', '7', None))
        s['events']['8'] = jogo(casa='Everton', fora='Manchester City', inicio='2026-12-30T20:15:00Z')
        mo.notify(s, AGORA + dt.timedelta(minutes=40), envia, falha(304))
        self.assertEqual(lote['jogos']['E0|Everton|Man City']['eid'], '8')
        s['games'] = {'7': {'ft': [0, 2]}, '8': {'ft': [1, 1]}}
        p = mo.public(s, AGORA)
        self.assertEqual({k: p['registo'][k] for k in ('n', 'certas', 'devolvidas', 'lucro')}, {'n': 2, 'certas': 1, 'devolvidas': 0, 'lucro': .05})
        self.assertEqual({g['nome']: g['deu'] for g in p['jogos']}, {'Leeds United vence': True, 'Manchester City vence': False})
        json.dumps(p)

    def test_mensagem_falhada_volta_a_tentar_enquanto_e_recente(self):
        s = self.estado()
        self.assertEqual(mo.notify(s, AGORA, lambda t: 'falhou', resposta(CAB + LEEDS)), 0)
        self.assertEqual(mo.notify(s, AGORA + dt.timedelta(minutes=20), lambda t: 'entregue', falha(304)), 1)
        self.assertEqual(len(s[mo.BOX]['lotes']), 1)

    def test_no_maximo_duas_por_dia_e_doze_sugestoes(self):
        s, saiu = {'events': {}, 'games': {}}, []
        equipas = list(pv.carrega('data/perfil_equipas.json')['equipas']['E1'].values())
        linha = lambda i, dia: CITY.replace('E0,30/12', 'E1,%d/12' % dia).replace('Everton,Man City', '%s,%s' % (equipas[i], equipas[i + 1]))  # noqa: E731
        for k, dia in enumerate((30, 31, 30)):
            texto = CAB + ''.join(linha(i, dia) for i in range(k, len(equipas) - 1, 1))
            mo.notify(s, AGORA + dt.timedelta(minutes=20 * k), lambda t: saiu.append(t) or 'entregue', resposta(texto, None if k else 'Tue, 29 Dec 2026 11:11:00 GMT'))
        self.assertLessEqual(len(saiu), mo.POR_DIA)
        self.assertEqual(saiu[0].count('mínima 1,'), mo.NA_MENSAGEM)
        self.assertLess(len(saiu[0]), 4000)

    def test_sem_nada_acima_nao_ha_mensagem(self):
        s = {'events': {'7': jogo()}, 'games': {}}
        fraco = LEEDS.replace('4.75,3.6,1.95', '4.60,3.6,1.80').replace(',2.1,1.8,2.01', ',2.02,1.76,2.01').replace('1.85,2.05,1.8,2.01\n', '1.80,1.81,1.8,1.80\n')
        self.assertEqual(mo.notify(s, AGORA, lambda t: self.fail('não devia enviar'), resposta(CAB + fraco)), 0)

    def test_lotes_antigos_ficam_somados(self):
        g = {'kickoff': '2026-12-01T15:00:00Z', 'home': 'A', 'away': 'B', 'eid': '1', 'n': 'Casa vence', 'p': .6, 'odd': 1.8}
        s = {'games': {'1': {'ft': [1, 0]}}, mo.BOX: {'lotes': {'2026-12-%02d' % i: {'em': '2026-12-01T12:00:00Z', 'dia': 'x', 'jogos': {'a': g}, 'status': 'entregue'} for i in range(1, 32)}}}
        antes = mo.public(s, AGORA)['registo']
        mo.poda(s)
        self.assertEqual(len(s[mo.BOX]['lotes']), mo.LOTES)
        self.assertEqual(mo.public(s, AGORA)['registo'], antes)
        self.assertEqual((antes['n'], antes['lucro']), (31, 24.8))


class NasPrevisoes(unittest.TestCase):
    def test_a_mensagem_da_manha_mostra_a_odd_mais_alta(self):
        g = {'kickoff': '2026-12-29T19:30:00Z', 'home': 'Hull City', 'away': 'Leeds United', 'fd': 'E0|Hull|Leeds', 'picks': ['Fora vence', 'Mais de 1,5'], 'p': {'Fora vence': .54, 'Mais de 1,5': .7}}
        s = {pv.ODDS: {'linhas': {'E0|Hull|Leeds': dict(mo.ler(CAB + LEEDS, {'E0'}, AGORA.date())['E0|Hull|Leeds'], em=None)}}}
        self.assertEqual(pv.mais_altas(s, g), {'Fora vence': [2.05, 1.79, 'Bet365', None]})
        t = pv.mensagem('2026-12-29', {'jogos': {'7': g}}, {'7': pv.mais_altas(s, g)})
        self.assertIn('54 % (1,85; há a 2,05)', t)
        self.assertIn('70 % (1,43)', t)
        self.assertNotIn('Há a', pv.mensagem('2026-12-29', {'jogos': {'7': g}}))
        self.assertEqual(pv.mais_altas(s, dict(g, kickoff='2027-02-10T19:30:00Z')), {})


if __name__ == '__main__':
    unittest.main()
