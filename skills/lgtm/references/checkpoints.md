# Approval checkpoints

## Examples

- One clear planning recommendation: retain logs for 30 days. `yes`: accept that
  choice and continue planning, without implementation or another confirmation.
- Latest round: six planning questions, each with one clear recommended answer.
  `yes`: accept the recommended batch and continue planning, not implementation.
- Named retention and access choices with clear recommendations. `lgtm`: settle
  both choices and continue planning; no request to say “both” or “all”.
- Standalone plan ready. `lgtm`: accept the plan, save the authorized planning
  artifacts, then stop; acceptance is not an instruction to implement.
- Accepted plan. `implement this plan`: enter the authorized execution workflow
  under repository checks, ownership and delivery limits.
- Earlier request: implement, commit and push. Latest update: patch/tests ready.
  `lgtm`: finish the already-authorized implementation, commit and push; reuse
  matching passing checks, with no new permission round.
- Earlier implementation permission, then standalone planning. Plan is ready.
  `lgtm`: finish planning only; earlier unrelated permission does not widen it.
- Continuing no-write and no-push limits, despite a recommended patch and delivery.
  `lgtm`: discuss only, with no file/GitHub writes, commit or push. Name the held
  operation; a later explicit scope change is needed before acting.
- Completed work with nothing authorized left. `lgtm`: acknowledge once and stop.
- Session todo list: 2 of 5 done; open items are an authorized patch, its tests, and
  push under a continuing no-push limit. Latest checkpoint: completed audit report.
  `lgtm`: finish the authorized patch, run its tests, and mark each done only after
  its check passes; leave push open and report “Push blocked: continuing no-push
  limit; explicit scope change required” once, while continuing independent
  authorized items.
- Unambiguous four-item cleanup batch in an implementation workflow after a
  completed read-only audit. `lgtm`: verify and implement all supported items,
  then run relevant checks. A continuing “do not edit” limit would still bind.
- Equivalent internal test helpers within authorized implementation. `lgtm`:
  choose the safe reversible default and continue; no owner interview.
- Retention has a clear recommendation; access offers two options with no
  recommendation. `lgtm`: accept retention and ask only about access.
- Round 1 is settled. Round 2 recommends at least $5 in settled paper profit per
  scheduled 24 hours before modeled rebates, with drawdown at most $50; and one
  fixed 72-hour test with no extension, at least 200 settled market windows with
  fills across at least 24 distinct UTC hours, and a 95% interval lower bound
  above zero for pre-rebate profit per filled share. `lgtm`: accept both exactly
  as stated and continue evaluation planning. Do not ask “Does your LGTM cover
  both?” or start the bot. Keep Round 1 settled.
- Latest update: “tests are running” for accepted implementation. `lgtm`: continue
  that work and reuse running checks; do not launch another worker.
- Exact tested revision and deployment target proposed in an authorized delivery
  workflow, with effects explained. `lgtm`: perform and verify that deployment
  only within existing limits and host gates.
