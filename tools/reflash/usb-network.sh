#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# On the tablet: add a USB network function next to the installer's serial port.
# Reverts by itself unless /run/ncm-ok appears within 120 seconds.
g=/sys/kernel/config/usb_gadget/erhai-installer
udc=$(ls /sys/class/udc | head -n 1)
sleep 2
echo "" > $g/UDC
sleep 1
echo 0xEF > $g/bDeviceClass; echo 0x02 > $g/bDeviceSubClass; echo 0x01 > $g/bDeviceProtocol
mkdir -p $g/functions/ncm.usb0
echo 02:50:49:77:00:01 > $g/functions/ncm.usb0/host_addr
echo 02:50:49:77:00:02 > $g/functions/ncm.usb0/dev_addr
ln -s $g/functions/ncm.usb0 $g/configs/c.1/ncm.usb0
echo $udc > $g/UDC
sleep 2
n=$(cat $g/functions/ncm.usb0/ifname)
ip addr add 169.254.77.2/16 dev $n; ip link set $n up
i=0
while [ ! -e /run/ncm-ok ] && [ $i -lt 120 ]; do sleep 1; i=$((i+1)); done
if [ ! -e /run/ncm-ok ]; then
  echo "" > $g/UDC; sleep 1; rm $g/configs/c.1/ncm.usb0; echo $udc > $g/UDC; echo reverted
fi
