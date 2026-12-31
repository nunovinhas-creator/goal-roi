"""Previsões do dia (scripts/previsoes.py): perfis, jogos parecidos, escolha, mensagem única por dia e registo do que aconteceu."""
import datetime as dt
import io
import json
import math
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import alerta_quedas_multiplas as q  # noqa: E402
import pinnacle_drops as pd  # noqa: E402
import pinnapi_live as pl  # noqa: E402
import previsoes as pv  # noqa: E402

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 30, 9, 5, tzinfo=UTC)          # 09:05 em Lisboa
MAPA = json.loads((ROOT/'data/perfil_equipas.json').read_text(encoding='utf-8'))
ODDS = {'ml|home': 1.6, 'ml|draw': 4.2, 'ml|away': 6.0, 'tot|1.5|over': 1.25, 'tot|1.5|under': 4.2, 'tot|2.5|over': 1.8, 'tot|2.5|under': 2.1,
        'tt|home|0.5|over': 1.15, 'tt|home|0.5|under': 5.5, 'tt|away|0.5|over': 1.55, 'tt|away|0.5|under': 2.5, 'ah|-1|home': 1.95, 'ah|-1|away': 1.95,
        'ah|-1.5|home': 2.4, 'ah|-1.5|away': 1.6}


def ev(home='Arsenal', away='Everton', league='England - Premier League', h=6, visto=5, odds=None, gone=None):
    ts = pd.iso(NOW - dt.timedelta(minutes=visto))
    return {'home': home, 'away': away, 'league': league, 'starts': pd.iso(NOW + dt.timedelta(hours=h)), 'last_seen': ts, 'gone': gone or {},
            'mk': {k: [[ts, 9.9], [ts, v]] for k, v in (odds or ODDS).items()}}


def perfis(now=None):
    e = lambda t, m, s: {'l': 'E0', 't': t, 'n': t, 'g': [m, s, 1.4, 1.4, 20], 'c': [0., 0., 5, 5], 'k': [0., 0., 2, 2]}  # noqa: E731
    return {'ate': '2026-12-28', 'ligas': [{'id': 'E0', 'golos': [1.5, 1.3], 'cantos': [5.2, 4.6], 'cartoes': [2, 2.2], 'ate': '2026-12-28'}],
            'equipas': [e('Arsenal', .3, -.3), e('Everton', -.2, .1)] + [e('Equipa %d' % i, 0., 0.) for i in range(200)]}


def falha(now):
    raise OSError('sem rede')


class Perfis(unittest.TestCase):
    def test_nomes_das_equipas_um_para_um(self):
        self.assertEqual(len(MAPA['ligas']), 18)
        self.assertEqual(set(MAPA['ligas'].values()), set(MAPA['equipas']))
        self.assertEqual(sum(len(v) for v in MAPA['equipas'].values()), 344)
        for div, eq in MAPA['equipas'].items():
            self.assertEqual(len(set(eq.values())), len(eq), div)

    def test_csv(self):
        txt = '\ufeffDiv,Date,HomeTeam,AwayTeam,FTHG,FTAG,HC,AC,HY,AY,HR,AR\nE0,26/12/2026,A,B,2,1,5,3,1,2,0,1\nE0,27/12/26,B,A,,,,,,,,\nE0,27/12/2026,C,D,0,0,,,1,1,0,0\n'
        self.assertEqual(pv.ler_csv(txt, 'E0'), [(dt.date(2026, 12, 26), 'E0', 'A', 'B', (2, 1), (5, 3), (1, 3)), (dt.date(2026, 12, 27), 'E0', 'C', 'D', (0, 0), None, (1, 1))])

    def test_epoca(self):
        self.assertEqual([pv.epoca(dt.date(2026, 12, 30)), pv.epoca(dt.date(2026, 6, 30)), pv.epoca(dt.date(2026, 7, 1), 1), pv.epoca(dt.date(2099, 8, 1))], ['2627', '2526', '2526', '9900'])

    def test_perfil_so_conta_os_ultimos_20_e_compara_com_a_liga(self):
        d0, jogos = dt.date(2026, 1, 1), []
        for i in range(120):                                # A marca sempre 3 e sofre 0; os outros empatam 1-1
            jogos.append((d0 + dt.timedelta(days=i), 'E0', 'A', 'B%d' % (i % 5), (3, 0), None, None))
            jogos.append((d0 + dt.timedelta(days=i), 'E0', 'C', 'D', (1, 1), (6, 4), None))
        p = pv.perfis(jogos, {'E0': {'A', 'C', 'Nova'}}, {'E0': {'A': 'Equipa A'}})
        a = next(e for e in p['equipas'] if e['t'] == 'A')
        mu = 2.5 / 2
        self.assertEqual((a['n'], a['g'][2:]), ('Equipa A', [3.0, 0.0, 20]))
        self.assertAlmostEqual(a['g'][0], math.log((20 * 3 / mu + 3) / 23), places=2)
        self.assertAlmostEqual(a['g'][1], math.log(3 / 23), places=2)
        self.assertEqual((a['c'], [e['t'] for e in p['equipas']], p['ate']), ([None], ['A', 'C'], '2026-04-30'))

    def test_descarga_pede_duas_epocas_de_18_ligas(self):
        urls = []

        class R(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *a):
                pass

        def abrir(req, timeout):
            urls.append(req.full_url)
            return R(b'Div,Date,HomeTeam,AwayTeam,FTHG,FTAG\n')
        self.assertEqual(pv.descarrega(NOW, abrir, lambda s: None)['equipas'], [])
        self.assertEqual((len(urls), len(set(urls))), (36, 36))
        self.assertTrue(all(u.startswith('https://www.football-data.co.uk/mmz4281/') for u in urls))

    def test_python_e_pagina_fazem_a_mesma_conta(self):
        dados, modelo = pv.base(), pv.carrega('docs/perfil-modelo.json')
        self.assertEqual(len(dados[0]), modelo['jogos'])
        for m in ([71.6, -20.8, 46.2, -43.1, 30.9], [-59.5, 9.8, -13, 40, 25]):
            js = 'const P=require(%s),fs=require("fs");const J=P.lerJogos(fs.readFileSync(%s,"utf8")),M=JSON.parse(fs.readFileSync(%s,"utf8"));console.log(JSON.stringify(P.contas(J,M,{g:%s}).p))' % (
                *(json.dumps(str(ROOT/'docs'/f)) for f in ('previsoes.js', 'perfil-jogos.csv', 'perfil-modelo.json')), json.dumps(m))
            pagina = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)
            aqui = pv.historico(m, dados, modelo)
            for n, p in aqui.items():
                if n in pagina:                             # os handicaps são só do lado de cá
                    self.assertAlmostEqual(p, pagina[n], places=3, msg=n)
            self.assertAlmostEqual(aqui['Casa −1,5'], pagina['Casa vence por 2+'], places=3)
            self.assertAlmostEqual(aqui['Fora +0,5'], pagina['X2'], places=3)
            self.assertAlmostEqual(aqui['Casa −1'] + aqui['Fora +1'], 1, places=3)
            self.assertTrue(all(0 < p < 1 for p in pagina.values()))


class Escolha(unittest.TestCase):
    def test_margem_fora(self):
        p = pv.sem_margem([1.6, 4.2, 6.0])
        self.assertAlmostEqual(sum(p), 1, places=6)
        self.assertTrue(all(x < 1 / o for x, o in zip(p, (1.6, 4.2, 6.0))))

    def test_pinnacle_ignora_linhas_retiradas_e_odds_velhas(self):
        p = pv.pinnacle(ev(), NOW)
        self.assertAlmostEqual(p['Casa vence'] + p['Empate'] + p['Fora vence'], 1, places=3)
        self.assertAlmostEqual(p['Casa −1'] + p['Fora +1'], 1, places=3)
        self.assertAlmostEqual(p['Ambas marcam'] + p['Ambas não marcam'], 1, places=3)
        self.assertAlmostEqual(p['Fora +0,5'], 1 - p['Casa vence'], places=3)                     # sem essa linha: sai do 1X2
        self.assertAlmostEqual(p['Casa 0'], p['Casa vence'] / (p['Casa vence'] + p['Fora vence']), places=3)
        self.assertAlmostEqual(p['Mais de 2,5'], pv.sem_margem([1.8, 2.1])[0], places=3)
        self.assertNotIn('Casa marca 2+', p)                # sem linha 1,5 da casa
        self.assertNotIn('Mais de 2,5', pv.pinnacle(ev(gone={'tot|2.5|under': 'x'}), NOW))
        self.assertEqual(pv.pinnacle(ev(visto=120), NOW), {})

    def test_uma_por_mercado_e_nunca_abaixo_de_140(self):
        p = {'Casa vence': .60, 'Empate': .25, 'Fora vence': .15, 'Casa 0': .80, 'Casa −1': .55, 'Fora +1,5': .70, 'Mais de 1,5': .81, 'Mais de 2,5': .58, 'Casa marca': .95,
             'Fora marca': .5, 'Ambas marcam': .52, 'Ambas não marcam': .48}
        self.assertEqual(pv.escolhas(p), ['Casa vence', 'Mais de 2,5', 'Casa −1', 'Ambas marcam'])     # o handicap fica do lado do favorito
        self.assertEqual(pv.escolhas({'Casa marca': .99, 'Casa vence': .8, 'Empate': .15, 'Fora vence': .05}), [])       # favorito a 1,25: o contrário não é sugestão
        self.assertEqual(pv.escolhas({'Mais de 2,5': 1 / 1.40}), ['Mais de 2,5'])
        self.assertEqual(pv.escolhas({'Mais de 2,5': 1 / 1.39}), [])
        self.assertEqual(pv.escolhas({'Casa vence': .4, 'Empate': .3, 'Fora vence': .3}), [])                            # sem favorito não há 1X2

    def test_as_sugestoes_de_um_jogo_nao_se_contradizem(self):
        p = {'Casa vence': .53, 'Empate': .25, 'Fora vence': .22, 'Casa 0': .70, 'Fora +1': .64, 'Ambas marcam': .49, 'Ambas não marcam': .51, 'Fora marca': .60, 'Menos de 2,5': .55}
        self.assertEqual(pv.escolhas(p), ['Casa 0', 'Menos de 2,5', 'Casa vence', 'Ambas não marcam'])       # «Fora marca» era incompatível

    def test_golos_esperados_e_ambas_marcam(self):
        h, a = pv.golos_esperados(.5, .25, .52)
        self.assertAlmostEqual(1 - math.exp(-(h + a)) * (1 + h + a + (h + a) ** 2 / 2), .52, places=4)
        self.assertGreater(h, a)
        self.assertGreater(pv.ambas(.4, .33, .6), pv.ambas(.4, .33, .4))

    def test_handicap_devolvido_nao_conta(self):
        self.assertEqual([pv._deu('Casa −1', ft) for ft in ([2, 0], [1, 0], [0, 0])], [True, None, False])
        self.assertEqual([pv._deu('Fora +0,5', ft) for ft in ([1, 0], [1, 1])], [False, True])
        self.assertEqual([pv._deu('Fora 0', ft) for ft in ([1, 1], [0, 1])], [None, True])


class Dia(unittest.TestCase):
    def corre(self, state, now=NOW, obter=perfis, status='entregue'):
        out = []
        n = pv.notify(state, now, lambda t: out.append(t) or status, obter)
        return n, out

    def test_uma_mensagem_por_dia_a_partir_das_9(self):
        s = {'events': {'1': ev(), '2': ev('Milan', 'Roma', 'Egypt - Premier League'), '3': ev(h=30), '4': ev(h=.1)}, 'games': {}}
        self.assertEqual(self.corre(s, NOW - dt.timedelta(minutes=10)), (0, []))
        n, out = self.corre(s)
        self.assertEqual((n, len(out), list(s[pv.BOX]['dias']['2026-12-30']['jogos'])), (1, 1, ['1']))
        self.assertIn('Previsões de 30/12', out[0])
        self.assertIn('Arsenal – Everton, 15:05', out[0])
        self.assertIn('<b>Arsenal vence</b>', out[0])
        for titulo in ('Golos', 'Handicap', 'Ambas marcam', '1X2'):
            self.assertIn('<b>%s</b>' % titulo, out[0])
        g = s[pv.BOX]['dias']['2026-12-30']['jogos']['1']
        self.assertEqual((set(g['h']), set(g['p'])), (set(g['picks']),) * 2)
        self.assertTrue(all(p <= 1 / 1.4 for p in g['p'].values()))
        self.assertEqual(self.corre(s, NOW + dt.timedelta(hours=1)), (0, []))

    def test_sem_nada_para_prever_espera_ate_as_10_e_depois_avisa_uma_vez(self):
        for events in ({}, {'1': ev(visto=200)}, {'2': ev(league='Egypt - Premier League', visto=200)}):
            s = {'events': events, 'games': {}}
            self.assertEqual(self.corre(s), (0, []))
            self.assertEqual(s[pv.BOX]['dias'], {})
            n, out = self.corre(s, NOW + dt.timedelta(hours=1))
            self.assertEqual((n, len(out)), (1, 1))
            self.assertIn('Previsões de 30/12', out[0])
            self.assertIn('não encontrei jogos', out[0])
            self.assertEqual(self.corre(s, NOW + dt.timedelta(hours=2)), (0, []))
            p = pv.public(s, NOW + dt.timedelta(hours=2))
            self.assertEqual((p['dia'], p['jogos'], p['outras'], p['status']), ('2026-12-30', [], False, 'entregue'))

    def test_sem_jogos_das_18_ligas_saem_os_das_outras_com_registo_a_parte(self):
        s = {'events': {'2': ev('Zamalek', 'Enppi', 'Egypt - Cup & Shield'), '3': ev(league='Egypt - Cup', h=30)}, 'games': {}}
        n, out = self.corre(s, obter=falha)                  # não espera pelos perfis: não servem para estas ligas
        self.assertEqual((n, list(s[pv.BOX]['dias']['2026-12-30']['jogos'])), (1, ['2']))
        self.assertIn('Hoje não há previsões das 18 ligas. <b>Outras ligas</b>: 1 jogo.', out[0])
        self.assertIn('Zamalek – Enppi, 15:05 (Egypt - Cup &amp; Shield)', out[0])
        self.assertNotIn('perfil', out[0])
        s['games'] = {'2': {'ft': [2, 1]}}
        p = pv.public(s, NOW + dt.timedelta(hours=9))
        self.assertEqual((p['outras'], p['jogos'][0]['h'], p['jogos'][0]['league']), (True, {}, 'Egypt - Cup & Shield'))
        self.assertEqual([v['n'] for v in p['registo'].values()], [0] * 4)
        self.assertEqual((p['registo_outras']['n'], p['registo_outras']['certas']), (3, 3))
        antes = p['registo_outras']
        s[pv.BOX]['dias'].update({'2027-02-%02d' % i: {'em': 'x', 'jogos': {}, 'status': 'entregue'} for i in range(1, pv.DIAS + 1)})
        pv.poda(s)
        self.assertNotIn('2026-12-30', s[pv.BOX]['dias'])
        self.assertEqual((pv.public(s, NOW)['registo_outras'], [v['n'] for v in pv.public(s, NOW)['registo'].values()]), (antes, [0] * 4))

    def test_a_pagina_diz_o_que_se_passa_hoje(self):
        casos = [{'dia': '2026-12-30', 'hora': 9, 'jogos': [1]}, {'dia': None, 'hora': 9, 'jogos': []}, {'dia': '2026-12-31', 'jogos': []},
                 {'dia': '2026-12-31', 'jogos': [1], 'outras': True}, {'dia': '2026-12-31', 'jogos': [1], 'outras': False}]
        js = 'const P=require(%s);console.log(JSON.stringify(%s.map(d=>P.nota(d,"2026-12-31"))))' % (json.dumps(str(ROOT/'docs/previsoes.js')), json.dumps(casos))
        r = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)
        self.assertIn('Estas são as de 30/12/2026', r[0])
        self.assertEqual(r[1], 'As previsões de hoje saem a partir das 9h00.')
        self.assertIn('Hoje não há jogos', r[2])
        self.assertIn('outras ligas', r[3])
        self.assertEqual(r[4], '')

    def test_sem_rede_espera_ate_as_10_e_depois_sai_so_com_a_pinnacle(self):
        s = {'events': {'1': ev(h=8)}, 'games': {}}
        self.assertEqual(self.corre(s, obter=falha), (0, []))
        self.assertIn('sem rede', s[pv.BOX]['erro'])
        s['events']['1']['last_seen'] = pd.iso(NOW + dt.timedelta(minutes=58))
        n, out = self.corre(s, NOW + dt.timedelta(hours=1), falha)
        self.assertEqual((n, s[pv.BOX]['dias']['2026-12-30']['jogos']['1']['h']), (1, {}))
        self.assertEqual(self.corre(s, NOW + dt.timedelta(hours=2)), (0, []))
        self.assertNotIn('erro', s[pv.BOX])                # os perfis chegam mais tarde, sem segunda mensagem
        self.assertEqual(s[pv.BOX]['perfis_dia'], '2026-12-30')

    def test_falha_volta_a_tentar_e_incerta_nao(self):
        s = {'events': {'1': ev()}, 'games': {}}
        self.corre(s, status='falhou')
        self.assertEqual(self.corre(s, status='incerta')[0], 0)
        self.assertEqual(self.corre(s), (0, []))

    def test_duas_fases(self):
        s = {'events': {'1': ev()}, 'games': {}}
        pv.notify(s, NOW, pl.claimer(s, 'r1'), perfis)
        self.assertEqual(pv.public(s, NOW)['status'], 'reservado')
        self.assertEqual(pl.send_outbox(s, 'r1', lambda t: 'entregue', log=lambda *_: None), 1)
        self.assertEqual(pv.public(s, NOW)['status'], 'entregue')

    def test_mensagem_cabe_no_telegram_e_escapa_nomes(self):
        s = {'events': {str(i): ev('Arsenal <b>& Companhia muito comprida %d' % i, 'Everton de nome também bastante comprido %d' % i) for i in range(120)}, 'games': {}}
        out = self.corre(s)[1][0]
        self.assertLessEqual(len(out), pv.LIMITE)
        self.assertIn('Arsenal &lt;b&gt;&amp; Companhia', out)
        self.assertIn('120 jogos.', out)

    def test_registo_do_que_aconteceu(self):
        s = {'events': {str(i): ev(h=6) for i in range(4)}, 'games': {}}
        self.corre(s)
        s['games'] = {str(i): {'ft': [2, 1]} for i in range(4)}
        p = pv.public(s, NOW + dt.timedelta(hours=9))
        self.assertIn('Casa −1', p['jogos'][0]['picks'])
        self.assertEqual({k: (v['n'], v.get('certas')) for k, v in p['registo'].items()},
                         {'golos': (4, 4), 'handicap': (0, None), 'ambas': (4, 4), '1x2': (4, 4)})      # 2-1: o −1 é devolvido
        self.assertEqual((p['jogos'][0]['ft'], p['jogos'][0]['deu']['Casa vence'], p['jogos'][0]['nomes']['Casa vence']), ([2, 1], True, 'Arsenal vence'))
        antes = p['registo']
        s[pv.BOX]['dias'].update({'2027-02-%02d' % i: {'em': 'x', 'jogos': {}, 'status': 'entregue'} for i in range(1, pv.DIAS + 1)})
        pv.poda(s)                                          # o dia antigo passa para a soma e o registo não muda
        self.assertEqual((len(s[pv.BOX]['dias']), pv.public(s, NOW)['registo']), (pv.DIAS, antes))

    def test_estado_vazio_e_pagina(self):
        self.assertEqual(pv.public({}, NOW)['jogos'], [])
        self.assertIn('previsoes', pl.public(pl.load_state('/nonexistent'), NOW))
        html = (ROOT/'docs/pinnacle.html').read_text(encoding='utf-8')
        for x in ('Previsoes.mostra(Object.assign({}, L.previsoes, {melhores: L.melhores_odds}))', 'id="v-previsoes"', 'href="#previsoes"', "if (v === 'previsoes') Previsoes.abre()"):
            self.assertIn(x, html)
        self.assertLess(html.index('src="previsoes.js"'), html.index('Previsoes.mostra'))
        self.assertIs(q.LISBOA, pv.quedas.LISBOA)


if __name__ == '__main__':
    unittest.main()
