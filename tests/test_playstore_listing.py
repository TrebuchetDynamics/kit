"""Exercise the shipped draft checker without Console access."""
from hashlib import sha256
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
        self.save('en-US', **dict(art, tablet=['bad.png']))
        report = self.check('--images-only', '--locales', 'en-US', status=1)
        self.assertIn('tablet', report)
        self.save('en-US', **dict(art, alt={}))
        report = self.check('--images-only', '--locales', 'en-US', status=1)
        self.assertIn('missing alt text', report)
        (self.root / 'two.png').write_bytes(b'not an image')
        Image.new('RGBA', (1024, 500)).save(self.root / 'banner.png')
        Image.new('RGBA', (16, 16)).save(self.root / 'icon.png')
        report = self.check('--locales', 'ar', status=1)
        for failure in ('feature', 'icon', 'phone'):
            self.assertIn(failure, report)

    def test_readback_requires_the_exact_locales_text_video_and_image_order(self):
        self.save('ar', **COPY)
        current = dict(language='ar', title=COPY['title'], shortDescription=COPY['short'],
                       fullDescription=COPY['full'], video='preserve')
        shots = [{'sha256': sha256(x).hexdigest()} for x in (b'first', b'second')]
        groups = dict(icon=[], featureGraphic=[], phoneScreenshots=shots,
                      sevenInchScreenshots=[], tenInchScreenshots=[])
        state = {'listings': [current], 'images': {'ar': groups}}
        before = self.root / 'before.json'
        after = self.root / 'after.json'
        before.write_text(json.dumps(state))
        args = ('--copy-only', '--locales', 'ar', '--before', str(before), '--readback', str(after))
        after.write_text(json.dumps(state))
        self.check(*args)
        current['shortDescription'] = 'wrong'
        current.pop('video')
        shots.reverse()
        after.write_text(json.dumps(state))
        result = self.check(*args, status=1)
        for field in ('shortDescription', 'video', 'phoneScreenshots'):
            self.assertIn(field, result)
        state['listings'].append(dict(current, language='fr-FR'))
        after.write_text(json.dumps(state))
        self.assertIn('fr-FR', self.check(*args, status=1))

    def test_compare_both_tablet_groups_and_preserve_unrelated_images(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest('Image checks require Pillow')
        tablets = [f'{i}.png' for i in range(4)]
        art = dict(icon='icon.png', feature='art.png', phone=['a.png', 'b.png'], tablet=tablets)
        paths = [art['icon'], art['feature'], *art['phone'], *tablets]
        art['alt'] = {path: path for path in paths}
        self.save('ar', **art)
        hashes = []
        for i, path in enumerate(paths):
            size = [(512, 512), (1024, 500)][i] if i < 2 else (1080, 1920)
            Image.new('RGBA' if i == 0 else 'RGB', size, (i, 1, 2)).save(self.root / path)
            hashes.append({'sha256': sha256((self.root / path).read_bytes()).hexdigest()})
        groups = dict(icon=[], featureGraphic=[], phoneScreenshots=[], sevenInchScreenshots=[],
                      tenInchScreenshots=[], tvScreenshots=hashes[2:4])
        record = dict(language='ar', title=COPY['title'], shortDescription=COPY['short'],
                      fullDescription=COPY['full'])
        state = dict(listings=[record], images={'ar': groups})
        before, after = self.root / 'before.json', self.root / 'after.json'
        before.write_text(json.dumps(state))
        args = ('--images-only', '--locales', 'ar', '--before', str(before), '--readback', str(after))
        groups.update(icon=hashes[:1], featureGraphic=hashes[1:2], phoneScreenshots=hashes[2:4],
                      sevenInchScreenshots=hashes[4:], tenInchScreenshots=hashes[4:])
        after.write_text(json.dumps(state))
        self.check(*args)
        groups['sevenInchScreenshots'].reverse()
        groups.pop('tvScreenshots')
        after.write_text(json.dumps(state))
        result = self.check(*args, status=1)
        self.assertIn('sevenInchScreenshots', result)
        self.assertIn('tvScreenshots', result)

    def test_scoped_update_compares_other_locales_to_before_without_extra_drafts(self):
        self.save('ar', **COPY)
        record = dict(language='ar', title=COPY['title'], shortDescription=COPY['short'],
                      fullDescription=COPY['full'])
        groups = dict(icon=[], featureGraphic=[], phoneScreenshots=[], sevenInchScreenshots=[],
                      tenInchScreenshots=[])
        state = dict(listings=[record, dict(record, language='en-US', title='Preserve')],
                     images={'ar': groups, 'en-US': groups.copy()})
        before, after = self.root / 'before.json', self.root / 'after.json'
        args = ('--copy-only', '--locales', 'ar', '--before', str(before), '--readback', str(after))
        before.write_text(json.dumps(state))
        after.write_text(json.dumps(state))
        self.check(*args)
        state['listings'][1]['title'] = 'Unexpected'
        after.write_text(json.dumps(state))
        self.assertIn('en-US', self.check(*args, status=1))
        state['images']['en-US'] = {'unused': []}
        before.write_text(json.dumps(state))
        after.write_text(json.dumps(state))
        self.assertIn('inventory', self.check(*args, status=1))
