# UI findings handoff

Impeccable uses this reference for its default findings route, not for an
explicit design/edit request.

The review order and direction brief below are adapted from
[unslop by Damir Sokolovsky (@heydamir)](https://github.com/heydamir/unslop/tree/620163eedb3529d9cd23a3994ed8d287d06f760d),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Kit
publishes the design passes as issues instead of applying the redesign.

**Review order.** Review spacing → color → icons → copy → type → layout →
details → visuals → motion. Skip passes that add nothing. Group findings by
user-visible outcome, not one issue per pass.

**Direction brief.** A broad redesign needs an accepted direction: the product
and audience, the intended character, a concrete place or material it evokes,
the content to emphasize, and one signature detail. Reuse an accepted brief. If
a new brand or product choice needs its owner, show the direction and hold
dependent work for that decision.

1. **Scope and mode.** Use the named screen or flow, otherwise the relevant
   conversation findings, otherwise the main user-facing flow in the target repo.
   A bare invocation analyzes and publishes eligible outcomes in one pass through
   the [single-invocation specialist handoff](PLAN-HANDOFF.md#single-invocation-specialist-handoff),
   without selection, confirmation or a second command. Explicit design/edit
   requests keep the selected skill's playbooks and existing delivery gates; do
   not turn them into issue-only work or automatically publish extra findings.
   Explicit report-only, read-only, dry-run or no-write returns proposals inline
   with no writes, including GitHub, labels, documents and scratch files.
   Scheduled, cron or unattended runs audit only unless their accepted task scope
   explicitly authorizes the requested writes. No-dispatch permits authorized
   issue publication under `ai-planning`, not `ai-ready`. Preserve pauses and live
   ownership in every mode.
2. **Ground the finding.** Read the project's design decisions and the screen's
   user task. Record route, state, viewport and source for each finding; distinguish
   observed renders/interactions from behavior inferred from code. Apply the
   [shared GUI decision](COMMON-CONTRACT.md#gui-actions-and-visual-evidence)
   when inspecting controls or making visual findings: a tree label alone cannot
   establish that it fits at 375px. Reuse available
   sanitized capture evidence after checking its freshness against current source,
   fixture, viewport and state. A capture proves a render, not correctness. Missing
   evidence stays unknown: hold that finding with the missing input and resume
   condition (for example, a route or synthetic screenshot), and continue independent
   eligible outcomes. Preserve established features, content, order and identity
   unless the accepted request changes them. A broad redesign needs an accepted
   direction; hold owner-only brand/product choices rather than inventing them.
3. **Bound the outcome.** Publish supported defects or accepted design changes,
   not unaccepted visual preferences: do not publish a new palette simply because
   the reviewer prefers it. Build the [issue detail contract](#issue-detail-contract)
   in full. Screenshot inspection is not permission to attach it to GitHub: never
   attach a private capture by default. Use sanitized route templates, synthetic
   data and durable source/revision links; only attach evidence with explicit
   publication permission after privacy review. Temporary capture paths are not
   durable sources.
4. **Reconcile once.** Follow [finding intake](PLAN-HANDOFF.md#conversation-findings-to-issues)
   against current source, open and closed issues, linked PRs and actual ownership.
   Match the user-visible outcome, affected route/state and same fix and acceptance
   check, regardless of which skill found it; skill names are not duplicate keys.
   Group common fixes, split independently verifiable outcomes. If existing work
   covers the finding, report its verified link and disposition instead of opening
   another issue. Completed work is not reopened; owned work is not rewritten or
   redispatched. A changed or recurrent defect needs fresh evidence of the uncovered
   delta, not automatic reuse or a replacement ticket. Unsupported findings stay
   held without blocking independent supported work. Zero eligible outcomes means
   zero new issues.
5. **Publish and stop.** The shared handoff owns preview, complete bounded issue
   contracts, whole-batch readback and native `blockedBy` dependencies, then
   `ai-ready` last with a fresh per-issue ownership/contract/graph check. Respect
   no-dispatch; stop after publication. Report verified links, reused/completed/owned
   dispositions, holds, readiness/dependencies and unrun checks. Use its failure and
   partial receipts: **UNSAVED** for creation never attempted, **UNKNOWN** for an
   inconclusive write; preserve the exact error and reconcile by stable key and
   fresh readback before retrying. Publication is not implementation, pickup or
   permission to start Orbi, edit UI, commit or launch another worker.

## Issue detail contract

Every published issue carries each field below. A missing field makes the issue
incomplete; it does not make it concise. The bar is a worker who cannot see this
chat: reproduce the current state and verify the change from the body alone.

| Field | Content |
| --- | --- |
| Subject | `<surface> — <observable defect or accepted change>`, grouped by the user-visible outcome and the fix, never by review pass. |
| Current evidence | Entry route, state name, viewport in pixels, theme, text scale and source `path:line` at the inspected revision, separating what was rendered or interacted with from what is inferred from source. |
| User cost | What the visitor cannot complete, or reads wrong, in one sentence. |
| Chosen change | The smallest complete correction, naming the widget, token and line to change, with the numbers that settle it: gutters, breakpoints, wrap or row behavior, minimum 48×48 targets. |
| Preserve | Behavior, copy, gestures, keyboard order, identity and the tests that must stay green, named. |
| Acceptance | One criterion per check, each with starting state, steps, expected result and a repeatable check: route template, synthetic fixture, viewport, exact command or manual procedure, plus keyboard, contrast and reduced-motion where affected. Every unrun check is marked unrun. |
| Bounds and sources | Files the worker may change, exclusions, and durable links to the governing decision, specification or revision. |

The detail gate refuses an issue that says "improve the layout", names a check
without a command or expected result, or cites a temporary capture path. Cut a
field that cannot change the worker's action instead of adding a second paragraph
of prose.

## Shared layout case

At `/viewer`, on a 390×844 phone with 1.3× text, the Controls overlay stacks Reset
view, Reset parameters and Randomize in one full-width column. The third action
falls below the visible panel, so a phone visitor cannot reach it without scrolling
an overlay that has no scroll affordance. The issue records the route and state,
390×844 at 1.0× and 1.3× text, the source line that builds the column, and the user
cost of the missing action. The chosen change is one equal-width row that falls
back to a column at 1.3× text. Preserve keeps the three actions, their order,
their dialogs and the focus order. Acceptance repeats both text scales, checks
reachability without scrolling, 48×48 targets and Tab order through the three
actions, and names the regression command and fixture. A suggestion to restyle
the same actions without that reachability failure stays held as a preference.

## Shared keyboard case

At `/checkout`, with a synthetic cart, 375px viewport and a validation error,
Tab from the address field to the primary action, then press Enter. If focus
cannot reach the action, record the actual focus sequence and failing state.
The bounded outcome restores keyboard completion while preserving validation;
acceptance repeats those steps and verifies visible focus and keyboard activation
without losing the error message. Name the fixture and regression command.
If another review or skill publishes this failure first, the next review reports
that issue's verified link instead of opening another, even if their critiques
use different wording. An unaccepted suggestion to recolor that action stays held.
