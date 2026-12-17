# 与公开项目的重叠与突破分析

> 目的：说清"我们这 62 天做的事，和网上已有的东西哪里重合、哪里不一样"。
> 用于开源仓库 README 的差异化说明。基线时间 2026-12-17。
> 口径纪律：如实。我们**未出帧**（双 `nzrgb>0` 判据仍 NOT YET），不把未达成的事写成成果。

---

## 0. 先说清楚我们自己是什么

- **目标**：在 **Windows / x86 / QEMU TCG** 上，启动**真 iPadOS 17.7.11 / 21H461 的 XNU 内核 + 原厂用户态**，并让系统**原生出帧**（判据：present + scanout 双侧 host copyback `nzrgb>0`）。
- **已达成**：真内核启动到 EL0、真用户态 exec、显示驱动 probe、GUI domain 建立、backboardd 连屏、AKS stand-in 生效、38 个真 shader 走完 Metal 替身、tile/atlas 出现真像素。
- **未达成**：CA client 的内容没被提交成带 bounds 的 display context（`sel=3=0`）；主线程早期卡在同步 XPC 等待。**零帧未变**。
- **性质**：一套**研究过程与方法论资产**——不是能跑的日常系统，也不冒充。价值在于"把这条路的每一堵墙用一手数据钉死"。

---

## 1. 公开项目全景（按技术路线分四类）

| 项目 | 起 XNU 的方式 | 出帧 / GPU 路线 | x86 + TCG？ | 版本 |
|---|---|---|---|---|
| **UniXNU（真板）** | 自编译固定版 XNU + 补丁，UEFI/DarwinBoot + 原厂 IPSW 用户态 | 板级 IOMobileFramebuffer；Adreno 走 Metal→AdrenoMetal→metal2vulkan→Turnip | 否（真 ARM64 硬件） | iPadOS 17 等 |
| **xVanTuring/UniXNU-qemu** | 同 UniXNU，QEMU virt + EDK II 固件加载 DarwinBoot | 默认 ramfb + NativeLegacyDisplay（IOMobileFramebufferLegacy 子类）+ QuartzCore CPU renderer；`--metal` 走 Mac GPU | **有 TCG**（Cortex-A710），但卖点是 Apple Silicon HVF，Metal 依赖 Mac | **iPadOS 17.7.11** |
| **Corellium** | CHARM Type-1 Arm-on-Arm 裸金属 hypervisor，可从 kernel/iBoot/BootROM 起 | 虚拟显示 + OpenGL ES pass-through + H.265/WebRTC | **否**（ARM 硬件虚拟化，非 x86、非 TCG） | 跟进新版本，闭源商业 |
| **vphone-linux / vphone-windows** | QEMUAppleSilicon fork，`-M vresearch101` + apple-gxf CPU，改过的 PCC 研究固件 + 原厂用户态 | apple-gfx(MMIO)→reims-vgpu→metal2vulkan→宿主 Vulkan | **是**（TCG，x86-64；Windows 原生运行） | **iOS 26/27**，非 17 |
| **HakiOS / iosvm** | **自编译 XNU + 自研驱动**，x86 Linux QEMU virt TCG | ramfb + CPU 光栅；iosvm 有 host GL 回放，规划 Metal plugin→Vulkan | **是** | **iOS 16.5** |
| **我们** | 自编译 XNU + 补丁，UEFI/DarwinBoot + 原厂 IPSW 用户态 | ramfb + IOMFB 替身 + QuartzCore；Metal API 替身桥（m2bridge→host replay） | **是（Windows 原生 x86 + TCG）** | **iPadOS 17.7.11** |

---

## 2. 重叠点（网上已有，我们不是首创）

诚实列出，避免夸大：

1. **自编译 XNU + 原厂 IPSW 用户态**：UniXNU 全系、HakiOS、iosvm 都这么做，不是我们首创。
2. **ramfb + IOMobileFramebuffer 设备替身**：xVanTuring 的 NativeLegacyDisplay、HakiOS/iosvm 的 IOMobileFramebuffer 都是同一思路（给 CA 一个能落地的显示设备替身）。
3. **TCG 在 x86 host 跑 arm64 iOS**：vphone 系、HakiOS、iosvm、reims-vgpu 都做得到。
4. **Metal → Vulkan 的 API 级替身/翻译**：UniXNU 的 AdrenoMetal、vphone 的 metal2vulkan、iosvm 规划的 metal-plugin，都是"不模拟 Apple GPU 指令、在 API/协议层翻译"——这是公开共识路线，不是我们发明。
5. **AppleKeyStore 替身、vmm-present、PMGR 桥、trust cache 处理**：xVanTuring README 已公开，我们独立踩到同类墙。

---

## 3. 差异与突破点（我们独有的部分）

这部分才是可写进 README 的差异化。按"确定程度"排序，不掺水：

### 3.1 组合唯一性（确定）
公开项目里，**没有任何一个**同时满足这四条：
- x86-64 **Windows 原生** host（非 WSL、非 Linux）；
- **QEMU TCG**（无硬件虚拟化、无 Mac GPU）；
- **iPadOS 17.7.11 / 21H461** 自编译 XNU + 原厂用户态；
- 对着**显示提交链**做深度取证。

最接近的两个：vphone-windows 是 x86 Windows + TCG 但**跑 iOS 26/27 且用改过的 PCC 固件**；UniXNU-qemu 是 iPadOS 17.7 但**主力 Apple Silicon HVF + Mac GPU**。我们卡在两者中间的空白处。

### 3.2 方法论资产（确定，且这是最实的贡献）
- **有效结论账本（STATE-LEDGER）**：把 62 天每条结论标成"有效/作废/互斥未决"，作为单一事实来源，强制"开工先读账本、提案前查是否作废"。公开项目没有把"研究过程的可证伪性"做成结构化资产的先例。
- **防错备忘录（CHECKLIST，399 条）**：预注册判据、负样本自测、复刻对齐——这些是为了防止"把历史做过的事当新发现"（我们自述至少犯过 11 次）而建立的纪律。
- **"风味饮料"红线**：明确拒绝画假 UI / 灌测试图案冒充真帧，判据必须对引导菜单图返回失败。这个自我约束在出帧类项目里少见。

### 3.3 一手逆向深度（确定）
- 把卡点收敛到具体符号与指令：`render_for_time` 的 path B、`clone_update` 的提交出口、`CA::Render::Update+0x1c8`、`sel=3=0`、`ignore_update_p`。
- 用 gdb host-only 断点（Z1）不写 guest VA 就绕开"用户 VA 够不到"的限制，实测 display 链 Start 成功。
- 字形 atlas / tile 内联字节（§89.142）与 IOSurface Mach port 两条像素载体的区分——纠正了"只看 port 就以为没像素"的观测裂缝。
- 38 个真 shader 名、tile 管线通过、零断言——替身桥能跑真命令流的证据。

### 3.4 工具链（确定）
- 一套 dyld shared cache 定位/反汇编/symbol 化工具（`_dsc_where` / `_dsc_disasm` / 全局 symoff→subcache 映射）。
- 一大批内核态只读探针（P50/P93/MACHMSG2FIX/PATHPROBE/Z1 系列）与 host copyback 判据脚本（`run_nogdb_clean.py`）。
- m2bridge 录制桥 + host replay（虽按写死判据判死，但作为"负结果工具"有复用价值）。

---

## 4. 要坦白的边界（避免夸大招黑）

- **我们没有出帧**，也没有一个能交互的 iOS 桌面。任何"我们做成了 iOS 虚拟机"的说法都是假的。
- 我们**不是** Corellium 那种完整虚拟化，也不是 vphone 那种能开 Safari 的成品系统。
- 我们的贡献是**研究记录 + 方法论 + 卡点定位**，最适合以"研究档案 / 负结果库"形式开源，而不是"又一个 iOS 模拟器"。
- 与 xVanTuring 的重合度最高（都是 iPadOS 17.7 + 自编译内核 + 原厂用户态），我们的增量是 x86/TCG/Windows host + 显示链取证深度，**不是**把它的方案跑得更好（它用 Mac GPU 已经出帧了）。
- 合规：项目涉及 Apple 私有二进制的逆向分析（dyld cache、AMFI/trustcache、签名链），仓库只放自研脚本与文档，**不放**任何 Apple 二进制、IPSW、内核镜像、第三方版权源码（见 `THIRD-PARTY-可复现清单.md`）。

---

## 5. README 可直接使用的差异化段落（草稿）

> **What this is.** A 62-day research archive attempting to boot a real iPadOS 17.7.11 (21H461) XNU kernel with its original userland on Windows / x86-64 / QEMU TCG, and to get native framebuffer output. This is **not** a working iOS VM: the framebuffer is still blank, and the authoritative blocker is documented in `docs/STATE-LEDGER.md`.
>
> **How this differs from public work.** UniXNU-qemu boots the same iPadOS 17.7.11 userland but relies on Apple Silicon HVF and a Mac GPU for Metal. vphone-windows runs on x86 Windows + TCG but targets iOS 26/27 with modified PCC firmware. HakiOS/iosvm use TCG + self-compiled XNU but stop at iOS 16.5. This project is the intersection none of them occupy: **x86 Windows + TCG + iPadOS 17.7.11 + deep display-submission forensics**.
>
> **What we actually contribute.** Not a working framebuffer, but a falsifiable research record: a single-source-of-truth conclusion ledger, a 399-entry anti-pentest checklist with pre-registered verdicts and negative-sample self-tests, a dyld-shared-cache reverse-engineering toolchain, and a set of read-only kernel probes that pinned the exact CA submission blockers (`sel=3=0`, `render_for_time` path B, `ignore_update_p`). Negative results are kept, not hidden.
>
> **Ethics.** No Apple binaries, IPSWs, kernel images, or third-party copyrighted source are redistributed. See `THIRD-PARTY-可复现清单.md` for reproducible acquisition of build inputs.

---

*资料来源：各项目 GitHub README / 官方文档（xVanTuring/UniXNU-qemu、UniXNU unixnu.com、Corellium 官网/支持中心、vphone-linux/windows、HakiOS、iosvm、reims-vgpu、alephsecurity/xnu-qemu-arm64）。联网检索时间 2026-12-17。*
