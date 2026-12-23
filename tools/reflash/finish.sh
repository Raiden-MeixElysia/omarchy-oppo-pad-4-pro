#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# On the tablet, last step: check both filesystems, then write the Omarchy boot images, boot_a last.
set -e
R=$(readlink -f /dev/disk/by-partlabel/linux_rootfs)
D=$(readlink -f /dev/disk/by-partlabel/linux_data)
fail() { echo "FINAL-FAILED $*"; exit 1; }
e2fsck -fn "$R" || fail root-fsck
e2fsck -fn "$D" || fail data-fsck
mkdir -p /run/r
mount -t ext4 -o ro,noload "$R" /run/r
S=/run/r/var/lib/erhai/switch/ubuntu
mkdir -p /run/trip; cp $S/*.img $S/SHA256SUMS /run/trip/
umount /run/r
cd /run/trip; sha256sum -c SHA256SUMS || fail triplet
for n in init_boot vendor_boot boot; do
  p=/dev/disk/by-partlabel/${n}_a
  [ "$(stat -c %s $n.img)" -le "$(blockdev --getsize64 $p)" ] || fail "$n size"
done
B=$(readlink -f /dev/disk/by-partlabel/boot_a); blockdev --setrw "${B%%[0-9]*}"
# boot_a last.
for n in init_boot vendor_boot boot; do
  p=/dev/disk/by-partlabel/${n}_a
  dd if=$n.img of=$p bs=4M conv=fsync 2>/dev/null
  echo 3 >/proc/sys/vm/drop_caches
  cmp -n "$(stat -c %s $n.img)" $n.img $p || fail "$n readback"
  echo "$n written and read back"
done
sync
echo FINAL-OK
