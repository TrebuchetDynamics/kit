"""tx-install.sh installs tx from a checkout or from a downloaded Kit archive."""
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tx-install.sh'


class TxInstallTests(unittest.TestCase):
    def run_install(self, home, argv, **kwargs):
        env = {k: v for k, v in os.environ.items() if not k.startswith(('TX_', 'TMUX_'))}
        env.update({'HOME': str(home), 'TX_INSTALL_BASHRC_COMPLETION': '0',
                    'PATH': f'{home}/.local/bin:{os.environ["PATH"]}', 'SHELL': '/bin/bash',
                    'XDG_CONFIG_HOME': f'{home}/.config'})
        env.update(kwargs.pop('env', {}))
        return subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, **kwargs)

    def test_checkout_runs_the_local_tmux_installer(self):
        with tempfile.TemporaryDirectory() as home:
            result = self.run_install(home, ['sh', str(SCRIPT)])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn('downloading', result.stdout)
            self.assertEqual((Path(home) / '.local/bin/tx').read_bytes(), (ROOT / 'tmux/tx').read_bytes())
            self.assertTrue((Path(home) / '.tmux/copy.sh').is_file())
            self.assertTrue(result.stdout.startswith('Kit · tx installer\n'))
            self.assertIn('tmux session launcher', result.stdout)
            self.assertIn('Bash, Fish, Zsh', result.stdout)
            self.assertIn('9 installed', result.stdout)
            self.assertIn('tmux source-file', result.stdout)
            self.assertIn('tx init', result.stdout)
            self.assertIn('source ', result.stdout)

    def test_repeat_is_compact_and_respects_existing_style_and_legacy_config(self):
        with tempfile.TemporaryDirectory() as home:
            self.run_install(home, ['sh', str(SCRIPT)], check=True)
            style = Path(home, '.tmux/style.tmux')
            style.write_text('# my colors\n')
            legacy = Path(home, '.config/tx/sessions.conf')
            legacy.parent.mkdir(parents=True)
            legacy.touch()
            output = self.run_install(home, ['sh', str(SCRIPT)], check=True).stdout
            self.assertIn('Up to date', output)
            self.assertIn('8 unchanged', output)
            self.assertIn('local style kept', output)
            self.assertNotIn(home, output)
            self.assertNotIn('Next', output)
            self.assertLessEqual(len(output.splitlines()), 5)
            self.assertEqual(style.read_text(), '# my colors\n')

            details = self.run_install(home, [str(ROOT / 'tmux/tx'), 'install', '--verbose'],
                                       check=True).stdout
            self.assertIn(f'unchanged: {home}/.tmux.conf', details)
            self.assertIn(f'kept existing: {style}', details)
            self.assertIn('Up to date', details)

    def test_changed_profile_reports_backup_and_only_relevant_next_steps(self):
        with tempfile.TemporaryDirectory() as home:
            config = Path(home, 'my aliases')
            config.touch()
            env = {'TX_CONFIG': str(config), 'TX_INSTALL_COMPLETIONS': '0'}
            self.run_install(home, ['sh', str(SCRIPT)], env=env, check=True)
            profile = Path(home, '.tmux.conf')
            profile.write_text('# previous\n')
            output = self.run_install(home, ['sh', str(SCRIPT)], env=env, check=True).stdout
            self.assertIn('1 updated', output)
            self.assertIn('4 unchanged', output)
            self.assertIn(str(next(Path(home).glob('.tmux.conf.bak.*'))), output)
            self.assertIn('tmux source-file', output)
            self.assertNotIn('tx init', output)
            self.assertNotIn('source ', output)
            self.assertNotIn('Bash', output)

    def test_fish_and_custom_command_do_not_get_bash_instructions(self):
        with tempfile.TemporaryDirectory() as home:
            env = {'SHELL': '/bin/fish', 'TX_BIN_NAME': 'launch', 'TX_BIN_DIR': f'{home}/my bin'}
            output = self.run_install(home, ['sh', str(SCRIPT)], env=env, check=True).stdout
            self.assertIn(f"'{home}/my bin/launch' init", output)
            self.assertIn('PATH', output)
            self.assertNotIn('source ', output)

    def test_bash_hook_counts_as_a_change_only_when_added(self):
        with tempfile.TemporaryDirectory() as home:
            self.run_install(home, ['sh', str(SCRIPT)], check=True)
            bashrc = Path(home, '.bashrc')
            bashrc.touch()
            env = {'TX_INSTALL_BASHRC_COMPLETION': '1', 'TX_INSTALL_BACKUP': '0'}
            output = self.run_install(home, ['sh', str(SCRIPT)], env=env, check=True).stdout
            self.assertIn('1 updated', output)
            self.assertIn('source ', output)
            self.assertNotIn('tmux source-file', output)
            self.assertNotIn('Backup', output)
            again = self.run_install(home, ['sh', str(SCRIPT)], env=env, check=True).stdout
            self.assertIn('Up to date', again)
            self.assertNotIn('source ', again)
            self.assertEqual(bashrc.read_text().count('# tx completion'), 1)

    def test_help_and_unknown_options_do_not_write(self):
        with tempfile.TemporaryDirectory() as home:
            help_text = self.run_install(home, ['sh', str(SCRIPT), '--help'], check=True).stdout
            self.assertIn('--verbose', help_text)
            self.assertIn('--print-paths', help_text)
            for args in (['--unknown'], ['--verbose', '--print-paths']):
                result = self.run_install(home, ['sh', str(SCRIPT), *args])
                self.assertEqual(result.returncode, 2)
                self.assertNotIn('Up to date', result.stdout)
            self.assertEqual(list(Path(home).iterdir()), [])

    def test_piped_script_downloads_the_archive_and_passes_arguments(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as store:
            archive = Path(store) / 'kit.tar.gz'
            with tarfile.open(archive, 'w:gz') as bundle:
                bundle.add(ROOT / 'tmux', arcname='kit-main/tmux')
            env = {'KIT_ARCHIVE_URL': archive.as_uri()}
            paths = self.run_install(home, ['sh', '-s', '--', '--print-paths'], cwd=store,
                                     input=SCRIPT.read_text(), env=env)
            self.assertEqual(paths.returncode, 0, paths.stderr)
            self.assertIn(f'TX_BIN_DIR={home}/.local/bin', paths.stdout)
            self.assertTrue(all(line.startswith(('TX_', 'TMUX_')) for line in paths.stdout.splitlines()))
            self.assertFalse((Path(home) / '.local/bin/tx').exists())

            result = self.run_install(home, ['sh'], cwd=store, input=SCRIPT.read_text(), env=env)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('tx-install: downloading', result.stderr)
            self.assertIn('Kit · tx installer', result.stdout)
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
