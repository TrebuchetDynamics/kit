# UI edit cases

Read the matching section before an authorized UI edit.

- [Layout and product rules](#layout-and-product-rules)
- [Branding and visual iteration](#branding-and-visual-iteration)
- [Render checks](#render-checks)

## Layout and product rules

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
  [handoff](../../shared/UI-FINDINGS.md). UI edits and their delivery stay separate. Documentation changes follow
  [Docs Sync](../../docs-sync/SKILL.md). Commit, push or publish only through the
  repository's normal delivery workflow (for example
  [Git Commit Push](../../git-commit-push/SKILL.md)) and its existing authority.

## Branding and visual iteration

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

## Render checks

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
