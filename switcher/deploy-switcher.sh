#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# 在电脑端执行：将双系统切换模块与 KernelSU 操作脚本部署到已 Root 的 OPPO Pad 4 Pro (OPD2409)
# 用法：./deploy-switcher.sh <SERIAL> <erhai-switch-opd2409.zip>
set -euo pipefail

serial=${1:?usage: $0 <serial> <erhai-switch-opd2409.zip>}
zip=${2:?usage: $0 <serial> <erhai-switch-opd2409.zip>}
here=$(cd "$(dirname "$0")" && pwd)

[ -f "$zip" ] || { echo "no such zip: $zip" >&2; exit 1; }

adb -s "$serial" push "$zip" /data/local/tmp/erhai-switch.zip >/dev/null
adb -s "$serial" push "$here/ksu-action.sh" /data/local/tmp/action.sh >/dev/null
adb -s "$serial" push "$here/device-setup.sh" /data/local/tmp/device-setup.sh >/dev/null

adb -s "$serial" shell 'su -c "sh /data/local/tmp/device-setup.sh"'
