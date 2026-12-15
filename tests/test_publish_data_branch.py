"""D8: data branches are published without blind force pushes and without touching the working tree."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'publish_data_branch.sh'


@unittest.skipUnless(shutil.which('git') and shutil.which('bash'), 'git and bash required')
class PublishDataBranch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        self.env = env
        self.git('init', '-q', '--bare', str(self.tmp / 'remote.git'), cwd=self.tmp)
        self.ws = self.tmp / 'ws'
        self.git('clone', '-q', str(self.tmp / 'remote.git'), str(self.ws), cwd=self.tmp)
        (self.ws / 'code.py').write_text('print(1)\n')
        self.git('add', 'code.py')
        self.git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-qm', 'code')
        self.lease = self.tmp / 'lease'
        self.lease.write_text('')

    def git(self, *args, cwd=None):
        return subprocess.run(['git', *args], cwd=cwd or self.ws, env=self.env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def publish(self, lease, *files, message='m'):
        return subprocess.run(['bash', str(SCRIPT), 'dados', str(lease), message, *map(str, files)],
                              cwd=self.ws, env=self.env, capture_output=True, text=True)

    def remote_file(self, name):
        self.git('fetch', '-q', 'origin', 'dados')
        return self.git('show', 'FETCH_HEAD:' + name)

    def test_publishes_single_commit_and_keeps_working_tree(self):
        data = self.tmp / 'estado.json'
        data.write_text('{"v": 1}\n')
        first = self.publish(self.lease, data)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 1}')
        self.assertEqual(self.git('ls-tree', '--name-only', 'FETCH_HEAD'), 'estado.json')
        self.assertEqual(self.git('rev-list', '--count', 'FETCH_HEAD'), '1')
        self.assertTrue((self.ws / 'code.py').exists())
        self.assertEqual(self.git('status', '--porcelain'), '')
        self.assertEqual(self.lease.read_text().strip(), self.git('rev-parse', 'FETCH_HEAD'))
        data.write_text('{"v": 2}\n')
        second = self.publish(self.lease, data)                 # same run, chained lease
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 2}')

    def test_refuses_to_overwrite_a_branch_that_moved(self):
        data = self.tmp / 'estado.json'
        data.write_text('{"v": 1}\n')
        self.assertEqual(self.publish(self.lease, data).returncode, 0)
        stale = self.tmp / 'stale'
        stale.write_text('')                                    # this run thought the branch did not exist
        data.write_text('{"v": "lost"}\n')
        refused = self.publish(stale, data)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(self.remote_file('estado.json'), '{"v": 1}')

    def test_requires_files(self):
        self.assertEqual(self.publish(self.lease).returncode, 2)


if __name__ == '__main__':
    unittest.main()
