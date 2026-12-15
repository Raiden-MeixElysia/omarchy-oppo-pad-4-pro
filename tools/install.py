#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Install Omarchy 4.6.1 onto OPPO Pad 4 Pro (OPD2409) or OnePlus Pad 2 Pro (OPD2413).

Delegates device backup, sparse image flashing, and recovery to upstream's verified
Installer while adding OPD2409 support, optional --allow-untested-firmware, KernelSU/Magisk
su auto-detection, and native WSL/Linux image staging.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import uuid

_TOOLS_DIR = Path(__file__).resolve().parent
_BUNDLED_UPSTREAM = _TOOLS_DIR / 'upstream'
if 'ERHAI_UPSTREAM' not in os.environ and (_BUNDLED_UPSTREAM / 'tools/install.py').is_file():
    os.environ['ERHAI_UPSTREAM'] = str(_BUNDLED_UPSTREAM)
if sys.path[0] != str(_TOOLS_DIR):
    sys.path.insert(0, str(_TOOLS_DIR))

from lib.arch_workspace import ARCH_REPO, UPSTREAM_REPO, detect_container_runtime, sha256_file  # noqa: E402
from lib.install_tools import ext2simg  # noqa: E402

UPSTREAM = _BUNDLED_UPSTREAM if (_BUNDLED_UPSTREAM / 'tools/install.py').is_file() else UPSTREAM_REPO
if not (UPSTREAM / 'tools/install.py').is_file():
    raise SystemExit(
        f'Oppomarchy installer helper missing at {UPSTREAM / "tools/install.py"}. '
        'Run from release/tools/ or set ERHAI_UPSTREAM to onepluspad-2pro-mainline.'
    )
sys.path.insert(0, str(UPSTREAM / 'tools'))
import install as upstream_install  # noqa: E402

SUPPORTED_MODELS = ('OPD2409', 'OPD2413')


def _find_asset(*candidates):
    for p in candidates:
        if p.is_file():
            return p
    return candidates[0]


def check_opd_firmware(plan, allow_untested=False):
    cfg_path = _find_asset(
        _TOOLS_DIR / 'packaging/installation.json',
        ARCH_REPO / 'packaging/installation.json',
        UPSTREAM / 'packaging/installation.json',
    )
    supported = json.loads(cfg_path.read_text())
    if plan['firmware'] not in supported.get('tested_firmware_fingerprints', []):
        if allow_untested:
            print(
                f"WARNING: Firmware '{plan['firmware']}' is not in tested_firmware_fingerprints; "
                'continuing because --allow-untested-firmware was passed.',
                flush=True,
            )
            return
        raise RuntimeError(
            f"Firmware '{plan['firmware']}' is outside the tested installation list. "
            'Re-run with --allow-untested-firmware after verifying your OPD2409/OPD2413 backups.'
        )


class OppomarchyInstaller(upstream_install.Installer):
    def android(self, script, timeout=60, output=None):
        model_check = ' || '.join(f'test "$m" = {shlex.quote(m)}' for m in SUPPORTED_MODELS)
        identity = (
            'set -e; '
            f'test "$(getprop ro.serialno)" = {shlex.quote(self.args.serial)}; '
            f'm="$(getprop ro.product.model)"; ({model_check}); '
            'test "$(id -u)" = 0; '
        )
        su_bin = getattr(self.args, 'su_bin', None) or 'su'
        return self.run(
            ['adb', '-s', self.args.serial, 'exec-out', su_bin, '-c', identity + script],
            timeout,
            output,
        )

    def check_device(self):
        plan = self.inspect(require_linux=False)
        check_opd_firmware(plan, allow_untested=self.args.allow_untested_firmware)
        model = self.android('getprop ro.product.model').strip()
        print(f'{model}, Android firmware and active slot A: OK')

    def prepare(self):
        plan = self.load_backup()
        check_opd_firmware(plan, allow_untested=self.args.allow_untested_firmware)
        upstream_install.check_linux_layout(plan)
        try:
            converter, converter_record = ext2simg()
        except Exception:
            img2simg = shutil.which('ext2simg') or shutil.which('img2simg')
            if not img2simg:
                raise
            converter = Path(img2simg)
            converter_record = {'system_binary': str(converter), 'sha256': sha256_file(converter)}
        if not self.args.rootfs:
            raise RuntimeError('--rootfs is required for prepare')
        rootfs = self.args.rootfs.resolve()
        manifest = json.loads(rootfs.with_name('manifest.json').read_text())
        if sha256_file(rootfs) != manifest['rootfs_sha256']:
            raise RuntimeError('Root filesystem does not match its build manifest')
        version_path = _find_asset(_TOOLS_DIR / 'packaging/VERSION', ARCH_REPO / 'packaging/VERSION')
        identity = {
            'project_version': version_path.read_text().strip(),
            'serial': self.args.serial,
            'rootfs_sha256': manifest['rootfs_sha256'],
            'prepared_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'partition_layout': 'existing linux_rootfs and linux_data; GPT unchanged',
        }
        marker = self.work / 'installation.json'
        if self.args.resume_prepare:
            staged = json.loads(marker.read_text())
            if any(staged[k] != identity[k] for k in ('serial', 'rootfs_sha256', 'project_version')):
                raise RuntimeError('Staged root belongs to different installation inputs')
        else:
            marker.write_text(json.dumps(identity, indent=2) + '\n')

        completed = self.work / 'filesystems-ready.json'
        runner_used = 'native'
        if self.args.resume_prepare and completed.exists():
            if json.loads(completed.read_text()) != json.loads(marker.read_text()):
                raise RuntimeError('Prepared filesystems belong to different installation inputs')
        else:
            prepare_script = _find_asset(_TOOLS_DIR / 'lib/install-images.sh', ARCH_REPO / 'tools/lib/install-images.sh')
            root_bytes = str(plan['partitions']['linux_rootfs']['bytes'])
            home_bytes = str(plan['partitions']['linux_data']['bytes'])
            if shutil.which('unsquashfs') and shutil.which('mke2fs') and shutil.which('e2fsck'):
                if os.geteuid() == 0:
                    runner_used = 'root'
                    unshare_cmd = []
                elif shutil.which('podman'):
                    runner_used = 'podman-unshare'
                    unshare_cmd = ['podman', 'unshare']
                else:
                    runner_used = 'native-unshare'
                    unshare_cmd = ['unshare', '--map-root-user']
                cmd = [
                    *unshare_cmd,
                    '/usr/bin/env',
                    f'WORK_DIR={self.work}',
                    f'INPUT_FILE={rootfs}',
                    '/bin/bash',
                    str(prepare_script),
                    root_bytes,
                    home_bytes,
                    '',
                    str(self.args.test_recovery),
                    str(int(self.args.resume_prepare)),
                ]
                self.run(cmd, 1800)
            else:
                mode, runtime = detect_container_runtime()
                runner_used = mode
                container = 'erhai-install-' + uuid.uuid4().hex[:12]
                image = 'docker.io/library/archlinux:latest'
                try:
                    self.run(
                        [
                            runtime,
                            'run',
                            '--rm',
                            '--name',
                            container,
                            '--cap-add',
                            'SYS_ADMIN',
                            '-v',
                            f'{self.work}:/work',
                            '-v',
                            f'{rootfs}:/input/rootfs.squashfs:ro',
                            '-v',
                            f'{prepare_script}:/prepare:ro',
                            image,
                            'bash',
                            '-euo',
                            'pipefail',
                            '-c',
                            'pacman -Sy --noconfirm squashfs-tools e2fsprogs python && '
                            f'bash /prepare {root_bytes} {home_bytes} "{os.getuid()}:{os.getgid()}" '
                            f'{self.args.test_recovery} {int(self.args.resume_prepare)}',
                        ],
                        1800,
                    )
                except BaseException:
                    subprocess.run([runtime, 'rm', '-f', container], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    raise

        images = self.work / 'images'
        summary = {'runner': runner_used, 'converter': converter_record, 'images': {}}
        for name in ('linux_rootfs', 'linux_data'):
            raw = images / f'{name}.raw'
            sparse = images / f'{name}.simg'
            if not sparse.exists() or raw.exists():
                self.run([converter, raw, sparse], 1800)
                raw.unlink()
            size = upstream_install.sparse_size(sparse)
            if size != plan['partitions'][name]['bytes']:
                raise RuntimeError(f'{name}: sparse image size mismatch')
            summary['images'][name] = {'file': sparse.name, 'sha256': sha256_file(sparse), 'raw_bytes': size}
        (self.work / 'prepared.json').write_text(json.dumps(summary, indent=2) + '\n')
        print('Prepared private sparse ext4 images: OK')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--serial', required=True, help='ADB / Fastboot serial number')
    parser.add_argument('--work', type=Path, required=True, help='Per-device work and backup directory')
    parser.add_argument(
        '--phase',
        choices=('check-device', 'backup', 'prepare', 'install', 'recover-android'),
        required=True,
    )
    parser.add_argument('--rootfs', type=Path, help='Path to rootfs.squashfs (for prepare)')
    parser.add_argument('--erase-linux', action='store_true', help='Confirm overwriting linux_rootfs and linux_data')
    parser.add_argument('--resume-prepare', action='store_true', help='Resume an interrupted prepare')
    parser.add_argument('--test-recovery', type=int, default=0, help='Seconds before first-boot recovery watchdog')
    parser.add_argument(
        '--allow-untested-firmware',
        action='store_true',
        help='Allow installing on OPD2409/OPD2413 ColorOS builds not in tested_firmware_fingerprints',
    )
    parser.add_argument(
        '--su-bin',
        default='su',
        help='Path to Android su binary (default: su; for Magisk pass /debug_ramdisk/su)',
    )
    args = parser.parse_args()

    inst = OppomarchyInstaller(args)
    getattr(inst, args.phase.replace('-', '_'))()


if __name__ == '__main__':
    main()
