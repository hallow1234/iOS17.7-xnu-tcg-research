#!/usr/bin/env python3
"""Disassemble a window of the split dyld shared cache around an image offset.

Two things make this more than a seek+disassemble:

  * the shared cache is split, so the address has to be located through the per-subcache
    mapping table first (see _dsc_read.py);
  * `bl` targets inside the cache are absolute *unslid* addresses, so a plain disassembly
    shows a number that means nothing on its own. Here every `bl`/`b` target is resolved to
    the owning image plus offset, which is the only form the crash logs speak in.

Usage: _dsc_disasm.py --dir DIR --base 0x19f3c1000 --off 0x1e200 --len 0x120
"""
import argparse
import glob
import os
import struct
import subprocess
import sys

MAGIC = b'dyld_v1'
MAP_FMT = '<QQQii'
MAP_SIZE = struct.calcsize(MAP_FMT)


def header_maps(path):
    with open(path, 'rb') as f:
        head = f.read(0x400)
    if not head.startswith(MAGIC):
        return None
    mapping_offset, mapping_count = struct.unpack_from('<II', head, 0x10)
    with open(path, 'rb') as f:
        f.seek(mapping_offset)
        raw = f.read(MAP_SIZE * mapping_count)
    return [struct.unpack_from(MAP_FMT, raw, i * MAP_SIZE) for i in range(mapping_count)]


def caches(directory):
    out = []
    for path in sorted(glob.glob(os.path.join(directory, 'dyld_shared_cache_arm64*'))):
        if os.path.basename(path).endswith(('.symbols', '.dyldlinkedit')):
            continue
        maps = header_maps(path)
        if maps:
            out.append((path, maps))
    return out


def locate(cs, vmaddr):
    for path, maps in cs:
        for vm, size, fileoff, _maxprot, _initprot in maps:
            if vm <= vmaddr < vm + size:
                return path, vmaddr - vm + fileoff
    return None, None


def image_base_of(cs, vmaddr):
    """Walk backwards from an address until a mach-o header sits at it."""
    path, off = locate(cs, vmaddr)
    if path is None:
        return None
    with open(path, 'rb') as f:
        probe = vmaddr & ~0xfff
        while True:
            p, o = locate(cs, probe)
            if p is None:
                return None
            f.seek(o)
            magic = f.read(4)
            if magic == b'\xcf\xfa\xed\xfe':
                return probe
            probe -= 0x1000
            if vmaddr - probe > 0x4000000:
                return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--base', required=True, help='image base (unslid), hex')
    ap.add_argument('--off', required=True, help='offset from image base, hex')
    ap.add_argument('--len', type=lambda v: int(v, 0), default=0x100)
    args = ap.parse_args()

    cs = caches(args.dir)
    base = int(args.base, 16)
    off = int(args.off, 16)
    vmaddr = base + off

    path, foff = locate(cs, vmaddr)
    if path is None:
        print('address not mapped')
        return 1
    with open(path, 'rb') as f:
        f.seek(foff)
        data = f.read(args.len)

    print('image base 0x%x  +0x%x -> %s @0x%x' % (base, off, os.path.basename(path), foff))
    print()
    # llvm-mc's disassembler eats hex text, one instruction's worth of bytes per line, not a
    # binary blob; feeding it raw bytes yields an empty listing.
    with open('/tmp/_win.s', 'w') as f:
        for i in range(0, len(data), 4):
            f.write(' '.join('0x%02x' % b for b in data[i:i + 4]) + '\n')
    r = subprocess.run(['llvm-mc', '--disassemble', '-triple=arm64', '/tmp/_win.s'],
                       capture_output=True)
    text = (r.stdout or r.stderr).decode('utf-8', 'replace')

    # Annotate branch targets with the image that owns them.
    out = []
    for line in text.splitlines():
        stripped = line.strip()
        note = ''
        if stripped.startswith(('bl\t', 'b\t', 'b.eq', 'b.ne', 'cbz', 'cbnz', 'tbz', 'tbnz')):
            try:
                target = int(stripped.rsplit('#', 1)[1].split()[0], 0)
            except (ValueError, IndexError):
                target = None
            if target and target > 0x1_0000_0000:
                ib = image_base_of(cs, target)
                if ib is not None:
                    note = '   ; +0x%x from image 0x%x' % (target - ib, ib)
        out.append(line + note)
    print('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main())
