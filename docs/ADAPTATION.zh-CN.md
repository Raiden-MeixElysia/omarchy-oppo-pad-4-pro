# OPPO Pad 4 Pro（`OPD2409`）× Omarchy 4.6.2 适配技术说明

[English](ADAPTATION.md) | **简体中文**

## 1. 六个参考仓库的整合分工

1. **`yzddmr6/linux-sm8750`（`e87020348141`, `v7.4-rc2`）**：SM8750P / `erhai` 主线内核基线（3392×2400 屏幕、触控、Wi-Fi 7 `ath12k`、蓝牙、USB-C DP Alt Mode、6 扬声器 AudioReach、GunyahVM、s2idle 休眠）。
2. **`chinaozy/onepluspad-2pro-archlinuxarm`**：
   - 7 个经过实机验证的内核补丁（HDMI codec probe/remove 保护、ASoC 6 扬声器探测修复、CPS8601 手写笔无线充电 4 个补丁、NT36536 `pen_type` sysfs 补丁）。
   - Arch Linux ARM `.pkg.tar.zst` 打包工具链（`erhai-kernel`、`erhai-firmware`、`erhai-mesa` `-Dglvnd=enabled`、`erhai-sensors`、`erhai-iris-vaapi`、`erhai-audio`、`erhai-device-support`、`erhai-debug`）与 Arch initramfs。
3. **`shenlei99132/oppo-pad-4-pro-mainline`**：
   - **OPPO Pad 4 Pro（`OPD2409` / `oplusboot.prjname=24924`）** 专属适配：接受 `24924` 项目号、`OPD2409` 机型标识、ColorOS 16 OPD2409 固件指纹、动态 `userdata` 起始扇区（OPD2409 为 LBA `3,643,624`，OPD2413 为 `3,617,586`）。
   - `erhai-sensors-gate.service.d/retry.conf` 传感器就绪重试 drop-in。
   - KernelSU 双系统切换修复：Android 端使用 `/system/bin/svc power reboot || /system/bin/reboot` 避免被 KernelSU busybox `svc` 拦截；Linux 端使用 `systemctl reboot || systemctl reboot -i` 避免桌面会话 inhibitor 阻止重启。
4. **`omacom/omarchy` v4.6.2 & `omacom/omarchy-iso`**：
   - 官方 `aarch64` 稳定仓库（`pkgs.omarchy.cn/stable/aarch64` & `arm-stable-mirror.omarchy.cn`），直接安装 `omarchy-4.6.2-1`、`omarchy-settings-4.6.2-1`、Hyprland `0.57.2-12.1`、Quickshell 及全部 `omarchy-base.packages`（经 `aarch64` 包名映射：`nvim→neovim`、`vi→ex-vi-compat`、`dotnet-runtime→dotnet-runtime-bin`）。
   - 预置 `/etc/omarchy/language = zh-CN` 与 `/etc/omarchy/region = cn`，运行官方 `OMARCHY_SETUP_CONTEXT=iso-chroot omarchy-provision-user --first-install` 完成主题（`jade-horse`）、`fcitx5` 中文输入法、国内开发镜像与免解锁默认密钥环初始化，并调用 `omarchy-system-login omarchy --autologin` 配置免键盘直登。
5. **`TheMojoMan/oneplus-erhai-omarchy`（平板 Omarchy 体验经验借鉴）**：
   - 3392×2400 面板 `2x` HiDPI 缩放（`DSI-1`）。
   - `squeekboard` 屏幕键盘 + `erhai-pogo-osk-hyprland` 磁吸键盘插拔自动开关。
   - `erhai-hypr-autorotate` 基于 `net.hadess.SensorProxy` 自动同步旋转显示、触控与手写笔坐标，并在磁吸键盘连接时自动锁定横屏。
   - `erhai-speaker-rotation` 扩展支持 Hyprland（`hyprctl -j monitors`），随屏幕方向动态映射 6 扬声器立体声道。

---

## 2. 针对 Omarchy 4.6.2 与强解 OPD2409 的关键处理

- **电源配置（TuneD vs `omarchy-power-profiles-daemon`）**：保留 `erhai-device-support` 针对 SM8750P Oryon 核心和 GunyahVM 调优的 `tuned` + `tuned-ppd`（实现标准 `PowerProfiles` D-Bus 接口，兼容 Omarchy 电源模式切换），排除冲突的 `omarchy-power-profiles-daemon`。
- **Hyprland Lua 架构**：Omarchy 4.6.2 使用 Hyprland 0.57.2 Lua 配置（`~/.config/hypr/hyprland.lua`），`erhai-omarchy-support` 通过 `dofile("/usr/share/erhai-omarchy/hypr-tablet.lua")` 无侵入挂载平板参数。
- **桌面依赖清理**：移除了 `chinaozy` 原本为 KDE 添加的 `libkscreen`、`kcm-about-distrorc`、`kscreenlockerrc`、`powerdevilrc`，将 `erhai-release-notifier` 的 portal 依赖从 `xdg-desktop-portal-kde` 切换为 `xdg-desktop-portal-hyprland`；同时因 Quickshell 内置原生 Polkit 认证弹窗，不额外启动 `polkit-gnome`。
- **ABL + ext4 启动适配**：排除 UEFI / Limine / snapper，屏蔽 `omarchy-shutdown-ramfs.timer` 与 `omarchy-provision-owner.service`，在 `/etc/pacman.conf` 中将 `[omarchy]` 置顶并通过 `IgnorePkg` 保护平板内核、固件、Adreno 830 Mesa 与 `tuned-ppd`。
- **Chrome 改走 Zink**（思路来自 `yzddmr6/onepluspad-2pro-mainline` PR #41）：单指令包装器 `/usr/bin/erhai-google-chrome` 只对 Chrome 设置 `MESA_LOADER_DRIVER_OVERRIDE=zink`，让 OpenGL 经 Turnip 渲染。为此 `erhai-mesa` 编入了 `zink` Gallium 驱动，缺了它 Chrome 会退回软件渲染。旧的 `FD_MESA_DEBUG=flush` 会让 GPU 进程每次启动崩溃 3 次并失去硬件加速（Chrome 159.0.8154.112，Mesa 26.2.6 与 26.3.1 均如此）。`omarchy-launch-browser` / `omarchy-launch-webapp` 对 `Exec=` 首字段的解析不受影响。
- **强解无 Bootloader Fastboot 的 `fastbootd`（`fbd`）方案**：已在 **OPPO Pad 4 Pro `OPD2409` 512 GB / 16 GB（`OPD2409_16.0.10.600`）** 实机验证——在原厂 `abl_a` 0.5 秒退出 Bootloader Fastboot 的情况下，通过 Android Root `/system/bin/sgdisk` + 立即 `reboot fastboot` + `fastbootd` 擦除与刷写（`tools/flash-via-fbd.py`）+ KernelSU `erhai-switch` 即可完整刷入并稳定双系统切换，全程零触碰 `recovery_a`、`persist` 与 B 槽。
