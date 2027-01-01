# Adding and updating skills

Source: [portable adapters](../adapters/skills/COMMON.md), [Pi commands](../adapters/pi.mjs) and the
[Claude Code marketplace](../.claude-plugin/marketplace.json).

## Unsupported executor work

GitHub Issues are the only executable backlog and Orbi owns delivery. Preserve
existing branches, dirty changes and recovery evidence; reconcile still-needed
outcomes into GitHub Issues. See the [support boundary](github-native.md#support-boundary).

## Work on a repository task

Read README.md, AGENTS.md and the current GitHub issue, native dependencies and
linked PRs. GitHub owns executable scope, acceptance, checks and progress; existing
local task records are preserved migration evidence, not a second queue.

Select work within accepted scope, establish actual workspace/process ownership
and preserve unrelated changes. Use an isolated worktree when concurrent writing
needs it. Retained fix/apply modes keep their own scope and ownership/review/PR gates.

Make a scoped change, run affected acceptance checks and independent review, and
commit only attributable verified work. Use the issue/PR's actual evidence for
closure; a local commit is neither publication nor live acceptance. Honor caller
limits and human-only gates. No removed executor or task CLI is required.

## Add or update a skill

```text
skills/
  my-skill/
    SKILL.md
    references/   # optional
    scripts/      # optional
```

Every public skill entry must directly link to the
[shared Ponytail method](../skills/shared/PONYTAIL.md) and the
[shared writing rules](../skills/shared/COMMUNICATION.md). Apply both within the
skill's scope. Keep vendored protocols byte-exact behind local adapters, as in
[Impeccable](../skills/impeccable/SKILL.md); do not rewrite upstream pins to add policy.
`tests/test_ponytail_bundle.py` checks coverage and provenance.

Use a folder name of 1–32 lowercase letters, digits, hyphens, or underscores,
starting with a letter or digit. The folder determines the command name; keep
the skill's frontmatter `name` consistent with it (enforced for portable adapters).
A public skill reaches Claude Code, Codex, Pi and OpenCode through its
[portable adapter](#portable-hosts). Folders without `SKILL.md` are ignored.

Publish your skill changes, then refresh the installed hosts with
`./install.sh update` (see [installation](installation.md)). New commands are
discovered when a host session starts, not watched live.


### Skill style

Write a skill the way the pinned
[Writing For Agents](../skills/writing-for-agents/SKILL.md) reference teaches it
(mattpocock's `writing-for-agents`, formerly `writing-great-skills`). Load
`/writing-for-agents` for a real editing pass. The [skill standard](skill-standard.md)
is the review checklist and records where Kit differs from that reference; these
are the parts that decide review.

- **Pointer wording is the trigger.** The description and any always-loaded line name
  what the material is and the distinct branches that should reach it. One trigger per
  branch; drop synonyms that rename the same case.
- **Steps first, reference behind a pointer.** A reader of the skill follows an ordered
  sequence. Move material only some branches need into `references/` and keep a live
  link. Inline what every branch needs.
- **One meaning, one home.** State a rule once, in the file that owns it, and point at
  it from elsewhere. Do not cache what the environment shows (`package.json`, `--help`
  output, the directory layout).
- **State the positive target** and a completion criterion the agent can check. Keep a
  prohibition only as a guardrail that cannot be phrased positively.
- **Hunt no-ops.** A sentence the model already obeys costs tokens to say nothing.
  Delete the sentence, not just its words.
- **Prefer a leading word.** One pretrained token (_no-op_, _sprawl_, _pointer_) beats a
  spelled-out triad, and anchors the behaviour the same way every run.
- **Cut sprawl by disclosure, never by losing a contract.** Length alone is a smell, not
  a defect; a flat rule set on one topic can stay in-file. Keep every phrase a test,
  host or user relies on, and move text rather than restating it.

A documentation edit is not new authority. Read the skill, its adapter, its references
and the tests that read them before editing, and report lines removed with the checks
you ran.

## Review a design reference update

From a Kit checkout, validate the shipped pin, hashes, catalog and evidence offline:

```sh
python3 -B scripts/design_reference_refresh.py --check
```

To compare a deliberate VoltAgent pin, use a clean local checkout of
[awesome-design-md](https://github.com/VoltAgent/awesome-design-md) at the chosen
commit. Set `REVISION` to its full 40-character SHA, not a branch or tag. Choose a
new directory under an existing parent outside the source and Kit’s live library.

```sh
python3 -B scripts/design_reference_refresh.py --source ../awesome-design-md \
  --revision "$REVISION" --output ../design-review
```

The helper never fetches or promotes. It stages the root MIT `LICENSE` and eligible
Git blobs under `references/`. A non-MIT `license:` declaration excludes the whole
document. Compare `review.json` (also printed) with the current
[pin](../skills/shared/design-references/UPSTREAM.json). Review the notice, exclusions,
added, removed and changed slugs, and hashes. A shipped slug that becomes excluded
also appears in `removed`. Re-curate new and changed entries against the staged
lines and remove obsolete entries; `stale_evidence` lists changed and removed slugs.

Only promote through a normal PR after review. Update the approved files, `index.json`,
`UPSTREAM.json` and independent pins in `tests/test_design_catalog.py` together.
Keep `review.json` out of the library. Run `--check` and the affected tests again.

## Portable hosts

Claude Code, Codex, Pi and OpenCode load [portable adapters](../adapters/skills/COMMON.md).
Add or update the corresponding adapter and its local
references. The OpenCode installer generates one skill entry per adapter under
`~/.config/opencode/skills/`. Keep `disable-model-invocation: true` and set `allow_implicit_invocation: false`
in `agents/openai.yaml` unless the [skill standard](skill-standard.md) names an exception.
Pi commands are declared in [adapters/pi.mjs](../adapters/pi.mjs);
the Claude Code marketplace entry in `.claude-plugin/marketplace.json` lists the
adapters folder. Validate both
package metadata and command dispatch using [the cross-host checks](cross-host.md#behavior-and-verification).
Installing one host's package does not install another host's package.
