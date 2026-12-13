---
name: apk-get
description: "Build, verify and upload an ARM64 release APK."
disable-model-invocation: true
---

# APK Get

Read the [host contract](../COMMON.md), then follow the
[host-neutral APK Get workflow](../../../skills/apk-get/SKILL.md).
Resolve its verification script from that workflow's directory.
Resolve the installed `s3upload` only for an authorized upload.

Apply [Ponytail](../../../skills/shared/PONYTAIL.md) within scope and [communication rules](../../../skills/shared/COMMUNICATION.md) to replies.
