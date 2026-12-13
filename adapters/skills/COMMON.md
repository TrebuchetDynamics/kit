# Claude Code, Codex and Pi host contract

Use the [ASD-STE100 and project language rules](../../skills/shared/COMMUNICATION.md)
for user-facing text. Read the target project's glossary map and glossary when available.

For an authorized GUI action or a visual claim, read the
[shared GUI decision](../../skills/shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
This safety/evidence rule applies even when optional Ponytail coaching is off.

These adapters run repository workflows in the current Claude Code, Codex or Pi session.
Use this host's actual file, terminal, search, question and delegation tools.
Read repository instructions and user scope first; preserve unrelated work.
Apply the [shared source freshness and ownership contract](../../skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership) before probes or handoffs; select the current mode rather than automatically syncing Git.
For standalone writable Plan With Me / Plan For Me, apply
[planner freshness](../../skills/shared/COMMON-CONTRACT.md#standalone-planner-freshness)
before code analysis; this is not a sync on skill loading.
Every bundled workflow applies the [shared Ponytail method](../../skills/shared/PONYTAIL.md)
within its own authority. The pinned suite is included on all hosts; no external
Ponytail plugin or persistent activation is required.
Do not require another agent runtime, profiles, gateways, Kanban cards, native
origin injection, worker manifests, cron jobs or speech. They are not portable
prerequisites.

## Load one workflow

Use instructions already supplied by the host. Load only missing parts of the
selected workflow and references needed for the current branch. Resolve each
link from the file containing it. For a named command, use host-discovered
skill metadata or an explicit file link.
Do not infer `skills/<command>/SKILL.md` from the command name.
If neither is available, name the missing skill. Reading a link grants no
permission to run the command.

Translate Kit's `/name` examples when recommending a command. Keep arguments
and caller restrictions intact.

- Claude Code uses `/kit:name`. Codex uses `$kit:name`.
- Pi uses `/name` for registered commands and `/skill:name` for skills without
  a command, including `/skill:state-machine`. Keep hyphens in aliases such as
  `/autoresearch-<protocol>` even if upstream examples use underscores.
- Pi's `/grill-me` selects challenge mode. Elsewhere request challenge mode
  with `/kit:plan-with-me` or `$kit:plan-with-me`.

## Authority and handoffs

Shared source files are reference material; this contract takes
precedence over host-specific execution procedures in linked upstream material.
Never change host permissions, memory configuration, model credentials or approval
policy to make a workflow run. A skill cannot promise unattended execution after
the current host session ends.

For task operations, load the [GitHub issue contract](../../skills/shared/PLAN-HANDOFF.md).
Ordinary issues default to `ai-ready`, regardless of author; planning publishes it last.
Preserve undispatched owner tasks, explicit pauses, incomplete planning, native dependencies and live ownership.
Legacy task-store writes, leases and scheduler instructions in older references are
superseded.

Explicit invocation authorizes the documented default action within user scope.
Questions-only/read-only/no-write/no-commit/no-push restrictions propagate through
all handoffs. Product intent is distinct from proposals and current behavior.
GitHub Issues are the one executable backlog. Orbi owns automatic issue-to-PR
delivery; retained fix/apply modes keep their own accepted scope, coordinated
ownership, independent review and PR gates. Planning stops after publication. Never
fabricate completion, review, attribution or live qualification. Python 3 is needed
only for bundled helpers, not for a questions-only interview.

Use available independent review when required; if unavailable, state the missing
check rather than invent approval. A local commit, local integration, remote push,
release and deployment are separate outcomes. Preserve active work and paused jobs.
Report task, actual changes, checks, commit, next action and precise unresolved input.
