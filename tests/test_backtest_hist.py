import json
import os
import tempfile
import unittest

from scripts import backtest_hist


class BacktestHistTest(unittest.TestCase):
    def test_extracto_so_pinnacle_liquidados_com_p6(self):
        state = {'games': {
            'a': {'fixtureId': 'a', 'kickoff': '2026-12-01T20:00:00Z', 'home': 'H', 'away': 'A', 'league': 'L', 'status': 'ok',
                  'ft': [2, 1], 'settled_at': '2026-12-01T22:30:00Z',
                  'mk': {'ml|home': {'o': 2.0, 'c': 1.9, 'p6': 1.95}, 'ah|-0.5|away': {'o': 1.9, 'p6': None},
                         'xx|1': {'o': 2, 'p6': 2}},
                  'x1': {'ml|home': {'o': 2.5, 'p6': 2.5}},
                  'lines': [{'line': 2.5, 'side': 'over', 'open': 2.1, 'close': 1.9, 'p6': 2.0}]},
            'b': {'fixtureId': 'b', 'kickoff': '2026-12-02T20:00:00Z', 'status': 'ok', 'ft': None,
                  'mk': {'ml|home': {'o': 2.0, 'p6': 1.9}}},
            'c': {'fixtureId': 'c', 'kickoff': '2026-12-02T20:00:00Z', 'status': 'sem_odds', 'ft': [0, 0],
                  'mk': {'ml|home': {'o': 2.0, 'p6': 1.9}}},
        }}
        out = backtest_hist.build(state, 'pinnacle')
        self.assertEqual([g['id'] for g in out['games']], ['a'])
        # 1xBet (x1) fica de fora; mercado sem p6 e chaves desconhecidas também
        self.assertEqual(out['games'][0]['m'], {'ml|home': [2.0, 1.95], 'tot|2.5|over': [2.1, 2.0]})
        self.assertEqual(out['entry_hours'], 6)

    def test_estado_ilegivel_escreve_extracto_vazio(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, 'h.json')
            self.assertEqual(backtest_hist.main(['--state', os.path.join(d, 'nao.json'), '--source', 'pinnapi', '--out', out]), 0)
            with open(out) as fh:
                data = json.load(fh)
            self.assertEqual(data['games'], [])
            self.assertIn('error', data)


if __name__ == '__main__':
    unittest.main()
