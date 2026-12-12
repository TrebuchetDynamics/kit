"""Pointer-only licensing boundary and real offline skills installation, not model proof."""
import json
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'skills/sakurai'
REPOSITORY = 'https://github.com/kociden/sakurai-skill'
LINK_REVISION = '913dc46b9dedc5e0b12e3834d25d684cf8213f87'
UPSTREAM_CATEGORIES = {f'{name}.md' for name in (
    'concepts', 'effects', 'gameplay', 'graphics', 'mindset', 'misc', 'motion',
    'planning', 'pr', 'sound', 'specs', 'team', 'tech', 'ui')}


class SakuraiTests(unittest.TestCase):
    def test_no_grant_ships_only_a_pointer_and_source_note(self):
        self.assertTrue((PACK / 'SKILL.md').is_file())
        self.assertEqual({p.relative_to(PACK).as_posix() for p in PACK.rglob('*') if p.is_file()},
                         {'SKILL.md', 'UPSTREAM.json'})
        pin = json.loads((PACK / 'UPSTREAM.json').read_text())
        self.assertEqual(pin['repository'], REPOSITORY)
        self.assertEqual(pin['distribution'], 'pointer-only')
        self.assertIsNone(pin['revision'])  # No silently substituted vendoring pin.
        self.assertEqual(pin['requested_revision'], 'c138943cd6c35276d02e9bcbcf9e4332e58aa2ef')
        self.assertEqual(pin['files'], {})
        self.assertIsNone(pin['license_evidence']['grant_url'])
        self.assertEqual(pin['license_evidence']['status'], 'no-redistribution-grant')
        skill = (PACK / 'SKILL.md').read_text()
        for target in (REPOSITORY, f'{REPOSITORY}/blob/{LINK_REVISION}/skills/sakurai/SKILL.md',
                       f'{REPOSITORY}/tree/{LINK_REVISION}/skills/sakurai/references',
                       '../shared/PONYTAIL.md', '../shared/COMMUNICATION.md', 'UPSTREAM.json'):
            self.assertIn('](' + target + ')', skill)
        for text in (skill, json.dumps(pin, ensure_ascii=False)):
            for caveat in ('AI summaries', 'automatic YouTube captions', 'transcription errors',
                           'not human-verified', 'Masahiro Sakurai', 'Sora Ltd.',
                           'https://www.youtube.com/@sora_sakurai_jp'):
                self.assertIn(caveat, text)
        standard = (ROOT / 'docs/skill-standard.md').read_text()
        self.assertIn('sakurai', standard)
        self.assertIn('pointer-only', standard)

    def test_symptom_map_routes_to_every_upstream_category(self):
        skill = (PACK / 'SKILL.md').read_text()
        map_rows = skill.split('## 2. Select the categories', 1)[1].split('## 3.', 1)[0]
        routed = set(re.findall(r'`([a-z]+\.md)`', map_rows))
        self.assertEqual(routed, UPSTREAM_CATEGORIES)
        self.assertIn('not upstream content', map_rows)

    def test_review_contract_labels_evidence_and_prioritizes(self):
        skill = (PACK / 'SKILL.md').read_text()
        for term in ('**Observed**', '**Inferred**', '**Assumed**', '**P1**', '**P2**', '**P3**',
                     '**Smallest change**', '**how to check it**',
                     'Never attribute your own\nconclusion to Sakurai', "user's language",
                     'Mark any translation as your translation'):
            self.assertIn(term, skill)
        self.assertIn('prioritized findings', skill.split('**Done when:**', 1)[1])

    def test_wrapper_carries_no_japanese_beyond_the_series_title(self):
        # Pointer-only: Kit-owned English text, the series title is the only Japanese.
        skill = (PACK / 'SKILL.md').read_text().replace('桜井政博のゲーム作るには', '')
        self.assertIsNone(re.search(r'[぀-ヿ一-鿿]', skill))

    def test_ask_kit_routes_game_feel_symptoms_to_sakurai(self):
        ask = (ROOT / 'skills/ask-kit/SKILL.md').read_text()
        row = next(line for line in ask.splitlines() if 'floaty' in line)
        self.assertTrue(row.rstrip().endswith('`/sakurai` |'))

    def test_runnable_web_build_is_measured_with_stated_limits(self):
        skill = (PACK / 'SKILL.md').read_text()
        step = skill.split('## 4. Measure the running game', 1)[1].split('## 5.', 1)[0]
        for term in ('`/ladybird`', '`/responsive-screenshots`', 'requestAnimationFrame',
                     'not to the screen', "player's hardware", 'Capture-only',
                     'COMMON-CONTRACT.md#gui-actions-and-visual-evidence', 'Do not install'):
            self.assertIn(term, step)
        for command in ('ladybird', 'responsive-screenshots'):
            self.assertTrue((ROOT / 'skills' / command / 'SKILL.md').is_file())
        self.assertIn('measurement', skill.split('**Done when:**', 1)[1])

    def test_links_are_pinned_to_the_checked_commit(self):
        # A link pin is not vendoring: `revision` stays null and no bytes ship.
        pin = json.loads((PACK / 'UPSTREAM.json').read_text())
        self.assertEqual(pin['link_revision'], LINK_REVISION)
        self.assertEqual(pin['revision_evidence']['observed_main_revision'], LINK_REVISION)
        self.assertRegex(pin['checked_at'], r'^\d{4}-\d{2}-\d{2}$')
        skill = (PACK / 'SKILL.md').read_text()
        self.assertNotIn('/blob/main/', skill)
        self.assertNotIn('/tree/main/', skill)
        self.assertIn(LINK_REVISION[:7], skill)
        self.assertIn('upstream changed', skill)
        standard = (ROOT / 'docs/skill-standard.md').read_text()
        self.assertNotIn('Links follow upstream `main`', standard)

if __name__ == '__main__':
    unittest.main()
