#!/usr/bin/env python3
"""Name dsc frames: enclosing function (LC_FUNCTION_STARTS) + the __cstring/__objc string
literals that function references (adrp/add or adrp/ldr pairs) + call targets.

Usage:
  _name_frames.py "/System/Library/Frameworks/CoreServices.framework/CoreServices" 0x13228 0x12eb8
"""
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _dsc_read as R

DSC = '$DSC_ROOT/System/Library/Caches/com.apple.dyld'
LC_SEGMENT_64 = 0x19
LC_FUNCTION_STARTS = 0x26


def read_vm(cs, va, n):
    out = b''
    while len(out) < n:
        path, off = R.locate(cs, va + len(out))
        if not path:
            break
        with open(path, 'rb') as f:
            f.seek(off)
            chunk = f.read(min(n - len(out), 1 << 20))
        if not chunk:
            break
        out += chunk
    return out


def all_images(directory):
    p = os.path.join(directory, 'dyld_shared_cache_arm64')
    if not os.path.exists(p):
        p = os.path.join(directory, 'dyld_shared_cache_arm64e')
    blob = open(p, 'rb').read()
    off, cnt = struct.unpack_from('<II', blob, 0x1c0)
    if not off or not cnt:
        off, cnt = struct.unpack_from('<II', blob, 0x18)
    out = []
    for i in range(cnt):
        va, _m, _in, poff, _p = struct.unpack_from('<QQQII', blob, off + i * 32)
        if not poff or poff >= len(blob):
            continue
        e = blob.find(b'\0', poff)
        out.append((va, blob[poff:e].decode('utf-8', 'replace')))
    return out


def macho(cs, base):
    hdr = read_vm(cs, base, 0x20)
    magic, _cpu, _sub, _ft, ncmds, sizeofcmds = struct.unpack_from('<IiiIII', hdr, 0)
    assert magic == 0xFEEDFACF, hex(magic)
    raw = read_vm(cs, base + 0x20, sizeofcmds)
    segs, fs, pos = {}, None, 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', raw, pos)
        if cmd == LC_SEGMENT_64:
            name = raw[pos + 8:pos + 0x18].split(b'\0')[0].decode()
            vmaddr, vmsize, fileoff = struct.unpack_from('<QQQ', raw, pos + 0x18)
            segs[name] = (vmaddr, vmsize, fileoff)
        elif cmd == LC_FUNCTION_STARTS:
            fs = struct.unpack_from('<II', raw, pos + 8)
        pos += cmdsize
    return segs, fs


def funcs_of(cs, base):
    segs, fs = macho(cs, base)
    text = segs['__TEXT']
    le = segs.get('__LINKEDIT')
    dataoff, datasize = fs
    blob_va = le[0] + (dataoff - le[2]) if le else text[0] + dataoff
    data = read_vm(cs, blob_va, datasize)
    out, cur, i = [], text[0], 0
    while i < len(data):
        v = shift = 0
        while True:
            b = data[i]
            i += 1
            if b == 0 and shift == 0:
                return out
            v |= (b & 0x7f) << shift
            shift += 7
            if not b & 0x80:
                break
        if v == 0 and shift == 0:
            return out
        cur += v
        out.append(cur)
    return out


def cstr_at(cs, va, limit=200):
    b = read_vm(cs, va, limit)
    e = b.find(b'\0')
    if e < 0:
        return None
    s = b[:e]
    if not s:
        return None
    try:
        t = s.decode('utf-8')
    except UnicodeDecodeError:
        return None
    if all(32 <= ord(c) < 127 for c in t):
        return t
    return None


def refs_in(cs, start, end, segs):
    """adrp/add or adrp/ldr pairs inside [start,end) -> candidate string vmaddrs."""
    n = min(end - start, 0x2000)
    code = read_vm(cs, start, n)
    page, lo = None, None
    cand = []
    for i in range(0, len(code) - 7, 4):
        w = struct.unpack_from('<I', code, i)[0]
        if (w & 0x9F00001F) == 0x90000000:  # adrp
            immhi = (w >> 5) & 0x7FFFF
            immlo = (w >> 29) & 3
            d = (immhi << 2) | immlo
            if d & (1 << 20):
                d -= 1 << 21
            rd = w & 0x1F
            page, lo = (start + i) & ~0xFFF, d << 12
            page = page + lo
            lo = rd
            continue
        if page is not None and lo is not None and (w & 0xFF800000) == 0x91000000:
            # add xd, xn, #imm12 (64-bit)
            rn = (w >> 5) & 0x1F
            imm = (w >> 10) & 0xFFF
            if rn == lo:
                cand.append(page + imm)
        page = None if (w & 0x1F000000) != 0x10000000 else page
    return cand


def main():
    img = sys.argv[1]
    offs = [int(a, 0) for a in sys.argv[2:]]
    cs = R.all_caches(DSC)
    imgs = all_images(DSC)
    hit = [x for x in imgs if x[1] == img]
    if not hit:
        hit = [x for x in imgs if img in x[1] and 'Internal' not in x[1]]
    if not hit:
        raise SystemExit('no image for %r' % img)
    base, name = hit[0]
    print('image %s base 0x%x' % (name, base))
    segs, fs = macho(cs, base)
    funcs = funcs_of(cs, base) if fs else []
    print('  %d function starts' % len(funcs))
    for off in offs:
        va = base + off
        start = end = None
        for i, f in enumerate(funcs):
            if f <= va:
                start = f
                end = funcs[i + 1] if i + 1 < len(funcs) else None
            else:
                break
        if start is None:
            print('  +0x%-8x ?' % off)
            continue
        print('  +0x%-8x -> func +0x%-8x (insn %d, size 0x%x)' % (
            off, start - base, (va - start) // 4, (end - start) if end else 0))
        if end:
            seen = set()
            for c in refs_in(cs, start, min(end, start + 0x2000), segs):
                s = cstr_at(cs, c)
                if s and s not in seen:
                    seen.add(s)
                    print('        str 0x%x %r' % (c, s[:110]))


if __name__ == '__main__':
    main()
