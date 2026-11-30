"""Sinais Polymarket ao vivo na sombra (grupo P_LIVE do protocolo económico de 30/11/2026). Offline."""
import contextlib
import io
import os
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from scangoal import polymarket_close as pc
from scangoal import polymarket_observer as po
from scangoal import polymarket_shadow as ps
from test_polymarket_shadow import RECEIVED, FakeRemote, signal, stamp

START = RECEIVED - timedelta(minutes=30)


def live_remote(start=START):
    remote = FakeRemote()
    iso_z = start.strftime('%Y-%m-%dT%H:%M:%SZ')
    remote.data['parent']['startTime'] = iso_z
    remote.data['child']['startTime'] = iso_z
    for market in remote.data['parent'].get('markets') or []:
        market['gameStartTime'] = start.strftime('%Y-%m-%d %H:%M:%S+00')
    for market in remote.data['child']['markets']:
        market['gameStartTime'] = start.strftime('%Y-%m-%d %H:%M:%S+00')
    remote.data['clob_market']['gst'] = iso_z
    remote.data['search'] = {'events': [remote.data['parent']], 'pagination': {}}
    return remote


def live_signal(minute=29, **changes):
    sent = RECEIVED - timedelta(seconds=90)
    return signal(phase='live', kickoff_utc=None, minute=minute, date_utc=stamp(sent), **changes)


class Shadow(unittest.TestCase):
    def test_live_kickoff_comes_from_the_event(self):
        obs = ps.observe(live_signal(), get=live_remote(), live=True)
        self.assertEqual(obs['status'], 'observed', obs.get('reason'))
        self.assertEqual(obs['phase'], 'live')
        self.assertEqual(obs['kickoff_utc'], START.strftime('%Y-%m-%dT%H:%M:%SZ'))
        self.assertTrue(obs['timing']['evidence_for_signal'])
        self.assertLess(obs['timing']['seconds_to_kickoff'], 0)
        self.assertEqual(obs['orders_sent'], 0)

    def test_inferred_kickoff_too_far_is_not_matched(self):
        obs = ps.observe(live_signal(minute=75), get=live_remote(), live=True)   # 75' + intervalo: ~1 h antes
        self.assertEqual((obs['status'], obs['reason']), ('refused', 'identity_not_found'))

    def test_missing_minute_is_refused(self):
        obs = ps.observe(live_signal(minute=None), get=live_remote(), live=True)
        self.assertEqual(obs['reason'], 'live_minute_unproven')

    def test_live_signal_needs_live_mode_and_pre_needs_pre(self):
        self.assertEqual(ps.observe(live_signal(), get=live_remote())['reason'], 'signal_not_in_scope')
        self.assertEqual(ps.observe(signal(), get=FakeRemote(), live=True)['reason'], 'signal_not_in_scope')

    def test_live_book_before_kickoff_is_refused(self):
        obs = ps.observe(live_signal(minute=0), get=live_remote(RECEIVED + timedelta(minutes=5)), live=True)
        self.assertEqual(obs['reason'], 'live_before_kickoff')

    def test_halftime_correction(self):
        s = live_signal(minute=60)
        self.assertEqual(ps.inferred_kickoff(s), RECEIVED - timedelta(seconds=90) - timedelta(minutes=75))


class Observer(unittest.TestCase):
    def test_eligibility_and_record(self):
        m = live_signal(had_ft_at_first_sight=False, edited_at_first_sight=False, burst=False, in_roi=True)
        self.assertTrue(po.eligible_signal(m))
        self.assertFalse(po.eligible_signal(dict(m, minute=None)))
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
            data, spool = Path(d) / 'data', Path(d) / 'spool'
            data.mkdir()
            spool.mkdir()
            (data / 'messages.jsonl').write_text('', encoding='utf-8')
            with patch.dict(os.environ, {'SCANGOAL_DATA_DIR': str(data)}):
                f = po.Follower(data, spool, get=live_remote(), clock=lambda: RECEIVED)
                self.assertEqual(f.consider(m, 'a' * 64), 1)
                po.ingest(data, spool)
            row = po.journal_rows(data / po.JOURNAL)[1][0]
        self.assertEqual(row['status'], 'contemporaneous')
        self.assertEqual((row['phase'], row['minute']), ('live', 29))
        self.assertEqual(row['kickoff_utc'], START.strftime('%Y-%m-%dT%H:%M:%SZ'))
        self.assertTrue(po.valid_record(row))


class Close(unittest.TestCase):
    def test_live_target_is_five_minutes_after_read(self):
        read = RECEIVED - timedelta(seconds=60)
        obs = {'key': '1:x', 'status': 'contemporaneous', 'phase': 'live', 'token_selected': '123456789012',
               'first_read_utc': read.isoformat(), 'kickoff_utc': START.isoformat()}
        self.assertEqual(pc.target_of(obs), read + timedelta(minutes=5))
        self.assertEqual(pc.pending([obs], [], read + timedelta(minutes=8)), [])
        self.assertEqual(len(pc.pending([obs], [], read + timedelta(minutes=12))), 1)


if __name__ == '__main__':
    unittest.main()
