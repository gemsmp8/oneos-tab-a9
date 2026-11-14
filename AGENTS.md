# AGENTS.md

Instructions for AI coding agents (Claude Code, Codex, Cursor, Copilot and others) working in
this repository. Read this file before you change anything. Keep it up to date when you
change the build, the layout or the rules below.

## 1. What this project is

OneOS runs a second Android system next to Samsung One UI on a rooted device, and switches
back to One UI. This repository is a port of OneOS (upstream: fahadalijaved/OneOS) to the
Samsung Galaxy Tab A9 Wi-Fi, model SM-X110, codename `gta9wifi`, chip MediaTek MT8781V/NA,
on One UI 8 (Android 16, SDK 36).

The work has three parts:

- **An Android app** (`app-android/`) that checks the device, explains what is wrong, and
  drives setup and switching. It is Kotlin with XML views, built with Gradle.
- **Root scripts** (`app-android/app/src/full/assets/root/`, plus `scripts/`) that run as root
  on the device. They prepare a stage directory, check it, mount it, start the guest, and
  return. They are POSIX `sh`, and they must stay that way (see section 7).
- **Overlays, patches and native helpers** (`switcher/`) that get copied into the guest
  system. These are Java, smali, C and C++ compiled or patched into images.

Nothing in this repository is a system image. Images are downloaded by the user, and the app
accepts only `.img.gz` files.

## 2. Hard rules (never break these)

1. **Never commit or push secrets.** The GitHub PAT lives in
   `~/.gradle/gradle.properties` as `gpr.usr` and `gpr.key`. Pass it to builds only through
   environment variables (`GH_PACKAGES_USER`, `GH_PACKAGES_TOKEN`). Do not write it into
   any file in this repository, any log, any commit message or any PR body. Do not print it.
2. **Never send personal details to outside services.** That includes the owner's email
   address and local paths such as `C:\Users\<name>`. Do not put them in commit messages,
   issue text, release notes, User-Agent headers or URLs.
3. **Do not touch the device without explicit permission for that step.** Reading properties
   with `adb shell getprop` is fine. Starting the guest, running `guest_prepare.sh` or
   `guest_start.sh`, activating a system, flashing, unlocking a bootloader, wiping data, or
   pushing images to `/data/local/tmp` all need the owner's go-ahead for each step.
4. **Do not flash, unlock or modify boot images or bootloader state.** OneOS is designed to
   switch without flashing. If a change seems to need flashing, stop and ask.
5. **Do not push, publish or open pull requests** unless the owner asks in that message.
   Publishing is outward-facing and cannot be taken back.
6. **Do not create documentation nobody asked for.** Update `README.md`, `CREDITS.md` and
   this file when behaviour or rules change. Do not add new markdown files for summaries.
7. **Do not invent image sources, versions or device facts.** If you cannot verify a hash,
   a version or a build ID from a file or a command, say so.
8. **Keep changes small and reversible.** Edit the files you need, run the tests, and report
   what you changed in plain words.

## 3. Repository layout

```
app-android/                 Gradle project (Kotlin, Android Gradle Plugin)
  settings.gradle.kts        modules: :app, :guest, :core:model, :core:device,
                             :core:root, :core:safety
  app/                       the app
    src/main/                shared code for every edition (Kotlin, res, manifest)
    src/full/                the "full" edition: root scripts, overlays list, assets,
                             guest runtime, full-only UI (EditionHome, SetupProgress...)
    src/probe/               the probe edition (a smaller build that only reports)
  core/model/                pure Kotlin, no Android: profiles, gates, plain messages,
                             image rules, space rules, report builder, redactor.
                             Most logic and most tests live here.
  core/root/                 Kotlin that talks to root and reads stage/log state
  core/device/               device facts (model, chip, Android version)
  core/safety/               installd table and safety checks
  guest/                     the guest-side module
  packages/                  packaged guest pieces
  shared-guest-ui/           UI shared with the guest
scripts/                     build and patch scripts (Python and POSIX sh)
switcher/                    guest overlays, patches, native helpers, assets
  assets/                    guest_manager.apk, guest_vector.bundle
  native/                    C and C++ helpers (build.sh)
  overlays/, patches/        Java, smali and resource overlays
  README.md                  the switcher's own notes
```

When you need to know where a behaviour lives, grep for its user-visible text first. Most
text is in `app-android/app/src/*/res/values/strings*.xml` and in Kotlin files under
`core/model/src/main/kotlin/com/fahadali/oneos/core/model/`.

## 4. The device model you must understand

- **Profiles** (`core/model/.../Profiles.kt`) describe each supported device: model prefix,
  codename, chip, form factor, enabled flag and the list of systems it can run. The Tab A9
  profile is `tab-a9wifi`, model `SM-X110`, codename `gta9wifi`, chip `MT8781V/NA`, with
  OxygenOS 16 (`oxygenos16-cph2745`) as its system.
- **Chip strings must match exactly.** The root script refuses a switch if the chip string
  differs. `MT8781V` without `/NA` made the switch fail with "chip MT8781V/NA, profile ... is
  MT8781V". Always copy the chip string from a real device report.
- **Root script rows** (`oneos_root.sh`) must match the profile. Each profile needs:
  - a `profile_info` line (for example `tab-a9wifi) echo "SM-X110 gta9wifi MT8781V/NA bar"`),
  - a `profile_set` table row pairing the profile with its image (for example
    `"tab-a9wifi oxygenos16-cph2745") echo oxygen16`).
  If the app says "profile-... is not one this build prepares", the row is missing.
- **Image pairing:** each image pairs with a `PackageSet` (per-image overlay files with pinned
  hashes). A new image needs its own PackageSet before it can be used. Without it, the app
  will not offer the image.
- **SDK must match.** The guest's Android SDK must equal the host's SDK (36 on this tablet).
  Images built for SDK 37 cannot run here.
- **Gates** (`Gates.kt`) are the checks that run before setup or a switch: root, free space,
  battery, screen lock, carrier, the image, the chip and the profile. A gate that fails must
  return a plain message through `Plain.kt` and a fix action. Do not add a gate without a plain
  message and a test.

## 5. Storage rules (for data partition space)

`Space.kt` (`SpaceRule`) defines the numbers:

- `STAGED_DATA_BYTES` = 4 GiB
- `LOGS_BYTES` = 1 GiB
- `MARGIN_BYTES` = 2 GiB
- `LAUNCH_BYTES` = 7 GiB (data + logs + margin, must be free at launch)
- `toStage(image, set)` = unpacked image + package files + `LAUNCH_BYTES`

The same 7 GiB threshold appears in `oneos_root.sh` (the launch check, `7516192768`, with the
message "less than 7 GiB free on /data") and in `Gates.kt`, `PackageSetsTest`, `PlainTest`,
`CompatEvaluatorTest` and `GatesTest`. If you change one, change every one, and run the tests.

Note: the staged OxygenOS 16 image is about 16 GB in total. Check free space with
`adb shell df /data` before you test on the device.

## 6. Build, test and install

Requirements: the JDK and Android SDK versions set in `app-android/app/build.gradle.kts` and
`app-android/build.gradle.kts` (check them there, they are the source of truth), and a GitHub
Packages token with read access.

Set the token only in the environment for that command:

```
# PowerShell
$props = Get-Content "$env:USERPROFILE\.gradle\gradle.properties"
$env:GH_PACKAGES_USER = (($props | Where-Object { $_ -match '^gpr\.usr=' }) -replace '^gpr\.usr=','').Trim()
$env:GH_PACKAGES_TOKEN = (($props | Where-Object { $_ -match '^gpr\.key=' }) -replace '^gpr\.key=','').Trim()
cd app-android
.\gradlew.bat ":app:assembleFullDebug" --no-daemon
```

```
# bash
cd app-android
./gradlew :app:assembleFullDebug
```

Output: `app-android/app/build/outputs/apk/full/debug/app-full-debug.apk`.

Tests:

```
cd app-android
./gradlew :core:model:test :core:root:test --no-daemon --continue
```

Known state (keep this section true):

- `:core:root:test`: 151 pass.
- `:core:model:test`: 265 pass, 2 fail. `DeviceListTest` and `ImageGuideTest` compare the
  generated files with `docs/devices.json` and `docs/download-images.md`. Those docs are
  not in every copy of the repo, so these two fail there. Do not "fix" them by deleting the
  tests. Regenerate the docs from the app's output when the docs folder exists.
- If a test fails after a text change, check whether the test asserts on user-visible text.
  Most of the failures we saw were text expectations, not logic bugs.

Install on a connected tablet (only with the owner's permission for the device step):

```
adb devices
adb install -r app-android/app/build/outputs/apk/full/debug/app-full-debug.apk
```

After any app build or root-script change, the existing stage refuses to switch until it is
prepared again. Tell the owner this before they test. Use "Keep" when preparing again to keep
apps and accounts; "Start fresh" wipes apps.

Shell helpers: the staging check (`:app:checkFullDebugStagingApk`) runs `python3`. On Windows
without a `python3` command, put a shim named `python3.exe` on `PATH` before the build.

## 7. Writing shell and root scripts

The root scripts run on Android under `su`, with BusyBox or toybox tools. Follow these rules:

- POSIX `sh` only. No bashisms: no `[[ ]]`, no arrays, no `local` in functions that must run
  on every shell, no `$'...'`, no process substitution.
- Quote every variable. Assume paths contain no spaces, but do not rely on that.
- Each state change must be logged with a clear `@@` marker line, because the app parses the
  output. Keep existing markers, for example `@@REFUSED ...`. Do not rename markers without
  updating the Kotlin parser in `core/root`.
- Never delete under `/data` except inside OneOS's own folder (`/data/local/tmp/oneos`) and
  only after the owner has asked for a wipe.
- Check every mount, and unmount in reverse order when a step fails.
- Test the script text with the tests in `core/root` (`StageScriptTest`, `StageAuditTest`)
  and with `scripts/check-shell.py`.

## 8. Writing Kotlin and text

- Kotlin logic goes in `core/model` when it has no Android dependency. That keeps it testable
  on the JVM.
- User-visible text goes in `strings*.xml` (for Android) or in `Plain.kt` (for messages that
  the model returns). Use plain words. Avoid jargon in messages to the user.
- The word for this device is **tablet** in user-visible text. Code identifiers such as
  `PhoneProfile`, `check_phone` and the report key `"phone"` keep the old names on purpose.
  Do not rename identifiers or protocol values to match the text.
- Protocol values must not change: `ONEOS_GUEST_FORM=phone`, the redaction tag `<phone:`,
  the report JSON key `"phone"`, `Redactor.PHONE`, and `DeviceList`'s `"phones"` key.
  Tests assert on them.
- Do not run a blind find-and-replace over `.kt` files. Replace only inside string literals
  and check each match. A blind replace once turned every quote in two files into a letter.
  Keep a copy of the file before you bulk-edit it.
- Comments and KDoc may mention "phone" as a plain English word. Leave them alone unless you
  are changing the code they describe.

## 9. Switcher, overlays and native code

- Overlays in `switcher/overlays/` are resource overlays. Each one must list its target
  package and its resources. Do not add an overlay that changes the Samsung package unless the
  owner asked.
- Smali and Java patches in `switcher/patches/` are applied to pinned files. Each patch has a
  pinned hash. If the source file changes, the hash changes and the patch must be rebuilt.
  Never update a hash just to make a build pass. Find out why it changed.
- `switcher/native/build.sh` builds the C and C++ helpers. They run on the device, so build
  for `arm64-v8a`, because the OS packages are arm64-only (see `CompatEvaluator.kt`).
- `switcher/assets/guest_manager.apk` and `guest_vector.bundle` are tracked binaries. Rebuild
  them with their own scripts. Do not edit them by hand.

## 10. Known issues (say so in replies when relevant)

- Some UIs scale badly on the Tab A9's screen. Not fixed.
- Guest system: no inbound SMS, no voice calls, no ADB inside the guest.
- The guest's loading screen was off-centre on one test. Not fixed.
- Some stages and guest data disappeared on the tablet during testing, cause unknown.
  Before you test again, check that the stage exists with `adb shell ls /data/local/tmp/oneos`.

## 11. Working with the owner

- The owner decides what ships. Ask before you publish, push, install on a device, or change
  behaviour that the owner did not describe.
- Reply in short plain sentences. Put findings in the reply, not in a new document.
- If a step is blocked (missing tool, missing file, no device), say what is blocked and what
  you finished. Do not stop the whole task for one blocked step.
- The owner does not fix issues posted to the repository. Users are told to ask their own AI
  agent. Write error messages and notes so an agent can act on them without the owner's help.
- No emojis in code, commit messages or docs.

## 12. Commits and pull requests

- Commit only when the owner asks. Branch first if you are on the default branch.
- Commit messages: a short subject in the imperative, a blank line, then a body that explains
  why. End with the attribution line the owner or the harness provides, for example
  `Co-Authored-By: Claude Haiku 5.5 <noreply@anthropic.com>`.
- Pull request bodies end with `🤖 Generated with [Claude Code](https://claude.com/claude-code)`
  when the harness asks for it.
- Never amend or force-push a branch that is already public.
- Never commit build outputs, `.gradle/`, `.idea/`, `local.properties`, keystores or tokens.

## 13. Before you finish a task

Run this checklist and report the result honestly:

1. The Gradle build succeeds for `:app:assembleFullDebug`.
2. `:core:model:test` and `:core:root:test` pass, except the two documented failures.
3. You did not write secrets, the owner's email or local paths into any tracked file.
4. Any new user-visible text is in `strings*.xml` or `Plain.kt`, and protocol values are unchanged.
5. Any change to profiles, root-script rows, space numbers or gates is reflected in every
   place listed in sections 4 and 5.
6. `README.md`, `CREDITS.md` and this file match what you changed.
7. You stated what you did not test, especially anything that needs a real device.
