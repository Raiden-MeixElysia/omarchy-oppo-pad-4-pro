#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline checks of partition.py against layouts that were written to a real 512 GB OPD2409."""
import unittest

import partition

HEAD = 'First usable sector is 6, last usable sector is 124196858\n\nNumber  Start (sector)    End (sector)  Size       Code  Name\n'
SUPER = '  14          369388         3643623   12.5 GiB    FFFF  super\n'
USERDATA = '  15         3643624         7837927   16.0 GiB    A03A  userdata\n'
LINUX_80 = ('  16         7839744        28811263   80.0 GiB    8300  linux_rootfs\n'
            '  17        28811264       124196858   363.9 GiB   8300  linux_data\n')


class Plan(unittest.TestCase):
    def test_layouts_written_to_the_tablet(self):
        table = HEAD + SUPER + USERDATA + LINUX_80
        self.assertEqual(partition.make_plan(table, 40)['new'], {
            16: ('linux_rootfs', 7839744, 18325503), 17: ('linux_data', 18325504, 124196858)})
        self.assertEqual(partition.make_plan(table, 80)['new'], {
            16: ('linux_rootfs', 7839744, 28811263), 17: ('linux_data', 28811264, 124196858)})

    def test_userdata_and_earlier_partitions_are_never_touched(self):
        args = partition.sgdisk_args(partition.make_plan(HEAD + SUPER + USERDATA + LINUX_80, 40))
        self.assertEqual([a for a in args if a.startswith('--delete')], ['--delete=16', '--delete=17'])
        self.assertFalse([a for a in args if a.startswith(('--new=15', '--new=14'))])

    def test_refusals(self):
        macos = '  16  7839744  8101887  1024.0 MiB  EF00  macos_esp\n  17  8101888  124196858  442.9 GiB  AF0A  macos\n'
        for table, size in (
            (HEAD + SUPER + USERDATA, 40),
            (HEAD + SUPER + USERDATA + macos, 40),
            (HEAD + SUPER + USERDATA + LINUX_80 + '  18  1  2  8.0 KiB  FFFF  other\n', 40),
            (HEAD + SUPER + USERDATA + LINUX_80, 20),
            (HEAD + SUPER + USERDATA + LINUX_80, 440),
            (HEAD + SUPER, 40),
        ):
            with self.subTest(size=size, table=table[-60:]), self.assertRaises(SystemExit):
                partition.make_plan(table, size)
        self.assertIn(16, partition.make_plan(HEAD + SUPER + USERDATA + macos, 40, erase_macos=True)['new'])


if __name__ == '__main__':
    unittest.main()
