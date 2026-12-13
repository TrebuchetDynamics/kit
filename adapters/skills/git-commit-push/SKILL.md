---
name: git-commit-push
description: "Commit current branch, sync and push its upstream."
disable-model-invocation: true
---

# Git Commit Push

Read the [host contract](../COMMON.md) and the
[host-neutral Git Commit Push workflow](../../../skills/git-commit-push/SKILL.md).

Use this host's native Git and file tools, not another host's commit helpers.
The canonical workflow owns scope, mode-aware inspection, sync and publication;
this adapter adds no fetch, commit or push default. For inbound requests, load its
[pull and merge procedure](../../../skills/git-commit-push/references/pull-merge.md)
within the same mode and caller limits.

Apply [Ponytail](../../../skills/shared/PONYTAIL.md) within scope and [communication rules](../../../skills/shared/COMMUNICATION.md) to replies.
