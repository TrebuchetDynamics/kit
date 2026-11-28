---
name: ladybird
description: "Read, capture or drive a web page with headless Ladybird."
---

# Ladybird

Apply the [shared Ponytail method](../../../skills/shared/PONYTAIL.md) within this workflow's scope.

Use the [ASD-STE100 and project language rules](../../../skills/shared/COMMUNICATION.md) for user-facing text.

Read the [host contract](../COMMON.md), then the
[host-neutral Ladybird workflow](../../../skills/ladybird/SKILL.md). Load it on your
own when a task needs a rendered page: text after scripts run, a layout, a screenshot
or a WebDriver session. Run its commands with this host's terminal. When `ladybird` is
missing, ask the user to run `./install.sh --only ladybird` and do not install a browser
yourself. Report the mode, URL, window size and stderr errors with the result.
