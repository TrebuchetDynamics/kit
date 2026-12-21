"""Every bundled skill is available offline, including Impeccable's support tree."""
import hashlib
import json
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CompleteBundleTests(unittest.TestCase):
    def test_impeccable_snapshot_has_license_and_exact_hashes(self):
        pack = ROOT / 'skills/impeccable'
        manifest = json.loads((pack / 'UPSTREAM.json').read_text())
        self.assertEqual(manifest['revision'], '414603bf14c7a344edb466bb1f85690c77ce8b7d')
        self.assertIn('Apache License', (pack / 'LICENSE').read_text())
        self.assertTrue((pack / 'NOTICE.md').is_file())
        notices = json.loads((pack / 'THIRD-PARTY.json').read_text())
        self.assertEqual(set(notices), {'modern-screenshot', 'platform-design-skills'})
        for notice in notices.values():
            self.assertEqual(hashlib.sha256((pack / notice['license_file']).read_bytes()).hexdigest(), notice['license_sha256'])
        third = notices['modern-screenshot']
        license_bytes = (pack / third['license_file']).read_bytes()
        self.assertEqual(hashlib.sha256(license_bytes).hexdigest(), third['license_sha256'])
        self.assertIn(b'2021-present wxm', license_bytes)
        for name, digest in manifest['sha256'].items():
            self.assertEqual(hashlib.sha256((pack / name).read_bytes()).hexdigest(), digest, name)
        self.assertIn('scripts/impeccable', manifest['sha256'])
        self.assertIn('reference/routing.md', manifest['sha256'])

    def test_impeccable_default_uses_shared_finding_handoff_not_vendor_menu(self):
        skill = (ROOT / 'skills/impeccable/SKILL.md').read_text()
        portable = (ROOT / 'adapters/skills/impeccable/SKILL.md').read_text()
        self.assertIn('../shared/UI-FINDINGS.md', skill)
        for rule in ('take precedence', 'Scheduled, cron or unattended',
                     'Do not show the upstream\n  no-argument command menu',
                     'UI-FINDINGS.md#issue-detail-contract'):
            self.assertIn(rule, skill)
        self.assertIn('../../../skills/impeccable/SKILL.md', portable)
        self.assertIn('canonical modes take precedence', portable)

    def test_design_request_publishes_instead_of_editing(self):
        # Regression for a `/impeccable redesign <surface>` request that edited a
        # worktree and published no issue. Instruction coverage, not a model run.
        skill = (ROOT / 'skills/impeccable/SKILL.md').read_text()
        guidance = ' '.join(skill.split())
        for rule in ('`apply` is the one wording that authorizes a UI edit',
                     'The UI stays unchanged',
                     '| `/impeccable redesign the controls overlay` | Detailed issues for that scope; no UI change. |',
                     '| `/impeccable apply redesign the controls overlay` | Local edit under the existing gates. |',
                     'A design request alone does not authorize a UI edit',
                     'Not local repair unless the request carries `apply`'):
            self.assertIn(rule, guidance)
        self.assertNotIn('Requested work', skill)
        portable = ' '.join((ROOT / 'adapters/skills/impeccable/SKILL.md').read_text().split())
        self.assertIn('the `apply` directive authorizes the edit', portable)

    def test_issue_detail_contract_is_required_per_issue(self):
        path = ROOT / 'skills/shared/UI-FINDINGS.md'
        guidance = ' '.join(path.read_text().split())
        for field in ('| Subject |', '| Current evidence |', '| User cost |',
                      '| Chosen change |', '| Preserve |', '| Acceptance |',
                      '| Bounds and sources |'):
            self.assertIn(field, guidance)
        for rule in ('## Issue detail contract', 'reproduce the current state and verify the change from the body alone',
                     'The detail gate refuses an issue',
                     'names a check without a command or expected result',
                     'Cut a field that cannot change the worker\'s action'):
            self.assertIn(rule, guidance)

    def test_shared_keyboard_finding_contract_reuses_issue_across_skills(self):
        # Instruction coverage, not a simulation or proof of model publication.
        path = ROOT / 'skills/shared/UI-FINDINGS.md'
        self.assertTrue(path.is_file(), 'the shared evidence contract must ship')
        guidance = ' '.join(path.read_text().split())
        for rule in ('route, state, viewport and source', 'observed', 'inferred',
                     'repeatable check', 'sanitized', 'freshness',
                     'open and closed issues', 'linked PRs', 'same fix and acceptance check',
                     'regardless of which skill found it', 'report its verified link',
                     '/checkout', 'Tab', 'Enter', 'validation error',
                     'single-invocation-specialist-handoff', 'ai-planning',
                     'blockedBy', 'ai-ready', 'last', 'stop after publication',
                     'unaccepted visual preferences', 'do not publish',
                     'missing input and resume condition', 'continue independent eligible outcomes',
                     'inspection is not permission to attach', 'private capture',
                     'read-only', 'dry-run', 'no-write', 'no-dispatch', 'ownership',
                     'no writes', 'inline', 'without selection, confirmation or a second command',
                     'UNSAVED', 'UNKNOWN', 'stable key'):
            self.assertIn(rule, guidance)

    def test_shared_findings_state_review_order_and_direction_brief(self):
        text = (ROOT / 'skills/shared/UI-FINDINGS.md').read_text()
        guidance = ' '.join(text.split())
        self.assertIn('spacing → color → icons → copy → type → layout → details → visuals → motion',
                      guidance)
        for rule in ('Skip passes that add nothing', 'user-visible outcome',
                     'product and audience', 'character', 'place or material',
                     'content to emphasize', 'signature detail',
                     'Damir Sokolovsky (@heydamir)', '/tree/620163eedb3529d9cd23a3994ed8d287d06f760d',
                     '[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)'):
            self.assertIn(rule, guidance)
        for link in re.findall(r'\]\(([^)#\s]+)(?:#[^)]*)?\)', text):
            if '://' not in link:
                self.assertTrue((ROOT / "skills/shared" / link).is_file(), link)

if __name__ == '__main__':
    unittest.main()
