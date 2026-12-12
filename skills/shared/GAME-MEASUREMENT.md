# Measure a running game

Kit-owned procedure shared by `/game-review` and `/sakurai`. It measures a web build
so that a review can rest on Observed results, not only on reading.

Use this procedure only when the user supplies a web build that runs in a browser
(a URL, `http://localhost:PORT` or a local HTML file) and a review claim can be
checked by a measurement.

Use `/ladybird` for the measurements and `/responsive-screenshots` for HUD and
menu captures at phone and desktop widths. Apply the
[shared GUI decision](COMMON-CONTRACT.md#gui-actions-and-visual-evidence).
Capture-only permission does not let you send input. Do not install a browser or
other tool, and do not build or start the game unless the user asks.

| Question | Measurement |
| --- | --- |
| Does the game keep a steady frame rate? | Collect `requestAnimationFrame` timestamps for a few seconds through a WebDriver script; report the frame count, median and 95th percentile frame time. |
| Does input respond at once? | Send a key or click with WebDriver actions, then read the game state or event time with a script. |
| Is the HUD and menu text large enough? | Read the computed font size, and take screenshots at the target widths. |
| What does a new player see first? | Take screenshots at 0, 30 and 180 seconds with `--screenshot-delay`. |
| How fast is a retry? | Cause a failure state, then time the path to playable again. |

Label each result **Observed** and give the tool, URL, viewport and source
revision. State these limits in the review:

- The input time goes from the scripted event to the game's handler or state,
  not to the screen.
- Headless frame times show script stalls and long frames. They do not predict
  performance on the player's hardware.
- A screenshot shows one moment. It does not show animation or game feel.

For a native or console build, use only the video, frame counts or logs that the
user supplies.
