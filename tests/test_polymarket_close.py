"""Preço de fecho Polymarket para o CLV (plano de 30/11/2026)."""
import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from scangoal import polymarket_close as pc
from scangoal import polymarket_observer as po
from scangoal import polymarket_shadow as ps

KICK = datetime(2026, 11, 30, 19, 45, tzinfo=timezone.utc)


def obs(**over):
    base = {'key': '38164:abc', 'message_id': 38164, 'match_id': 'cagliari-vs-ac-milan-20261130', 'status': 'contemporaneous',
            'selection': 'Over 2.5', 'token_selected': '5917787438999844873077943446955830', 'kickoff_utc': '2026-11-30T19:45+00:00',
            'quote': {'best_ask': '0.5', 'best_bid': '0.49', 'fills': [{'net_decimal_odds': '1.9512'}]}}
    base.update(over)
    return base


def history(*points):
    return lambda url: {'payload': {'history': [{'t': int(t.timestamp()), 'p': p} for t, p in points]}, 'sha256': 'x', 'url': url}


class Pending(unittest.TestCase):
    def test_only_contemporaneous_after_kickoff_without_close(self):
        rows = [obs(), obs(key='2:b', status='outside_window'), obs(key='3:c', token_selected=None),
                obs(key='4:d', kickoff_utc='2026-12-01T19:45+00:00')]
        now = KICK + timedelta(minutes=10)
        self.assertEqual([o['key'] for o in pc.pending(rows, [], now)], ['38164:abc'])
        self.assertEqual(pc.pending(rows, [{'key': 'close:38164:abc'}], now), [])
        self.assertEqual(pc.pending(rows, [], KICK + timedelta(minutes=2)), [])


class Capture(unittest.TestCase):
    def test_last_point_before_target_and_clv(self):
        get = history((KICK - timedelta(minutes=20), 0.52), (KICK - timedelta(minutes=2), 0.55), (KICK, 0.70))
        r = pc.capture(obs(), get, KICK + timedelta(minutes=10))
        self.assertEqual(r['status'], 'ok')
        self.assertEqual(r['close_price'], '0.55')
        self.assertEqual(r['point_utc'], '2026-11-30T19:43:00Z')
        self.assertEqual(r['clv_selected_gross'], '0.1000')        # 0.55/0.5 - 1
        self.assertEqual(r['clv_selected_net'], '0.0732')         # 1.9512*0.55 - 1
        self.assertEqual(r['clv_opposite_gross'], '-0.1176')      # 0.45/0.51 - 1
        self.assertEqual(r['orders_sent'], 0)
        self.assertIn('/prices-history?', r['source'])
        self.assertTrue(pc.valid(r))

    def test_old_points_only_retry_then_no_data(self):
        get = history((KICK - timedelta(hours=2), 0.5))
        self.assertIsNone(pc.capture(obs(), get, KICK + timedelta(hours=1)))
        r = pc.capture(obs(), get, KICK + timedelta(hours=49))
        self.assertEqual((r['status'], r['reason']), ('no_data', 'no_point_in_window'))

    def test_network_refusal_retries(self):
        def get(url):
            raise ps.Refusal('network_error', 'x')
        self.assertIsNone(pc.capture(obs(), get, KICK + timedelta(minutes=10)))
        self.assertEqual(pc.capture(obs(), get, KICK + timedelta(hours=49))['status'], 'unavailable')

    def test_run_limit(self):
        rows = [obs(key='%d:k' % i, message_id=i) for i in range(15)]
        get = history((KICK - timedelta(minutes=2), 0.5))
        self.assertEqual(len(pc.run(rows, [], get, KICK + timedelta(minutes=10))), pc.MAX_PER_RUN)


class Ingest(unittest.TestCase):
    def test_follow_pass_and_ingest_append_once(self):
        with tempfile.TemporaryDirectory() as d:
            data, spool = Path(d) / 'data', Path(d) / 'spool'
            data.mkdir()
            spool.mkdir()
            (data / po.JOURNAL).write_text(json.dumps(obs()) + '\n', encoding='utf-8')
            (data / 'messages.jsonl').write_text('', encoding='utf-8')
            follower = po.Follower(data, spool, get=history((KICK - timedelta(minutes=2), 0.6)),
                                   clock=lambda: KICK + timedelta(minutes=10))
            po.closes_pass(follower)
            stats = po.ingest(data, spool)
            self.assertEqual(stats['closes_added'], 1)
            rows = [json.loads(l) for l in (data / pc.JOURNAL).read_text().splitlines()]
            self.assertEqual([r['close_price'] for r in rows], ['0.6'])
            po.closes_pass(follower)                              # já registado: não volta a pedir
            self.assertEqual(po.ingest(data, spool)['closes_added'], 0)
            self.assertEqual(list(spool.glob('close-*.json')), [])


if __name__ == '__main__':
    unittest.main()
