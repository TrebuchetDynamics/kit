---
name: autoresearch
description: "Run experiments and publish actionable findings as issues."
disable-model-invocation: true
---

# Autoresearch

Apply the [Ponytail method](../../../skills/shared/PONYTAIL.md) within scope and the
[communication rules](../../../skills/shared/COMMUNICATION.md) to user-facing text.

Read the [host contract](../COMMON.md) and the
[Autoresearch workflow](../../../skills/autoresearch/SKILL.md).
Pass the selected subcommand and literal arguments to its dispatch step.
Supported selectors are `plan`, `debug`, `fix`, `security`, `ship`, `probe`,
`scenario`, `predict`, `reason`, `learn`, `improve`, `evals` and `regression`.
Keep an explicit `plan` here. Route only a bare planning request to
[Plan For Me](../plan-for-me/SKILL.md).
Resolve the selected [protocol](../../../skills/autoresearch/upstream/) and its
helpers relative to the installed workflow. Planning does not implement.
Preserve legacy records; the task CLI is removed.
