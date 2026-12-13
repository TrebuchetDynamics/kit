# Document scaffold and ownership

Use this reference when bootstrapping docs, assigning a new document role, or
resolving overlapping documentation. A small wording/link repair needs no scaffold pass.

## Choose the smallest useful structure

Inventory existing document paths and sections before creating anything. Reuse an
equivalent owner regardless of its filename. One document may cover several roles
in a small repository; split only when content, audience or navigation warrants it.
Do not rename existing docs to match the examples or generate empty template files.
Questions belong in the existing intent owner or affected GitHub Issue, not a
new mandatory local tracker.

For new substantial documents, start with a short purpose/scope sentence and links
to related owners. Use the section outlines below as prompts, not mandatory empty
headings. Fill them with repository evidence and accepted intent; label real unknowns.
Keep a fact in one authoritative place and link to it elsewhere. Preserve existing
requirement and task IDs. Read project instructions; this scaffold does not authorize
creating or rewriting AGENTS.md or changing repository policy.

## Baseline role templates

| Role / example path | Useful sections | Ownership boundary |
| --- | --- | --- |
| README.md | Purpose; quickstart; usage; tests; documentation links | Entry point, not a copy of every guide |
| docs/product/requirements.md | Users/problem; goals; scope/non-goals; constraints; acceptance; open questions | Accepted intent; distinguish proposals |
| docs/engineering/architecture.md | Current system map; components; boundaries; data flow; source references | Implemented structure; label planned extensions separately |
| docs/engineering/spec.md | Planned behavior; interfaces/data; failures; security; migration/rollout; requirement links | Change contract; link to current architecture instead of duplicating it |
| docs/engineering/test-plan.md | Risks; acceptance checks; environments; existing/planned tests; coverage gaps | Required verification and actual evidence are distinct |
| docs/operations/runbook.md | Prerequisites; run/health; diagnosis; recovery/rollback; backup limits | Supported operational procedures; no invented recovery guarantees |
| CHANGELOG.md | Notable changes grouped by actual version/release convention | Implemented/released changes, not proposed work or audit diaries |

### Optional role manifest

A repository may record its role mapping in `docs/roles.json` so coverage and
integrity are checked by the bundled `scripts/docs.py`, not only by reading:

```json
{"version": 1, "roles": {
  "readme": {"status": "maintained", "path": "README.md", "covers": ["src"], "verified_at": "fb2798f"},
  "architecture": {"status": "maintained", "path": "docs/design.md#current-system"},
  "runbook": {"status": "not_applicable", "reason": "No deployed service."}
}}
```

Statuses are the role outcomes reported by the parent skill. Heading anchors are
allocated in document order and remain unique even when a heading already ends in
a numeric suffix: `Repeat`, `Repeat-1`, `Repeat` yields `repeat`, `repeat-1`,
`repeat-2`. Explicit HTML anchors remain separate link targets.

Mapped roles need a
repository-relative `path` (optionally `#anchor`); not-applicable roles need a
`reason` and no path. `covers` lists source paths the role documents and
`verified_at` the commit at which it was last verified. Run `python3 -B <skill-dir>/scripts/docs.py validate <repo>`
for shape and `python3 -B <skill-dir>/scripts/docs.py check <repo>` to also check mapped documents and anchors,
local and reference-style links, `python`/`python3`/`sh`/`bash`/`node` script paths in
inline code (including after a relative `cd`), covered paths and
unmapped baseline roles (the selected
[profile](#repository-type-profiles)'s, otherwise README, PRD, architecture, spec,
test-plan, runbook and CHANGELOG). Both are read-only, never fetch URLs and report `no manifest` when none
exists. Create a manifest only when the repository adopts one; never to fill a gap.

`python3 -B <skill-dir>/scripts/docs.py stale <repo>` lists roles whose `covers` paths changed in commits after
their `verified_at` commit, and reports a missing, unknown or non-ancestor commit as
unverifiable rather than fresh. Use it to scope a Maintain pass; after actually
verifying a role, set its `verified_at` to the commit you verified against. It reads
Git history only and ignores inherited `GIT_*` overrides.

### Repository-type profiles

A manifest may set `"profile"` to choose which roles `check` treats as baseline, so
applicability is not re-decided on every pass. Without a profile the baseline is the
service set. A profile names roles that must be mapped or recorded as not applicable;
it never requires an empty document, and other roles stay conditional. Choose the
profile that matches what the repository ships; `python3 -B <skill-dir>/scripts/docs.py profiles` prints this table.

| Profile | Ships | Baseline roles |
| --- | --- | --- |
| `service` | A deployed service or API | `readme`, `prd`, `architecture`, `spec`, `test-plan`, `runbook`, `changelog` |
| `library` | A package other code imports | `readme`, `reference`, `architecture`, `test-plan`, `changelog` |
| `cli-plugin` | A command-line tool, plugin or skill bundle | `readme`, `reference`, `install-upgrade`, `troubleshooting`, `architecture`, `test-plan`, `changelog` |
| `application` | An end-user web, mobile or desktop app | `readme`, `prd`, `architecture`, `spec`, `test-plan`, `user-guide`, `troubleshooting`, `changelog` |
| `infrastructure` | Deployment, provisioning or platform configuration | `readme`, `architecture`, `runbook`, `test-plan`, `changelog` |

Roles beyond the baseline table above:

| Role | Useful sections | Ownership boundary |
| --- | --- | --- |
| `reference` | Commands, options, configuration keys, environment variables, exit codes | Exact current interface; generate from source and check drift where possible |
| `install-upgrade` | Supported platforms; install; upgrade/migration; compatibility; removal | Supported procedures only; README keeps the shortest path |
| `troubleshooting` | Symptom; likely cause; check; fix; when to escalate | User-side diagnosis; operator recovery stays in the runbook |
| `user-guide` | Tasks; examples; limitations | User journeys beyond the README quickstart |
| `glossary` | Term; meaning; not-to-be-confused-with; source | Project language shared by docs and planning (for example CONTEXT.md) |

Architecture and spec may share a file with explicit Current and Planned sections.
Link source paths/symbols for structural claims and task IDs for proposed changes.
Do not rewrite accepted requirements merely to match incomplete implementation.

Recorded branch evidence, an accepted design or an approved isolated artifact proves
neither canonical inclusion nor deployment. Check current source, manifests, schema
inputs, generators and drift-check entrypoints; add a missing inclusion prerequisite
to the existing owning task rather than fabricating files or a parallel plan. Keep
Proposed designs Proposed with a source-inspection notice. Withdraw unsupported
recovery recipes in place with a dated notice linking the correction or gap. Derive
guard commands from current manifests, not guessed script names.

## Work queue and coordination

GitHub Issues own executable work. Follow [Plan Handoff](../../shared/PLAN-HANDOFF.md)
for complete issue contracts, native `blockedBy` relationships and `ai-epic`
coordination. Read back the entire planning batch before publishing `ai-ready`.
All authors receive the same default; unfinished planning retains `ai-planning`.

Do not initialize a local task store, create placeholder tasks, or require a
local-main commit to publish issues. Preserve existing legacy records and recovery
state under [legacy record preservation](pruning.md); do not convert
or prune them as a side effect of document scaffolding. Audit/read-only and docs-only
requests publish no issues. If GitHub is unavailable, report complete proposals as
UNSAVED instead of creating a second executable queue.

Issue publication is not pickup, a merged PR or live qualification. Keep progress
and completion evidence on GitHub; use repository documents for current intent
and operating guidance, not duplicate task history.

## Conditional documents

Create these only when the trigger applies and substantive supported content exists.
Otherwise link an existing equivalent or record why the role is not applicable.

| Role / example | Trigger | Useful sections |
| --- | --- | --- |
| CONTRIBUTING.md | A contributor workflow needs more detail than README | Development setup; relevant checks; contribution/review process |
| SECURITY.md | Public project needs vulnerability-reporting guidance | Verified reporting channel; disclosure process; supported-version policy if established |
| Threat model | Meaningful trust boundaries, authentication or sensitive data | Assets; trust boundaries; threats; existing mitigations; open risks |
| DESIGN.md | UI consistency needs a shared reference | Visual language; components; interaction/accessibility rules; existing design sources |
| User guide | User journeys exceed README quickstart | Tasks; examples; limitations; troubleshooting |
| API/event contracts | Owned interfaces have consumers | Operations/messages; schemas; auth; errors; compatibility; generated-source authority |
| Data lifecycle guide | Persistent data needs explicit lifecycle rules | Storage; migrations; retention/deletion; backup/restore; established limits |
| Release guide | Packaging/distribution needs repeatable instructions | Build/check/package; versioning; publication; rollback; required authority |
| ADRs | Significant hard-to-reverse architectural decision | Status; context; options; decision; consequences; supersession links |

Do not invent a security contact, support promise, retention period, release history,
or accepted ADR. Record missing decisions without presenting recommendations as policy.
OpenAPI covers owned HTTP APIs; document event/WebSocket payloads separately when needed.
Installation, compatibility, dependencies, updates and removal may warrant separate
guides in plugin/tooling projects. Reuse existing guides before adding another layer.

## Updating specialized documents

ADRs cover significant hard-to-reverse choices, not routine edits/interview answers.
Check current numbering; otherwise use unique zero-padded IDs and Proposed/Accepted/
Rejected/Superseded statuses. Accepted requires approval. Preserve history; accepted
replacement gets a new ADR and reciprocal supersession links. Do not backdate.

OpenAPI applies to owned HTTP APIs, not CLI/library/third-party placeholders. Identify
schema/code/generated authority; change input only within scope. When handlers or a
service are retired, keep the task's original criteria, cite immutable history and
defer it absent an accepted surviving contract; deletion is not met. Preserve supported
versions/layouts/authentication/compatibility; report source changes outside scope.

Bind service/revision/freshness and source versus deployed qualification. WebSocket
contracts need post-upgrade messages, not only OpenAPI routes. Preserve actual wire
semantics; label examples/gaps and omit secrets.

For storage plans, reuse existing gates. Include metric units and decoding
dependencies. Distinguish plans and offline checks from authorized remote
recovery, activation and verified capacity changes.

For whole-service claims, verify every supported combination on the named
target and interval. Fixtures, a quiet log or a readiness probe alone cannot
establish coverage. Tests name observable outcomes and distinguish
run/existing/planned automation. Runbooks give prerequisites/action/signal/recovery
limits and destructive boundaries. Do not invent production or supported recovery.

CHANGELOG records implemented/released changes, not proposals or routine doc churn.

## Navigation and maintenance

README links to the relevant owners. Add a docs index only when it improves navigation;
do not add one merely because a docs directory exists. Check links/anchors, documented
commands, task references and contradictory current/planned claims. When moving a fact,
update incoming links and preserve decision history. Keep unchanged files byte-identical:
an audit occurrence alone does not justify new timestamps, archive notes or tasks.

Report role-to-path mappings, including combined sections, and actual checks/gaps.
This is a documentation scaffold, not permission to implement features, execute
operational procedures, install tools, commit, push or change schedules.
