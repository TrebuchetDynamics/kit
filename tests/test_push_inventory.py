"""Real-Git checks for the read-only /push inventory."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'skills/push/scripts'))
import push_inventory  # noqa: E402

OLD = '2020-01-01T00:00:00Z'


class PushInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name).resolve() / 'repo with spaces'
        self.repo.mkdir()
        self.git('init', '-q', '--initial-branch=main')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.commit('.gitignore', '.worktrees/\n')
        self.commit('shared.txt', 'base\n')

    def git(self, *args, cwd=None, date=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        if date:
            env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        return subprocess.run(['git', '-C', str(cwd or self.repo), *args], env=env, check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, name, text, cwd=None, date=None):
        ((cwd or self.repo) / name).write_text(text)
        self.git('add', '--', name, cwd=cwd)
        self.git('commit', '-qm', f'Change {name}', cwd=cwd, date=date)

    def branch(self, name, path, text, date=None):
        self.git('switch', '-qc', name, 'main')
        self.commit(path, text, date=date)
        self.git('switch', '-q', 'main')

    def worktree(self, name, branch=None):
        path = self.repo / '.worktrees' / name
        self.git('worktree', 'add', '-q', *(['-b', branch] if branch else ['--detach']), str(path))
        return path

    def inventory(self, **options):
        result = push_inventory.inventory(self.repo, 'main', **options)
        return (result, {Path(e['path']).name: e['action'] for e in result['worktrees']},
                {e['branch']: e['action'] for e in result['branches']})

    def test_branches_are_split_into_landed_merge_conflict_stale_and_orbi(self):
        self.branch('squashed', 'squashed.txt', 'landed another way\n')
        self.branch('picked', 'picked.txt', 'first\n')
        self.branch('ready', 'ready.txt', 'new\n')
        self.branch('clash', 'shared.txt', 'theirs\n')
        self.branch('ancient', 'ancient.txt', 'old\n', date=OLD)
        self.branch('orbi/owner-repo-issue-7', 'orbi.txt', 'delivery\n')
        self.git('branch', 'ancestor')
        self.commit('squashed.txt', 'landed another way\n')
        self.git('cherry-pick', 'picked')
        self.commit('picked.txt', 'edited again after it landed\n')
        self.commit('shared.txt', 'ours\n')
        result, _, branches = self.inventory()
        self.assertEqual(branches, {'ready': 'merge', 'clash': 'conflict', 'ancient': 'stale',
                                    'orbi/owner-repo-issue-7': 'orbi'})
        self.assertEqual(result['landed_branches'], 4)  # main, ancestor, squashed, picked
        clash, = [e for e in result['branches'] if e['branch'] == 'clash']
        self.assertEqual(clash['conflicts'], ['shared.txt'])

    def test_an_evil_merge_is_not_mistaken_for_landed_work(self):
        # `git cherry` ignores merge commits, so content added only there must still count.
        self.git('switch', '-qc', 'evil')
        self.git('switch', '-qc', 'side')
        self.commit('side.txt', 'side\n')
        self.git('switch', '-q', 'evil')
        self.git('merge', '-q', '--no-ff', '--no-commit', 'side')
        (self.repo / 'only-in-merge.txt').write_text('unique\n')
        self.git('add', 'only-in-merge.txt')
        self.git('commit', '-qm', 'Merge with extra work')
        self.git('switch', '-q', 'main')
        self.git('cherry-pick', 'side')
        self.assertEqual(self.inventory()[2], {'evil': 'merge'})

    def test_worktrees_with_live_or_recent_writers_are_not_offered_for_commit(self):
        idle, recent, live = (self.worktree(name, name) for name in ('idle', 'recent', 'live'))
        clean, loose = self.worktree('clean', 'clean'), self.worktree('loose')
        orbi = self.worktree('orbi-owner-repo-issue-9-abc')
        locked = self.worktree('locked', 'locked')
        self.git('worktree', 'lock', str(locked))
        gone = self.worktree('gone', 'gone')
        (gone / '.git').unlink()
        gone.rmdir() if not any(gone.iterdir()) else [p.unlink() for p in gone.iterdir()] and gone.rmdir()
        for path in (idle, recent, live, loose, orbi):
            (path / 'work.txt').write_text('unsaved\n')
            os.utime(path / 'work.txt', (1, 1))
        os.utime(recent / 'work.txt', (time.time(), time.time()))
        self.commit('done.txt', 'committed\n', cwd=live)
        writer = subprocess.Popen(['sleep', '60'], cwd=live)
        self.addCleanup(writer.wait)
        self.addCleanup(writer.kill)
        result, trees, branches = self.inventory()
        expected = {self.repo.name: 'clean', 'idle': 'commit', 'recent': 'busy', 'clean': 'clean',
                    'loose': 'detached', 'orbi-owner-repo-issue-9-abc': 'orbi', 'locked': 'locked',
                    'gone': 'missing', 'live': 'busy' if result['process_check'] else 'commit'}
        self.assertEqual(trees, expected)
        self.assertEqual(branches, {'live': expected['live']})

    def test_committing_a_worktree_turns_its_branch_into_a_merge(self):
        path = self.worktree('topic', 'topic')
        (path / 'one.txt').write_text('one\n')
        os.utime(path / 'one.txt', (1, 1))
        self.assertEqual(self.inventory()[1]['topic'], 'commit')
        self.commit('one.txt', 'one\n', cwd=path)
        _, trees, branches = self.inventory()
        self.assertEqual((trees['topic'], branches), ('clean', {'topic': 'merge'}))
        # A secret that /push refuses to commit must not hold back the branch's commits.
        (path / 'secrets.env').write_text('synthetic\n')
        os.utime(path / 'secrets.env', (1, 1))
        result, trees, branches = self.inventory()
        self.assertEqual((trees['topic'], branches), ('commit', {'topic': 'merge'}))
        self.assertTrue(result['branches'][0]['uncommitted'])
        self.assertIn(['secrets.env'], [e.get('paths') for e in result['worktrees']])

    def test_a_nested_worktree_is_not_an_uncommitted_change(self):
        (self.repo / '.gitignore').write_text('')
        self.git('commit', '-qam', 'Stop ignoring worktrees')
        self.worktree('inner', 'inner')
        self.assertEqual(self.inventory()[1][self.repo.name], 'clean')

    def test_inventory_changes_nothing(self):
        self.branch('ready', 'ready.txt', 'new\n')
        self.branch('clash', 'shared.txt', 'theirs\n')
        self.commit('shared.txt', 'ours\n')
        (self.repo / 'shared.txt').write_text('unsaved\n')

        def state():
            return {str(p.relative_to(self.repo)): (p.stat().st_mtime_ns, p.read_bytes())
                    for p in self.repo.rglob('*') if p.is_file()}
        before = state()
        done = subprocess.run([sys.executable, '-B', str(ROOT / 'skills/push/scripts/push_inventory.py'),
                               str(self.repo), '--base', 'main'], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('branch   conflict clash', done.stdout)
        self.assertEqual(state(), before)


if __name__ == '__main__':
    unittest.main()
