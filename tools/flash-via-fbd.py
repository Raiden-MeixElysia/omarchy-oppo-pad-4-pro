#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Backup, partition, flash, and switch Omarchy 4.6.2 on OPPO Pad 4 Pro (OPD2409)
using Android KernelSU Root + fastbootd (fbd) — no Bootloader Fastboot or
engineering ABL required.

Phases:
  backup     Back up critical stock partitions, full GPT (sgdisk), KernelSU APK,
             sensors calibration, and soc0 metadata with SHA-256 readback checks.
  partition  Split stock userdata into Android userdata + linux_rootfs + linux_data
             via on-device /system/bin/sgdisk, verify GPT, reboot to fastbootd,
             verify new partition sizes, erase userdata/metadata, and reboot.
  flash      Verify live Android boot triplet matches backup, ensure erhai-switch
             is active, flash linux_rootfs.simg & linux_data.simg in fastbootd,
             reboot to Android, and run `erhai-switch verify`.
  switch     Run `erhai-switch to-ubuntu` to write the signed Omarchy boot triplet
             and reboot into Omarchy 4.6.2.
"""
import argparse
import hashlib
from pathlib import Path
import re
import subprocess
import time

GIB = 1024 ** 3
SECTOR = 4096
ALIGNMENT_SECTORS = 8 * 1024 ** 2 // SECTOR  # 8 MiB
SUPPORTED_MODELS = ('OPD2409', 'OPD2413')
SUPPORTED_PRJNAMES = ('24924', '24926')
BACKUP_PARTS = (
    'abl_a', 'boot_a', 'init_boot_a', 'vendor_boot_a',
    'dtbo_a', 'vbmeta_a', 'recovery_a', 'persist', 'metadata',
)
SW_BIN = '/data/adb/modules/erhai_switch/system/bin/erhai-switch'


def adb_out(serial, *args, text=True):
    return subprocess.check_output(['adb', '-s', serial, *args], text=text)


def su_out(serial, cmd, text=True):
    return adb_out(serial, 'exec-out', 'su', '-c', cmd, text=text)


def verify_device(serial, require_root=True):
    model = adb_out(serial, 'shell', 'getprop', 'ro.product.model').strip()
    prj = adb_out(serial, 'shell', 'getprop', 'ro.boot.prjname').strip()
    slot = adb_out(serial, 'shell', 'getprop', 'ro.boot.slot_suffix').strip()
    if model not in SUPPORTED_MODELS or prj not in SUPPORTED_PRJNAMES:
        raise RuntimeError(f'Refusing to touch unsupported device {serial}: model={model}, prjname={prj}')
    if slot != '_a':
        raise RuntimeError(f'Only active slot _a is supported (got {slot})')
    if require_root:
        uid = su_out(serial, 'id -u').strip()
        if uid != '0':
            raise RuntimeError(f'KernelSU Shell root not granted on {serial} (uid={uid})')
    return model, prj, slot


def wait_adb(serial, timeout=120):
    for i in range(1, timeout + 1):
        time.sleep(1)
        out = subprocess.check_output(['adb', 'devices'], text=True)
        if any(line.startswith(serial + '\tdevice') for line in out.splitlines()):
            bc = subprocess.run(
                ['adb', '-s', serial, 'shell', 'getprop', 'sys.boot_completed'],
                capture_output=True, text=True,
            ).stdout.strip()
            if bc == '1':
                return i
    raise RuntimeError(f'Timed out waiting for {serial} to boot into Android ADB')


def wait_fastbootd(serial, timeout=60):
    for i in range(1, timeout + 1):
        time.sleep(1)
        out = subprocess.check_output(['fastboot', 'devices'], text=True)
        if any(line.startswith(serial + '\t') or line.startswith(serial + ' ') for line in out.splitlines()):
            print(f'  [{i}s] {serial} detected in fastbootd; settling 6s...', flush=True)
            time.sleep(6)
            res = subprocess.run(['fastboot', '-s', serial, 'getvar', 'is-userspace'], capture_output=True, text=True)
            if 'yes' in (res.stdout + res.stderr):
                return i
    raise RuntimeError(f'Timed out waiting for {serial} in fastbootd')


def phase_backup(args):
    model, prj, _ = verify_device(args.serial)
    bdir = args.backup_dir.resolve()
    bdir.mkdir(parents=True, exist_ok=True)
    print(f'[backup] Locked onto {args.serial} ({model}, prjname={prj})', flush=True)

    sums = []
    for part in BACKUP_PARTS:
        dev = f'/dev/block/by-name/{part}'
        meta = su_out(args.serial, f'blockdev --getsize64 {dev}; sha256sum {dev}').strip().splitlines()
        exp_size = int(meta[0].strip())
        exp_hash = meta[1].split()[0].strip().lower()
        out_path = bdir / f'{part}.img'
        print(f'  Backing up {part} ({exp_size / (1024*1024):.1f} MiB)...', flush=True)
        with out_path.open('wb') as fh:
            subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', f'cat {dev}'], stdout=fh, check=True)
        h = hashlib.sha256()
        with out_path.open('rb') as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b''):
                h.update(chunk)
        if out_path.stat().st_size != exp_size or h.hexdigest() != exp_hash:
            raise RuntimeError(f'Readback verification failed for {part}')
        sums.append(f'{h.hexdigest()}  {part}.img')

    # Full sgdisk GPT backup + readable partition table
    table = su_out(args.serial, '/system/bin/sgdisk --print /dev/block/sda')
    (bdir / 'sda-sgdisk-print.txt').write_text(table, encoding='utf-8')
    su_out(args.serial, 'rm -f /data/local/tmp/gpt-stock.bin && /system/bin/sgdisk --backup=/data/local/tmp/gpt-stock.bin /dev/block/sda')
    gpt_dev_hash = su_out(args.serial, 'sha256sum /data/local/tmp/gpt-stock.bin').split()[0].strip().lower()
    gpt_out = bdir / 'gpt-stock.bin'
    with gpt_out.open('wb') as fh:
        subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', 'cat /data/local/tmp/gpt-stock.bin'], stdout=fh, check=True)
    su_out(args.serial, 'rm -f /data/local/tmp/gpt-stock.bin')
    gpt_hash = hashlib.sha256(gpt_out.read_bytes()).hexdigest()
    if gpt_hash != gpt_dev_hash:
        raise RuntimeError('GPT backup hash mismatch')
    sums.append(f'{gpt_hash}  gpt-stock.bin')

    # Sensors calibration & soc0
    sensors_tar = bdir / 'sensors.tar'
    with sensors_tar.open('wb') as fh:
        subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', 'tar -cf - -C /mnt/vendor/persist sensors'], stdout=fh, check=True)
    soc_dir = bdir / 'soc0'
    soc_dir.mkdir(exist_ok=True)
    for f in ('hw_platform', 'platform_subtype', 'platform_subtype_id', 'platform_version', 'soc_id', 'revision'):
        val = su_out(args.serial, f'cat /sys/devices/soc0/{f}')
        (soc_dir / f).write_text(val, encoding='utf-8')

    # Back up installed KernelSU / root manager APK(s)
    ksu_dir = bdir / 'ksu-backup'
    ksu_dir.mkdir(exist_ok=True)
    pkgs = adb_out(args.serial, 'shell', 'pm', 'list', 'packages').splitlines()
    for line in pkgs:
        if any(k in line.lower() for k in ('ksu', 'kernelsu', 'sukisu', 'magisk', 'apatch')):
            pkg = line.split(':', 1)[1].strip()
            for idx, pline in enumerate(adb_out(args.serial, 'shell', 'pm', 'path', pkg).splitlines()):
                if pline.startswith('package:'):
                    remote = pline.split(':', 1)[1].strip()
                    dst = ksu_dir / (f'{pkg}.apk' if idx == 0 else f'{pkg}-{idx}.apk')
                    with dst.open('wb') as fh:
                        subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', f'cat "{remote}"'], stdout=fh, check=True)
                    print(f'  [OK] Backed up root manager APK: {dst.name}', flush=True)

    (bdir / 'SHA256SUMS').write_text('\n'.join(sums) + '\n', encoding='utf-8')
    print(f'[backup] Complete and verified in {bdir}', flush=True)


def phase_partition(args):
    model, prj, _ = verify_device(args.serial)
    bdir = args.backup_dir.resolve()
    if not (bdir / 'gpt-stock.bin').is_file():
        raise RuntimeError(f'Missing {bdir / "gpt-stock.bin"}; run --phase backup first!')

    table = su_out(args.serial, '/system/bin/sgdisk --print /dev/block/sda')
    entries = re.findall(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+.*?\s+([0-9A-F]{4})\s+(\S+)\s*$', table, re.M)
    names = {int(n): name for n, _, _, _, name in entries}
    ud_nums = [n for n, name in names.items() if name == 'userdata']
    if len(ud_nums) != 1 or any(n > ud_nums[0] for n in names) or 'linux_rootfs' in names.values():
        raise RuntimeError('Disk does not have stock userdata as its last partition; refusing to repartition. To reflash an existing installation see docs/REFLASHING.md')
    ud_num = ud_nums[0]

    last = int(re.search(r'last usable sector is (\d+)', table)[1])
    info = su_out(args.serial, f'/system/bin/sgdisk --info={ud_num} /dev/block/sda')
    start = int(re.search(r'First sector: (\d+)', info)[1])
    end = int(re.search(r'Last sector: (\d+)', info)[1])
    guid = re.search(r'Partition unique GUID: ([A-Fa-f0-9-]+)', info)[1]
    kind = re.search(r'Partition GUID code: ([A-Fa-f0-9-]+)', info)[1]
    flags = re.search(r'Attribute flags: ([A-Fa-f0-9]+)', info)[1]
    if end != last:
        raise RuntimeError('userdata does not extend to last usable sector')
    if args.android_gib < 12:
        raise RuntimeError('--android-gib must be at least 12 GiB (16-24 GiB recommended)')
    if args.root_gib < 28:
        raise RuntimeError('--root-gib must be at least 28 GiB (40 GiB or more recommended)')

    android_end = start + args.android_gib * GIB // SECTOR - 1
    root_start = (android_end + ALIGNMENT_SECTORS) // ALIGNMENT_SECTORS * ALIGNMENT_SECTORS
    root_end = root_start + args.root_gib * GIB // SECTOR - 1
    data_start = root_end + 1
    data_end = last
    exp_ud = (android_end - start + 1) * SECTOR
    exp_root = (root_end - root_start + 1) * SECTOR
    exp_data = (data_end - data_start + 1) * SECTOR
    if exp_data < 8 * GIB:
        raise RuntimeError('Insufficient space left for linux_data (< 8 GiB)')

    print(f'[partition] Plan for {args.serial} ({model}, prjname={prj}):', flush=True)
    print(f'  {ud_num} userdata     : {start}..{android_end} ({exp_ud / GIB:.2f} GiB = {hex(exp_ud)})', flush=True)
    print(f'  {ud_num+1} linux_rootfs : {root_start}..{root_end} ({exp_root / GIB:.2f} GiB = {hex(exp_root)})', flush=True)
    print(f'  {ud_num+2} linux_data   : {data_start}..{data_end} ({exp_data / GIB:.2f} GiB = {hex(exp_data)})', flush=True)
    print(f'  Omarchy total : {(exp_root + exp_data) / GIB:.2f} GiB ({(exp_root + exp_data) / 1e9:.2f} GB)', flush=True)

    if not args.erase_android:
        print('Dry-run only. Re-run with --erase-android to apply (destroys Android userdata!).', flush=True)
        return

    cmd = (
        f'/system/bin/sgdisk --set-alignment=1 '
        f'--delete={ud_num} '
        f'--new={ud_num}:{start}:{android_end} '
        f'--typecode={ud_num}:{kind} '
        f'--partition-guid={ud_num}:{guid} '
        f'--attributes={ud_num}:=:0x{flags} '
        f'--change-name={ud_num}:userdata '
        f'--new={ud_num+1}:{root_start}:{root_end} '
        f'--typecode={ud_num+1}:8300 '
        f'--change-name={ud_num+1}:linux_rootfs '
        f'--new={ud_num+2}:{data_start}:{data_end} '
        f'--typecode={ud_num+2}:8300 '
        f'--change-name={ud_num+2}:linux_data '
        f'/dev/block/sda'
    )
    res = subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', cmd], capture_output=True, text=True)
    print(res.stdout + res.stderr, flush=True)

    verify = su_out(args.serial, '/system/bin/sgdisk --verify /dev/block/sda')
    print(verify, flush=True)
    if 'No problems found' not in verify:
        raise RuntimeError('sgdisk --verify failed! Do NOT erase userdata!')
    su_out(args.serial, 'sync')

    print('Rebooting into fastbootd to reload GPT and erase userdata/metadata...', flush=True)
    subprocess.run(['adb', '-s', args.serial, 'reboot', 'fastboot'], check=True)
    wait_fastbootd(args.serial)

    for part, exp in (('userdata', exp_ud), ('linux_rootfs', exp_root), ('linux_data', exp_data)):
        r = subprocess.run(['fastboot', '-s', args.serial, 'getvar', f'partition-size:{part}'], capture_output=True, text=True)
        txt = (r.stdout + r.stderr).strip()
        m = re.search(rf'partition-size:{part}:\s*(0x[0-9a-fA-F]+)', txt)
        if m:
            got = int(m[1], 16)
            if got != exp:
                raise RuntimeError(f'fastbootd size mismatch on {part}: got {got} expected {exp}')
            print(f'  [OK] fastbootd {part} = {got / GIB:.2f} GiB', flush=True)

    for part in ('userdata', 'metadata'):
        subprocess.run(['fastboot', '-s', args.serial, 'erase', part], check=True)
    subprocess.run(['fastboot', '-s', args.serial, 'reboot'], check=True)
    print('[partition] Complete! Finish ColorOS setup, re-enable USB debugging, reinstall KernelSU APK & erhai-switch.', flush=True)


def phase_flash(args):
    verify_device(args.serial)
    fdir = args.flash_dir.resolve()
    bdir = args.backup_dir.resolve()
    root_simg = fdir / 'linux_rootfs.simg'
    data_simg = fdir / 'linux_data.simg'
    if not root_simg.is_file() or not data_simg.is_file():
        raise RuntimeError(f'Missing linux_rootfs.simg / linux_data.simg in {fdir}')

    # Verify live Android triplet still matches backup
    sums = dict(line.split('  ', 1)[::-1] for line in (bdir / 'SHA256SUMS').read_text().splitlines() if '  ' in line)
    for part in ('boot_a', 'init_boot_a', 'vendor_boot_a'):
        live = su_out(args.serial, f'sha256sum /dev/block/by-name/{part}').split()[0].strip().lower()
        if live != sums.get(f'{part}.img'):
            raise RuntimeError(f'{part} hash differs from archived backup; re-run prepare before flashing')

    if su_out(args.serial, f'test -x {SW_BIN} && echo OK').strip() != 'OK':
        raise RuntimeError(f'{SW_BIN} not found; install erhai-switch-opd2409.zip in KernelSU and reboot first')

    print('[flash] Rebooting into fastbootd...', flush=True)
    subprocess.run(['adb', '-s', args.serial, 'reboot', 'fastboot'], check=True)
    wait_fastbootd(args.serial)

    print(f'[flash] Flashing linux_rootfs ({root_simg})...', flush=True)
    subprocess.run(['fastboot', '-s', args.serial, 'flash', 'linux_rootfs', str(root_simg)], check=True)
    print(f'[flash] Flashing linux_data ({data_simg})...', flush=True)
    subprocess.run(['fastboot', '-s', args.serial, 'flash', 'linux_data', str(data_simg)], check=True)

    print('[flash] Rebooting to Android for erhai-switch verify...', flush=True)
    subprocess.run(['fastboot', '-s', args.serial, 'reboot'], check=True)
    wait_adb(args.serial)

    ver = subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', f'{SW_BIN} verify'], capture_output=True, text=True)
    print(ver.stdout + ver.stderr, flush=True)
    if ver.returncode != 0:
        raise RuntimeError('erhai-switch verify failed!')
    print('[flash] Verification PASSED! Run --phase switch to boot into Omarchy 4.6.2.', flush=True)


def phase_switch(args):
    verify_device(args.serial)
    print('[switch] Running erhai-switch to-ubuntu...', flush=True)
    res = subprocess.run(['adb', '-s', args.serial, 'exec-out', 'su', '-c', f'{SW_BIN} to-ubuntu'], capture_output=True, text=True)
    print(res.stdout + res.stderr, flush=True)
    if res.returncode != 0:
        raise RuntimeError('erhai-switch to-ubuntu failed!')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--serial', required=True, help='Exact ADB/Fastboot serial of OPPO Pad 4 Pro (OPD2409)')
    parser.add_argument('--phase', choices=('backup', 'partition', 'flash', 'switch'), required=True)
    parser.add_argument('--backup-dir', type=Path, default=Path('device-backup'), help='Directory for per-device stock backups')
    parser.add_argument('--flash-dir', type=Path, default=Path('flash-images'), help='Directory containing linux_rootfs.simg & linux_data.simg')
    parser.add_argument('--android-gib', type=int, default=24, help='Android userdata size in GiB (default: 24 GiB)')
    parser.add_argument('--root-gib', type=int, default=40, help='Omarchy / (linux_rootfs) size in GiB (default: 40 GiB)')
    parser.add_argument('--erase-android', action='store_true', help='Confirm GPT split and userdata erasure')
    args = parser.parse_args()

    {'backup': phase_backup, 'partition': phase_partition, 'flash': phase_flash, 'switch': phase_switch}[args.phase](args)


if __name__ == '__main__':
    main()
