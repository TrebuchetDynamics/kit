# Capacity, acceptance and recovery

Read this before the first slice, and again when a check, review or worker fails.

## Pre-slice capacity

Inspect available time, context, token/spend and delegation limits before starting
or resuming a slice. Estimate the bounded implementation, required checks, fresh
review and room for fixes or safe recovery. Reviewer availability alone is not
sufficient when the remaining allocation cannot support that path.

Use exposed limits and observed costs. Label unavailable measurements rather than
inventing precise capacity. If a feasible path cannot be established, narrow the
slice within accepted scope or checkpoint before mutation. Do not increase budgets,
switch models or start another session to evade limits. Recheck before a fix round.
If capacity is lost mid-slice, retain ownership and hand off the unaccepted delta
and recovery state. Never bypass review or presume rollback is safe.

## Acceptance and recovery

Before accepting a slice:

- Compare focused checks with the recorded baseline. Classify pre-existing
  failures separately. Introduced regressions block further implementation until
  repaired or safely removed.
- Resolve each review finding. Revalidate substantive fixes and obtain focused
  independent follow-up review. A passing generic suite does not dismiss a finding.
- Confirm current slice-owned contents and path state match the reviewed state.
  Reconcile unexpected changes. If validation or fixes change reviewed content,
  refresh the actual delta, rerun affected checks and obtain review before acceptance.
- Apply the default cap of three review rounds per slice, including follow-ups.
  Earlier explicit limits still win. Unresolved blockers at the cap mean rejection,
  not acceptance or a reset of the round count. Safely remove only the rejected
  slice's attributable delta before continuing independent work. If safe recovery
  cannot be proved, stop with a blocked handoff and preserve existing work.

Use the pinned [compare-before-rollback procedure](../upstream/references/delegation-and-recovery.md#lightweight-baseline-and-compare-before-rollback).
A timed-out validation command can leave mutating subprocesses alive, even after
its worker has ended. Retain exclusive ownership until those processes are
quiescent and their effects are reconciled. Do not start replacement checks,
rollback or another writer meanwhile. Use supported controls only on attributable
processes. If status remains unknown, hand off blocked with process/run identities
and the missing evidence. A timed-out check is not a pass.
