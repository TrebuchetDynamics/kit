---
name: genjutsu
description: "Design UI motion and its reduced-motion alternative."
license: MIT
---

# Genjutsu

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and
[communication rules](../shared/COMMUNICATION.md). Load the playbooks only
when the user selects `/genjutsu`.

1. **Ground.** Identify the triggering action, the state change it communicates
   and the current stack. Default to a brief. Resolve permission to edit
   before adapting a playbook's implementation steps.
   Keep the project's branding, tokens, framework and motion constraints. Use the
   upstream playbooks as reference; Kit owns permissions, planning and delivery.
2. **Select.** Read [cast](upstream/skills/cast/PROTOCOL.md) for existing UI motion,
   or [paint](upstream/skills/paint/PROTOCOL.md) for an explicitly requested new
   direction. Read [bunshin](upstream/skills/bunshin/PROTOCOL.md) only for an explicitly
   requested or accepted whole-site team workflow with a real delegation tool.
   Otherwise, use the single-session playbook that fits and report the limitation.
3. **Load.** Start with [motion principles](upstream/skills/_jutsu/motion-principles/PROTOCOL.md).
   For a module named by the playbook, read its `PROTOCOL.md` under
   `upstream/skills/_jutsu/<module>/` and only its relevant references. Read the
   UI/UX data only for the design question at hand. Resolve paths from this skill;
   skip upstream shell loaders, automation, installs and host-specific tool calls.
   UI/UX data comes from Kit's [UI/UX Pro Max skill](../ui-ux-pro-max/SKILL.md):
   treat upstream `load_skill ui-ux-pro-max`, `../ui-ux-pro-max/SKILL.md` and
   `$SKILL_BASE/ui-ux-pro-max/...` as pointers to that skill, not to a local module.
   From the project root, run `python3 -B "<kit>/skills/ui-ux-pro-max/upstream/scripts/search.py"`
   with `<kit>` set to the absolute Kit install path. Follow the shared skill's
   search contract when it differs from the playbook's (high density, for example,
   can change the proposed layout). If Python 3 is unavailable, ask for it and report
   that the lookup did not run. Kit does not ship the
   `design-audit/scripts/audit.py … --group tells` script: review the work against
   [tells](upstream/skills/_jutsu/tells/PROTOCOL.md) and report that gate as
   "manual, audit script not shipped", never as passed by the script. Omit upstream's
   closing feedback link (it carries host and model details); Kit owns the report.
4. **Apply.** Return a motion brief by default: trigger, start and end states,
   timing, interruption behavior and reduced-motion treatment. For an authorized
   edit, use the existing stack and verify the interaction and reduced-motion state.
   When the selected workflow calls for delegation, translate only the authorized
   roles into tasks for the host's existing tools; the upstream role scripts are
   not shipped. Give each child a fresh context, scope, completion criterion, and
   read-only or explicit write limits. Preserve checkout ownership and required
   review; do not install a host extension to gain delegation or visual evidence.

[Source pin and hashes](UPSTREAM.json) · [Genjutsu MIT](upstream/LICENSE) ·
[UI/UX Pro Max MIT](upstream/skills/_jutsu/ui-ux-pro-max/LICENSE-upstream.txt) ·
[shared UI/UX Pro Max MIT](../ui-ux-pro-max/upstream/LICENSE).

## Boundaries

- `/impeccable` remains the default for unnamed UI work; `/motion-graphics` builds
  seekable timeline artifacts rather than app interactions.
- If the request is planning, stop at the brief or the authorized `/plan-for-me`
  GitHub Issue handoff. Do not let an upstream build stage start implementation.
- Briefs without UI/UX lookups need no runtime. For edits, use the project's existing
  checks and the host's available preview tools. Report missing tools or fonts, the
  repair, and the visual checks you could not run. Do not claim real-device performance.

**Done when:** each requested interaction has a trigger, start and end states,
and a reduced-motion treatment. Name the selected playbook and separate verified
behavior from proposed motion and unmet checks.
