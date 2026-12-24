"""Atribuição das fontes: o fornecedor dos dados e a casa de apostas nunca se confundem, na página e nos ficheiros."""
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import backtest_hist  # noqa: E402
import fontes  # noqa: E402

PAGE = (ROOT/'docs/pinnacle.html').read_text(encoding='utf-8')
NOW = '2026-12-22T12:00:00Z'


def node(expr):
    out = subprocess.run(['node', '-e', 'const F=require(%s);console.log(JSON.stringify(%s))' % (json.dumps(str(ROOT/'docs/fontes.js')), expr)],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class Fontes(unittest.TestCase):
    def test_page_and_files_use_the_same_words(self):
        self.assertEqual(node('F.FONTES'), fontes.FONTES)
        self.assertEqual(node('F.RESULTADOS'), fontes.RESULTADOS)

    def test_provider_and_bookmaker_are_never_mixed(self):
        for f in fontes.FONTES.values():
            self.assertNotEqual(f['dados'], f['casa'])
            self.assertIn(f['casa'], fontes.CASAS.values())
        # o motor do Backtest chama "pinnacle" aos dados da OddsPapi: a página nunca mostra a Pinnacle como fornecedor
        self.assertEqual(node("[F.etiqueta('pinnacle'), F.etiqueta('pinnapi'), F.dados('pinnacle')]"),
                         ['OddsPapi · Pinnacle', 'pinnapi · Pinnacle', 'OddsPapi'])

    def test_every_view_says_where_its_data_comes_from(self):
        views = re.findall(r'<div class="view" id="v-(\w+)" hidden>\s*(?:<div class="fontes" data-fontes="([^"]+)" data-campos="([^"]+)"></div>)?', PAGE)
        esperado = {'overs': 'pinnapi', 'motor': 'pinnapi', 'quedas': 'pinnapi', 'jogos': 'oddspapi', 'pensador': 'oddspapi pinnapi', 'backtest': 'oddspapi pinnapi',
                    'equipas': 'oddspapi pinnapi', 'liquidacao': 'oddspapi pinnapi', 'estado': 'oddspapi pinnapi'}
        self.assertEqual({v: k for v, k, _ in views}, esperado)
        self.assertTrue(all('resultados' in c for _, _, c in views))
        self.assertIn('Fontes.preencher(document)', PAGE)
        self.assertLess(PAGE.index('src="fontes.js"'), PAGE.index('Fontes.preencher(document)'))

    def test_no_raw_engine_names_on_the_page(self):
        self.assertNotRegex(PAGE, r'esc\(row\.source')
        self.assertNotIn('Mercados principais</option>', PAGE)
        self.assertNotRegex(PAGE, r'Pinnacle\s*(/|e a|ou a?)\s*pinnapi')          # a Pinnacle é a casa, não um fornecedor

    def test_result_origin(self):
        self.assertEqual(node("[F.resultado('bsd'), F.resultado('espn', 'outro:ao vivo'), F.resultado('sportscore', 'aproximada'), F.resultado(null)]"),
                         ['BSD', 'ESPN · via ao vivo', 'SportScore · nome aproximado', ''])

    def test_block_shows_only_what_the_area_uses(self):
        so = node("F.bloco('pinnapi', 'abertura resultados')")
        self.assertIn('pinnapi', so)
        self.assertNotIn('OddsPapi):', so)
        self.assertNotIn('Fecho', so)
        self.assertIn('Como se mede a abertura<', so)             # não promete o que a área não mostra
        self.assertIn('Como se medem a abertura e o fecho<', node("F.bloco('pinnapi', 'abertura fecho')"))
        self.assertEqual(node("F.bloco('oddspapi pinnapi', 'abertura fecho')").count('<li>'), 4)

    def test_backtest_extract_carries_source_and_result_origin(self):
        g = {'fixtureId': 'a', 'status': 'ok', 'kickoff': NOW, 'home': 'A', 'away': 'B', 'ft': [1, 0], 'ft_source': 'espn', 'mk': {'ml|home': {'o': 2.0, 'p6': 1.8}}}
        for source, dados in (('pinnacle', 'OddsPapi'), ('pinnapi', 'pinnapi')):
            out = backtest_hist.build({'games': {'a': g}}, source)
            self.assertEqual((out['fonte']['dados'], out['fonte']['casa'], out['games'][0]['fr']), (dados, 'Pinnacle', 'espn'))

    def test_reports_carry_the_source(self):
        import datetime as dt
        import pinnacle_drops as pd
        import pinnapi_live as live
        now = dt.datetime(2026, 12, 22, tzinfo=dt.timezone.utc)
        f = pd.public(pd.load_state('/nonexistent'), now)['fonte']
        self.assertEqual((f['dados'], f['casa'], f['outras_casas']), ('OddsPapi', 'Pinnacle', {'x1': '1xBet'}))
        f = live.public(live.load_state('/nonexistent'), now)['fonte']
        self.assertEqual((f['dados'], f['casa']), ('pinnapi', 'Pinnacle'))


if __name__ == '__main__':
    unittest.main()
