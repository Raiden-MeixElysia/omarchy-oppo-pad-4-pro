# Reflashing Omarchy, or Installing Only Omarchy

**English** | [简体中文](REFLASHING.zh-CN.md)

For a tablet that already has `linux_rootfs` (or the macOS partitions of `onepluspad-2pro-macos`). It replaces everything after `userdata` and never moves or resizes `userdata`. Android is not needed. For a first installation from stock Android use [FLASHING.md](FLASHING.md).

> **This erases `/`, `/home` and, with `--erase-macos`, macOS.** A mistake here can leave the tablet unbootable. Keep `device-backup/` on the computer: it is the way back.

## What has been tested

| | Status |
|---|---|
| These steps with fixed sectors, on one 512 GB / 16 GB OPD2409: 80 GiB root replacing macOS, then 40 GiB root replacing the 80 GiB one | Done on the tablet, every write read back |
| `partition.py` computing the same sectors from the partition table | Offline test only (`python3 tools/reflash/test_partition.py`) |
| The generalized scripts as published here, end to end | **Not yet run on a tablet** |
| 256 GB models, OPD2413 | **Not tested** |

Read the dry run in step 3 carefully before you apply it.

## You need

- `rootfs.squashfs` from the release or your own build.
- `device-backup/` of this tablet from `flash-via-fbd.py --phase backup` (`boot_a`, `init_boot_a`, `vendor_boot_a`, `sensors.tar`, `soc0/`).
- `installer.img` of [yzddmr6/onepluspad-2pro-macos](https://github.com/yzddmr6/onepluspad-2pro-macos/releases). It is used only as a RAM system with a USB serial shell; macOS is not installed. We used the v0.14.0 image with a modified ramdisk, re-sealed with this tablet's `boot_a` version properties. The unmodified v0.14.0 and v0.14.1 images have not been tried from `boot_a` for this.
- Windows with WSL2, a USB cable, and at least 50 % battery (one run used about 8 %).

Every `tablet>` command below goes through the serial shell:

```powershell
.\tools\reflash\installer-serial.ps1 -Serial $SERIAL -Cmd '<command>'
.\tools\reflash\installer-serial.ps1 -Serial $SERIAL -Upload <file> -Remote /run/<file>
```

## 1. Start the RAM installer

From a running Omarchy, copy `installer.img` and `park-installer.sh` to the tablet, then:

```bash
sudo bash park-installer.sh "$SERIAL" installer.img <installer sha256>   # must end with PARK-OK
sudo reboot
```

It restores the stock `init_boot`/`vendor_boot` and puts the installer in `boot_a`. If a write fails it puts Omarchy's boot images back. If the installer does not start, enter recovery with the hardware keys, choose fastbootd, and flash `boot_a`, `init_boot_a` and `vendor_boot_a` from the Omarchy triplet.

**Do not touch the tablet's screen from here on.** "Hold to start" there begins a macOS installation.

## 2. Keep it awake and open USB networking

The installer reboots after 15 idle minutes. Upload `partition.py`, `receive.py`, `usb-network.sh` and `finish.sh` to `/run`, then:

```sh
tablet> (while :; do cut -d. -f1 /proc/uptime >/run/installer-active; sleep 60; done) </dev/null >/dev/null 2>&1 &
tablet> sh /run/usb-network.sh </dev/null >/run/ncm.log 2>&1 &
```

The serial port disappears for a few seconds. Once it is back, run this within 120 seconds, or the network function is removed again:

```sh
tablet> : >/run/ncm-ok
tablet> python3 /run/receive.py </dev/null >/run/recv.log 2>&1 &
```

## 3. Dry-run the layout

```sh
tablet> python3 /run/partition.py --serial <SERIAL> --root-gib 40 --installer-sha256 <sha256>
```

It prints what is kept, deleted and created, and writes nothing. Add `--erase-macos` when replacing macOS. Note the two byte sizes.

## 4. Build the images for this tablet (WSL)

Follow step A5 of [FLASHING.md](FLASHING.md) up to `install-images.sh`, with `ROOT_BYTES` and `DATA_BYTES` from the dry run. Instead of `ext2simg`:

```bash
python3 tools/reflash/pack-image.py "$WORK/images/linux_rootfs.raw" rootfs.zst
python3 tools/reflash/pack-image.py "$WORK/images/linux_data.raw" data.zst
```

## 5. Apply the layout and write

```sh
tablet> python3 /run/partition.py --serial <SERIAL> --root-gib 40 --installer-sha256 <sha256> --erase-linux   # must end with PART-OK
```

On the computer. The receiver zeroes each partition first, which is a real write on this UFS; allow 15-20 minutes for a 400 GiB `/home`:

```powershell
$if = (Get-NetAdapter | Where-Object MacAddress -eq '02-50-49-77-00-01').ifIndex
python tools\reflash\send.py $if image data.zst   linux_data   /dev/sda17 <DATA_BYTES>
python tools\reflash\send.py $if image rootfs.zst linux_rootfs /dev/sda16 <ROOT_BYTES>
```

Use the partition numbers the dry run printed. Both must report `"ok": true`; every block has then been read back.

## 6. Write the boot images and reboot

```sh
tablet> sh /run/finish.sh     # must end with FINAL-OK
tablet> reboot -f
```

`boot_a` is written last, so an interruption before that returns to the installer and you can start again from step 2.
