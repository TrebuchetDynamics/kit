---
name: ponytail-review
description: "Review a diff and its callers for regressions."
license: MIT
---

# Ponytail Review

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). The [shared contract](../shared/COMMON-CONTRACT.md)
takes precedence over upstream instructions.

Review the named change and its connected callers. Without a target, review uncommitted
changes, then the last commit. Use the
[pinned review protocol](../ponytail/upstream/skills/ponytail-review/PROTOCOL.md).
Read-only/no-write review never posts. Report findings; do not edit code. Inside an implementation, add these
criteria to its existing review lane. A `Ship` verdict is not delivery authority and does
not replace a required independent review.

For a consequential change, [test a counterexample](../shared/ENGINEERING-CYCLE.md#challenge-a-consequential-change)
before the verdict. Separate checks you ran from results others supplied.

## Finding routing and receipt

1. **Bind.** For uncommitted work, record `HEAD` plus "working tree" and return findings
   inline. For committed work, match the current PR URL and head SHA to the reviewed
   candidate, or name the owning issue URL. Record the reviewed revision, severity, concrete regression evidence (source lines or reproducer),
   and required check with its expected result. Keep the existing live owner and review lane.
2. **Reconcile.** Read the existing review/comments before any authorized post. Reuse the existing finding link
   for the same defect: unchanged evidence produces no duplicate post. When the head
   changed, recheck the evidence first.
3. **Publish only within authority.** Post only to that existing PR or issue thread when review publication is already authorized.
   If ownership is unknown, return the finding inline. If a required read fails, report the concrete error, missing input and safe resume action;
   hold publication rather than guess ownership or absence of a prior finding.
4. **Return.** The review receipt includes each finding and owner link, revision,
   severity, evidence, required check, verdict and unverified areas. Mark findings as
   posted, reused or inline-only. In a clean review, name what you inspected.

## Common Rationalizations

| Rationalization | Reality |
| --- | --- |
| "Tests pass, so the review is done." | Tests do not review correctness, security, data loss or scope. |
| "I can fix it while reviewing." | Review reports. A fix needs its own scope and authority. |
| "Style should block." | Block regressions, security issues, data-loss risks and failed acceptance only. |

## Red Flags

- A verdict without reading the changed code, its callers and tests.
- An edit during review, or a pass claim without evidence.

## Boundaries

- Use `/ponytail-audit` for a whole repository. Do not open a tracking issue or start repairs.

**Done when:** each finding is bound to its owner and revision with severity, evidence,
required check and disposition, and the verdict names unverified areas. The
[Definition of Done](../shared/DEFINITION-OF-DONE.md) stays the standing bar.
