# OPPO Pad 4 Pro (`OPD2409`) × Omarchy 4.6.2 Technical Adaptation Notes

**English** | [简体中文](ADAPTATION.zh-CN.md)

## 1. Upstream Integration Architecture

This port combines six upstream projects into a unified, reproducible build:

1. **`yzddmr6/linux-sm8750` (`e87020348141`, `v7.4-rc2`)**: SM8750P / `erhai` mainline kernel baseline (3392×2400 DSI-1 panel, touch, Wi-Fi 7 `ath12k`, Bluetooth, USB-C DP Alt Mode, 6-speaker AudioReach, GunyahVM, s2idle).
2. **`chinaozy/onepluspad-2pro-archlinuxarm`**:
   - 7 real-hardware-validated kernel patches (HDMI codec NULL-card guard, ASoC 6-speaker probe fix, 4 × CPS8601 wireless stylus charger fixes, NT36536 `pen_type` sysfs).
   - Arch Linux ARM `.pkg.tar.zst` packaging framework (`erhai-kernel`, `erhai-firmware`, `erhai-mesa` with `-Dglvnd=enabled`, `erhai-sensors`, `erhai-iris-vaapi`, `erhai-audio`, `erhai-device-support`, `erhai-debug`) and Arch initramfs.
3. **`shenlei99132/oppo-pad-4-pro-mainline`**:
   - **OPPO Pad 4 Pro (`OPD2409` / `oplusboot.prjname=24924`)** support: accepts project ID `24924`, model `OPD2409`, ColorOS 16 OPD2409 firmware fingerprints, and dynamic `userdata` start LBA (`3,643,624` on OPD2409 vs `3,617,586` on OPD2413).
   - `erhai-sensors-gate.service.d/retry.conf` systemd retry drop-in for sensor readiness.
   - KernelSU dual-boot reboot fixes: `/system/bin/svc power reboot || /system/bin/reboot` on Android (avoiding KernelSU busybox `svc` interception) and `systemctl reboot || systemctl reboot -i` on Linux (avoiding desktop session reboot inhibitors).
4. **`omacom/omarchy` v4.6.2 & `omacom/omarchy-iso`**:
   - Official `aarch64` stable repository (`pkgs.omarchy.cn/stable/aarch64` + `arm-stable-mirror.omarchy.cn`), installing `omarchy-4.6.2-1`, `omarchy-settings-4.6.2-1`, Hyprland `0.57.2-12.1`, Quickshell, and the complete desktop package set (`nvim→neovim`, `vi→ex-vi-compat`, `dotnet-runtime→dotnet-runtime-bin`).
   - Presets `/etc/omarchy/language = zh-CN` and `/etc/omarchy/region = cn`, runs `OMARCHY_SETUP_CONTEXT=iso-chroot omarchy-provision-user --first-install` (seeding `jade-horse` theme, `fcitx5`, CN mirrors, and unlocked default keyring), and configures `greetd` autologin via `omarchy-system-login omarchy --autologin`.
5. **`TheMojoMan/oneplus-erhai-omarchy`**:
   - Tablet ergonomics inspiration: `2x` HiDPI scaling on `DSI-1`, automatic `squeekboard` OSK toggling on pogo keyboard attach/detach (`erhai-pogo-osk-hyprland`), sensor-driven Hyprland auto-rotation (`erhai-hypr-autorotate`), and Hyprland-aware 6-speaker channel rotation (`erhai-speaker-rotation`).

---

## 2. Key Omarchy 4.6.2 Compatibility Decisions

- **Power Profiles (`tuned` vs `omarchy-power-profiles-daemon`)**: Keeps `erhai-device-support`'s SM8750P-tuned `tuned` + `tuned-ppd` (which implements the standard `PowerProfiles` D-Bus interface) and excludes conflicting `omarchy-power-profiles-daemon`.
- **Hyprland Lua Configuration**: Omarchy 4.6.2 uses Hyprland 0.57.2 Lua configs (`~/.config/hypr/hyprland.lua`). `erhai-omarchy-support` hooks `/usr/share/erhai-omarchy/hypr-tablet.lua` via `dofile(...)` without overwriting user dotfiles.
- **KDE Cleanup & Portal Alignment**: Drops `chinaozy`'s KDE-only dependencies (`libkscreen`, `kcm-about-distrorc`, `kscreenlockerrc`, `powerdevilrc`), switches `erhai-release-notifier` to `xdg-desktop-portal-hyprland`, and avoids duplicate Polkit agents since Quickshell ships its own native Polkit prompt.
- **ABL + ext4 Boot Adaptation**: Omits x86/UEFI bootloader & btrfs/snapper hooks, masks `omarchy-shutdown-ramfs.timer` and `omarchy-provision-owner.service`, places `[omarchy]` above `[core]` in `/etc/pacman.conf`, and protects tablet packages with `IgnorePkg`.
- **Adreno 830 Chrome on Zink** (approach from `yzddmr6/onepluspad-2pro-mainline` PR #41): the single-token wrapper `/usr/bin/erhai-google-chrome` sets `MESA_LOADER_DRIVER_OVERRIDE=zink` for Chrome only, so its OpenGL runs on Turnip. `erhai-mesa` is built with the `zink` Gallium driver for this; without it Chrome falls back to software rendering. The earlier `FD_MESA_DEBUG=flush` workaround crashed the GPU process three times per launch and disabled acceleration (Chrome 159.0.8154.112, Mesa 26.2.6 and 26.3.1). Omarchy's `omarchy-launch-browser` / `omarchy-launch-webapp` single-token `Exec=` parsing keeps working.
- **Forced-Unlock (`强解`) `fastbootd` (`fbd`) Workflow**: Real-hardware verified on **OPPO Pad 4 Pro `OPD2409` 512 GB / 16 GB (`OPD2409_16.0.10.600`)** where stock `abl_a` drops out of Bootloader Fastboot in 0.5s. Repartitioning via on-device `/system/bin/sgdisk` + immediate `reboot fastboot` + `fastbootd` erase/flash (`tools/flash-via-fbd.py`) works reliably without engineering ABL or `fastboot boot`, while never touching `recovery_a`, `persist`, or slot B.
