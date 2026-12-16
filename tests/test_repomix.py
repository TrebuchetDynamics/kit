"""Offline mode and evidence contracts for the portable Repomix workflow."""
from pathlib import Path
import re
import shlex
import unittest

ROOT = Path(__file__).resolve().parents[1]


def skill(name):
    return (ROOT / 'skills' / name / 'SKILL.md').read_text()


class RepomixTests(unittest.TestCase):
    def test_router_preserves_analysis_modes(self):
        for mode in ('map', 'scope <path>', 'impact <symbol>', 'report', ''):
            command = '`/repomix' + (' ' + mode if mode else '') + '`'
            with self.subTest(command=command):
                self.assertIn(command, skill('repomix'))
                self.assertIn('](../repomix/SKILL.md) | ' + command, skill('ask-kit'))

    def test_only_default_review_can_publish(self):
        text = ' '.join(skill('repomix').split())
        for rule in ('Only the default review may publish', 'unknown mode', 'stop before publication',
                     'no-write', 'single-invocation-specialist-handoff', 'Never attach',
                     'security scanning enabled', 'configured queue label last', 'references/upstream.md'):
            self.assertIn(rule, text)

    def test_map_scope_and_impact_have_distinct_evidence(self):
        text = skill('repomix')
        for rule in ('--compress', 'entry points', 'full source', '--include "$pattern"',
                     'symlink', 'never widen', 'git grep', 're-exports', 'dynamic',
                     'known caller', 'No matches'):
            with self.subTest(rule=rule):
                self.assertIn(rule, text)

    def test_local_pack_commands_preserve_selection_and_xml(self):
        commands = re.findall(r'`(repomix --[^`]+)`', skill('repomix'))
        self.assertEqual(len(commands), 3)
        for command in commands:
            args = shlex.split(command)
            with self.subTest(command=command):
                self.assertIn('--parsable-style', args)
                self.assertNotIn('--no-security-check', args)
                self.assertEqual(args[args.index('--style') + 1], 'xml')
                output = args[args.index('--output') + 1]
                self.assertEqual('--compress' in args, output == '$pack_dir/map.xml')
                self.assertEqual('--include' in args, output == '$pack_dir/scope.xml')
                if '--include' in args:
                    self.assertEqual(args[args.index('--include') + 1], '$pattern')

    def test_no_write_and_upstream_reviews_skip_local_pack_procedure(self):
        text = ' '.join(skill('repomix').split())
        for phrase in ('skip step 2', 'list the source paths', 'in place of steps 2–5',
                       'global and project', 'output.patterns'):
            self.assertIn(phrase, text)

    def test_relationship_reviews_use_the_shared_evidence_rules(self):
        for name in ('unused-code', 'bug-harvest', 'improve-codebase-architecture',
                     'split-folder', 'test-optimizer', 'docs-sync'):
            with self.subTest(skill=name):
                self.assertIn('../shared/COMMON-CONTRACT.md#repository-analysis', skill(name))
        owner = (ROOT / 'skills/shared/COMMON-CONTRACT.md').read_text()
        self.assertIn('## Repository analysis', owner)
        self.assertIn('Routine link, wording and task-metadata repairs use direct source evidence',
                      skill('docs-sync'))
        self.assertFalse((ROOT / 'adapters/skills/graphify/SKILL.md').exists())
