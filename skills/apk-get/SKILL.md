---
name: apk-get
description: "Build, verify and upload an ARM64 release APK."
license: MIT
---

# APK Get

Apply the [shared Ponytail method](../shared/PONYTAIL.md) and
[communication rules](../shared/COMMUNICATION.md) within the requested limits.
Choose the first matching route.

- **Read-only or discovery only.** Stop after step 1. Report the app, candidates
  or missing target. Skip dependency restoration, builds and uploads.
- **No upload or no network.** For a build, stop after step 2. Use only local
  dependencies when offline and report any missing prerequisite.
- **Default.** Restore dependencies as needed, build the existing app for
  `arm64-v8a` only, then upload the verified release with the installed `s3upload`.

Preserve user changes. No source rewrites, global SDK installs, new keystores,
credential disclosure, storage reconfiguration, app-store publication, device
installs or Git delivery.

## 1. Select the application

`/apk-get` needs no arguments: find the app in the current repository. Read
instructions and inspect status without refreshing the index. Honor explicit
app, flavor and entrypoint choices. Inspect tracked and nonignored manifests,
excluding vendored dependencies, caches, build output and linked worktrees.

- Flutter: inspect `pubspec.yaml`, Android application target and entrypoint;
  exclude Dart libraries and Flutter plugins.
- React Native: require `react-native` in `package.json` plus an Android application
  module; inspect Gradle/workspace scripts. React web alone is unsupported.
- No app: report **no supported Android app found**, without scaffolding one.
- Multiple apps without a default: list discovered names/locations and ask which;
  do not require the user to supply a literal path.
- Expo without native Android files: use an existing documented local APK workflow
  only. Ask before prebuild/native generation; do not start a remote EAS build.

## 2. Build and verify

Read the [build and verification procedure](BUILD.md) before running build commands.
Use the discovered app and its existing release/flavor/signing configuration.
Verify the matching APK with the bundled ABI checker. A build command or filename
alone does not prove ARM64-only output. Do not upload debug, multi-ABI, AAB, stale
or unverifiable artifacts. Keep unsigned release artifacts clearly labeled.

## 3. Upload with s3upload

After successful build and ABI verification, check `command -v s3upload` and
`s3upload help`. Use the installed tool and its existing configured destination,
not an AWS CLI substitute. Do not reinstall it or inspect configuration secrets.
Run one upload of the verified APK's absolute path:

```sh
s3upload "$APK"
```

Use `--expires DURATION` for a requested lifetime (`48 hours` becomes `48h`);
otherwise use its 24-hour default. Add `--no-shorten` when the user forbids
third-party shortening or requests the original URL. Do not upload any keystore,
credentials, logs, another app or an artifact left by a failed build. No listing,
deletion, alternate uploader or storage configuration follows from this command.

If the tool/config is missing or upload fails, report **build succeeded; upload
failed/blocked**, retain the local APK path, and state the exact cause. Never
invent a link or claim remote delivery from local build success.

On success return filename, size, link expiry and reported deletion window, plus
build/ABI/signing evidence. Distinguish link expiry from approximate lifecycle
deletion; disclose an unreported window. The download URL is a bearer secret:
return it only to the requesting user, never commit or post it elsewhere.
The final line contains **only the raw URL returned by s3upload**.

## Boundaries

- Not for iOS builds, store uploads or signing setup; use the project's own release documentation for those.
- Not a general Android setup tool: an app that will not build is reported, not repaired by rewriting its build files.

**Done when:** discovery identifies the app or explains why selection is open.
For a build, report the verified ARM64 release, signing status and checks.
For a local result, give the path and upload restriction. For an upload,
include the returned link and expiry. Name any failed stage separately.
