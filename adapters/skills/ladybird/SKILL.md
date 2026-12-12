---
name: ladybird
description: "Read, capture or drive a page in headless Ladybird."
---

# Ladybird

Apply the [Ponytail method](../../../skills/shared/PONYTAIL.md) within scope and the
[communication rules](../../../skills/shared/COMMUNICATION.md) to user-facing text.

Read the [host contract](../COMMON.md), then the
[host-neutral Ladybird workflow](../../../skills/ladybird/SKILL.md). Load it on your
own when a task needs a rendered page: text after scripts run, a layout, a screenshot
or a WebDriver session. Run its commands with this host's terminal. When `ladybird` is
missing, ask the user to run `./install.sh --only ladybird` and do not install a browser
yourself. Report the mode, URL, window size and stderr errors with the result.
