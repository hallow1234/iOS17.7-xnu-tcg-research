#!/usr/bin/env python3
"""PROTOCOL-ONLY host for the QemuMetal wire, on Linux.

This deliberately implements the request/reply ENVELOPE of QemuMetalWire.h
(op 1..26) with minimal handles/values so the guest can advance through the
whole wire sequence and expose the next real obstacle.  IT DOES NOT RENDER,
DOES NOT WRITE FRAMEBUFFER PIXELS, AND IS NOT A FRAME DELIVERABLE.  A real
present/scanout result still requires a real GPU-side replay backend.

Based on qemu-metal-host-linux.py; keeps its slot arithmetic, heartbeat and log
ring, extends handle(op) with protocol stubs and records an op histogram.
"""
import argparse
import json
import mmap
import os
import struct
import sys
import time
from collections import Counter
from pathlib import Path

QM_MAGIC = 0x4c544d51
QM_VERSION = 1
QM_SLOTS = 9
QM_SLOT_ALIGNMENT = 0x4000
QM_CONTROL = 0x10000
QM_REQUEST = 0x20000
QM_REQUEST_BYTES = 0x70000
QM_REPLY = 0x90000
QM_REPLY_BYTES = 0x70000
QM_COMPLETIONS = 0x100000
QM_COMPLETION_SLOTS = 4096
QM_LOG = 0x1f0000
QM_LOG_BYTES = 0x10000
QM_HEAP = 0x200000

# QMOp (QemuMetalWire.h)
OPS = {
    1: 'OPEN', 2: 'RELEASE', 3: 'ANSWERS', 4: 'ANSWER', 5: 'TEXTURE',
    6: 'TEXTURE_ON_BUFFER', 7: 'TEXTURE_VIEW', 8: 'TEXTURE_PURGEABLE',
    9: 'TEXTURE_REPLACE', 10: 'TEXTURE_GET_BYTES', 11: 'LIBRARY', 12: 'FUNCTION',
    13: 'RENDER_PIPELINE', 14: 'COMPUTE_PIPELINE', 15: 'SAMPLER',
    16: 'DEPTH_STENCIL', 17: 'QUEUE', 18: 'EVENT', 19: 'EVENT_VALUE',
    20: 'EVENT_SET_VALUE', 21: 'FENCE', 22: 'COMMIT', 23: 'LINEAR_BYTES_PER_ROW',
    24: 'STITCHED_LIBRARY', 25: 'EXTERN_NAMES', 26: 'SOURCE_LIBRARY',
}
QM_OPEN = 1
QM_COMMIT = 22
QM_UNKNOWN = -2
QM_NOT_FOUND = -3

CONTROL = struct.Struct('<II9Q')
REQUEST_HEADER = struct.Struct('<II')
REPLY_HEADER = struct.Struct('<iIQ')
OPEN = struct.Struct('<QQ')
DEVICE_INFO = struct.Struct('<64s32s4Q Q')
ANSWER = struct.Struct('<QQ')
COMPLETION = struct.Struct('<QQdd96s')
U64 = struct.Struct('<Q')


def qm_slot(window, slot):
    half = window // 2 // QM_SLOT_ALIGNMENT * QM_SLOT_ALIGNMENT
    each = (window - half) // (QM_SLOTS - 1) // QM_SLOT_ALIGNMENT * QM_SLOT_ALIGNMENT
    return (half + (slot - 1) * each if slot else 0), (each if slot else half)


class Window:
    def __init__(self, path, slot):
        self.file = open(path, 'r+b')
        self.size = os.fstat(self.file.fileno()).st_size
        self.offset, self.bytes = qm_slot(self.size, slot)
        self.map = mmap.mmap(self.file.fileno(), 0)
        self.slot = slot

    def control(self):
        (magic, version, session, request, reply, host_beat, cw, cr, wb, lw, lr) = \
            CONTROL.unpack_from(self.map, self.offset + QM_CONTROL)
        return dict(magic=magic, version=version, session=session, request=request,
                    reply=reply, host_beat=host_beat, completions_written=cw,
                    completions_read=cr, window_bytes=wb, log_written=lw, log_read=lr)

    def write_control(self, **fields):
        current = self.control()
        current.update(fields)
        CONTROL.pack_into(self.map, self.offset + QM_CONTROL,
                          current['magic'], current['version'], current['session'],
                          current['request'], current['reply'], current['host_beat'],
                          current['completions_written'], current['completions_read'],
                          current['window_bytes'], current['log_written'], current['log_read'])

    def set_host_beat(self, value):
        struct.pack_into('<Q', self.map, self.offset + QM_CONTROL + 32, value)

    def set_reply(self, value):
        struct.pack_into('<Q', self.map, self.offset + QM_CONTROL + 24, value)

    def request(self):
        off = self.offset + QM_REQUEST
        op, size = REQUEST_HEADER.unpack_from(self.map, off)
        size = min(size, QM_REQUEST_BYTES - REQUEST_HEADER.size)
        return op, bytes(self.map[off + REQUEST_HEADER.size:off + REQUEST_HEADER.size + size])

    def reply(self, status, payload=b'', handle=0):
        off = self.offset + QM_REPLY
        REPLY_HEADER.pack_into(self.map, off, status, len(payload), handle)
        if payload:
            self.map[off + REPLY_HEADER.size:off + REPLY_HEADER.size + len(payload)] = payload

    def log_text(self, from_byte=0):
        off = self.offset + QM_LOG
        n = min(QM_LOG_BYTES, max(0, self.control()['log_written']))
        return bytes(self.map[off:off + n])[from_byte:]

    def write_completion(self, index, command_buffer, status=4):
        off = self.offset + QM_COMPLETIONS + (index % QM_COMPLETION_SLOTS) * COMPLETION.size
        now = time.time()
        COMPLETION.pack_into(self.map, off, command_buffer, status, now, now, b'')
        self.write_control(completions_written=index + 1)


class ProtocolStub:
    """Protocol-only answers; no rendering and no pixel writes."""

    def __init__(self, window):
        self.w = window
        self.next_handle = 1
        self.counts = Counter()
        self.answers_seen = []
        self.commits = []
        self.textures = []
        self.libraries = []

    def handle(self, kind, handle=None):
        h = handle if handle is not None else self.next_handle
        if handle is None:
            self.next_handle += 1
        return h, kind

    def dispatch(self, op, data):
        self.counts[op] += 1
        name = OPS.get(op, 'UNKNOWN')
        if op == QM_OPEN:
            session, wb = OPEN.unpack_from(data + bytes(16 - len(data)))
            info = DEVICE_INFO.pack(b'QemuMetal Linux protocol stub', b'UniXNU',
                                    1 << 30, 1024, 1024, 1024, 0)
            return 0, info, 1
        if op == 2:  # QM_RELEASE
            return 0, b'', 0
        if op == 3:  # QM_ANSWERS: count, then NUL-terminated selector names
            if len(data) < 8:
                return -1, b'short answers', 0
            count = U64.unpack_from(data, 0)[0]
            at = 8
            names = []
            out = bytearray()
            for _ in range(count):
                if at >= len(data):
                    return -1, b'short answers', 0
                end = data.find(b'\0', at)
                if end < 0:
                    return -1, b'short answers', 0
                names.append(data[at:end].decode('utf-8', 'replace'))
                at = end + 1
                out += ANSWER.pack(0, 0)   # known=0, value=0: no Metal queries answered
            self.answers_seen = names[:32]
            return 0, bytes(out), 0
        if op == 4:  # QM_ANSWER
            return QM_UNKNOWN, b'unknown selector', 0
        if op in (5, 6, 7):
            # QMTexture / OnBuffer / View: echo the descriptor as the reply payload.
            desc = data[:80] if len(data) >= 80 else data + bytes(80 - len(data))
            self.textures.append((name, len(data)))
            return 0, desc, self.handle(name)[0]
        if op == 8:  # TEXTURE_PURGEABLE
            return 0, U64.pack(0), 0
        if op in (9, 10):  # REPLACE / GET_BYTES: protocol ack only, no texture storage
            return 0, b'', 0
        if op == 11:  # QM_LIBRARY: handle, count=0
            self.libraries.append(len(data))
            return 0, U64.pack(0), self.handle(name)[0]
        if op == 12:  # QM_FUNCTION: a stub function handle + function type 0
            return 0, U64.pack(0), self.handle(name)[0]
        if op == 13:  # RENDER_PIPELINE
            return 0, b'', self.handle(name)[0]
        if op == 14:  # COMPUTE_PIPELINE: handle + maxThreads + executionWidth
            return 0, U64.pack(0) * 4, self.handle(name)[0]
        if op in (15, 16, 17, 18, 21):  # sampler/depth/queue/event/fence: handle only
            return 0, b'', self.handle(name)[0]
        if op == 19:  # EVENT_VALUE
            return 0, U64.pack(0), 0
        if op == 20:  # EVENT_SET_VALUE
            return 0, b'', 0
        if op == QM_COMMIT:  # queue, commandBuffer, offset, length
            cb = U64.unpack_from(data, 8)[0] if len(data) >= 16 else 0
            self.commits.append(cb)
            self.w.write_completion(self.counts[op] - 1, cb, 4)
            return 0, b'', 0
        if op == 23:  # LINEAR_BYTES_PER_ROW
            return 0, U64.pack(0), 0
        if op in (24, 25, 26):  # stitched/extern/source libraries
            return 0, U64.pack(0), self.handle(name)[0]
        return -1, ('unsupported op %d' % op).encode(), 0


def serve(window, seconds, verbose=True):
    stub = ProtocolStub(window)
    handled = 0
    last_request = 0
    last_log = 0
    beat = 0
    deadline = time.time() + seconds
    announced = False
    while time.time() < deadline:
        control = window.control()
        if not announced and control['magic'] == QM_MAGIC:
            announced = True
            if verbose:
                print('[host] guest announced: version=%d session=0x%x window=%d MiB'
                      % (control['version'], control['session'], control['window_bytes'] >> 20),
                      flush=True)
        beat += 1
        window.set_host_beat(beat)
        if control['request'] and control['request'] != last_request:
            op, payload = window.request()
            last_request = control['request']
            status, reply_payload, handle = stub.dispatch(op, payload)
            window.reply(status, reply_payload, handle)
            window.set_reply(last_request)
            handled += 1
            if verbose:
                print('[host] op %d %s bytes=%d -> status=%d reply=%d handle=%d'
                      % (op, OPS.get(op, 'UNKNOWN'), len(payload), status, len(reply_payload), handle),
                      flush=True)
        text = window.log_text(last_log)
        if text:
            last_log += len(text)
            if verbose:
                for line in text.decode('utf-8', 'replace').splitlines():
                    print('[guest] %s' % line, flush=True)
        time.sleep(0.005)
    if verbose:
        print('[host] op histogram: %s' % dict(sorted(stub.counts.items())), flush=True)
        print('[host] answers(32): %s' % stub.answers_seen, flush=True)
        print('[host] commits: %d first=%s' % (len(stub.commits), stub.commits[:8]), flush=True)
    return handled, stub


def selftest():
    with __import__('tempfile').TemporaryDirectory() as scratch:
        path = Path(scratch) / 'shared.bin'
        path.write_bytes(bytes(32 << 20))
        w = Window(path, 0)
        w.write_control(magic=QM_MAGIC, version=QM_VERSION, session=1, window_bytes=32 << 20)
        off = QM_REQUEST
        REQUEST_HEADER.pack_into(w.map, off, 3, 8 + len(b'sample\0'))
        U64.pack_into(w.map, off + 8, 1)
        w.map[off + 16:off + 16 + 7] = b'sample\0'
        w.write_control(request=1)
        got, stub = serve(w, seconds=1, verbose=False)
        assert got == 1, got
        assert stub.counts[3] == 1 and stub.answers_seen == ['sample'], stub.answers_seen
        status, size, handle = REPLY_HEADER.unpack_from(w.map, QM_REPLY)
        assert status == 0 and size == 16, (status, size)
        print('selftest OK: QM_ANSWERS parsed and answered')
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--window', type=Path)
    ap.add_argument('--slot', type=int, default=0)
    ap.add_argument('--seconds', type=int, default=300)
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--report', type=Path)
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if not args.window:
        raise SystemExit('--window is required (or --selftest)')
    if not args.window.is_file():
        raise SystemExit('no such window file: %s' % args.window)
    if not 0 <= args.slot < QM_SLOTS:
        raise SystemExit('--slot is 0..%d' % (QM_SLOTS - 1))
    w = Window(args.window, args.slot)
    print('[host] PROTOCOL STUB (no rendering, no pixels): %s slot %d'
          % (args.window, args.slot), flush=True)
    handled, stub = serve(w, args.seconds)
    record = dict(window=str(args.window), slot=args.slot, seconds=args.seconds,
                  answered=handled, control=w.control(),
                  op_histogram=dict(sorted(stub.counts.items())),
                  answers=stub.answers_seen, commits=stub.commits)
    if args.report:
        args.report.write_text(json.dumps(record, indent=1) + '\n')
    print('[host] %d request(s) answered' % handled, flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
