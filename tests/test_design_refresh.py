"""Exercise the contributor CLI with the shipped pin and local Git commits."""
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path('scripts/design_reference_refresh.py')
LIBRARY = Path('skills/shared/design-references')


def snapshot(root):
    return {p.relative_to(root): (p.stat().st_mtime_ns, p.stat().st_size)
            for p in root.rglob('*')}


class RefreshTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.output = self.root / 'review'
        self.source = self.root / 'local upstream'
        self.library = ROOT / LIBRARY
        self.script = ROOT / SCRIPT

    def copy_kit(self):
        for path in (SCRIPT, Path('tests/test_design_catalog.py')):
            (self.root / path).parent.mkdir()
            shutil.copyfile(ROOT / path, self.root / path)
        self.script = self.root / SCRIPT
        self.library = shutil.copytree(self.library, self.root / LIBRARY)

    def cli(self, *args, error=None, env=None):
        result = subprocess.run([sys.executable, '-B', self.script, *args], cwd=self.root,
                                text=True, capture_output=True, timeout=15, env=env)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
            self.assertNotIn('Traceback', result.stderr)
        return result.stdout

    def test_check_is_read_only_without_git_and_detects_drift(self):
        self.copy_kit()
        before = snapshot(self.root)
        pin = json.loads((self.library / 'UPSTREAM.json').read_bytes())
        self.assertIn(pin['revision'], self.cli('--check', env={**os.environ, 'PATH': ''}))
        self.assertEqual(snapshot(self.root), before)
        (self.library / 'references/apple/DESIGN.md').write_text('drift')
        self.cli('--check', error='SHA-256 mismatch')

    def git(self, *args):
        return subprocess.run(['git', *args], cwd=self.source, check=True,
                              capture_output=True, text=True, timeout=10).stdout.strip()

    def checkout(self):
        self.source.mkdir()
        self.git('init', '-q')
        shutil.copyfile(self.library / 'LICENSE', self.source / 'LICENSE')
        self.document('apple', b'new apple text\n')

    def document(self, slug, content):
        path = self.source / 'design-md' / slug / 'DESIGN.md'
        path.parent.mkdir(parents=True)
        path.write_bytes(content)
        return path

    def commit(self):
        self.git('add', '.')
        self.git('-c', 'user.name=Fixture', '-c', 'user.email=f@example.invalid',
                 'commit', '-qm', 'fixture')
        return self.git('rev-parse', 'HEAD')

    def stage(self, revision, output=None, error=None):
        return self.cli('--source', self.source, '--revision', revision,
                        '--output', output or self.output, error=error)

    def test_deterministic_review_of_git_blobs_and_license_transitions(self):
        before = snapshot(self.library)
        self.checkout()
        notice = (self.library / 'LICENSE').read_bytes() + b'\n'
        (self.source / 'LICENSE').write_bytes(notice)
        same = (self.library / 'references/notion/DESIGN.md').read_bytes()
        self.document('notion', same)
        self.document('fresh.io', b'---\nlicense: "MIT"\n---\nnew\n')
        self.document('stripe', b'---\nlicense: MIT\n  License: getdesign.md License\n---\nprivate text')
        self.document('other', b'\xef\xbb\xbfLICENSE : proprietary\r\nprivate text')
        self.document('flow', b'---\n{name: Demo, license: proprietary}\n---\nprivate text')
        self.document('listed', b'- license: getdesign.md License\nprivate text')
        (self.source / '.gitignore').write_text('design-md/ignored/\n')
        self.document('ignored', b'not in the commit')
        revision = self.commit()
        second = self.root / 'second'
        output = self.stage(revision)
        self.assertEqual(output, self.stage(revision, second))
        report = json.loads(output)
        pin = json.loads((self.library / 'UPSTREAM.json').read_bytes())
        self.assertEqual(report['previous_revision'], pin['revision'])
        self.assertEqual(report['revision'], revision)
        self.assertEqual(report['notice'], 'changed')
        self.assertEqual(report['added'], ['fresh.io'])
        self.assertEqual(report['changed'], ['apple'])
        self.assertEqual(report['excluded'], ['flow', 'listed', 'other', 'stripe'])
        current = {p.name for p in (self.library / 'references').iterdir()}
        self.assertEqual(report['removed'], sorted(current - {'notion', 'apple'}))
        self.assertEqual(report['stale_evidence'], sorted(current - {'notion'}))
        self.assertIn('re-curate', report['review_required'])
        self.assertEqual(json.loads((self.output / 'review.json').read_bytes()), report)
        expected = {'LICENSE': notice, 'references/notion/DESIGN.md': same,
                    'references/apple/DESIGN.md': b'new apple text\n',
                    'references/fresh.io/DESIGN.md': b'---\nlicense: "MIT"\n---\nnew\n'}
        self.assertEqual(report['files'], {
            path.replace('references/', 'design-md/'): {'path': path, 'sha256': sha256(data).hexdigest()}
            for path, data in expected.items()})
        expected['review.json'] = output.encode()
        for directory in (self.output, second):
            self.assertEqual({p.relative_to(directory).as_posix(): p.read_bytes()
                              for p in directory.rglob('*') if p.is_file()}, expected)
        self.assertNotIn('private text', output)
        self.assertNotIn('proprietary', output)
        self.assertEqual(snapshot(self.library), before)
        self.assertEqual(self.git('status', '--porcelain'), '')

    def test_directory_names_are_also_valid_slugs(self):
        self.checkout()
        documents = {'design-md': b'---\n{license: MIT}\n---\noriginal', 'references': b'distinct'}
        for slug, data in documents.items():
            self.document(slug, data)
        report = json.loads(self.stage(self.commit()))
        for slug, data in documents.items():
            path = f'references/{slug}/DESIGN.md'
            self.assertEqual(report['files'][f'design-md/{slug}/DESIGN.md']['path'], path)
            self.assertEqual((self.output / path).read_bytes(), data)

    def test_requires_clean_matching_full_commit_and_mit_notice(self):
        self.checkout()
        revision = self.commit()
        for bad in ('HEAD', revision[:12], '0' * 40):
            self.stage(bad, error='revision')
        self.cli('--check', '--source', self.source, error='--check')
        (self.source / 'untracked').touch()
        self.stage(revision, error='dirty')
        (self.source / 'untracked').unlink()
        (self.source / 'LICENSE').write_text('modified')
        self.stage(revision, error='dirty')
        self.git('add', 'LICENSE')
        self.stage(revision, error='dirty')
        self.assertFalse(self.output.exists())
        revision = self.commit()
        self.stage(revision, error='MIT')
        (self.source / 'LICENSE').write_text('MIT License\n')
        self.stage(self.commit(), error='MIT')
        (self.source / 'LICENSE').unlink()
        self.stage(self.commit(), error='LICENSE')
        self.assertFalse(self.output.exists())

    def test_paths_cannot_overwrite_or_redirect_staging(self):
        self.copy_kit()
        self.checkout()
        revision = self.commit()
        self.output.mkdir()
        (self.output / 'keep').write_text('intact')
        alias = self.root / 'alias'
        alias.symlink_to(self.library, target_is_directory=True)
        before = snapshot(self.root)
        for path in (self.output, self.source / 'stage', self.library / 'stage', alias / 'stage'):
            self.stage(revision, output=path, error='output')
        self.assertEqual(snapshot(self.root), before)
        bad = self.document('bad slug', b'bad')
        self.stage(self.commit(), output=self.root / 'bad', error='unsafe')
        bad.unlink()
        bad.parent.rmdir()
        link = self.source / 'design-md/apple/DESIGN.md'
        link.unlink()
        link.symlink_to('../../LICENSE')
        self.stage(self.commit(), output=self.root / 'bad', error='unsafe')
        self.assertFalse((self.root / 'bad').exists())
