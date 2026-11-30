"""Plano de 30/11/2026 (auditoria): gerador de hipóteses e avisos de "indício" podem ser congelados por variável."""
import os
import unittest
from unittest.mock import patch

from scangoal import notify
from tests import test_stale_notices as stale
from tests.test_stale_notices import games, live


class HintsSwitch(unittest.TestCase):
    def test_plan_drops_only_hints_when_off(self):
        t = next(c for c in vars(stale).values() if isinstance(c, type) and hasattr(c, 'sent'))('test_01_02_recent_live_hints_are_sent')
        self.assertEqual(len(games(t.sent([live('a', 5), live('b', 29)])[0])), 2)
        real = notify.plan
        with patch.object(notify, 'plan', lambda *a, **k: real(*a, **dict(k, hints=False))):
            self.assertEqual(games(t.sent([live('a', 5), live('b', 29)])[0]), [])

    def test_switch_values(self):
        self.assertTrue(notify.hints_disabled({'GOAL_ROI_HINTS': 'off'}))
        for v in ('on', 'OFF', '', 'false'):
            self.assertFalse(notify.hints_disabled({'GOAL_ROI_HINTS': v}))
        self.assertFalse(notify.hints_disabled({}))

class _Stop(Exception):
    pass


class GeneratorSwitch(unittest.TestCase):
    def test_off_builds_without_registering(self):
        from scangoal import report
        calls = []

        def fake_build(*a, **k):
            calls.append(k['register'])
            raise _Stop

        with patch.object(report, 'build', side_effect=fake_build):
            for value, expected in (('off', False), ('on', True), (None, True)):
                env = {} if value is None else {'GOAL_ROI_BRAIN_GENERATOR': value}
                with self.subTest(value=value), patch.dict(os.environ, env):
                    if value is None:
                        os.environ.pop('GOAL_ROI_BRAIN_GENERATOR', None)
                    with self.assertRaises(_Stop):
                        report.main()
                    self.assertIs(calls[-1], expected)


if __name__ == '__main__':
    unittest.main()
