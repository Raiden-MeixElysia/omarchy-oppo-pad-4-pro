#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Assemble an Omarchy 4.6.2 (Arch Linux ARM) rootfs.squashfs for OPPO Pad 4 Pro (OPD2409)."""
import argparse
import errno
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import time

from lib.arch_workspace import (
    ARCH_REPO,
    WS,
    die,
    has_arm64_binfmt,
    read_json,
    sha256_file,
)


def read_arch_pkginfo(pkg_path):
    zstd = shutil.which('zstd')
    raw = subprocess.check_output([zstd, '-dc', str(pkg_path)])
    with tarfile.open(fileobj=io.BytesIO(raw), mode='r:') as tar:
        text = tar.extractfile(tar.getmember('.PKGINFO')).read().decode('utf-8')
    info = {}
    for line in text.splitlines():
        if ' = ' in line and not line.startswith('#'):
            key, val = line.split(' = ', 1)
            info.setdefault(key, val)
    return info


def stage_link_or_copy(src, dst):
    try:
        os.link(src, dst)
    except OSError as exc:
        if exc.errno != errno.EXDEV:
            raise
        shutil.copyfile(src, dst)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--tarball',
        type=Path,
        default=WS / 'cache/archlinuxarm/ArchLinuxARM-aarch64-latest.tar.gz',
        help='ArchLinuxARM-aarch64-latest.tar.gz path',
    )
    parser.add_argument(
        '--device-pkg',
        type=Path,
        action='append',
        required=True,
        help='Path to erhai-*.pkg.tar.zst (repeatable)',
    )
    parser.add_argument(
        '--omarchy-gpg',
        type=Path,
        default=Path('/root/oppomarchy/refs/omarchy-iso/builder/omarchy.gpg'),
        help='Omarchy GPG public key for initial keyring trust',
    )
    parser.add_argument('--output', type=Path, required=True, help='New output directory')
    parser.add_argument('--jobs', type=int, default=os.cpu_count() or 4)
    parser.add_argument('--username', default='omarchy')
    parser.add_argument('--password', default='omarchy')
    parser.add_argument('--hostname', default='oppomarchy')
    parser.add_argument('--timeout', type=int, default=5400)
    args = parser.parse_args()

    tarball = args.tarball.resolve()
    if not tarball.is_file():
        parser.error(f'Arch Linux ARM tarball not found: {tarball}')
    if not has_arm64_binfmt():
        die('ARM64 binfmt_misc (qemu-aarch64) is required to build aarch64 rootfs')

    lock = read_json(ARCH_REPO / 'packaging/omarchy-desktop/source.json')
    selected = {}
    selected_paths = {}
    for path in args.device_pkg:
        resolved = path.resolve()
        if not resolved.is_file():
            die(f'Device package not found: {resolved}')
        info = read_arch_pkginfo(resolved)
        pkgname = info.get('pkgname')
        if not pkgname:
            die(f'Missing pkgname in {resolved}')
        if pkgname in selected:
            die(f'Duplicate device package: {pkgname}')
        selected[pkgname] = {
            'file': resolved.name,
            'pkgver': info.get('pkgver', ''),
            'arch': info.get('arch', ''),
            'sha256': sha256_file(resolved),
        }
        selected_paths[pkgname] = resolved

    required = {
        'erhai-kernel',
        'erhai-firmware',
        'erhai-audio',
        'erhai-device-support',
        'erhai-omarchy-support',
        'erhai-mesa',
        'erhai-sensors',
        'erhai-iris-vaapi',
        'erhai-video-defaults',
        'erhai-device',
    }
    missing = sorted(required - set(selected))
    if missing:
        die(f'Missing required device packages: {", ".join(missing)}')

    out_dir = args.output.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = out_dir / 'repo'
    repo_dir.mkdir(parents=True, exist_ok=True)
    for pkg_path in selected_paths.values():
        stage_link_or_copy(pkg_path, repo_dir / pkg_path.name)

    assembly_script = (ARCH_REPO / 'tools/lib/omarchy-rootfs.sh').resolve()
    env = dict(os.environ, WORK_DIR=str(out_dir))
    cmd = [
        '/bin/bash',
        str(assembly_script),
        str(tarball),
        str(args.jobs),
        args.username,
        args.password,
        args.hostname,
        ' '.join(lock['omarchy_servers']),
        ' '.join(lock['pacman_mirrors']),
        ' '.join(lock['packages']),
        str(args.omarchy_gpg.resolve()) if args.omarchy_gpg.is_file() else '',
    ]
    started = time.monotonic()
    subprocess.run(cmd, env=env, check=True, timeout=args.timeout)
    elapsed = round(time.monotonic() - started, 1)

    rootfs = out_dir / 'rootfs.squashfs'
    if not rootfs.is_file():
        die(f'Expected rootfs output missing: {rootfs}')
    shutil.rmtree(repo_dir, ignore_errors=True)

    installed = dict(
        line.split(' ', 1) for line in (out_dir / 'rootfs-packages.txt').read_text().splitlines() if ' ' in line
    )
    omarchy_version = installed.get('omarchy', '').rsplit('-', 1)[0]
    expected_version = lock['release']['omarchy_version']
    if omarchy_version != expected_version:
        die(f'Installed omarchy {omarchy_version!r} does not match source.json {expected_version!r}; update the pinned version')
    project_version = next(
        line.strip()
        for line in (ARCH_REPO / 'packaging/VERSION').read_text().splitlines()
        if line.strip() and not line.startswith('#')
    )

    manifest = {
        'status': 'OFFLINE_CANDIDATE',
        'release': lock['release'],
        'project_version': project_version,
        'username': args.username,
        'hostname': args.hostname,
        'elapsed_seconds': elapsed,
        'rootfs_file': rootfs.name,
        'rootfs_bytes': rootfs.stat().st_size,
        'rootfs_sha256': sha256_file(rootfs),
        'device_packages': selected,
    }
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(f'Omarchy {omarchy_version} rootfs ready: {rootfs} ({rootfs.stat().st_size / (1024**3):.2f} GiB, {elapsed}s)', flush=True)


if __name__ == '__main__':
    main()
