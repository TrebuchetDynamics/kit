---
name: impeccable
description: "Publish detailed UI issues; apply edits on request."
version: 4.8.0
license: Apache 2.0
---

# Impeccable

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Choose the [mode](#modes) before opening an upstream
playbook. A design request alone does not authorize a UI edit.

Read the [upstream Impeccable protocol](PROTOCOL.md) for the selected playbook. The local modes
take precedence over its menu and edit defaults.

- **Paths:** read `.hermes/skills/impeccable/` and `reference/` in PROTOCOL.md as this
  folder. Never look under or create `.hermes/`.
- **Engine:** on first use, `scripts/impeccable` downloads a version-pinned engine into
  `~/.impeccable` (`IMPECCABLE_HOME`) and checks its SHA-256. An engine already in
  `~/.impeccable/bin` or on `PATH` runs without that checksum. Say so before the first run. In restricted
  work, or when the download fails, follow PROTOCOL.md's path for an unavailable launcher.

## Modes

- **Default findings.** Every invocation that names a screen, flow, defect or design goal uses
  the shared [UI findings handoff](../shared/UI-FINDINGS.md): analyze that scope, publish
  detailed issues, then stop. The UI stays unchanged. Do not show the upstream
  no-argument command menu. Skip the critique playbook's "Persist the Snapshot", "Ask the User"
  and "Recommended Actions" steps and its trend line.
- **Apply.** `apply` is the one wording that authorizes a UI edit, placed before the scope.
  Follow the playbook and the existing ownership, review and delivery gates, and publish no
  findings. Setup, hooks, doctor and pin tooling keep their explicit command behavior.
- **Restricted work.** Report-only/read-only/dry-run/no-write means inline findings with no writes:
  no `.impeccable/` snapshot and no engine download. Scheduled, cron or unattended runs audit
  only, unless their accepted scope authorizes the writes. No-dispatch and live-owner limits still apply.

| Request | Route |
| --- | --- |
| `/impeccable redesign the controls overlay` | Detailed issues for that scope; no UI change. |
| `/impeccable apply redesign the controls overlay` | Local edit under the existing gates. |
| `/impeccable polish this screen read-only` | Inline findings, no writes. |

## Default route

`/impeccable` is Kit's default skill for UI work that names no design skill. If the user names
another design skill, use that one; do not load two design skills for the same task.
Without `apply`, publish detailed issues.

For product screen reviews and edits, apply the [UI detail checks](../shared/UI-DETAILS.md)
to the relevant copy, hierarchy, interactions and loading states.

## Reference inspiration and DESIGN.md

For explicit inspiration, discovery or a `DESIGN.md` request, follow
[selection and synthesis](../shared/design-references/GUIDE.md#synthesis). Give
one project-specific direction covering type, color, density, hierarchy, responsive components, accessibility and anti-patterns.
Example: for Linear-inspired settings with
locked colors and type, change only compatible layout details.

These rules override upstream redesign, init and [document](reference/document.md) writes:

- Save only with `apply` and an explicit request to create or update `DESIGN.md`. Read the file
  first and show the proposed delta first. Get explicit replacement approval for each conflict.
  Preserve unrelated sections and locked tokens.
- `PRODUCT.md` and `.impeccable/design.json` each need separate explicit permission. Check all
  permissions before the first write. If a required companion lacks permission, return the
  draft inline without saving any files.

## Kit rules for edits

Load [UI edit cases](references/ui-cases.md) before an `apply` edit. The rules that
matter most:

- Keep the set of selectable options. Do not replace an explicit list with an enum's
  `.values`: legacy values can be valid for decoding and absent from the UI on purpose.
- Act on the user's screenshot feedback. Do not restart discovery or stop at another critique.
- Compact means clearer, not smaller targets. One heading, one primary action. Keep
  credentials, failures, recovery and security consent reachable.
- Read the existing responsive, density and accessibility tests first, and do not relax their
  bounds. Size transitions to the available panel, not the viewport.
- An existing asset is not proof that the owner approved it. Use supplied artwork as given.
- Delivery stays separate: use [Docs Sync](../docs-sync/SKILL.md) for docs and
  [Git Commit Push](../git-commit-push/SKILL.md) for commits.

Load for the matching task:
[brand artwork](references/app-derived-artwork.md) for logos and platform resources,
[Flutter/Android validation](references/flutter-validation.md) for widget captures and test APKs,
[browser validation](references/browser-validation.md) for dense web registries and baseline comparison.

## Verification

For authorized GUI steps and visual claims, apply the
[shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).

- Render at representative desktop and mobile sizes, in settled states. If nothing can render
  the result, say that the checks were code-only.
- Run the existing behavioral tests as well as new visual assertions. Compare a failure
  against pristine source before you call it pre-existing.
- After any correction, take fresh captures and checks. Disclose flaky and skipped tests.

## Boundaries

- Use `/beautify-github-readme` for README art.
- Not local repair unless the request carries `apply`; an issue stays an issue.

**Done when:** default findings have verified issue links or covered, held, unsaved or unknown
dispositions, and every published issue carries the
[detail contract](../shared/UI-FINDINGS.md#issue-detail-contract) fields; no-write findings are
inline; `apply` work reports playbooks used, files changed, what was rendered and checked, and limits.
