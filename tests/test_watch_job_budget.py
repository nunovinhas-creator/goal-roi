"""Paragens da cadeia de recolha em 28-29/11/2026: o job era cortado pelo limite e a recolha seguinte nunca era lançada.

Duas correções, testadas aqui sem rede:
1. As leituras rápidas usam só o tempo que resta ao job (scangoal.watch.budget/limits).
2. continuity.yml repõe a cadeia quando uma recolha `cancelled` foi um corte pelo limite (scripts/cancelled_by_timeout.py),
   sem reagir a pendentes substituídos nem a cancelamentos manuais.
"""
import importlib.util
import io
import json
import re
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from scangoal import watch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cancelled_by_timeout', ROOT / 'scripts' / 'cancelled_by_timeout.py')
classifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(classifier)

T0 = datetime(2026, 11, 29, 2, 54, 11, tzinfo=timezone.utc)


def job(seconds, conclusion='cancelled', steps=True):
    return {'conclusion': conclusion, 'steps': [{'name': 'x'}] if steps else [],
            'started_at': T0.isoformat().replace('+00:00', 'Z'),
            'completed_at': (T0 + timedelta(seconds=seconds)).isoformat().replace('+00:00', 'Z')}


class WatchBudget(unittest.TestCase):
    def test_incident_run_gets_only_the_time_left(self):
        # 29/11 02:54:11: as leituras rápidas começaram às 03:04:54 (643 s depois) e foram cortadas às 03:12:24.
        left = watch.budget('2026-11-29T02:54:11Z', T0 + timedelta(seconds=643), deadline=810)
        self.assertEqual(left, 167)
        total, hard = watch.limits(left)
        self.assertEqual((total, hard), (152, 152))
        # Fim das leituras + 85 s do lançamento ficam muito antes dos 18 min do job.
        self.assertLess(643 + total + watch.END_MARGIN + 85, 18 * 60)

    def test_fast_run_keeps_the_usual_cadence(self):
        left = watch.budget('2026-11-29T02:54:11Z', T0 + timedelta(seconds=240), deadline=810)
        self.assertEqual(watch.limits(left), (watch.WATCH_SECONDS, watch.HARD_SECONDS))

    def test_no_time_left_never_goes_negative(self):
        left = watch.budget('2026-11-29T02:54:11Z', T0 + timedelta(seconds=2000), deadline=810)
        self.assertEqual(left, 0)
        self.assertEqual(watch.limits(left), (0, 0))

    def test_missing_or_bad_start_keeps_old_behaviour(self):
        for value in ('', 'ontem', '2026-11-29T02:54:11'):     # vazio, inválido, sem fuso
            self.assertIsNone(watch.budget(value))
        self.assertEqual(watch.limits(None), (watch.WATCH_SECONDS, watch.HARD_SECONDS))

    def test_any_start_time_ends_the_step_before_the_job_limit(self):
        for elapsed in range(0, 1100, 7):
            left = watch.budget('2026-11-29T02:54:11Z', T0 + timedelta(seconds=elapsed), deadline=watch.JOB_DEADLINE)
            total, hard = watch.limits(left)
            if total:   # a última atualização pode ir até `hard`; o passo acaba no maior dos dois
                self.assertLessEqual(elapsed + max(total, hard) + watch.END_MARGIN, watch.JOB_DEADLINE)

    def test_main_skips_reads_without_time_and_never_sleeps_past_the_budget(self):
        env = {'GOAL_ROI_JOB_STARTED_UTC': '2026-11-29T02:54:11Z', 'TG_API_ID': '1', 'TG_API_HASH': 'h',
               'TG_SESSION': 's', 'TG_SCANGOAL': 'b'}
        with patch.dict('os.environ', env), patch.object(watch, 'budget', return_value=60), \
             patch.object(watch, 'watch') as run, patch.object(watch.time, 'sleep') as sleep, \
             patch('sys.stdout', new_callable=io.StringIO) as out, self.assertRaises(SystemExit) as end:
            watch.main()
        run.assert_not_called()
        self.assertEqual(end.exception.code, 0)
        self.assertIn('WATCH_SKIPPED_NO_TIME', out.getvalue())
        self.assertLessEqual(sleep.call_args.args[0], 60)


    def test_main_passes_the_cut_limits_and_bounds_a_stuck_read(self):
        env = {'TG_API_ID': '1', 'TG_API_HASH': 'h', 'TG_SESSION': 's', 'TG_SCANGOAL': 'b'}
        seen = {}

        async def stuck(total=None, hard=None):
            seen.update(total=total, hard=hard)
            import asyncio
            await asyncio.sleep(3600)
        with patch.dict('os.environ', env), patch.object(watch, 'budget', return_value=3), \
             patch.object(watch, 'INTERVAL', 1), patch.object(watch, 'END_MARGIN', 1), patch.object(watch, 'watch', stuck), \
             patch.object(watch.time, 'sleep'), patch('sys.stdout', new_callable=io.StringIO) as out, \
             self.assertRaises(SystemExit) as end:
            watch.main()
        self.assertEqual(seen, {'total': 2, 'hard': 2})
        self.assertEqual(end.exception.code, watch.FAILED_EXIT)
        self.assertIn('WATCH_FAILED TimeoutError', out.getvalue())

class CancelledByTimeout(unittest.TestCase):
    def test_incident_job_cut_at_the_limit_is_eligible(self):
        self.assertTrue(classifier.eligible([job(18 * 60 + 15)]))

    def test_replaced_pending_run_never_started(self):
        self.assertFalse(classifier.eligible([]))
        self.assertFalse(classifier.eligible([job(0, steps=False)]))

    def test_manual_cancel_midway_is_not_restarted(self):
        self.assertFalse(classifier.eligible([job(5 * 60)]))

    def test_other_conclusions_are_left_to_the_existing_path(self):
        self.assertFalse(classifier.eligible([job(18 * 60, conclusion='failure')]))
        self.assertFalse(classifier.eligible([{'conclusion': 'cancelled', 'steps': [{}]}]))   # sem horas

    def test_api_error_decides_false_and_writes_output(self):
        import os, tempfile
        with tempfile.NamedTemporaryFile('r', delete=False) as fh:
            path = fh.name
        env = {'GITHUB_REPOSITORY': 'o/r', 'RUN_ID': '1', 'GH_TOKEN': 't', 'GITHUB_OUTPUT': path}
        with patch.dict('os.environ', env), patch.object(classifier, 'fetch_jobs', side_effect=OSError()), \
             patch('sys.stdout', new_callable=io.StringIO):
            self.assertEqual(classifier.main(), 0)
        self.assertEqual(Path(path).read_text(), 'eligible=false\n')
        os.unlink(path)

    def test_fetch_reads_only_the_jobs_endpoint(self):
        seen = {}

        def fake(request, timeout):
            seen['url'] = request.full_url
            return io.BytesIO(json.dumps({'jobs': [job(1100)]}).encode())
        self.assertTrue(classifier.eligible(classifier.fetch_jobs('o/r', '46217897949', 't', open_url=fake)))
        self.assertEqual(seen['url'], 'https://api.github.com/repos/o/r/actions/runs/46217897949/jobs?per_page=10')


class ContinuityWorkflow(unittest.TestCase):
    """Lido como texto (o CI não tem PyYAML)."""
    def setUp(self):
        text = (ROOT / '.github/workflows/continuity.yml').read_text(encoding='utf-8')
        jobs = text.split('\njobs:\n', 1)[1]
        self.classify = jobs.split('\n  classify:\n', 1)[1].split('\n  restart:\n', 1)[0]
        self.restart = jobs.split('\n  restart:\n', 1)[1].split('\n  observe:\n', 1)[0]

    def test_classifier_is_read_only_and_outside_the_writer_lock(self):
        self.assertIn('    permissions:\n      contents: read\n      actions: read\n', self.classify)
        self.assertNotIn('concurrency', self.classify)
        self.assertNotIn('write', self.classify)
        self.assertIn("github.event.workflow_run.conclusion == 'cancelled'", self.classify)
        self.assertNotIn('secrets.', self.classify)
        self.assertIn('run: python3 -I scripts/cancelled_by_timeout.py', self.classify)

    def test_restart_keeps_the_failure_path_and_adds_only_eligible_cancels(self):
        self.assertTrue(self.restart.startswith('    needs: classify\n'))
        self.assertIn('      group: scangoal-write\n', self.restart)
        self.assertIn('always() &&', self.restart)
        self.assertIn('["failure","timed_out","startup_failure"]', self.restart)
        self.assertIn("needs.classify.outputs.eligible == 'true'", self.restart)
        self.assertIn("github.event_name == 'workflow_run' &&", self.restart)

    def test_collect_job_limit_matches_the_classifier(self):
        collect = (ROOT / '.github/workflows/collect.yml').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^    timeout-minutes: (\d+)', collect, re.M), ['18'])
        self.assertLess(classifier.MIN_SECONDS, 18 * 60)
        self.assertLess(watch.JOB_DEADLINE + 85, 18 * 60)


if __name__ == '__main__':
    unittest.main()
