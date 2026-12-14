import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import alerta_over_provavel as op  # noqa: E402

UTC = dt.timezone.utc
KO = dt.datetime(2026, 12, 14, 18, 0, tzinfo=UTC)


def iso(t):
    return t.isoformat().replace('+00:00', 'Z')


def event(rows, first_seen_h=30):
    return {'home': 'Casa', 'away': 'Fora', 'league': 'Liga', 'starts': iso(KO),
            'first_seen': iso(KO - dt.timedelta(hours=first_seen_h)),
            'mk': {'tot|3.5|over': [[iso(KO - dt.timedelta(hours=h)), o] for h, o in rows],
                   'tot|2.5|over': [[iso(KO - dt.timedelta(hours=30)), 1.70]]}}


class OverProvavel(unittest.TestCase):
    def run_once(self, ev, now, state=None):
        state = state or {'events': {'1': ev}, 'games': {}}
        out = []
        n = op.notify(state, now, lambda t: (out.append(t), 'entregue')[1])
        return state, out, n

    def test_24h_drop_in_band_alerts(self):
        ev = event([(30, 2.50), (10, 2.35)])                       # -6 % desde 24 h antes
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=8))
        self.assertEqual(n, 1)
        self.assertIn('Over provável', out[0])
        self.assertEqual(st['over_provavel']['sent']['1']['windows'], ['24h'])

    def test_6h_drop_in_band_alerts(self):
        ev = event([(30, 2.50), (7, 2.50), (2, 2.33)])             # -6,8 % nas últimas 6 h e nas 24 h
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=1))
        self.assertEqual(st['over_provavel']['sent']['1']['windows'], ['6h', '24h'])

    def test_outside_band_no_alert(self):
        for rows in ([(30, 2.50), (2, 2.40)], [(30, 2.50), (2, 2.20)]):   # -4 % e -12 %
            st, out, n = self.run_once(event(rows), KO - dt.timedelta(hours=1))
            self.assertEqual(n, 0)

    def test_24h_needs_coverage(self):
        ev = event([(10, 2.50), (8, 2.35)], first_seen_h=10)       # queda antes das 6 h; janela de 24 h sem cobertura
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=1))
        self.assertEqual(n, 0)

    def test_sent_once_and_not_after_start(self):
        ev = event([(30, 2.50), (10, 2.35)])
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=8))
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=7), st)
        self.assertEqual(n, 0)
        st2, out2, n2 = self.run_once(event([(30, 2.50), (10, 2.35)]), KO + dt.timedelta(minutes=1))
        self.assertEqual(n2, 0)

    def test_failed_send_retries(self):
        ev = event([(30, 2.50), (10, 2.35)])
        state = {'events': {'1': ev}, 'games': {}}
        op.notify(state, KO - dt.timedelta(hours=8), lambda t: 'falhou')
        self.assertEqual(state['over_provavel']['sent'], {})

    def test_tally(self):
        state = {'over_provavel': {'sent': {'1': {}, '2': {}, '3': {}}},
                 'games': {'1': {'goals': 4}, '2': {'goals': 3}, '3': {'goals': None}}}
        self.assertEqual(op.tally(state), (2, 2, 1))

    def test_public_roi_and_upcoming(self):
        ev = event([(30, 2.50), (10, 2.35)])
        st, out, n = self.run_once(ev, KO - dt.timedelta(hours=8))
        p = op.public(st, KO - dt.timedelta(hours=7))
        self.assertEqual(len(p['upcoming']), 1)
        self.assertTrue(p['upcoming'][0]['alerted'])
        self.assertEqual(p['roi']['o25'], {'n': 0})
        st['games'] = {'1': {'goals': 3}}
        p = op.public(st, KO + dt.timedelta(hours=3))
        self.assertEqual(p['upcoming'], [])
        self.assertEqual(p['roi']['o25']['wins'], 1)          # Over 2,5 a 1,70 ganho
        self.assertAlmostEqual(p['roi']['o25']['units'], 0.70)
        self.assertEqual(p['roi']['o35']['wins'], 0)
        self.assertEqual(p['alerts'][0]['o35_units'], -1)


if __name__ == '__main__':
    unittest.main()
