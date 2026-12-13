# Publish an explicitly requested listing change

A request to publish this app's Google Play listing authorizes only the named
storefront changes. A request to test the skill, improve conversion, generate
all languages or make every creative decision leaves the pack local.

1. **Bind the target.** Verify the package ID against the app and publisher
   configuration. Identify the listing, current operator and any active edit
   before opening an edit. Read the project's publication procedure, locale
   approvals and recovery rules. Use existing authorized access. If multiple
   apps or destinations remain plausible, finish the drafts and resolve the
   target before writing remotely.
2. **Separate draft and live coverage.** Inventory Play's current languages,
   project-maintained languages and requested scope. Update the exact eligible
   live set with the project uploader. An offline locale inventory never grants
   permission to add or remove languages. Adding a translation needs explicit
   expansion scope and any required native review or owner setup. Report held
   locales with reasons. If the project requires an indivisible set, hold the
   entire edit on mismatch.
3. **Freeze the campaign.** Record the current listing text, video links and
   ordered image hashes for each locale and device group. Preserve recovery
   copies of replaced files and the exact proposed copy and images. Keep
   credentials, URLs with access tokens and receipts outside Git. Check the
   publisher actually selects each locale's artwork. A single shared manifest
   can silently replace localized captions with one language.
4. **Stage and inspect.** Recheck the baseline for drift. Use a listing-only
   edit. Preserve videos, unchanged image groups and fields outside scope.
   Compare staged text and ordered hashes to the frozen pack and validate the
   edit with Play. For compatible exports use the
   [snapshot comparison](checks.md#compare-a-listing-update). Discard only
   your own uncommitted edit on failure. Never clear another owner's work.
5. **Commit once.** Honor existing reviews. With the
   [Play edit API](https://developers.google.com/android-publisher/api-ref/rest/v3/edits/commit),
   select `ERROR_IF_IN_REVIEW` to avoid cancelling an active review. On a
   timeout or uncertain response, inspect fresh state before any retry.
6. **Read back independently.** Compare a fresh Play snapshot to the approved
   campaign and preserved fields. Record the package, locale list, changed
   groups, evidence path, validation, commit and readback outcomes. Report
   unresolved discrepancies without retrying a destructive replacement.
   Close your temporary readback edit even on success or verification failure.
   Public visibility, review completion and acquisition lift need separate
   evidence.

## Stop conditions

- “All languages” is a draft coverage target. A missing owner approval, a
  mismatched package or a conflicting edit stops the affected publication.
- A successful upload only proves staging. A clean local check cannot replace
  the remote comparison or the [Definition of Done](../../shared/DEFINITION-OF-DONE.md).
