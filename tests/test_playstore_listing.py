"""Exercise the shipped draft checker without Console access."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / 'skills/playstore-listing'
CHECK = SKILL / 'scripts/check.py'
COPY = {'title': 'ورقة', 'short': 'تتبّع ري نباتاتك', 'full': 'راجع جدول الري الأسبوعي.'}


class ListingTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def save(self, locale, **fields):
        (self.root / f'{locale}.json').write_text(json.dumps(fields), encoding='utf-8')

    def check(self, *args, status=0):
        result = subprocess.run([sys.executable, '-B', str(CHECK), str(self.root), *args],
                                text=True, capture_output=True, cwd=self.root)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        return result.stdout

    def test_default_covers_every_market_and_preserves_regional_variants(self):
        targets = (SKILL / 'locales.txt').read_text().split()
        self.assertEqual(len(targets), len(set(targets)))
        self.assertGreaterEqual(len(targets), 86)
        self.assertTrue({'ar', 'iw-IL', 'es-419', 'es-US', 'pt-BR', 'pt-PT'} <= set(targets))
        self.save('ar', **COPY)
        report = self.check('--copy-only', status=1)
        for locale in set(targets) - {'ar'}:
            self.assertIn(f'{locale}: missing', report)
        self.assertIn('ar: ok', report)
        self.assertEqual(list(self.root.iterdir()), [self.root / 'ar.json'])

    def test_limits_include_full_width_text_and_empty_fields(self):
        self.save('ja-JP', title='水'*30, short='花'*80, full='草'*4000)
        self.check('--copy-only', '--locales', 'ja-JP')
        self.save('ja-JP', title='水'*31, short=' ', full='草'*4001)
        report = self.check('--copy-only', '--locales', 'ja-JP', status=1)
        for field in COPY:
            self.assertIn(field, report)

    def test_malformed_input_does_not_hide_other_gaps(self):
        (self.root / 'ar.json').write_text('{')
        self.save('en-US', **COPY, feature='../outside.jpg', phone=[])
        report = self.check('--locales', 'ar', 'en-US', status=1)
        for failure in ('ar:', 'feature', 'icon', 'phone'):
            self.assertIn(failure, report)

    def test_copy_only_rejects_a_trailing_line_break(self):
        self.save('ar', **dict(COPY, short=COPY['short'] + '\n'))
        report = self.check('--copy-only', '--locales', 'ar', status=1)
        self.assertIn('short', report)

    def test_bad_image_path_keeps_checking_the_batch(self):
        self.save('ar', **COPY, icon='broken\0name.png', phone=[])
        report = self.check('--locales', 'ar', 'en-US', status=1)
        self.assertIn('icon: invalid path', report)
        self.assertIn('en-US: missing draft', report)
        self.assertIn('0/2 passed', report)

    def test_shared_artwork_and_real_file_checks(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Image checks require Pillow')
        for name, size, mode in [('icon', (512, 512), 'RGBA'), ('banner', (1024, 500), 'RGB'),
                                 ('one', (1080, 1920), 'RGB'), ('two', (720, 1280), 'RGB')]:
            Image.new(mode, size).save(self.root / f'{name}.png')
        art = dict(icon='icon.png', feature='banner.png', phone=['one.png', 'two.png'])
        art['alt'] = {'icon.png': 'Leaf', 'banner.png': 'Week',
                      'one.png': 'Calendar', 'two.png': 'Log'}
        self.save('ar', **COPY, **art)
        self.save('en-US', **art)
        self.check('--locales', 'ar')
        self.check('--images-only', '--locales', 'ar', 'en-US')
        self.save('en-US', **dict(art, alt={}))
        report = self.check('--images-only', '--locales', 'en-US', status=1)
        self.assertIn('missing alt text', report)
        (self.root / 'two.png').write_bytes(b'not an image')
        Image.new('RGBA', (1024, 500)).save(self.root / 'banner.png')
        Image.new('RGBA', (16, 16)).save(self.root / 'icon.png')
        report = self.check('--locales', 'ar', status=1)
        for failure in ('feature', 'icon', 'phone'):
            self.assertIn(failure, report)
