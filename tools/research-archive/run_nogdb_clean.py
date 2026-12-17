#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Observer-effect 判决轮: 与现役有效轮完全同构,唯一变量=启动时不挂 -gdb。

现役 _probe_ca_gate.py 在 make_cmd() 之后无条件追加:
    cmd += ['-gdb', 'unix:...,server=on,wait=off']
并在拿到 slide 后自动连 gdbstub 装 Z0 软件断点。历史上每一个有效轮都带
gdbstub + Z0 断点。本脚本去掉这一层,让 guest 在完全无调试器下跑,由独立的
host-render-v13 做 shared.bin copyback 并统计 nzrgb(与 gdb 无关的通道)。

判据(跑完只读 host.log 的 copyback nzrgb):
  - nzrgb>0  => observer-effect 成立:gdb/Z0 改变了 TCG 时序,无 gdb 才出帧 => 重大发现
  - nzrgb=0 且 guest 正常推进到 SpringBoard/backboardd => observer-effect 排除,
                卡点与调试器无关;如实记录,不伪造
  - 无 EXECOK backboardd / guest 没起来 => 无效轮,重试不记反证

红线: 不改 guest/kernel/seed/args/ESP;只用现役 esp-preserve1608 + host-render-v13。
"""
import argparse, json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, '$PROBE_TOOLS')
import probe_live2 as P
import probe_shared_window as S

HOST_RENDER = '$CROSS_PROBE/qemu-metal-host-render-v13'
ESP = '$BUILD_ROOT/qemu/run/esp-preserve1608'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--esp', default=ESP)
    ap.add_argument('--host', default=HOST_RENDER)
    ap.add_argument('--wait', type=int, default=1500)
    ap.add_argument('--cpu', default='cortex-a710')
    args = ap.parse_args()

    out = P.WORK / 'run' / ('nogdb-clean-' + time.strftime('%Y%m%d-%H%M%S'))
    out.mkdir(parents=True, exist_ok=True)

    # 与现役轮相同: sparse vars.fd + WINDOW_SIZE shared.bin
    varsfd = out / 'vars.fd'
    varsfd.write_bytes(b'\0' * P.FIRMWARE.stat().st_size)
    qmp_path = out / 'qmp.sock'
    shared = out / 'shared.bin'
    with shared.open('wb') as fh:
        fh.truncate(S.WINDOW_SIZE)

    # 关键: make_cmd 产出的是干净基线(它自己断言 baseline 不含 -gdb),
    # 本脚本不再追加 -gdb —— 这是与现役轮的唯一变量。
    cmd = S.make_cmd(args.esp, varsfd, qmp_path, out, args.cpu, shared)
    (out / 'command.txt').write_text(' '.join(str(x) for x in cmd) + '\n')
    print('NO-GDB ROUND. cmd has -gdb:', '-gdb' in cmd, flush=True)
    print('launching QEMU -> %s' % out, flush=True)
    proc = subprocess.Popen(cmd, stdout=open(out / 'qemu.log', 'w'),
                            stderr=subprocess.STDOUT)

    # host copyback renderer (独立于 gdb 的判据通道)
    # renderer 的 deadline 必须早于本脚本收尾，否则 terminate 会让它来不及
    # 打印 DONE / 写 host_report.json（2026-12-16 首轮踩过这个坑）。
    host_cmd = [args.host, '--window', str(shared), '--slot', '0',
                '--seconds', str(max(10, args.wait - 10)),
                '--report', str(out / 'host_report.json')]
    host = subprocess.Popen(host_cmd, stdout=open(out / 'host.log', 'w'),
                            stderr=subprocess.STDOUT)
    print('host-render started, wait=%ds' % args.wait, flush=True)

    deadline = time.time() + args.wait
    last = 0
    while time.time() < deadline:
        if proc.poll() is not None:
            print('QEMU exited early rc=%s' % proc.returncode, flush=True)
            break
        time.sleep(30)
        el = int(time.time() - (deadline - args.wait))
        if el - last >= 120:
            last = el
            print('  t=%ds host_alive=%s' % (el, host.poll() is None), flush=True)

    # 收尾
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=20)
        except Exception: proc.kill()
    if host.poll() is None:
        host.terminate()
        try: host.wait(timeout=20)
        except Exception: host.kill()

    print('=== ROUND DONE: %s ===' % out, flush=True)
    print('host.log tail:', flush=True)
    hl = (out / 'host.log').read_text(errors='ignore').splitlines()
    for l in hl[-25:]:
        print('  ', l[:200], flush=True)
    rp = out / 'host_report.json'
    if rp.exists():
        print('host_report.json:', rp.read_text(errors='ignore').strip(), flush=True)
    else:
        print('host_report.json: MISSING (renderer killed before deadline)', flush=True)
    return 0

if __name__ == '__main__':
    sys.exit(main())
