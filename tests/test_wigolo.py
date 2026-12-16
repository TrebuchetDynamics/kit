"""Offline search routing with stand-in executables and no network."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SEARCH = Path(__file__).resolve().parents[1] / 'skills/wigolo/scripts/search.sh'


class WigoloTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.env = dict(os.environ, PATH=str(self.root), TMPDIR=str(self.root))
        for name in ('mktemp', 'rmdir'):
            (self.root / name).symlink_to(shutil.which(name))
        node = self.root / 'node'
        node.write_text('#!/bin/sh\nexit "${NODE_EXIT:-0}"\n')
        node.chmod(0o755)
        self.stub('npx')

    def stub(self, name):
        binary = self.root / name
        binary.write_text("""#!/bin/sh
printf '%s\\0' "${0##*/}" "$PWD" "$@"
exit "${STUB_EXIT:-0}"
""")
        binary.chmod(0o755)

    def search(self, *args):
        return subprocess.run(['/bin/sh', SEARCH, *args], cwd=self.root, env=self.env,
                              text=True, capture_output=True)

    def test_installed_cli_gets_one_literal_query_and_propagates_failure(self):
        self.stub('wigolo')
        self.env['STUB_EXIT'] = '7'
        query = '--help "two words" $(echo unsafe)\n--json'
        result = self.search(query)
        self.assertEqual(result.returncode, 7, result.stderr)
        tool, _, *args = result.stdout.split('\0')
        self.assertEqual(tool, 'wigolo')
        self.assertEqual(args, ['search', ' ' + query, '--max-results=5', '--read=2', '--json', ''])

    def test_pinned_fallback_runs_outside_project(self):
        result = self.search('Python 3.14 release notes')
        self.assertEqual(result.returncode, 0, result.stderr)
        tool, cwd, *args = result.stdout.split('\0')
        self.assertEqual(tool, 'npx')
        self.assertNotEqual(Path(cwd), self.root)
        self.assertFalse(Path(cwd).exists())
        self.assertEqual(args[:4], ['--yes', 'wigolo@0.4.0', 'search', ' Python 3.14 release notes'])

    def test_blank_query_and_extra_args_never_launch_tools(self):
        for argv in [(), ('   ',), ('one', '--help')]:
            with self.subTest(argv=argv):
                result = self.search(*argv)
                self.assertEqual(result.returncode, 2)
                self.assertIn('Usage', result.stderr)
                self.assertEqual(result.stdout, '')

    def test_missing_runtime_reports_setup_options(self):
        (self.root / 'npx').unlink()
        result = self.search('Python releases')
        self.assertEqual(result.returncode, 127)
        self.assertIn('Wigolo MCP', result.stderr)
        self.assertEqual(result.stdout, '')

    def test_incompatible_node_stops_before_download(self):
        self.env['NODE_EXIT'] = '1'
        result = self.search('Python releases')
        self.assertEqual(result.returncode, 127)
        self.assertIn('Node.js 22+', result.stderr)
        self.assertEqual(result.stdout, '')
