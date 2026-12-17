#!/usr/bin/env python3
"""Locate an unslid VM address inside a split dyld shared cache and dump its bytes.

The guest reports crash frames as `<image>+0x<offset>`, where the offset is relative to the
image's __TEXT vmaddr. The on-disk shared cache is split into a main head plus numbered
subcaches, each with its own mapping table, so the first job is to find which subcache owns
the address and what file offset it sits at. Then the bytes are just a seek + read.

Usage:
  _dsc_read.py --dir $DSC_ROOT/System/Library/Caches/com.apple.dyld --addr 0x19f3c1000 --len 256
  _dsc_read.py --dir ... --addr 0x19f3c1000+0x1e2ec --disasm 48
"""
import argparse
import glob
import os
import struct
import subprocess
import sys

MAGIC = b'dyld_v1'

# dyld_cache_mapping_info: address u64, size u64, fileOffset u64, maxProt i32, initProt i32
MAP_FMT = '<QQQii'
MAP_SIZE = struct.calcsize(MAP_FMT)


def header_maps(path):
    """Return [(vmaddr, size, fileoff, initprot)] for one cache file, or None."""
    with open(path, 'rb') as f:
        head = f.read(0x400)
    if len(head) < 0x20 or not head.startswith(MAGIC):
        return None
    mapping_offset, mapping_count = struct.unpack_from('<II', head, 0x10)
    maps = []
    with open(path, 'rb') as f:
        f.seek(mapping_offset)
        raw = f.read(MAP_SIZE * mapping_count)
    for i in range(mapping_count):
        vmaddr, size, fileoff, maxprot, initprot = struct.unpack_from(MAP_FMT, raw, i * MAP_SIZE)
        maps.append((vmaddr, size, fileoff, initprot))
    return maps


def all_caches(directory):
    out = []
    for path in sorted(glob.glob(os.path.join(directory, 'dyld_shared_cache_arm64*'))):
        base = os.path.basename(path)
        if base.endswith(('.symbols', '.dyldlinkedit')):
            continue
        maps = header_maps(path)
        if maps:
            out.append((path, maps))
    return out


def locate(caches, vmaddr):
    for path, maps in caches:
        for vm, size, fileoff, prot in maps:
            if vm <= vmaddr < vm + size:
                return path, vmaddr - vm + fileoff
    return None, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--addr', required=True, help='unslid VM address, hex; may be "base+off"')
    ap.add_argument('--len', type=int, default=256)
    ap.add_argument('--disasm', type=int, default=0, help='also disassemble this many bytes')
    ap.add_argument('--base', default=None, help='when --addr is an image offset, the image base')
    args = ap.parse_args()

    if args.base:
        vmaddr = int(args.base, 16) + int(args.addr, 16)
    elif '+' in args.addr:
        a, b = args.addr.split('+')
        vmaddr = int(a, 16) + int(b, 16)
    else:
        vmaddr = int(args.addr, 16)

    caches = all_caches(args.dir)
    print('%d cache file(s) with a mapping table' % len(caches))
    path, off = locate(caches, vmaddr)
    if path is None:
        print('0x%x is not in any mapping' % vmaddr)
        return 1
    print('0x%x -> %s @ 0x%x' % (vmaddr, os.path.basename(path), off))

    with open(path, 'rb') as f:
        f.seek(off)
        data = f.read(args.len)

    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        print('%08x  %-47s  %s' % (off + i, chunk.hex(' '), ''.join(
            chr(c) if 32 <= c < 127 else '.' for c in chunk)))

    if args.disasm:
        with open('/tmp/_dsc_snip.bin', 'wb') as f:
            f.write(data[:args.disasm])
        print('--- disassembly ---')
        r = subprocess.run(['llvm-mc', '--disassemble', '-triple=arm64', '/tmp/_dsc_snip.bin'],
                           capture_output=True, text=True)
        print(r.stdout or r.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
