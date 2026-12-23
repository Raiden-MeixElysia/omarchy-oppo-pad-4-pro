#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""On the tablet: take one item per TCP connection on [::]:9000.
Header line (JSON), then the payload. Replies one JSON line.
  file : {"mode":"file","path":...,"bytes":N,"sha256":...}
  image: {"mode":"image","part":NAME,"dev":...,"bytes":N}; payload is zstd of records [u64 offset][u32 len][data], len 0 ends."""
import fcntl, hashlib, json, os, socket, struct, subprocess, threading, time, traceback

BLKZEROOUT = 0x127F


def partition_ok(dev, name, size):
    base = '/sys/class/block/' + os.path.basename(dev)
    env = dict(l.split('=', 1) for l in open(base + '/uevent').read().splitlines())
    got = int(open(base + '/size').read()) * 512
    assert env.get('PARTNAME') == name, f'{dev} is {env.get("PARTNAME")}, not {name}'
    assert got == size, f'{dev} is {got} bytes, not {size}'


def exact(f, n):
    out = bytearray()
    while len(out) < n:
        b = f.read(n - len(out))
        if not b:
            raise EOFError('stream ended early')
        out += b
    return bytes(out)


def take_file(h, f):
    sha = hashlib.sha256()
    left = h['bytes']
    with open(h['path'], 'wb') as out:
        while left:
            b = f.read(min(1 << 20, left))
            if not b:
                raise EOFError('short file')
            out.write(b); sha.update(b); left -= len(b)
    assert sha.hexdigest() == h['sha256'], 'sha256 differs'
    return dict(ok=True, sha256=sha.hexdigest())


def take_image(h, f):
    dev = h['dev']
    partition_ok(dev, h['part'], h['bytes'])
    t0 = time.time()
    fd = os.open(dev, os.O_RDWR)
    step = 1 << 30
    for off in range(0, h['bytes'], step):
        fcntl.ioctl(fd, BLKZEROOUT, struct.pack('QQ', off, min(step, h['bytes'] - off)))
    tz = time.time()
    print('zeroed', dev, round(tz - t0, 1), 's', flush=True)
    z = subprocess.Popen(['zstd', '-dc'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

    def feed():
        try:
            while True:
                b = f.read1(1 << 20)
                if not b:
                    break
                z.stdin.write(b)
        finally:
            z.stdin.close()
    threading.Thread(target=feed, daemon=True).start()
    records, total, last = [], 0, time.time()
    while True:
        off, n = struct.unpack('<QI', exact(z.stdout, 12))
        if n == 0:
            assert off == len(records), f'{len(records)} records, sender had {off}'
            break
        assert off + n <= h['bytes'], 'record outside the partition'
        data = exact(z.stdout, n)
        assert os.pwrite(fd, data, off) == n
        records.append((off, n, hashlib.sha256(data).digest()))
        total += n
        if time.time() - last > 10:
            last = time.time(); print('written', dev, total >> 20, 'MiB', flush=True)
    os.fsync(fd)
    tw = time.time()
    open('/proc/sys/vm/drop_caches', 'w').write('3')
    for off, n, want in records:
        assert hashlib.sha256(os.pread(fd, n, off)).digest() == want, f'readback differs at {off}'
    os.close(fd)
    print('verified', dev, total >> 20, 'MiB', flush=True)
    return dict(ok=True, records=len(records), mib=total >> 20, zero_s=round(tz - t0), write_s=round(tw - tz), verify_s=round(time.time() - tw))


s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, b'usb0')
s.bind(('::', 9000)); s.listen(1)
print('listening', flush=True)
while True:
    c, _ = s.accept()
    try:
        f = c.makefile('rb', buffering=1 << 20)
        h = json.loads(f.readline())
        print('item', h, flush=True)
        r = take_file(h, f) if h['mode'] == 'file' else take_image(h, f)
    except BaseException as e:
        traceback.print_exc()
        r = dict(ok=False, error=f'{type(e).__name__}: {e}')
    try:
        c.sendall(json.dumps(r).encode() + b'\n')
    except OSError:
        pass
    c.close()
