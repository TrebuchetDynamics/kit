# Claude Code, Codex and Pi host contract

Run the workflow in the current session with this host's own file, terminal, search, question and
delegation tools. Read repository instructions and the user's scope first. Apply the
[shared Ponytail method](../../skills/shared/PONYTAIL.md) and
[communication rules](../../skills/shared/COMMUNICATION.md).

For an authorized GUI action or a visual claim, read the
[shared GUI decision](../../skills/shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
This applies even when Ponytail is off.

Before repository probes, select the mode in the
[source freshness and ownership contract](../../skills/shared/COMMON-CONTRACT.md#source-freshness-and-delivery-ownership).
Only standalone writable Plan With Me / Plan For Me also apply
[planner freshness](../../skills/shared/PLANNER-FRESHNESS.md#standalone-planner-freshness) before code
analysis; this is not a sync on skill loading.

## Load one workflow

Use instructions the host already supplied. Load only the selected workflow and the references its
current branch needs. Resolve each link from the file that contains it. For a named command, use
host-discovered skill metadata or an explicit file link.
Do not infer `skills/<command>/SKILL.md` from the command name. If neither exists, name the missing
skill. Reading a link grants no permission to run the command.

Translate Kit's `/name` examples when you recommend a command, and keep the arguments:

- Claude Code uses `/kit:name`. Codex uses `$kit:name`.
- Pi uses `/name` for registered commands and `/skill:name` for the others, such as
  `/skill:state-machine`. Aliases use hyphens: `/autoresearch-<protocol>`.
- Pi's `/grill-me` selects challenge mode. Elsewhere use `/kit:plan-with-me` or
  `$kit:plan-with-me` and ask for challenge mode.

## Authority and handoffs

- Explicit invocation authorizes the documented default action within the user's scope.
  Read-only, questions-only, no-write, no-commit and no-push limits propagate through every handoff.
- This contract wins over host-specific steps in linked upstream material. Never change host
  permissions, memory configuration, model credentials or approval policy to make a workflow run. No other agent runtime,
  gateway or scheduler is required.
- GitHub Issues are the one executable backlog and Orbi owns issue-to-PR delivery. For task
  operations load the [GitHub issue contract](../../skills/shared/PLAN-HANDOFF.md). Planning stops
  after publication. Fix and apply modes keep their own scope, ownership, review and PR gates.
- Ordinary issues default to `ai-ready`. Preserve owner tasks, pauses, incomplete planning, native
  dependencies and live ownership.
- Never fabricate completion, review, attribution or live qualification. If independent review is
  required and unavailable, name the missing check.
- Commit, merge, push, release and deployment are separate outcomes. A skill cannot continue after
  the host session ends.
