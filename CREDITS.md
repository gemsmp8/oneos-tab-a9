# Credits

This port is built on other people's work. Credit them when you share this project.

## What this port added

- The Galaxy Tab A9 Wi-Fi profile (`tab-a9wifi`, model SM-X110, codename gta9wifi,
  chip MT8781V/NA) in `Profiles.kt`, with its tests.
- The root-script rows for the tablet in `oneos_root.sh`, and the tablet wording in the app.
- Lower free-space rules for a tablet's data partition (`Space.kt`, `Gates.kt`).
- The tablet's install and switch testing, and this README.

## Upstream projects

| Project | What it gave | Link |
|---|---|---|
| **OneOS** (Fahad Ali Javed) | The app, the framework patches, the server build and the session scripts this port starts from | https://github.com/fahadalijaved/OneOS |
| **Josh Skinner (thatjoshguy67)** | Galaxy Z Fold8 support: the Fold8 sets and hinge, half-folded apps and fold animations (OneOS PR #1) | https://github.com/fahadalijaved/OneOS/pull/1 |
| **OneLineage** (WeWaffles) | Credited in OneOS's About screen | https://github.com/WeWaffles/OneLineage |
| **Project Infinity-X** | The Infinity-X system and its build, which OneOS runs with its own framework patches | https://github.com/ProjectInfinity-X |
| **LineageOS** | The LineageOS 24 system and its OnePlus 15 build (infiniti) | https://lineageos.org |
| **One UI Design / SESL libraries** (OneUIProject) | UI libraries, MIT License | see OneOS source |
| **NeoZygisk** | Bundled for the guest runtime; GPL-3.0 (`app-android/app/src/full/assets/guest-runtime/LICENSE-NeoZygisk.txt`) | see the license file |
| **Vector** | Bundled for the guest runtime; GPL-3.0 (`app-android/app/src/full/assets/guest-runtime/LICENSE-Vector.txt`) | see the license file |

## Systems and images

OneOS does not ship these. You download them yourself.

| System | Owner | Used for |
|---|---|---|
| **OxygenOS 16** (`oxygenos16-cph2745`) | OnePlus / OPPO | The Tab A9 guest system |
| **Samsung One UI 8** | Samsung | The host system (stock) |

The OneOS image mirror (https://sourceforge.net/projects/oneos-mirror/files/images/) hosts the
`.img.gz` files; credit the systems' owners above, not the mirror.

## Root

OneOS needs root on the tablet. Credit the root project you use:

- **KernelSU** (tiann / weishu): https://github.com/tiann/KernelSU
- **Magisk** (topjohnwu): https://github.com/topjohnwu/Magisk
- **APatch** (bmax121): https://github.com/bmax121/APatch

## Licenses

Upstream OneOS keeps its own license. Third-party files keep theirs: GPL-3.0 for NeoZygisk and Vector,
and MIT for One UI Design / SESL. Check each project before reusing code from it.
