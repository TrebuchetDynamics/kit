"""Kit-owned /game-review contract and the measurement procedure it shares with /sakurai."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/game-review/SKILL.md'
MEASURE = ROOT / 'skills/shared/GAME-MEASUREMENT.md'


def section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


class GameReviewTests(unittest.TestCase):
    def test_skill_ships_kit_text_only(self):
        files = {p.relative_to(SKILL.parent).as_posix() for p in SKILL.parent.rglob('*') if p.is_file()}
        self.assertEqual(files, {'SKILL.md'})
        text = SKILL.read_text()
        self.assertIn('license: MIT', text)
        self.assertIsNone(re.search(r'[぀-ヿ一-鿿]', text))

    def test_lenses_feel_scores_and_findings_contract(self):
        text = SKILL.read_text()
        lenses = section(text, '## 2. Select the lenses', '## 3.')
        for lens in ('Core loop', 'Controls and feel', 'Feedback and impact', 'Challenge and fairness',
                     'First minutes', 'Progression and motivation', 'Readability', 'Audio'):
            self.assertIn(f'| {lens} |', lenses)
        scores = section(text, '## 3. Score the feel', '## 4.')
        self.assertEqual(len(re.findall(r'^\| (?!Dimension|---)[A-Z]', scores, re.M)), 7)
        for rule in ('not scored', 'not a measurement', 'Do not total'):
            self.assertIn(rule, scores)
        findings = section(text, '## 6. Write the findings', '## Boundaries')
        for term in ('**Observed**', '**Inferred**', '**Assumed**', '**P1**', '**P2**', '**P3**',
                     '**Smallest change**', '**how to check it**', 'three to six',
                     'Do not invent playtest results', "user's language"):
            self.assertIn(term, findings)
        done = text.split('**Done when:**', 1)[1]
        for term in ('lenses', 'feel scores', 'prioritized findings', 'measurement'):
            self.assertIn(term, done)

    def test_measurement_is_shared_and_states_limits(self):
        for skill in (SKILL, ROOT / 'skills/sakurai/SKILL.md'):
            step = section(skill.read_text(), '## 4. Measure the running game', '## 5.')
            self.assertIn('](../shared/GAME-MEASUREMENT.md)', step)
        text = MEASURE.read_text()
        for term in ('`/ladybird`', '`/responsive-screenshots`', 'requestAnimationFrame',
                     'not to the screen', "player's hardware", 'Capture-only',
                     'COMMON-CONTRACT.md#gui-actions-and-visual-evidence', 'Do not install', '**Observed**'):
            self.assertIn(term, text)
        for command in ('ladybird', 'responsive-screenshots', 'sakurai'):
            self.assertTrue((ROOT / 'skills' / command / 'SKILL.md').is_file())

    def test_sakurai_is_an_optional_source_not_a_dependency(self):
        text = SKILL.read_text()
        source = section(text, '## 5. Add a guidance source (optional)', '## 6.')
        self.assertIn('`/sakurai`', source)
        self.assertIn('Not Sakurai', text.split('## Boundaries', 1)[1])

    def test_ask_kit_routes_game_symptoms_here(self):
        ask = (ROOT / 'skills/ask-kit/SKILL.md').read_text()
        row = next(line for line in ask.splitlines() if 'floaty' in line)
        self.assertTrue(row.rstrip().endswith('`/game-review` |'))

    def test_adapter_is_explicit_only(self):
        adapter = (ROOT / 'adapters/skills/game-review/SKILL.md').read_text()
        self.assertIn('disable-model-invocation: true', adapter)
        self.assertIn('](../../../skills/game-review/SKILL.md)', adapter)
        self.assertIn('allow_implicit_invocation: false',
                      (ROOT / 'adapters/skills/game-review/agents/openai.yaml').read_text())
        description = re.search(r'^description: "(.*)"$', SKILL.read_text(), re.M)[1]
        self.assertLess(len(description), 60)
        self.assertIn(f"'game-review': ['game-review', \"{description.rstrip('.')}\"]",
                      (ROOT / 'adapters/pi.mjs').read_text())


if __name__ == '__main__':
    unittest.main()
