"""D9: pinnapi-live reserves Telegram alerts, the workflow publishes, and only then are they sent (at most once)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import pinnapi_live as pl  # noqa: E402


def state():
    return {'brain': {'picks': {'p1': {'telegram': 'pendente'}, 'p2': {'telegram': 'pendente'}},
                      'picks_hit': {'h1': {'telegram': 'pendente'}}},
            'over_provavel': {'sent': {}}}


def claim_all(s, run):
    send = pl.claimer(s, run)
    for p in list(s['brain']['picks'].values()) + list(s['brain']['picks_hit'].values()):
        p['telegram'] = send('texto %d' % len(s[pl.OUTBOX]))
    s['over_provavel']['sent']['e1'] = {'status': send('over e1')}


class TwoPhase(unittest.TestCase):
    def test_claim_does_not_send_and_marks_every_alert(self):
        s = state()
        claim_all(s, 'r1')
        self.assertEqual(len(s[pl.OUTBOX]), 4)
        self.assertTrue(all(p['telegram'].startswith('a_enviar:r1:') for p in s['brain']['picks'].values()))

    def test_send_records_real_results(self):
        s = state()
        claim_all(s, 'r1')
        results = iter(['entregue', 'incerta', 'entregue', 'entregue'])
        sent = []
        n = pl.send_outbox(s, 'r1', lambda text: (sent.append(text), next(results))[1], log=lambda *_: None)
        self.assertEqual((n, len(sent)), (3, 4))
        self.assertEqual([p['telegram'] for p in s['brain']['picks'].values()], ['entregue', 'incerta'])
        self.assertEqual(s['over_provavel']['sent']['e1']['status'], 'entregue')
        self.assertEqual(s[pl.OUTBOX], [])

    def test_reservation_from_a_crashed_run_is_never_resent(self):
        s = state()
        claim_all(s, 'r1')                                   # published, then the runner died before sending
        sent = []
        pl.send_outbox(s, 'r2', lambda text: sent.append(text) or 'entregue', log=lambda *_: None)
        self.assertEqual(sent, [])
        self.assertEqual({p['telegram'] for p in s['brain']['picks'].values()}, {'incerta'})
        self.assertEqual(s['over_provavel']['sent']['e1']['status'], 'incerta')

    def test_next_claim_expires_old_reservations_first(self):
        s = state()
        claim_all(s, 'r1')
        self.assertEqual(pl.expire_stale(s, 'r2'), 4)
        self.assertEqual(s[pl.OUTBOX], [])
        self.assertEqual(s['brain']['picks_hit']['h1']['telegram'], 'incerta')

    def test_failed_over_alert_is_retried_next_run_as_before(self):
        s = state()
        claim_all(s, 'r1')
        pl.send_outbox(s, 'r1', lambda text: 'falhou', log=lambda *_: None)
        self.assertNotIn('e1', s['over_provavel']['sent'])  # over_prov.notify only skips ids already in 'sent'
        self.assertEqual(s['brain']['picks']['p1']['telegram'], 'falhou')


class RealNotifiers(unittest.TestCase):
    def test_brain_and_over_alerts_go_out_once_through_both_phases(self):
        import datetime as dt
        import alerta_over_provavel as op
        import drops_brain as br
        UTC = dt.timezone.utc
        ko = dt.datetime(2026, 12, 14, 18, 0, tzinfo=UTC)
        now = ko - dt.timedelta(hours=8)
        iso = lambda t: t.isoformat().replace('+00:00', 'Z')
        ev = {'home': 'Casa', 'away': 'Fora', 'league': 'Liga', 'starts': iso(ko), 'first_seen': iso(ko - dt.timedelta(hours=30)),
              'mk': {'tot|3.5|over': [[iso(ko - dt.timedelta(hours=30)), 2.50], [iso(ko - dt.timedelta(hours=10)), 2.35]],
                     'tot|2.5|over': [[iso(ko - dt.timedelta(hours=30)), 1.70]]}}
        pick = {'id': 'x', 'home': 'A', 'away': 'B', 'league': 'L', 'kickoff': br.pd.iso(now + dt.timedelta(hours=6)),
                'key': 'tot|2.5|under', 'bet': 'o25_under', 'odds': 1.85, 'text': 'padrão', 'level': 'confirmado',
                'hold': {'n': 60, 'hit': 0.63, 'base': 0.47}, 'telegram': 'pendente'}
        s = {'events': {'1': ev}, 'games': {}, 'brain': {'picks_hit': {'x': pick}}}
        for run in ('r1',):                                      # phase 1: claim (twice, as a re-run would)
            send = pl.claimer(s, run)
            br.notify(s, now, send, log=lambda *a: None)
            op.notify(s, now, send)
        self.assertEqual(len(s[pl.OUTBOX]), 2)
        send = pl.claimer(s, 'r1')
        br.notify(s, now, send, log=lambda *a: None)             # nothing new to claim: both already marked
        op.notify(s, now, send)
        self.assertEqual(len(s[pl.OUTBOX]), 2)
        out = []
        pl.send_outbox(s, 'r1', lambda text: out.append(text) or 'entregue', log=lambda *a: None)
        self.assertEqual(len(out), 2)
        self.assertEqual(s['brain']['picks_hit']['x']['telegram'], 'entregue')
        self.assertEqual(s['over_provavel']['sent']['1']['status'], 'entregue')
        send = pl.claimer(s, 'r2')                               # the next run never re-claims them
        br.notify(s, now, send, log=lambda *a: None)
        op.notify(s, now, send)
        self.assertEqual(s[pl.OUTBOX], [])


if __name__ == '__main__':
    unittest.main()
