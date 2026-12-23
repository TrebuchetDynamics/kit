---
name: impeccable
description: "Publish detailed UI issues; apply edits on request."
version: 4.8.0
license: Apache 2.0
---

# Impeccable

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.
Choose the [mode](#modes) before opening an upstream playbook. A named screen,
defect or design goal publishes a detailed issue through the shared handoff; the
`apply` directive is what authorizes a UI edit. For a restricted request, return
inline findings when the caller limits writes.
A design request alone does not authorize a UI edit.

Read the [upstream Impeccable protocol](PROTOCOL.md) for the selected playbook.
The local modes below take precedence over its menu and edit defaults. Its skill
base directory remains this directory: read every `.hermes/skills/impeccable/` path
in PROTOCOL.md and `reference/` as this SKILL.md's folder, and never look under or
create `.hermes/`. On first use, `scripts/impeccable` downloads the version-pinned
engine into `~/.impeccable` (`IMPECCABLE_HOME`) and checks its SHA-256; an engine
already in `~/.impeccable/bin` or on `PATH` runs after a handshake only, without that
checksum. Say so before the first run. In restricted work, and whenever the download
is refused or fails, follow PROTOCOL.md's path for an unavailable launcher. Preserve the requested visual quality,
accessibility and accepted behavior; simplicity does not mean generic design.

## Modes

- **Default findings.** Every invocation that names a screen, flow, defect or
  design goal — a bare audit, a critique, `redesign the controls overlay`,
  `put these three buttons in one row` — uses the shared
  [UI findings handoff](../shared/UI-FINDINGS.md): analyze that scope, publish
  detailed issues, then stop. The UI stays unchanged. A named playbook command
  supplies the method and wording for the issue. Do not show the upstream
  no-argument command menu. Skip the critique playbook's "Persist the Snapshot",
  "Ask the User" and "Recommended Actions" steps and its trend line; end with the
  UI findings receipt instead.
- **Apply.** `apply` is the one wording that authorizes a UI edit: the request
  carries it before the scope (`/impeccable apply redesign the controls overlay`).
  Follow the selected playbook and the existing ownership, review and delivery
  gates, and publish no findings. Setup, hooks, doctor and pin tooling retain their
  explicit command behavior.
- **Restricted work.** Report-only/read-only/dry-run/no-write means inline findings
  with no writes, including no `.impeccable/` snapshot and no engine download; skip
  the same critique steps as default findings. Scheduled, cron or unattended runs audit only unless their accepted
  task scope explicitly authorizes the requested writes. The shared handoff keeps
  no-dispatch and live-owner restrictions.

| Request | Route |
| --- | --- |
| `/impeccable redesign the controls overlay` | Detailed issues for that scope; no UI change. |
| `/impeccable apply redesign the controls overlay` | Local edit under the existing gates. |
| `/impeccable polish this screen read-only` | Inline findings, no writes. |

## Default route

`/impeccable` is Kit's default skill for UI work that names no design skill:
issue publication for every UI request, plus the edit an `apply` directive
authorizes. Use the design skill the user names instead when there is one; do not
load two design skills for the same task. Requests without `apply` use the
findings mode above; `apply` follows its playbook and the Kit rules below.

## Reference inspiration and DESIGN.md

For explicit inspiration, discovery or a `DESIGN.md` request, follow
[selection and synthesis](../shared/design-references/GUIDE.md#synthesis).
Give one project-specific direction covering type, color, density, hierarchy,
responsive components, accessibility and anti-patterns. Use it in the normal
findings handoff, inline for restricted work, or in the authorized `apply`
scope. For Linear-inspired settings with locked colors and type, change only
compatible layout details.

On this route, these rules override upstream redesign, init and
[document](reference/document.md) writes:

- Save only with `apply` and an explicit request to create or update `DESIGN.md`.
  A UI edit alone does not qualify. Read the file if present and show the proposed
  delta first. Get explicit replacement approval for each conflict before writing.
  Preserve unrelated sections and locked tokens.
- `PRODUCT.md` and `.impeccable/design.json` each need separate explicit permission.
  A targeted patch does not regenerate companions. Check all permissions before
  the first write. If a required companion lacks permission, return the proposed
  draft inline without saving any files. Report what needs approval.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| The request says "redesign", so it wants the redesign now. | The wording names the outcome. Publish it as a detailed issue; `apply` starts the edit. |
| A shorter issue is easier to read. | A worker who cannot see this chat must reproduce the state and verify the change from the body alone. Cut noise, not evidence. |

## Kit rules

- **Preserve the selectable domain during layout work.** Inspect the existing
  control list and its filtering/state-restoration code before rebuilding it.
  Do not replace an explicit list with an enum's `.values` without checking every
  member: persisted compatibility values can remain valid for decoding while being
  intentionally absent from the UI. Keep the supported subset explicit and test
  both visible choices and excluded legacy choices; otherwise a presentation-only
  refactor silently changes product behavior and can push intended controls offscreen.
- **Act on established screenshot feedback.** Reuse the user's supplied screens
  and latest explicit improvement request when they repeat the command; do not
  restart discovery or stop at another critique. Treat visible defects as
  acceptance cases and implement the smallest complete correction.
- **Compact means clearer, not smaller targets.** Prefer one heading, one obvious
  primary action, consistent gutters and fields grouped by purpose. Remove repeated
  branding and explanatory walls before shrinking type. Use matching native buttons
  for peer navigation actions; do not turn a simple secondary action into a bulky
  promotional card. Put optional key metadata and setup manuals behind clearly
  labeled disclosures; keep required credentials, failures, recovery actions and
  security consent reachable. Keep installation warnings before installation
  links/actions inside the same disclosure. Preserve readable large text, touch
  targets and keyboard/Back operation.
- **Make connection screens connection-first.** Show the actual credential field
  and explicit primary action without installed/running self-confirmation gates.
  Keep manual setup and optional diagnostics secondary, not removed. Inspect nested
  shared widgets too: an embedded desktop wizard can still bury the action after
  the outer guide is simplified. Use help appropriate to the selected environment,
  not computer/dashboard instructions on a phone-local path. Opening help or
  confirming preparation must never imply an authenticated or ready runtime.
- **Treat branding as an explicit source decision.** Existing assets are not proof
  of owner approval. When the owner rejects a mark, stop carrying it into subsequent
  refinements as accepted branding; remove it from the requested surface or clearly
  isolate the unresolved replacement. When the owner supplies the actual logo,
  preserve that artwork rather than inventing, tracing or recoloring a substitute.
  Inspect the in-app mark and launcher resources separately because they can contain
  different rejected images. Update the requested consumers from one approved
  master, without treating source selection as licensing or device qualification.
- **Read layout regressions before choosing the refinement.** Inspect existing
  responsive, density, accessibility and action tests alongside the screen. Treat
  meaningful bounds as design inputs: stacking every label above its value can
  make a dense registry unusable even when one card looks cleaner. Fix alignment,
  wrapping and action priority before spending more vertical space; do not relax
  established bounds to accommodate a preferred composition.
- **Size layout transitions to the available panel.** Compare the ledger's actual
  minimum width with its containing panel, including map/sidebar modes. Choose
  the table/card transition from that fit rather than a generic viewport breakpoint;
  otherwise a laptop or sidebar can inherit a clipped desktop table.
- **Report gate outcomes, not just exit codes.** Separate focused no-retry
  passes from broader retry-enabled gates. Disclose flaky safety-action tests and
  skipped coverage even when the command exits successfully; a clean focused run
  does not erase broader failures or establish reproducibility.
- **Delivery stays separate.** The default findings route uses the shared issue
  handoff above. UI edits and their delivery stay separate. Documentation changes follow
  [Docs Sync](../docs-sync/SKILL.md). Commit, push or publish only through the
  repository's normal delivery workflow (for example
  [Git Commit Push](../git-commit-push/SKILL.md)) and its existing authority.

## App-derived branding and visual iteration

1. **Honor the image's origin.** When the owner requires artwork from the app,
   capture the production renderer and retain its untouched image and reproducible
   app state. Do not substitute an illustration, traced mark, external formula
   renderer, thumbnail enlargement or cropped UI screenshot as the master.
2. **Choose the composition before packaging.** For a new composition, show two
   or three clearly labeled app-rendered drafts before regenerating platform
   resources or building a preview package. If the owner rejects the appearance,
   change the relevant parameters, framing or orientation—not just the palette—and
   show the revised images. An owner-supplied image explicitly designated as the
   actual logo is already a source selection: do not restart logo exploration or
   ask for the same approval again; derive resources without redesigning it.
3. **Treat a selection as a source switch.** Once the owner selects another draft,
   regenerate every derivative, proof, saved preset and preview package from that
   draft. Check delivery pixels against the selected comparison image; otherwise a
   new filename can conceal an old composition. Retire the rejected draft from the
   active handoff without deleting its provenance.
4. **Make transformations honest.** Verify that app rotation actually changes the
   rendered pixels. If rotation is applied after capture, say so and record its
   resampling/crop; never present a stored rotation field as an executed transform.
5. **Separate approvals.** Record composition selection without asking the owner
   to choose it again. Keep any already-required installed-device check, asset
   replacement authority and publication gate distinct; neither green tests nor a
   built preview supplies those missing observations or permissions.

For supplied-logo preservation, platform resource derivation, capture sizing,
rotation/crop recipes, native-size proofs and package readback, use
[brand artwork](references/app-derived-artwork.md).

For Flutter widget captures, disclosure regressions and Android test-APK handoffs,
read [Flutter/Android validation](references/flutter-validation.md), a Kit
reference rather than a pinned upstream playbook.

For dense web registries, isolated browser fixtures and baseline/candidate failure
comparison, read [browser validation](references/browser-validation.md).

For explicit work, report the playbooks used, files changed, what was actually rendered and checked,
and any limitation that affected the result.

## Verification

For authorized GUI steps and visual claims, including explicit edit verification,
apply the [shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
A playbook's successful capture or full tree label alone is not a visual pass.

Render the result with whatever browser or renderer is available at
representative desktop and mobile sizes. When nothing can render it, say the
checks were code-only rather than claiming a visual pass. For phone forms,
include keyboard and system-navigation insets. Check the scroll viewport's
bounds, not only a button's position: short content can leave the button above
system chrome even when the viewport still extends underneath it. Use a negative
control to prove the regression detects the removed protection. Run existing
behavioral tests as well as new visual/layout assertions. When a failure appears,
compare the same test against pristine source under equivalent fixture conditions
before classifying it as pre-existing or changing the harness. A baseline pass
does not establish the candidate's failure mechanism. Capture settled states, not
navigation dimming or loading overlays; distinguish verified layout from external
assets that have not finished loading. After any correction, bind fresh checks,
captures and review to the revised source hashes; an earlier screenshot or
approval does not qualify the new bytes.

## Red Flags

- A named redesign changes a file before its issue exists.
- An issue says "improve the layout" without a source line and an expected result.
- Publication is presented as a local repair or a visual pass.

## Boundaries

- Not README art; use `/beautify-github-readme`.
- Not local repair unless the request carries `apply`; an issue stays an issue.

**Done when:** default findings have verified issue links or covered, held,
unsaved or unknown dispositions (or no warranted changes), and every published
issue carries the [detail contract](../shared/UI-FINDINGS.md#issue-detail-contract)
fields; no-write findings are inline with nothing saved; `apply` work has the
chosen playbook's artifacts and checks.
