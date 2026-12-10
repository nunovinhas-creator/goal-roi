import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import team_totals as tt  # noqa: E402


def g(fid, ft=None, mk=None):
    base = {'ml|home': {'o': 1.8, 'c': 1.7}, 'ml|away': {'o': 4.5, 'c': 4.8}}
    base.update(mk or {})
    return {'fixtureId': fid, 'status': 'ok', 'kickoff': '2026-12-0%sT20:00:00Z' % fid[-1], 'home': 'H' + fid,
            'away': 'A' + fid, 'league': 'L', 'mk': base, 'ft': ft}


class TeamTotals(unittest.TestCase):
    def test_drop_from_open_close_and_live_field(self):
        self.assertEqual(tt._drop({'o': 2.0, 'c': 1.8}), 10.0)
        self.assertEqual(tt._drop({'o': 1.8, 'c': 2.0}), 0.0)          # subida não é queda
        self.assertIsNone(tt._drop({'o': 2.0, 'c': 1.8, 'drop': None}))  # ao vivo sem janela inteira
        self.assertEqual(tt._drop({'o': 2.0, 'c': 1.8, 'drop': 7.5}), 7.5)

    def test_favourite(self):
        self.assertEqual(tt.favourite({'ml|home': {'c': 2.5}, 'ml|away': {'c': 2.1}}), ('away', 2.1))
        self.assertEqual(tt.favourite({'ml|home': {'c': 2.5}}), (None, None))

    def test_rows_keep_settled_and_pending_with_drop(self):
        games = [
            g('g1', [3, 1], mk={'tt|home|1.5|over': {'o': 2.0, 'c': 1.8}}),   # queda 10 %, over, favorito (casa) vence
            g('g2', None, mk={'tt|away|0.5|under': {'o': 3.0, 'c': 2.7}}),    # por liquidar, queda 10 % -> fica
            g('g3', None, mk={'tt|away|0.5|under': {'o': 3.0, 'c': 2.95}}),   # por liquidar, queda < 3 % -> sai
            g('g4', [0, 0]),                                             # sem quedas mas com resultado -> base
            {'fixtureId': 'x', 'status': 'no_totals'},
        ]
        out = tt.public(games, 'hist')
        ids = [r['id'] for r in out['rows']]
        self.assertEqual(sorted(ids), ['g1', 'g2', 'g4'])
        r1 = next(r for r in out['rows'] if r['id'] == 'g1')
        self.assertEqual(r1['d'], {'CO1.5': 10.0})
        self.assertEqual(r1['fav'], 'home')
        self.assertEqual(r1['src'], 'hist')

    def test_summary(self):
        games = [
            g('g1', [3, 1], mk={'tt|home|1.5|over': {'o': 2.0, 'c': 1.8}}),
            g('g2', [0, 2], mk={'tt|home|1.5|over': {'o': 2.0, 'c': 1.8}, 'tt|home|0.5|under': {'o': 3.0, 'c': 2.5}}),
            g('g3', [1, 1], mk={'tt|home|0.5|under': {'o': 3.0, 'c': 2.5}}),
        ]
        s = tt.summary(tt.public(games, 'hist')['rows'], 5)
        self.assertEqual(s['CO1.5'], {'n': 2, 'over25': 1, 'fav_n': 2, 'fav_win': 1, 'both': 1, 'team_win': 1})
        self.assertEqual(s['CU0.5'], {'n': 2, 'under25': 2, 'team_lose': 1, 'both': 1})
        self.assertEqual(s['FO2.5']['n'], 0)


if __name__ == '__main__':
    unittest.main()


class Upcoming(unittest.TestCase):
    def test_only_future_events_with_team_drop(self):
        import datetime as dt
        import pinnapi_live as pl
        now = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
        t0 = '2026-12-09T13:00:00Z'
        ev = {'event_id': '1', 'home': 'H', 'away': 'A', 'league': 'L', 'first_seen': t0, 'starts': '2026-12-10T15:00:00Z',
              'lines': {}, 'mk': {'tt|home|1.5|over': [[t0, 2.0], ['2026-12-10T11:40:00Z', 1.8]],
                                  'ml|home': [[t0, 1.7]], 'ml|away': [[t0, 4.5]]}}
        past = dict(ev, event_id='2', starts='2026-12-10T11:00:00Z')
        out = pl.tt_upcoming({'events': {'1': ev, '2': past}}, now)
        self.assertEqual([r['id'] for r in out], ['pinnapi-1'])
        self.assertTrue(out[0]['up'])
        self.assertEqual(out[0]['fav'], 'home')
        self.assertGreaterEqual(out[0]['d']['CO1.5'], 9.9)
