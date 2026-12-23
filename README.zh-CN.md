# omarchy-oppo-pad-4-pro

[English](README.md) | **简体中文**

为 **OPPO Pad 4 Pro（`OPD2409`，代号 `erhai`，骁龙 8 至尊版 / SM8750P，`oplusboot.prjname=24924`）** 打造的完整 **Omarchy 4.6.2**（Arch Linux ARM `aarch64` + Hyprland 0.57.2 + Quickshell）适配工程、构建工具链与双系统刷机教程（同时兼容一加平板 2 Pro `OPD2413` / `prjname=24926`）。

> **实机验证通过**：已在 **OPPO Pad 4 Pro（`OPD2409`，512 GB UFS 4.0 / 16 GB 内存，ColorOS 16 `OPD2409_16.0.10.600`）** 实机一次点亮并全部功能正常工作——包括**强解 BL、没有 Bootloader Fastboot / 工程 ABL** 的机器，也已通过本仓库提供的 **`fastbootd`（`fbd`）+ KernelSU** 方案实机验证跑通！

---

## 核心特性与硬件支持状态

| 子系统 | 状态 | 适配说明 |
|---|---|---|
| **桌面与系统** | ✅ 已实机验证 | 官方 **Omarchy 4.6.2**（`omarchy-4.6.2-1`、`omarchy-settings-4.6.2-1`、Hyprland 0.57.2、Quickshell、`greetd` 自动登录） |
| **Linux 内核** | ✅ 已实机验证 | `yzddmr6/linux-sm8750`（`v7.4-rc2`, `e87020348141`）+ `chinaozy` 7 个社区补丁（HDMI codec、ASoC 6 扬声器、CPS8601 手写笔无线充电、NT36536 `pen_type`） |
| **显示与 GPU** | ✅ 已实机验证 | 3392×2400（`DSI-1` `2x` HiDPI 缩放）+ Adreno 830 定制 Mesa 26.2.6（`erhai-mesa`, `glvnd=enabled`, Freedreno / Turnip Vulkan 1.4）+ Chrome 经 Zink/Turnip 渲染（`/usr/bin/erhai-google-chrome`）：硬件加速正常，GPU 进程不再崩溃 |
| **视频硬解** | ✅ 已实机验证 | 高通 Iris VPU 3.5 VA-API 硬件解码（`erhai-iris-vaapi` + `erhai-video-defaults`） |
| **触控 / 手写笔 / 键盘** | ✅ 已实机验证 | 多点触控（`NVTCapacitiveTouchScreen`）、手写笔（`NVTCapacitivePen`）、官方磁吸键盘/触控板/合盖休眠、磁吸键盘插拔自动开关 `squeekboard` 虚拟键盘（`Super+Shift+K`） |
| **传感器与自动旋转** | ✅ 已实机验证 | 高通 SSC 传感器（`erhai-sensors` + `erhai-sensors-gate` 启动重试）+ Hyprland 自动旋转（`Super+Shift+R`，接磁吸键盘自动锁定横屏） |
| **6 扬声器音频** | ✅ 已实机验证 | AudioReach 拓扑 + UCM2（`erhai-audio`），扩展支持 Hyprland 屏幕方向动态声道旋转（`erhai-speaker-rotation`） |
| **无线与电源** | ✅ 已实机验证 | Wi-Fi 7（`ath12k`）、蓝牙、99 个校验 SM8750 固件（`erhai-firmware`）、SM8750P TuneD 调度策略（`tuned` + `tuned-ppd`）、s2idle 休眠 |
| **双系统无缝切换** | ✅ 已实机验证 | ABL 原生直启 + KernelSU `erhai-switch` 模块（`erhai-switch-opd2409.zip`，已修复 KernelSU busybox `svc` 与桌面 inhibitor 阻止重启问题）——**无需 TWRP 或 Mu-Silicium UEFI** |
| **中文开箱即用** | ✅ 已实机验证 | 预置 `zh-CN` 简体中文界面、`cn` 国内源（`pkgs.omarchy.cn` / `arm-stable-mirror.omarchy.cn`）、`jade-horse` 主题、`fcitx5` 中文输入法及免键盘自动登录（`omarchy` / `omarchy`） |

---

## 双系统架构与两种刷入路线

本工程采用 **ABL 原生直启**（通过 `erhai-switch` 在活动 A/B 槽位轮换 AVB RSA-4096 签名的 GKI v4 启动三件套 `boot` / `init_boot` / `vendor_boot`）+ 两个标准 GPT ext4 分区（`linux_rootfs` 挂载 `/`、`linux_data` 挂载 `/home`），支持两种刷入路线：

1. **路线 A：`fastbootd`（`fbd`）+ KernelSU（强解无 Bootloader Fastboot 机型推荐，已实机跑通）**
   - 适用于原厂 `abl_a` 只有 0.5 秒 Fastboot 窗口、无法刷工程 ABL 且无法 `fastboot boot` 的强解设备。
   - 使用平板自带 `/system/bin/sgdisk`（KernelSU Root）+ `fastbootd`（`adb reboot fastboot`）完成分区、擦除 `userdata`/`metadata` 与刷入 `linux_rootfs.simg` + `linux_data.simg`，Windows + WSL 全程**不需要 `usbipd`**。
2. **路线 B：工程 ABL + `fastboot boot` RAM 临时桌面**
   - 标准 `yzddmr6` / `shenlei99132` 流程，通过 `setup-boot.img` + USB NCM SSH 运行 `prepare-dualboot.py` 与 `install.py`。

**512 GB 机型默认最大化 Omarchy 分区方案**（保留原厂系统分区不动）：
- **Android `userdata`**：默认 **`24 GiB`**（安全余量充足，可通过 `--android-gib` 自定义，上游最小安全底线 `16 GiB`）
- **Omarchy `linux_rootfs` (`/`)**：默认 **`40 GiB`**（可通过 `--root-gib` 自定义）
- **Omarchy `linux_data` (`/home`)**：剩余全部约 **`395.9 GiB`**
- **Omarchy 合计可用**：**约 `435.9 GiB`（≈ `468.0 GB`）**

---

## 完整教程与技术文档

| 文档 | 简体中文 | English |
|---|---|---|
| **刷机与双系统完整教程**（含路线 A `fbd` 强解实机流程 + 路线 B 工程 ABL 流程 + 救援回滚） | [docs/FLASHING.zh-CN.md](docs/FLASHING.zh-CN.md) | [docs/FLASHING.md](docs/FLASHING.md) |
| **重刷与只装 Omarchy**（平板已有 `linux_rootfs`，不需要 Android） | [docs/REFLASHING.zh-CN.md](docs/REFLASHING.zh-CN.md) | [docs/REFLASHING.md](docs/REFLASHING.md) |
| **从零构建刷机包教程**（WSL2 / Ubuntu Linux 全流程编译） | [docs/BUILDING.zh-CN.md](docs/BUILDING.zh-CN.md) | [docs/BUILDING.md](docs/BUILDING.md) |
| **硬件差异与 Omarchy 4.6.2 适配技术说明** | [docs/ADAPTATION.zh-CN.md](docs/ADAPTATION.zh-CN.md) | [docs/ADAPTATION.md](docs/ADAPTATION.md) |

---

## 快速上手

### 1. 从源码构建完整刷机包（WSL2 Ubuntu 24.04/26.04 或 x86_64 Linux）

先按 [docs/BUILDING.zh-CN.md](docs/BUILDING.zh-CN.md) 安装宿主依赖并拉取上游参考仓库，随后运行：

```bash
bash tools/build-all.sh
```

脚本会自动编译 SM8750/erhai Linux 7.4-rc2 内核、ABL DTB、AVB 签名启动三件套、全部 14 个 `erhai-*.pkg.tar.zst`（含 Adreno 830 Mesa 26.2.6、Iris VA-API 硬解、高通 SSC 传感器）、完整版 Omarchy 4.6.2 `rootfs.squashfs`、`setup-boot.img` 以及 KernelSU 双系统切换模块 `erhai-switch-opd2409.zip`。

### 2. 刷入 OPPO Pad 4 Pro（`OPD2409`）

请详细阅读 [docs/FLASHING.zh-CN.md](docs/FLASHING.zh-CN.md)：
- **动分区前务必完整备份**：`abl_a`、`boot_a`、`init_boot_a`、`vendor_boot_a`、`dtbo_a`、`vbmeta_a`、`recovery_a`、`persist`、`metadata`、完整 GPT（`gpt-stock.bin`）以及平板上当前的 KernelSU Manager APK！
- 如果电脑同时连接了多台 Android 设备，**所有 `adb` / `fastboot` 命令必须指定 `-s <平板序列号>`**。

### 3. 双系统一键切换

- **Omarchy → Android（ColorOS）**：在应用启动器搜索「**切换到 Android (ColorOS)**」点击，或在终端执行：
  ```bash
  sudo erhai-switch to-android
  ```
- **Android（ColorOS）→ Omarchy**：打开 **KernelSU 管理器 → 模块 → `Oppomarchy dual boot switch (OPD2409/erhai)` → 点击「操作」按钮**，或在 Root Shell 执行：
  ```bash
  su -c '/data/adb/modules/erhai_switch/system/bin/erhai-switch to-ubuntu'
  ```

---

## 仓库目录结构

```text
├── docs/                                # 中英双语刷机、构建与技术适配文档
├── packaging/
│   ├── VERSION                          # 项目发布版本号
│   ├── installation.json                # 已验证的 OPD2409 / OPD2413 ColorOS 固件指纹
│   ├── omarchy-desktop/source.json      # Omarchy 4.6.2 aarch64 全量包清单与国内/全球源
│   ├── erhai-audio/                     # 扩展支持 Hyprland 的 6 扬声器声道旋转脚本
│   ├── erhai-omarchy-support/           # 平板 Hyprland Lua 配置、屏幕键盘、自动旋转、Chrome 包装器与传感器重试
│   ├── erhai-device-support/            # Arch 设备支持覆盖配置
│   ├── erhai-release-notifier/          # 上游版本更新提醒服务
│   └── install-scripts/                 # pacman 安装钩子脚本
├── patches/kernel/                      # 7 个社区验证的 SM8750/erhai 内核补丁
├── switcher/                            # KernelSU 切换模块打包器（build-switcher-zip.py）与部署脚本
└── tools/                               # 构建、分区、fbd 刷机与安装脚本
```

---

## 参考仓库与致谢（Reference Repositories）

本项目的顺利适配离不开 SM8750/erhai Linux 社区与 Omarchy 上游开发者的卓越贡献，特此致谢：

| 参考仓库 | 贡献与参考内容 |
|---|---|
| [shenlei99132/oppo-pad-4-pro-mainline](https://github.com/shenlei99132/oppo-pad-4-pro-mainline) | **OPPO Pad 4 Pro（`OPD2409` / `prjname=24924`）** 适配基础、动态 `userdata` 起始扇区（`3643624`）、`erhai-sensors-gate` 启动重试 drop-in，以及 KernelSU busybox `svc` 与桌面 inhibitor 重启修复 |
| [yzddmr6/onepluspad-2pro-mainline](https://github.com/yzddmr6/onepluspad-2pro-mainline) | 核心 `erhai` 主线硬件栈、ABL DTB 符号注入工具、AVB 启动三件套签名、固件校验清单、AudioReach 6 扬声器拓扑、Adreno 830 Mesa / Iris VA-API / SSC 传感器构建配方、`erhai-switch` 与安装器 |
| [yzddmr6/linux-sm8750](https://github.com/yzddmr6/linux-sm8750) | SM8750P / `erhai` Linux `v7.4-rc2` 主线内核源码 |
| [chinaozy/onepluspad-2pro-archlinuxarm](https://github.com/chinaozy/onepluspad-2pro-archlinuxarm) | Arch Linux ARM `.pkg.tar.zst` 打包框架（`glvnd=enabled` Mesa、Arch initramfs、硬件元包）与 7 个实机验证内核补丁（HDMI codec、ASoC、CPS8601 手写笔充电、NT36536 `pen_type`） |
| [TheMojoMan/oneplus-erhai-omarchy](https://github.com/TheMojoMan/oneplus-erhai-omarchy) | 平板端 Omarchy 桌面交互参考（HiDPI 缩放、`squeekboard` 屏幕键盘与触控/手写笔旋转体验） |
| [omacom/omarchy](https://github.com/omacom/omarchy) & [omacom/omarchy-iso](https://github.com/omacom/omarchy-iso) | 官方 **Omarchy 4.6.2**（`aarch64` 官方源、Hyprland Lua 配置、Quickshell、`zh-CN`/`cn` 本地化与镜像、`omarchy-provision-user`、`omarchy-system-login`） |

---

## 免责声明与开源协议

- 调整 GPT 分区表与刷写启动镜像具有一定风险，**切勿修改 `recovery_a`、`persist` 或 B 槽分区**，操作前请务必离线妥善保存全部原厂备份。
- 本仓库**不包含**任何高通/OPPO 专有闭源固件镜像或工程 ABL 文件。
- 本仓库遵循 **GPL-2.0-only** 协议开源（与上游 `onepluspad-2pro-mainline` 及 `onepluspad-2pro-archlinuxarm` 保持一致，部分脚本保留其原始 SPDX 声明），详见 [LICENSE](LICENSE)。
