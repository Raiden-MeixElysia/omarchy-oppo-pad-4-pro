#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Replace the partitions after userdata with linux_rootfs + linux_data.

Runs on the tablet, from the RAM installer. Only prints the plan unless --erase-linux is given.
userdata itself is never moved, resized or written.
"""
import argparse
import glob
import hashlib
import os
import re
import subprocess
import time

SECTOR = 4096
GIB = 1024 ** 3
ALIGN = 8 * 1024 ** 2 // SECTOR
MIN_ROOT_GIB = 28
MIN_DATA_GIB = 8
LINUX = {'linux_rootfs', 'linux_data'}
MACOS = {'macos_esp', 'macos'}
ENTRY = re.compile(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+.*?\s+([0-9A-F]{4})\s+(\S+)\s*$', re.M)


def make_plan(table, root_gib, erase_macos=False):
    """Compute the new layout from `sgdisk --print` output."""
    parts = {int(n): (name, int(first), int(last)) for n, first, last, _, name in ENTRY.findall(table)}
    found = re.search(r'last usable sector is (\d+)', table)
    if not found:
        raise SystemExit('cannot read the last usable sector')
    last_usable = int(found[1])
    userdata = [n for n, part in parts.items() if part[0] == 'userdata']
    if len(userdata) != 1:
        raise SystemExit('expected exactly one userdata partition')
    ud = userdata[0]
    ud_end = parts[ud][2]
    old = sorted(n for n in parts if n > ud)
    if any(parts[n][1] <= ud_end for n in old) or any(parts[n][2] >= parts[ud][1] for n in parts if n < ud):
        raise SystemExit('partitions are not in disk order')
    allowed = LINUX | (MACOS if erase_macos else set())
    unknown = [parts[n][0] for n in old if parts[n][0] not in allowed]
    if unknown:
        raise SystemExit(f'refusing to delete {", ".join(unknown)}')
    if not old:
        raise SystemExit('nothing after userdata: use tools/flash-via-fbd.py for a first installation')
    if root_gib < MIN_ROOT_GIB:
        raise SystemExit(f'--root-gib must be at least {MIN_ROOT_GIB}')
    root_first = -(-(ud_end + 1) // ALIGN) * ALIGN
    root_last = root_first + root_gib * GIB // SECTOR - 1
    data_first = root_last + 1
    if (last_usable - root_last) * SECTOR < MIN_DATA_GIB * GIB:
        raise SystemExit('not enough space left for linux_data')
    new = {
        ud + 1: ('linux_rootfs', root_first, root_last),
        ud + 2: ('linux_data', data_first, last_usable),
    }
    return {'userdata': (ud, *parts[ud]), 'delete': [(n, *parts[n]) for n in old], 'new': new}


def sgdisk_args(plan):
    args = ['--set-alignment=1', *(f'--delete={n}' for n, *_ in plan['delete'])]
    for n, (name, first, last) in plan['new'].items():
        args += [f'--new={n}:{first}:{last}', f'--typecode={n}:8300', f'--change-name={n}:{name}']
    return args


def show(plan):
    n, name, first, last = plan['userdata']
    print(f'keep   {n} {name} {first}..{last}')
    for n, name, first, last in plan['delete']:
        print(f'delete {n} {name} {first}..{last}')
    for n, (name, first, last) in plan['new'].items():
        print(f'new    {n} {name} {first}..{last} = {(last - first + 1) * SECTOR} bytes')


def sysfs(disk, n, item):
    with open(f'/sys/class/block/{os.path.basename(disk)}{n}/{item}') as fh:
        return fh.read()


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as fh:
        while chunk := fh.read(4 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def stop_installer_ui():
    """The touch interface must not write to the disk while this runs."""
    for path in glob.glob('/proc/[0-9]*/cmdline'):
        try:
            with open(path, 'rb') as fh:
                command = fh.read().replace(b'\0', b' ')
            if b'installer/erhai-setup' in command or b'erhai-installer-ui' in command:
                os.kill(int(path.split('/')[2]), 15)
        except (FileNotFoundError, ProcessLookupError):
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--serial', required=True, help='serial number this tablet must have')
    parser.add_argument('--root-gib', type=int, default=40)
    parser.add_argument('--installer-sha256', required=True, help='hash of the installer image parked in boot_a')
    parser.add_argument('--erase-macos', action='store_true', help='also allow deleting macos_esp and macos')
    parser.add_argument('--erase-linux', action='store_true', help='apply: destroys everything after userdata')
    args = parser.parse_args()

    with open('/run/erhai/abl-cmdline') as fh:
        if f'androidboot.serialno={args.serial}' not in fh.read().split():
            raise SystemExit('this is not the tablet you named')
    with open('/proc/mounts') as fh:
        if re.search(r'^/dev/sd', fh.read(), re.M):
            raise SystemExit('a disk partition is mounted')
    device = os.path.realpath('/dev/disk/by-partlabel/userdata')
    match = re.fullmatch(r'(/dev/sd[a-z]+)\d+', device)
    if not match:
        raise SystemExit(f'unexpected userdata device {device}')
    disk = match[1]
    if subprocess.check_output(['blockdev', '--getss', disk], text=True).strip() != str(SECTOR):
        raise SystemExit('expected 4096-byte sectors')
    plan = make_plan(subprocess.check_output(['sgdisk', '--print', disk], text=True), args.root_gib, args.erase_macos)
    show(plan)

    # Any reset after the GPT changes must come back to the installer.
    if sha256('/dev/disk/by-partlabel/boot_a') != args.installer_sha256.lower():
        raise SystemExit('boot_a does not hold the installer: park it first')
    if not args.erase_linux:
        print('DRY-RUN nothing was written')
        return

    stop_installer_ui()
    subprocess.run(['sgdisk', '--backup=/run/gpt-before.bin', disk], check=True, stdout=subprocess.DEVNULL)
    subprocess.run(['blockdev', '--setrw', disk], check=True)
    subprocess.run(['sgdisk', *sgdisk_args(plan), disk], check=True)
    if 'No problems found' not in subprocess.check_output(['sgdisk', '--verify', disk], text=True):
        raise SystemExit('PART-FAILED sgdisk --verify')
    time.sleep(2)
    for n, (name, first, last) in plan['new'].items():
        if f'PARTNAME={name}\n' not in sysfs(disk, n, 'uevent'):
            raise SystemExit(f'PART-FAILED kernel does not see {name} as partition {n}')
        if int(sysfs(disk, n, 'size')) * 512 != (last - first + 1) * SECTOR:
            raise SystemExit(f'PART-FAILED kernel reports another size for {name}')
    print('PART-OK')


if __name__ == '__main__':
    main()
