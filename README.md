# omarchy-oppo-pad-4-pro

**English** | [简体中文](README.zh-CN.md)

Complete **Omarchy 4.6.2** (Arch Linux ARM `aarch64` + Hyprland 0.57.2 + Quickshell) port, build system, and dual-boot flashing toolkit for **OPPO Pad 4 Pro (`OPD2409`, codename `erhai`, Snapdragon 8 Elite / SM8750P, `oplusboot.prjname=24924`)** — also compatible with OnePlus Pad 2 Pro (`OPD2413`, `oplusboot.prjname=24926`).

> **Real-Hardware Verified**: Tested and running cleanly on **OPPO Pad 4 Pro (`OPD2409`, 512 GB UFS 4.0 / 16 GB RAM, ColorOS 16 `OPD2409_16.0.10.600`)**, including forced-unlock (`强解`) devices **without Bootloader Fastboot / engineering ABL** via our `fastbootd` (`fbd`) + KernelSU flashing workflow!

---

## Highlights & Hardware Support

| Subsystem | Status | Implementation |
|---|---|---|
| **Desktop & OS** | ✅ Verified | Official **Omarchy 4.6.2** (`omarchy-4.6.2-1`, `omarchy-settings-4.6.2-1`, Hyprland 0.57.2, Quickshell, `greetd` autologin) |
| **Linux Kernel** | ✅ Verified | `yzddmr6/linux-sm8750` (`v7.4-rc2`, `e87020348141`) + 7 `chinaozy` patches (HDMI codec, ASoC 6-speaker, CPS8601 pen charging, NT36536 `pen_type`) |
| **Display & GPU** | ✅ Verified | 3392×2400 (`DSI-1`, `2x` HiDPI scaling) + Adreno 830 custom Mesa 26.2.6 (`erhai-mesa`, `glvnd=enabled`, Freedreno + Turnip Vulkan 1.4) + Chrome on Zink/Turnip (`erhai-google-chrome`): hardware acceleration on, no GPU process crashes |
| **Video Decode** | ✅ Verified | Qualcomm Iris VPU 3.5 VA-API hardware decode (`erhai-iris-vaapi` + `erhai-video-defaults`) |
| **Touch, Stylus & Keyboard** | ✅ Verified | Multi-touch (`NVTCapacitiveTouchScreen`), stylus (`NVTCapacitivePen`), official magnetic pogo keyboard / trackpad / lid sleep, auto `squeekboard` OSK (`Super+Shift+K`) |
| **Sensors & Auto-Rotate** | ✅ Verified | Qualcomm SSC (`erhai-sensors` + `erhai-sensors-gate` retry drop-in) + Hyprland auto-rotation (`Super+Shift+R`, auto-locks landscape when pogo keyboard attached) |
| **6-Speaker Audio** | ✅ Verified | AudioReach topology + UCM2 (`erhai-audio`) with Hyprland-aware `erhai-speaker-rotation` |
| **Connectivity & Power** | ✅ Verified | Wi-Fi 7 (`ath12k`), Bluetooth, 99 verified SM8750 firmware blobs (`erhai-firmware`), SM8750P TuneD profiles (`tuned` + `tuned-ppd`), s2idle sleep |
| **Dual-Boot Switching** | ✅ Verified | ABL native direct boot + KernelSU `erhai-switch` module (`erhai-switch-opd2409.zip`, patched for KernelSU busybox `svc` & desktop reboot inhibitors) — **no TWRP or Mu-Silicium UEFI required** |
| **Localization** | ✅ Verified | Pre-configured `zh-CN` UI, `cn` regional mirrors (`pkgs.omarchy.cn` / `arm-stable-mirror.omarchy.cn`), `jade-horse` theme, `fcitx5` CJK input, and passwordless `greetd` autologin (`omarchy` / `omarchy`) |

---

## Flashing Architecture (Two Supported Paths)

This project uses **ABL native direct boot** (AVB RSA-4096 signed GKI v4 boot triplet `boot` + `init_boot` + `vendor_boot` rotated on the active A/B slot via `erhai-switch`) and two standard GPT ext4 partitions (`linux_rootfs` for `/` and `linux_data` for `/home`):

1. **Route A — `fastbootd` (`fbd`) + KernelSU (Recommended for Forced-Unlock / No-Bootloader-Fastboot Devices)**
   - Works even when stock `abl_a` drops out of Bootloader Fastboot in 0.5s and cannot run `fastboot boot`.
   - Uses on-device `/system/bin/sgdisk` (via KernelSU Root) + `fastbootd` (`adb reboot fastboot`) to repartition, erase `userdata`/`metadata`, and flash `linux_rootfs.simg` + `linux_data.simg` directly from Windows + WSL (no `usbipd` required!).
2. **Route B — Engineering ABL + `fastboot boot` RAM Desktop**
   - Standard upstream `yzddmr6` / `shenlei99132` flow using `setup-boot.img` + USB NCM SSH + `prepare-dualboot.py` + `install.py`.

Default **512 GB** layout gives almost the entire UFS drive to Omarchy while keeping ColorOS 16 comfortably bootable:
- **Android `userdata`**: `24 GiB` (default, customizable via `--android-gib`, tested floor `16 GiB`)
- **Omarchy `linux_rootfs` (`/`)**: `40 GiB` (customizable via `--root-gib`)
- **Omarchy `linux_data` (`/home`)**: remaining ~`395.9 GiB`
- **Total Omarchy space**: **~`435.9 GiB` (≈ `468.0 GB`)**

---

## Documentation & Tutorials

| Guide | English | 简体中文 |
|---|---|---|
| **Flashing & Dual-Boot Guide** (Route A `fbd` + Route B Engineering ABL + Recovery) | [docs/FLASHING.md](docs/FLASHING.md) | [docs/FLASHING.zh-CN.md](docs/FLASHING.zh-CN.md) |
| **Reflashing & Omarchy-Only Install** (existing `linux_rootfs`, no Android needed) | [docs/REFLASHING.md](docs/REFLASHING.md) | [docs/REFLASHING.zh-CN.md](docs/REFLASHING.zh-CN.md) |
| **Build From Source Guide** (WSL2 / Ubuntu Linux end-to-end build) | [docs/BUILDING.md](docs/BUILDING.md) | [docs/BUILDING.zh-CN.md](docs/BUILDING.zh-CN.md) |
| **Hardware & Omarchy 4.6.2 Adaptation Notes** | [docs/ADAPTATION.md](docs/ADAPTATION.md) | [docs/ADAPTATION.zh-CN.md](docs/ADAPTATION.zh-CN.md) |

---

## Quick Start

### 1. Build the Flashable Package (WSL2 Ubuntu 24.04/26.04 or x86_64 Linux)

See [docs/BUILDING.md](docs/BUILDING.md) for prerequisite packages and cloning the upstream reference repos, then run:

```bash
bash tools/build-all.sh
```

This builds the SM8750/erhai Linux 7.4-rc2 kernel, ABL DTB, AVB-signed GKI boot triplet, all 14 `erhai-*.pkg.tar.zst` packages (including Adreno 830 Mesa 26.2.6, Iris VA-API, and Qualcomm SSC sensors), the complete Omarchy 4.6.2 `rootfs.squashfs`, `setup-boot.img`, and the KernelSU dual-boot switcher `erhai-switch-opd2409.zip`.

### 2. Flash onto OPPO Pad 4 Pro (`OPD2409`)

Follow [docs/FLASHING.md](docs/FLASHING.md) (or [docs/FLASHING.zh-CN.md](docs/FLASHING.zh-CN.md)):
- **Always** back up `abl_a`, `boot_a`, `init_boot_a`, `vendor_boot_a`, `dtbo_a`, `vbmeta_a`, `recovery_a`, `persist`, `metadata`, your stock GPT (`gpt-stock.bin`), and your KernelSU Manager APK first!
- On machines with multiple Android devices connected, **always pass `-s <SERIAL>`** to every `adb` / `fastboot` command.

### 3. Switch Between Omarchy 4.6.2 and Android (ColorOS)

- **Omarchy → Android**: Launch **"Switch to Android (ColorOS)"** from the app launcher, or run:
  ```bash
  sudo erhai-switch to-android
  ```
- **Android → Omarchy**: Open **KernelSU Manager → Modules → `Oppomarchy dual boot switch (OPD2409/erhai)` → Action**, or run in a root shell:
  ```bash
  su -c '/data/adb/modules/erhai_switch/system/bin/erhai-switch to-ubuntu'
  ```

---

## Repository Layout

```text
├── docs/                                # Bilingual flashing, building, and adaptation guides
├── packaging/
│   ├── VERSION                          # Project release counter
│   ├── installation.json                # Verified OPD2409 / OPD2413 ColorOS fingerprints
│   ├── omarchy-desktop/source.json      # Omarchy 4.6.2 aarch64 package list & CN/global mirrors
│   ├── erhai-audio/                     # Hyprland-aware 6-speaker rotation helper
│   ├── erhai-omarchy-support/           # Tablet Hyprland Lua config, OSK, autorotate, Chrome wrapper, sensors retry
│   ├── erhai-device-support/            # Arch device support overrides
│   ├── erhai-release-notifier/          # Upstream release notifier
│   └── install-scripts/                 # Arch pacman .install hooks
├── patches/kernel/                      # 7 community SM8750/erhai kernel patches
├── switcher/                            # KernelSU module builder (build-switcher-zip.py) & deploy scripts
└── tools/                               # Build, partitioning, fbd flashing, and installer scripts
```

---

## Reference Repositories & Credits

This project stands on the shoulders of the SM8750/erhai Linux and Omarchy communities. Huge thanks to all upstream authors:

| Repository | Contribution / Role |
|---|---|
| [shenlei99132/oppo-pad-4-pro-mainline](https://github.com/shenlei99132/oppo-pad-4-pro-mainline) | **OPPO Pad 4 Pro (`OPD2409` / `prjname=24924`)** adaptation, dynamic `userdata` start LBA (`3643624`), `erhai-sensors-gate` retry drop-in, and KernelSU busybox `svc` / inhibitor reboot fixes |
| [yzddmr6/onepluspad-2pro-mainline](https://github.com/yzddmr6/onepluspad-2pro-mainline) | Core `erhai` hardware bring-up, ABL DTB symbol builder, AVB boot triplet signer, firmware manifest, AudioReach 6-speaker topology, Adreno 830 Mesa / Iris VA-API / SSC sensors recipes, `erhai-switch`, and installer |
| [yzddmr6/linux-sm8750](https://github.com/yzddmr6/linux-sm8750) | Mainline Linux `v7.4-rc2` SM8750P / `erhai` kernel tree |
| [chinaozy/onepluspad-2pro-archlinuxarm](https://github.com/chinaozy/onepluspad-2pro-archlinuxarm) | Arch Linux ARM `.pkg.tar.zst` packaging system (`glvnd=enabled` Mesa, Arch initramfs, device packages) and 7 validated SM8750/erhai kernel patches (HDMI codec, ASoC, CPS8601 stylus charger, NT36536 `pen_type`) |
| [TheMojoMan/oneplus-erhai-omarchy](https://github.com/TheMojoMan/oneplus-erhai-omarchy) | Tablet Omarchy UX reference (HiDPI scaling, `squeekboard` OSK ergonomics, touch/stylus rotation) |
| [omacom/omarchy](https://github.com/omacom/omarchy) & [omacom/omarchy-iso](https://github.com/omacom/omarchy-iso) | Official **Omarchy 4.6.2** (`aarch64` packages, Hyprland Lua configs, Quickshell, `zh-CN`/`cn` localization & mirrors, `omarchy-provision-user`, `omarchy-system-login`) |

---

## Disclaimer & License

- Partitioning and flashing system boot images carry inherent risk. **Never** modify `recovery_a`, `persist`, or slot B, and always retain your verified stock backups offline.
- Proprietary stock firmware blobs and engineering ABL images are **not** included in this repository.
- Licensed under **GPL-2.0-only** (matching upstream `onepluspad-2pro-mainline` and `onepluspad-2pro-archlinuxarm`; individual scripts/components retain their respective SPDX headers). See [LICENSE](LICENSE).
