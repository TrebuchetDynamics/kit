# Local checks and growth test

Save one UTF-8 JSON file per Play locale at the pack root, such as `en-US.json`.
Use relative paths and key localized alt text by the same paths.
Omit fields outside scope. A phone draft can look like this.

```json
{
  "title": "Loop Leaf: Plant Log",
  "short": "See which plants you watered this week",
  "full": "Track watering by plant. Open the weekly calendar to review your entries.",
  "icon": "art/icon.png",
  "feature": "art/week.png",
  "phone": ["en-US/week.png", "en-US/log.png"],
  "alt": {
    "art/icon.png": "A leaf inside a drop of water.",
    "art/week.png": "Seven leaves sprout from a trail of droplets.",
    "en-US/week.png": "The calendar shows the fern was watered on Tuesday.",
    "en-US/log.png": "A watering entry records the date and plant."
  }
}
```

Resolve [the checker](../scripts/check.py) from the installed skill. Run
`python3 -B <skill>/scripts/check.py <pack>`. Use `--copy-only` or `--images-only`
for a restricted run and `--locales ar es-419` for an explicit subset. Recheck
the full requested set after batching. Exit 1 means gaps. The offline
[locale snapshot](../locales.txt) uses Google's manual translation codes.
If Play adds or removes a code, reconcile against the live list and check
unrecognized locales separately. Preserve legacy project mappings explicitly.

The helper checks text presence, field limits and alt text coverage. With Pillow it also
decodes icons, feature graphics and phone files and checks dimensions and
formats. Without the helper or Pillow, do equivalent checks with available
tools and name anything unverified. Manually review any additional device sets.
A pass cannot establish translation quality, screenshot authenticity or Play
acceptance.

Keep a short report beside the drafts. Include source evidence, baseline,
asset origins, locale coverage by field and device, and any outstanding review.
Count shared assets once and show which locales use them.

## Choose one test

Use [Play's acquisition definitions](https://support.google.com/googleplay/android-developer/answer/9859173?hl=en).
Record dates, locale, traffic source and available denominators. Separate
listing visitors from install clicks and completed new-user acquisitions.
A click alone cannot establish a download. Never divide store-wide installs
by listing-only visitors.

- For weak discovery, propose one search-intent change and compare visitors
  from the same source and market over comparable periods. Flag seasonality,
  campaigns and release changes. A before/after comparison shows association.
- For weak conversion or missing data, keep the current listing as control
  and propose testing just the first screenshot against the new one. Select
  an available conversion metric and check completed acquisitions and retention
  separately. Without a baseline, specify what to collect first.

State the hypothesis, one changed variable, primary measure and guardrail.
Keep the control if evidence is inconclusive or retention deteriorates.
