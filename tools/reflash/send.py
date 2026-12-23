#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""On the PC: send.py IFINDEX file LOCAL REMOTE | send.py IFINDEX image LOCAL.zst PART DEV BYTES"""
import hashlib, json, socket, sys, time
from pathlib import Path
idx, mode, local = int(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
if mode == 'file':
    h = dict(mode='file', path=sys.argv[4], bytes=local.stat().st_size, sha256=hashlib.sha256(local.read_bytes()).hexdigest())
else:
    h = dict(mode='image', part=sys.argv[4], dev=sys.argv[5], bytes=int(sys.argv[6]))
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
s.settimeout(30)
s.connect(('fe80::50:49ff:fe77:2', 9000, 0, idx))
s.settimeout(3600)
t = time.time()
s.sendall(json.dumps(h).encode() + b'\n')
with local.open('rb') as f:
    for b in iter(lambda: f.read(1 << 20), b''):
        s.sendall(b)
s.shutdown(socket.SHUT_WR)
r = s.makefile('rb').readline()
print(local.name, r.decode().strip() or 'NO REPLY', f'{time.time() - t:.0f}s', flush=True)
sys.exit(0 if r and json.loads(r).get('ok') else 1)
