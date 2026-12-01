---
name: heurisma
description: "Research a question with the scientific method."
disable-model-invocation: true
---

# Heurisma

Apply the [shared Ponytail method](../../../skills/shared/PONYTAIL.md) within this workflow's scope.

Use the [ASD-STE100 and project language rules](../../../skills/shared/COMMUNICATION.md) for user-facing text.

Read the [host contract](../COMMON.md).

Apply the bundled [adapter rules](../../../skills/heurisma/SKILL.md): its invocation modes and toolset rules take precedence over the pinned [protocol](../../../skills/heurisma/upstream/PROTOCOL.md). The protocol's `<skill-dir>` is the absolute path of `../../../skills/heurisma/upstream`, resolved from this file, because its commands run from the study folder. Use this host's delegation tool for the Reviewer #2, source-verifier and QA gates when it has one. Do not claim a gate, a validator pass or a rendered report without observing the result.
