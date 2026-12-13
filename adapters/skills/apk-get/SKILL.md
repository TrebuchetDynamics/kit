---
name: apk-get
description: "Build, verify and upload an ARM64 release APK."
disable-model-invocation: true
---

# APK Get

Apply the [shared Ponytail method](../../../skills/shared/PONYTAIL.md) and
[communication rules](../../../skills/shared/COMMUNICATION.md) within build-and-upload scope.

Read the [host contract](../COMMON.md), then follow the
[host-neutral APK Get workflow](../../../skills/apk-get/SKILL.md).
Resolve its verification script from that workflow's directory.
Resolve the installed `s3upload` only for an authorized upload.
