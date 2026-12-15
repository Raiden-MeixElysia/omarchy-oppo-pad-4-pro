#!/system/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# KernelSU 模块「操作」按钮：切换到 Omarchy (Linux) 并重启
LOG=/data/local/tmp/erhai-switch-action.log

echo "[action] switch to Omarchy (Linux)" | tee -a "$LOG"
/data/adb/modules/erhai_switch/system/bin/erhai-switch to-ubuntu --no-reboot 2>&1 | tee -a "$LOG"
rc=$?
echo "[action] erhai-switch exit=$rc" | tee -a "$LOG"
if [ "$rc" -eq 0 ]; then
    echo "[action] rebooting into Omarchy..." | tee -a "$LOG"
    /system/bin/svc power reboot || /system/bin/reboot
else
    echo "[action] failed, see $LOG" | tee -a "$LOG"
fi
exit "$rc"
