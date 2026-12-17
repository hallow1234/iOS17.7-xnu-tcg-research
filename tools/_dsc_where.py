#!/usr/bin/env python3
"""Turn `image+0xoff` into a named function by disassembling the dsc around it.

The shared cache has no LC_FUNCTION_STARTS and no local symbols on this build, so the
only way to name a frame is to look at the code: find the prologue that owns the offset,
then resolve every `adrp/add` or `adrp/ldr` pair to the __cstring it touches and every
`bl` to another image+offset.  A function that touches "ControlCenter" strings and calls
XPC is self-describing.

Usage:
  _dsc_where.py CoreServices 0x13228 --back 0x600 --fwd 0x100
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dsc_read as R
from _name_frames import all_images, macho, read_vm, cstr_at, DSC


def slice_to_file(cs, va, n):
    data = read_vm(cs, va, n)
    fd, path = tempfile.mkstemp(suffix='.bin', prefix='dsc-')
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    return path, data


def disasm(va, n, cs):
    path, data = slice_to_file(cs, va, n)
    cmd = ['aarch64-linux-gnu-objdump', '-D', '-b', 'binary', '-m', 'aarch64',
           '--adjust-vma=0x%x' % va, path]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    os.unlink(path)
    return out, data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('offs', nargs='+')
    ap.add_argument('--back', default='0x400')
    ap.add_argument('--fwd', default='0x80')
    args = ap.parse_args()

    cs = R.all_caches(DSC)
    imgs = all_images(DSC)
    hit = [x for x in imgs if x[1] == args.image] or \
          [x for x in imgs if args.image in x[1] and 'Internal' not in x[1]]
    if not hit:
        raise SystemExit('no image %r' % args.image)
    base, name = hit[0]
    segs, _fs = macho(cs, base)
    text = segs.get('__TEXT')
    print('image %s  base 0x%x  text 0x%x..0x%x' % (name, base, text[0], text[0] + text[1]))

    for off_s in args.offs:
        off = int(off_s, 0)
        va = base + off
        lo = va - int(args.back, 0)
        hi = va + int(args.fwd, 0)
        out, data = disasm(lo, hi - lo, cs)
        insns = []
        for line in out.splitlines():
            m = re.match(r'\s*([0-9a-f]+):\s+([0-9a-f ]+?)\s{2,}(\S.*)$', line)
            if m:
                insns.append((int(m.group(1), 16), m.group(3).strip()))
        print('\n=== %s+0x%x (0x%x) : %d insns in window ===' % (name, off, va, len(insns)))
        # locate enclosing prologue: last `stp x29, x30` preceded by nothing that branches in
        owner = None
        for i, (a, t) in enumerate(insns):
            if t.startswith('stp\tx29, x30') or t.startswith('stp x29, x30'):
                owner = (a, i)
        if owner:
            print('prologue candidate 0x%x  (image+0x%x), target is insn +%d' % (
                owner[0], owner[0] - base, (va - owner[0]) // 4))
        # string refs in the window
        reg = {}
        for a, t in insns:
            m = re.match(r'adrp\s+(x\d+), (0x[0-9a-f]+)', t)
            if m:
                reg[m.group(1)] = int(m.group(2), 16)
                continue
            m = re.match(r'add\s+(x\d+), (x\d+), #(0x[0-9a-f]+|\d+)', t)
            if m and m.group(2) in reg:
                v = reg[m.group(2)] + int(m.group(3), 0)
                s = cstr_at(cs, v, 160)
                if s:
                    print('  str @0x%x (near 0x%x): %r' % (a, v, s[:110]))
                continue
            m = re.match(r'ldr\s+(x\d+), \[(x\d+)(?:, #(0x[0-9a-f]+|\d+))?\]', t)
            if m and m.group(2) in reg:
                v = reg[m.group(2)] + int(m.group(3) or "0", 0)
                s = cstr_at(cs, v, 160)
                if s:
                    print('  ref @0x%x -> %r' % (a, s[:110]))
                continue
            m = re.match(r'bl\s+0x([0-9a-f]+)', t)
            if m:
                tgt = int(m.group(1), 16)
                hit2 = [(b, n2) for b, n2 in imgs if b <= tgt < b + 0x4000000]
                if hit2:
                    b, n2 = max(hit2, key=lambda x: x[0])
                    print('  call @0x%x -> %s+0x%x' % (a, os.path.basename(n2), tgt - b))


if __name__ == '__main__':
    main()
