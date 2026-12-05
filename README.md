# OneOS for Galaxy Tab A9 Wi-Fi (SM-X110)

This branch integrates upstream OneOS **0.5.60** with the existing Galaxy Tab A9 profile and OxygenOS 16 support. It prepares an isolated Android guest beside the stock Samsung One UI 8 / Android 16 installation; it does not replace or flash physical Android partitions.

## Guest image status

| Guest | Android / SDK | Tab A9 status |
|---|---:|---|
| One UI 9.5 Beta 2, OneOS_OneUI9.5b2_S26Ultra.img.gz | Android 17 / SDK 37 | Experimental boot attempt enabled only with the upstream oneui95-a16 compatibility package set on an SDK 36 host. The Tab A9 choice is explicitly untested; no SM-X110 boot result is claimed. |
| OxygenOS 16, oxygenos16-cph2745 | Android 16 / SDK 36 | Existing Tab A9 profile retained. This branch does not require installing an OxygenOS-only APK. |
| ColorOS 17 / Nothing OS 5 | Android 17 / SDK 37 | Not enabled for this profile: a Tab A9 and MediaTek-specific Android 16 compatibility set has not been established. |

The One UI 9.5 Beta 2 image is recognized by its upstream metadata and is paired with the dedicated Android 16 set. That set supplies Android 17 framework modules absent from the SDK 36 host and uses guarded runtime framework compatibility. Root separately checks the host SDK and allowed image/profile pair. The host's MediaTek vendor HALs, kernel, and Mali driver remain in use; no Snapdragon or Exynos donor hardware binaries are selected for the Tab A9.

## Build

GitHub Actions runs blocking model and root tests, builds the guest manager from the checked-in source, signs the full debug APK with the persistent OneOS signing key from repository Actions secrets, verifies the APK certificate against that keystore, and uploads the APK with a SHA-256 checksum. The APK enables the upstream Android 16 → Android 17 experimental path; the app offers it only when the runtime host SDK and compatibility gates match. Once the persistent key is installed, later Actions builds can update each other. The earlier run #17 APK used an ephemeral runner key that cannot be recovered, so Android cannot update it with the new key; moving from that APK requires one uninstall/reinstall.

### Configure persistent Actions signing

The workflow requires two repository secrets: `ONEOS_SIGNING_KEYSTORE_BASE64` and `ONEOS_SIGNING_PASSWORD`. Generate the long-lived JKS and local secret-value files with:

```sh
python3 scripts/create-actions-signing-secrets.py
```

Add the contents of `local-signing/ONEOS_SIGNING_KEYSTORE_BASE64.txt` and `local-signing/ONEOS_SIGNING_PASSWORD.txt` under **Settings → Secrets and variables → Actions** with those exact names. Keep `local-signing/oneos-release.jks` backed up in a private, encrypted location; losing it prevents future APK updates. The helper output directory is ignored by Git. Never upload the keystore or password anywhere except the repository's encrypted Actions secrets.

Do not treat a successful build as evidence of a successful One UI boot. GPU acceleration, SurfaceFlinger/HWC, Wi-Fi, Bluetooth, audio, brightness, rotation, and tablet-specific layout require on-device verification.

## Install and prepare a boot attempt

1. Keep the stock Samsung One UI installation intact and make a backup of important user data.
2. Download the OneOS APK and checksum from a successful Build Tab A9 OneOS workflow run. Verify the APK with the published SHA-256 value.
3. Obtain the One UI 9.5 Beta 2 image separately from the official [OneOS image mirror](https://sourceforge.net/projects/oneos-mirror/files/images/). Proprietary images are not distributed here.
4. Install the APK, grant the app KernelSU root access, and import the .img.gz through the app. Do not manually mount the image or flash it.
5. Confirm the app identifies the device as SM-X110 / gta9wifi / MT8781V/NA, host SDK 36, image SDK 37, and package set oneui95-a16. Stop if any identity, SDK, package pin, space, root, battery, or lock-screen gate fails.
6. Review the displayed experimental warning and recovery instructions before selecting Switch. A meaningful first test is a single boot attempt with logs exported from the app; do not set a guest PIN/password until lock-screen isolation is verified.
7. If guest initialization fails or times out, use the app's return-to-host/recovery action. The Samsung host remains the recovery system. Share the exported OneOS boot/runtime log for compatibility work.

The Beta 2 image is large (upstream metadata: about 7.92 GB compressed and 14.28 GB extracted). Check the app's calculated free-space requirement before importing; do not rely on the compressed file size alone.

## Recovery and removal

If the guest does not start, wait for the timeout/automatic cleanup, then select **Return to Samsung One UI** in OneOS. If the app is unresponsive, rebooting the tablet returns to the unchanged host; do not erase guest directories manually while a session is active. To remove an imported guest, stop it first and use the app's guest removal action, which is scoped to OneOS-managed files.

## Changelog

- Integrated upstream OneOS 0.5.60 runtime, profiles, guest scripts, compatibility gates, package manifests, and MediaTek support.
- Added the Tab A9 to the Android 16-host / One UI 9.5 Beta 2 experimental pairing with the upstream oneui95-a16 set.
- Preserved the existing OxygenOS 16 choice and root mapping.
- Added Tab A9-specific tests and updated CI to build the full app and current guest manager.

## Compatibility reporting

CI tests cover source/model rules and root-script behavior. They do not prove a physical One UI 9.5 boot, hardware acceleration, or individual device features. Those statuses remain unverified until tested on an SM-X110.
