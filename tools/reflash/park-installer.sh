#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# park-installer.sh SERIAL INSTALLER.img INSTALLER_SHA256
# Runs as root in Omarchy on the tablet: stock init_boot/vendor_boot plus the RAM installer in boot_a.
# That is the combination the installer has booted with before. No reboot here.
set -Eeuo pipefail
fail() { echo "PARK-FAILED $*"; exit 1; }
[ $# = 3 ] || fail "usage: park-installer.sh SERIAL INSTALLER.img INSTALLER_SHA256"
SERIAL=$1; I=$2; W=$3
A=/var/lib/erhai/switch/android
U=/var/lib/erhai/switch/ubuntu
P=/dev/disk/by-partlabel
tr ' ' '\n' </proc/cmdline | grep -qxF "oplusboot.serialno=$SERIAL" || fail serial
[ "$(sha256sum <"$I" | cut -c1-64)" = "$W" ] || fail installer
(cd "$A" && sha256sum -c --quiet SHA256SUMS) || fail stock
(cd "$U" && sha256sum -c --quiet SHA256SUMS) || fail omarchy
for n in boot init_boot vendor_boot; do
  [ "$(blockdev --getsize64 $P/${n}_a)" = "$(stat -c %s "$A/$n.img")" ] || fail "$n size"
done
[ "$(blockdev --getsize64 $P/boot_a)" = "$(stat -c %s "$I")" ] || fail 'installer size'
rollback() {
  trap - ERR
  echo 'write failed, restoring the Omarchy boot files'
  for n in init_boot vendor_boot boot; do
    dd if="$U/$n.img" of="$P/${n}_a" bs=4M conv=fsync status=none || true
    echo 3 >/proc/sys/vm/drop_caches
    cmp "$U/$n.img" "$P/${n}_a" && echo "$n restored" || echo "$n NOT RESTORED"
  done
  fail 'rolled back'
}
D=$(readlink -f $P/boot_a); blockdev --setrw "${D%%[0-9]*}"
trap rollback ERR
put() {
  blockdev --setrw "$(readlink -f "$2")"
  dd if="$1" of="$2" bs=4M conv=fsync status=none
  echo 3 >/proc/sys/vm/drop_caches
  cmp "$1" "$2"
  echo "$(basename "$2") written and read back"
}
put "$A/init_boot.img" $P/init_boot_a
put "$A/vendor_boot.img" $P/vendor_boot_a
put "$I" $P/boot_a
sync
echo PARK-OK
