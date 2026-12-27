---
name: improve-codebase-architecture
description: "Find weak module boundaries and publish warranted issues."
license: MIT
---

# Improve Codebase Architecture

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md). Use the
[architecture review reference](upstream/PROTOCOL.md) for scan questions. The modes
below take precedence over its report and interview steps.

## Vocabulary

Use these terms: **module**, **interface**, **depth**, **seam**, **adapter**,
**leverage**, **locality**. A deep module hides complexity behind a small interface. A
shallow module's interface is nearly as complex as its implementation. **Deletion test:**
would deleting the module concentrate complexity or only move it? One adapter is a
hypothetical seam; two make it real.

## Process

1. **Choose scope and mode.** Take the named area, or the hot spots in recent history.
   Read its glossary and ADRs.
   - **Default:** publish through the [single-invocation specialist handoff](../shared/PLAN-HANDOFF.md#single-invocation-specialist-handoff). Default publication does not implement findings locally.
   - Explicit `report only`, `read-only`, `no-write` or `dry-run` means report inline and write nothing.
     A no-write request also rules out the HTML file.
   - An explicit request to fix, apply, patch or optimize authorizes one bounded fix, not a rewrite.
2. **Map, then challenge.** For a broad review use `/repomix map`
   ([Repomix workflow](../repomix/SKILL.md)). Use native search for targeted questions under the
   [repository analysis](../shared/COMMON-CONTRACT.md#repository-analysis) rules. Verify every lead in current source.
   - Can each shallow module disappear, reuse another module or hide more?
   - Look for duplicated rules, speculative adapters, leaking state, swallowed failures,
     repeated I/O and unbounded work. For scattered lifecycle rules apply the
     [state-machine analysis](../state-machine/PROTOCOL.md).
   - Each finding needs the deletion test and a failing case or measurable cost. Style
     and popularity are not evidence. An unmeasured speed claim stays a hypothesis.

   In a large codebase, delegate one read-only exploration in a fresh context with its
   scope and completion criterion.
3. **Report** each candidate with:
   - files, source locations and affected callers;
   - failure or cost evidence and the smallest compatible fix;
   - compatibility risk and verification command;
   - a `Strong`, `Worth exploring` or `Speculative` badge.

   Rank correctness, security and data loss first, then measured cost, then structure.
   Keep severity separate from the confidence badge. Writable runs also produce one
   [HTML report](upstream/HTML-REPORT.md) in the OS temp directory, never in the
   repository. Give its path. Do not link temporary HTML as a governing source: carry the evidence into each issue.
4. **Close the design.** Settle the fix and its check before handoff. Hold unresolved ADR decisions and speculative refactors
   with the missing input. Use [Grilling](../grilling/SKILL.md) only for a consequential
   open choice.
5. **Route and stop.** Publish, or return findings inline. In fix mode, follow the
   [claim-first rule](../shared/PLAN-HANDOFF.md#fix-a-published-issue-only-after-claiming-it), load [verified fixes](references/fixes.md) and implement one bounded candidate within the accepted scope.
   Keep [ownership](../shared/WORKTREE-ISOLATION.md), review and PR gates; commit, push and deployment authority stay separate.
   Report other findings as pending.

## Boundaries

- Use `/bug-harvest` for defects, `/unused-code` for dead code and
  `/autonomous-codebase-improver` for several areas.

**Done when:** every finding has a verified issue link or a covered, held or unsaved
disposition, or a fix has a verified receipt under the
[Definition of Done](../shared/DEFINITION-OF-DONE.md).

**Receipt:** scope; candidates with evidence, severity and badge; coverage gaps; report
path; dispositions; changes and checks; remaining findings.

[Source and hashes](UPSTREAM.json) · [MIT license](upstream/LICENSE).
