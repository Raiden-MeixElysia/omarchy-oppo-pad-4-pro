# Flashing Omarchy 4.6.2 on OPPO Pad 4 Pro (`OPD2409`)

**English** | [简体中文](FLASHING.zh-CN.md)

> **Warning**: Initial dual-boot partitioning wipes Android `userdata` (factory reset). Before making any changes, back up all personal data and pull verified copies of `abl_a`, `boot_a`, `init_boot_a`, `vendor_boot_a`, `dtbo_a`, `vbmeta_a`, `recovery_a`, `persist`, `metadata`, your stock GPT (`gpt-stock.bin`), and your KernelSU Manager APK. **Never modify `recovery_a`, `persist`, or slot B.**

---

## 0. Prerequisites & Choosing Your Route

1. **Verify your tablet via ADB** (if multiple Android devices are attached to your PC, **always pass `-s <SERIAL>`**!):
   ```bash
   adb devices -l
   export SERIAL=<YOUR_OPD2409_SERIAL>
   adb -s "$SERIAL" shell getprop ro.product.model      # OPD2409 (or OPD2413)
   adb -s "$SERIAL" shell getprop ro.boot.prjname       # 24924 (OPD2409) / 24926 (OPD2413)
   adb -s "$SERIAL" shell getprop ro.boot.slot_suffix   # MUST be _a
   adb -s "$SERIAL" shell getprop ro.boot.verifiedbootstate  # orange (unlocked)
   ```
2. **Unlocked Bootloader + Android Root**:
   - **KernelSU** (LKM/GKI patched in `init_boot_a`) is strongly recommended; Magisk also works (pass `--su-bin /debug_ramdisk/su` when using `install.py`).
   - Grant Shell (`com.android.shell`) root access inside KernelSU Manager.
3. **Choose Your Flashing Route**:
   - **Route A — `fastbootd` (`fbd`) + KernelSU (Recommended for Forced-Unlock / Stock ABL Devices — Verified on `OPD2409_16.0.10.600`)**:
     Use this if `adb -s "$SERIAL" reboot bootloader` drops out of Fastboot in ~0.5s and reboots back to Android (no engineering ABL / no `fastboot boot`). Works on **Windows + WSL2 with zero `usbipd` needed**.
   - **Route B — Engineering ABL + `fastboot boot` RAM Desktop**:
     Use this if you have flashed an engineering `abl.img` and `fastboot -s "$SERIAL" devices` stays stably connected in Bootloader Fastboot.

---

## Route A: Flashing via `fastbootd` (`fbd`) + KernelSU (No Engineering ABL Required)

> Verified end-to-end on a 512 GB / 16 GB OPPO Pad 4 Pro (`OPD2409_16.0.10.600(CN01)`) from Windows + WSL2.

### Step A1: Verify `fastbootd` (`fbd`) Stability (100% Non-Destructive)

Confirm your tablet stably enters `fastbootd` (`adb reboot fastboot`, **not** `reboot bootloader`):

```bash
adb -s "$SERIAL" reboot fastboot
fastboot -s "$SERIAL" getvar is-userspace      # should print: is-userspace: yes
fastboot -s "$SERIAL" getvar unlocked          # should print: unlocked: yes
fastboot -s "$SERIAL" getvar current-slot      # should print: current-slot: a
fastboot -s "$SERIAL" reboot                   # reboot cleanly back to Android
```

### Step A2: Full Verified Stock Backup (Partitions + GPT + Sensors + KernelSU APK)

Run from Windows PowerShell or Linux/macOS (requires `adb` and `python3`):

```bash
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --backup-dir device-backup \
  --phase backup
```

This backs up and SHA-256 verifies:
- `abl_a.img`, `boot_a.img`, `init_boot_a.img`, `vendor_boot_a.img`, `dtbo_a.img`, `vbmeta_a.img`, `recovery_a.img`, `persist.img`, `metadata.img`
- Full `sgdisk` GPT backup (`gpt-stock.bin`) + readable partition table (`sda-sgdisk-print.txt`)
- Device-specific Qualcomm sensor calibration (`sensors.tar` + `soc0/`)
- Your currently installed KernelSU Manager APK (`ksu-backup/*.apk`, e.g. `me.weishu.kernelsu.apk`) — because wiping `userdata` removes user apps while keeping KernelSU intact inside `init_boot_a`.

### Step A3: Partition UFS Storage & Wipe `userdata` in `fastbootd`

Default 512 GB layout reserves **24 GiB** for Android `userdata` (comfortable ColorOS 16 headroom), **40 GiB** for Omarchy `/` (`linux_rootfs`), and gives all remaining space (**~395.9 GiB**) to Omarchy `/home` (`linux_data`) — **~435.9 GiB (≈ 468.0 GB)** total for Omarchy!

1. **Dry-run first** (prints exact sector geometry, writes nothing):
   ```bash
   python3 tools/flash-via-fbd.py \
     --serial "$SERIAL" \
     --backup-dir device-backup \
     --android-gib 24 --root-gib 40 \
     --phase partition
   ```
   The start and end sectors are always computed from your tablet's own partition table, so 12 GB and 16 GB RAM models need no manual conversion.
   *(For 256 GB models, adjust e.g. `--android-gib 24 --root-gib 60` or `--android-gib 80 --root-gib 50`.)*

2. **Apply GPT split & erase `userdata` / `metadata` in `fastbootd`**:
   ```bash
   python3 tools/flash-via-fbd.py \
     --serial "$SERIAL" \
     --backup-dir device-backup \
     --android-gib 24 --root-gib 40 \
     --phase partition --erase-android
   ```
   The script atomically updates `/dev/block/sda` via `/system/bin/sgdisk`, runs `sgdisk --verify`, immediately reboots into `fastbootd` so the recovery kernel loads the new GPT, verifies `fastbootd` reports the exact new sizes for `userdata`, `linux_rootfs`, and `linux_data`, erases `userdata` and `metadata`, and reboots into fresh ColorOS 16.

### Step A4: Complete ColorOS Setup, Reinstall KernelSU APK & Install `erhai-switch`

1. Skip through the ColorOS 16 first-boot wizard to reach the home screen.
2. Re-enable **Developer Options → USB Debugging** and authorize your PC.
3. Reinstall your backed-up KernelSU Manager APK and push the dual-boot switcher zip:
   ```bash
   adb -s "$SERIAL" install -r device-backup/ksu-backup/me.weishu.kernelsu.apk
   adb -s "$SERIAL" push release/erhai-switch-opd2409.zip /sdcard/Download/
   ```
4. Open **KernelSU Manager** on the tablet:
   - Confirm it reports **Working** (KernelSU remained patched inside `init_boot_a`).
   - Go to **Superuser** → enable root for **Shell (`com.android.shell`)**.
   - Go to **Modules → Install** → select `Download/erhai-switch-opd2409.zip` → **Reboot**.

### Step A5: Synthesize Private ext4 Sparse Images in WSL2 / Linux

> **WSL2 Performance Tip**: Place `$WORK` on native WSL ext4 (e.g. `~/oppomarchy-install`), **not** `/mnt/c` or `/mnt/e`, so `mke2fs` on a ~396 GiB sparse `linux_data.raw` completes in seconds without materializing hundreds of gigabytes on Windows NTFS.

Read the exact partition byte sizes of `linux_rootfs` and `linux_data` from your tablet (for the default 512 GB `24 GiB / 40 GiB` layout on OPD2409, they are `42949672960` and `425059135488`), then run in WSL / Linux:

```bash
export SERIAL=<YOUR_OPD2409_SERIAL>
export WORK="$HOME/oppomarchy-install"
export BACKUP="/path/to/device-backup"
export REL="/path/to/release"
export FLASH_OUT="/path/to/flash-images"
export ROOT_BYTES=42949672960    # adjust if your --root-gib differs
export DATA_BYTES=425059135488   # check via: adb -s $SERIAL exec-out su -c 'blockdev --getsize64 /dev/block/by-name/linux_data'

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

# Convert raw ext4 images to compact Android sparse images using ext2simg (or img2simg)
ext2simg "$WORK/images/linux_rootfs.raw" "$FLASH_OUT/linux_rootfs.simg"
ext2simg "$WORK/images/linux_data.raw"   "$FLASH_OUT/linux_data.simg"
```

### Step A6: Flash via `fastbootd`, Verify & Boot Omarchy 4.6.2

```bash
# 1. Reboot into fastbootd, flash linux_rootfs & linux_data, reboot to Android, run erhai-switch verify
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --backup-dir device-backup \
  --flash-dir flash-images \
  --phase flash

# 2. Activate the signed Omarchy 4.6.2 boot triplet and reboot into Omarchy!
python3 tools/flash-via-fbd.py \
  --serial "$SERIAL" \
  --phase switch
```

Wait 15–30 seconds — your OPPO Pad 4 Pro boots straight into the **Omarchy 4.6.2** Hyprland desktop!

---

## Route B: Flashing via Engineering ABL (`fastboot boot` RAM Desktop)

If you have flashed an engineering `abl.img` with persistent Bootloader Fastboot (`fastboot -s "$SERIAL" devices` remains stable for 30+ seconds):

1. **Inject your Ed25519 SSH public key into `setup-boot.img`**:
   ```bash
   python3 tools/authorize-setup-ssh.py \
     release/setup-boot.img \
     ~/.ssh/id_ed25519.pub \
     release/setup-boot-auth.img
   ```
2. **Host `rootfs.squashfs` (split into 64 MiB parts) + `prepare-dualboot.py` on port 8088**:
   ```bash
   mkdir -p /tmp/oppomarchy-http/rootfs.squashfs.parts
   ln -sf "$(realpath release/rootfs.squashfs)" /tmp/oppomarchy-http/rootfs.squashfs
   ln -sf "$(realpath tools/prepare-dualboot.py)" /tmp/oppomarchy-http/prepare-dualboot.py
   split -b 64M -d release/rootfs.squashfs /tmp/oppomarchy-http/rootfs.squashfs.parts/part
   python3 -m http.server 8088 --bind 0.0.0.0 --directory /tmp/oppomarchy-http
   ```
3. **Boot RAM desktop & configure USB NCM (`192.168.77.10/24`)**:
   ```bash
   fastboot -s "$SERIAL" boot release/setup-boot-auth.img
   ```
   - On Linux: `sudo ip address replace 192.168.77.10/24 dev enx020000770001`
   - On Windows (Admin PowerShell): run `.\tools\setup-ncm-windows.ps1`
4. **SSH into RAM desktop (`root@192.168.77.2`), pull GPT backup, and partition**:
   ```bash
   ssh -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no root@192.168.77.2
   /usr/bin/busybox wget -O /run/prepare-dualboot.py http://192.168.77.10:8088/prepare-dualboot.py
   python3 /run/prepare-dualboot.py                       # dry-run + GPT backup
   # Pull /run/erhai-gpt-backup.bin and .json to your PC before continuing!
   python3 /run/prepare-dualboot.py --erase-android && reboot bootloader
   ```
   Then in Fastboot:
   ```bash
   fastboot -s "$SERIAL" erase userdata
   fastboot -s "$SERIAL" erase metadata
   fastboot -s "$SERIAL" reboot
   ```
5. **Deploy switcher & install via `tools/install.py`**:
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

## First Boot & Daily Usage

- **Default Account**: `omarchy` / `omarchy` (`greetd` autologin enabled — no physical keyboard needed on first boot; change your password via `passwd`).
- **Localization**: Pre-configured `zh-CN` UI, `cn` package mirrors (`pkgs.omarchy.cn` / `arm-stable-mirror.omarchy.cn`), `jade-horse` theme, and `fcitx5`. To switch to English, run `omarchy-language en` (or use the Omarchy menu).
- **On-Screen Keyboard (`squeekboard`)**: Automatically opens when the magnetic pogo keyboard is detached and hides when attached. Toggle manually via app launcher (**"OSK Toggle"**) or `Super + Shift + K`.
- **Auto-Rotation**: Rotates display (`DSI-1`), touch input, stylus input, and 6-speaker audio channels together; auto-locks landscape while the pogo keyboard is attached. Toggle manually via app launcher or `Super + Shift + R`.
- **Dual-Boot Switching**:
  - **Omarchy → Android**: Launch **"Switch to Android (ColorOS)"** or run `sudo erhai-switch to-android`.
  - **Android → Omarchy**: Open **KernelSU Manager → Modules → `Oppomarchy dual boot switch (OPD2409/erhai)` → Action**, or run `su -c '/data/adb/modules/erhai_switch/system/bin/erhai-switch to-ubuntu'`.
- **Safe System Updates**: `/etc/pacman.conf` protects tablet-specific packages (`linux-aarch64`, `linux-omarchy`, `linux-firmware-qcom`, `linux-firmware-atheros`, `vulkan-freedreno`, `omarchy-power-profiles-daemon`) via `IgnorePkg`.

---

## Recovery & Rollback

If Linux fails to boot, enter `fastbootd` (or Bootloader Fastboot) and restore your backed-up Android boot triplet:

```bash
fastboot -s "$SERIAL" flash boot_a        device-backup/boot_a.img
fastboot -s "$SERIAL" flash init_boot_a   device-backup/init_boot_a.img
fastboot -s "$SERIAL" flash vendor_boot_a device-backup/vendor_boot_a.img
fastboot -s "$SERIAL" reboot
```

Your `linux_rootfs` and `linux_data` partitions remain untouched, and ColorOS boots right back up.
