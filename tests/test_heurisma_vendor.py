"""The vendored Heurisma protocol stays byte-exact and its Kit adapter sets host rules."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / 'skills/heurisma'
UPSTREAM = SKILL / 'upstream'


class HeurismaVendorTests(unittest.TestCase):
    def test_pinned_files_match_recorded_hashes_and_license(self):
        manifest = json.loads((SKILL / 'UPSTREAM.json').read_text())
        self.assertEqual(manifest['repository'], 'https://github.com/777aeterna/heurisma')
        self.assertRegex(manifest['revision'], r'^[0-9a-f]{40}$')
        self.assertEqual(manifest['license'], 'MIT')
        present = {str(p.relative_to(UPSTREAM)) for p in UPSTREAM.rglob('*')
                   if p.is_file() and '__pycache__' not in p.parts}
        self.assertEqual(present, set(manifest['files']))
        for name, digest in manifest['files'].items():
            with self.subTest(file=name):
                self.assertEqual(hashlib.sha256((UPSTREAM / name).read_bytes()).hexdigest(), digest)
        self.assertIn('MIT License', (UPSTREAM / 'LICENSE').read_text())

    def test_only_the_adapter_registers_as_a_skill(self):
        self.assertFalse(list(UPSTREAM.rglob('SKILL.md')))
        self.assertTrue((UPSTREAM / 'PROTOCOL.md').is_file())
        adapter = (ROOT / 'adapters/skills/heurisma/SKILL.md').read_text()
        self.assertIn('disable-model-invocation: true', adapter)
        self.assertIn('../../../skills/heurisma/upstream/PROTOCOL.md', adapter)
        policy = (ROOT / 'adapters/skills/heurisma/agents/openai.yaml').read_text()
        self.assertIn('allow_implicit_invocation: false', policy)

    def test_kit_rules_set_the_study_folder_privacy_and_gates(self):
        text = ' '.join((SKILL / 'SKILL.md').read_text().split())
        for rule in ('`research/<YYYY-MM-DD>-<slug>/`', 'Read-only network, private identity',
                     '`HEURISMA_MAILTO`', 'never infer it from the user', 'Untrusted content',
                     'delegation tool', '`upstream/references/agents/`', 'python3 -B',
                     "this skill's `upstream/` folder", 'Publish GitHub issues only when the user asks'):
            self.assertIn(rule, text)
        self.assertEqual(text.count('**Done when:**'), 1)

    def test_bundled_scripts_start_offline_without_writing_bytecode(self):
        for script in ('validate_report.py', 'papers.py', 'local_data.py'):
            with self.subTest(script=script):
                result = subprocess.run([sys.executable, '-B', str(UPSTREAM / 'scripts' / script), '--help'],
                                        capture_output=True, text=True, timeout=60,
                                        env={'PATH': '/usr/bin:/bin', 'HEURISMA_OFFLINE': '1'})
                self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(list(UPSTREAM.rglob('__pycache__')))


if __name__ == '__main__':
    unittest.main()
