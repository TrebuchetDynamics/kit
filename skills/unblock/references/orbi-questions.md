# Answer an Orbi question

**Orbi questions.** For `open_question`, read the latest trusted question,
full options and their effects, including any later answer or rejection.
Leave contract edits to Orbi. A pending answer needs readback, not a duplicate.
For an authorized `amend_requeue` choice, put this marker on its own line in the
trusted decision comment (a plain comment is ignored). Use the exact ID,
option label and actual authenticated login. Encode the values as JSON.

`<!-- orbi:answer:v1 {"q":"<id>","action":"accept","value":"<option label>","by":"<login>"} -->`

For an authorized confirmation use JSON `true`. For text use the actual
answer. Check the resulting action before sending any marker. Only automate
in-scope amendments. Cancellation, PR closure, branch deletion and human
attestations require separate authority. On timeout read back before retrying.
Verify the comment and matching success receipt, amended contract and actual
transition. Until then do not requeue by hand, claim, push, hand off, close
or merge this delivery. On rejection resolve its cause before answering again.
