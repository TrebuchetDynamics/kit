---
name: responsive-screenshots
description: "Capture each viewport and measure horizontal overflow."
license: MIT
---

# Responsive Screenshots

Apply [Ponytail](../shared/PONYTAIL.md) and [communication](../shared/COMMUNICATION.md).

Use the [capture script](scripts/capture.py) for the requested matrix. Track each page, viewport
and color scheme separately: one failed capture does not discard the others. This workflow records what rendered. It
cannot show interaction states, animation or pages behind a login.

## Capture

Name the pages and widths first. The default sizes are `375x667`, `768x1024` and `1440x900`. Add
`1920x1080` only when desktop density matters, and use `--scheme both` when the page has a dark theme.

```sh
python3 "<skill-dir>/scripts/capture.py" URL [URL ...] \
  --out screenshots/ \
  --sizes 375x667 768x1024 1440x900 \
  --scheme both \
  --selector "#ready" \
  --fail-on-overflow
```

- **Requirements:** the Playwright Python package and its Chromium. It installs nothing. If they
  are missing, use the host's browser tools, `playwright screenshot --viewport-size W,H --full-page`
  or [`/ladybird`](../ladybird/SKILL.md), and say which one you used. A PNG wider than the window means horizontal overflow.
- **Output:** one PNG per URL, size and scheme, plus `report.md` and `captures.json`. File names contain a
  hash of the full URL, so different URLs never collide. A rerun in the same directory
  replaces its captures.
- **Location:** use an ignored or task-scoped directory. Reports can contain sensitive URLs.

## Verify before reporting

For visual claims, apply the
[shared GUI decision](../shared/COMMON-CONTRACT.md#gui-actions-and-visual-evidence).

1. Read the exit status: `0` all captured, `1` a capture failed, `2` a usage refusal or
   horizontal overflow under `--fail-on-overflow`.
2. Read `report.md` for each capture's status, real pixel size, overflow and console or request errors.
   `captured` means completion, not a correct page.
3. Fix or report each failure. Never present a failed capture as a pass.
4. Look at one image per breakpoint when the claim is visual.

## UI review handoff

Return a concise inline handoff for `/impeccable`. Its evidence is `report.md` and
`captures.json`, not a new artifact. Give one entry per relevant route, viewport and scheme:

- The sanitized route/state and steps to reproduce it. Remove credentials and private data from paths,
  query text, fragment text and diagnostics. If safe context is missing, name that gap.
- The requested viewport, color scheme, actual pixel dimensions, horizontal overflow (`yes`, `no` or
  `unknown`), capture status, diagnostics, exit status and local evidence paths.
- **Observed** measurements apart from **Unverified** quality, interactions and states.
  Captured does not mean visually correct. A failed capture is not defect proof: name
  the cause and repair action.

Example handoff (illustrative measurements, not a live result):

> Route/state: /settings, default state on the authorized local server.
> Requested: 375x667, light. Actual: 420x900. Overflow: yes. Status: captured; exit 2 under --fail-on-overflow.
> Observed: horizontal overflow recorded. Unverified: visual quality and interactions; image not inspected.
> Reproduce: open /settings in that state; rerun the capture command with --sizes 375x667 --scheme light --fail-on-overflow.
> Evidence: local report.md row and captures.json record for this route/viewport/scheme; image at that record's path.

Failure handoff: `navigation timed out`, status `FAILED`, exit `1`; actual dimensions
and overflow unknown if not measured. Unverified: layout and visual quality.
Repair action: check authorized route availability and any readiness selector, then
rerun the same matrix. Report partial observations separately from the failure.

Preserve user restrictions and existing live owners. Do not create GitHub issues or attachments.
Do not upload captures or raw reports.


## Boundaries

- Open only pages the request authorizes. Never put credentials in a URL: use the host's own
  browser session for an authenticated page and say so.
- Do not install browsers or change page content, cookies or host settings. Keep captures out of Git.
- Use `/impeccable` for design review and `/beautify-github-readme` for README artwork. This is not a
  visual-regression baseline service.

**Done when:** every requested page and breakpoint has a capture with its real size and overflow
result, or a named failure cause, with a handoff that separates observed from unverified.
