#!/system/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# 在 Android root shell 中部署 erhai_switch 到 /data/adb/modules/erhai_switch
set -e

MOD=/data/adb/modules/erhai_switch
ZIP=/data/local/tmp/erhai-switch.zip
ACTION=/data/local/tmp/action.sh

unzip -l "$ZIP" >/dev/null 2>&1 || {
    echo "missing or invalid $ZIP" >&2
    exit 1
}

rm -rf "$MOD"
mkdir -p "$MOD/system/bin"
cd "$MOD"
unzip -o "$ZIP" >/dev/null

if [ -f "$MOD/erhai-switch" ] && [ ! -f "$MOD/system/bin/erhai-switch" ]; then
    mv -f "$MOD/erhai-switch" "$MOD/system/bin/erhai-switch"
fi
if [ -f "$MOD/switch-common.sh" ] && [ ! -f "$MOD/system/bin/switch-common.sh" ]; then
    mv -f "$MOD/switch-common.sh" "$MOD/system/bin/switch-common.sh"
fi

chmod 0755 "$MOD/system/bin/erhai-switch" "$MOD/system/bin/switch-common.sh" 2>/dev/null || true

if [ -f "$ACTION" ]; then
    cp "$ACTION" "$MOD/action.sh"
    chown 0:0 "$MOD/action.sh"
    chmod 0755 "$MOD/action.sh"
fi

if [ ! -x /data/adb/ksu/bin/busybox ] && [ -x /data/adb/magisk/busybox ]; then
    mkdir -p /data/adb/ksu/bin
    ln -sf /data/adb/magisk/busybox /data/adb/ksu/bin/busybox
fi

restorecon -R "$MOD" 2>/dev/null || chcon -R u:object_r:magisk_file:s0 "$MOD" 2>/dev/null || true

ls -l "$MOD" "$MOD/system/bin"
echo "OK"
