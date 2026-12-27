# Ponytail for every Kit skill

Make the **smallest complete change** within the selected workflow. This method
adds no permission: the caller's scope, approval, review and delivery limits govern.

Before repository work, apply the [source freshness and ownership contract](COMMON-CONTRACT.md#source-freshness-and-delivery-ownership) for the current mode.

For an authorized GUI action or a visual claim, read the
[shared GUI decision](COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
Both rules apply even when Ponytail is off.

## Choose the smallest complete result

1. Read the task and the connected source, including callers and tests.
2. Omit what nobody asked for. Reuse project code first, then the standard library,
   the platform, installed dependencies and last, minimal new code.
3. Keep accepted behavior, input validation, data-loss handling, security,
   accessibility and required checks. Never cut them to make a result smaller.
4. Report the checks you ran, what you did not check and the residual risk.

- **Material code or design choice:** read the pinned
  [Ponytail protocol](../ponytail/upstream/skills/ponytail/PROTOCOL.md) once per task.
- **Optimization:** compare tuning, restructuring and removing the work on the same
  workload. A projected gain is a hypothesis until measured.
- **Automation of a repeated action:** [assess the evidence for repetition](ENGINEERING-CYCLE.md#assess-recurring-automation).
- **Trivial or non-code work:** no extra ceremony, tests, audits or ledgers.

## Scope and levels

The default is `full`. An explicit `lite`, `full`, `ultra` or `off` applies to this
conversation and to delegated work. `off` disables this method, not safety or
acceptance. Do not write mode files, install the upstream plugin or activate hooks.
These rules override upstream activation and setup instructions.

## Review

Apply the pinned [review criteria](../ponytail/upstream/skills/ponytail-review/PROTOCOL.md)
in the existing review lane. Do not add a reviewer. For a consequential change,
[challenge it](ENGINEERING-CYCLE.md#challenge-a-consequential-change). `Ship` is an
assessment, not permission to commit, push, deploy or close a task.
[Audit](../ponytail-audit/SKILL.md) and [debt](../ponytail-debt/SKILL.md) own their
publication modes.

Native search is enough to find reusable code. With Node, this optional read-only
index can help on an owned source folder. It is a regex hint that can miss symbols
and untracked files, so an empty map proves nothing.

```sh
node "<this file's folder>/../ponytail/upstream/scripts/ponytail-map.cjs" "/path/to/owned/source"
```

[Pin and hashes](../ponytail/UPSTREAM.json) · [MIT license](../ponytail/upstream/LICENSE).
