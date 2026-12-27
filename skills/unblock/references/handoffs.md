# Handoffs

## Changed requirements: hand back on the same issue

When accepted requirements change after a delivery attempt, compare the retained
commit with the current acceptance criteria before treating the original failure
as a retry. Old passing tests prove only the cases they covered. Record on the
original issue the retained commit SHA, the missing behavior, and the test or
observation that would prove it. Cite the accepted change. For example, if the
new rule distinguishes a documented answer from conflicting authority, name
both expected results: follow the documented answer; ask one scoped question
only when binding decisions conflict.

Give that evidence to the existing delivery owner on the same issue or linked PR.
If the only blocker was missing intent and the accepted change resolves it,
use the [same-issue requeue rules](../SKILL.md#act-by-default) for eligible unowned work. A passing
new test is required for delivery, not for handoff. Do not implement
the missing change in a competing session or publish the old candidate as complete.
Before writing, refresh ownership, pauses, dependencies and prior comments. Reuse
an unchanged handoff without reposting. If ownership is unknown or a pause applies,
leave dispatch alone. If binding decisions conflict, hold only the affected work;
do not requeue an entire issue past that hold.

After readback confirms the owner has the handoff, report **Handed back**. That
is not **Recovered**: report resumed only after observed pickup or continued work
on the revised requirement. A comment or label alone is not evidence of resumption.

## Hand off a local candidate

1. Verify the exact commit meets the current issue and checks. Confirm publication
   authority, no pause, human gate or open dependency, and no other owner or linked
   PR delivery line. Use the owning deployment's diagnostics and serialize manual
   publishers. If ownership is unknown, hold the handoff.
2. From the candidate checkout with `origin` bound to the source repository, run the
   [candidate helper](../scripts/adopt_candidate.py) with the deployment's effective
   `base_branch` and `dispatch_label` (normally `ai-ready`), including repository overrides:

   ```sh
   timeout 15m python3 /path/to/adopt_candidate.py OWNER/REPO NUMBER COMMIT \
     --config /path/to/orbi.toml --base BASE --dispatch-label LABEL
   ```

   The helper merges `origin/BASE` into the commit in a separate worktree, then
   publishes on `orbi/<OWNER>-<REPO>-issue-<N>`. It refuses another remote head
   or an owned issue, and requires an idle slot snapshot from the owning deployment.
   For a merge conflict, inspect the retained worktree; resolve and recheck the
   candidate before publication. After an interrupted write, inspect the remote
   branch, PR and labels first. If the branch already has the prepared commit,
   supply that exact SHA on retry. If the base advanced after publication, update
   and recheck the same PR through the owner-first repair path before requeuing.
3. Keep the **same PR URL** through resume. The new PR body starts with a run marker
   (`<!-- orbi:run=... -->`) from the issue's trusted delivery-line comments, then
   `Fixes #N` (`Closes #N` does not pass Orbi's check). The helper trusts authors
   with repository write access. For a marker posted by the owning runner without
   write access, add `--runner-login LOGIN` only after confirming the GitHub
   account used by that deployment, not the publishing account or a name inferred
   from issue comments. The helper does not rewrite an existing PR body,
   replace the branch, or swap the PR for another one. Route an incompatible PR
   through [owner-first repair](blocked-prs.md#blocked-prs-owner-first-repair-records).
4. Use the helper's verified PR URL and queue label as the handoff receipt. It
   replaces `ai-blocked` with the dispatch label only after PR readback; Orbi's
   ready-queue takeover records that URL for review without starting another
   implementer. Check for actual pickup before reporting **Recovered**.
