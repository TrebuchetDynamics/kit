"""Kit-owned /game-review contract and the measurement procedure it shares with /sakurai."""
from collections import Counter
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/game-review/SKILL.md'
ADAPTER = ROOT / 'adapters/skills/game-review/SKILL.md'
MEASURE = ROOT / 'skills/shared/GAME-MEASUREMENT.md'
POLISH = SKILL.parent / 'references/production-quality.md'
TECHNIQUES = POLISH.with_name('techniques.md')


def section(text, start, end):
    return text.split(start, 1)[1].split(end, 1)[0]


class GameReviewTests(unittest.TestCase):
    def test_skill_ships_kit_text_only(self):
        files = {p.relative_to(SKILL.parent).as_posix() for p in SKILL.parent.rglob('*') if p.is_file()}
        self.assertEqual(files, {'SKILL.md', 'references/production-quality.md', 'references/techniques.md'})
        self.assertIn('license: MIT', SKILL.read_text())
        for source in (SKILL, POLISH, TECHNIQUES):
            self.assertIsNone(re.search(r'[぀-ヿ一-鿿]', source.read_text()))

    def test_quality_request_preserves_lens_limits_and_issue_gate(self):
        text = ' '.join(SKILL.read_text().split())
        lenses = section(text, '## 2.', '## 3.')
        for rule in ('AAA', '](references/production-quality.md)', 'at most two supporting',
                     'up to four', 'always include the core loop', '| Performance |'):
            self.assertIn(rule, lenses)
        publish = section(text, '## 7.', '## Boundaries')
        self.assertIn('missing technique', publish)
        self.assertIn('player impact', publish)

    def test_production_checks_pair_player_symptoms_with_comparisons(self):
        guide = POLISH.read_text()
        rows = [line.split('|')[1:-1] for line in guide.splitlines() if line.startswith('| ')][2:]
        areas = {'Lighting', 'Shadows and occlusion', 'Reflections', 'Ray and path tracing',
                 'Materials and surfaces', 'Geometry and detail', 'Atmosphere and sky',
                 'Water', 'Foliage and nature', 'Post-processing and camera',
                 'Anti-aliasing and upscaling', 'Animation and characters', 'VFX and physics',
                 'Game feel', 'Audio', 'World building', 'Performance'}
        self.assertEqual({row[0].strip() for row in rows}, areas)
        self.assertEqual(set(re.findall(r'^## (.+)$', TECHNIQUES.read_text(), re.M)), areas)
        for row in rows:
            self.assertEqual(len(row), 3, row)
            self.assertTrue(all(cell.strip() for cell in row), row)
        for term in ('terminal', '2d', '3d', 'same scene', '1000 /', 'not applicable',
                     'unverified', 'frame time', 'reduced motion'):
            self.assertIn(term, ' '.join(guide.lower().split()))

    def test_full_checklist_includes_less_visible_rendering_options(self):
        # Fast pans hide pixel-art pickups. Native output and no upscaler
        # leave the active AA method and the cause of the loss unknown.
        guide = ' '.join(POLISH.read_text().split())
        self.assertIn('](techniques.md)', guide)
        self.assertIn('each requested technique', guide)
        # A request for coyote time alone cannot expand to all Game feel items.
        self.assertIn('only those techniques', guide)
        self.assertIn('within the requested scope', ' '.join(SKILL.read_text().split()))
        index = TECHNIQUES.read_text()
        for area, terms in {
            'Anti-aliasing and upscaling': (
                'TAA', 'TSR', 'DLSS', 'FSR', 'XeSS', 'MSAA', 'FXAA', 'SMAA',
                'temporal reprojection', 'jitter', 'motion vectors', 'dynamic resolution',
                'frame generation'),
            'Performance': (
                'frame budget', 'GPU profiling', 'draw call batching', 'async compute',
                'shader caching', 'PSO precaching', 'variable rate shading', 'overdraw reduction',
                'memory streaming', 'bindless rendering', 'render graph'),
        }.items():
            body = section(index, f'## {area}\n', '\n## ')
            for term in terms:
                self.assertRegex(body, rf'(?i)\b{term}\b')

    def test_full_review_groups_account_for_each_technique_once(self):
        # Reviewers can split the 17 areas. Only cloud shadows crosses areas.
        intro, *sections = TECHNIQUES.read_text().split('\n## ')
        areas = {}
        for section_text in sections:
            name, body = section_text.split('\n', 1)
            areas[name] = [
                item.strip().casefold()
                for group in re.findall(r'^- \*\*.+?\?\*\* (.+)\.$', body, re.M)
                for item in group.split(',')
            ]
            self.assertTrue(areas[name] and all(areas[name]), name)
        counts = Counter(item for items in areas.values() for item in items)
        self.assertEqual({k: n for k, n in counts.items() if n > 1}, {'cloud shadows': 2})
        self.assertEqual(len(counts), 344)
        self.assertIn(f'{len(counts)} distinct entries', intro)
        assigned = []
        groups = re.findall(r'^\| [^|]+ \| ([^|]+) \| (\d+) \|$', intro, re.M)
        for names, total in groups:
            group = names.split(', ')
            assigned.extend(group)
            self.assertEqual(len({item for name in group for item in areas[name]}), int(total))
        self.assertCountEqual(assigned, list(areas))
        self.assertEqual(sum(int(total) for _, total in groups), len(counts))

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
        for limit in ("player's actual input", 'beat prompt', 'Silent footage'):
            self.assertIn(limit, scores)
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

    def test_default_review_publishes_through_the_shared_orbi_handoff(self):
        for path in (SKILL, ADAPTER):
            with self.subTest(path=path):
                match = re.search(r'\]\(([^)]+)#single-invocation-specialist-handoff\)', path.read_text())
                self.assertIsNotNone(match)
                self.assertEqual((path.parent / match[1]).resolve(), ROOT / 'skills/shared/PLAN-HANDOFF.md')
        text = ' '.join(SKILL.read_text().split())
        self.assertIn('same invocation', text)
        self.assertNotIn('/plan-for-me', text)
        publish = section(text, '## 7.', '## Boundaries')
        for term in ('game repository', 'reuse', 'playtest', 'acceptance', 'scripts/github_issues.py',
                     '--apply', 'blockedBy', 'ai-ready', 'verified issue links'):
            self.assertIn(term, publish)

    def test_review_respects_evidence_and_publication_limits(self):
        text = ' '.join(SKILL.read_text().split())
        for term in ('report only', 'read-only', 'no-write', 'dry-run', 'write nothing',
                     'no-dispatch', 'ai-planning', 'UNSAVED', 'partial receipt',
                     'no new issues', 'activate Orbi'):
            self.assertIn(term, text)
        self.assertIn('Assumed', section(text, '## 7.', '## Boundaries'))

    def test_adapter_is_explicit_only(self):
        adapter = ADAPTER.read_text()
        self.assertIn('disable-model-invocation: true', adapter)
        self.assertIn('](../../../skills/game-review/SKILL.md)', adapter)
        self.assertIn('allow_implicit_invocation: false',
                      (ROOT / 'adapters/skills/game-review/agents/openai.yaml').read_text())
        description = re.search(r'^description: "(.*)"$', SKILL.read_text(), re.M)[1]
        self.assertIn('publish GitHub issues', description)
        self.assertIn(f'description: "{description}"', adapter)
        self.assertLess(len(description), 60)
        self.assertIn(f"'game-review': ['game-review', \"{description.rstrip('.')}\"]",
                      (ROOT / 'adapters/pi.mjs').read_text())


if __name__ == '__main__':
    unittest.main()
