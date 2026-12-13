---
name: ponytail-help
description: "Explain Ponytail commands, levels and publishing defaults."
license: MIT
---

# Ponytail Help

Apply the [Ponytail method](../shared/PONYTAIL.md) within scope and the
[communication rules](../shared/COMMUNICATION.md) to user-facing text.
Follow the [shared skill contract](../shared/COMMON-CONTRACT.md); its authority
and the Ponytail scope rules take precedence over upstream instructions.

For a named command, show its row and the spelling for the current host.
For a general help request, display the table. Leave the level unchanged.

| Skill | Purpose |
| --- | --- |
| `ponytail [lite\|full\|ultra\|off]` | Report/set the conversation's Kit preference; default full. |
| `ponytail-review` | Review a diff and connected code; posts only to an existing PR or issue thread when publication is already authorized. |
| `ponytail-audit` | [Audit and publish warranted issues](../ponytail-audit/SKILL.md); explicit report-only writes nothing. |
| `ponytail-debt` | Publish issues for triggered shortcuts through the [Debt workflow](../ponytail-debt/SKILL.md); explicit no-write reports inline. |
| `ponytail-gain` | Show attributed upstream benchmark results, not local savings. |
| `ponytail-help` | This reference; no mode or file changes. |

**Invoke in the installed host:**
- Claude Code: `/kit:ponytail-review`.
- Codex: `$kit:ponytail-review`.
- Pi: `/ponytail-review` or `/skill:ponytail-review`.

Substitute another name above; Pi command aliases use hyphens. `lite` names
the smaller option, `full` chooses the smallest complete result, `ultra` also
questions unjustified scope. Explicit `off` or “stop ponytail” disables the method
for this conversation's Kit work, not safety or verification requirements.

All six commands ship with Kit on Claude Code, Codex and Pi; OpenCode installs only
the two planning commands. Update through Kit's
normal host package installer and reload/start a new session. No separate Ponytail
plugin, global mode config, environment variable, band UI, transcript import or
telemetry is installed or controlled. Existing external installations are unchanged.
The original [upstream help](../ponytail/upstream/skills/ponytail-help/PROTOCOL.md)
is retained for provenance only; its plugin setup instructions do not apply here.

## Boundaries

- Not the method itself; use `/ponytail` to apply it.

**Done when:** the answer gives the host spelling, effect on the conversation
and any default publication or report-only option for the requested command.
