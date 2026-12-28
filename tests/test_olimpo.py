"""Visão do Olimpo: a página mostra só o que está nos ficheiros publicados, com hora e origem, e nada promete.

A amostra (tests/fixtures/olimpo.json) é real, de 23/12/2026 às 12:03. As contas correm em node; a página corre no
navegador, sem rede (tests/olimpo_pagina.cjs)."""
import json
import os
import re
import shutil
import subprocess
import unittest
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXO = json.loads((ROOT/'tests/fixtures/olimpo.json').read_text('utf-8'))
PAGE = (ROOT/'docs/olimpo.html').read_text('utf-8')
JS = (ROOT/'docs/olimpo.js').read_text('utf-8')
CENA = (ROOT/'docs/olimpo-cena.js').read_text('utf-8')
MIN, H = 60000, 3600000


def ms(s):
    return round(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)


def node(expr, dados=None):
    """Avalia uma expressão com O (as contas), f (a amostra), T (12:05), J (jogos), GH (GitHub) e E (as 24 h de acontecimentos)."""
    codigo = '''const O = require(%s), f = JSON.parse(require('fs').readFileSync(0, 'utf8')), T = Date.parse(f.agora);
const GH = {runs: O.execucoes(f.runs), prs: O.pedidos(f.pulls)}, J = O.jogos(f.vivo, f.lab), E = O.acontecimentos(f.vivo, f.lab, J, GH, T - 24 * O.H, T + 12 * O.H);
const M = id => O.MAQUINA.find(m => m.id === id);
console.log(JSON.stringify(%s))''' % (json.dumps(str(ROOT/'docs/olimpo-core.js')), expr)
    out = subprocess.run(['node', '-e', codigo], input=json.dumps(dados or FIXO), capture_output=True, text=True)
    assert out.returncode == 0, out.stderr[-2000:]
    return json.loads(out.stdout)


def _playwright():
    if not shutil.which('node'):
        return False
    ha = subprocess.run(['node', '-e', "require('playwright')"], cwd=ROOT, capture_output=True).returncode == 0
    if not ha and os.environ.get('CI'):                    # na CI a falta é um erro, nunca um teste ignorado em silêncio
        raise RuntimeError('Playwright em falta na CI: a página da Visão do Olimpo tem de ser testada')
    return ha


@unittest.skipUnless(shutil.which('node'), 'node indisponível')
class Contas(unittest.TestCase):
    def test_games_and_phases(self):
        r = node("Object.fromEntries([...J.values()].map(j => [j.casa + ' – ' + j.fora, [O.fase(j, T), j.paisNome, j.ft]]))")
        self.assertEqual(r['Erzurumspor – Antalyaspor'], ['por começar', 'Turquia', None])
        self.assertEqual(r['Sivasspor – Samsunspor'], ['em curso', 'Turquia', None])
        self.assertEqual(r['Internazionale – Lazio'], ['com resultado', 'Itália', [1, 2]])
        self.assertEqual(sum(v[0] == 'à espera de resultado' for v in r.values()), 1)
        self.assertEqual(len(r), 8)
        self.assertEqual(node("(j => [-1, 0, 114, 115].map(m => O.fase(j, j.ko + m * O.MIN)))([...J.values()].find(j => j.casa === 'Internazionale'))"),
                         ['por começar', 'em curso', 'em curso', 'à espera de resultado'])

    def test_every_event_has_a_time_and_a_known_origin(self):
        ids = {m['id'] for m in node('O.MAQUINA')}
        eventos = node('E')
        t = ms(FIXO['agora'])
        self.assertGreater(len(eventos), 100)
        self.assertEqual([e['t'] for e in eventos], sorted(e['t'] for e in eventos))
        for e in eventos:
            self.assertTrue(t - 24 * H <= e['t'] <= t + 12 * H, e)
            self.assertIn(e['g'], ('golos', 'resultado', 'decisao', 'alerta', 'jogo', 'robo'))
            self.assertTrue(e.get('de') in ids or e.get('inicio'), e)
            self.assertTrue(e['txt'])
            if e['t'] > t:
                self.assertTrue(e.get('inicio'), e)                              # do futuro só há horas de início

    def test_drops_are_the_published_ones(self):
        """Uma linha por jogo, grupo e minuto: a maior queda; as outras contam-se. Conferido aqui sem usar o código da página."""
        V = FIXO['vivo']
        jogos = {str(x['event_id']) for x in V['upcoming'] + V['finished']}
        grupos = {}
        linhas = [(str(r['event_id']), r) for r in V['drops_api']['rows']] + [(str(x['event_id']), r) for x in V['finished'] for r in x['api']]
        for i, r in linhas:
            if i in jogos and r['category'] == 'golos' and not r['is_live']:
                g = 'golos' if r['market'] in ('total', 'team_total') else 'resultado'
                grupos.setdefault((i, g, (r['ts'] + MIN // 2) // MIN), []).append(r['drop_pct'])
        t = ms(FIXO['agora'])
        esperado = {k: max(v) for k, v in grupos.items() if t - 24 * H <= k[2] * MIN <= t}
        visto = {(e['jogo'], e['g'], (e['t'] + MIN // 2) // MIN): e['curto'] for e in node("E.filter(e => (e.curto || '').endsWith('%'))")}
        self.assertEqual(set(visto), set(esperado))
        self.assertGreaterEqual(len(visto), 10)
        for k, v in esperado.items():
            self.assertEqual(visto[k], '−%d\u00a0%%' % int(v + .5), k)

    def test_live_corner_and_card_moves_stay_out(self):
        d = json.loads(json.dumps(FIXO))
        base = {'category': 'golos', 'market': 'total', 'designation': 'over', 'points': 2.5, 'from': 4, 'to': 2, 'drop_pct': 50, 'ts': ms(d['agora']) - 9 * MIN, 'is_live': False}
        jogo = d['vivo']['finished'][0]
        fora = [dict(base, is_live=True), dict(base, category='cantos'), dict(base, home='Sivasspor (Bookings)')]
        jogo['api'] += fora
        d['vivo']['drops_api']['rows'] += [dict(x, event_id=jogo['event_id'], league=jogo['league'], home=x.get('home', jogo['home'])) for x in fora]
        self.assertEqual(node("E.filter(e => e.curto === '−50\u00a0%').length", d), 0)
        jogo['api'].append(base)
        self.assertEqual(node("E.filter(e => e.curto === '−50\u00a0%').length", d), 1)

    def test_decisions_alerts_and_results_are_all_there(self):
        V, t = FIXO['vivo'], ms(FIXO['agora'])
        conta = node("E.reduce((a, e) => { const k = e.final ? 'final' : e.g + '|' + e.de; a[k] = (a[k] || 0) + 1; return a; }, {})")
        dentro = lambda linhas, campo: sum(t - 24 * H <= ms(x[campo]) <= t for x in linhas)
        self.assertEqual(conta['decisao|pensador'], dentro(V['thinker']['picks'], 'decided_at'))
        self.assertEqual(conta['decisao|quedas'], dentro(V['quedas_multiplas']['rows'], 'at'))
        self.assertEqual(conta['alerta|overs'], dentro(V['overs_altos']['rows'], 'at'))
        d = json.loads(json.dumps(FIXO))                                          # desde 28/12: só registo; alerta é o padrão em foco
        for r in d['vivo']['overs_altos']['rows']:
            r['telegram'] = False
        eid = next(x['eid'] for x in V['quedas_multiplas']['rows'] if t - 24 * H <= ms(x['at']) <= t)
        bet = {'eid': eid, 'at': next(x['at'] for x in V['quedas_multiplas']['rows'] if x['eid'] == eid), 'odd': 1.42, 'drop': 12.05}
        d['vivo']['padrao_foco'] = {'open': [dict(bet, status='entregue')], 'past': [dict(bet, status='registado')]}
        self.assertEqual(node("E.filter(e => e.g === 'alerta').map(e => [e.de, e.depois])", d), [['pensador', 'telegram']])
        self.assertEqual(conta['final'], dentro(V['games'], 'settled_at'))
        self.assertEqual(node("E.find(e => e.final && e.txt.includes('1–2')).det"), 'por ESPN')

    def test_robots(self):
        casos = node('''(() => {
          const r = (ini, fim, res) => ({runs: [{wf: '.github/workflows/' + (ini[2] || 'pinnapi-live.yml'), ini: T - ini[0] * O.MIN, fim: fim == null ? null : T - fim * O.MIN, resultado: res || null}]});
          const e = (id, gh) => { const x = O.robo(M(id), f.vivo, f.lab, gh, T); return [x.trabalha, x.mau, x.frase]; };
          return {
            real: e('recolha', GH), espera: e('recolha', r([12], null)), parado: e('recolha', r([50], null)), sem_github: e('recolha', {runs: []}),
            falhou: e('liquidacao', r([30, 0, 'pinnacle-drops.yml'], 29, 'failure')), corre: e('liquidacao', r([3, 0, 'pinnacle-drops.yml'], null)),
            bem: e('liquidacao', r([30, 0, 'pinnacle-drops.yml'], 29, 'success')), nada: e('testes', r([5], null)), incerto: e('testes', {runs: []})
          }; })()''')
        self.assertEqual(casos['real'][:2], [False, False])                      # começou às 12:02, trabalha 2,5 min, são 12:05
        self.assertEqual(casos['espera'], [False, False, 'À espera do próximo ciclo, por volta das 12:13.'])
        self.assertEqual(casos['parado'], [False, True, 'Sem sinal há 50 min.'])
        self.assertEqual(casos['sem_github'][:2], [True, False])                 # sem GitHub vale a hora da última fotografia
        self.assertEqual(casos['falhou'], [False, True, 'Falhou às 11:35.'])
        self.assertEqual(casos['corre'], [True, False, 'A trabalhar há 3 min.'])
        self.assertEqual(casos['bem'], [False, False, 'Última execução às 11:35.'])
        self.assertEqual(casos['nada'][2], 'Sem execuções nas últimas horas.')
        self.assertEqual(casos['incerto'][2], 'Estado por confirmar no GitHub.')

    def test_failures_of_the_same_minute_are_one_line(self):
        d = json.loads(json.dumps(FIXO))
        hora = '2026-12-23T11:23:%02dZ'
        d['vivo']['errors'] = [{'at': hora % i, 'error': 'ESPN 2026-12-%d: OSError' % (15 + i)} for i in range(4)] + [
            {'at': hora % 9, 'error': 'Highlightly HTTP 429'}, {'at': '2026-12-23T10:00:00Z', 'error': 'https://x.test/y?chave=1 falhou'}]
        r = {(e['de'], e['txt'], e['n'], e['det']) for e in node('E.filter(e => e.erro)', d)}
        self.assertEqual(r, {('espn', '4 pedidos falhados', 4, ''), ('highlightly', 'Limite de pedidos atingido', 1, ''), ('recolha', 'Pedido falhado', 1, '')})

    def test_words(self):
        self.assertEqual(node("['tot|2.75', 'tot|3|under', 'ml', 'ml|away', 'ah|-0.5', 'ah|1.5|away', 'tt|home|0.5', 'tt|away|2.5|under', 'btts|no', 'dc|x2'].map(O.mercado)"), [
            'Mais de 2,75', 'Menos de 3', 'Vitória da casa', 'Vitória de fora', 'Handicap casa −0,5', 'Handicap fora −1,5', 'Casa mais de 0,5', 'Fora menos de 2,5',
            'Não marcam as duas', 'X2'])
        self.assertEqual(node("[O.num(-0.04, 1), O.mais(1.25, 1), O.tempo(75 * O.MIN), O.tempo(27 * O.H), O.plural(1, 'jogo', 'jogos')]"),
                         ['0,0', '+1,3', '1 h 15 min', '1 dia 3 h', '1 jogo'])
        chaves = {p['key'] for p in FIXO['vivo']['brain']['hit']['picks']}
        for k, nome in zip(sorted(chaves), node('%s.map(O.mercado)' % json.dumps(sorted(chaves)))):
            self.assertNotIn('|', nome, k)                                       # nenhuma chave interna chega à página

    def test_unknown_country_keeps_its_name(self):
        r = node("[O.pais('Atlantis - Cup'), O.pais('Portugal - Primeira Liga'), O.pais('')]")
        self.assertEqual([x['nome'] for x in r], ['Atlantis', 'Portugal', 'Outros'])
        self.assertTrue(all(-180 <= x['lon'] <= 180 for x in r))

    def test_games_that_start_together_are_one_line(self):
        r = node("O.agrupa([...J.values()].slice(0, 3).map(j => ({t: T, inicio: true, jogo: j.id, g: 'jogo', txt: 'Começou'})), J)")
        self.assertEqual((len(r), r[0]['txt'], len(r[0]['jogos'])), (1, '3 jogos começaram', 3))

    def test_empty_or_partial_files_do_not_break(self):
        for vazio in ({'vivo': None, 'lab': None}, {'vivo': {}, 'lab': {}}, {'lab': None}):
            d = dict(FIXO, runs={}, pulls=None, **vazio)
            self.assertIsInstance(node('E', d), list)


class Pagina(unittest.TestCase):
    def test_reads_only_what_is_public(self):
        """Só lê os ramos publicados e a API pública do GitHub: sem chaves, sem escrita, sem HTML feito à mão."""
        codigo = re.sub(r'http://www\.w3\.org/2000/svg', '', JS + CENA)
        self.assertEqual(set(re.findall(r'https?://[^\'"\s]+', codigo)), {
            'https://raw.githubusercontent.com/nunovinhas-creator/goal-roi/', 'https://api.github.com/repos/nunovinhas-creator/goal-roi/'})
        self.assertNotRegex(codigo, r"(?i)authorization|bearer|token|method:|XMLHttpRequest|sendBeacon|innerHTML|insertAdjacentHTML|document\.write|sessionStorage|indexedDB|cookie")
        # no navegador fica só o nível de detalhe a que o aparelho chegou
        self.assertEqual(sorted(re.findall(r'localStorage[^,)]*', codigo)), ['localStorage.getItem(MEMORIA', 'localStorage.setItem(MEMORIA'])
        self.assertEqual(len(re.findall(r'\bfetch\(', codigo)), 1)

    @unittest.skipUnless(shutil.which('node'), 'node indisponível')
    def test_robots_shown_are_the_workflows_that_exist(self):
        for m in node('O.MAQUINA.filter(m => m.wf)'):
            if m['wf'] != 'pages-build-deployment':                              # este é do próprio GitHub Pages
                self.assertTrue((ROOT/'.github/workflows'/m['wf']).exists(), m['wf'])

    @unittest.skipUnless(shutil.which('node'), 'node indisponível')
    def test_the_bot_name_is_never_shown(self):
        self.assertNotRegex(PAGE + JS + CENA, r'(?i)scan\s*goal')
        self.assertEqual(node("['ScanGoal', '@scangoal_bot', 'Scan Goal ao vivo', 'scan-goal'].map(O.limpo)"), ['bot', 'bot', 'bot ao vivo', 'bot'])
        d = json.loads(json.dumps(FIXO))
        d['pulls'][0]['title'] = 'Desliga a recolha ScanGoal'
        self.assertIn('Desliga a recolha bot', [e['det'] for e in node('E', d)])

    def test_says_provider_and_bookmaker_and_never_promises(self):
        self.assertIn('data-fontes="pinnapi"', PAGE)
        for antes in ('fontes.js', 'olimpo-core.js', 'olimpo-cena.js'):
            self.assertLess(PAGE.index('src="%s"' % antes), PAGE.index('src="olimpo.js"'))
        self.assertIn('Odds da Pinnacle', JS)
        self.assertIn('nenhuma estratégia está validada', JS)
        self.assertNotRegex((PAGE + JS).lower(), 'lucrativ|garantid')

    def test_home_page_links_to_it(self):
        self.assertIn('href="olimpo.html"', (ROOT/'docs/index.html').read_text('utf-8'))
        self.assertIn('href="index.html"', PAGE)

    @unittest.skipUnless(_playwright(), 'playwright indisponível')
    def test_browser(self):
        r = subprocess.run(['node', 'tests/olimpo_pagina.cjs'], cwd=ROOT, capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 0, r.stdout[-6000:] + r.stderr[-2000:])


if __name__ == '__main__':
    unittest.main()
