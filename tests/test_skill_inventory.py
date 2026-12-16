"""Enforce complete offline evidence coverage for the portable catalog."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import skill_cases  # noqa: E402
import skill_inventory  # noqa: E402


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding='utf-8')


def run_inventory(root):
    out, err = io.StringIO(), io.StringIO()
    with (patch.object(skill_cases, 'ADAPTERS', root / 'adapters/skills'),
          patch.object(skill_cases, 'CASES', root / 'evals/cases'),
          patch.object(skill_inventory, 'ROOT', root),
          redirect_stdout(out), redirect_stderr(err)):
        status = skill_inventory.main([])
    return status, out.getvalue(), err.getvalue()


def seed_corpus(root):
    rows = json.loads((ROOT / 'evals/cases/wigolo.json').read_bytes())
    for family in ('delivery', 'engineering', 'guidance', 'visual', 'wigolo'):
        # Coverage uses folder names, not aliases or invocation metadata.
        write(root, f'adapters/skills/{family}/SKILL.md', '---\nname: alias\n---\n')
        write(root, f'skills/{family}/SKILL.md', '# Fixture\n')
        write(root, f'evals/cases/{family}.json', json.dumps([
            {**row, 'skill': family} for row in rows
        ]))
    return rows


class SkillInventoryTests(unittest.TestCase):
    def test_added_adapter_without_cases_fails_by_name(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            rows = seed_corpus(root)
            write(root, 'adapters/skills/new-adapter/SKILL.md', '# New adapter\n')
            status, _, err = run_inventory(root)
            self.assertEqual(status, 2, err)
            self.assertIn('missing case coverage: new-adapter/ambiguous', err)
            self.assertIn('new-adapter/wrong_route', err)

            write(root, 'evals/cases/new-family.json', json.dumps([
                {**row, 'skill': 'new-adapter'} for row in rows
            ]))
            status, out, err = run_inventory(root)
            self.assertEqual((status, err), (0, ''))
            self.assertIn('Complete case coverage: 6 public skills, 42 skill/kind pairs.', out)

    def test_current_corpus_exactly_covers_public_adapters(self):
        adapters = {path.parent.name for path in (ROOT / 'adapters/skills').glob('*/SKILL.md')
                    if path.is_file()}
        kinds = {'success', 'ambiguous', 'missing_input', 'wrong_route', 'partial',
                 'forbidden', 'recovery'}
        self.assertLessEqual({'state-machine', 'ladybird'}, adapters)
        self.assertEqual(skill_inventory.check_coverage(),
                         {(adapter, kind) for adapter in adapters for kind in kinds})

    def test_invalid_corpus_reports_named_failures(self):
        for problem, diagnostic in (
            ('missing file', 'missing case files: visual.json'),
            ('orphan', "wigolo/success): unknown adapter 'wigolo'"),
            ('missing kind', 'wigolo is missing kinds: success'),
            ('duplicate across files', 'wigolo/success): duplicate case; first seen at'),
        ):
            with self.subTest(problem=problem), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                rows = seed_corpus(root)
                success = next(row for row in rows if row['kind'] == 'success')
                if problem == 'missing file':
                    (root / 'evals/cases/visual.json').unlink()
                elif problem == 'orphan':
                    (root / 'adapters/skills/wigolo/SKILL.md').unlink()
                elif problem == 'missing kind':
                    write(root, 'evals/cases/wigolo.json', json.dumps([
                        row for row in rows if row != success
                    ]))
                else:
                    write(root, 'evals/cases/z-extra.json', json.dumps([success]))
                status, out, err = run_inventory(root)
                self.assertEqual((status, out), (2, ''), err)
                self.assertIn(diagnostic, err)

    def test_sizes_and_overlap_locations_are_advisory(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            seed_corpus(root)
            preface = ('---\ndescription: Fixture\n---\n\n# Same heading\n\n'
                       'Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the\n'
                       '[communication rules](../shared/COMMUNICATION.md) to user-facing text.\n\n'
                       '- [Shared contract](../shared/COMMON-CONTRACT.md)\n'
                       '- [Definition of Done](../shared/DEFINITION-OF-DONE.md)\n\n'
                       'Use the [shared contract](../shared/COMMON-CONTRACT.md).\n\n')
            distinctive = ('Keep the café receipt under the '
                           '[shared contract](../shared/COMMON-CONTRACT.md) before closing the search.')
            engineering = (preface + distinctive + '\n\n'
                           'Read [a](references/a.md) or [a again](references/a.md#receipt).\n')
            wigolo = preface + distinctive.replace(' before', '\n before') + '\n'
            write(root, 'skills/engineering/SKILL.md', engineering)
            write(root, 'skills/wigolo/SKILL.md', wigolo)
            write(root, 'skills/engineering/references/a.md', 'café\nlast')
            status, before, err = run_inventory(root)
            self.assertEqual((status, err), (0, ''))
            reference_size = '1 referenced file: 2 lines, 10 UTF-8 bytes'
            self.assertIn(f'skills/engineering/SKILL.md: 17 lines, '
                          f'{len(engineering.encode("utf-8"))} UTF-8 bytes; {reference_size}', before)
            lead = ('- skills/engineering/SKILL.md:15, skills/wigolo/SKILL.md:15\n'
                    f'  {distinctive}\n')
            self.assertEqual(before.split('\nLikely overlaps')[1].split('\n', 1)[1], lead)

            growth = '\nRésumé only.\n'
            write(root, 'skills/engineering/SKILL.md', engineering + growth)
            status, after, err = run_inventory(root)
            self.assertEqual((status, err), (0, ''))
            self.assertIn(f'skills/engineering/SKILL.md: 19 lines, '
                          f'{len((engineering + growth).encode("utf-8"))} UTF-8 bytes; {reference_size}', after)
            self.assertEqual(after.split('\nLikely overlaps')[1].split('\n', 1)[1], lead)
            self.assertEqual(run_inventory(root), (0, after, ''))
