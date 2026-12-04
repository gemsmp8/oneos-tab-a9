# AGENTS.md

Repository-specific notes for work on OneOS for the Galaxy Tab A9 Wi-Fi.

## Project and target

This repository follows upstream OneOS, currently integrated from 0.5.60, with a Tab A9 Wi-Fi device profile:

- Model: SM-X110; codename: gta9wifi; profile: tab-a9wifi.
- SoC: MediaTek MT8781V/NA (Helio G99), ARM64, no SVE/SME.
- Host: Samsung One UI 8, Android 16 / SDK 36, vendor API 31, kernel 6.12.23-android16.
- Display: 1340 × 800; RAM: 4 GB.

The full Android app is under app-android/; root runtime scripts are in app-android/app/src/full/assets/root/; the guest switcher and patches are under switcher/; overlay builders and pinned package manifests are under scripts/ and app-android/packages/.

## Safety requirements

- Never flash or modify boot, vendor, system, recovery, vbmeta, or other physical Android partitions. Never unlock the bootloader or globally disable SELinux.
- Keep host and guest data isolated. A guest failure must clean up its mounts and return to the original Samsung installation.
- Do not run physical-device commands that activate, switch, prepare, or remove a guest without explicit authorization for that operation.
- Do not commit credentials, GitHub tokens, proprietary guest system images, user data, or device logs containing personal data.
- Keep compatibility checks strict. In particular, do not generalize Android 17 on Android 16 to other images or devices.

## Compatibility rules

The Tab A9 retains its existing OxygenOS 16 profile mapping. One UI 9.5 Beta 2 is an experimental Android 17 / SDK 37 guest on an Android 16 / SDK 36 host and may be offered only through upstream's dedicated oneui95-a16 package set and its a17OnA16 checks. Root must independently enforce the exact profile/image pairing and SDK 36 host. The Tab A9 One UI choice must remain marked untested until a real guest boot is reported.

Do not offer ColorOS 17, Nothing OS 5, or another Android 17 image on the Tab A9 until its image-specific compatibility package set and MediaTek/vendor prerequisites have been established. Do not copy donor binaries from Snapdragon or Exynos hosts into the Tab A9 environment. Use the Tab A9's original MediaTek vendor HALs and kernel drivers.

Any new profile needs consistent entries in Profiles.kt, tests, generated device documentation, and root profile_info / image-to-package-set mappings. Device model, codename, and SoC strings must match the target exactly.

## Build and verification

The branch workflow is .github/workflows/build-tab-a9.yml. It must run blocking model and root tests, build the guest manager from source, compile the complete ARM64 Android app, and upload the APK and SHA-256 checksum. GitHub Packages credentials come only from authorized Actions secrets or the workflow token; never print them.

Run relevant tests before changing compatibility behavior. Do not remove assertions, skip test steps, or use continue-on-error to mask failures. A successful CI build verifies compilation and scripted checks only; it does not establish that the guest boots or that GPU/HAL features work on the tablet.

## Images and reporting

Users import compatible .img.gz files separately. Do not bundle or redistribute proprietary images. Document each image's Android SDK, CPU requirements, required compatibility set, and device-test status. Mark hardware acceleration, Wi-Fi, Bluetooth, audio, brightness, rotation, and tablet layout as unverified until measured on the SM-X110.
