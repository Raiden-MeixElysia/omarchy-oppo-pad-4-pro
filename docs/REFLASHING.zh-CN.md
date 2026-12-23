# 重刷 Omarchy，或只装 Omarchy

[English](REFLASHING.md) | **简体中文**

适用于已经有 `linux_rootfs`（或装过 `onepluspad-2pro-macos` 的 macOS 分区）的平板。它会替换 `userdata` 之后的所有分区，不移动也不改变 `userdata`，全程不需要 Android。从原厂 Android 首次安装请看 [FLASHING.zh-CN.md](FLASHING.zh-CN.md)。

> **会清空 `/`、`/home`；加 `--erase-macos` 时也会清空 macOS。** 操作失误可能导致平板无法开机。电脑上的 `device-backup/` 务必留好，救机要靠它。

## 测试情况

| 内容 | 状态 |
|---|---|
| 用写死的扇区执行这些步骤：在一台 512 GB / 16 GB 的 OPD2409 上，先用 80 GiB 系统分区替换 macOS，再改为 40 GiB 重刷 | 已实机完成，写入内容全部读回校验 |
| `partition.py` 从分区表算出相同的扇区 | 只做过离线测试（`python3 tools/reflash/test_partition.py`） |
| 本仓库里通用化后的脚本，完整跑一遍 | **尚未上机** |
| 256 GB 机型、OPD2413 | **未测试** |

正式执行前，请务必看清第 3 步的演练结果。

## 准备

- Release 里的或自己构建的 `rootfs.squashfs`。
- 这台平板自己的 `device-backup/`，由 `flash-via-fbd.py --phase backup` 生成（`boot_a`、`init_boot_a`、`vendor_boot_a`、`sensors.tar`、`soc0/`）。
- [yzddmr6/onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos/releases) 的 `installer.img`。这里只借用它的 RAM 系统和 USB 串口，不会安装 macOS。我们用的是改过 ramdisk、并按本机 `boot_a` 版本信息重新签名的 v0.14.0；官方原版 v0.14.0 和 v0.14.1 没有这样试过。
- Windows + WSL2、USB 数据线，电量至少 50%（一次约耗 8%）。

下文的 `tablet>` 命令都通过串口执行：

```powershell
.\tools\reflash\installer-serial.ps1 -Serial $SERIAL -Cmd '<命令>'
.\tools\reflash\installer-serial.ps1 -Serial $SERIAL -Upload <文件> -Remote /run/<文件>
```

## 1. 启动 RAM 安装器

在正在运行的 Omarchy 里，把 `installer.img` 和 `park-installer.sh` 拷到平板，然后：

```bash
sudo bash park-installer.sh "$SERIAL" installer.img <安装器 sha256>   # 结尾必须是 PARK-OK
sudo reboot
```

它会恢复原厂 `init_boot`/`vendor_boot`，并把安装器写入 `boot_a`；写入失败时会换回 Omarchy 的启动文件。如果安装器起不来，用实体键进 recovery，再进 fastbootd，把 Omarchy 的三个启动镜像刷回 `boot_a`、`init_boot_a`、`vendor_boot_a`。

**从这里开始不要碰平板屏幕**，“按住开始”会安装 macOS。

## 2. 防休眠，打开 USB 网络

安装器闲置 15 分钟会重启。把 `partition.py`、`receive.py`、`usb-network.sh`、`finish.sh` 上传到 `/run`，然后：

```sh
tablet> (while :; do cut -d. -f1 /proc/uptime >/run/installer-active; sleep 60; done) </dev/null >/dev/null 2>&1 &
tablet> sh /run/usb-network.sh </dev/null >/run/ncm.log 2>&1 &
```

串口会断开几秒。恢复后要在 120 秒内执行下面的命令，否则 USB 网络会自动撤销：

```sh
tablet> : >/run/ncm-ok
tablet> python3 /run/receive.py </dev/null >/run/recv.log 2>&1 &
```

## 3. 演练分区

```sh
tablet> python3 /run/partition.py --serial <序列号> --root-gib 40 --installer-sha256 <sha256>
```

它只列出保留、删除和新建哪些分区，不写入任何东西。替换 macOS 时加 `--erase-macos`。记下两个分区的字节数。

## 4. 制作这台平板的镜像（WSL）

按 [FLASHING.zh-CN.md](FLASHING.zh-CN.md) 的步骤 A5 做到 `install-images.sh` 为止，`ROOT_BYTES` 和 `DATA_BYTES` 用演练给出的数字。然后用下面的命令代替 `ext2simg`：

```bash
python3 tools/reflash/pack-image.py "$WORK/images/linux_rootfs.raw" rootfs.zst
python3 tools/reflash/pack-image.py "$WORK/images/linux_data.raw" data.zst
```

## 5. 正式分区并写入

```sh
tablet> python3 /run/partition.py --serial <序列号> --root-gib 40 --installer-sha256 <sha256> --erase-linux   # 结尾必须是 PART-OK
```

在电脑上执行。接收端会先把分区清零，这台平板的清零是真实写盘，约 400 GiB 的 `/home` 要 15–20 分钟：

```powershell
$if = (Get-NetAdapter | Where-Object MacAddress -eq '02-50-49-77-00-01').ifIndex
python tools\reflash\send.py $if image data.zst   linux_data   /dev/sda17 <DATA_BYTES>
python tools\reflash\send.py $if image rootfs.zst linux_rootfs /dev/sda16 <ROOT_BYTES>
```

分区号以演练输出为准。两条都必须返回 `"ok": true`，表示每一块都已读回校验。

## 6. 写启动文件并重启

```sh
tablet> sh /run/finish.sh     # 结尾必须是 FINAL-OK
tablet> reboot -f
```

`boot_a` 最后才写，在那之前中断都会回到安装器，从第 2 步重来即可。
