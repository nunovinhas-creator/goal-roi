"""Metadados das ligações de leitura ao Telegram (data/telegram_session_log.jsonl)."""
import asyncio
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from telethon import errors

from scangoal import session_log, telegram_diagnostics as diag

NOW = datetime(2026, 11, 29, 17, 0, tzinfo=timezone.utc)
ENV = {'GITHUB_WORKFLOW': 'Collect ScanGoal', 'GITHUB_JOB': 'collect', 'GITHUB_RUN_ID': '46284136629',
       'GITHUB_RUN_ATTEMPT': '1', 'GITHUB_EVENT_NAME': 'workflow_dispatch', 'RUNNER_OS': 'Linux',
       'RUNNER_ARCH': 'X64', 'RUNNER_NAME': 'GitHub Actions 1000000123', 'RUNNER_ENVIRONMENT': 'github-hosted',
       'ImageOS': 'ubuntu24', 'ImageVersion': '20261123.1.0'}


class FakeClient:
    def __init__(self, disconnect_error=None):
        self.disconnect_error = disconnect_error

    async def disconnect(self):
        if self.disconnect_error:
            raise self.disconnect_error


class SessionLog(unittest.TestCase):
    def setUp(self):
        self.dir = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, dict(ENV, SCANGOAL_DATA_DIR=self.dir), clear=True))

    def rows(self):
        path = Path(self.dir) / session_log.NAME
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def run_session(self, prefix, body):
        async def go():
            async with diag.diagnosed_session(FakeClient(), prefix, tolerate_disconnect_error=True):
                await body()
        asyncio.run(go())

    def test_ok_read_records_only_controlled_fields(self):
        async def fine():
            return None
        self.run_session('SCANGOAL', fine)
        (row,) = self.rows()
        self.assertEqual((row['step'], row['outcome'], row['error_class'], row['rpc_code']), ('reader', 'ok', None, None))
        self.assertEqual(row['run_id'], '46284136629')
        self.assertEqual(row['runner_name'], 'GitHub Actions 1000000123')
        self.assertEqual(set(row), {'schema', 'at_utc', 'step', 'outcome', 'error_class', 'rpc_code', *session_log._ENV})

    def test_authorization_loss_records_class_and_code(self):
        async def revoked():
            raise errors.AuthKeyUnregisteredError(request=None)
        with patch.object(diag.authorization_events, 'loss'), self.assertRaises(errors.AuthKeyUnregisteredError):
            self.run_session('WATCH', revoked)
        (row,) = self.rows()
        self.assertEqual((row['step'], row['outcome'], row['error_class'], row['rpc_code']),
                         ('watch', 'authorization_lost', 'AuthKeyUnregisteredError', 401))

    def test_other_errors_and_cancellation_are_errors_without_text(self):
        async def broken():
            raise RuntimeError('texto que pode conter dados sensíveis')
        with self.assertRaises(RuntimeError):
            self.run_session('SCANGOAL', broken)
        async def cancelled():
            raise asyncio.CancelledError()
        with self.assertRaises(asyncio.CancelledError):
            self.run_session('WATCH', cancelled)
        rows = self.rows()
        self.assertEqual([(r['outcome'], r['error_class']) for r in rows], [('error', 'RuntimeError'), ('error', 'CancelledError')])
        self.assertNotIn('sensíveis', (Path(self.dir) / session_log.NAME).read_text())

    def test_unsafe_environment_values_are_dropped_not_truncated(self):
        with patch.dict(os.environ, {'RUNNER_NAME': 'x' * 65, 'ImageVersion': '1.2.3; rm -rf', 'GITHUB_JOB': ''}):
            row = session_log.entry('reader', 'ok', now=NOW)
        self.assertEqual((row['runner_name'], row['image_version'], row['job']), (None, None, None))
        self.assertEqual(row['at_utc'], '2026-11-29T17:00:00+00:00')

    def test_never_raises_and_unknown_values_are_ignored(self):
        self.assertIsNone(session_log.record('other', 'ok'))
        self.assertIsNone(session_log.record('reader', 'weird'))
        with patch.object(session_log, 'data_dir', side_effect=OSError()), patch('builtins.print') as out:
            self.assertIsNone(session_log.record('reader', 'ok'))
        out.assert_called_with('TELEGRAM_SESSION_LOG_FAILED', 'OSError')
        self.assertEqual(self.rows(), [])

    def test_only_the_collection_workflow_writes(self):
        async def fine():
            return None
        for workflow in (None, 'Tests', 'collect scangoal'):
            env = {k: v for k, v in os.environ.items() if k != 'GITHUB_WORKFLOW'}
            if workflow:
                env['GITHUB_WORKFLOW'] = workflow
            with self.subTest(workflow=workflow), patch.dict(os.environ, env, clear=True):
                self.run_session('SCANGOAL', fine)
        self.assertEqual(self.rows(), [])

    def test_other_prefixes_do_not_record(self):
        async def fine():
            return None
        self.run_session('OTHER', fine)
        self.assertEqual(self.rows(), [])


if __name__ == '__main__':
    unittest.main()
