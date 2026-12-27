---
name: split-folder
description: "Split one folder and verify behavior before and after."
license: MIT
---

# Split Folder

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Read the
[host and authority adaptations](../shared/PI-TOOLSET.md) and the pinned
[folder-refactor protocol](upstream/PROTOCOL.md). These local rules win.

**Gate.** Find one command that passes now and exercises the moved code. Without one, add
a focused behavior check at the public entrypoint and run it green. No check, no move.

**Topology.** Copy the repository's own convention: bucket folders, feature folders, a
flat list or a router map. Do not invent a second one.

## Steps

1. **Map the move.** List files, exports, callers outside the folder, tests, fixtures and
   generated files with the
   [repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis) rules. Name
   the import paths, exports, routes and output that must keep working.
2. **Choose the topology.** One responsibility per subfolder, named for the domain. State
   what each folder owns and exposes.
3. **Move only.** If an open `ai-ready` issue owns the split, follow the [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it) first. Change
   only paths, imports and the maps that name them: index, README table, router, docs.
   **Pass when:** the same check passes and the diff has no rename, rewrite or extraction.
4. **Check the maps.** A search for the old path finds only history and release notes.
5. **Later slices,** each with its own check:
   - Extract a helper only when two call sites need identical semantics.
   - Remove a shim or dead file only after its callers are gone.

Example: `src/parser/` has 14 files and `pytest tests/test_parser.py` passes. One slice
creates `lex/` and `ast/`, moves six files, updates eight imports and the README table.
The check passes again. The remaining files are reported as the next slice.

## Limits

A verified slice is a checkpoint, not a finished topology. Splitting a repository root
needs explicit scope. If no folder is named, ask, or run read-only discovery. At the end
reread the tree and classify every remaining root file: public facade, out of scope, or
next candidate.

## Boundaries

- No behavior changes. Use `/unused-code` for removal beyond this move,
  `/improve-codebase-architecture` for design and `/autonomous-codebase-improver` for
  several areas.

**Done when:** the same check passes after a move-only diff, every map is updated and each
remaining root file is classified.

**Receipt:** target; old and new topology; moves; compatibility; checks and review;
root-file classes; next slice or stop reason. Post it on the owning issue or PR if any.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
