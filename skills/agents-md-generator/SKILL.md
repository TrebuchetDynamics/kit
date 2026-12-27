---
name: agents-md-generator
description: "Audit or update repository instructions from evidence."
license: Apache-2.0
---

# Repository instruction reconciliation

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

1. **Bind target and effects.** Use only the requested repository, or the current one. The
   installed skill directory is a resource location, never the target. An
   explicit read-only restriction always wins.

   - **Bare invocation** authorizes a full revamp of both target-root `AGENTS.md` and
     `CLAUDE.md` end to end. Inspect the whole instruction chain, then write both directly,
     without a mode, scope selection or diff approval. Keep the
     meaning of valid requirements, compatible ownership and working symlinks, not the old
     layout. Create missing root instructions, with shared policy in one file and delegation
     in the other.
   - **Audit** (`audit`, or any no-write restriction) is strictly read-only. Return findings
     and the proposed text inline. No scratch files, reports, issue writes or cache-writing tests. Do
     not fetch Git.
   - **Update** (`update` plus a scope) edits the requested scope with no second confirmation and
     leaves unrelated instructions alone. Uncertainty never silently deletes policy.

   No mode authorizes global instruction edits, commit, push, installation or service activation.

2. **Discover** before you run target commands. Read the pinned [protocol](upstream/PROTOCOL.md)
   and its [discovery guide](upstream/references/discovery.md). Inspect command definitions, CI, source
   boundaries, generated artifacts and maintained docs. A command in old instructions is a
   claim to verify, not one to run blindly. Resolve the detector from this skill's directory:

   ```sh
   "<this-skill>/upstream/scripts/detect-agent-context" --root "<target-repo>" --format json
   ```

   - Read its source and `--help` first. If it is unavailable, use native reads. On
     `error: root directory does not exist: <path>`, correct the target path.
   - Its output is an index, not proof. Add native reads of ancestor and nested instructions,
     `AGENTS.override.md`, imports and symlink ownership.
   - Drop results inside linked worktrees and gitignored paths: they are other checkouts.
   - Do not read credentials, write through a symlink outside the target, replace a working
     alias, or edit ancestor files outside the target. If both root names share one owner, reconcile it once.
   - Before you change precedence or compatibility, read the
     [tool guide](upstream/references/tool-compatibility.md) and check current official host docs.

3. **Reconcile meaning.** Give each material rule a keep/update/move/remove/unresolved decision
   with source evidence and the reason.
   - Separate stale facts from intended policy. Preserve maintainer decisions and required
     acceptance even when the code disagrees.
   - For a conflict, keep the disputed policy, state the exact question and the choices, and
     continue independent scoped work.
   - Use [Writing For Agents](../writing-for-agents/SKILL.md) as a reference for wording,
     [merge and verify](upstream/references/merge-and-verify.md) for consolidation and the
     [output template](upstream/references/output-template.md) only as a menu.
   - Prune filler and duplicates. There is no fixed length quota; keep every justified requirement.
   - These rules override upstream's optional reports, backups and compaction budgets.

4. **Apply and verify** within the mode. Check paths, command definitions, delegation, overrides
   and symlinks. Read shared files through each name. Run only safe checks, and separate
   inspected, run and unrun checks. Report changes, line delta, decisions with evidence and open
   questions inline, not in an audit file.

## Boundaries

- `/writing-for-agents` owns wording and structure. `/docs-sync` owns the wider documentation.
- Same-PR instruction maintenance reads the plain
  [maintenance reference](../shared/AGENT-INSTRUCTIONS.md) instead. Full cleanup needs explicit
  generator scope.
- Offline checks do not prove model behavior or that a worker loads the instructions.

**Done when:** an audit returns inline decisions without writes, or a bare/update run reconciles all
authorized instructions and reports verified changes, held conflicts and checks under the
[Definition of Done](../shared/DEFINITION-OF-DONE.md).

[Source, mappings and overrides](UPSTREAM.json) · [Apache-2.0 license](upstream/LICENSE).
