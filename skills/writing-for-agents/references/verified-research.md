# Verified research

1. **Scope.** Respect offline, private and no-download requests. Skip routes that
   can write files on a read-only request, including caches and scratch files.
   Use only public search terms and keep private context local. Only when the
   caller permits public search and a permitted route exists, hand off the narrow
   question explicitly to [Wigolo](../../wigolo/SKILL.md): `/wigolo` in Pi,
   `/kit:wigolo` in Claude Code or `$kit:wigolo` in Codex. Keep applicable
   Context7 requirements; Wigolo does not replace them.
2. **Verify.** Check primary sources such as official docs or pinned upstream code.
   Search snippets are leads, not proof. Cite the URL and date or revision for each
   material claim. Compare relevant alternatives and state the evidence limitations.
3. **Report the gap.** If the search is partial or unavailable, name the unverified claim and missing evidence.
   Use permitted sources already available. Qualify or defer advice that still lacks support.
