# OPPO Pad 4 Pro（`OPD2409`）刷入 Omarchy 4.6.2 完整教程

[English](FLASHING.md) | **简体中文**

> **重要提醒**：首次划分双系统分区会清空 Android `userdata`（恢复出厂设置）。动分区前请务必备份个人数据，并拉取校验原厂 `abl_a`、`boot_a`、`init_boot_a`、`vendor_boot_a`、`dtbo_a`、`vbmeta_a`、`recovery_a`、`persist`、`metadata`、完整 GPT（`gpt-stock.bin`）以及平板上的 KernelSU 管理器 APK。**全程绝不要修改 `recovery_a`、`persist` 或 B 槽分区！**

---

## 零、前置核对与刷机路线选择

1. **通过 ADB 核对设备信息**（若电脑同时连了多台 Android 设备，**所有 `adb` / `fastboot` 命令务必带 `-s <序列号>`**！）：
   ```bash
   adb devices -l
   export SERIAL=<你的OPD2409序列号>
   adb -s "$SERIAL" shell getprop ro.product.model            # 应为 OPD2409（或 OPD2413）
   adb -s "$SERIAL" shell getprop ro.boot.prjname             # OPD2409 为 24924，OPD2413 为 24926
   adb -s "$SERIAL" shell getprop ro.boot.slot_suffix         # 必须为 _a
   adb -s "$SERIAL" shell getprop ro.boot.verifiedbootstate   # 应为 orange（已解锁）
   ```
2. **已解锁 Bootloader + Android 侧 Root**：
   - 推荐 **KernelSU**（修补在 `init_boot_a` 中）；Magisk 也可（用 `install.py` 时加 `--su-bin /debug_ramdisk/su`）。
   - 在 KernelSU 管理器 →「超级用户」中开启 `Shell`（`com.android.shell`）Root 权限。
3. **选择适合你设备的刷入路线**：
   - **路线 A（推荐 / 强解机实机验证通过）：`fastbootd`（`fbd`）+ KernelSU 方案**
     适合**强解 BL、没有工程 ABL / `adb reboot bootloader` 0.5 秒闪退**的设备，**无需 `fastboot boot`，Windows + WSL 全程不需要 `usbipd`**。已在 512 GB / 16 GB `OPD2409_16.0.10.600(CN01)` 实机一次刷通！
   - **路线 B（有工程 ABL 常驻 Fastboot）：RAM 临时桌面方案**
     适合已刷入工程 `abl.img` 且 `fastboot devices` 常驻不掉线的设备。

---

## 路线 A：`fastbootd`（`fbd`）+ KernelSU 刷入教程（强解无工程 ABL 推荐）

> 原理：`fbd` 即运行在 `recovery_a` 中的用户态 `fastbootd`，不受原厂 0.5 秒 ABL 限制，常驻在线且支持 `erase userdata`/`metadata` 以及直接 `flash linux_rootfs` / `linux_data`。

### 步骤 A1：无损验证 `fastbootd`（`fbd`）可用性

```bash
adb -s "$SERIAL" reboot fastboot
fastboot -s "$SERIAL" getvar is-userspace      # 应返回 is-userspace: yes
fastboot -s "$SERIAL" getvar unlocked          # 应返回 unlocked: yes
fastboot -s "$SERIAL" getvar current-slot      # 应返回 current-slot: a
fastboot -s "$SERIAL" reboot                   # 重启回 Android
```

### 步骤 A2：全量备份原厂关键分区、完整 GPT、传感器与 KernelSU APK

在 Windows PowerShell 或 Linux 终端执行（全程只读无损，带 SHA-256 读回校验）：

```bash
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --backup-dir device-backup \
  --phase backup
```

备份目录 `device-backup/` 将自动保存并校验：
- 9 大原厂分区镜像：`abl_a.img`、`boot_a.img`、`init_boot_a.img`、`vendor_boot_a.img`、`dtbo_a.img`、`vbmeta_a.img`、`recovery_a.img`、`persist.img`、`metadata.img`
- 完整标准 GPT 备份：`gpt-stock.bin` 与可读分区表 `sda-sgdisk-print.txt`
- 本机专属传感器校准：`sensors.tar` 与 `soc0/`
- 当前平板的 KernelSU 管理器 APK（`ksu-backup/me.weishu.kernelsu.apk`），方便擦除 `userdata` 后一键装回（KernelSU 内核本身在 `init_boot_a` 里，不会被擦掉）。

### 步骤 A3：划分双系统分区并在 `fbd` 中擦除 `userdata` / `metadata`

512 GB 机型默认保留 **24 GiB** 给 Android `userdata`（实测 ColorOS 16 首启仅用 3.8 GB，余量充裕）、**40 GiB** 给 Omarchy `/`（`linux_rootfs`），剩余约 **395.9 GiB** 全部给 Omarchy `/home`（`linux_data`）——**Omarchy 合计可用约 `435.9 GiB`（≈ `468.0 GB`）**！

1. **先 Dry-Run 预览精确分区方案**（不写入任何数据）：
   ```bash
   python3 tools/flash-via-fbd.py \
     --serial "$SERIAL" \
     --backup-dir device-backup \
     --android-gib 24 --root-gib 40 \
     --phase partition
   ```
   起止扇区由脚本读取平板真实分区表自动计算，12 GB 与 16 GB 内存版都不用手动换算。
   *（256 GB 机型可按需调整，例如 `--android-gib 24 --root-gib 60` 或 `--android-gib 80 --root-gib 50`。）*

2. **确认无误后正式分区并进入 `fbd` 擦除 Android 数据**：
   ```bash
   python3 tools/flash-via-fbd.py \
     --serial "$SERIAL" \
     --backup-dir device-backup \
     --android-gib 24 --root-gib 40 \
     --phase partition --erase-android
   ```
   脚本会自动调用平板 `/system/bin/sgdisk` 写入新 GPT 并执行 `sgdisk --verify` 校验 → 立即重启进 `fastbootd` 让内核重读新分区表 → 核对 `userdata` / `linux_rootfs` / `linux_data` 精确字节数 → 擦除 `userdata` 与 `metadata` → 重启进入全新的 ColorOS 16。

### 步骤 A4：跳过开机向导、装回 KernelSU APK 与双系统切换模块

1. 在平板上快速跳过 ColorOS 16 开机向导进入桌面。
2. 重新进入 **设置 → 关于平板 → 版本信息（连点 7 次版本号）→ 开发者选项 → 打开 USB 调试** 并允许本机调试。
3. 装回刚才备份的 KernelSU 管理器 APK，并推送 `erhai-switch-opd2409.zip`：
   ```bash
   adb -s "$SERIAL" install -r device-backup/ksu-backup/me.weishu.kernelsu.apk
   adb -s "$SERIAL" push release/erhai-switch-opd2409.zip /sdcard/Download/
   ```
4. 在平板打开 **KernelSU 管理器**：
   - 确认主页显示「**工作中**」；
   - 进入「**超级用户**」→ 授权 **`Shell`（`com.android.shell`）**；
   - 进入「**模块 → 安装**」→ 选择 **`Download/erhai-switch-opd2409.zip`** → 点击「**重启**」。

### 步骤 A5：在 WSL2 / Linux 中合成含本机传感器校准的 sparse 镜像

> **WSL2 关键提示**：请务必把 `$WORK` 放在 WSL 原生 ext4 目录（如 `$HOME/oppomarchy-install`），**不要放在 `/mnt/c` 或 `/mnt/e`**，否则在 Windows NTFS 上对 ~396 GiB 的 sparse 镜像执行 `mke2fs` 会非常慢甚至占满硬盘。

在 WSL2 / Linux 中执行（请确认 `ROOT_BYTES` 和 `DATA_BYTES` 与你平板实际分区字节数一致；512 GB 默认 `24G / 40G` 即为 `42949672960` 与 `425059135488`）：

```bash
export SERIAL=<你的OPD2409序列号>
export WORK="$HOME/oppomarchy-install"
export BACKUP="/mnt/e/Oppomarchy/device-backup"
export REL="/mnt/e/Oppomarchy/release"
export FLASH_OUT="/mnt/e/Oppomarchy/flash-images"
export ROOT_BYTES=42949672960
export DATA_BYTES=425059135488   # 可用 adb -s $SERIAL exec-out su -c 'blockdev --getsize64 /dev/block/by-name/linux_data' 核对

rm -rf "$WORK" && mkdir -p "$WORK/android" "$WORK/soc0" "$FLASH_OUT"
cp "$BACKUP/boot_a.img" "$WORK/android/boot.img"
cp "$BACKUP/init_boot_a.img" "$WORK/android/init_boot.img"
cp "$BACKUP/vendor_boot_a.img" "$WORK/android/vendor_boot.img"
(cd "$WORK/android" && sha256sum boot.img init_boot.img vendor_boot.img > SHA256SUMS)
cp "$BACKUP/sensors.tar" "$WORK/sensors.tar"
cp -a "$BACKUP/soc0/." "$WORK/soc0/"
printf '{"serial":"%s","partition_layout":"fbd"}\n' "$SERIAL" > "$WORK/installation.json"

WORK_DIR="$WORK" INPUT_FILE="$REL/rootfs.squashfs" \
  bash tools/lib/install-images.sh "$ROOT_BYTES" "$DATA_BYTES" "" 0 0

# 用 AOSP ext2simg 转为紧凑 Android sparse 镜像（仅写入已分配块，大幅缩短刷写时间）
ext2simg "$WORK/images/linux_rootfs.raw" "$FLASH_OUT/linux_rootfs.simg"
ext2simg "$WORK/images/linux_data.raw"   "$FLASH_OUT/linux_data.simg"
```

### 步骤 A6：通过 `fbd` 刷入 Omarchy 分区并切换启动

```bash
# 1. 自动进 fbd 刷入 linux_rootfs.simg 与 linux_data.simg，回 Android 执行 erhai-switch verify 校验
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --backup-dir device-backup \
  --flash-dir flash-images \
  --phase flash

# 2. 写入 AVB 签名的 Omarchy 4.6.2 启动三件套并重启进入 Omarchy！
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --phase switch
```

等待约 15–30 秒，平板将直接点亮并自动登录进入 **Omarchy 4.6.2** 桌面！

---

## 路线 B：工程 ABL（常驻 Bootloader Fastboot）刷入教程

如果你的平板已刷入工程 `abl.img` 且 `fastboot -s "$SERIAL" devices` 可稳定停留 30 秒以上：

1. **向 `setup-boot.img` 注入 Ed25519 SSH 公钥**：
   ```bash
   python3 tools/authorize-setup-ssh.py \
     release/setup-boot.img \
     ~/.ssh/id_ed25519.pub \
     release/setup-boot-auth.img
   ```
2. **切分 `rootfs.squashfs`（64 MiB 分片）并启动本地 8088 HTTP 服务**：
   ```bash
   mkdir -p /tmp/oppomarchy-http/rootfs.squashfs.parts
   ln -sf "$(realpath release/rootfs.squashfs)" /tmp/oppomarchy-http/rootfs.squashfs
   ln -sf "$(realpath tools/prepare-dualboot.py)" /tmp/oppomarchy-http/prepare-dualboot.py
   split -b 64M -d release/rootfs.squashfs /tmp/oppomarchy-http/rootfs.squashfs.parts/part
   python3 -m http.server 8088 --bind 0.0.0.0 --directory /tmp/oppomarchy-http
   ```
3. **`fastboot boot` 进入 RAM 临时桌面并配置 USB NCM 网络（`192.168.77.10/24`）**：
   ```bash
   fastboot -s "$SERIAL" boot release/setup-boot-auth.img
   ```
   - Linux 主机：`sudo ip address replace 192.168.77.10/24 dev enx020000770001`
   - Windows 主机（管理员 PowerShell）：运行 `.\tools\setup-ncm-windows.ps1`
4. **SSH 登录平板（`root@192.168.77.2`）、拉回 GPT 备份并分区**：
   ```bash
   ssh -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no root@192.168.77.2
   /usr/bin/busybox wget -O /run/prepare-dualboot.py http://192.168.77.10:8088/prepare-dualboot.py
   python3 /run/prepare-dualboot.py                      # Dry-Run 并生成 /run/erhai-gpt-backup.*
   # 务必先把 /run/erhai-gpt-backup.bin 和 .json 拉回电脑保存！
   python3 /run/prepare-dualboot.py --erase-android && reboot bootloader
   ```
   随后在 Fastboot 执行：
   ```bash
   fastboot -s "$SERIAL" erase userdata
   fastboot -s "$SERIAL" erase metadata
   fastboot -s "$SERIAL" reboot
   ```
5. **部署切换模块并使用 `tools/install.py` 完成刷入**：
   ```bash
   bash switcher/deploy-switcher.sh "$SERIAL" release/erhai-switch-opd2409.zip
   adb -s "$SERIAL" reboot

   export WORK="$HOME/oppomarchy-install-opd2409"
   python3 tools/install.py --serial "$SERIAL" --work "$WORK" --phase check-device --allow-untested-firmware
   python3 tools/install.py --serial "$SERIAL" --work "$WORK" --phase backup       --allow-untested-firmware
   python3 tools/install.py --serial "$SERIAL" --work "$WORK" --phase prepare --rootfs release/rootfs.squashfs --allow-untested-firmware
   python3 tools/install.py --serial "$SERIAL" --work "$WORK" --phase install --erase-linux --allow-untested-firmware
   ```

---

## 首次进入 Omarchy 4.6.2 与日常操作

- **默认账户**：`omarchy` / `omarchy`（已配置 `greetd` 免键盘自动登录；`sudo` 密码同为 `omarchy`，进桌面后建议 `passwd` 修改）。
- **中文与输入法**：已预置 `zh-CN` 简体中文界面、`cn` 国内软件源（`pkgs.omarchy.cn` / `arm-stable-mirror.omarchy.cn`）、`jade-horse` 主题与 `fcitx5` 中文输入法。如需切换英文可执行 `omarchy-language en`。
- **屏幕键盘（`squeekboard`）**：未接磁吸键盘时自动启用，接上磁吸键盘自动隐藏；手动开关可在应用菜单搜索「屏幕键盘开关 (OSK)」或按 `Super + Shift + K`。
- **自动旋转**：自动同步旋转屏幕（`DSI-1`）、触控坐标、手写笔坐标与 6 扬声器声道；接磁吸键盘时自动锁定横屏。手动开关：`Super + Shift + R`。
- **双系统切换**：
  - **Omarchy → Android**：应用菜单搜索「**切换到 Android (ColorOS)**」点击，或终端运行 `sudo erhai-switch to-android`。
  - **Android → Omarchy**：KernelSU 管理器 → 模块 → 点击 **`Oppomarchy dual boot switch (OPD2409/erhai)`** 的「操作」按钮，或执行 `su -c '/data/adb/modules/erhai_switch/system/bin/erhai-switch to-ubuntu'`。
- **系统安全更新**：`/etc/pacman.conf` 已通过 `IgnorePkg` 保护平板专用内核、固件、Adreno 830 Mesa 与 `tuned-ppd`，正常执行 `sudo pacman -Syu` 或 Omarchy 更新不会覆盖平板驱动。

---

## 救援与回滚

如果刷入后无法启动 Linux，进入 `fastbootd`（或 Bootloader Fastboot）刷回备份的原厂三件套即可立即回到 ColorOS：

```bash
fastboot -s "$SERIAL" flash boot_a        device-backup/boot_a.img
fastboot -s "$SERIAL" flash init_boot_a   device-backup/init_boot_a.img
fastboot -s "$SERIAL" flash vendor_boot_a device-backup/vendor_boot_a.img
fastboot -s "$SERIAL" reboot
```

`linux_rootfs` 与 `linux_data` 分区中的数据不受影响。
