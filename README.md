# OneOS for Galaxy Tab A9 (SM-X110, gta9wifi)

This repository is a port of [OneOS](https://github.com/fahadalijaved/OneOS) to the
Samsung Galaxy Tab A9 Wi-Fi (model SM-X110, codename gta9wifi, chip MediaTek MT8781V/NA).
It runs another Android system next to One UI on a rooted tablet and switches back to
One UI. The Tab A9 profile, its root-script rows and the tablet wording in the app are
what this port adds. Everything else comes from the projects in [CREDITS.md](CREDITS.md).

Nothing in this repository is a system image. You download the system yourself (see
"Systems" below).

## Requirements

- Galaxy Tab A9 Wi-Fi, model SM-X110, on One UI 8 (Android 16, SDK 36). Other tablets are untested.
- **Root is required.** OneOS uses root to prepare and switch systems. Root can be permanent
  (KernelSU, Magisk or APatch installed on the tablet) or temporary (a boot-time root you
  re-apply after each restart). OneOS only works while root is available.
- USB debugging on, and the tablet plugged in while setup runs (setup takes about 15 minutes).
- About 16-23 GB free on the tablet's data partition.
- The tablet's security update should be current. Check it with:

  ```
  adb shell getprop ro.build.version.security_patch
  adb shell uname -r
  ```

  Install the newest Samsung security update from Settings before you set up OneOS.

## Install

1. Download `oneos-tab-a9-0.5.08.apk` from the [Releases](../../releases) page.
2. Install it on the tablet (allow installs from your browser or file app).
3. Open OneOS, read "Before you start", and follow the setup steps.

The release APK is a debug build signed with the standard debug key. It is not from the Play Store.

## Systems

OneOS does not include a system image. The Tab A9 profile uses OxygenOS 16 (`oxygenos16-cph2745`).
Download the `.img.gz` yourself from the OneOS mirror
(https://sourceforge.net/projects/oneos-mirror/files/images/) and pick it in OneOS.
OneOS accepts only `.img.gz` files.

## Known issues

- **Scaling:** some UIs do not scale correctly on the tablet's screen. Text or icons may look
  too large or too small in some systems. This is not fixed yet.
- Calls and texts do not work in the guest system (no inbound SMS, no voice calls).
- ADB is not available inside the guest system.
- The guest's loading screen can appear off-centre.

## Support

**The author will not fix issues posted here.** Do not open a bug and wait for a fix from me.

If something breaks, use an AI coding agent (Claude Code, Codex, Cursor or similar) on your
own computer:

1. Clone this repository.
2. Describe the problem to the agent, with the error text and any logs from the tablet.
3. Let the agent make the change and test it.

Issues posted here may be closed without a reply.

## Build from source

The Android project is in `app-android/`. Build the full edition:

```
cd app-android
./gradlew :app:assembleFullDebug
```

Builds need the Android SDK and a GitHub Packages token for the `gpr` repository, set in
`~/.gradle/gradle.properties` as `gpr.usr` and `gpr.key`. The token is never stored in this repository.

`scripts/` and `switcher/` hold the root scripts, overlays and patches that the app installs
on the tablet.

## Credits and licenses

See [CREDITS.md](CREDITS.md) for every project this port depends on and what each one gave.
Bundled third-party files keep their own licenses (see `app-android/app/src/full/assets/guest-runtime/`).
