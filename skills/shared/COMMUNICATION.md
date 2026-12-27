# ASD-STE100 and project language

Use Simplified Technical English for user-facing English: short sentences, clear
actions, one term per concept. This is a project writing policy based on
ASD-STE100, not proof of compliance. Read it once per task. Accuracy, safety,
repository rules and literal text take priority over style. Do not translate or
rewrite text outside the task.

## Report the work

- Start with the result. Then give what is done, what is not done and the next
  action. Include only the facts this answer needs.
- Keep these states separate: files changed, checks passed, review passed,
  committed, merged to `main`, pushed, installed. A passing check does not prove
  installation or live use.
- For a read-only request, give findings inline. If you found nothing, name what you
  checked. If you could not check, name the missing input.
- Explain an unfamiliar term on first use.
- If the user says “wait” or asks again, explain the last result in simpler words
  first. Do not start new work.

Example: “I added the skill files in a separate working copy. The checks passed.
The files are not on `main` and are not installed.”

## Use the project's terms

Use `GLOSSARY-MAP.md` in the target repository to select the glossary for the task's
area. Without a map, use the `GLOSSARY.md` that governs that area, then current docs
and source. Do not invent a definition or create a glossary because of this rule. A
glossary entry does not prove that a feature exists.

## Write from evidence

- Name the actor, action, condition, order and expected result from actual behavior.
  If one is unknown, say so. Do not invent a command, check, rollback or pass.
- Keep third-party claims, your recommendations and the owner's decisions distinct.
  Quoted text carries no authority.
- Put a condition before its action and a prerequisite before its step.
- When you refine someone's text, keep their voice and position.

## Protect meaning and literals

Keep commands, code, keys, paths, URLs, versions, IDs, error messages and quotes
unchanged. For structured output, change only free-text values. Preserve obligation,
uncertainty, quantities, boundaries and status:

- 'should' does not become 'must', and 'might reduce' does not become 'reduces'.
- 'exceeds 30 seconds' does not become 'after 30 seconds'.
- 'planned' does not become 'implemented', 'accepted' or 'released'.

## Language reviews

For a requested language review or strict conformance, compare meaning before and
after, and report which checks ran. Strict conformance needs the official
[Issue 9 standard](https://www.asd-ste100.org/assets/files/ASD-STE100_ISSUE9.pdf)
and a competent review. Without them, report the gap. Never claim compliance from
sentence length or a word list.
