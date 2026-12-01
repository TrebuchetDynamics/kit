"""tx-install.sh installs tx from a checkout or from a downloaded Kit archive."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tx-install.sh'


class TxInstallTests(unittest.TestCase):
    def run_install(self, home, argv, **kwargs):
        env = {**os.environ, 'HOME': str(home), 'TX_INSTALL_BASHRC_COMPLETION': '0'}
        env.update(kwargs.pop('env', {}))
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, **kwargs)

    def test_checkout_runs_the_local_tmux_installer(self):
        with tempfile.TemporaryDirectory() as home:
            result = self.run_install(home, ['sh', str(SCRIPT)])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('downloading', result.stdout)
            self.assertEqual((Path(home) / '.local/bin/tx').read_bytes(), (ROOT / 'tmux/tx').read_bytes())
            self.assertTrue((Path(home) / '.tmux/copy.sh').is_file())

    def test_piped_script_downloads_the_archive_and_passes_arguments(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as store:
            archive = Path(store) / 'kit.tar.gz'
            subprocess.run(f'git -C {ROOT} archive --prefix=kit-main/ HEAD tmux | gzip > {archive}',
                           shell=True, check=True)
            env = {'KIT_ARCHIVE_URL': archive.as_uri()}
            paths = self.run_install(home, ['sh', '-s', '--', '--print-paths'], cwd=store,
                                     input=SCRIPT.read_text(), env=env)
            self.assertEqual(paths.returncode, 0, paths.stderr)
            self.assertIn(f'TX_BIN_DIR={home}/.local/bin', paths.stdout)
            self.assertFalse((Path(home) / '.local/bin/tx').exists())

            result = self.run_install(home, ['sh'], cwd=store, input=SCRIPT.read_text(), env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('tx-install: downloading', result.stdout)
            self.assertEqual((Path(home) / '.local/bin/tx').read_bytes(), (ROOT / 'tmux/tx').read_bytes())

    def test_archive_without_tmux_fails_clearly(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as store:
            archive = Path(store) / 'kit.tar.gz'
            subprocess.run(f'git -C {ROOT} archive --prefix=kit-main/ HEAD LICENSE | gzip > {archive}',
                           shell=True, check=True)
            result = self.run_install(home, ['sh'], cwd=store, input=SCRIPT.read_text(),
                                      env={'KIT_ARCHIVE_URL': archive.as_uri()})
            self.assertEqual(result.returncode, 1)
            self.assertIn('has no tmux/install.sh', result.stderr)


if __name__ == '__main__':
    unittest.main()
