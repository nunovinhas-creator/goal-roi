"""Cross-Market Lab: fórmulas, horas, normalização, liquidação, protocolo congelado, acompanhamento e painel."""
import copy
import datetime as dt
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'cross_market'), str(ROOT/'scripts')]
import acompanhar as ac  # noqa: E402
import estrategias as es  # noqa: E402
import nucleo as n  # noqa: E402
import versoes  # noqa: E402

HASH = '84902a2b27d16986d37946c58f7eea38bfd15b2ec882afc002e4b9c5351f5a09'      # congelado antes de ver a validação
ESTUDO = json.loads((ROOT/'docs/cross-market-dados.json').read_text('utf-8'))
INICIO = n.ts('2026-12-26T15:00:00Z')
H = 3600


def iso(t):
    return ac.iso(t)


def jogo(eid='900', inicio=INICIO, **extra):
    """Cinco famílias, com história desde 10 h antes e um movimento a 90 e a 30 min do início."""
    mk = {}
    def par(m, lados, *precos):
        for lado, k in zip(lados, range(len(lados))):
            mk['%s|%s' % (m, lado)] = [[iso(inicio - h * H), p[k]] for h, p in precos]
    ou, ca = ('over', 'under'), ('home', 'away')
    par('tot|2.5', ou, (10, (1.95, 1.87)), (1.5, (1.90, 1.92)), (.5, (1.80, 2.03)))
    par('tot|2.25', ou, (10, (1.70, 2.15)), (1.5, (1.66, 2.21)))
    par('tt|home|1.5', ou, (10, (2.00, 1.80)), (1.5, (1.90, 1.90)))
    par('tt|away|1', ou, (10, (1.95, 1.85)), (1.5, (1.90, 1.90)))
    par('ah|-0.25', ca, (10, (1.95, 1.90)), (1.5, (1.90, 1.95)))
    par('ml', ('home', 'draw', 'away'), (10, (2.30, 3.30, 3.10)), (1.5, (2.25, 3.30, 3.20)))
    e = {'event_id': eid, 'home': 'Alfa', 'away': 'Beta', 'league': 'Liga', 'starts': iso(inicio), 'mk': mk, 'gone': {}, 'lines': {},
         'last_seen': iso(inicio - 60)}
    e.update(extra)
    return e


def prot_facil():
    """O protocolo congelado, mas sem limiar: qualquer previsão dá sinal."""
    p = copy.deepcopy(es.protocolo())
    for x in p['estrategias'].values():
        x['limiar'] = 0.0
    return p


class Formulas(unittest.TestCase):
    def test_margin_is_removed_in_proportion(self):
        p = n.sem_margem(1.90, 1.90)
        self.assertAlmostEqual(p[0], .5)
        self.assertAlmostEqual(sum(n.sem_margem(2.25, 3.3, 3.2)), 1)

    def test_goal_lines(self):
        exacta = 1 - math.exp(-2.5) * (1 + 2.5 + 2.5 ** 2 / 2)
        self.assertAlmostEqual(n.prob_over(2.5, 2.5), exacta, 6)
        # linha inteira: a devolução sai das contas; linha de quarto: metade em cada linha vizinha
        ate1, dois = math.exp(-2.5) * 3.5, math.exp(-2.5) * 2.5 ** 2 / 2
        acima = 1 - ate1 - dois
        self.assertAlmostEqual(n.prob_over(2.5, 2.0), acima / (acima + ate1), 6)
        self.assertTrue(n.prob_over(2.5, 2.5) < n.prob_over(2.5, 2.25) < n.prob_over(2.5, 2.0))

    def test_expected_goals_invert_the_line(self):
        for lam in (.8, 1.7, 2.6, 3.9):
            for L in (1.5, 2.25, 2.5, 3.0):
                self.assertAlmostEqual(n.lam_de(n.prob_over(lam, L), L), lam, 2)

    def test_clv_is_net_of_the_margin(self):
        j = n.Jogo(jogo())
        s = {'mercado': 'tot|2.5', 'lado': 'over', 'odd': 1.90, 'p': .5}
        m = es.medir(j, s)
        pc = (1 / 1.80) / (1 / 1.80 + 1 / 2.03)
        self.assertAlmostEqual(m['clv'], 100 * (1.90 * pc - 1), 6)
        self.assertEqual(m['fecho'], 'directo')


class Horas(unittest.TestCase):
    def test_nothing_after_the_start_is_read(self):
        e = jogo()
        for v in e['mk'].values():
            v.append([iso(INICIO), 9.9])
            v.append([iso(INICIO + 600), 9.9])
        self.assertEqual(n.Jogo(e).s, n.Jogo(jogo()).s)

    def test_a_decision_never_depends_on_what_came_later(self):
        p = prot_facil()
        base = es.sinais(n.Jogo(jogo()), p)
        self.assertLessEqual({'E', 'G', 'G+E'}, {s['e'] for s in base})
        for s in base:
            e = jogo()
            for v in e['mk'].values():                     # muda tudo o que aconteceu depois da decisão
                v[:] = [r for r in v if n.ts(r[0]) <= s['t']] + [[iso(s['t'] + 300), 5.5]]
            outra = [x for x in es.sinais(n.Jogo(e), p) if x['e'] == s['e']]
            self.assertEqual(outra, [s])

    def test_missing_information_is_not_zero_movement(self):
        e = jogo()
        del e['mk']['ml|draw']
        j = n.Jogo(e)
        self.assertIsNone(j.familia('ml', INICIO - H))
        self.assertIsNone(n.eco(j, INICIO - H))
        parado = {f: n.movimento(n.Jogo(jogo()), f, INICIO - 5 * H) for f in n.FAMILIAS}
        self.assertTrue(all(abs(m[0]) < 1e-9 for m in parado.values()))        # viu-se e não mexeu
        self.assertIsNone(n.movimento(j, 'tot', INICIO - 9 * H))               # não havia preço no início da janela

    def test_a_withdrawn_line_stops_counting_after_it_left(self):
        e = jogo(gone={'tot|2.5|over': iso(INICIO - 2 * H), 'tot|2.5|under': iso(INICIO - 2 * H)})
        j = n.Jogo(e)
        self.assertIsNotNone(j.par('tot|2.5', INICIO - 2 * H))
        self.assertIsNone(j.par('tot|2.5', INICIO - H))
        self.assertEqual(j.familia('tot', INICIO - H)[0], 'tot|2.25')

    def test_last_photo_confirms_quotes_only_for_display(self):
        self.assertGreater(n.Jogo(jogo()).par('tot|2.25', INICIO - 60)['idade'], 60)
        x = n.Jogo(jogo(), visto=True).par('tot|2.25', INICIO - 60)
        self.assertLess(x['idade'], 1)
        self.assertGreater(x['parada'], 60)                                    # vista agora, parada há mais de uma hora


class Protocolo(unittest.TestCase):
    def test_rules_are_the_frozen_ones(self):
        p = es.protocolo()
        self.assertEqual(p['sha256'], HASH)
        self.assertEqual(ESTUDO['protocolo']['sha256'], HASH)
        self.assertEqual(p['teste_final_desde'], '2026-12-24T00:00:00Z')
        self.assertLess(p['validacao'][1], p['teste_final_desde'][:10])
        self.assertEqual(set(p['estrategias']), {'E', 'G', 'F', 'E+F', 'G+E', 'E+G+F'})

    def test_classification_follows_the_written_rule(self):
        for k, v in ESTUDO['validacao'].items():
            treino = ESTUDO['protocolo']['estrategias'][k]['treino']['clv']
            espera = 'REJEITADA' if v['clv'] <= 0 or treino <= 0 else 'SHADOW TEST' if v['clv_ic_corr'][0] > 0 else 'PROMISSORA'
            self.assertEqual(ESTUDO['classificacao'][k], espera)
        self.assertNotIn('VALIDADA', ESTUDO['classificacao'].values())        # só depois do teste final

    def test_periods_do_not_overlap(self):
        p = {'t': set(), 'v': set()}
        for r in ESTUDO['sinais']:
            p[r[1]].add(dt.datetime.fromtimestamp(60 * r[2], dt.timezone.utc).strftime('%Y-%m-%d'))
        self.assertLessEqual(max(p['t']), '2026-12-14')
        self.assertTrue('2026-12-15' <= min(p['v']) and max(p['v']) <= '2026-12-21')


class Acompanhar(unittest.TestCase):
    def setUp(self):
        self.p, self.lab = prot_facil(), ac.vazio(es.protocolo())

    def seguir(self, agora, eventos):
        ac.seguir(self.lab, eventos, self.p, agora)

    def test_signal_life(self):
        ev = {'900': jogo()}
        self.seguir(INICIO - 5 * H, ev)
        self.assertEqual(self.lab['sinais'], {})                               # antes da hora de decisão não há sinal
        self.seguir(INICIO - 50 * 60, ev)
        s = self.lab['sinais']['E|900']
        self.assertEqual((s['hora'], s['registado']), (iso(INICIO - H), iso(INICIO - 50 * 60)))
        self.assertNotIn('clv', s)
        self.seguir(INICIO - 20 * 60, ev)
        self.assertEqual(self.lab['sinais']['E|900']['registado'], iso(INICIO - 50 * 60))     # a primeira hora fica
        self.seguir(INICIO + H, ev)
        s = self.lab['sinais']['E|900']
        self.assertTrue(s['antes'])
        self.assertEqual(s['mercado'].split('|')[0], 'tot')
        ac.liquidar(self.lab, {'pinnapi-900': {'ft': [2, 1], 'ft_source': 'bsd'}})
        s = self.lab['sinais']['E|900']
        self.assertEqual(s['golos'], [2, 1])
        self.assertAlmostEqual(s['pl'], s['odd'] - 1 if s['lado'] == 'over' else -1.0)
        antes = json.dumps(self.lab['sinais'], sort_keys=True)
        ev['900']['mk']['tot|2.5|over'][0][1] = 3.0                             # medido uma vez, não se volta a tocar
        self.seguir(INICIO + 2 * H, ev)
        self.assertEqual(json.dumps(self.lab['sinais'], sort_keys=True), antes)
        self.assertEqual((self.lab['total_avaliados'], self.lab['perdidos']), (1, 0))

    def test_late_registration_is_marked(self):
        self.seguir(INICIO + H, {'900': jogo()})
        self.assertFalse(self.lab['sinais']['E|900']['antes'])

    def test_games_before_the_final_test_are_ignored(self):
        cedo = n.ts('2026-12-23T23:59:00Z')
        self.seguir(cedo + H, {'900': jogo(inicio=cedo)})
        self.assertEqual((self.lab['sinais'], self.lab['total_avaliados']), ({}, 0))

    def test_lost_game_is_counted_and_its_signals_leave(self):
        self.seguir(INICIO - 50 * 60, {'900': jogo()})
        self.assertTrue(self.lab['sinais'])
        ac.arrumar(self.lab, {}, INICIO + 5 * H)
        self.assertEqual((self.lab['sinais'], self.lab['abertos'], self.lab['perdidos']), ({}, {}, 1))

    def test_rescheduled_game_drops_the_old_signal(self):
        self.seguir(INICIO - 50 * 60, {'900': jogo()})
        self.seguir(INICIO - 49 * 60, {'900': dict(jogo(), starts=iso(INICIO + 24 * H))})
        self.assertEqual(self.lab['sinais'], {})

    def test_youth_games_stay_out_of_the_profit(self):
        self.seguir(INICIO + H, {'900': jogo(league='Liga U19')})
        ac.liquidar(self.lab, {'900': {'ft': [0, 0]}})
        s = self.lab['sinais']['E|900']
        self.assertEqual(s['golos'], [0, 0])
        self.assertNotIn('pl', s)
        self.assertIn('clv', s)

    def correr(self, d, agora, estado, *antigos):
        ficheiros = []
        for i, x in enumerate((estado, *antigos)):
            ficheiros.append(str(d/('e%d.json' % i)))
            Path(ficheiros[-1]).write_text(json.dumps(x), 'utf-8')
        out = StringIO()
        with redirect_stdout(out):
            c = ac.main(['--lab', str(d/'lab.json'), '--painel', str(d/'painel.json'), '--agora', iso(agora), *ficheiros])
        return c, out.getvalue()

    def test_whole_run_and_old_versions(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            agora = INICIO - 3 * H
            c, _ = self.correr(d, agora, {'events': {'900': jogo(last_seen=iso(agora - 300))}, 'games': {}, 'fonte': {'dados': 'pinnapi'}})
            self.assertEqual(c, 0)
            p = json.loads((d/'painel.json').read_text('utf-8'))
            g = p['jogos'][0]
            self.assertEqual((g['casa'], len(g['fam']), p['fonte']['dados']), ('Alfa', 5, 'pinnapi'))
            self.assertTrue(all(60 * m <= agora for f in g['fam'].values() for m, _ in f['s']))
            self.assertEqual(p['teste']['avaliados'], 0)
            # uma pausa de 8 h: o jogo só existe numa versão intermédia da recolha
            c, _ = self.correr(d, INICIO + 5 * H, {'events': {}, 'games': {}}, {'events': {'900': jogo()}, 'games': {}})
            lab = json.loads((d/'lab.json').read_text('utf-8'))
            self.assertEqual((lab['total_avaliados'], lab['perdidos'], lab['abertos']), (1, 0, {}))

    def test_changed_rules_or_broken_state_stop_the_run(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            (d/'lab.json').write_text(json.dumps(dict(ac.vazio(es.protocolo()), protocolo='outro')), 'utf-8')
            c, msg = self.correr(d, INICIO, {'events': {}, 'games': {}})
            self.assertEqual(c, 1)
            self.assertIn('o protocolo mudou', msg)
            (d/'lab.json').unlink()
            self.assertEqual(self.correr(d, INICIO, {'games': {}})[0], 1)
            self.assertFalse((d/'painel.json').exists())

    def test_versions_to_read_after_a_pause(self):
        agora = n.ts('2026-12-26T12:00:00Z')
        act = [{'timestamp': iso(agora - 1200 * i), 'after': '%040x' % (i + 1)} for i in range(40)]
        self.assertEqual(versoes.escolher(iso(agora - 1800), act, agora), [])  # sem pausa não há nada a recuperar
        v = versoes.escolher(iso(agora - 8 * H), act, agora)
        horas = [(int(s, 16) - 1) / 3 for s in v]
        self.assertEqual(len(v), 2)
        self.assertTrue(all(2.5 <= b - a < 3 for a, b in zip([0] + horas, horas + [8])))    # a recolha guarda cada jogo 3 h


def node(expr):
    out = subprocess.run(['node', '-e', 'const L=require(%s),d=require(%s);const S=L.doEstudo(d);console.log(JSON.stringify(%s))' % (
        json.dumps(str(ROOT/'docs/cross-market.js')), json.dumps(str(ROOT/'docs/cross-market-dados.json')), expr)], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class Painel(unittest.TestCase):
    PAGE = (ROOT/'docs/cross-market.html').read_text('utf-8')

    def test_page_recalculates_the_study(self):
        r = node("Object.fromEntries(Object.keys(d.validacao).map(e=>{const m=L.medir(L.filtrar(S,{e,per:'v'}));return [e,[m.sinais,m.clv,m.mov,m.roi,m.resultados]]}))")
        for k, v in ESTUDO['validacao'].items():
            self.assertEqual((r[k][0], r[k][4]), (v['n'], v['n_res']))
            for a, b in zip(r[k][1:4], (v['clv'], v['mov'], v['roi'])):
                self.assertAlmostEqual(a, b, 2)

    def test_settlement_shares_and_drawdown(self):
        s = "[1,.5,0,-.5,-1,-1,1].map((x,i)=>({casa:'a'+i,fora:'b',ini:i,odd:2,pl:x,clv:1,mov:0,p:.5}))"
        r = node("(m=>({...m,curva:m.curva.map(c=>c[1])}))(L.medir(%s))" % s)
        self.assertEqual((r['lucro'], r['queda'], r['seq'], r['curva'][-1]), (0, 2.5, 3, 0))
        self.assertAlmostEqual(r['acerto'], 100 * 2.5 / 5)                      # 1 + ½ + 1 ganhas, ½ + 1 + 1 perdidas
        self.assertEqual(node("L.partes({odd:1.9,pl:.45})"), [.5, 0])

    def test_final_test_rows_come_from_the_live_file(self):
        vivo = {'teste': {'sinais': [{'e': 'E', 'inicio': '2026-12-26T15:00:00Z', 'casa': 'A', 'fora': 'B', 'liga': 'L', 'mercado': 'tot|2.25', 'lado': 'under',
                                      'odd': 1.9, 'p': .5, 'previsto': -.2, 'idade': 12}]}}
        r = node('L.doTeste(%s)' % json.dumps(vivo))[0]
        self.assertEqual((r['per'], r['linha'], r['clv'], r['pl']), ('f', 2.25, None, None))
        self.assertEqual(node("L.resultado(L.doTeste(%s)[0])" % json.dumps(vivo)), 'por jogar')

    def test_words(self):
        self.assertEqual(node("[L.decimal(-0.04,1),L.sinal(1.25,1),L.mercado('ah|-0.75'),L.mercado('tt|away|1.5'),L.amostra(99),L.ha(75)]"),
                         ['0,0', '+1,3', 'Handicap casa −0,75', 'Fora mais de 1,5', 'pequena', 'há 1 h 15 min'])

    def test_page_says_provider_bookmaker_and_never_promises(self):
        self.assertIn('data-fontes="pinnapi"', self.PAGE)
        self.assertIn('Casa: <b>Pinnacle</b>', self.PAGE)
        self.assertNotRegex(self.PAGE.lower(), 'scangoal|lucrativ|garantid')
        self.assertIn('href="cross-market.html"', (ROOT/'docs/index.html').read_text('utf-8'))

    def test_text_from_the_data_is_escaped(self):
        for campo in ('g.casa', 'g.fora', 'g.liga', 's.casa', 's.fora', 's.liga'):
            for m in re.finditer(r"\+ (\w*\(?)%s\b" % re.escape(campo), self.PAGE):
                self.assertEqual(m.group(1), 'esc(', campo)


class Isolamento(unittest.TestCase):
    """O Lab só lê o que já está publicado: sem chaves, sem mensagens, sem pedidos de odds e sem tocar nos outros workflows."""
    W = (ROOT/'.github/workflows/cross-market-lab.yml').read_text('utf-8')

    def test_workflow(self):
        self.assertNotIn('secrets.', self.W)
        self.assertNotIn('environment:', self.W)
        self.assertNotRegex(self.W, r'(?i)telegram|TG_BOT|curl |python3 [^\n]*(pinnapi_live|pinnacle_drops)')
        self.assertEqual(set(re.findall(r'publish_data_branch\.sh (\S+)', self.W)), {'cross-market-painel-dados'})
        self.assertEqual(set(re.findall(r'gh workflow run (\S+)', self.W)), {'cross-market-lab.yml'})
        self.assertIn('group: cross-market-lab\n', self.W)
        self.assertRegex(self.W, r'actions/checkout@[0-9a-f]{40}\n')

    def test_code_makes_no_requests(self):
        for f in (ROOT/'cross_market').glob('*.py'):
            self.assertNotRegex(f.read_text('utf-8'), r'urllib|requests|http\.client|socket|os\.environ|subprocess', f.name)

    def test_other_workflows_do_not_depend_on_the_lab(self):
        for f in (ROOT/'.github/workflows').glob('*.yml'):
            if f.name != 'cross-market-lab.yml':
                self.assertNotIn('cross-market', f.read_text('utf-8'), f.name)


if __name__ == '__main__':
    unittest.main()
