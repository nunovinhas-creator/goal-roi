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
ODDS = {'ml|home': 1.5, 'ml|draw': 4.4, 'ml|away': 7.0, 'tot|1.5|over': 1.25, 'tot|1.5|under': 4.2, 'tot|2.5|over': 1.8, 'tot|2.5|under': 2.1,
        'tt|home|0.5|over': 1.15, 'tt|home|0.5|under': 5.5, 'tt|away|0.5|over': 1.55, 'tt|away|0.5|under': 2.5}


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
                self.assertAlmostEqual(p, pagina[n], places=3, msg=n)
            self.assertTrue(all(0 < p < 1 for p in pagina.values()))


class Escolha(unittest.TestCase):
    def test_margem_fora(self):
        p = pv.sem_margem([1.5, 4.4, 7.0])
        self.assertAlmostEqual(sum(p), 1, places=6)
        self.assertTrue(all(x < 1 / o for x, o in zip(p, (1.5, 4.4, 7.0))))

    def test_pinnacle_ignora_linhas_retiradas_e_odds_velhas(self):
        p = pv.pinnacle(ev(), NOW)
        self.assertAlmostEqual(p['1X'] + p['Fora vence'], 1, places=3)
        self.assertAlmostEqual(p['Mais de 2,5'], pv.sem_margem([1.8, 2.1])[0], places=3)
        self.assertNotIn('Casa marca 2+', p)                # sem linha 1,5 da casa
        self.assertNotIn('Mais de 2,5', pv.pinnacle(ev(gone={'tot|2.5|under': 'x'}), NOW))
        self.assertEqual(pv.pinnacle(ev(visto=120), NOW), {})

    def test_uma_por_familia_com_odd_minima(self):
        p = {'Casa vence': .70, '1X': .90, 'X2': .3, 'Fora vence': .1, 'Mais de 1,5': .81, 'Mais de 2,5': .6, 'Casa marca': .95, 'Fora marca': .5}
        self.assertEqual(pv.escolhas(p), ['Mais de 1,5', 'Casa vence', 'Fora marca'])
        self.assertEqual(pv.escolhas({'Casa marca': .99}), [])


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
        self.assertIn('15:05 Arsenal – Everton', out[0])
        g = s[pv.BOX]['dias']['2026-12-30']['jogos']['1']
        self.assertEqual(set(g['h']), set(g['p']))
        self.assertEqual(self.corre(s, NOW + dt.timedelta(hours=1)), (0, []))

    def test_sem_jogos_ou_sem_odds_frescas_nao_diz_nada(self):
        for events in ({}, {'2': ev(league='Egypt - Premier League')}, {'1': ev(visto=200)}):
            s = {'events': events, 'games': {}}
            self.assertEqual(self.corre(s), (0, []))
            self.assertEqual(s[pv.BOX]['dias'], {})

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
        self.assertIn('Mais de 2,5 com mais acerto previsto', out)

    def test_registo_do_que_aconteceu(self):
        s = {'events': {str(i): ev(h=6) for i in range(4)}, 'games': {}}
        self.corre(s)
        s['games'] = {str(i): {'ft': [2, 1]} for i in range(4)}
        p = pv.public(s, NOW + dt.timedelta(hours=9))
        self.assertEqual((p['registo']['quadrupla']['n'], p['registo']['quadrupla']['certas']), (1, 1))
        self.assertEqual(p['registo']['golos'], {'n': 4, 'previsto': p['jogos'][0]['p']['Mais de 1,5'], 'certas': 4})
        self.assertEqual((p['jogos'][0]['ft'], p['jogos'][0]['deu']['Mais de 2,5']), ([2, 1], True))
        antes = p['registo']
        s[pv.BOX]['dias'].update({'2027-02-%02d' % i: {'em': 'x', 'jogos': {}, 'overs': [], 'status': 'entregue'} for i in range(1, pv.DIAS + 1)})
        pv.poda(s)                                          # o dia antigo passa para a soma e o registo não muda
        self.assertEqual((len(s[pv.BOX]['dias']), pv.public(s, NOW)['registo']), (pv.DIAS, antes))

    def test_estado_vazio_e_pagina(self):
        self.assertEqual(pv.public({}, NOW)['jogos'], [])
        self.assertIn('previsoes', pl.public(pl.load_state('/nonexistent'), NOW))
        html = (ROOT/'docs/pinnacle.html').read_text(encoding='utf-8')
        for x in ('Previsoes.mostra(L.previsoes || {})', 'id="v-previsoes"', 'href="#previsoes"', "if (v === 'previsoes') Previsoes.abre()"):
            self.assertIn(x, html)
        self.assertLess(html.index('src="previsoes.js"'), html.index('Previsoes.mostra'))
        self.assertIs(q.LISBOA, pv.quedas.LISBOA)


if __name__ == '__main__':
    unittest.main()
