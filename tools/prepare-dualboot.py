#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare dual-boot GPT layout on OPPO Pad 4 Pro (OPD2409) & OnePlus Pad 2 Pro (OPD2413).

Supports both 256 GB and 512 GB UFS storage SKUs with dynamic stock userdata start LBA
(e.g. LBA 3643624 on OPD2409 256 GB, LBA 3617586 on OPD2413), while keeping all upstream
safety gates (active slot A, 4096-byte UFS sectors, GPT verification, preserved userdata
GUID/type/attributes, and pre-partition GPT backup).

Print the plan and save a GPT backup by default; applying the plan destroys Android userdata
and requires explicit --erase-android.
"""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess

GIB = 1024 ** 3
SECTOR = 4096
ALIGNMENT_BYTES = 8 * 1024 ** 2
DEFAULT_DISK = '/dev/sda'

SUPPORTED_PRJNAMES = (
    'oplusboot.prjname=24924',  # OPPO Pad 4 Pro (OPD2409)
    'oplusboot.prjname=24926',  # OnePlus Pad 2 Pro (OPD2413)
)

MIN_CUSTOM_ANDROID_GIB = 12
RECOMMENDED_MIN_ANDROID_GIB = 16
MIN_CUSTOM_ROOT_GIB = 28
MIN_CUSTOM_DATA_GIB = 8

DISK_PROFILES = (
    {
        'name': '512gb',
        'label': '512 GB',
        'min_disk_gib': 450,
        'max_disk_gib': 512,
        'android_gib': 24,
        'root_gib': 80,
        'min_data_gib': 128,
    },
    {
        'name': '256gb',
        'label': '256 GB',
        'min_disk_gib': 200,
        'max_disk_gib': 256,
        'android_gib': 16,
        'root_gib': 60,
        'min_data_gib': 48,
    },
)


def run(*args):
    """Run a host/device command under the C locale and return combined output."""
    return subprocess.check_output(
        args,
        text=True,
        stderr=subprocess.STDOUT,
        timeout=30,
        env={**os.environ, 'LC_ALL': 'C'},
    )


def resolve_userdata_disk():
    """Resolve the physical UFS block device carrying the userdata partition."""
    by_partlabel = Path('/dev/disk/by-partlabel/userdata')
    if by_partlabel.exists():
        match = re.fullmatch(r'(/dev/sd[a-z]+)\d+', str(by_partlabel.resolve()))
        if match:
            return match[1]
    for uevent in sorted(Path('/sys/class/block').glob('sd*[0-9]/uevent')):
        if 'PARTNAME=userdata' in uevent.read_text(errors='ignore').splitlines():
            match = re.fullmatch(r'(sd[a-z]+)\d+', uevent.parent.name)
            if match:
                return '/dev/' + match[1]
    return DEFAULT_DISK


def detect_disk_profile(disk_bytes):
    """Select the supported OPD2409/OPD2413 storage SKU profile from disk byte size."""
    for profile in DISK_PROFILES:
        if profile['min_disk_gib'] * GIB <= disk_bytes <= profile['max_disk_gib'] * GIB:
            return profile
    raise RuntimeError(
        f'Unsupported UFS disk size ({disk_bytes / GIB:.2f} GiB); '
        'supported OPD2409/OPD2413 models are 256 GB (200-256 GiB) and 512 GB (450-512 GiB)'
    )


def resolve_layout_spec(profile, android_gib=None, root_gib=None):
    """Merge SKU defaults with optional user partition overrides and bounds checks."""
    custom = android_gib is not None or root_gib is not None
    android = profile['android_gib'] if android_gib is None else android_gib
    root = profile['root_gib'] if root_gib is None else root_gib
    min_data = MIN_CUSTOM_DATA_GIB if custom else profile['min_data_gib']
    if android < MIN_CUSTOM_ANDROID_GIB:
        raise RuntimeError(f'Android userdata must be at least {MIN_CUSTOM_ANDROID_GIB} GiB')
    if root < MIN_CUSTOM_ROOT_GIB:
        raise RuntimeError(f'Linux rootfs must be at least {MIN_CUSTOM_ROOT_GIB} GiB')
    return {
        'profile': profile['name'],
        'label': profile['label'],
        'android_gib': android,
        'root_gib': root,
        'min_data_gib': min_data,
    }


def layout_plan(disk, info, last, spec, userdata_num=15):
    """Compute GPT split geometry keeping userdata start/identity unchanged."""
    start = int(re.search(r'First sector: (\d+)', info)[1])
    end = int(re.search(r'Last sector: (\d+)', info)[1])
    if not (0 < start < end == last):
        raise RuntimeError('userdata is not the last partition on the disk')
    guid = re.search(r'Partition unique GUID: ([A-Fa-f0-9-]+)', info)[1]
    kind = re.search(r'Partition GUID code: ([A-Fa-f0-9-]+)', info)[1]
    flags = re.search(r'Attribute flags: ([A-Fa-f0-9]+)', info)[1]

    android_end = start + spec['android_gib'] * GIB // SECTOR - 1
    alignment = ALIGNMENT_BYTES // SECTOR
    root_start = (android_end + alignment) // alignment * alignment
    root_end = root_start + spec['root_gib'] * GIB // SECTOR - 1
    data_start = root_end + 1
    min_data_sectors = spec['min_data_gib'] * GIB // SECTOR
    if root_end >= last or (last - root_end) < min_data_sectors:
        available_gib = (last - start + 1) * SECTOR / GIB
        raise RuntimeError(
            f"Requested layout ({spec['android_gib']} GiB Android + {spec['root_gib']} GiB root + "
            f">= {spec['min_data_gib']} GiB data) does not fit in {available_gib:.2f} GiB userdata"
        )

    root_num = userdata_num + 1
    data_num = userdata_num + 2
    data_sectors = last - data_start + 1
    root_bytes = spec['root_gib'] * GIB
    data_bytes = data_sectors * SECTOR
    linux_total_bytes = root_bytes + data_bytes
    command = [
        'sgdisk',
        '--set-alignment=1',
        f'--delete={userdata_num}',
        f'--new={userdata_num}:{start}:{android_end}',
        f'--typecode={userdata_num}:{kind}',
        f'--partition-guid={userdata_num}:{guid}',
        f'--attributes={userdata_num}:=:0x{flags}',
        f'--change-name={userdata_num}:userdata',
        f'--new={root_num}:{root_start}:{root_end}',
        f'--typecode={root_num}:8300',
        f'--change-name={root_num}:linux_rootfs',
        f'--new={data_num}:{data_start}:{last}',
        f'--typecode={data_num}:8300',
        f'--change-name={data_num}:linux_data',
        disk,
    ]
    return {
        'disk': disk,
        'profile': spec['profile'],
        'userdata_partition': userdata_num,
        'userdata_start': start,
        'android_gib': spec['android_gib'],
        'android_gb': round(spec['android_gib'] * GIB / 1e9, 2),
        'root_gib': spec['root_gib'],
        'data_gib': round(data_bytes / GIB, 2),
        'linux_total_gib': round(linux_total_bytes / GIB, 2),
        'linux_total_gb': round(linux_total_bytes / 1e9, 2),
        'partitions': {
            'userdata': {'number': userdata_num, 'first_lba': start, 'last_lba': android_end},
            'linux_rootfs': {'number': root_num, 'first_lba': root_start, 'last_lba': root_end},
            'linux_data': {'number': data_num, 'first_lba': data_start, 'last_lba': last},
        },
        'command': command,
    }


def check_active_slot_a(cmdline):
    """Verify active UFS boot slot is A via GPT PARTFLAGS (matching upstream) with cmdline fallback."""
    boot_a = Path('/dev/disk/by-partlabel/boot_a')
    boot_b = Path('/dev/disk/by-partlabel/boot_b')
    if boot_a.exists() and boot_b.exists():
        active = []
        for slot in ('a', 'b'):
            flags = int(run('lsblk', '-dno', 'PARTFLAGS', f'/dev/disk/by-partlabel/boot_{slot}').strip(), 0)
            if (flags & 0x0004000000000000) and not (flags & 0x0080000000000000):
                active.append(slot)
        if active != ['a']:
            raise RuntimeError(f'Only active slot A is supported (detected active slots: {active})')
        return
    if 'androidboot.slot_suffix=_a' not in cmdline:
        raise RuntimeError('Only active slot A is supported; do not change slots during preparation')


def inspect(android_gib=None, root_gib=None):
    if os.geteuid() != 0:
        raise RuntimeError('Run as root from the RAM desktop')
    model = Path('/proc/device-tree/model').read_bytes().rstrip(b'\0').decode()
    cmdline = Path('/proc/cmdline').read_text().split()
    if (not any(x in cmdline for x in SUPPORTED_PRJNAMES) or
            not (model in ('OnePlus Pad 2 Pro', 'OPPO Pad 4 Pro') or ',erhai-' in model)):
        raise RuntimeError(f'Only OPPO Pad 4 Pro (OPD2409) and OnePlus Pad 2 Pro (OPD2413) erhai are supported (got model={model})')
    if 'erhai.switchroot=1' not in cmdline or not any(x.startswith('erhai.rootfs=') for x in cmdline):
        raise RuntimeError('Run from the RAM desktop, not an installed Linux root')
    check_active_slot_a(cmdline)

    disk = resolve_userdata_disk()
    if int(run('blockdev', '--getss', disk)) != SECTOR:
        raise RuntimeError('Expected 4096-byte UFS disk sectors')
    mounted = run('findmnt', '-rn', '-o', 'SOURCE')
    if any(re.match(re.escape(disk) + r'\d+(?:\[|$)', line) for line in mounted.splitlines()):
        raise RuntimeError(f'A partition on {disk} is currently mounted; unmount it before partitioning')
    disk_bytes = int(run('blockdev', '--getsize64', disk))
    profile = detect_disk_profile(disk_bytes)
    spec = resolve_layout_spec(profile, android_gib=android_gib, root_gib=root_gib)

    table = run('sgdisk', '--print', disk)
    entries = re.findall(r'^\s*(\d+)\s+(\d+)\s+(\d+)\s+.*?\s+([0-9A-F]{4})\s+(\S+)\s*$', table, re.M)
    names = {int(n): name for n, _, _, _, name in entries}
    userdata_nums = [num for num, name in names.items() if name == 'userdata']
    if len(userdata_nums) != 1:
        raise RuntimeError('Expected exactly one userdata partition')
    userdata_num = userdata_nums[0]
    if any(num > userdata_num for num in names) or 'linux_rootfs' in names.values() or 'linux_data' in names.values():
        raise RuntimeError('Disk already has partitions after userdata or existing linux_rootfs/linux_data')

    last = int(re.search(r'last usable sector is (\d+)', table)[1])
    info = run('sgdisk', f'--info={userdata_num}', disk)
    plan = layout_plan(disk, info, last, spec, userdata_num=userdata_num)
    plan['disk_bytes'] = disk_bytes
    plan['model'] = model
    plan['prjname'] = next(x for x in cmdline if x in SUPPORTED_PRJNAMES)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--android-gib',
        type=int,
        default=None,
        help=(
            f'Android userdata size in GiB (default 24 GiB on 512 GB SKU, 16 GiB on 256 GB SKU; '
            f'minimum {MIN_CUSTOM_ANDROID_GIB} GiB, recommended >= {RECOMMENDED_MIN_ANDROID_GIB} GiB for ColorOS boot/recovery)'
        ),
    )
    parser.add_argument(
        '--root-gib',
        type=int,
        default=None,
        help='Linux rootfs (/) size in GiB (default 80 GiB on 512 GB SKU, 60 GiB on 256 GB SKU; remaining space goes to /home)',
    )
    parser.add_argument('--backup-dir', type=Path, default=Path('/run'), help='Directory to write GPT backup')
    parser.add_argument(
        '--erase-android',
        action='store_true',
        help='Apply the GPT changes and wipe userdata header (destroys Android userdata)',
    )
    args = parser.parse_args()

    with Path('/run/erhai-prepare-dualboot.lock').open('w') as lockf:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
        plan = inspect(android_gib=args.android_gib, root_gib=args.root_gib)

        args.backup_dir.mkdir(parents=True, exist_ok=True)
        gpt_bin = args.backup_dir / 'erhai-gpt-backup.bin'
        gpt_json = args.backup_dir / 'erhai-gpt-backup.json'
        if not gpt_bin.exists():
            run('sgdisk', f'--backup={gpt_bin}', plan['disk'])
        gpt_json.write_text(json.dumps(plan, indent=2) + '\n')

        print(json.dumps(plan, indent=2))
        print(
            f"\nSummary ({plan['profile']}): Android userdata = {plan['android_gib']} GiB ({plan['android_gb']} GB) | "
            f"Omarchy total = {plan['linux_total_gib']} GiB ({plan['linux_total_gb']} GB: "
            f"{plan['root_gib']} GiB / + {plan['data_gib']} GiB /home)"
        )
        if plan['android_gib'] < RECOMMENDED_MIN_ANDROID_GIB:
            print(
                f"WARNING: --android-gib {plan['android_gib']} is below the upstream-tested "
                f"{RECOMMENDED_MIN_ANDROID_GIB} GiB minimum; ColorOS 16 may have tight free space during first boot."
            )
        print(f'GPT backup saved to {gpt_bin} and {gpt_json}')
        if not args.erase_android:
            print('\nDry run only. Copy the GPT backup to your PC, then re-run with --erase-android to apply.')
            return

        print('\nApplying GPT layout...')
        run(*plan['command'])
        verify = run('sgdisk', '--verify', plan['disk'])
        print(verify)
        if 'No problems found' not in verify:
            raise RuntimeError('sgdisk --verify reported problems after partitioning')

        subprocess.run(['partprobe', plan['disk']], check=False)
        subprocess.run(['udevadm', 'settle', '--timeout=10'], check=False)

        userdata_dev = f"{plan['disk']}{plan['userdata_partition']}"
        print(f'Zeroing first 1 MiB of {userdata_dev} so Android re-formats userdata cleanly...')
        with open(userdata_dev, 'r+b') as fh:
            fh.write(b'\x00' * (1024 * 1024))
            fh.flush()
            os.fsync(fh.fileno())

        print('\nDual-boot GPT layout applied successfully!')
        print('Next: reboot to fastboot and run:')
        print('  fastboot erase userdata')
        print('  fastboot erase metadata')
        print('  fastboot reboot')


if __name__ == '__main__':
    main()
