#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build erhai-switch-opd2409.zip KernelSU/Magisk dual-boot switcher module."""
import argparse
import os
from pathlib import Path
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--upstream',
        type=Path,
        default=Path(os.environ.get('ERHAI_UPSTREAM', '/root/oppomarchy/refs/onepluspad-2pro-mainline')),
    )
    parser.add_argument('--action', type=Path, default=Path(__file__).resolve().parent / 'ksu-action.sh')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()

    ksu_src = args.upstream / 'switch/ksu-module'
    sw_src = args.upstream / 'switch'

    erhai_switch = (sw_src / 'erhai-switch').read_text().replace('\r\n', '\n')
    erhai_switch = erhai_switch.replace(
        "run_logged svc power reboot || die 'Images installed, but reboot failed; save your work and reboot manually.'",
        "(run_logged /system/bin/svc power reboot || run_logged /system/bin/reboot) || die 'Images installed, but reboot failed; save your work and reboot manually.'",
    )
    erhai_switch = erhai_switch.replace(
        "run_logged systemctl reboot || die 'Images installed, but reboot failed; save your work and reboot manually.'",
        "(run_logged systemctl reboot || run_logged systemctl reboot -i) || die 'Images installed, but reboot failed; save your work and reboot manually.'",
    )

    customize = (ksu_src / 'customize.sh').read_text().replace('\r\n', '\n')
    if 'action.sh' not in customize:
        customize += '\n[ -f "$MODPATH/action.sh" ] && set_perm "$MODPATH/action.sh" 0 0 0755\n'

    module_prop = (
        'id=erhai_switch\n'
        'name=Oppomarchy dual boot switch (OPD2409/erhai)\n'
        'version=v4.6.1-opd2409\n'
        'versionCode=10\n'
        'author=yzddmr6, shenlei99132, oppomarchy\n'
        'description=Reboot OPPO Pad 4 Pro (OPD2409) / OnePlus Pad 2 Pro (OPD2413) into Omarchy 4.6.1 Linux by rotating the active slot boot triplet.\n'
    )

    action_sh = args.action.read_text().replace('\r\n', '\n')
    switch_common = (sw_src / 'switch-common.sh').read_text().replace('\r\n', '\n')
    webroot_html = (ksu_src / 'webroot/index.html').read_text().replace('\r\n', '\n')

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.output, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        def write_entry(name, data, mode=0o644):
            zi = zipfile.ZipInfo(name, date_time=(2026, 12, 14, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = (0o100000 | mode) << 16
            zf.writestr(zi, data.encode('utf-8'))

        write_entry('customize.sh', customize, 0o644)
        write_entry('module.prop', module_prop, 0o644)
        write_entry('action.sh', action_sh, 0o755)
        write_entry('erhai-switch', erhai_switch, 0o755)
        write_entry('switch-common.sh', switch_common, 0o644)
        write_entry('webroot/index.html', webroot_html, 0o644)

    print(f'Built KernelSU switcher module: {args.output} ({args.output.stat().st_size} bytes)')


if __name__ == '__main__':
    main()
