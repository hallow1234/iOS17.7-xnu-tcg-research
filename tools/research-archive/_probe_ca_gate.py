#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B-plan round 2: where does CA stop between render-server start and IOMFB sel=3?

Zero-change relative to the current shared-window + host run, except:
  * ONLY addition: '-gdb unix:...,server=on,wait=off'
  * QEMU-internal Z0 software breakpoints; registers read with 'g'; no guest writes

This round separates two mutually exclusive failures:
  1. no client frame transaction at all  -> CA::Context::commit_transaction never hit
  2. transaction reaches server but gate exits -> render_for_time / can_update /
     is_ready / update_framebuffer hit pattern and return values

Every function body is hash-verified from the DSC before launch. Runtime VA =
unslid VA + dyld slide, discovered from the live allproc list with the proven
read_slide_for() helper. Return-value breakpoints are installed at the caller LR
captured on entry, then removed at first return hit.

Usage (inside WSL):
  python3 -u $PROJECT/tools/_probe_ca_gate.py \
      --esp $BUILD_ROOT/qemu/run/esp-m19obs2 --wait 1200 --period 10
"""
import argparse
import hashlib
import json
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, '$PROBE_TOOLS')
import probe_live2 as P
import read_ui_threads as U
import probe_metal_diag as D
import probe_shared_window as S
import probe_allproc_pmap_scan as A
sys.path.insert(0, '$PROJECT/dsc-tools')
from read_cstr import read as dsc_read
sys.path.insert(0, '$PROJECT/tools')
from find_kernel_str_xref import segments as kernel_segments

# Kernel text is at its linked VA in this QEMU build (confirmed by NLDM:vt
# serial addresses matching llvm-nm), unlike userland which needs dyld slide.
_KERNEL_BYTES = Path('$BUILD_ROOT/qemu/kernel/kernel.macho').read_bytes()
_KERNEL_SEGS = kernel_segments(_KERNEL_BYTES)

def kern_read(va, n):
    for name, v, vs, fo, fs in _KERNEL_SEGS:
        if v <= va < v + fs:
            return _KERNEL_BYTES[fo + (va - v):fo + (va - v) + n]
    return b''

def kern_hash(va, end):
    return hashlib.sha256(kern_read(va, end - va)).hexdigest()

def native_opaque174_va():
    """Runtime VA of our OKCAP(174) body, read from the built kernel's vtable."""
    out = subprocess.run(['llvm-nm', '-n', '$BUILD_ROOT/qemu/kernel/kernel.macho'],
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2] == '__ZTV19NativeLegacyDisplay':
            vt = int(parts[0], 16)
            return struct.unpack('<Q', kern_read(vt + 0x580, 8))[0]
    raise RuntimeError('NativeLegacyDisplay vtable not found in kernel')

HOST_SCRIPT = '$PROJECT/tools/qemu-metal-host-linux.py'

# name: (unslid start, unslid end, sha256 of raw DSC bytes)
FUNCTIONS = {
    # previously verified chain -- carried over for same-run cross-check
    'wrapper':        (0x1b63d3b1c, 0x1b63d3b38,
                       '69f64e7e025c34857a7e8abcc31bd6a2e7d090f4704bf26108eb18bb9005cd98'),
    'kern_sel3':      (0x1b63d68b4, 0x1b63d6a08,
                       'b52e4da10571ed577e5602f10ad741ad4260cc9c0247eb91ef017a5fd39e097d'),
    'server_start':   (0x189646f3c, 0x189647040,
                       'da805cd998b3f0792dea466a79ad2d9f959b6ebbcf5c7a94cb267f4f6e9694a6'),
    'server_thread':  (0x189444818, 0x189446390,
                       '8181ef5ca933a803beaab4258695c94b0267dd0a632fb62d028e2539a31fb299'),
    'iomfb_thread':   (0x1896b6a00, 0x1896b6c5c,
                       'ba95e71c0ef17eb301d08fcf4f912001cdd5457145e48349e9e5f000a3786dda'),
    # client-side commit path
    'client_commit':  (0x1894f890c, 0x1894fcc9c,
                       '13a1adb3f7a191663731260cdd3ece3e1c873fa8175e95cf17e7fce8900b5b2a'),
    'client_layer_commit': (0x18946e184, 0x18946e368,
                       '102844d5a8917bf656b1ab34661e156815208f61b62c843aaaa250126fe2e730'),
    'client_handlers': (0x189474ccc, 0x189474de0,
                       '93891c229e2263493b96b7a0af3f7ee81e52c64d2d5897cbed27b62c60c215cd'),
    # server-side render decision path
    'server_render':  (0x18951dde0, 0x189521cfc,
                       '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'iomfb_can_update': (0x189509d88, 0x189509e40,
                       '083e024d55d67a0950c0a0f3665f3a553fbed0115c413a6391ce2da10ff41bd7'),
    'iomfb_can_update_impl': (0x189509fcc, 0x18950a8bc,
                       '125e88ce82247fae9d15113e2c90e34c74ecde4ef2618802371dc66a32ad3138'),
    'iomfb_is_ready': (0x189510848, 0x1895108d0,
                       '6b946552ee020aca1c74dd310acb89403f62a6a6c85e9836f5c941a807ebb518'),
    'iomfb_update_fb': (0x1896e5b3c, 0x1896e5b80,
                       '82a79a70ee23fed4250432fbffbb042b3bf173cc7cc561d904e7073711f8589d'),
    'iomfb_update_fb_locked': (0x189596aec, 0x189598be8,
                       'eeae0b7e58ac0d9225ad0e5658ace97f930b3d29632639637634dd80f5db1067'),
    'iomfb_finish_update': (0x189502028, 0x189504b98,
                       '4aa5a66b5d843d9ea35f0894ff5a53504492483a2b8bdf26c0ff973d83708313'),
    'iomfb_swap_set_layer': (0x1895050c0, 0x1895059c8,
                       'e18e25dda700f7cd9010adc4e632544bb46aab61f4f9bf588ed674b0145cd124'),
    'iomfb_fb_swap':  (0x1895059d4, 0x189505a6c,
                       '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}

# site, parent, delta, note, max_hits, capture_return
SITES = [
    ('wrapper_entry',       'wrapper',  0x00, 'IOMFB public wrapper (sel=3)', 3, False),
    ('kern_entry',          'kern_sel3', 0x00, 'kern_GetLayerDefaultSurface', 3, False),
    ('kern_sel3_call1',     'kern_sel3', 0x90, 'mov w1,#3 @ 0x1b63d6944', 3, False),
    ('kern_sel3_call2',     'kern_sel3', 0x128, 'mov w2,#3 @ 0x1b63d69dc', 3, False),
    ('server_start',        'server_start', 0x00, 'CA::Render::Server::start', 3, False),
    ('server_thread',       'server_thread', 0x00, 'CA::Render::Server::server_thread', 3, False),
    ('iomfb_thread',        'iomfb_thread', 0x00, 'IOMFBServer::thread_body', 3, False),
    ('client_commit',       'client_commit', 0x00, 'CA::Context::commit_transaction', 8, True),
    ('client_layer_commit', 'client_layer_commit', 0x00, 'CA::Layer::commit_if_needed', 4, True),
    ('client_handlers',     'client_handlers', 0x00, 'CA::Transaction::run_commit_handlers', 4, False),
    ('server_render',       'server_render', 0x00, 'CA::WindowServer::Server::render_for_time', 8, True),
    ('iomfb_can_update',    'iomfb_can_update', 0x00, 'IOMFBDisplay::can_update(uint,double,double)', 8, True),
    ('iomfb_can_update_impl','iomfb_can_update_impl', 0x00, 'IOMFBDisplay::can_update_', 8, True),
    ('iomfb_is_ready',      'iomfb_is_ready', 0x00, 'IOMFBDisplay::is_ready', 8, True),
    ('iomfb_update_fb',     'iomfb_update_fb', 0x00, 'IOMFBDisplay::update_framebuffer', 8, False),
    ('iomfb_update_fb_locked','iomfb_update_fb_locked', 0x00, 'IOMFBDisplay::update_framebuffer_locked', 4, False),
    ('iomfb_finish_update', 'iomfb_finish_update', 0x00, 'IOMFBDisplay::finish_update', 4, False),
    ('iomfb_swap_set_layer','iomfb_swap_set_layer', 0x00, 'IOMFBDisplay::swap_set_layer', 4, False),
    ('iomfb_fb_swap',       'iomfb_fb_swap', 0x00, 'IOMFBDisplay::fb_swap_set_layer', 4, False),
]

# Minimal profile: which exact exit branch does render_for_time take?
RENDER_EXIT_FUNCTIONS = {
    'server_thread':   (0x189444818, 0x189446390,
                        '8181ef5ca933a803beaab4258695c94b0267dd0a632fb62d028e2539a31fb299'),
    'render_entry':    (0x18951dde0, 0x189521cfc,
                        '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'exit_early':      (0x189521694, 0x189521698,
                        '110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91'),
    'exit_late':       (0x189521dac, 0x189521db0,
                        '110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91'),
    'br_628':          (0x189521628, 0x18952162c,
                        '067b29580bc90312f638bcce1c349678fed625b27da4f2f3d5010404f2283039'),
    'br_8a0':          (0x1895218a0, 0x1895218a4,
                        '1a022f435491b2179053b4fb0da1c159cfa04db71c2b54afd2f355e637020374'),
    'br_968':          (0x189521968, 0x18952196c,
                        'cb4b6734f5630a9d704024a3d9bb0fff715b4bdc529218a42730f6beb5b7a792'),
    'br_9ac':          (0x1895219ac, 0x1895219b0,
                        '9a6f7b3b1f7b129152f6a2b105e3d502035444bfd8bd5578e69c04747241d7ab'),
}
RENDER_EXIT_SITES = [
    ('server_thread',  'server_thread', 0x00, 'CA::Render::Server::server_thread', 3, False),
    ('render_entry',   'render_entry',  0x00, 'CA::WindowServer::Server::render_for_time', 4, False),
    ('exit_early',     'exit_early',    0x00, 'render_for_time first ret', 4, False),
    ('exit_late',      'exit_late',     0x00, 'render_for_time second ret', 4, False),
    ('br_628',         'br_628',        0x00, 'early branch 0x189521628', 4, False),
    ('br_8a0',         'br_8a0',        0x00, 'early branch 0x1895218a0', 4, False),
    ('br_968',         'br_968',        0x00, 'early branch 0x189521968', 4, False),
    ('br_9ac',         'br_9ac',        0x00, 'early branch 0x1895219ac', 4, False),
]

# Tiny profile: which of the two early-exit conditions is true?
RENDER_COND_FUNCTIONS = {
    'render_entry': (0x18951dde0, 0x189521cfc,
                     '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'cond_w9':     (0x18951de98, 0x18951de9c,
                    'e016c117fa17f8855955ce0fe4f6677f01d32bfd7fd5d0fabee27a6705053727'),
    'cond_w8':     (0x18951de9c, 0x18951dea0,
                    'bf68aeeed157bf826e535a847a36ec741cda52da41331c99756484588f7675d6'),
    'br_628':      (0x189521628, 0x18952162c,
                    '067b29580bc90312f638bcce1c349678fed625b27da4f2f3d5010404f2283039'),
    'exit_early':  (0x189521694, 0x189521698,
                    '110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91'),
}
RENDER_COND_SITES = [
    ('render_entry', 'render_entry', 0x00, 'render_for_time entry call counter', 100, False),
    ('cond_w9',    'cond_w9',    0x00, 'after ldrb w9,[this+0x1e0]; before cbnz', 100, False),
    ('cond_w8',    'cond_w8',    0x00, 'after first cbnz; before tbnz w8,#0', 100, False),
    ('br_628',     'br_628',     0x00, 'early-exit branch target', 100, False),
    ('exit_early', 'exit_early', 0x00, 'render_for_time first ret (x0=0)', 100, False),
]

# Single-point PC trace: stop at cond_w8, then single-step N instructions and
# record the PC after each step.  This decides whether w8=0 falls through to
# 0x18951dea0 (normal path) or the stop at 0x189521628 came from another CPU.
TRACE_FUNCTIONS = {
    'cond_w8':    (0x18951de9c, 0x18951dea0,
                   'bf68aeeed157bf826e535a847a36ec741cda52da41331c99756484588f7675d6'),
}
TRACE_SITES = [
    ('cond_w8', 'cond_w8', 0x00, 'tbnz w8,#0; trace PC after it', 6, False),
]

# Decisive branch: at 0x18951e34c (cbz w0, 0x18951f340) right after
# render_for_time calls IOMFBDisplay::can_update.  Read w0 and single-step to
# see whether the first PC is 0x18951f340 (jump to the no-update branch) or
# 0x18951e350 (fall through into the update path).  Single breakpoint only,
# avoiding the multi-point attribution trap (checklist #86-#88).
RENDER_BRANCH_FUNCTIONS = {
    'cbz_site': (0x18951e34c, 0x18951e350,
                 'fda488a09612f94560fe87c42230f90dba9bf34c05ef151ece15d2f7a47a3770'),
}
RENDER_BRANCH_SITES = [
    ('cbz_site', 'cbz_site', 0x00, 'cbz w0 after can_update; trace first PC', 40, False),
]
# unslid landmarks for classifying the single-step destination
BRANCH_JUMP_TARGET = 0x18951f340   # w0 == 0 -> no-update branch
BRANCH_FALLTHROUGH = 0x18951e350   # w0 != 0 -> continue update path

# Single-point trace on the cbz right after CA::Render::Update ctor:
# 0x18951e3d4 cbz x8, 0x18951f3d4.  x8 is the freshly built Update object
# (loaded from [server+0x3d0]).  If x8==0 it jumps to 0x18951f3d4 which zeroes
# the surface (x25=0), sets state=2 and branches to the epilogue -> no submit.
# Decides whether Update construction / context gathering is skipped.
UPDATE_PROBE_FUNCTIONS = {
    'upd_cbz': (0x18951e3d4, 0x18951e3d8,
                'a9d8bc5fc5274675e0da8d2dd71e362bb44f70dd133fb3a1dfb822450ab00a41'),
}
UPDATE_PROBE_SITES = [
    ('upd_cbz', 'upd_cbz', 0x00, 'cbz x8 after Update ctor; trace first PC', 60, False),
]
UPDATE_JUMP_TARGET = 0x18951f3d4    # x8 == 0 -> skip submit (x25=0, state=2)
UPDATE_FALLTHROUGH = 0x18951e3d8    # x8 != 0 -> continue submit path

# Thread-boundary handoff: render_for_time builds CA::Render::Update, and
# IOMFBServer::begin_skylight_update(Update*) / finish_skylight_update() are
# the handoff into the IOMFB thread.  If render side is healthy but
# clone_update=0, measure whether the Update is ever handed off here.
SKYLIGHT_FUNCTIONS = {
    'begin_sky':     (0x1896b553c, 0x1896b5540,
                      '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'finish_sky':    (0x1896b5598, 0x1896b559c,
                      '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'set_next_upd':  (0x189509e40, 0x189509e44,
                      '63b368cdb6ab9ee53a7cd531602553504c8573b654a5d4e620add844a006e9f4'),
    'io_thread':     (0x1896b6a00, 0x1896b6a04,
                      'fc351436afd6681d24b0a352be94eb5224339d7742842ddf33793e6771462886'),
}
SKYLIGHT_SITES = [
    ('begin_sky',    'begin_sky',    0x00, 'IOMFBServer::begin_skylight_update(Update*)', 60, False),
    ('finish_sky',   'finish_sky',   0x00, 'IOMFBServer::finish_skylight_update', 60, False),
    ('set_next_upd', 'set_next_upd', 0x00, 'IOMFBServer::set_next_update', 60, False),
    ('io_thread',    'io_thread',    0x00, 'IOMFBServer::thread_body (control)', 20, False),
]

# Handoff dissector: render_for_time builds CA::Render::Update at [server+0x3d0]
# and then makes a series of indirect calls.  The ones that pass &update as x1
# are the actual handoff candidates; vtable offsets are from static disasm of
# 0x18951ef00..0x18951f250.  All blr x8 sites share the same 4-byte hash, so
# the hash is only a DSC-read consistency check, not a site discriminator.
# x8 at each hit is the runtime virtual target; subtract slide to identify it.
HANDOFF_FUNCTIONS = {
    'pred_entry': (0x18952288c, 0x189522890,
                      '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'render_entry': (0x18951dde0, 0x18951dde4,
                     'c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b'),
    'submit_loop':  (0x18951ef38, 0x18951ef3c,
                     '3182ab6236e0672b539f3a19d422b86e553b6eb2973e2620a4af54018c010c76'),
    'x23_v138':     (0x18951ef70, 0x18951ef74,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x23_v178':     (0x18951ef98, 0x18951ef9c,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x23_v748':     (0x18951f090, 0x18951f094,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x27_v188':     (0x18951f0b4, 0x18951f0b8,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x23_v800':     (0x18951f10c, 0x18951f110,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x27_v1a8':     (0x18951f124, 0x18951f128,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x23_v238':     (0x18951f1bc, 0x18951f1c0,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'x23_v130':     (0x18951f214, 0x18951f218,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'begin_sky':    (0x1896b553c, 0x1896b5540,
                     '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'set_next_upd': (0x189509e40, 0x189509e44,
                     '63b368cdb6ab9ee53a7cd531602553504c8573b654a5d4e620add844a006e9f4'),
    'io_thread':    (0x1896b6a00, 0x1896b6a04,
                     'fc351436afd6681d24b0a352be94eb5224339d7742842ddf33793e6771462886'),
}
# Single-point full trace of the vt+0x138 predicate 0x18952288c.
# The A/B run showed [display+0x24b] == 0xff, so the early return at
# 0x189522894 is NOT taken.  Read the four real inputs and single-step
# 24 instructions to the `eor w0,w8,#1` at 0x1895228e0.
SEL3_FUNCTIONS = {
    'pred_entry':    (0x18952288c, 0x189522890,
                      '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'vt1a8':         (0x18951f124, 0x18951f128,
                      '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'h1a8_entry':    (0x1894c5eb0, 0x1894c5eb4,
                      'e76fca0767fc7a8cc5176b0992e0338af2261280f87057457462540690d7a16e'),
    'core_bl':       (0x1894c61ac, 0x1894c61b0,
                      '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'core_ret':      (0x1894c61b4, 0x1894c61b8,
                      '9c5f3716288e1fcd6ebaa0914043ff28d72a806da515e6b4bf45ed0276f29218'),
    'tail_d8':       (0x18955ef3c, 0x18955ef40,
                      '22bb6685672c3a97743860d5a94ec1b5b08e6a636b0047c202f4d27bf4edd2ac'),
    'sel3_wrapper':  (0x1b63d3b1c, 0x1b63d3b20,
                      '42f8e94a26800f146f6b283a4c38bf6ddbd0b8f1d4c31ddd39cc50384c463016'),
    'kern_call1':    (0x1b63d6944, 0x1b63d6948,
                      '256e5fb61b8495d59cd7eda7bfdc6a92150ea972b6aa1b5ff321c5b3a67045d8'),
    'kern_call2':    (0x1b63d69dc, 0x1b63d69e0,
                      '013310c1169c97cb42fcbcc86ae1d1bd541cf1a118bc2e79870231396269d6b1'),
    'update_fb':     (0x1896e5b3c, 0x1896e5b40,
                      'e76fca0767fc7a8cc5176b0992e0338af2261280f87057457462540690d7a16e'),
    'clone_update':  (0x1896da164, 0x1896da168,
                      '4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a'),
    'begin_sky':     (0x1896b553c, 0x1896b5540,
                      '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'render_entry':  (0x18951dde0, 0x18951dde4,
                      'c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b'),
}
SEL3_SITES = [
    ('pred_entry',   'pred_entry',   0x00, 'latch A/B write point', 60, False),
    ('vt1a8',        'vt1a8',        0x00, 'render_for_time Update handoff blr', 60, False),
    ('h1a8_entry',   'h1a8_entry',   0x00, '0x1894c5eb0 vt+0x1a8 target', 60, False),
    ('core_bl',      'core_bl',      0x00, '0x1894c61ac blr [vt+0x1c8]', 60, False),
    ('core_ret',     'core_ret',     0x00, '0x1894c61b4 x24=return object', 60, False),
    ('tail_d8',      'tail_d8',      0x00, '0x18955ef3c br [vt+0xd8]', 60, False),
    ('sel3_wrapper', 'sel3_wrapper', 0x00, 'IOMFB public sel=3 wrapper', 60, False),
    ('kern_call1',   'kern_call1',   0x00, 'mov w1,#3 @ sel3 caller1', 60, False),
    ('kern_call2',   'kern_call2',   0x00, 'mov w2,#3 @ sel3 caller2', 60, False),
    ('update_fb',    'update_fb',    0x00, 'IOMFBDisplay::update_framebuffer', 60, False),
    ('clone_update', 'clone_update', 0x00, 'IOMFBDisplay::clone_update', 60, False),
    ('begin_sky',    'begin_sky',    0x00, 'IOMFBServer::begin_skylight_update', 60, False),
    ('render_entry', 'render_entry', 0x00, 'render_for_time entry (control)', 60, False),
]

# After the vt+0x1a8 handoff: the chain at 0x1894c61b4..0x1894c68b4.  core_ret
# hits 4x but update_framebuffer/clone_update/begin_skylight stay 0; these dense
# sites decide which branch/virtual call terminates the submit path.
POSTCORE_FUNCTIONS = {
    'pred_entry': (0x18952288c, 0x189522890,
                   '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'core_ret':   (0x1894c61b4, 0x1894c61b8,
                   '9c5f3716288e1fcd6ebaa0914043ff28d72a806da515e6b4bf45ed0276f29218'),
    'p61b8':      (0x1894c61b8, 0x1894c61bc,
                   'f92139c4ca6a1b94b0b6009e7b2bdd79d3fa595a8439b0d216424ad61aa658b1'),
    'p61bc':      (0x1894c61bc, 0x1894c61c0,
                   'de582019557309119413a8ae06b856c7808a0885ff4b1e74596142ba737e3815'),
    'p61e0':      (0x1894c61e0, 0x1894c61e4,
                   '464bebf5cfc4e91a4d5ae481ef88d29882b19afef2acd932ac272ceb8a774e64'),
    'p6238':      (0x1894c6238, 0x1894c623c,
                   '547dd47595cfa74be3dc376882fed25bc47a0489c32abbf1ad6abab8cecc5294'),
    'p6248':      (0x1894c6248, 0x1894c624c,
                   '09594bedb767a468930c27a91cf7633bdd0daf47bf1a7d0ae638da9cf4d0452d'),
    'p6250':      (0x1894c6250, 0x1894c6254,
                   '2422b39809b1a704c7ca711fe37077852bdabba3ec3341c9e61d8c6942249023'),
    'p6258':      (0x1894c6258, 0x1894c625c,
                   '8637926c7becc1b7a3324a0a0c6a53a04e5c575ac35de5f651b3304ca7d7472d'),
    'p628c':      (0x1894c628c, 0x1894c6290,
                   'e20b008feed0be527ccf897aa749d1c5d86db6dd7b8023cb416459926a42a34e'),
    'p62a0':      (0x1894c62a0, 0x1894c62a4,
                   'e20b008feed0be527ccf897aa749d1c5d86db6dd7b8023cb416459926a42a34e'),
    'p62b4':      (0x1894c62b4, 0x1894c62b8,
                   'c37c29f54e7e5cf56812535d4a122b037e473db9048941f0c69dfa7789c3e707'),
    'p62b8':      (0x1894c62b8, 0x1894c62bc,
                   '14d3c69453c22f513c5ceb99992420b5eae53222e65935f5ba0911af8bcf6f37'),
    'p6308':      (0x1894c6308, 0x1894c630c,
                   'f2c67fca4eb7e73e08703bc6d2bb79a45922ee0c3bafa70f53ea78b755b90049'),
    'p631c':      (0x1894c631c, 0x1894c6320,
                   '15e5b4a15bf7c6e83c442c21683e9c540874c440d7786989e00ad4a30c9ba3a2'),
    'p6400':      (0x1894c6400, 0x1894c6404,
                   'c1c5c041a1687b1a1e4db77a5a4581588943d5824193094b8f79b701ef32fc59'),
    'p6420':      (0x1894c6420, 0x1894c6424,
                   'fcab046a21b8e8ba237adfa2849b409c2604a64ee2cb41b63653fe3a399e2b7c'),
    'p68b4':      (0x1894c68b4, 0x1894c68b8,
                   '9578e722f9ab0a18626e241133188c8f9463e9e1cb7297fec82fd6f65e1a90cf'),
    'update_fb':  (0x1896e5b3c, 0x1896e5b40,
                   'e76fca0767fc7a8cc5176b0992e0338af2261280f87057457462540690d7a16e'),
    'clone_update': (0x1896da164, 0x1896da168,
                   '4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a'),
    'begin_sky':  (0x1896b553c, 0x1896b5540,
                   '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
}
POSTCORE_SITES = [
    ('pred_entry',  'pred_entry',  0x00, 'latch A/B write point', 8, False),
    ('core_ret',    'core_ret',    0x00, '0x1894c61b4 cbz x0', 40, False),
    ('p61b8',       'p61b8',       0x00, 'fallthrough after cbz x0', 40, False),
    ('p61bc',       'p61bc',       0x00, 'cbnz [x24+0x10]', 40, False),
    ('p61e0',       'p61e0',       0x00, 'update flags branch', 40, False),
    ('p6238',       'p6238',       0x00, 'tbz x8,#0x21', 40, False),
    ('p6248',       'p6248',       0x00, 'common continuation', 40, False),
    ('p6250',       'p6250',       0x00, 'bl 0x1894c68b4', 40, False),
    ('p6258',       'p6258',       0x00, 'bl 0x1894c6420', 40, False),
    ('p628c',       'p628c',       0x00, 'blr [x21 vt+0x418]', 40, False),
    ('p62a0',       'p62a0',       0x00, 'blr [x21 vt+0x398]', 40, False),
    ('p62b4',       'p62b4',       0x00, 'cbz w0 after vt+0x398', 40, False),
    ('p62b8',       'p62b8',       0x00, 'fallthrough', 40, False),
    ('p6308',       'p6308',       0x00, 'ldr x8,[x24]', 40, False),
    ('p631c',       'p631c',       0x00, 'after blr [vt+0xc8]', 40, False),
    ('p6400',       'p6400',       0x00, 'alternate branch [x24+0x10]', 40, False),
    ('p6420',       'p6420',       0x00, '0x1894c6420 entry', 40, False),
    ('p68b4',       'p68b4',       0x00, '0x1894c68b4 entry', 40, False),
    ('update_fb',   'update_fb',   0x00, 'IOMFB update_framebuffer', 40, False),
    ('clone_update','clone_update',0x00, 'IOMFB clone_update', 40, False),
    ('begin_sky',   'begin_sky',   0x00, 'IOMFB begin_skylight_update', 40, False),
]

# Kernel-side privilege-check dissector.  sel=3 returns 0xe00002c1
# (kIOReturnNotPrivileged) after opaque174 was fixed; clientHasPrivilege's
# "foreground" branch is the only place in that function producing this code.
# Break at the post-gpu-denied test and at the common return to prove it.
PRIV_FUNCTIONS = {
    # Hashes are derived from the CURRENT built kernel at import time so an
    # unrelated kernel rebuild (e.g. zzzk-gpu-privilege) cannot create a stale
    # hard-coded mismatch.  KERNSEL_FUNCTIONS already uses this pattern.
    'chp_entry': (0xfffffff00bf508cc, 0xfffffff00bf509c8,
                  kern_hash(0xfffffff00bf508cc, 0xfffffff00bf509c8)),
    'chp_gpu_test': (0xfffffff00bf509d0, 0xfffffff00bf509d4,
                     kern_hash(0xfffffff00bf509d0, 0xfffffff00bf509d4)),
    'chp_ret': (0xfffffff00bf50c68, 0xfffffff00bf50c6c,
                kern_hash(0xfffffff00bf50c68, 0xfffffff00bf50c6c)),
}
PRIV_SITES = [
    # (name, parent, delta, note, cap, capture_return, is_kernel).
    # All three are kernel linked VAs: NO dyld slide may be added at arming.
    ('chp_entry',    'chp_entry',    0x00, 'clientHasPrivilege entry; x1=name', 12, False, True),
    ('chp_gpu_test', 'chp_gpu_test', 0x00, 'after task_is_gpu_denied; w0=flag', 40, False, True),
    ('chp_ret',      'chp_ret',      0x00, 'clientHasPrivilege common return', 40, False, True),
]

# Static re-read (2026-11-27 22:0x): the sel=3 dispatcher at 0xfffffff0057792fc
# checks the entitlement "com.apple.private.allow-explicit-graphics-priority"
# via helper 0xfffffff005776e1c.  A false result moves w8=0xe00002c1 at
# 0xfffffff005779394.  This is a DIFFERENT 0x2c1 source from clientHasPrivilege
# / task_is_gpu_denied and is the leading explanation for nogpudeny=1 failing.
ENT_FUNCTIONS = {
    # Userland latch A/B site is mandatory: without it sel=3 is never reached.
    'pred_entry':  (0x18952288c, 0x189522890,
                    '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'k_ent_call':  (0xfffffff005779388, 0xfffffff00577938c,
                    kern_hash(0xfffffff005779388, 0xfffffff00577938c)),
    'k_ent_result':(0xfffffff00577938c, 0xfffffff005779390,
                    kern_hash(0xfffffff00577938c, 0xfffffff005779390)),
    'k_ent_error': (0xfffffff00577939c, 0xfffffff0057793a0,
                    kern_hash(0xfffffff00577939c, 0xfffffff0057793a0)),
}
ENT_SITES = [
    ('pred_entry',   'pred_entry',   0x00, 'latch A/B write point (userland)', 8, False, False),
    ('k_ent_call',   'k_ent_call',   0x00, 'before entitlement helper bl; x0=name', 20, False, True),
    ('k_ent_result', 'k_ent_result', 0x00, 'after entitlement helper; w0=entitlement', 20, False, True),
    ('k_ent_error',  'k_ent_error',  0x00, '0xe00002c1 error store', 20, False, True),
]

# Corrected 2026-11-27 22:2x: sel=3's status comes from the OUTER dispatcher
# 0xfffffff00577925c.  When default_fb_surface() returns 0 it calls 0x5779148,
# which dispatches [display vptr+0x790] = IOMobileFramebufferLegacy::opaque242.
# opaque242 checks the entitlement "com.apple.private.allow-explicit-graphics-
# priority"; a false result produces 0xe00002c1 at its common exit.  The
# earlier ENT_SITES at 0x5779388 belong to a DIFFERENT selector and correctly
# saw zero hits: they are kept only as a retracted static hypothesis.
GFXENT_FUNCTIONS = {
    'pred_entry':   (0x18952288c, 0x189522890,
                     '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'sel3_disp':    (0xfffffff00577925c, 0xfffffff005779260,
                     kern_hash(0xfffffff00577925c, 0xfffffff005779260)),
    'sel3_handler': (0xfffffff005777464, 0xfffffff005777468,
                     kern_hash(0xfffffff005777464, 0xfffffff005777468)),
    'out_helper':   (0xfffffff005779148, 0xfffffff00577914c,
                     kern_hash(0xfffffff005779148, 0xfffffff00577914c)),
    'op242_entry':  (0xfffffff00578b390, 0xfffffff00578b394,
                     kern_hash(0xfffffff00578b390, 0xfffffff00578b394)),
    'op242_field':  (0xfffffff00578b3dc, 0xfffffff00578b3e0,
                     kern_hash(0xfffffff00578b3dc, 0xfffffff00578b3e0)),
    'op242_call':   (0xfffffff00578b3fc, 0xfffffff00578b400,
                     kern_hash(0xfffffff00578b3fc, 0xfffffff00578b400)),
    'op242_result': (0xfffffff00578b400, 0xfffffff00578b404,
                     kern_hash(0xfffffff00578b400, 0xfffffff00578b404)),
    'op242_final':  (0xfffffff00578b440, 0xfffffff00578b444,
                     kern_hash(0xfffffff00578b440, 0xfffffff00578b444)),
    # factory sites merged in so --fix-copy1600 can reach them and expose the
    # real IOSurfaceRoot createSurface ABI (panic occurs later in bind).
    'createA_entry': (0xfffffff004bb78b8, 0xfffffff004bb78bc,
                      kern_hash(0xfffffff004bb78b8, 0xfffffff004bb78bc)),
    'createA_call':  (0xfffffff004bb7908, 0xfffffff004bb790c,
                      kern_hash(0xfffffff004bb7908, 0xfffffff004bb790c)),
    'bind_entry':    (0xfffffff004bb7948, 0xfffffff004bb794c,
                      kern_hash(0xfffffff004bb7948, 0xfffffff004bb794c)),
}
GFXENT_SITES = [
    ('pred_entry',   'pred_entry',   0x00, 'latch A/B write point (userland)', 8, False, False),
    ('sel3_disp',    'sel3_disp',    0x00, 'IOMFB sel=3 outer dispatcher', 20, False, True),
    ('sel3_handler', 'sel3_handler', 0x00, 'default_fb_surface handler', 20, False, True),
    ('out_helper',   'out_helper',   0x00, 'outer dispatcher output helper', 20, False, True),
    ('op242_entry',  'op242_entry',  0x00, 'IOMFB opaque242 entry', 20, False, True),
    ('op242_field',  'op242_field',  0x00, 'after [display+0x1618] load', 20, False, True),
    ('op242_call',   'op242_call',   0x00, 'before entitlement helper bl; x2=name', 20, False, True),
    ('op242_result', 'op242_result', 0x00, 'after entitlement helper; w0=bool', 20, False, True),
    ('op242_final',  'op242_final',  0x00, 'opaque242 final w0', 20, False, True),
    ('createA_entry', 'createA_entry', 0x00, 'IOSurface createSurface path A entry', 20, False, True),
    ('createA_call',  'createA_call',  0x00, 'before blr [vptr+0x80]; x0=factory,x1=surface,x2=container', 20, False, True),
    ('bind_entry',    'bind_entry',    0x00, 'IOSurface bind fn entry', 20, False, True),
]

# IOSurfaceRoot factory capture (appendix 5.19.84).  opaque242's thunk
# 0x577a28e4 -> [0xfffffff005f339d8] -> 0x4baa90c creates a real IOSurface via
# IOSurfaceRoot::createSurface and binds it.  These kernel sites watch whether
# the running system already calls the factory (so a valid container exists to
# reuse) and record the object/args.  All are is_kernel=True (no dyld slide).
IOSURFACE_FUNCTIONS = {
    'pred_entry':    (0x18952288c, 0x189522890,
                      '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'createA_entry': (0xfffffff004bb78b8, 0xfffffff004bb78bc,
                      kern_hash(0xfffffff004bb78b8, 0xfffffff004bb78bc)),
    'createA_ret':   (0xfffffff004bb790c, 0xfffffff004bb7910,
                      kern_hash(0xfffffff004bb790c, 0xfffffff004bb7910)),
    'createB_entry': (0xfffffff004bb7d04, 0xfffffff004bb7d08,
                      kern_hash(0xfffffff004bb7d04, 0xfffffff004bb7d08)),
    'createB_ret':   (0xfffffff004bb7d58, 0xfffffff004bb7d5c,
                      kern_hash(0xfffffff004bb7d58, 0xfffffff004bb7d5c)),
    'target_new':    (0xfffffff004baa948, 0xfffffff004baa94c,
                      kern_hash(0xfffffff004baa948, 0xfffffff004baa94c)),
    'bind_entry':    (0xfffffff004bb7948, 0xfffffff004bb794c,
                      kern_hash(0xfffffff004bb7948, 0xfffffff004bb794c)),
}
IOSURFACE_SITES = [
    ('pred_entry',    'pred_entry',    0x00, 'latch A/B write point', 8, False, False),
    ('createA_entry', 'createA_entry', 0x00, 'createSurface path A entry', 20, False, True),
    ('createA_ret',   'createA_ret',   0x00, 'after createSurface A; x19=obj', 20, False, True),
    ('createB_entry', 'createB_entry', 0x00, 'createSurface path B entry', 20, False, True),
    ('createB_ret',   'createB_ret',   0x00, 'after createSurface B; x19=obj', 20, False, True),
    ('target_new',    'target_new',    0x00, 'thunk target new IOSurface', 20, False, True),
    ('bind_entry',    'bind_entry',    0x00, 'IOSurface bind fn entry', 20, False, True),
]

# IOMFBServer-side dispatch capture.  begin/finish_skylight and clone_update
# have no direct BL or 8-byte pointer xref in the whole DSC, so they must be
# reached through indexed virtual dispatch.  Break on each `blr x8` in
# IOMFBServer::thread_body and read x8 to see what actually gets called.
IOMBFFLOW_FUNCTIONS = {
    'pred_entry':  (0x18952288c, 0x189522890,
                    '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'tb_blr_170':  (0x1896b6b44, 0x1896b6b48,
                    '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'tb_blr_d48':  (0x1896b6d48, 0x1896b6d4c,
                    '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'tb_blr_ee0':  (0x1896b6ee0, 0x1896b6ee4,
                    '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'tb_blr_fd8':  (0x1896b6fd8, 0x1896b6fdc,
                    '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'tb_blr_ff0':  (0x1896b6ff0, 0x1896b6ff4,
                    '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'scan_entry':  (0x1896e94b8, 0x1896e94bc,
                    'b5194b170a76f4b5576cd3c2eaad2ce6e807ff9aaea2ad7cbc2ea76646429178'),
    'scan_zero':   (0x1896e9580, 0x1896e9584,
                    'da32bf010aeee1371da7779cee96d5cfaf59321a326a5ff81c7ea85b5434ea0a'),
    'begin_sky':   (0x1896b553c, 0x1896b5540,
                    '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'update_fb':   (0x1896e5b3c, 0x1896e5b40,
                    'e76fca0767fc7a8cc5176b0992e0338af2261280f87057457462540690d7a16e'),
    'clone_update':(0x1896da164, 0x1896da168,
                    '4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a'),
}
IOMBFFLOW_SITES = [
    ('pred_entry',  'pred_entry',  0x00, 'predicate entry (latch/gate A/B)', 8, False),
    ('tb_blr_170',  'tb_blr_170',  0x00, 'thread blr x8 after [vt+0x170]', 60, False),
    ('tb_blr_d48',  'tb_blr_d48',  0x00, 'thread blr x8 main loop', 60, False),
    ('tb_blr_ee0',  'tb_blr_ee0',  0x00, 'thread blr x8 late', 60, False),
    ('tb_blr_fd8',  'tb_blr_fd8',  0x00, 'thread blr x8 tail 1', 60, False),
    ('tb_blr_ff0',  'tb_blr_ff0',  0x00, 'thread blr x8 tail 2', 60, False),
    ('scan_entry',  'scan_entry',  0x00, 'scan [+0x6300] pending updates', 40, False),
    ('scan_zero',   'scan_zero',   0x00, 'scan all-zero early exit', 40, False),
    ('begin_sky',   'begin_sky',   0x00, 'IOMFB begin_skylight_update', 40, False),
    ('update_fb',   'update_fb',   0x00, 'IOMFB update_framebuffer', 40, False),
    ('clone_update','clone_update',0x00, 'IOMFB clone_update', 40, False),
]

# Kernel-side sel=3 dissector.  Z0 at linked kernel VAs (no dyld slide), reading
# the actual vtable target at the blr and the IOReturn right after it.  The
# 7th tuple field marks a kernel site so arming must NOT add the dyld slide.
KERNSEL_FUNCTIONS = {
    'pred_entry':    (0x18952288c, 0x189522890,
                      '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'sel3_wrapper':  (0x1b63d3b1c, 0x1b63d3b20,
                      '42f8e94a26800f146f6b283a4c38bf6ddbd0b8f1d4c31ddd39cc50384c463016'),
    'k_sel3_entry':  (0xfffffff005777464, 0xfffffff005777468,
                      kern_hash(0xfffffff005777464, 0xfffffff005777468)),
    'k_sel3_call':   (0xfffffff0057774a0, 0xfffffff0057774a4,
                      kern_hash(0xfffffff0057774a0, 0xfffffff0057774a4)),
    'k_sel3_after':  (0xfffffff0057774a4, 0xfffffff0057774a8,
                      kern_hash(0xfffffff0057774a4, 0xfffffff0057774a8)),
    'k_sel3_error':  (0xfffffff005777514, 0xfffffff005777518,
                      kern_hash(0xfffffff005777514, 0xfffffff005777518)),
}
KERNSEL_SITES = [
    ('pred_entry',   'pred_entry',   0x00, 'latch A/B write point', 8, False, False),
    ('sel3_wrapper', 'sel3_wrapper', 0x00, 'userland sel=3 wrapper', 8, False, False),
    ('k_sel3_entry',  'k_sel3_entry', 0x00, 'kernel default_fb_surface entry', 8, False, True),
    ('k_sel3_call',   'k_sel3_call',  0x00, 'kernel blr [vt+0x570]; x8 = target', 8, False, True),
    ('k_sel3_after',  'k_sel3_after', 0x00, 'kernel w0 = opaque172 return', 8, False, True),
    ('k_sel3_error',  'k_sel3_error', 0x00, 'kernel final w0 = IOReturn', 8, False, True),
]

AFTERPRED_FUNCTIONS = {
    'pred_entry':   (0x18952288c, 0x189522890,
                     '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
    'pred_ret_cbz': (0x18951ef74, 0x18951ef78,
                     'c70367aeb7bdac5a060307a5c5a101599bf4dd3c82ebaaa764fa207a5e75486a'),
    'fall_78':      (0x18951ef78, 0x18951ef7c,
                     '04888baeacd618be974bcdbdd21fe9fa12edd244e1fd13a6a477bd760ce4cb7c'),
    'call_178':     (0x18951ef98, 0x18951ef9c,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'call_188':     (0x18951f0b4, 0x18951f0b8,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'call_800':     (0x18951f10c, 0x18951f110,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'call_1a8':     (0x18951f124, 0x18951f128,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'f238':         (0x18951f1bc, 0x18951f1c0,
                     '439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d'),
    'f1f8':         (0x18951f1f8, 0x18951f1fc,
                     'b413a1fc7ab22aac3c2c20ceaf0306b34012de8e7b6ec229803543fff2ac49f5'),
    'f208':         (0x18951f208, 0x18951f20c,
                     'f786adf342dd4337de3f908f9aa99949a2e7ff9a19dad1242617937e6b95e699'),
    'f248':         (0x18951f248, 0x18951f24c,
                     'd40458505370bc51fb11909d8aa01e870141b2bbf437ef9da397fee70d5cc0ae'),
    'f2d8':         (0x18951f2d8, 0x18951f2dc,
                     'f786adf342dd4337de3f908f9aa99949a2e7ff9a19dad1242617937e6b95e699'),
    'loop':         (0x18951ef38, 0x18951ef3c,
                     '3182ab6236e0672b539f3a19d422b86e553b6eb2973e2620a4af54018c010c76'),
    'begin_sky':    (0x1896b553c, 0x1896b5540,
                     '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'render_entry': (0x18951dde0, 0x18951dde4,
                     'c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b'),
}
AFTERPRED_SITES = [
    ('pred_entry',   'pred_entry',   0x00, 'vt+0x138 predicate (latch A/B point)', 60, False),
    ('pred_ret_cbz', 'pred_ret_cbz', 0x00, 'tbnz after vt+0x138; x0=return', 60, False),
    ('fall_78',      'fall_78',      0x00, 'fallthrough after cbz (w0=1)', 60, False),
    ('call_178',     'call_178',     0x00, '[vt+0x178](display,&update)', 60, False),
    ('call_188',     'call_188',     0x00, '[vt+0x188](display)', 60, False),
    ('call_800',     'call_800',     0x00, '[vt+0x800](display,&update)', 60, False),
    ('call_1a8',     'call_1a8',     0x00, '[vt+0x1a8] Update HANDOFF', 60, False),
    ('f238',         'f238',         0x00, '[vt+0x238](display,&update)', 60, False),
    ('f1f8',         'f1f8',         0x00, 'loop state check', 60, False),
    ('f208',         'f208',         0x00, 'alternate branch 0x18951f208', 60, False),
    ('f248',         'f248',         0x00, 'skip path 0x18951f248', 60, False),
    ('f2d8',         'f2d8',         0x00, 'tb observed jump target 0x18951f2d8', 60, False),
    ('loop',         'loop',         0x00, 'submit_loop 0x18951ef38', 60, False),
    ('begin_sky',    'begin_sky',    0x00, 'IOMFBServer::begin_skylight_update', 60, False),
    ('render_entry', 'render_entry', 0x00, 'render_for_time entry (control)', 60, False),
]

PREDTRACE_FUNCTIONS = {
    'pred_entry': (0x18952288c, 0x189522890,
                   '866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a'),
}
PREDTRACE_SITES = [
    ('pred_entry', 'pred_entry', 0x00, 'vt+0x138 predicate 0x18952288c', 8, False),
]

NEXTUPD_FUNCTIONS = {
    'nextupd_entry': (0x189509e40, 0x189509e44,
                      '63b368cdb6ab9ee53a7cd531602553504c8573b654a5d4e620add844a006e9f4'),
    'nu_can_cbz':    (0x189509e90, 0x189509e94,
                      'cfb76905da23f18ba9347e1d8cf5fc91c0b61088c7d97b2b054ad1bbcba5e4ed'),
    'nu_flag':       (0x189509e9c, 0x189509ea0,
                      '915dc2d4299c4917cdeacb5e2a8abbdc6ad3a30805126c0b809eb7126b91aae9'),
    'nu_queue':      (0x189509ea0, 0x189509ea4,
                      '26722fd5031937e8dcd8cacac2b21a705ccc886a9b662ff88274e5bab4df4cf7'),
    'nu_start':      (0x189509ed8, 0x189509edc,
                      'de97840f7e800e9259f19dd7c9a349df67a1bf9c0c8c9c808fe78be72b1e9092'),
    'nu_defer':      (0x189509f3c, 0x189509f40,
                      '26f7746f432aab125d153e6c879a526f017863cdd988c4a64f3534627853daed'),
    'nu_defer_call': (0x189509f58, 0x189509f5c,
                      '185c7f4c3a66f6abd58b159fed1a8cc7370a865db91611fe1e88dc6646a0dace'),
    'begin_sky':     (0x1896b553c, 0x1896b5540,
                      '3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8'),
    'render_entry':  (0x18951dde0, 0x18951dde4,
                      'c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b'),
}
NEXTUPD_SITES = [
    ('nextupd_entry', 'nextupd_entry', 0x00, 'IOMFBServer::set_next_update entry', 80, False),
    ('nu_can_cbz',    'nu_can_cbz',    0x00, 'cbz w0 after can_update_ (vt+0xc8)', 80, False),
    ('nu_flag',       'nu_flag',       0x00, 'after tbnz [this+0x39d] bit1', 80, False),
    ('nu_queue',      'nu_queue',      0x00, 'cbz x8 where x8=[this+0x300]', 80, False),
    ('nu_start',      'nu_start',      0x00, 'bl 0x18950b794 START-UPDATE', 80, False),
    ('nu_defer',      'nu_defer',      0x00, 'defer path entry 0x189509f3c', 80, False),
    ('nu_defer_call', 'nu_defer_call', 0x00, 'bl 0x18950b8d8 DEFER', 80, False),
    ('begin_sky',     'begin_sky',     0x00, 'IOMFBServer::begin_skylight_update', 80, False),
    ('render_entry',  'render_entry',  0x00, 'render_for_time entry (control)', 80, False),
]

HANDOFF_SITES = [
    ('pred_entry', 'pred_entry', 0x00, 'latch A/B write point', 8, False),
    ('render_entry', 'render_entry', 0x00, 'render_for_time entry (control)', 40, False),
    ('submit_loop',  'submit_loop',  0x00, 'submit-loop converge 0x18951ef38', 40, False),
    ('x23_v138',     'x23_v138',     0x00, '[x23 vt+0x138](x23,&update)', 40, False),
    ('x23_v178',     'x23_v178',     0x00, '[x23 vt+0x178](x23,&update)', 40, False),
    ('x23_v748',     'x23_v748',     0x00, '[x23 vt+0x748] animation', 40, False),
    ('x27_v188',     'x27_v188',     0x00, '[x27 vt+0x188](x27)', 40, False),
    ('x23_v800',     'x23_v800',     0x00, '[x23 vt+0x800](x23,&update,d0,d1)', 40, False),
    ('x27_v1a8',     'x27_v1a8',     0x00, '[x27 vt+0x1a8](x27,&update,&state) HANDOFF', 40, False),
    ('x23_v238',     'x23_v238',     0x00, '[x23 vt+0x238](x23,&update)', 40, False),
    ('x23_v130',     'x23_v130',     0x00, '[x23 vt+0x130](x23)', 40, False),
    ('begin_sky',    'begin_sky',    0x00, 'IOMFBServer::begin_skylight_update', 40, False),
    ('set_next_upd', 'set_next_upd', 0x00, 'IOMFBServer::set_next_update', 40, False),
    ('io_thread',    'io_thread',    0x00, 'IOMFBServer::thread_body (control)', 20, False),
]

# Reverse from the only direct caller of IOMFBDisplay::update_framebuffer:
# 0x1896db394 bl 0x1896e5b3c sits inside IOMFBDisplay::clone_update(+4656).
# If clone_update is never called, or never reaches +4656, that explains
# iomfb_update_fb=0 despite can_update=1.  These three points decide it.
CLONE_PROBE_FUNCTIONS = {
    'clone_entry':    (0x1896da164, 0x1896da168,
                       '4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a'),
    'clone_ufb_call': (0x1896db394, 0x1896db398,
                       '44767c1d312e90c7716d1ecf2d60ef2bfba36f87a7f67b63929c52e5ca07f886'),
    'clone_early':    (0x1896da508, 0x1896da50c,
                       '0fd07eb2cdd10530bc75d4e90414b4d1a151e9149831d0049acdb43b724e5587'),
    'render_entry':   (0x18951dde0, 0x18951dde4,
                       'c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b'),
}
CLONE_PROBE_SITES = [
    ('clone_entry',    'clone_entry',    0x00, 'IOMFBDisplay::clone_update entry', 60, False),
    ('clone_ufb_call', 'clone_ufb_call', 0x00, 'clone_update+4656 bl update_framebuffer', 60, False),
    ('clone_early',    'clone_early',    0x00, 'clone_update early return', 60, False),
    ('render_entry',   'render_entry',   0x00, 'render_for_time entry (control)', 60, False),
]


H1A8_FUNCTIONS = {
    # 2026-11-28 复盘补点: h1a8trace 原本不含任何真实提交站点,
    # 过去多轮把 guest commit=0 当作判据属 #183 重犯。以下站点沿用 ca_gate/clone_probe 的已验证哈希。
    "client_commit": (0x1894f890c, 0x1894fcc9c, "13a1adb3f7a191663731260cdd3ece3e1c873fa8175e95cf17e7fce8900b5b2a"),
    "server_render": (0x18951dde0, 0x189521cfc, "94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a"),
    "iomfb_update_fb": (0x1896e5b3c, 0x1896e5b80, "82a79a70ee23fed4250432fbffbb042b3bf173cc7cc561d904e7073711f8589d"),
    "iomfb_update_fb_locked": (0x189596aec, 0x189598be8, "eeae0b7e58ac0d9225ad0e5658ace97f930b3d29632639637634dd80f5db1067"),
    "iomfb_finish_update": (0x189502028, 0x189504b98, "4aa5a66b5d843d9ea35f0894ff5a53504492483a2b8bdf26c0ff973d83708313"),
    "iomfb_swap_set_layer": (0x1895050c0, 0x1895059c8, "e18e25dda700f7cd9010adc4e632544bb46aab61f4f9bf588ed674b0145cd124"),
    "iomfb_fb_swap": (0x1895059d4, 0x189505a6c, "5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13"),
    "clone_entry": (0x1896da164, 0x1896da168, "4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a"),
    "clone_ufb_call": (0x1896db394, 0x1896db398, "44767c1d312e90c7716d1ecf2d60ef2bfba36f87a7f67b63929c52e5ca07f886"),
    "render_entry": (0x18951dde0, 0x18951dde4, "c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b"),
    "pred_entry": (0x18952288c, 0x189522890, "866c3e92d188dcab4593611885590d67be4d26c27a1268e07c1c21f52d4b6a8a"),
    "h1a8_entry": (0x1894c5eb0, 0x1894c5eb4, "e76fca0767fc7a8cc5176b0992e0338af2261280f87057457462540690d7a16e"),
    "after_core": (0x1894c5ef0, 0x1894c5ef4, "bc38a7f8390c9e2af5f325b7cf46b4faad94b90af0764a824f6376b6f35acc31"),
    "global_check": (0x1894c5f00, 0x1894c5f04, "f38fa343b7a0ad45b8972d7e1b8c34041de0effbec8e0cc35f10762ef535b409"),
    "global_branch": (0x1894c5f08, 0x1894c5f0c, "5d75b14902e9a8eca3f8d47702676b5c3db8508326ac9e86673039d49bb1cee8"),
    "inner_vt1a8": (0x1894c5f54, 0x1894c5f58, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "tail_setup": (0x1894c5f0c, 0x1894c5f10, "3f306006b21547616965bdf191450bd2218aabefb6d72d16387c2601bc6ed104"),
    "tail_d8": (0x18955ef3c, 0x18955ef40, "22bb6685672c3a97743860d5a94ec1b5b08e6a636b0047c202f4d27bf4edd2ac"),
    "other_tail": (0x1896a8720, 0x1896a8724, "3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8"),
    "core_ret": (0x1894c61b4, 0x1894c61b8, "9c5f3716288e1fcd6ebaa0914043ff28d72a806da515e6b4bf45ed0276f29218"),
    "call_nextupd": (0x1894c6324, 0x1894c6328, "ea44dfc6de5f661ded442e03e75e48ddb85d105cf7f1b212b2e5a1183e037146"),
    "vt398_tail": (0x1894c6354, 0x1894c6358, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "vt418_tail": (0x1894c6378, 0x1894c637c, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "ret_big": (0x1894c63bc, 0x1894c63c0, "110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
    "nu_entry": (0x18953e4e0, 0x18953e4e4, "c7c462ea6960ba00558cb738f9c165bb9bb9ab3de293ba3a14e901cf4be72a4b"),
    "nu_early": (0x18953e534, 0x18953e538, "c5fa03ac90a3e4b4ba90143150d4bb92e317f6e50820d2c21d2de0bd851dc863"),
    "nu_farret": (0x189540764, 0x189540768, "3714e15fd81ead092717cd71e32f47a3a62ac477210fd7c6a8f8059f9e43fc83"),
    "nu_long": (0x18953e5c0, 0x18953e5c4, "b628c086379dcbfa4062cbc0f525c4cdd5da0b79ed9ac23ffd4d776429c95799"),
    "nu_blr": (0x18953e61c, 0x18953e620, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "nu_after_blr": (0x18953e620, 0x18953e624, "75aa28f1e6683c044fe7b88d03e993d49287675c9ae1eb57457a3f88edee1133"),
    "nu_stage2": (0x18953e6c0, 0x18953e6c4, "81650df7e505afc2110f38d8dcfc0075a17f03f85b4ea6cd6e5a86337ca2b2f3"),
    "nu_vt0d0": (0x18953e744, 0x18953e748, "b628c086379dcbfa4062cbc0f525c4cdd5da0b79ed9ac23ffd4d776429c95799"),
    "nu_vt3f0": (0x18953e7f4, 0x18953e7f8, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "upd_ctor_done": (0x18951e3cc, 0x18951e3d0, "2390f4317c3356fa72b527a642117bbef005d093c4c858dfeccb9ddc136ea150"),
    "nu_build_update": (0x18953e914, 0x18953e918, "a1cd22dcc33a3426a6b41e11dc6ca9207d06d7c48dc5387b37ffc1f2f0771426"),
    "nu_after_build": (0x18953e918, 0x18953e91c, "53df8a3883408c8894b3925f6c21c8ea7e26e8043c9d74a5a481b409c149ad38"),
    "nu_after_enqueue": (0x18953e930, 0x18953e934, "1938ce05210413cc03b3088060ebf3d070668beb30a8065e84c538ff9764c30c"),
    "nu_long_fail": (0x1895405ec, 0x1895405f0, "d506c3a01cd1fefe5a9d59917bf8ae41ccb78383f77ac56eed710cf265ea61b2"),
    "nu_earlyret": (0x18953ffb0, 0x18953ffb4, "8cbb4a15f9b2d3277997763dfbb4d45061faac44cfc07339f99b0ce464acf6d9"),
    "nu_tail_b0": (0x18953e9d4, 0x18953e9d8, "0ecf3d08dd12e2c92d8c31f57b22a2702790af7ca1756c440d30f5cc08380724"),
    "nu_tail_cb": (0x18953e9e4, 0x18953e9e8, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "nu_tail_store": (0x18953ea60, 0x18953ea64, "8c02b5a84b225ec607a494f2f643432671e4d9789c01026298bb468dcd302b45"),
    "nu_tail_w28": (0x18953ea7c, 0x18953ea80, "cc633c38a13c627093b82f2d35a2c8933fc2335e84a5b64b5cdcf21beb5e1db5"),
    "w28_cond_cbz": (0x18953e948, 0x18953e94c, "24b7b5e1098557d8937e43dd14e2ccbe883fde3e4ffcebd9befd69199feb4646"),
    "w28_flag_gate": (0x18953e9b0, 0x18953e9b4, "7145cc0d90c4413ce915c6b1a982e81d7428bd813935f947f66904926b85f41e"),
    "w28_vcall_ret": (0x18953e958, 0x18953e95c, "09409d653330193942dfd1e3bda91cf829d0d5da43dff64ba4bfa0ad6e5d2e5d"),
    "caller_return": (0x1894c6328, 0x1894c632c, "8c4ae398b00b9a7eb176fd37378fd86c2be57135994a1574224d8d89cb55c9ec"),
    "w28_fallthrough": (0x18953ea80, 0x18953ea84, "e3a972c8dab5dc26a062ab1e91035db1d7303e254ac98b32f65477342ebf0a1d"),
    "w28_taken": (0x18953ebbc, 0x18953ebc0, "ef4a7ceac56e5c8d5a7f9c192ee4a8b52e649b36067b66ac3367a1d1a5389f17"),
    "vt288_call": (0x18953eb48, 0x18953eb4c, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "vt288_ret": (0x18953eb4c, 0x18953eb50, "cdc30d017ee66a191b181527197bb117e72e45c1b0151209674c4045dbc414b4"),
    "w28_taken_release": (0x18953ebc8, 0x18953ebcc, "4c7d2c1e4449c0c76af7ee13a56040415fc4a8c3eadfdd74f0e32727ee95e734"),
    "tail_converge": (0x18953ebe4, 0x18953ebe8, "1938ce05210413cc03b3088060ebf3d070668beb30a8065e84c538ff9764c30c"),
    "tail_gate": (0x18953ec30, 0x18953ec34, "ce9ddfa3f7ebc884e40d7ff583991692886e097bc5f26c681fa987abf6662b91"),
    "vt5c8_call": (0x18953ec7c, 0x18953ec80, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "vt3d8_call": (0x18953ecf0, 0x18953ecf4, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "final_setup": (0x189540700, 0x189540704, "5508caf88b3e78d0a5e26a48e788c9c00f55c82c4c3e7617a490918ed7cb07be"),
    "final_clear": (0x189540744, 0x189540748, "b811034370cee20bad0c9b3c5a79c364eb5315f2cbdeefca144413db5b95d658"),
    "w28_taken_call": (0x18953ebc4, 0x18953ebc8, "8c9c54ce819d958627515d66ee0bc92fb4cca9f2c99451be6c4938c51658062d"),
    "release_entry": (0x189435b10, 0x189435b14, "43d398cb4303e7884714b4804589081560ef3f75b106decd595e5c8c23e6dedc"),
    "release_attach": (0x189435b64, 0x189435b68, "ae3cd2dff38b0adee33de43e5e35748fb8fff8a81b48f882d292db3fc3fd194e"),
    "release_vt50": (0x189435be4, 0x189435be8, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "release_vt2": (0x189435c64, 0x189435c68, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "release_epilogue": (0x189435e68, 0x189435e6c, "3f52f6e9ac4cd93cbd4dbfda075aa93beaf10d8cd8433fa131126e0cb586c1e4"),
    "rel_after_attach": (0x189435b68, 0x189435b6c, "1142c8a536afca1fa70ba9678a41d2a5d3d3be0ace6a2f698b780838659dfe62"),
    "rel_global1": (0x189435b74, 0x189435b78, "c711e3991f24c85e800b1a164c6f875cd3f010b88d4ec1920157ef9a1de175bc"),
    "rel_global2": (0x189435b80, 0x189435b84, "703b5590915897787e8569ed0c61e6e38ea7cfc4bc64ebc68343d8abbd1ba76b"),
    "rel_x26": (0x189435b88, 0x189435b8c, "dc1d55886b7d01978b650b973e03233f982627fff29e57feaa270a32bed8db92"),
    "rel_flag1": (0x189435bc0, 0x189435bc4, "1142c8a536afca1fa70ba9678a41d2a5d3d3be0ace6a2f698b780838659dfe62"),
    "rel_x26_cmp": (0x189435c00, 0x189435c04, "d434ad50fe8ce655679444f8faddd1318fc9ec3ca7d3a86e4ca90773a062ed65"),
    "rel_x20_28": (0x189435c08, 0x189435c0c, "ab421d4ffb8fb6a94a0d94b1c0b3d742453d4c9f5e179b8e513f35ccfbb9cfc8"),
    "rel_flag2": (0x189435c40, 0x189435c44, "1142c8a536afca1fa70ba9678a41d2a5d3d3be0ace6a2f698b780838659dfe62"),
    "rel_pre4593e0": (0x189435c74, 0x189435c78, "ef4a7ceac56e5c8d5a7f9c192ee4a8b52e649b36067b66ac3367a1d1a5389f17"),
    "rel_bl436098": (0x189435c98, 0x189435c9c, "145b24d9ccc5022622fdd60eb3d6bbcf01ed36369db7fcc4a6d49e41eb6a25d2"),
    "rel_store_update": (0x189435dd4, 0x189435dd8, "52792475d5d8921102c8f9c33d16cc70043caa1ccc36e931856abb2c42b09678"),
    "rel_bl_e8c": (0x189435df4, 0x189435df8, "de586c6b7fabc9f010ddfbccfc9643c2d0620f8a099a20963a1a0a6dec1bfa70"),
    "rel_loop_check": (0x189435dfc, 0x189435e00, "fff82f7946907c0be75e032cc0999f46844aebb58734e51e1a5f636fad6048a6"),
    "rel_loop_exit": (0x189435e00, 0x189435e04, "bcf168f29a9967ac2e1bb884f837ea48af636a3f6f778596ae27e496a99b4cda"),
    "rel_nested_bl": (0x189435e48, 0x189435e4c, "9b7cebd2a4d8eaf966eac542ee4bc3ca2e453084051bb7ff58248e059215d4fb"),
    "rel_epi_entry": (0x189435e50, 0x189435e54, "255501ce26fb87d4ed98d712a545221cd0fe667880ea9e661405b31155b598e3"),
    "rel_branch_28c": (0x189435c8c, 0x189435c90, "efd52f1e5f62866ebad028dc46d09a7463cfaf853cdb3060b13727d8be6fd587"),
    "rel_after_6098": (0x189435c9c, 0x189435ca0, "c98f7709da0a5840e5b047107be592fb707a6ec241b1f6f852e8e56ca7efea8a"),
    "rel_clear_e0": (0x189435ca8, 0x189435cac, "f1cf38d21bc8275d94cbabce556ea924c89f388fc0cf00b1da39afe24caafc12"),
    "rel_layer_check": (0x189435cb0, 0x189435cb4, "11deacbd97db8db5e25366793c2bdd907287c2d6a413ddc23ab3044656c6ec66"),
    "rel_d28": (0x189435d28, 0x189435d2c, "a3df5fefd3d79c1051c080f9d6337b7a26cb042264b6344651b170e6d609a7de"),
    "rel_d2c": (0x189435d2c, 0x189435d30, "8ffb99db7d76d76fa18e4e874aae0157436932d83d1c8cb890a5474830f9fd4b"),
    "apply_entry65": (0x1894360d4, 0x1894360d8, "0d5440328684c96b1bb5ebb2724c4d0a31c28ef9046948be8223f4eabdab2d4f"),
    "apply_d4bit8": (0x1894360e8, 0x1894360ec, "8dac6b72bcbb620945502248376c871a5eea7ad2478d7b76931506bb6ce2baa7"),
    "apply_global_cmp": (0x189436118, 0x18943611c, "33c1bdbb16c1e36f731f6ef424fe0e99c5edd533be12601302ee13d8b30a7155"),
    "apply_layer_cbz": (0x189436158, 0x18943615c, "cdf49cada68a222123926118b0bc22e8bab1945e90d6a7a2560a7721e4e7c2d6"),
    "apply_layer_blr": (0x1894361c0, 0x1894361c4, "9a30f43ca1a81c34d9cda34b87b55db8da6cf2162a05752ad3d5ea6abb2d2e46"),
    "apply_vt10_call": (0x1894361fc, 0x189436200, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "apply_vt10_ret": (0x189436200, 0x189436204, "b09331eea37597b3ae82d1667abe24c57fd6ede37a823409a2629b5bc3bb8af1"),
    "apply_blr2": (0x189436224, 0x189436228, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "apply_blr3": (0x189436298, 0x18943629c, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "apply_blr4": (0x189436344, 0x189436348, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_t_a5a8": (0x18944a5a8, 0x18944a5ac, "461cb306a2505adea91008074644be17be02d636ff07ebada3b5bdd25c76d9a7"),
    "a430_t_a5ac": (0x18944a5ac, 0x18944a5b0, "bdc5c4905500a8b9353ac1eb382cc610c167572fff360539a3e59bbe1ea96eb1"),
    "a430_t_a5b0": (0x18944a5b0, 0x18944a5b4, "4c54b2d903efc5841fa4acb45b963bc1f8ef1ef934ece27541f697ac2f9bebb2"),
    "a430_t_a5b8": (0x18944a5b8, 0x18944a5bc, "c010cd61ca996320e9f3ca146aec20f937d75c1abe5d6c37343d964fd04aef11"),
    "a430_t_a5bc": (0x18944a5bc, 0x18944a5c0, "576c43a8a3fb06623d442d3e93d061347ba548bbaf5b8fa933346e54349cd03f"),
    "a430_t_a5c0": (0x18944a5c0, 0x18944a5c4, "3ca965caa295ee04d180024a6f55927c0acd92cfb4459b3002536943983e34a2"),
    "a430_t_a5c8": (0x18944a5c8, 0x18944a5cc, "6e54b997a20eac3e370710304177df3003dd5fd6e9e5314827718598d52767fc"),
    "a430_t_a5cc": (0x18944a5cc, 0x18944a5d0, "ca498c67a9b9aa2069378a8333c9a347ab67171af3596114c3d8b6b2594ce46c"),
    "a430_t_a5d0": (0x18944a5d0, 0x18944a5d4, "8d9c193480a397e72b207f515e9b6b69d71d8b84aa642eab85aeb1f18137d363"),
    "a430_t_a5d4": (0x18944a5d4, 0x18944a5d8, "05432997eb97d0df1c830c087d76da2cf3ffcd7924299bf8451318c44e62c3de"),
    "a430_t_a5dc": (0x18944a5dc, 0x18944a5e0, "992bf6c1ad0236f2fc8fbb0828429d20cdc32524770164c9729924aa1a9ae991"),
    "a430_t_a5e0": (0x18944a5e0, 0x18944a5e4, "307bcf4d363bb0c085b5d78eec5dce95820a334afeeace37fadae6deff2bfc27"),
    "a430_t_a5f0": (0x18944a5f0, 0x18944a5f4, "bc7f64fe60c079dd0e725d3b6bc8c2c820159c4f0bd145b2889fd0c4646b0b1f"),
    "a430_t_a6d0": (0x18944a6d0, 0x18944a6d4, "d6e25c72d805b19abd4a1571e56cfa680dd2dd0b4311c160e49061766b9d18b3"),
    "a430_t_b8a8": (0x18944b8a8, 0x18944b8ac, "278b2ed94076c240972bdb1dfc679800bd6f1396b539415b74722189207b0b1c"),
    "a430_d47c": (0x18944a47c, 0x18944a480, "0325c7e73b3b28ccc77beb77090515969f5dcd730c1db0b4c46a22f809b824ab"),
    "a430_d490": (0x18944a490, 0x18944a494, "5dcbabd89462915b7223d703c29141d8158595fa4ad5710f7435737f359e604e"),
    "a430_d494": (0x18944a494, 0x18944a498, "0919668f75449ebf8c79f01a3bdb22feeadaf7c3d8f9a0ca385ef966d7abfcca"),
    "a430_d4a8": (0x18944a4a8, 0x18944a4ac, "8668a3a85066affbabdea5d95fb8da716a35072eec6c481d2e85512a3d57752f"),
    "a430_d4ac": (0x18944a4ac, 0x18944a4b0, "222e3eab2a478be1558bdb5d3e9749768dad05c8001f017181c51705213456ff"),
    "a430_d4b8": (0x18944a4b8, 0x18944a4bc, "4bfbec08df79ec11f10f311ec4bbe2bdb3b88b1bb294c00c3ba89c463e9c336f"),
    "a430_d4bc": (0x18944a4bc, 0x18944a4c0, "4f86ed38cc2627e9b08c6713c01315fccf3eea12c35a8ea5e73f16e10557fb2a"),
    "a430_d524": (0x18944a524, 0x18944a528, "43b411b88e2941866bb7cd4db8b67aaa4ef01db00c15efe19b6f295a62b15d8c"),
    "a430_d52c": (0x18944a52c, 0x18944a530, "066dde55ee48924daa7d303434057ed9aff731ae2063eede4e863a35a4faab46"),
    "a430_d540": (0x18944a540, 0x18944a544, "d2372fcabda61b9ebf12d6a7fa8adb644396c3b62286bcbf99e1f99cf1856138"),
    "a430_entry": (0x18944a430, 0x18944a434, "4f011bd3dba3a328f1c5f92858afb09840c5dda0c4f977302d12bbfbb433a97a"),
    "a430_updatee8": (0x18944a478, 0x18944a47c, "335a0c5c7cb5228fb92727d9abd5815b2e617f650e8558e1d6c50bea119fe177"),
    "a430_bl45ce98": (0x18944a544, 0x18944a548, "dc1c6bccef64a500a103a4b65e45d21531af1e3798c2aa41d0ba1ff09cfbbdc7"),
    "a430_bl437000": (0x18944a574, 0x18944a578, "ea8ecd5ad3a966357572b03f49a8171353ea121d2c81fe46bc2557f695ee6a7f"),
    "a430_bl435f58": (0x18944a57c, 0x18944a580, "5e777be15090d47621017b34cdcfc91ca53bab7d5b9a2fd3b179fe506baa5498"),
    "a430_bl435974": (0x18944a584, 0x18944a588, "9ee247e59132377b29edd8be9ab16ea14bb88d8ca07a29d1d2cc0c3cd3958717"),
    "a430_bl436404": (0x18944a598, 0x18944a59c, "2e14d37abded7dbb070081576dc235018d603f25867434946058820f7c683019"),
    "a430_flag5a0": (0x18944a5a0, 0x18944a5a4, "67d2d0edc94ffdb4de00efbf471cf672f04ee99ca597f65a03d2c6d781fe083c"),
    "a430_vt50": (0x18944a5f8, 0x18944a5fc, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_vt58": (0x18944a610, 0x18944a614, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_vt58_gate": (0x18944a620, 0x18944a624, "e55009770acfe1d5a8300ce936c0ac0657327ae5b846fe6c9c7802b91cf2728d"),
    "a430_vtf0": (0x18944a644, 0x18944a648, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_vt60": (0x18944a664, 0x18944a668, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_vtf0_again": (0x18944a678, 0x18944a67c, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_vt50_again": (0x18944a6c4, 0x18944a6c8, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "a430_tail_cmp": (0x18944a6dc, 0x18944a6e0, "da41095c97f775f0feafd2931b762b0fef328cb4e28cee1f3a4c1717143a4d19"),
    "a430_tail_bl": (0x18944a6f0, 0x18944a6f4, "9a841bf73fdf6a70f52fa2c292f2abbdbaf49c52b02a0a5a41b94c9c6485b61f"),
    "a430_canary": (0x18944a718, 0x18944a71c, "300b704fb437954e83cc1e99622d2de47e559637b4b112e7d0d95807848001bd"),
    "a430_ret": (0x18944a740, 0x18944a744, "110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
    "a430_store": (0x18944a748, 0x18944a74c, "67234ac44e5d7261881b91370654f487d0a55e6f7bf2c157364b30c8fb91958e"),
    "vt68_entry": (0x1894364a4, 0x1894364a8, "9578e722f9ab0a18626e241133188c8f9463e9e1cb7297fec82fd6f65e1a90cf"),
    "vt68_layer": (0x1894364c8, 0x1894364cc, "938fa8d921aa4ca614f856320c971aca6bcf0edc41fab5f34f1099cb1af758ef"),
    "vt68_flag3": (0x1894364d0, 0x1894364d4, "59feabdb5eb230e3c5513a45642dca7acdda70d5186540013e4ca36bb7a3a721"),
    "vt68_special": (0x1894364ec, 0x1894364f0, "b811034370cee20bad0c9b3c5a79c364eb5315f2cbdeefca144413db5b95d658"),
    "vt68_vptr0e8": (0x18943651c, 0x189436520, "d807aeea8093a15c7af975fe60985ced9351cb99a1c65e5b250614d3e97cb6f2"),
    "vt68_blr0e8": (0x189436528, 0x18943652c, "439b39c74301583dce0abc4e5868de8507f7f06163800bfd8d61009571e9d28d"),
    "vt68_tbz9": (0x189436530, 0x189436534, "8094174d5e32d0c96f7826e610f65f8a51a320fb24e031730bb7179e51c98ef3"),
    "vt68_subcall": (0x189436538, 0x18943653c, "c5d8e3a579c2a3435e702d314bfcc8396619783814ae8fb26b0393f70751e1f2"),
    "vt68_release": (0x189436544, 0x189436548, "546b454aba47d40e206a276a257660c6d6615a53ccd71fce741d3c0691108a94"),
    "vt68_flag1080": (0x18943655c, 0x189436560, "cd6a24b858ad6f31d63128165c5b6e2cd869924f0a6abf1ee623cccaa69f7694"),
    "vt68_blr_vt": (0x189436570, 0x189436574, "e231730124e5a9866694150d1e3958aee2a32baec178110bc622bc99d7619a6c"),
    "vt68_canary": (0x189436588, 0x18943658c, "255501ce26fb87d4ed98d712a545221cd0fe667880ea9e661405b31155b598e3"),
    "vt68_epi": (0x1894365a0, 0x1894365a4, "b88fc9422ce45a616b923b1b16698a2a5874124ebc98458a763342cf23cfe196"),
    "vt68_ret": (0x1894365b0, 0x1894365b4, "110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
    "vt68_branch": (0x1894365b4, 0x1894365b8, "6abf2113a92af88036858f5dd8ba163cb6d247527964c32c07fce539cdeca4e0"),
    "vt68_far": (0x1894365e4, 0x1894365e8, "cdfd8aa27e4b0fe611c24fc3e040229324d2a651b15030bc510bbe13e1a65ced"),
    "apply_epilogue": (0x1894363d4, 0x1894363d8, "110f46b5b35c069160560c6ad6786f647dd44e8760a52a46fc22dbbcd7630b91"),
    "apply_after_blr4": (0x189436348, 0x18943634c, "a271afa5f8748238f050fa9edc3fd845697dd3039a36e25e1ce4467e5e69e65a"),
    "apply_after_second": (0x18943635c, 0x189436360, "c5064f4758528e3a2b64f3b9f47410162caf2f4d7ff048659420b0356962383e"),
    "apply_str40": (0x18943636c, 0x189436370, "4b48ff35dbfd6ab6a3b733028974dfcd10222e66071570f77f81e92d0c1b3793"),
    "apply_cleanup_loop": (0x189436370, 0x189436374, "0ef065c23f1f72834eaaf978de217140211f730aaec690d854cbb88f82163ae6"),
    "apply_cleanup_release": (0x189436388, 0x18943638c, "ef4a7ceac56e5c8d5a7f9c192ee4a8b52e649b36067b66ac3367a1d1a5389f17"),
    "apply_canary_check": (0x18943639c, 0x1894363a0, "c691b23eb854502f055d982a90af6fe5f03f6f7e757ba5d1e28c1b914019031b"),
    "apply_epi_setup": (0x1894363b4, 0x1894363b8, "4e7a9fda7bceaf18b47934f025d5b4fe6b9eb86b04b6d72fdbaec661c20fef3a"),
    # render_for_time -> IOMFB handoff / thread boundary gate sites
    "client_layer_commit": (0x18946e184, 0x18946e368, "102844d5a8917bf656b1ab34661e156815208f61b62c843aaaa250126fe2e730"),
    "client_handlers": (0x189474ccc, 0x189474de0, "93891c229e2263493b96b7a0af3f7ee81e52c64d2d5897cbed27b62c60c215cd"),
    "iomfb_can_update": (0x189509d88, 0x189509e40, "083e024d55d67a0950c0a0f3665f3a553fbed0115c413a6391ce2da10ff41bd7"),
    "iomfb_can_update_impl": (0x189509fcc, 0x18950a8bc, "125e88ce82247fae9d15113e2c90e34c74ecde4ef2618802371dc66a32ad3138"),
    "iomfb_is_ready": (0x189510848, 0x1895108d0, "6b946552ee020aca1c74dd310acb89403f62a6a6c85e9836f5c941a807ebb518"),
    "set_next_upd": (0x189509e40, 0x189509e44, "63b368cdb6ab9ee53a7cd531602553504c8573b654a5d4e620add844a006e9f4"),
    "server_thread": (0x189444818, 0x189446390, "8181ef5ca933a803beaab4258695c94b0267dd0a632fb62d028e2539a31fb299"),
    "iomfb_thread": (0x1896b6a00, 0x1896b6c5c, "ba95e71c0ef17eb301d08fcf4f912001cdd5457145e48349e9e5f000a3786dda"),
    "begin_sky": (0x1896b553c, 0x1896b5540, "3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8"),
    "finish_sky": (0x1896b5598, 0x1896b559c, "3f07c89f3e39893d4731c5865d01df58e36cb6a0787414cf6d4da7d46a6f08b8"),
}
H1A8_SITES = [
    # 2026-11-28 复盘补点: 提交判据站点,修复 #183 重犯(profile 无站点却读 summary=0)
    ("client_commit", "client_commit", 0x00, "CA::Context::commit_transaction", 8, True),
    ("server_render", "server_render", 0x00, "render_for_time function-range", 8, True),
    ("iomfb_update_fb", "iomfb_update_fb", 0x00, "IOMFBDisplay::update_framebuffer", 8, False),
    ("iomfb_update_fb_locked", "iomfb_update_fb_locked", 0x00, "update_framebuffer_locked", 4, False),
    ("iomfb_finish_update", "iomfb_finish_update", 0x00, "IOMFBDisplay::finish_update", 4, False),
    ("iomfb_swap_set_layer", "iomfb_swap_set_layer", 0x00, "IOMFBDisplay::swap_set_layer", 4, False),
    ("iomfb_fb_swap", "iomfb_fb_swap", 0x00, "IOMFBDisplay::fb_swap_set_layer", 4, False),
    ("clone_entry", "clone_entry", 0x00, "IOMFBDisplay::clone_update entry", 60, False),
    ("clone_ufb_call", "clone_ufb_call", 0x00, "clone_update bl update_framebuffer", 60, False),
    ("client_layer_commit", "client_layer_commit", 0x00, "CA::Layer::commit_if_needed", 8, True),
    ("client_handlers", "client_handlers", 0x00, "CA::Transaction::run_commit_handlers", 8, False),
    ("iomfb_can_update", "iomfb_can_update", 0x00, "IOMFBDisplay::can_update", 8, True),
    ("iomfb_can_update_impl", "iomfb_can_update_impl", 0x00, "IOMFBDisplay::can_update_", 8, True),
    ("iomfb_is_ready", "iomfb_is_ready", 0x00, "IOMFBDisplay::is_ready", 8, True),
    ("set_next_upd", "set_next_upd", 0x00, "IOMFBServer::set_next_update", 40, False),
    ("server_thread", "server_thread", 0x00, "CA::Render::Server::server_thread", 4, False),
    ("iomfb_thread", "iomfb_thread", 0x00, "IOMFBServer::thread_body", 4, False),
    ("begin_sky", "begin_sky", 0x00, "IOMFBServer::begin_skylight_update", 40, False),
    ("finish_sky", "finish_sky", 0x00, "IOMFBServer::finish_skylight_update", 40, False),
    ("pred_entry", "pred_entry", 0x00, "latch A/B write point", 8, False),
    ("h1a8_entry", "h1a8_entry", 0x00, "vt+0x1a8 target entry", 40, False),
    ("after_core", "after_core", 0x00, "after bl 0x1894c60e0; cbz w0", 40, False),
    ("global_check", "global_check", 0x00, "global byte adrp", 40, False),
    ("global_branch", "global_branch", 0x00, "cbnz global byte", 40, False),
    ("inner_vt1a8", "inner_vt1a8", 0x00, "blr [x20 vt+0x1a8] inner", 40, False),
    ("tail_setup", "tail_setup", 0x00, "d0 load before tail", 40, False),
    ("tail_d8", "tail_d8", 0x00, "b 0x18955ef3c tail", 40, False),
    ("other_tail", "other_tail", 0x00, "b 0x1896a8720 tail", 40, False),
    ("core_ret", "core_ret", 0x00, "core blr return object", 40, False),
    ("call_nextupd", "call_nextupd", 0x00, "bl 0x18953e4e0 set_next_update", 40, False),
    ("vt398_tail", "vt398_tail", 0x00, "blr [vt+0x398] tail", 40, False),
    ("vt418_tail", "vt418_tail", 0x00, "blr [vt+0x418] tail", 40, False),
    ("ret_big", "ret_big", 0x00, "big function ret", 40, False),
    ("nu_entry", "nu_entry", 0x00, "0x18953e4e0 entry", 40, False),
    ("nu_early", "nu_early", 0x00, "cbnz [x0+8] far branch", 40, False),
    ("nu_farret", "nu_farret", 0x00, "0x189540764 canary ret path", 40, False),
    ("nu_long", "nu_long", 0x00, "long path after stack alloc", 40, False),
    ("nu_blr", "nu_blr", 0x00, "long path blr [vt+0x10]", 40, False),
    ("nu_after_blr", "nu_after_blr", 0x00, "after blr x8, mov x28,x0", 40, False),
    ("nu_stage2", "nu_stage2", 0x00, "second byte gate at +0x1a2", 40, False),
    ("nu_vt0d0", "nu_vt0d0", 0x00, "blr [vt+0xd0] canary", 40, False),
    ("nu_vt3f0", "nu_vt3f0", 0x00, "blr [vt+0x3f0] real update dispatch", 40, False),
    ("upd_ctor_done", "upd_ctor_done", 0x00, "CA::Render::Update ctor wrote [Context+0x3d0]", 40, False),
    ("nu_build_update", "nu_build_update", 0x00, "bl 0x189440900 CA::OGL::prepare_layers (old label 'build update' was wrong)", 40, False),
    ("nu_after_build", "nu_after_build", 0x00, "cbz x0 -> nu_earlyret", 40, False),
    ("nu_after_enqueue", "nu_after_enqueue", 0x00, "bl 0x1894365ec enqueue", 40, False),
    ("nu_long_fail", "nu_long_fail", 0x00, "b 0x1895405ec long canary fail", 40, False),
    ("nu_earlyret", "nu_earlyret", 0x00, "0x18953ffb0 early return", 40, False),
    ("nu_tail_b0", "nu_tail_b0", 0x00, "[x23+0xb0] callback check", 40, False),
    ("nu_tail_cb", "nu_tail_cb", 0x00, "blr [cb_obj vt+0x10]", 40, False),
    ("nu_tail_store", "nu_tail_store", 0x00, "common tail convergence store", 40, False),
    ("nu_tail_w28", "nu_tail_w28", 0x00, "tbz w28,#0 tail branch", 40, False),
    ("w28_cond_cbz", "w28_cond_cbz", 0x00, "cbnz [Renderer+0xf8] -> w28=0 path", 40, False),
    ("w28_flag_gate", "w28_flag_gate", 0x00, "tbz [Renderer+0x320] bit1 -> skip OR", 40, False),
    ("w28_vcall_ret", "w28_vcall_ret", 0x00, "eor w28,w0,#1 capture w0", 40, False),
    ("caller_return", "caller_return", 0x00, "return from set_next_update to caller", 40, False),
    ("w28_fallthrough", "w28_fallthrough", 0x00, "w28 bit0=1 path", 40, False),
    ("w28_taken", "w28_taken", 0x00, "w28 bit0=0 -> 0x18953ebbc", 40, False),
    ("vt288_call", "vt288_call", 0x00, "blr [vt+0x288] update handoff", 40, False),
    ("vt288_ret", "vt288_ret", 0x00, "return from vt+0x288", 40, False),
    ("w28_taken_release", "w28_taken_release", 0x00, "release before converge", 40, False),
    ("tail_converge", "tail_converge", 0x00, "common tail converge", 40, False),
    ("tail_gate", "tail_gate", 0x00, "tail gate after converge", 40, False),
    ("vt5c8_call", "vt5c8_call", 0x00, "blr [vt+0x5c8]", 40, False),
    ("vt3d8_call", "vt3d8_call", 0x00, "blr [vt+0x3d8]", 40, False),
    ("final_setup", "final_setup", 0x00, "final update setup", 40, False),
    ("final_clear", "final_clear", 0x00, "final [display+0xc8] clear", 40, False),
    ("w28_taken_call", "w28_taken_call", 0x00, "bl 0x189435b10 in taken path", 40, False),
    ("release_entry", "release_entry", 0x00, "0x189435b10 entry", 40, False),
    ("release_attach", "release_attach", 0x00, "store update at [x21+0x318]", 40, False),
    ("release_vt50", "release_vt50", 0x00, "blr [obj vt+0x50]", 40, False),
    ("release_vt2", "release_vt2", 0x00, "second blr in release", 40, False),
    ("release_epilogue", "release_epilogue", 0x00, "release epilogue before ret", 40, False),
    ("rel_after_attach", "rel_after_attach", 0x00, "after [x21+0x318] store", 40, False),
    ("rel_global1", "rel_global1", 0x00, "global byte 0x40f check", 40, False),
    ("rel_global2", "rel_global2", 0x00, "global byte 0x381 check", 40, False),
    ("rel_x26", "rel_x26", 0x00, "load [x20+0x70] to x26", 40, False),
    ("rel_flag1", "rel_flag1", 0x00, "[x21+0x320] bit9 check 1", 40, False),
    ("rel_x26_cmp", "rel_x26_cmp", 0x00, "cmp x26,#0 after skip", 40, False),
    ("rel_x20_28", "rel_x20_28", 0x00, "ldrh [x20+0x28]", 40, False),
    ("rel_flag2", "rel_flag2", 0x00, "[x21+0x320] bit9 check 2", 40, False),
    ("rel_pre4593e0", "rel_pre4593e0", 0x00, "before bl 0x1894593e0", 40, False),
    ("rel_bl436098", "rel_bl436098", 0x00, "bl 0x189436098", 40, False),
    ("rel_store_update", "rel_store_update", 0x00, "final [x21+0x318] store", 40, False),
    ("rel_bl_e8c", "rel_bl_e8c", 0x00, "bl 0x189435e8c nested", 40, False),
    ("rel_loop_check", "rel_loop_check", 0x00, "cbnz x25 loop check", 40, False),
    ("rel_loop_exit", "rel_loop_exit", 0x00, "loop exit b 0x189435e50", 40, False),
    ("rel_nested_bl", "rel_nested_bl", 0x00, "bl 0x189703398 nested call", 40, False),
    ("rel_epi_entry", "rel_epi_entry", 0x00, "epilogue entry 0x189435e50", 40, False),
    ("rel_branch_28c", "rel_branch_28c", 0x00, "bit3==0 shortcut to 0x189436098", 40, False),
    ("rel_after_6098", "rel_after_6098", 0x00, "return from 0x189436098", 40, False),
    ("rel_clear_e0", "rel_clear_e0", 0x00, "clear [x8+0xe0] then layer check", 40, False),
    ("rel_layer_check", "rel_layer_check", 0x00, "cbz [x20+0x18]+0x90", 40, False),
    ("rel_d28", "rel_d28", 0x00, "converge 0x189435d28", 40, False),
    ("rel_d2c", "rel_d2c", 0x00, "cbz x28 / w26 path", 40, False),
    ("apply_entry65", "apply_entry65", 0x00, "apply [x0+8+0x65] gate", 40, False),
    ("apply_d4bit8", "apply_d4bit8", 0x00, "apply [x0+0xd4] bit8", 40, False),
    ("apply_global_cmp", "apply_global_cmp", 0x00, "apply global/flag compare", 40, False),
    ("apply_layer_cbz", "apply_layer_cbz", 0x00, "apply layer loop cbz", 40, False),
    ("apply_layer_blr", "apply_layer_blr", 0x00, "apply layer vt+0x50 blr", 40, False),
    ("apply_vt10_call", "apply_vt10_call", 0x00, "apply blr [x22 vt+0x10]", 40, False),
    ("apply_vt10_ret", "apply_vt10_ret", 0x00, "apply after vt+0x10", 40, False),
    ("apply_blr2", "apply_blr2", 0x00, "apply second blr", 40, False),
    ("apply_blr3", "apply_blr3", 0x00, "apply third blr", 40, False),
    ("apply_blr4", "apply_blr4", 0x00, "apply fourth blr", 40, False),
    ("apply_epilogue", "apply_epilogue", 0x00, "apply epilogue/ret", 40, False),
    ("apply_after_blr4", "apply_after_blr4", 0x00, "return from blr [x20 vt+0x68]", 40, False),
    ("apply_after_second", "apply_after_second", 0x00, "after second bl 0x189436404", 40, False),
    ("apply_str40", "apply_str40", 0x00, "str x21,[x20+0x40]", 40, False),
    ("apply_cleanup_loop", "apply_cleanup_loop", 0x00, "cleanup loop entry", 40, False),
    ("apply_cleanup_release", "apply_cleanup_release", 0x00, "cleanup bl 0x18943880c", 40, False),
    ("apply_canary_check", "apply_canary_check", 0x00, "canary compare before epilogue", 40, False),
    ("apply_epi_setup", "apply_epi_setup", 0x00, "epilogue register restore", 40, False),
    ("a430_t_a5a8", "a430_t_a5a8", 0x00, "a430 cbz taken target 5a8", 40, False),
    ("a430_t_a5ac", "a430_t_a5ac", 0x00, "a430 tbnz w9,#0", 40, False),
    ("a430_t_a5b0", "a430_t_a5b0", 0x00, "a430 ldr w8,[x9+4]", 40, False),
    ("a430_t_a5b8", "a430_t_a5b8", 0x00, "a430 b.ne 5c8", 40, False),
    ("a430_t_a5bc", "a430_t_a5bc", 0x00, "a430 b 6dc", 40, False),
    ("a430_t_a5c0", "a430_t_a5c0", 0x00, "a430 cmp x9,#1", 40, False),
    ("a430_t_a5c8", "a430_t_a5c8", 0x00, "a430 ldrb w8,[x21+0x21]", 40, False),
    ("a430_t_a5cc", "a430_t_a5cc", 0x00, "a430 tbz w8,#0", 40, False),
    ("a430_t_a5d0", "a430_t_a5d0", 0x00, "a430 ldr x8,[x21+0x10]", 40, False),
    ("a430_t_a5d4", "a430_t_a5d4", 0x00, "a430 ldrb w9,[x8+0x17]", 40, False),
    ("a430_t_a5dc", "a430_t_a5dc", 0x00, "a430 ldr x25,[x8+0x28]", 40, False),
    ("a430_t_a5e0", "a430_t_a5e0", 0x00, "a430 cbz x25", 40, False),
    ("a430_t_a5f0", "a430_t_a5f0", 0x00, "a430 ldr x8,[x8+0x50] before blr", 40, False),
    ("a430_t_a6d0", "a430_t_a6d0", 0x00, "a430 cbz x26", 40, False),
    ("a430_t_b8a8", "a430_t_b8a8", 0x00, "a430 tbnz w9,#1 target b8a8", 40, False),
    ("a430_d47c", "a430_d47c", 0x00, "a430 47c zero-init", 40, False),
    ("a430_d490", "a430_d490", 0x00, "a430 ldr x24,[x22+8]", 40, False),
    ("a430_d494", "a430_d494", 0x00, "a430 ldr x8,[x1+0x20]", 40, False),
    ("a430_d4a8", "a430_d4a8", 0x00, "a430 ldr x10,[x1+0x10]", 40, False),
    ("a430_d4ac", "a430_d4ac", 0x00, "a430 ldr x1,[x10+0xd0]", 40, False),
    ("a430_d4b8", "a430_d4b8", 0x00, "a430 cbz x1 branch d0", 40, False),
    ("a430_d4bc", "a430_d4bc", 0x00, "a430 after cbz x1", 40, False),
    ("a430_d524", "a430_d524", 0x00, "a430 ldr s0,[x22+0x40]", 40, False),
    ("a430_d52c", "a430_d52c", 0x00, "a430 ldrh w9,[x22+0x44]", 40, False),
    ("a430_d540", "a430_d540", 0x00, "a430 ldr x0,[x22+8] before bl", 40, False),
    ("a430_entry", "a430_entry", 0x00, "0x18944a430 entry from vt68_special", 40, False),
    ("a430_updatee8", "a430_updatee8", 0x00, "a430 [update+0xe8] vptr load", 40, False),
    ("a430_bl45ce98", "a430_bl45ce98", 0x00, "a430 bl 0x18945ce98", 40, False),
    ("a430_bl437000", "a430_bl437000", 0x00, "a430 bl 0x189437000", 40, False),
    ("a430_bl435f58", "a430_bl435f58", 0x00, "a430 bl 0x189435f58", 40, False),
    ("a430_bl435974", "a430_bl435974", 0x00, "a430 bl 0x189435974", 40, False),
    ("a430_bl436404", "a430_bl436404", 0x00, "a430 bl 0x189436404", 40, False),
    ("a430_flag5a0", "a430_flag5a0", 0x00, "a430 flag branch after 436404", 40, False),
    ("a430_vt50", "a430_vt50", 0x00, "a430 blr [layer vptr+0x50]", 40, False),
    ("a430_vt58", "a430_vt58", 0x00, "a430 blr [self vptr+0x58]", 40, False),
    ("a430_vt58_gate", "a430_vt58_gate", 0x00, "a430 cbz w0 after vt+0x58", 40, False),
    ("a430_vtf0", "a430_vtf0", 0x00, "a430 blr [vptr+0xf0]", 40, False),
    ("a430_vt60", "a430_vt60", 0x00, "a430 blr [vptr+0x60]", 40, False),
    ("a430_vtf0_again", "a430_vtf0_again", 0x00, "a430 second vt+0xf0", 40, False),
    ("a430_vt50_again", "a430_vt50_again", 0x00, "a430 nested vt+0x50", 40, False),
    ("a430_tail_cmp", "a430_tail_cmp", 0x00, "a430 tail cmp x20,x22", 40, False),
    ("a430_tail_bl", "a430_tail_bl", 0x00, "a430 tail bl 0x189436404", 40, False),
    ("a430_canary", "a430_canary", 0x00, "a430 canary compare", 40, False),
    ("a430_ret", "a430_ret", 0x00, "a430 ret", 40, False),
    ("a430_store", "a430_store", 0x00, "a430 result store", 40, False),
    ("vt68_entry", "vt68_entry", 0x00, "vt+0x68 target 0x1894364a4 entry", 40, False),
    ("vt68_layer", "vt68_layer", 0x00, "vt68 [x0+0x10] layer load", 40, False),
    ("vt68_flag3", "vt68_flag3", 0x00, "vt68 tbnz w8,#3 branch", 40, False),
    ("vt68_special", "vt68_special", 0x00, "vt68 bl 0x18944a430", 40, False),
    ("vt68_vptr0e8", "vt68_vptr0e8", 0x00, "vt68 load vptr for +0xe8", 40, False),
    ("vt68_blr0e8", "vt68_blr0e8", 0x00, "vt68 blr [vptr+0xe8]", 40, False),
    ("vt68_tbz9", "vt68_tbz9", 0x00, "vt68 tbz w8,#9", 40, False),
    ("vt68_subcall", "vt68_subcall", 0x00, "vt68 bl 0x189436fb8", 40, False),
    ("vt68_release", "vt68_release", 0x00, "vt68 bl 0x189435b10", 40, False),
    ("vt68_flag1080", "vt68_flag1080", 0x00, "vt68 tst x8,#0x1080", 40, False),
    ("vt68_blr_vt", "vt68_blr_vt", 0x00, "vt68 bl 0x1894393f8", 40, False),
    ("vt68_canary", "vt68_canary", 0x00, "vt68 canary compare", 40, False),
    ("vt68_epi", "vt68_epi", 0x00, "vt68 epilogue restore", 40, False),
    ("vt68_ret", "vt68_ret", 0x00, "vt68 ret", 40, False),
    ("vt68_branch", "vt68_branch", 0x00, "vt68 branch 0x18944e654", 40, False),
    ("vt68_far", "vt68_far", 0x00, "vt68 stack-protector fail", 40, False),
]

PREFERRED = ('backboardd', 'SpringBoard', 'usermanagerd', 'launchd',
             'xpcproxy', 'syncdefaultsd', 'mobileassetd', 'mediaserverd')


class Gdb:
    """Minimal GDB RSP client (ACK mode)."""

    def __init__(self, path):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(5)
        self.sock.connect(str(path))
        self.sock.settimeout(0.01)
        self.buf = b''

    def send(self, payload):
        body = payload.encode()
        self.sock.sendall(b'$' + body + ('#%02x' % (sum(body) & 0xff)).encode())

    def recv_packet(self, wait=1.0):
        deadline = time.time() + wait
        while time.time() < deadline:
            try:
                data = self.sock.recv(4096)
                if data:
                    self.buf += data
            except (socket.timeout, BlockingIOError):
                pass
            while self.buf[:1] in (b'+', b'-'):
                self.buf = self.buf[1:]
            if b'$' in self.buf and b'#' in self.buf:
                start = self.buf.index(b'$')
                end = self.buf.index(b'#', start)
                if len(self.buf) >= end + 3:
                    packet = self.buf[start + 1:end]
                    self.buf = self.buf[end + 3:]
                    try:
                        self.sock.sendall(b'+')
                    except OSError:
                        pass
                    return packet.decode(errors='replace')
            time.sleep(0.01)
        return None

    def command(self, payload, wait=1.0):
        self.send(payload)
        return self.recv_packet(wait)

    def read_mem_hex(self, addr, n):
        return self.command('m%x,%x' % (addr, n), wait=1.0)

    def write_mem_hex(self, addr, data):
        return self.command('M%x,%x:%s' % (addr, len(data), data.hex()),
                            wait=1.0)


def parse_g(packet):
    if not packet or packet.startswith('E'):
        return None
    try:
        raw = bytes.fromhex(packet)
    except ValueError:
        return None

    def x(i):
        return int.from_bytes(raw[i * 8:i * 8 + 8], 'little') if len(raw) >= (i + 1) * 8 else None

    # AArch64 gdbstub order: x0..x30(0..30), sp(31), pc(32), pstate(4B, 33),
    # then 32 x 16B FPSIMD registers starting at byte 268.
    def d(i):
        off = 268 + i * 16
        if len(raw) < off + 8:
            return None
        return struct.unpack('<d', raw[off:off + 8])[0]

    return dict(nbytes=len(raw), x0=x(0), x1=x(1), x2=x(2), x3=x(3),
                x8=x(8), x9=x(9), x10=x(10), x11=x(11), x19=x(19),
                x20=x(20), x21=x(21), x22=x(22), x24=x(24), x25=x(25), x26=x(26),
                x27=x(27), x28=x(28),
                lr=x(30), pc=x(32), d0=d(0), d1=d(1))


def offline_evidence():
    ev = {'functions': {}, 'sites': {}}
    for name, (va, end, sha) in FUNCTIONS.items():
        body = kern_read(va, end - va) if va >= 0xfffffff00000000 else dsc_read(va, end - va)
        digest = hashlib.sha256(body).hexdigest() if body else ''
        ev['functions'][name] = dict(
            unslid_va='0x%x' % va, end='0x%x' % end, length=len(body),
            sha256=digest, expected_sha256=sha, match=(digest == sha),
            prefix16=body[:16].hex() if body else '')
    for site in SITES:
        name, parent, delta, note, cap, ret = site[:6]
        is_kernel = bool(site[6]) if len(site) > 6 else False
        va = FUNCTIONS[parent][0] + delta
        word = kern_read(va, 4) if is_kernel else dsc_read(va, 4)
        ev['sites'][name] = dict(parent=parent, delta='0x%x' % delta, note=note,
                                 max_hits=cap, capture_return=ret,
                                 unslid_va='0x%x' % va,
                                 first_word=word.hex() if word else None)
    ev['all_functions_match'] = all(x['match'] for x in ev['functions'].values())
    return ev


def allproc_candidates():
    found = []
    for path in ('/tmp/kernel.syms.new', '/tmp/kernel.syms'):
        try:
            for line in Path(path).read_text().splitlines():
                parts = line.split()
                if (len(parts) >= 3 and parts[2] == '_allproc') or \
                   (len(parts) == 2 and parts[1] == '_allproc'):
                    v = int(parts[0], 16)
                    if v not in found:
                        found.append(v)
        except (OSError, ValueError):
            pass
    out = []
    for a in found:
        for d in (0, 0x8, -0x8, 0x10, -0x10, 0x18, -0x18, 0x20, -0x20,
                  0x28, -0x28, 0x30, -0x30, 0x38, -0x38, 0x40, -0x40):
            v = a + d
            if v not in out:
                out.append(v)
    return out


def pick_allproc(f, off, candidates):
    for addr in candidates:
        try:
            ents = list(U.walk(f, addr, off))
        except Exception:
            continue
        if any(e['name'] == 'launchd' and e['pid'] == 1 for e in ents):
            return addr, ents
    return None, []


def find_slide(f, entries, off):
    ordered = sorted(entries,
                     key=lambda e: (PREFERRED.index(e['name'])
                                    if e['name'] in PREFERRED else 99,
                                    e['pid']))
    # Only dyld-shared-cache clients expose the DSC slide.  A process such as
    # apfs_boot_util can return a plausible but unrelated value; installing
    # breakpoints with it arms 33/33 sites but yields a guaranteed false zero.
    # Vote over known DSC clients and require agreement before arming.
    votes = {}
    names = {}
    for e in ordered[:10]:
        if e['name'] not in PREFERRED:
            continue
        sl = A.read_slide_for(f, int(e['address'], 16), off, {})
        if sl and sl['slide']:
            votes[sl['slide']] = votes.get(sl['slide'], 0) + 1
            names.setdefault(sl['slide'], e['name'])
    if not votes:
        return None, None
    best = max(votes, key=lambda k: (votes[k], k in ('launchd', 'backboardd')))
    return best, names[best]



# --- §89.420 submit_chain: CA Metal draw/commit decision chain (2026-12-07) ---
# Addresses from full symaddr dump + a2s double-check (QuartzCore __TEXT.__text).
# Hashes are sha256 of the DSC function body [start, next_symbol), via dsc_read.
SUBMIT_CHAIN_FUNCTIONS = {
    'metal_draw':       (0x18942bb44, 0x18942e650,
                         '568200f36bb01ecd8efc438b2a214292dfc26a6c194f33711258562a58a6dd63'),
    'copy_callbacks':   (0x1894a88b8, 0x1894a8994,
                         '01abbc752e6a7e6a04b141f3fceb5f1f3b51997edc4c2fc1e3f509fb7f8ad817'),
    'render_display':   (0x1894c60e0, 0x1894c6420,
                         '33dcc0cbda369b002c2c669a2c55518761bbf3623901064ac182b529fb5f74ba'),
    'apply_streams':    (0x1894bc0d4, 0x1894bc248,
                         '9a6f6e26e34018f7c7b8d81d0277fc6b54d16fc692158d36c0de2be10ee7ec2c'),
    # anchor already verified in ca_gate rounds
    'server_render':    (0x18951dde0, 0x189521cfc,
                         '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'iomfb_fb_swap':    (0x1895059d4, 0x189505a6c,
                         '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
SUBMIT_CHAIN_SITES = [
    ('server_render',   'server_render',   0x00, 'CA::WindowServer::Server::render_for_time (anchor)', 6, True),
    ('apply_streams',   'apply_streams',   0x00, 'CA::Render::Context::apply_streams', 6, True),
    ('render_display',  'render_display',  0x00, 'CA::WindowServer::Display::render_display', 6, True),
    ('metal_draw',      'metal_draw',      0x00, 'CA::OGL::MetalContext::draw (MTLPrimitiveType)', 8, True),
    ('copy_callbacks',  'copy_callbacks',  0x00, 'CA::OGL::MetalContext::copy_submitted_callbacks', 6, True),
    ('iomfb_fb_swap',   'iomfb_fb_swap',   0x00, 'IOMFBDisplay::fb_swap_set_layer (anchor)', 6, False),
]



# --- §89.422 render_gap: fill the render_update layer skipped by submit_chain (2026-12-07) ---
# Hashes are sha256 of the DSC function body via dsc_read (calc_gap_hashes.py).
RENDER_GAP_FUNCTIONS = {
    'server_render':   (0x18951dde0, 0x189521cfc,
                        '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'apply_streams':   (0x1894bc0d4, 0x1894bc248,
                        '9a6f6e26e34018f7c7b8d81d0277fc6b54d16fc692158d36c0de2be10ee7ec2c'),
    'produce_surface': (0x1896eb188, 0x1896eb53c,
                        '665ffa4de872c29e0bc1bacf122118d1a4837945508fc652e388292680098032'),
    'accel_update':    (0x1894c5eb0, 0x1894c5f5c,
                        'b63dc0ec6492a9e1a7343f91bc7bae0f3a710ce2c2b13081931a7c4a646e745f'),
    'virt_update':     (0x1895bcab0, 0x1895bcb7c,
                        'dbf737457e796d77ae01ebbd9c6869b331dec730283b7d40ea32635beb3cacf0'),
    'server_update':   (0x1896a8720, 0x1896a8774,
                        '196507f07cf70429cc3f6d03ccafb16817927b36e50817569c34897139e8918f'),
    'render_display':  (0x1894c60e0, 0x1894c6420,
                        '33dcc0cbda369b002c2c669a2c55518761bbf3623901064ac182b529fb5f74ba'),
    'metal_draw':      (0x18942bb44, 0x18942e650,
                        '568200f36bb01ecd8efc438b2a214292dfc26a6c194f33711258562a58a6dd63'),
    'iomfb_fb_swap':   (0x1895059d4, 0x189505a6c,
                        '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
RENDER_GAP_SITES = [
    ('server_render',   'server_render',   0x00, 'render_for_time (anchor)', 6, True),
    ('apply_streams',   'apply_streams',   0x00, 'Context::apply_streams', 6, True),
    ('produce_surface', 'produce_surface', 0x00, 'ContentStream::produce_surface', 8, True),
    ('accel_update',    'accel_update',    0x00, 'AccelServer::render_update', 6, True),
    ('virt_update',     'virt_update',     0x00, 'VirtualServer::render_update', 6, True),
    ('server_update',   'server_update',   0x00, 'Server::render_update', 6, True),
    ('render_display',  'render_display',  0x00, 'Display::render_display', 6, True),
    ('metal_draw',      'metal_draw',      0x00, 'MetalContext::draw', 8, True),
    ('iomfb_fb_swap',   'iomfb_fb_swap',   0x00, 'IOMFBDisplay::fb_swap (anchor)', 6, False),
]



# --- §89.425 produce_gate: direct-hit the [Update+0x180] predicate (2026-12-07) ---
# Intra-function sites use parent=server_render with delta = VA - 0x18951dde0.
# Function bodies reuse already-verified hashes (no new function bodies).
PRODUCE_GATE_FUNCTIONS = {
    'server_render':   (0x18951dde0, 0x189521cfc,
                        '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'produce_surface': (0x1896eb188, 0x1896eb53c,
                        '665ffa4de872c29e0bc1bacf122118d1a4837945508fc652e388292680098032'),
    'iomfb_fb_swap':   (0x1895059d4, 0x189505a6c,
                        '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
PRODUCE_GATE_SITES = [
    ('server_render',  'server_render',  0x00,   'render_for_time (anchor)', 6, True),
    ('ps_pred_ldr',    'server_render',  0x1b78, 'ldr w8,[x23,#0x180] @0x18951f958', 24, False),
    ('ps_pred_cbz',    'server_render',  0x1b7c, 'cbz w8 @0x18951f95c', 24, False),
    ('ps_call_site',   'server_render',  0x1c04, 'bl produce_surface @0x18951f9e4', 24, False),
    ('ps_skip_tgt',    'server_render',  0x1c14, 'skip target @0x18951f9f4', 24, False),
    ('produce_surface','produce_surface',0x00,   'ContentStream::produce_surface', 12, True),
    ('iomfb_fb_swap',  'iomfb_fb_swap',  0x00,   'IOMFBDisplay::fb_swap (anchor)', 6, False),
]



# --- §89.427 delta_control: positive control for intra-function Z0 sites ---
DELTA_CONTROL_FUNCTIONS = {
    'server_render': (0x18951dde0, 0x189521cfc,
                      '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'iomfb_fb_swap': (0x1895059d4, 0x189505a6c,
                      '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
DELTA_CONTROL_SITES = [
    ('sr_entry',    'server_render', 0x00, 'render_for_time entry (known 24 hits)', 6, True),
    ('sr_prologue', 'server_render', 0x48, 'mov x23,x4 @0x18951de28 (mandatory)', 24, False),
    ('iomfb_fb_swap','iomfb_fb_swap', 0x00, 'anchor', 6, False),
]



# --- §89.429 flow_trace: milestone bisection inside render_for_time ---
FLOW_TRACE_FUNCTIONS = {
    'server_render': (0x18951dde0, 0x189521cfc,
                      '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'iomfb_fb_swap': (0x1895059d4, 0x189505a6c,
                      '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
FLOW_TRACE_SITES = [
    ('m0_prologue', 'server_render', 0x48,   'mov x23,x4 @+0x48 (known hit)', 24, False),
    ('m1_df1c',     'server_render', 0x13c,  'b tail @+0x13c', 24, False),
    ('m2_e150',     'server_render', 0x370,  'b.ne tail @+0x370', 24, False),
    ('m3_e910',     'server_render', 0xb30,  'b.ne @+0xb30', 24, False),
    ('m4_f330',     'server_render', 0x1550, 'movi @+0x1550', 24, False),
    ('m5_f3d0',     'server_render', 0x15f0, 'b @+0x15f0', 24, False),
    ('m6_f958',     'server_render', 0x1b78, 'ldr w8,[x23+180] predicate @+0x1b78', 24, False),
    ('iomfb_fb_swap','iomfb_fb_swap',0x00,   'anchor', 6, False),
]



# --- §89.432 fork_gate: read the two mutually-exclusive path forks (2026-12-07) ---
# Intra-function sites use parent=server_render with delta = VA - 0x18951dde0.
# Function bodies reuse already-verified hashes (no new function bodies).
FORK_GATE_FUNCTIONS = {
    'server_render': (0x18951dde0, 0x189521cfc,
                      '94cae733f1ee23252d773b75d701077f85c07417b7647da214f208e7d09cec4a'),
    'iomfb_fb_swap': (0x1895059d4, 0x189505a6c,
                      '5528f790521954d2f5eabf8a61644f409854090af19245ae45c63804ff8eff13'),
}
FORK_GATE_SITES = [
    ('fork_130',       'server_render', 0x530,  'ldr w8,[x19,#0x130];tbnz @0x18951e310', 24, False),
    ('fork_3d0',       'server_render', 0x5f4,  'ldr x8,[x19,#0x3d0];cbz @0x18951e3d4', 24, False),
    ('m4_early',       'server_render', 0x1550, 'early-exit path entry @0x18951f330', 24, False),
    ('m6_pred',        'server_render', 0x1b78, 'ldr w8,[x23,#0x180] @0x18951f958', 24, False),
    ('ps_call',        'server_render', 0x1c04, 'bl produce_surface @0x18951f9e4', 24, False),
    ('iomfb_fb_swap',  'iomfb_fb_swap', 0x00,   'IOMFBDisplay::fb_swap (anchor)', 6, False),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--profile', choices=('fork_gate', 'flow_trace', 'delta_control', 'produce_gate', 'render_gap', 'submit_chain', 'h1a8trace', 'ca_gate', 'render_exit', 'render_cond', 'trace', 'render_branch', 'clone_probe', 'update_probe', 'skylight', 'handoff', 'nextupd', 'predtrace', 'afterpred', 'sel3probe', 'sel3kern', 'postcore', 'iombfflow', 'privcheck', 'sel3ent', 'gfxent', 'iosurface'), default='ca_gate')
    ap.add_argument('--esp', default='$BUILD_ROOT/qemu/run/esp-m19obs2')
    ap.add_argument('--host-script', default=HOST_SCRIPT,
                    help='host-side protocol script (default: QM_OPEN stub; '
                         'wire stub enables op 1..26 histogram)')
    ap.add_argument('--wait', type=int, default=1200)
    ap.add_argument('--period', type=int, default=10)
    ap.add_argument('--admission-timeout', type=int, default=900,
                    help='abort early if EXECOK backboardd has not appeared in '
                         'serial.log by this many seconds; such a round is '
                         'startup-not-ready, not a path negative')
    ap.add_argument('--admission-token', default='EXECOK backboardd',
                    help='serial token proving guest startup reached backboardd')
    ap.add_argument('--arm-procs', type=int, default=2)
    ap.add_argument('--max-total', type=int, default=100)
    ap.add_argument('--cap-scale', type=int, default=1,
                    help='multiply every site cap by N for long runs')
    ap.add_argument('--fix-flag', action='store_true',
                    help='A/B experiment: at x23_v138, set [display+0x24b] bit4 '
                         'via gdbstub M packet before continuing. Read-only '
                         'otherwise; never touches kernel/ESP/addon.')
    ap.add_argument('--fix-latch', action='store_true',
                    help='A/B experiment: at pred_entry, set [display+0x6bee] '
                         'to 1 so the vt+0x138 predicate returns 0 and tbnz '
                         'does NOT skip the Update handoff block.')
    ap.add_argument('--watch-upd-vector', action='store_true',
                    help='Diagnostic only (h1a8trace): at upd_ctor_done, arm a '
                         'Z2 write watchpoint on [Update+0x1c8] (8 bytes) to '
                         'catch whoever fills the surface/layer vector. '
                         'Watchpoint stops are logged as unknown_stops with pc; '
                         'no guest memory/kernel/ESP/host is modified.')
    ap.add_argument('--fix-surf', action='store_true',
                    help='A/B only: patch our OKCAP(174) body from mov x0,#0 '
                         'to mov x0,#1 in kernel text, to test whether sel=3 '
                         'only needs a nonzero has-surface flag.')
    ap.add_argument('--clear-gate', action='store_true',
                    help='A/B only: at pred_entry CLEAR [display+0x24b] bit4. '
                         '0x18952288c does `ldrb w8,[x0,#0x24b]; tbnz w8,#4` '
                         '-> bit4==0 returns w0=0 immediately, so the caller '
                         'tbnz w0,#0 does NOT skip the Update handoff. The '
                         'older --fix-flag SET this bit and went the wrong way.')
    ap.add_argument('--fix-ent', action='store_true',
                    help='A/B only: patch the static-hypothesis entitlement '
                         'guard at 0xfffffff00577938c from tbnz to b. That '
                         'address saw ZERO hits in gfxent and is RETRACTED.')
    ap.add_argument('--fix-gfxent', action='store_true',
                    help='A/B only: patch IOMFB opaque242 at 0xfffffff00578b400 '
                         'from `tbnz w0,#0,0x5778b420` to `b 0x5778b420`, so a '
                         'false "allow-explicit-graphics-priority" entitlement '
                         'does not select the 0xe00002c1 error. Runtime only.')
    ap.add_argument('--fix-copy1618', action='store_true',
                    help='A/B only: at op242_entry, copy [display+0x1608] '
                         '(the family-built container) into [display+0x1618] '
                         '(the field opaque242 gate-1 actually reads). Runtime '
                         'only, never persisted. Tests whether the remaining '
                         'sel=3 wall is just a wrong-field container.')
    ap.add_argument('--fix-copy1600', action='store_true',
                    help='A/B only: at op242_entry, copy [display+0x1600] '
                         '(the surface passed as createSurface arg-1, verified '
                         'valid because it did not crash) into [display+0x1618] '
                         '(the container opaque242 passes as arg-2). Tests the '
                         'correct-source hypothesis after copy1618 proved '
                         '+0x1608 is not an IOSurface. Runtime only.')
    ap.add_argument('--fix-state178', action='store_true',
                    help='A/B only: after copy1600, if the surface object at '
                         '[display+0x1600] has [surface+0x178]==0, write a '
                         'known-writable address (display+0x1700) there, so the '
                         'IOSurface state refcount accessor 0x4b9f758 (ldxr/stxr '
                         'on [state+0x18]) does not abort. Tests whether the '
                         'missing +0x178 state pointer is the ONLY blocker. '
                         'Runtime only, never persisted.')
    args = ap.parse_args()

    if args.profile == 'render_exit':
        FUNCTIONS.clear()
        FUNCTIONS.update(RENDER_EXIT_FUNCTIONS)
        SITES[:] = RENDER_EXIT_SITES
        run_prefix, report_name = 'probe-render-exit-', 'render_exit.json'
    elif args.profile == 'render_cond':
        FUNCTIONS.clear()
        FUNCTIONS.update(RENDER_COND_FUNCTIONS)
        SITES[:] = RENDER_COND_SITES
        run_prefix, report_name = 'probe-render-cond-', 'render_cond.json'
    elif args.profile == 'trace':
        FUNCTIONS.clear()
        FUNCTIONS.update(TRACE_FUNCTIONS)
        SITES[:] = TRACE_SITES
        run_prefix, report_name = 'probe-pctrace-', 'pctrace.json'
    elif args.profile == 'render_branch':
        FUNCTIONS.clear()
        FUNCTIONS.update(RENDER_BRANCH_FUNCTIONS)
        SITES[:] = RENDER_BRANCH_SITES
        run_prefix, report_name = 'probe-render-branch-', 'render_branch.json'
    elif args.profile == 'clone_probe':
        FUNCTIONS.clear()
        FUNCTIONS.update(CLONE_PROBE_FUNCTIONS)
        SITES[:] = CLONE_PROBE_SITES
        run_prefix, report_name = 'probe-clone-', 'clone_probe.json'
    elif args.profile == 'update_probe':
        FUNCTIONS.clear()
        FUNCTIONS.update(UPDATE_PROBE_FUNCTIONS)
        SITES[:] = UPDATE_PROBE_SITES
        run_prefix, report_name = 'probe-update-', 'update_probe.json'
    elif args.profile == 'skylight':
        FUNCTIONS.clear()
        FUNCTIONS.update(SKYLIGHT_FUNCTIONS)
        SITES[:] = SKYLIGHT_SITES
        run_prefix, report_name = 'probe-skylight-', 'skylight.json'
    elif args.profile == 'handoff':
        FUNCTIONS.clear()
        FUNCTIONS.update(HANDOFF_FUNCTIONS)
        SITES[:] = HANDOFF_SITES
        run_prefix, report_name = 'probe-handoff-', 'handoff.json'
    elif args.profile == 'nextupd':
        FUNCTIONS.clear()
        FUNCTIONS.update(NEXTUPD_FUNCTIONS)
        SITES[:] = NEXTUPD_SITES
        run_prefix, report_name = 'probe-nextupd-', 'nextupd.json'
    elif args.profile == 'predtrace':
        FUNCTIONS.clear()
        FUNCTIONS.update(PREDTRACE_FUNCTIONS)
        SITES[:] = PREDTRACE_SITES
        run_prefix, report_name = 'probe-predtrace-', 'predtrace.json'
    elif args.profile == 'afterpred':
        FUNCTIONS.clear()
        FUNCTIONS.update(AFTERPRED_FUNCTIONS)
        SITES[:] = AFTERPRED_SITES
        run_prefix, report_name = 'probe-afterpred-', 'afterpred.json'
    elif args.profile == 'sel3probe':
        FUNCTIONS.clear()
        FUNCTIONS.update(SEL3_FUNCTIONS)
        SITES[:] = SEL3_SITES
        run_prefix, report_name = 'probe-sel3probe-', 'sel3probe.json'
    elif args.profile == 'sel3kern':
        FUNCTIONS.clear()
        FUNCTIONS.update(KERNSEL_FUNCTIONS)
        SITES[:] = KERNSEL_SITES
        run_prefix, report_name = 'probe-sel3kern-', 'sel3kern.json'
    elif args.profile == 'privcheck':
        FUNCTIONS.clear()
        FUNCTIONS.update(PRIV_FUNCTIONS)
        SITES[:] = PRIV_SITES
        run_prefix, report_name = 'probe-privcheck-', 'privcheck.json'
    elif args.profile == 'sel3ent':
        FUNCTIONS.clear()
        FUNCTIONS.update(ENT_FUNCTIONS)
        SITES[:] = ENT_SITES
        run_prefix, report_name = 'probe-sel3ent-', 'sel3ent.json'
    elif args.profile == 'gfxent':
        FUNCTIONS.clear()
        FUNCTIONS.update(GFXENT_FUNCTIONS)
        SITES[:] = GFXENT_SITES
        run_prefix, report_name = 'probe-gfxent-', 'gfxent.json'
    elif args.profile == 'iosurface':
        FUNCTIONS.clear()
        FUNCTIONS.update(IOSURFACE_FUNCTIONS)
        SITES[:] = IOSURFACE_SITES
        run_prefix, report_name = 'probe-iosurface-', 'iosurface.json'
    elif args.profile == 'iombfflow':
        FUNCTIONS.clear()
        FUNCTIONS.update(IOMBFFLOW_FUNCTIONS)
        SITES[:] = IOMBFFLOW_SITES
        run_prefix, report_name = 'probe-iombfflow-', 'iombfflow.json'
    elif args.profile == 'postcore':
        FUNCTIONS.clear()
        FUNCTIONS.update(POSTCORE_FUNCTIONS)
        SITES[:] = POSTCORE_SITES
        run_prefix, report_name = 'probe-postcore-', 'postcore.json'
    elif args.profile == 'h1a8trace':
        FUNCTIONS.clear()
        FUNCTIONS.update(H1A8_FUNCTIONS)
        SITES[:] = H1A8_SITES
        run_prefix, report_name = 'probe-h1a8trace-', 'h1a8trace.json'
    elif args.profile == 'submit_chain':
        FUNCTIONS.clear()
        FUNCTIONS.update(SUBMIT_CHAIN_FUNCTIONS)
        SITES[:] = SUBMIT_CHAIN_SITES
        run_prefix, report_name = 'probe-submit-chain-', 'submit_chain.json'
    elif args.profile == 'render_gap':
        FUNCTIONS.clear()
        FUNCTIONS.update(RENDER_GAP_FUNCTIONS)
        SITES[:] = RENDER_GAP_SITES
        run_prefix, report_name = 'probe-render-gap-', 'render_gap.json'
    elif args.profile == 'produce_gate':
        FUNCTIONS.clear()
        FUNCTIONS.update(PRODUCE_GATE_FUNCTIONS)
        SITES[:] = PRODUCE_GATE_SITES
        run_prefix, report_name = 'probe-produce-gate-', 'produce_gate.json'
    elif args.profile == 'delta_control':
        FUNCTIONS.clear()
        FUNCTIONS.update(DELTA_CONTROL_FUNCTIONS)
        SITES[:] = DELTA_CONTROL_SITES
        run_prefix, report_name = 'probe-delta-control-', 'delta_control.json'
    elif args.profile == 'flow_trace':
        FUNCTIONS.clear()
        FUNCTIONS.update(FLOW_TRACE_FUNCTIONS)
        SITES[:] = FLOW_TRACE_SITES
        run_prefix, report_name = 'probe-flow-trace-', 'flow_trace.json'
    elif args.profile == 'fork_gate':
        FUNCTIONS.clear()
        FUNCTIONS.update(FORK_GATE_FUNCTIONS)
        SITES[:] = FORK_GATE_SITES
        run_prefix, report_name = 'probe-fork-gate-', 'fork_gate.json'
    else:
        run_prefix, report_name = 'probe-ca-gate-', 'ca_gate.json'

    if args.cap_scale != 1:
        SITES[:] = [(n, p, d, note, cap * args.cap_scale, ret) + tuple(s[6:])
                    for s in SITES
                    for (n, p, d, note, cap, ret) in [s[:6]]]
        print('CAP-SCALE x%d -> max per site %d' % (
            args.cap_scale, max(s[4] for s in SITES)), flush=True)

    ev = offline_evidence()
    print('OFFLINE: all %d function bodies match = %s' % (
        len(ev['functions']), ev['all_functions_match']), flush=True)
    if not ev['all_functions_match']:
        for n, x in ev['functions'].items():
            if not x['match']:
                print('  MISMATCH %-22s %s' % (n, x['unslid_va']), flush=True)
        print('ABORT: offline byte verification failed', flush=True)
        return 2

    off = U.load_offsets()
    cands = allproc_candidates()
    out = P.WORK / 'run' / (run_prefix + time.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(parents=True)
    tmp = Path(tempfile.mkdtemp(prefix='probe-ca-gate-'))
    varsfd = tmp / 'vars.fd'
    varsfd.write_bytes(b'\0' * P.FIRMWARE.stat().st_size)
    qmp_path, gdb_path = tmp / 'qmp.sock', tmp / 'gdb.sock'
    shared = out / 'shared.bin'
    with shared.open('wb') as handle:
        handle.truncate(S.WINDOW_SIZE)

    cmd = S.make_cmd(args.esp, varsfd, qmp_path, out, 'cortex-a710', shared)
    cmd += ['-gdb', 'unix:%s,server=on,wait=off' % gdb_path]
    (out / 'command.txt').write_text(' '.join(str(x) for x in cmd) + '\n')
    print('launching QEMU -> %s' % out, flush=True)
    proc = subprocess.Popen(cmd, stdout=open(out / 'qemu.log', 'w'),
                            stderr=subprocess.STDOUT)
    # A Unix socket file appearing is NOT the same as a listener accepting
    # connections: QEMU binds the path before it starts serving, and under TCG
    # load that gap cost two whole rounds (ConnectionReset / FileNotFound at
    # s.connect). Retry the connect itself until it succeeds, bail out if QEMU
    # dies, instead of trusting path.exists() + a fixed 2s sleep.
    s = None
    for _ in range(120):
        if proc.poll() is not None:
            print('QEMU exited before QMP connect:\n%s'
                  % (out / 'qemu.log').read_text()[:1200], flush=True)
            return 1
        if qmp_path.exists():
            candidate = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                candidate.connect(str(qmp_path))
                s = candidate
                print('QMP connected after wait', flush=True)
                break
            except (FileNotFoundError, ConnectionRefusedError,
                    ConnectionResetError):
                candidate.close()
        time.sleep(0.5)
    if s is None:
        print('QMP never accepted a connection; aborting round '
              '(not a guest path result)', flush=True)
        proc.terminate()
        return 1

    # Native host renderers are ELF executables; Python hosts need sys.executable.
    import os as _os
    _native = _os.access(args.host_script, _os.X_OK) and not args.host_script.endswith('.py')
    host_cmd = ([args.host_script] if _native else [sys.executable, args.host_script]) + [
                '--window', str(shared),
                '--slot', '0', '--seconds', str(args.wait + 30),
                '--report', str(out / 'host_report.json')]
    host = subprocess.Popen(host_cmd, stdout=open(out / 'host.log', 'w'),
                            stderr=subprocess.STDOUT)

    f = s.makefile('rwb', buffering=0)
    f.readline()
    f.write((json.dumps({'execute': 'qmp_capabilities'}) + '\n').encode())
    f.readline()

    gdb = None
    armed = None
    site_state = {}
    ret_state = {}
    entry_addr = {}
    hits, ret_hits, unknown_stops, samples = [], [], [], []
    kern_hits = []
    # surface19: remember the Update VA seen at nu_entry so we can re-read its
    # vector AFTER prepare_layers returns (nu_after_build).  nu_entry x1 is the
    # Update object (matches upd_ctor_done x0, surface18 0x170020290).
    captured_upd = {'ptr': None}
    # surface21: Z2 watchpoint on [Update+0x1c8] armed once at upd_ctor_done.
    watch_armed = {'addr': None, 'ok': False, 'hits': 0, 'removed': False}
    pc_traces = []
    flag_fixes = []
    latch_fixes = []
    gate_clears = []
    ent_patches = []
    pred_traces = []
    step_overs = 0
    slide = None
    slide_process = None
    base = None
    t0 = time.time()
    next_sample = 0.0
    admission_seen = False
    admission_at = None
    admission_fail = False

    while time.time() - t0 < args.wait and proc.poll() is None:
        now = time.time() - t0

        if gdb is not None:
            packet = gdb.recv_packet(wait=0.01)
            if packet and packet.startswith(('T', 'S')):
                g_raw = gdb.command('g', wait=1.0)
                regs = parse_g(g_raw)
                pc = regs['pc'] if regs else None
                matched = None
                ret_matched = None
                if pc is not None:
                    for name, st in site_state.items():
                        if st['runtime_va'] == pc:
                            matched = name
                            break
                    if matched is None:
                        for addr, rst in ret_state.items():
                            if addr == pc:
                                ret_matched = rst
                                break
                row = dict(t=round(now, 1), stop=packet[:120], site=matched,
                           ret_for=ret_matched['sites'] if ret_matched else None,
                           pc=('0x%x' % pc) if pc is not None else None,
                           x0=('0x%x' % regs['x0']) if regs and regs['x0'] is not None else None,
                           x1=('0x%x' % regs['x1']) if regs and regs['x1'] is not None else None,
                           x2=('0x%x' % regs['x2']) if regs and regs['x2'] is not None else None,
                           x3=('0x%x' % regs['x3']) if regs and regs['x3'] is not None else None,
                           x8=('0x%x' % regs['x8']) if regs and regs['x8'] is not None else None,
                           x9=('0x%x' % regs['x9']) if regs and regs['x9'] is not None else None,
                           x19=('0x%x' % regs['x19']) if regs and regs.get('x19') is not None else None,
                           x20=('0x%x' % regs['x20']) if regs and regs.get('x20') is not None else None,
                           x21=('0x%x' % regs['x21']) if regs and regs.get('x21') is not None else None,
                           x24=('0x%x' % regs['x24']) if regs and regs.get('x24') is not None else None,
                           x25=('0x%x' % regs['x25']) if regs and regs.get('x25') is not None else None,
                           x26=('0x%x' % regs['x26']) if regs and regs.get('x26') is not None else None,
                           x27=('0x%x' % regs['x27']) if regs and regs['x27'] is not None else None,
                           x28=('0x%x' % regs['x28']) if regs and regs.get('x28') is not None else None,
                           d0=regs['d0'] if regs else None,
                           d1=regs['d1'] if regs else None,
                           lr=('0x%x' % regs['lr']) if regs and regs['lr'] is not None else None,
                           g_len=(len(g_raw) if g_raw else 0))
                # surface21-fix: a Z2 watchpoint stop carries 'watch:' in the T05
                # packet.  Remove the watchpoint immediately (otherwise the same
                # write retraps forever), record PC + written value once, then let
                # the normal unknown-stop single-step/c continue handle resumption.
                if args.watch_upd_vector and 'watch:' in packet and watch_armed['addr']:
                    wa = watch_armed['addr']
                    gdb.command('z2,%x,8' % wa, wait=1.0)
                    watch_armed['removed'] = True
                    watch_armed['hits'] += 1
                    if watch_armed['hits'] <= 8:
                        row['watch_hit'] = {
                            'pc': ('0x%x' % pc) if pc is not None else None,
                            'unslid': ('0x%x' % (pc - slide)) if (pc is not None and slide) else None,
                            'addr': '0x%x' % wa,
                            'val_after': gdb.read_mem_hex(wa, 8),
                            'x0': row['x0'], 'x1': row['x1'],
                            't': row['t'],
                        }
                        print('WATCH HIT #%d pc=%s unslid=%s val=%s x0=%s x1=%s'
                              % (watch_armed['hits'], row['watch_hit']['pc'],
                                 row['watch_hit']['unslid'],
                                 row['watch_hit']['val_after'],
                                 row['x0'], row['x1']), flush=True)
                if args.profile in ('privcheck', 'sel3ent', 'gfxent', 'iosurface', 'h1a8trace') and matched:
                    fields = dict(site=matched)
                    if matched == 'chp_entry':
                        if regs and regs.get('x1'):
                            raw = gdb.read_mem_hex(regs['x1'], 24)
                            fields['priv_name'] = ' '.join(
                                raw[i:i + 2] for i in range(0, len(raw or ''), 2))
                        fields['chp_task'] = row.get('x0')
                    elif matched == 'chp_gpu_test':
                        fields['gpu_denied_w0'] = row.get('x0')
                    elif matched == 'chp_ret':
                        fields['chp_ret_w0'] = row.get('x0')
                    elif matched == 'k_ent_call':
                        # x0 = entitlement cstring, x1 = task/client object.
                        fields['ent_task'] = row.get('x1')
                        if regs and regs.get('x0'):
                            raw = gdb.read_mem_hex(regs['x0'], 64)
                            fields['ent_name'] = ' '.join(
                                raw[i:i + 2] for i in range(0, len(raw or ''), 2))
                    elif matched == 'k_ent_result':
                        fields['ent_w0'] = row.get('x0')
                    elif matched == 'k_ent_error':
                        fields['err_w8'] = row.get('x8')
                    elif matched == 'sel3_disp':
                        fields['args'] = row.get('x2')
                    elif matched == 'sel3_handler':
                        fields['client'] = row.get('x0')
                    elif matched == 'op242_entry':
                        fields['display'] = row.get('x0')
                        fields['task'] = row.get('x1')
                        # Read the four opaque242 gate fields off the display
                        # object (self=x0): +0x1600 surface, +0x1608 (opaque174
                        # container), +0x1618 (opaque242 container), +0x189a
                        # byte flag (gate 2).  Pure read-only A/B evidence.
                        if regs and regs.get('x0'):
                            self_va = regs['x0']
                            for off, key in ((0x1600, 'f1600'),
                                             (0x1608, 'f1608'),
                                             (0x1618, 'f1618'),
                                             (0x1620, 'f1620')):
                                raw = gdb.read_mem_hex(self_va + off, 8)
                                if raw:
                                    # GDB 'm' returns little-endian byte stream;
                                    # reverse byte order before int() to get VA.
                                    bs = bytes.fromhex(raw)
                                    fields[key] = '0x%x' % int.from_bytes(
                                        bs, 'little')
                            rawb = gdb.read_mem_hex(self_va + 0x189a, 1)
                            if rawb:
                                fields['f189a'] = '0x%x' % int(rawb, 16)
                            # Root candidate fields (read-only, kernel context).
                            # Factory 0x4bafd90 tests [root+0x120] bit14 and uses
                            # [root+0xe0], [root+0xf0], [root+0x100], [root+0x108].
                            # Two candidates: the raw global-slot address and the
                            # pointer stored in it.  Only dereference plausible VA.
                            rawg = gdb.read_mem_hex(0xfffffff006aeac90, 8)
                            if rawg and not str(rawg).startswith('E'):
                                gv = int.from_bytes(bytes.fromhex(rawg), 'little')
                                fields['global_slot'] = '0x%x' % gv
                                if 0xfffffff000000000 <= gv < 0xffffffffffffffff:
                                    for off in (0xe0, 0xf0, 0x100, 0x108, 0x120):
                                        rr = gdb.read_mem_hex(gv + off, 8)
                                        if rr and not str(rr).startswith('E'):
                                            fields['cand_ptr_%x' % off] = '0x%x' % int.from_bytes(bytes.fromhex(rr), 'little')
                            for off in (0xe0, 0xf0, 0x100, 0x108, 0x120):
                                rr = gdb.read_mem_hex(0xfffffff006aeac90 + off, 8)
                                if rr and not str(rr).startswith('E'):
                                    fields['cand_slot_%x' % off] = '0x%x' % int.from_bytes(bytes.fromhex(rr), 'little')
                            if args.fix_copy1618:
                                # copy 8 bytes [self+0x1608] -> [self+0x1618]
                                src = gdb.read_mem_hex(self_va + 0x1608, 8)
                                dst_old = gdb.read_mem_hex(self_va + 0x1618, 8)
                                if src and not ('E' in str(src)[:1]):
                                    bs = bytes.fromhex(src)
                                    wr = gdb.write_mem_hex(self_va + 0x1618, bs)
                                    after = gdb.read_mem_hex(self_va + 0x1618, 8)
                                    fields['copy1618'] = ('src=%s old=%s -> %s '
                                                          'verify=%s' % (
                                                              src, dst_old, wr,
                                                              after))
                                    print('COPY1618 %s' % fields['copy1618'],
                                          flush=True)
                            if args.fix_copy1600:
                                # copy 8 bytes [self+0x1600] (surface, the
                                # createSurface arg-1 that did not crash) into
                                # [self+0x1618] (container arg-2). Raw byte copy:
                                # GDB m returns the exact in-memory bytes.
                                src = gdb.read_mem_hex(self_va + 0x1600, 8)
                                dst_old = gdb.read_mem_hex(self_va + 0x1618, 8)
                                if src and not str(src).startswith('E'):
                                    bs = bytes.fromhex(src)
                                    wr = gdb.write_mem_hex(self_va + 0x1618, bs)
                                    after = gdb.read_mem_hex(self_va + 0x1618, 8)
                                    fields['copy1600'] = ('src=%s old=%s -> %s '
                                                          'verify=%s' % (
                                                              src, dst_old, wr,
                                                              after))
                                    print('COPY1600 %s' % fields['copy1600'],
                                          flush=True)
                            if args.fix_state178:
                                # surface object VA = [display+0x1600], little
                                # endian.  Its +0x178 state ptr is 0 in the fake
                                # IOSurface; point it at display+0x1700 (inside
                                # the 0x18a0-byte object, known writable) so the
                                # refcount accessor can ldxr/stxr [state+0x18].
                                sraw = gdb.read_mem_hex(self_va + 0x1600, 8)
                                if sraw and not str(sraw).startswith('E'):
                                    surf = int.from_bytes(bytes.fromhex(sraw),
                                                          'little')
                                    st_old = gdb.read_mem_hex(surf + 0x178, 8)
                                    # state = display+0x1700, little-endian 8B
                                    state = self_va + 0x1700
                                    st_bytes = state.to_bytes(8, 'little').hex()
                                    wr = gdb.write_mem_hex(surf + 0x178,
                                                           bytes.fromhex(st_bytes))
                                    st_after = gdb.read_mem_hex(surf + 0x178, 8)
                                    fields['state178'] = (
                                        'surface=%#x old=%s -> state=%#x %s '
                                        'verify=%s' % (surf, st_old, state, wr,
                                                       st_after))
                                    print('STATE178 %s' % fields['state178'],
                                          flush=True)
                    elif matched == 'op242_field':
                        # x8 = [self+0x1618] container pointer
                        fields['container'] = row.get('x8')
                    elif matched == 'op242_call':
                        fields['display'] = row.get('x0')
                        fields['task'] = row.get('x1')
                        if regs and regs.get('x2'):
                            raw = gdb.read_mem_hex(regs['x2'], 64)
                            fields['ent_name'] = ' '.join(
                                raw[i:i + 2] for i in range(0, len(raw or ''), 2))
                    elif matched == 'op242_result':
                        fields['ent_w0'] = row.get('x0')
                    elif matched == 'op242_final':
                        fields['final_w0'] = row.get('x0')
                    elif matched == 'createA_call':
                        # Just before `blr x8` where x8=[instance vptr+0x80].
                        # x0=factory instance, x1=surface, x2=container, x3=0.
                        fields['inst'] = row.get('x0')
                        fields['a1'] = row.get('x1')
                        fields['a2'] = row.get('x2')
                        fields['a3'] = row.get('x3')
                        if regs and regs.get('x0'):
                            raw = gdb.read_mem_hex(regs['x0'], 8)
                            if raw:
                                fields['inst_vptr'] = raw
                                # deref vptr[0x80] -> real createSurface fn
                                try:
                                    vp = int.from_bytes(bytes.fromhex(raw), 'little')
                                    slot = gdb.read_mem_hex(vp + 0x80, 8)
                                    if slot:
                                        fields['create_fn'] = slot
                                except Exception:
                                    pass
                        # root-instance check: does this factory inst look like
                        # IOSurfaceRoot (fields +0xe0/+0xf0/+0x100/+0x108/+0x120)
                        # and is the global 0x6aeac90 readable from kernel ctx?
                        inst = regs.get('x0') if regs else None
                        if inst:
                            for off in (0xe0, 0xf0, 0x100, 0x108, 0x120):
                                rr = gdb.read_mem_hex(inst + off, 8)
                                if rr and not str(rr).startswith('E'):
                                    fields['inst_%x' % off] = rr
                        gr = gdb.read_mem_hex(0xfffffff006aeac90, 8)
                        fields['g_root_a'] = gr if gr and not str(gr).startswith('E') else ('ERR:%s' % gr)
                        grb = gdb.read_mem_hex(0xfffffff006aeacb8, 8)
                        fields['g_root_b'] = grb if grb and not str(grb).startswith('E') else ('ERR:%s' % grb)
                    elif matched in ('createA_entry', 'createB_entry'):
                        # IOSurfaceRoot::createSurface args:
                        # x0=factory root, x1/x2/x3=call args.
                        fields['root'] = row.get('x0')
                        fields['a1'] = row.get('x1')
                        fields['a2'] = row.get('x2')
                        fields['a3'] = row.get('x3')
                        if regs and regs.get('x0'):
                            # factory object at [root+0x68] then instance vptr
                            raw = gdb.read_mem_hex(regs['x0'], 8)
                            if raw:
                                fields['root_head'] = raw
                    elif matched in ('createA_ret', 'createB_ret'):
                        # x19 = newly created IOSurface object (0 if failed)
                        fields['new_surface'] = row.get('x19')
                        fields['w0'] = row.get('x0')
                    elif matched == 'apply_blr4':
                        # At 0x189436344: blr x8 where x8 = [x20 vptr+0x68].
                        # Read the real target so the next profile can arm it.
                        fields['apply_self'] = row.get('x20')
                        fields['apply_x1'] = row.get('x1')
                        fields['apply_x2'] = row.get('x2')
                        if regs and regs.get('x20'):
                            raw = gdb.read_mem_hex(regs['x20'], 8)
                            if raw and not str(raw).startswith('E'):
                                try:
                                    vt = int.from_bytes(bytes.fromhex(raw), 'little')
                                    fields['apply_vptr'] = '0x%x' % vt
                                    slot = gdb.read_mem_hex(vt + 0x68, 8)
                                    if slot and not str(slot).startswith('E'):
                                        fn = int.from_bytes(bytes.fromhex(slot), 'little')
                                        un = (fn - slide) if slide else None
                                        fields['apply_target_fn'] = '0x%x' % fn
                                        fields['apply_target_unslid'] = (
                                            '0x%x' % un) if un is not None else None
                                        print('APPLY_TARGET self=%s vptr=0x%x fn=0x%x unslid=%s' % (
                                            row.get('x20'), vt, fn,
                                            ('0x%x' % un) if un is not None else '?'),
                                            flush=True)
                                except Exception:
                                    pass
                    elif matched == 'target_new':
                        fields['new_surface'] = row.get('x21')
                    elif matched == 'bind_entry':
                        # x0=self, x1=surface, x2=container, x3=flags
                        fields['self_obj'] = row.get('x0')
                        fields['surface'] = row.get('x1')
                        fields['container'] = row.get('x2')
                        fields['flags'] = row.get('x3')
                    if args.profile == 'iosurface' and matched == 'pred_entry':
                        # Read the two IOSurfaceRoot global slots at kernel VA
                        # 0x6aeac90 / 0x6aeacb8 (see appendix 5.19.84.7).
                        # GDB 'm' is little-endian: decode as pointer.
                        for gva, gkey in ((0xfffffff006aeac90, 'g_root_a'),
                                          (0xfffffff006aeacb8, 'g_root_b')):
                            try:
                                gr = gdb.read_mem_hex(gva, 8)
                                fields[gkey + '_raw'] = str(gr)[:40]
                                if gr and not str(gr).startswith('E'):
                                    gptr = int.from_bytes(bytes.fromhex(gr),
                                                          'little')
                                    fields[gkey] = '0x%x' % gptr
                                else:
                                    fields[gkey] = 'gdb-error'
                            except Exception as ex:
                                fields[gkey] = 'read-fail:%s' % str(ex)[:30]
                    kern_hits.append(fields)
                    row['kern'] = fields
                    print('KERN t=%.0f %-14s %s' % (now, matched, fields),
                          flush=True)
                if args.profile == 'sel3kern' and matched and matched.startswith('k_sel3'):
                    fields = dict(site=matched)
                    if regs:
                        fields['regs'] = dict(x0=row['x0'], x1=row['x1'],
                                              x8=row['x8'], lr=row['lr'])
                        if matched == 'k_sel3_entry' and regs['x0']:
                            # gdbstub 'm' returns bytes in target order (little
                            # endian on arm64); int(hex,16) reads them backwards.
                            def mem_ptr(addr):
                                h = gdb.read_mem_hex(addr, 8)
                                return (int.from_bytes(bytes.fromhex(h), 'little')
                                        if h and len(h) == 16 else None)
                            disp = mem_ptr(regs['x0'] + 0xd8)
                            fields['client+d8'] = ('0x%x' % disp) if disp else None
                            if disp:
                                vt = mem_ptr(disp)
                                fields['disp_vptr'] = ('0x%x' % vt) if vt else None
                                if vt:
                                    fields['vt+570'] = (
                                        '0x%x' % mem_ptr(vt + 0x570)
                                        if mem_ptr(vt + 0x570) else None)
                                # opaque174 internals: [self+0x1608] is the
                                # default-surface container; it calls [vt+0xe8].
                                cont = mem_ptr(disp + 0x1608)
                                fields['surface1608'] = ('0x%x' % cont) if cont else None
                                if cont:
                                    cvt = mem_ptr(cont)
                                    fields['container_vptr'] = ('0x%x' % cvt) if cvt else None
                                    if cvt:
                                        ce8 = mem_ptr(cvt + 0xe8)
                                        fields['container_vt_e8'] = ('0x%x' % ce8) if ce8 else None
                                a68 = mem_ptr(vt + 0xa68) if vt else None
                                fields['vt+a68'] = ('0x%x' % a68) if a68 else None
                    kern_hits.append(fields)
                    row['kern'] = fields
                    print('KERN t=%.0f %-14s %s' % (now, matched, fields),
                          flush=True)
                if args.fix_flag and matched == 'x23_v138' and regs and regs['x0']:
                    flag_addr = regs['x0'] + 0x24b
                    old_hex = gdb.read_mem_hex(flag_addr, 1)
                    try:
                        old_byte = int(old_hex, 16)
                        new_byte = old_byte | 0x10
                        wr = ('no-op' if new_byte == old_byte else
                              gdb.write_mem_hex(flag_addr, bytes([new_byte])))
                        row['flag_fix'] = '0x%x %02x->%02x %s' % (
                            flag_addr, old_byte, new_byte, wr)
                    except (TypeError, ValueError):
                        row['flag_fix'] = 'read-fail %s' % old_hex
                    flag_fixes.append(row['flag_fix'])
                    print('FLAG %s' % row['flag_fix'], flush=True)
                if args.fix_latch and matched == 'pred_entry' and regs and regs['x0']:
                    latch_addr = regs['x0'] + 0x6bee
                    old_hex = gdb.read_mem_hex(latch_addr, 1)
                    try:
                        old_byte = int(old_hex, 16)
                        new_byte = old_byte | 0x1
                        wr = ('no-op' if new_byte == old_byte else
                              gdb.write_mem_hex(latch_addr, bytes([new_byte])))
                        row['latch_fix'] = '0x%x %02x->%02x %s' % (
                            latch_addr, old_byte, new_byte, wr)
                    except (TypeError, ValueError):
                        row['latch_fix'] = 'read-fail %s' % old_hex
                    latch_fixes.append(row['latch_fix'])
                    print('LATCH %s' % row['latch_fix'], flush=True)
                if args.clear_gate and matched == 'pred_entry' and regs and regs['x0']:
                    gate_addr = regs['x0'] + 0x24b
                    old_hex = gdb.read_mem_hex(gate_addr, 1)
                    try:
                        old_byte = int(old_hex, 16)
                        new_byte = old_byte & ~0x10
                        wr = ('no-op' if new_byte == old_byte else
                              gdb.write_mem_hex(gate_addr, bytes([new_byte])))
                        row['gate_clear'] = '0x%x %02x->%02x %s' % (
                            gate_addr, old_byte, new_byte, wr)
                    except (TypeError, ValueError):
                        row['gate_clear'] = 'read-fail %s' % old_hex
                    gate_clears.append(row['gate_clear'])
                    print('GATE %s' % row['gate_clear'], flush=True)
                if ret_matched:
                    for name in ret_matched['sites']:
                        st = site_state[name]
                        st['ret_values'].append(row['x0'])
                    ret_hits.append(row)
                    print('RET  t=%.0f %-20s pc=%s x0=%s' % (
                        now, ','.join(ret_matched['sites']), row['pc'], row['x0']),
                        flush=True)
                    gdb.command('z0,%x,4' % ret_matched['addr'], wait=1.0)
                    ret_matched['installed'] = False
                    ret_matched['removed'] = True
                elif matched:
                    st = site_state[matched]
                    st['hits'] += 1
                    hits.append(row)
                    if args.profile == 'fork_gate' and matched in ('fork_130', 'fork_3d0'):
                        # §89.432 read-only: record x8 (predicate input, already
                        # loaded by the preceding ldr) and the backing memory
                        # word at [x19+off]. No writes.
                        try:
                            x19v = regs.get('x19') if regs else None
                            x8v = regs.get('x8') if regs else None
                            row['x19'] = ('0x%x' % x19v) if x19v is not None else None
                            row['x8'] = ('0x%x' % x8v) if x8v is not None else None
                            if x19v is not None:
                                off = 0x130 if matched == 'fork_130' else 0x3d0
                                nbyte = 4 if matched == 'fork_130' else 8
                                raw = gdb.read_mem_hex(x19v + off, nbyte)
                                hx = str(raw).replace(' ', '').replace('0x', '')
                                row['ctx_off'] = hex(off)
                                row['ctx_raw'] = str(raw)[:40]
                                if len(hx) >= nbyte * 2:
                                    val = int.from_bytes(bytes.fromhex(hx[:nbyte * 2]), 'little')
                                    row['ctx_val'] = '0x%x' % val
                                    row['bit0'] = val & 1
                            print('FORKGATE t=%.0f %s x8=%s ctx=%s val=%s bit0=%s' % (
                                now, matched, row.get('x8'), row.get('ctx_off'),
                                row.get('ctx_val'), row.get('bit0')), flush=True)
                        except Exception as ex:
                            row['fork_err'] = str(ex)[:50]
                    if args.profile == 'produce_gate' and matched in ('ps_pred_ldr', 'ps_pred_cbz'):
                        # §89.425 read-only: record w8 (x8 low 32) and the
                        # [x23+0x180] word that gates produce_surface. No writes.
                        try:
                            if regs and regs.get('x23'):
                                w = gdb.read_mem_hex(regs['x23'] + 0x180, 4)
                                row['upd_180_raw'] = str(w)[:30]
                                if w and len(str(w).replace(' ', '')) >= 8:
                                    row['upd_180'] = '0x%x' % int.from_bytes(
                                        bytes.fromhex(str(w).replace(' ', '')), 'little')
                            row['w8'] = str(regs.get('x8')) if regs else None
                            print('PREDGATE t=%.0f %s w8=%s [x23+180]=%s' % (
                                now, matched, row.get('w8'), row.get('upd_180')),
                                flush=True)
                        except Exception as ex:
                            row['upd_180_err'] = str(ex)[:40]
                    if args.profile == 'h1a8trace' and matched == 'nu_entry':
                        # surface19: capture the live Update VA for later re-read.
                        try:
                            if regs and regs.get('x1') is not None:
                                captured_upd['ptr'] = int(regs['x1'])
                        except Exception:
                            pass
                    if args.profile == 'h1a8trace' and matched in ('nu_entry', 'upd_ctor_done', 'nu_after_build', 'nu_after_enqueue'):
                        try:
                            if matched in ('nu_entry', 'nu_after_build', 'nu_after_enqueue'):
                                # nu_entry: x1 is Update.  nu_after_build/
                                # nu_after_enqueue: x0/x1 are prepare_layers
                                # results, NOT the Update; re-use the VA
                                # captured at nu_entry to read the vector
                                # after prepare_layers has run.
                                upd = captured_upd.get('ptr')
                            else:
                                # upd_ctor_done is 0x18951e3cc, immediately after
                                # `bl Update::Update` (0x18951e3c4).  The ctor
                                # is in-place: 0x18951e3a4 does
                                # `add x0,x19,#0x3d0`, so x0 IS the Update
                                # address (surface17: 0x1701f4290, identical
                                # to nu_entry x1).  Reading [x19+0x3d0] gives
                                # the object's first word (vtable), not its
                                # address; and gdb m-packet bytes are little
                                # endian, so int(raw,16) produced the garbage
                                # 0xa0451f7001000000 -> E14 on surface17.
                                # parse_g returns ints (surface19 bug fix).
                                upd = int(regs['x0']) if regs and regs.get('x0') is not None else None
                            if upd:
                                row['upd_mem'] = {
                                    'ptr': '0x%x' % upd,
                                    'b1c8': gdb.read_mem_hex(upd + 0x1c8, 8),
                                    'b1d0': gdb.read_mem_hex(upd + 0x1d0, 8),
                                    'w104': gdb.read_mem_hex(upd + 0x104, 4),
                                }
                                # surface21 diagnostic: arm a Z2 write watchpoint
                                # on [Update+0x1c8] exactly once, right after the
                                # in-place ctor zeroed it.  Any later fill of the
                                # begin pointer traps; watch stops land in
                                # unknown_stops with a pc we can symbolize offline.
                                if (args.watch_upd_vector and matched == 'upd_ctor_done'
                                        and not watch_armed['addr']):
                                    wa = upd + 0x1c8
                                    wr = gdb.command('Z2,%x,8' % wa, wait=1.0)
                                    watch_armed['addr'] = wa
                                    watch_armed['ok'] = (wr == 'OK')
                                    watch_armed['reply'] = wr
                                    row['watch_arm'] = '0x%x Z2,8 -> %s' % (wa, wr)
                                    print('WATCH arm [Update+0x1c8]=0x%x -> %s' % (
                                        wa, wr), flush=True)
                            # surface19: w28 reads [[x19+8]+0x1c8]; x19 is the
                            # Context/Renderer (0x1008054f0 in surface18), and
                            # [x19+8] may or may not equal the nu_entry Update.
                            # Read both the owner pointer and its vector live so
                            # one round settles the identity question.
                            if matched in ('nu_after_build', 'nu_after_enqueue', 'nu_build_update', 'w28_flag_gate') and regs and regs.get('x19') is not None:
                                # parse_g returns ints, NOT hex strings (surface19 bug:
                                # int(regs['x19'],16) raised -> ctx8 all None).
                                x19 = int(regs['x19'])
                                howner = gdb.read_mem_hex(x19 + 8, 8)
                                owner = int.from_bytes(bytes.fromhex(howner), 'little') if howner and len(howner) == 16 else None
                                row['ctx8'] = {
                                    'x19': '0x%x' % x19,
                                    'owner': ('0x%x' % owner) if owner else None,
                                    'b1c8': gdb.read_mem_hex(owner + 0x1c8, 8) if owner else None,
                                    'b1d0': gdb.read_mem_hex(owner + 0x1d0, 8) if owner else None,
                                }
                                # prepare_layers traverses a layer list whose head
                                # is x2 at the call (= Update+0xd8 in surface19:
                                # x2=0x16fb12368, Update=0x16fb12290).  Read that
                                # head and its first words to see if the list is
                                # empty (self-linked / null) or populated.
                                upd = captured_upd.get('ptr')
                                if upd:
                                    hlh = gdb.read_mem_hex(upd + 0xd8, 8)
                                    head = int.from_bytes(bytes.fromhex(hlh), 'little') if hlh and len(hlh) == 16 else None
                                    row['layer_head'] = {
                                        'slot_addr': '0x%x' % (upd + 0xd8),
                                        'head': ('0x%x' % head) if head else None,
                                        'head_first16': gdb.read_mem_hex(head, 16) if head else None,
                                    }
                        except Exception as e:
                            row['upd_mem_err'] = str(e)
                    print('HIT  t=%.0f %-22s pc=%s x0=%s x1=%s x2=%s x28=%s lr=%s' % (
                        now, matched, row['pc'], row['x0'], row['x1'],
                        row['x2'], row['x28'], row['lr']), flush=True)
                    if args.profile == 'predtrace' and len(pred_traces) < 8:
                        gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                        fields = {}
                        if regs and regs['x0'] and regs['x1']:
                            disp, upd = regs['x0'], regs['x1']
                            fields['flag_24b'] = gdb.read_mem_hex(disp + 0x24b, 1)
                            fields['latch_6bee'] = gdb.read_mem_hex(disp + 0x6bee, 1)
                            p = gdb.read_mem_hex(disp + 0x290, 8)
                            fields['ptr_290'] = p
                            if p and len(p) == 16:
                                try:
                                    ptr = int(p, 16)
                                    fields['sub2'] = gdb.read_mem_hex(ptr + 2, 1)
                                    fields['sub3'] = gdb.read_mem_hex(ptr + 3, 1)
                                except ValueError:
                                    pass
                            fields['upd_104'] = gdb.read_mem_hex(upd + 0x104, 4)
                        steps = []
                        for k in range(24):
                            gdb.command('s', wait=1.5)
                            g2 = gdb.command('g', wait=1.0)
                            r2 = parse_g(g2)
                            if r2 and r2['pc'] is not None:
                                u_pc = (r2['pc'] - slide) if slide else r2['pc']
                                steps.append(dict(
                                    pc='0x%x' % u_pc,
                                    x0=('0x%x' % r2['x0']) if r2['x0'] is not None else None,
                                    x1=('0x%x' % r2['x1']) if r2['x1'] is not None else None,
                                    x8=('0x%x' % r2['x8']) if r2['x8'] is not None else None,
                                    x9=('0x%x' % r2['x9']) if r2['x9'] is not None else None,
                                    x10=('0x%x' % r2['x10']) if r2['x10'] is not None else None,
                                    x11=('0x%x' % r2['x11']) if r2['x11'] is not None else None))
                        gdb.command('Z0,%x,4' % st['runtime_va'], wait=1.0)
                        pred_traces.append(dict(t=round(now, 1),
                                                fields=fields, steps=steps))
                        print('PRED t=%.0f fields=%s final=%s' % (
                            now, fields, steps[-1] if steps else None), flush=True)
                    if args.profile in ('trace', 'render_branch', 'update_probe') and len(pc_traces) < 60:
                        # single-step from the one breakpoint and record PC after
                        # each step.  Direction constants are profile-specific:
                        # render_branch classifies the can_update cbz, update_probe
                        # classifies the cbz right after CA::Render::Update ctor.
                        gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                        steps = []
                        for k in range(8):
                            gdb.command('s', wait=1.5)
                            g2 = gdb.command('g', wait=1.0)
                            r2 = parse_g(g2)
                            if r2 and r2['pc'] is not None:
                                steps.append('0x%x' % r2['pc'])
                        gdb.command('Z0,%x,4' % st['runtime_va'], wait=1.0)
                        # classify first PC relative to slide
                        if args.profile == 'update_probe':
                            jump_pc, fall_pc = UPDATE_JUMP_TARGET, UPDATE_FALLTHROUGH
                            jump_tag, fall_tag = 'JUMP-skip-submit', 'FALLTHROUGH-submit'
                        else:
                            jump_pc, fall_pc = BRANCH_JUMP_TARGET, BRANCH_FALLTHROUGH
                            jump_tag, fall_tag = 'JUMP-no-update', 'FALLTHROUGH-update'
                        first_unslid = None
                        direction = None
                        if steps and slide:
                            try:
                                first_unslid = int(steps[0], 16) - slide
                                if first_unslid == jump_pc:
                                    direction = jump_tag
                                elif first_unslid == fall_pc:
                                    direction = fall_tag
                                else:
                                    direction = 'other'
                            except (ValueError, TypeError):
                                pass
                        pc_traces.append(dict(t=round(now, 1),
                                              entry_pc=row['pc'],
                                              w0=row['x0'], w8=row['x8'],
                                              x27=row['x27'],
                                              slide=('0x%x' % slide) if slide else None,
                                              first_unslid=('0x%x' % first_unslid) if first_unslid is not None else None,
                                              direction=direction,
                                              steps=steps))
                        print('TRACE t=%.0f w0=%s first=%s dir=%s steps=%s' % (
                            now, row['x0'],
                            ('0x%x' % first_unslid) if first_unslid is not None else '?',
                            direction, ' -> '.join(steps)), flush=True)
                    if st['capture_return'] and regs and regs['lr']:
                        rv = regs['lr']
                        if rv in entry_addr:
                            pass  # avoid colliding with an entry breakpoint
                        elif rv in ret_state:
                            if matched not in ret_state[rv]['sites']:
                                ret_state[rv]['sites'].append(matched)
                        else:
                            reply = gdb.command('Z0,%x,4' % rv, wait=1.0)
                            ret_state[rv] = dict(addr=rv, sites=[matched],
                                                 installed=(reply == 'OK'),
                                                 z0_reply=reply, removed=False)
                            if reply == 'OK':
                                print('     RET-ARM %-22s %s' % (matched, hex(rv)),
                                      flush=True)
                    if st['hits'] >= st['max_hits'] and not st['removed']:
                        gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                        st['removed'] = True
                else:
                    unknown_stops.append(row)
                    print('STOP t=%.0f unmatched pc=%s %s' % (
                        now, row['pc'], packet[:40]), flush=True)
                if len(hits) + len(ret_hits) + len(unknown_stops) >= args.max_total:
                    for st in site_state.values():
                        if st['installed'] and not st['removed']:
                            gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                            st['removed'] = True
                    for rst in ret_state.values():
                        if rst['installed'] and not rst['removed']:
                            gdb.command('z0,%x,4' % rst['addr'], wait=1.0)
                            rst['removed'] = True
                    print('max-total reached; all breakpoints removed', flush=True)

                # MANDATORY for gdbstub Z0 (software breakpoint): the CPU is
                # stopped ON the patched brk instruction.  Continuing without
                # stepping past it makes the same breakpoint re-trigger forever
                # until its cap removes it -> every site hits exactly max_hits
                # and the time series is segmented by site (see appendix 5.19.53).
                if matched:
                    if st['removed']:
                        gdb.command('s', wait=1.5)          # bp already removed
                    else:
                        gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                        gdb.command('s', wait=1.5)
                        gdb.command('Z0,%x,4' % st['runtime_va'], wait=1.0)
                    step_overs += 1
                elif ret_matched:
                    gdb.command('s', wait=1.5)              # ret bp removed above
                    step_overs += 1
                elif unknown_stops:
                    gdb.command('s', wait=1.5)
                    step_overs += 1
                gdb.send('c')
            elif packet:
                pass

        if now < next_sample:
            time.sleep(0.05)
            continue
        next_sample += args.period

        # P1 startup admission: a round where backboardd never execs is a
        # TCG boot-lottery failure, not evidence about any breakpoint path.
        # Historical good rounds show EXECOK backboardd at t~690-720 and
        # pred_entry/latch at t~800, so 900s is a safe early-abort deadline.
        serial_path = out / 'serial.log'
        if not admission_seen and serial_path.exists():
            try:
                serial_text = serial_path.read_text(errors='replace')
            except Exception:
                serial_text = ''
            if args.admission_token in serial_text:
                admission_seen = True
                admission_at = round(now, 1)
                print('ADMISSION t=%.0f token=%r seen; continue' % (
                    now, args.admission_token), flush=True)
        if (not admission_seen and args.admission_timeout > 0
                and now >= args.admission_timeout):
            print('ADMISSION_FAIL t=%.0f token=%r absent by %ds; '
                  'startup-not-ready, abort early (not a path negative)' % (
                      now, args.admission_token, args.admission_timeout),
                  flush=True)
            admission_fail = True
            break

        if base is None:
            picked, _ = pick_allproc(f, off, cands)
            if picked:
                base = picked
                print('ALLPROC t=%.0f picked 0x%x' % (now, picked), flush=True)
        merged = {}
        try:
            if base is not None:
                for _ in range(3):
                    for e in U.walk(f, base, off):
                        merged[e['address']] = e
        except Exception as exc:
            print('walk error: %s' % exc, flush=True)
        entries = list(merged.values())
        names = [e['name'] for e in entries]
        diag, err = D.read_diag(f)
        swap_diag, swap_err = D.read_swap_diag(f)
        row = dict(t=round(now, 1),
                   valid=any(e['name'] == 'launchd' and e['pid'] == 1 for e in entries),
                   procs=len(entries), has_backboardd='backboardd' in names,
                   has_springboard='SpringBoard' in names, diag=diag,
                   diag_error=err, swap_diag=swap_diag, swap_diag_error=swap_err,
                   phase='B' if gdb else 'A',
                   slide=('0x%x' % slide) if slide else None,
                   hits=len(hits), ret_hits=len(ret_hits))
        samples.append(row)
        print('t=%-5s phase=%s procs=%-3d bb=%s sb=%s metal=%s hits=%d ret=%d' % (
            row['t'], row['phase'], row['procs'], row['has_backboardd'],
            row['has_springboard'],
            diag['metal_stage'] if diag else '?', len(hits), len(ret_hits)),
            flush=True)

        if gdb is None and entries:
            found, who = find_slide(f, entries, off)
            if found and found != slide:
                slide, slide_process = found, who
                print('SLIDE t=%.0f %s from %s' % (now, hex(found), who), flush=True)

        if gdb is None and slide and len(entries) >= args.arm_procs:
            gdb = Gdb(gdb_path)
            pending = gdb.recv_packet(wait=0.3)
            supp = gdb.command('qSupported:multiprocess+;swbreak+;hwbreak+', wait=2.0)
            installed = 0
            for site in SITES:
                name, parent, delta, note, cap, capture_ret = site[:6]
                is_kernel = bool(site[6]) if len(site) > 6 else False
                va = FUNCTIONS[parent][0] + delta
                runtime = va if is_kernel else va + slide
                reply = gdb.command('Z0,%x,4' % runtime, wait=2.0)
                site_state[name] = dict(parent=parent, delta='0x%x' % delta,
                                        note=note, unslid_va='0x%x' % va,
                                        runtime_va=runtime, z0_reply=reply,
                                        installed=(reply == 'OK'), hits=0,
                                        max_hits=cap, capture_return=capture_ret,
                                        ret_values=[], removed=False)
                entry_addr[runtime] = name
                if reply == 'OK':
                    installed += 1
                print('  Z0 %-22s %s -> %s' % (name, hex(runtime), reply),
                      flush=True)
            armed = dict(t=round(now, 1), slide='0x%x' % slide,
                         slide_process=slide_process, procs=len(entries),
                         pending=pending, qSupported=(supp or '')[:200],
                         requested=len(SITES), installed=installed)
            print('ARMED t=%.0f slide=%s installed=%d/%d' % (
                now, hex(slide), installed, len(SITES)), flush=True)
            if args.fix_surf:
                va = native_opaque174_va()
                old = gdb.read_mem_hex(va, 4)
                wr = gdb.write_mem_hex(va, bytes.fromhex('200080d2'))
                print('SURF %x %s -> %s (mov x0,#0 -> mov x0,#1)' % (
                    va, old, wr), flush=True)
            if args.fix_ent:
                va = 0xfffffff00577938c
                old = gdb.read_mem_hex(va, 4)
                # tbnz w0,#0,+0x18 (370000c0) -> b +0x18 (06000014)
                wr = gdb.write_mem_hex(va, bytes.fromhex('06000014'))
                after = gdb.read_mem_hex(va, 4)
                rec = 'ENTPATCH %x %s -> %s verify=%s' % (va, old, wr, after)
                ent_patches.append(rec)
                print(rec, flush=True)
            if args.fix_gfxent:
                va = 0xfffffff00578b400
                old = gdb.read_mem_hex(va, 4)
                # tbnz w0,#0,+0x20 (00010037) -> b +0x20 (08000014)
                wr = gdb.write_mem_hex(va, bytes.fromhex('08000014'))
                after = gdb.read_mem_hex(va, 4)
                rec = 'GFXENTPATCH %x %s -> %s verify=%s' % (va, old, wr, after)
                ent_patches.append(rec)
                print(rec, flush=True)
            gdb.send('c')

    if gdb is not None:
        for st in site_state.values():
            if st['installed'] and not st['removed']:
                try:
                    gdb.command('z0,%x,4' % st['runtime_va'], wait=1.0)
                except Exception:
                    pass
        for rst in ret_state.values():
            if rst['installed'] and not rst['removed']:
                try:
                    gdb.command('z0,%x,4' % rst['addr'], wait=1.0)
                except Exception:
                    pass

    by_site = {}
    for name, st in site_state.items():
        by_site[name] = dict(unslid_va=st['unslid_va'],
                             runtime_va='0x%x' % st['runtime_va'],
                             note=st['note'], installed=st['installed'],
                             z0_reply=st['z0_reply'], hits=st['hits'],
                             max_hits=st['max_hits'], removed=st['removed'],
                             capture_return=st['capture_return'],
                             ret_values=st['ret_values'],
                             x0=[h['x0'] for h in hits if h['site'] == name],
                             x8=[h['x8'] for h in hits if h['site'] == name],
                             x9=[h['x9'] for h in hits if h['site'] == name],
                             x27=[h['x27'] for h in hits if h['site'] == name],
                             lr=[h['lr'] for h in hits if h['site'] == name])
    report = dict(
        profile=args.profile,
        esp=args.esp, output_dir=str(out), wait=args.wait,
        admission_timeout=args.admission_timeout,
        admission_token=args.admission_token,
        startup_admission=dict(token=args.admission_token,
                               timeout=args.admission_timeout,
                               seen=admission_seen, at=admission_at,
                               fail=admission_fail),
        command=' '.join(str(x) for x in cmd),
        host_command=' '.join(host_cmd),
        single_variable='relative to current shared-window+host run: ONLY -gdb plus '
                        'Z0 breakpoints; no kernel / addon / ESP / boot-arg / host change',
        offline_evidence=ev, allproc=('0x%x' % base) if base else None,
        slide=('0x%x' % slide) if slide else None, slide_process=slide_process,
        armed=armed, sites=by_site, hits=hits, hit_count=len(hits),
        kern_hits=kern_hits, step_overs=step_overs, pc_traces=pc_traces,
        fix_flag=bool(args.fix_flag), flag_fixes=flag_fixes,
        fix_latch=bool(args.fix_latch), latch_fixes=latch_fixes,
        clear_gate=bool(args.clear_gate), gate_clears=gate_clears,
        fix_ent=bool(args.fix_ent), fix_gfxent=bool(args.fix_gfxent),
        fix_copy1618=bool(args.fix_copy1618),
        fix_copy1600=bool(args.fix_copy1600),
        fix_state178=bool(args.fix_state178),
        ent_patches=ent_patches, pred_traces=pred_traces,
        z0_step_over_fix='z0 -> s -> Z0 -> c (appendix 5.19.53 / checklist #79)',
        ret_hits=ret_hits, ret_hit_count=len(ret_hits),
        unknown_stops=unknown_stops, samples=samples,
        summary=dict(
            hit_sites=[n for n, x in by_site.items() if x['hits'] > 0],
            client_commit=by_site.get('client_commit', {}).get('hits', 0),
            client_layer_commit=by_site.get('client_layer_commit', {}).get('hits', 0),
            client_handlers=by_site.get('client_handlers', {}).get('hits', 0),
            server_render=by_site.get('server_render', {}).get('hits', 0),
            iomfb_can_update=by_site.get('iomfb_can_update', {}).get('hits', 0),
            iomfb_is_ready=by_site.get('iomfb_is_ready', {}).get('hits', 0),
            iomfb_update_fb=by_site.get('iomfb_update_fb', {}).get('hits', 0),
            clone_entry=by_site.get('clone_entry', {}).get('hits', 0),
            clone_ufb_call=by_site.get('clone_ufb_call', {}).get('hits', 0),
            clone_early=by_site.get('clone_early', {}).get('hits', 0),
            iomfb_swap=by_site.get('iomfb_swap_set_layer', {}).get('hits', 0)
                       + by_site.get('iomfb_fb_swap', {}).get('hits', 0),
            kern_sel3_calls=sum(by_site.get(n, {}).get('hits', 0)
                                for n in ('kern_sel3_call1', 'kern_sel3_call2', 'k_sel3_call')),
            ca_thread_hits=[n for n in ('server_start', 'server_thread',
                                        'iomfb_thread')
                            if by_site.get(n, {}).get('hits', 0) > 0]))
    (out / report_name).write_text(json.dumps(report, indent=2) + '\n')
    print('DONE -> %s/%s' % (out, report_name), flush=True)
    print('ADMISSION seen=%s at=%s fail=%s' % (
        admission_seen, admission_at, admission_fail), flush=True)
    print('armed=%s slide=%s hits=%d ret=%d hit_sites=%s' % (
        bool(armed), hex(slide) if slide else None, len(hits),
        len(ret_hits), report['summary']['hit_sites']), flush=True)

    for proc_obj in (proc, host):
        try:
            proc_obj.terminate()
            proc_obj.wait(timeout=12)
        except Exception:
            proc_obj.kill()
    return 0


if __name__ == '__main__':
    sys.exit(main())
