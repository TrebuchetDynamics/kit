# Read a status receipt

Use these field rules when you summarize a `status` receipt or explain a field.

Then summarize scheduler health, slot counts, deployment-bound package version,
revision, provenance and queue counts. Group idle slots and summarize the remaining
backlog unless the user requests the list. A slot's `shared_worker_limit` applies
across the user's capped deployments. It gives no target for this repository.
Relay `.worktrees/` disk use per deployment, or why it could not be measured.
Relay `last_lifecycle` as the last recorded Kit helper action, not current state.
Relay `deployment.engine` separately from selected source/pin and `bootstrap_cli`:
a matching CLI version is unverified runtime evidence; a mismatch never replaces the
deployed version. Missing, modified or unpinned metadata leaves the version unknown.
Relay `deployment.effective_config`: dispatch label, active milestone, base branch
and capacity with their sources. Distinguish native values from Kit's legacy
fallback; invalid, unreadable or conflicting policy leaves readiness unknown.
See [effective settings and read limits](lifecycle.md#pending-issues-and-read-coverage).

`activity.slots` distinguishes running (issue number/title/link, run ID and
phase/last activity when journal-verified), idle, starting, draining and unknown
identity. Missing live bindings mean **active/issue unknown**, never idle or the
newest retained issue; a missing title stays unknown. An activating service is
neither idle nor issue pickup.
For slot attribution or uncertain worker identity, see
[stop, status and drain](lifecycle.md#stop-status-and-drain).

Keep configured slots, enabled/active timers, running services and verified working
issues as separate observations. Preserve unavailable counts, scan limits, health and
last/next tick evidence. Unavailable counts are unknown, not zero.
For Linux inventory interpretation, see [scheduler inventory](lifecycle.md#interpreting-linux-scheduler-inventory).
Relay [doctor evidence](lifecycle.md#doctor-evidence) separately: name failed checks,
name unverified checks even when `doctor.state=ok`, and preserve unavailable details.

Relay `orphaned_claims`: `ai-in-progress` issues without observed holders, each
with its next action. A `/orbi now` session claim can show up here. Native holds
with no service mapping are not orphaned. When evidence is incomplete or conflicts,
report ownership as unknown without release or requeue advice.
Relay `host_load` (1-minute load against CPU count; `high` when the load is higher).
Both are read-only. Status never relabels or releases an issue.

## Pending queue evidence

The receipt retains GitHub classifications and counts separately from native
observations and the eligible next candidate. Pending groups include actionable
blocker, active/owned, native dependency, planning/paused, epic coordination, ready
and unknown, each with number/link, evidenced reason, next action and observed
prerequisite. Zero ready is not zero pending. A ready listing does not prove the
issue is unclaimed. Ready order, labels, progress and PR records never prove pickup
or liveness. Report only evidenced decisions and dependencies, never ones inferred
from ordering. Partial reads report observed lower bounds. For incomplete queue coverage or `retry_safe=false`
recovery, see [pending issues and read coverage](lifecycle.md#pending-issues-and-read-coverage).
Idle services with ready work call for inspecting scheduler/ownership evidence and
pauses; activation needs its own explicit command.
