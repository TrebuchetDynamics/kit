---
name: unused-code
description: "Publish proven dead-code cleanup issues."
license: MIT
---

# Unused Code

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Read the modes and the
[host and authority adaptations](../shared/PI-TOOLSET.md) before reading the pinned
[unused-code protocol](upstream/PROTOCOL.md). They take precedence over its deletion loop and owner questions.

## Choose the mode

- **Default,** without a publication directive: prove candidates and publish cleanup
  issues in the same invocation through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff). With no area supplied, inspect the current repository. Default
  publication does not delete or implement locally.
- **No-write.** Explicit `report only`, `read-only`, `no-write` or `dry-run` means
  report inline and write nothing, including scratch files and packs.
- **Fix.** Only an explicitly requested and authorized local fix/apply mode uses
  [Authorized local fixes](#authorized-local-fixes).

## Prove liveness boundaries first

Use native search in live source under the
[repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis) rules. Missing
entries in a compressed pack and zero search matches never prove unreachability. Test a
negative search against a known caller in the same area. For every candidate check:

- callers, imports, re-exports and public package/CLI/API entrypoints;
- strings, config, templates, runtime discovery, registries, reflection, dependency
  injection and serializers;
- generators, migrations, schemas, fixtures, tests, docs and examples;
- external consumers and compatibility promises.

Require a known ownership boundary, no plausible live path and an executable
post-delete signal. Unknown public or dynamic consumers mean **retain and explain**.
Record each candidate as `path:symbol` with its liveness checks, boundary risk,
replacement if any and validation command.

Only candidates that pass this proof gate qualify for cleanup issues. Uncertain liveness is held, not a speculative cleanup issue: name the
missing evidence and continue with proven candidates.

## Publish and stop

Follow the handoff. Put the reachability proof, ownership boundary and verification
command in each issue. A planned post-delete check is not a passed check. On failure
use the [shared publication receipt](../shared/PLAN-HANDOFF.md#publication-receipt).

Example: keep an exported plugin hook with unknown external consumers. Publish an
issue for an independently proven private helper.

## Authorized local fixes

1. Confirm the scope and the ownership, review, PR and human-only gates. Follow the
   [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it) for a finding with an open `ai-ready` issue.
2. Save a baseline check and apply the proof gate above.
3. Delete one coherent batch and the support it orphans. Rerun the candidate checks and
   affected validation, then inspect stale references and the diff.
4. A regression stops further deletion. Restore only this batch's attributable delta
   after comparing it with the baseline. Stop there; never use blanket Git restore/clean.

No proven candidate means delete nothing. No automatic commit or push.

## Boundaries

- Use `/bug-harvest` for defects, `/split-folder` for folder layout and
  `/improve-codebase-architecture` for structure. Do not prune dependencies or
  refactor inside a file.

**Done when:** each proven candidate has a verified issue or an exact publication
failure, and each uncertain one is retained with its reason. A fix ties each removed
symbol to its proof and post-delete checks under the
[Definition of Done](../shared/DEFINITION-OF-DONE.md).

**Receipt:** candidates with evidence; removed or retained symbols; checks before and
after; review; stop reason and next action.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
