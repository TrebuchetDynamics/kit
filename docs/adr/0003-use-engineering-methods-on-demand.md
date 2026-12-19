# 0003 — Use engineering methods on demand

**Status:** Accepted design. The examples below describe expected behavior. Live sessions have not been verified against them.

The [shared contract](../../skills/shared/COMMON-CONTRACT.md#operating-behavior) directs agents to consult Ask Kit before nontrivial work. [Ask Kit](../../skills/ask-kit/SKILL.md#boundaries) runs only when invoked and stops after a recommendation. Making that step mandatory can interrupt an unambiguous request for action.

Follow the [engineering cycle](../../skills/shared/ENGINEERING-CYCLE.md#one-coordinator-supporting-skills-on-demand). When the request, repository instructions and checks suffice, proceed directly, even for substantial work. Keep the [existing invocation rules](../cross-host.md) for public skills. When a specific problem needs a [supporting method](../GLOSSARY.md#supporting-method), use one relevant technique at a time and return to the original task. The same permissions, required checks and review gates apply throughout.

Every Kit workflow must work without Superpowers installed. Keep upstream attribution and pinned sources intact. Where an [upstream protocol](../../skills/autonomous-codebase-improver/upstream/PROTOCOL.md) calls for Superpowers, the [Kit adapter](../../skills/shared/PI-TOOLSET.md) should explicitly map that guidance to Kit's own methods. Users can still choose Superpowers separately.

Keep verification and feedback handling in the existing review process and [Definition of Done](../../skills/shared/DEFINITION-OF-DONE.md). A separate command or mandatory review round would repeat work. Check suggestions against the requirements and the revision under review. Reproduce reported defects where possible, explain contrary evidence and rerun affected checks on the revised candidate. Report what passed and what remains unverified.

## Expected behavior

- **WHEN** the user requests `release 1.2.0 with release.sh` and the release procedure is clear, **THEN** inspect the script and prerequisites, run the authorized steps and verify each destination. Skip Ask Kit.
- **WHEN** the user asks `$kit:ask-kit how should I release?`, **THEN** recommend a suitable command or explain the gap. Stop without running the release.
- **WHEN** signing repeatedly fails for an unknown reason, **THEN** the agent may consult the bundled debugging protocol. Resume the same release within its existing limits.
- **WHEN** a reviewer reports that a successful build hid a failed upload, **THEN** check the destination. A passing build alone cannot establish publication.
