"""H4: every environment variable read by scangoal/ and scripts/ is documented in docs/environment.md."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
READ = re.compile(r"""(?:environ\.get|environ\[|getenv|env\.get|\benv)\(?\s*['"]([A-Z][A-Z0-9_]{2,})['"]""")


def read_variables():
    found = {}
    for path in sorted([*ROOT.glob('scangoal/*.py'), *ROOT.glob('scripts/*.py'), *ROOT.glob('scripts/*.sh')]):
        text = path.read_text(encoding='utf-8')
        for name in READ.findall(text):
            found.setdefault(name, path.relative_to(ROOT).as_posix())
        if path.suffix == '.sh':
            for name in re.findall(r'\$\{?([A-Z][A-Z0-9_]{2,})', text):
                found.setdefault(name, path.relative_to(ROOT).as_posix())
    return {k: v for k, v in found.items() if not k.startswith(('GITHUB_', 'RUNNER_'))}


class EnvironmentDoc(unittest.TestCase):
    def test_every_variable_read_is_documented(self):
        doc = (ROOT / 'docs' / 'environment.md').read_text(encoding='utf-8')
        missing = {name: where for name, where in read_variables().items() if f'`{name}`' not in doc
                   and not re.search(r'`%s` / `_%s`' % (re.escape(name.rsplit('_', 1)[0]), re.escape(name.rsplit('_', 1)[-1])), doc)}
        self.assertEqual(missing, {}, 'document these in docs/environment.md')

    def test_scan_finds_the_known_ones(self):
        found = read_variables()
        for name in ('TG_SESSION', 'HIGHLIGHTLY_KEY', 'GOAL_ROI_BRAIN_MEMORY', 'WATCH_SECONDS', 'ODDSPAPI_RESERVE'):
            self.assertIn(name, found)


if __name__ == '__main__':
    unittest.main()
