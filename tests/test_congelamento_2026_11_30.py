"""Plano de 30/11/2026 (auditoria): gerador de hipóteses e avisos de "indício" podem ser congelados por variável."""
import os
import unittest
from unittest.mock import patch

from scangoal import notify
from tests import test_stale_notices as stale
from tests.test_stale_notices import games, live


class HintsSwitch(unittest.TestCase):
    def _sent(self):
        t = next(c for c in vars(stale).values() if isinstance(c, type) and hasattr(c, 'sent'))
        return t('test_01_02_recent_live_hints_are_sent').sent([live('a', 5), live('b', 29)])[0]

    def test_hints_on_by_default(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop('GOAL_ROI_HINTS', None)
            self.assertEqual(len(games(self._sent())), 2)

    def test_hints_off_sends_nothing(self):
        with patch.dict(os.environ, {'GOAL_ROI_HINTS': 'off'}):
            self.assertTrue(notify.hints_disabled())
            self.assertEqual(games(self._sent()), [])

    def test_any_other_value_keeps_hints(self):
        for v in ('on', 'OFF', '', 'false'):
            with self.subTest(v=v), patch.dict(os.environ, {'GOAL_ROI_HINTS': v}):
                self.assertFalse(notify.hints_disabled())


class GeneratorSwitch(unittest.TestCase):
    def test_off_builds_without_registering(self):
        from scangoal import report
        calls = []
        with patch.object(report, 'build', side_effect=lambda *a, **k: calls.append(k['register']) or (_ for _ in ()).throw(StopIteration)):
            for value, expected in (('off', False), ('on', True), (None, True)):
                env = {} if value is None else {'GOAL_ROI_BRAIN_GENERATOR': value}
                with self.subTest(value=value), patch.dict(os.environ, env):
                    if value is None:
                        os.environ.pop('GOAL_ROI_BRAIN_GENERATOR', None)
                    with self.assertRaises(StopIteration):
                        report.main()
                    self.assertIs(calls[-1], expected)


if __name__ == '__main__':
    unittest.main()
