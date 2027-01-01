# Review a product screen

Start with the user's next decision. Apply only the checks that affect it.
For each proposed change, explain what becomes easier and how to check it.

## What does the user need to see?

- Compare the same task in an existing product flow or a real app you can
  inspect. Name the useful relationship. For example, putting the total next
  to “Place order” lets the buyer check the amount at the point of commitment.
- Use plain labels that predict the result. Replace “Let's go” with “Export
  transactions”. Cut helper text that repeats a field label. Keep constraints,
  consequences and recovery instructions that affect the decision.
- Question decorative colored left borders on every row. Use spacing and
  alignment to group content. Keep meaningful selection cues and pair color
  with a visible non-color cue.
- Reserve badges for exceptions that need attention. In a shipment list,
  highlight “Delayed”. If users compare all statuses, keep the routine ones
  as plain text.
- Review the simplified screen again. Try the task without the summary strip,
  repeated heading or extra filter. Keep what users need to find, compare or
  act on records.

## What happens when the user acts?

- **One destination.** Make the full row a single named link, including the
  whitespace. Show visible focus. Clicking the padding and pressing Enter on
  the focused link should each open the same record once.
- **Multiple actions.** Give the record link, checkbox and menu separate
  targets. Keep controls outside the link. Tab through them and verify that
  selecting a row or opening its menu never opens the record.
- **Dialogs.** Keep a subtask such as adding guests inline or move to another
  step in the same dialog. Avoid stacking modals. Going back should preserve
  the draft and return focus to the relevant control.

## What happens while data arrives?

- Reserve space for late images and content. On a slow load, check that a
  button under the pointer stays put when the image appears.
- If a list needs a skeleton, use one consistent placeholder pattern shaped
  like the final rows. Show an empty state only after a successful empty
  result. Check slow success, zero results and failure separately. A failed
  request needs a recovery path.
