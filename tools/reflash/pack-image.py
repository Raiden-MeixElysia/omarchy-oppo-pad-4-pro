#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""pack-image.py RAW OUT.zst: the nonzero 1 MiB pieces of a sparse image as [u64 offset][u32 len][data] records, zstd compressed."""
import errno, os, struct, subprocess, sys
raw, out = sys.argv[1:3]
fd = os.open(raw, os.O_RDONLY)
size = os.fstat(fd).st_size
B = 1 << 20
zero = bytes(B)
z = subprocess.Popen(['zstd', '-3', '-T8', '-q', '-f', '-o', out], stdin=subprocess.PIPE)
count = total = 0
pos = 0
while pos < size:
    try:
        d = os.lseek(fd, pos, os.SEEK_DATA)
    except OSError as exc:
        if exc.errno != errno.ENXIO:  # ENXIO: no data after pos
            raise
        break
    pos = d // B * B
    end = os.lseek(fd, d, os.SEEK_HOLE)
    while pos < end:
        data = os.pread(fd, min(B, size - pos), pos)
        if data != zero[:len(data)]:
            z.stdin.write(struct.pack('<QI', pos, len(data)) + data)
            count += 1; total += len(data)
        pos += B
if not count:
    sys.exit(f'{raw} holds no data')
z.stdin.write(struct.pack('<QI', count, 0)); z.stdin.close()
assert z.wait() == 0
print(f'{os.path.basename(raw)}: {size} bytes, {count} records, {total >> 20} MiB data, {os.path.getsize(out) >> 20} MiB packed')
