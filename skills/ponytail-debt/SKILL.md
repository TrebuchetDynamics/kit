---
name: ponytail-debt
description: "Publish issues for triggered shortcut debt."
license: MIT
---

# Ponytail Debt

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). The [shared contract](../shared/COMMON-CONTRACT.md)
takes precedence over upstream report-only rules.

A bare invocation analyzes and publishes eligible outcomes through the
[single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff), without selection, confirmation or a second command. Stop after publication. Preserve no-dispatch limits.
Explicit report-only or read-only/dry-run/no-write requests return findings inline and
write nothing.

1. **Scan.** Use the [pinned debt protocol](../ponytail/upstream/skills/ponytail-debt/PROTOCOL.md)
   for marker discovery.
   - Include `shortcut:` and legacy `ponytail:` deferrals. Inspect hits before counting them.
   - Treat a custom marker as literal data and pass it as an argument, never as shell code.
   - Git exit 1 means no matches. For another error, report the concrete error and safe
     resume action. No-marker output covers only the scanned scope: the scan can miss
     other comment styles and tracked-but-ignored files.
   - Leave out `upstream/` folders and paths in an `UPSTREAM.json`. Report those markers
     as upstream-owned.
   - Keep the existing ledger as context. Record marker location and text, ceiling, stated revisit trigger,
     upgrade path and owner when known.
2. **Check triggers** against current source, supported configuration or measured evidence. Do not file markers simply because they exist. An issue needs a breached assumption, bounded remedy and verification check.
   - Marker says revisit above 100 entries; supported configuration now permits 200 and
     the remedy is uncovered: publish one issue.
   - Configuration still permits only 100 entries: trigger unreached, no issue.
   - Marker has no stated revisit trigger: tag `no-trigger`, no issue.
   - Missing or conflicting evidence: hold that finding with the exact missing input and resume condition; continue independent eligible findings.
3. **Publish.** Follow the handoff. Check open and closed issues, linked PRs and actual ownership first.

## Boundaries

- Use `/ponytail-audit` to audit the whole repository. This skill fixes nothing.

**Done when:** every scoped marker has an evidenced disposition: a verified issue link,
or covered, unreached, `no-trigger`, held, unsaved or unknown with its resume action.
