# iPadOS 17 on x86/TCG — 一份可证伪的研究档案

[English](#english) · [中文阅读导航](docs/README-GUIDE.md) · [术语表](docs/GLOSSARY.md)

> **一句话**：这是一份关于 x86/TCG 上 iPadOS/iOS XNU 虚拟化的研究档案，
> 由 AI 辅助生成与整理。内容为结构化证据、可复现方法与可复用工具。
>
> **One line**: A research archive on iPadOS/iOS XNU virtualization under QEMU
> TCG on x86, written and organized with AI assistance — structured evidence,
> reproducible methods, and reusable tooling.

## 关联子项目 · Companion repo

**apfs-seed-lab** —— 在 Linux/WSL 上生成可被真 XNU 内核挂载的 APFS Data 卷
（本项目里唯一完整成功、独立成库的子模块）：
`https://github.com/<YOUR_USERNAME>/apfs-seed-lab`（占位，建好子项目仓库后替换用户名）。

## 关于 AI 生成 · AI-generated content

> **本仓库内容由 AI 辅助生成与整理。** 研究、决策和一手实验由项目作者主导；
> 文档撰写、结论归档、脱敏审计、可复现打包与仓库整理由 AI（WorkBuddy，
> Tencent Hunyuan 模型）协助完成。**负结果与纠错记录均如实保留，未经 AI 美化。**
>
> **English:** This repository was **written and organized with AI assistance**
> (WorkBuddy, Tencent Hunyuan). Research direction, decisions and hands-on
> experiments were led by the author; AI helped draft documents, maintain the
> conclusion ledger, run redaction audits and assemble the release. Negative
> results and corrections are preserved verbatim, not sanitized.

## 先读这里 · Start here

| 你想知道 | 去哪看 |
|---|---|
| 仓库里都有什么（分类清单） | [CONTENTS 内容总览](docs/CONTENTS.md) |
| 这项目到底做了什么、没做成什么 | [README-GUIDE 导读](docs/README-GUIDE.md) |
| `sel=3`、`nzrgb`、`§89`、`卡点C` 是什么意思 | [GLOSSARY 术语表](docs/GLOSSARY.md) |
| 当前卡在哪、证据是什么 | [BLOCKER-EVIDENCE-MAP 卡点证据地图](docs/BLOCKER-EVIDENCE-MAP.md) |
| 哪些结论有效、哪些已作废 | [STATE-LEDGER 有效结论账本](docs/STATE-LEDGER.md) |
| 对别的工程有没有用 | [VALUE 价值评估](docs/VALUE.md) |
| 与 UniXNU / Corellium / vphone 有何不同 | [COMPARISON 对比](docs/COMPARISON.md) |
| 引用了谁、继承了什么 | [PROVENANCE 引用与继承声明](docs/PROVENANCE.md) |
| 仓库简介文案（可复制到 GitHub） | [DESCRIPTION 描述文案](docs/DESCRIPTION.md) |
| 工具怎么用 | [tools/README.md](tools/README.md) |

## 达成 / 未达成（如实）

**达成了**：真内核启动到 EL0、真用户态 exec、显示驱动 probe、GUI domain 建立、
backboardd 连屏、38 个真 Metal shader 走完替身管线、tile/atlas 出现真像素。

**没达成**：**没有一帧画面**。CoreAnimation 客户端从不提交带边界的显示缓冲区
（`sel=3=0`），主线程卡在启动早期的同步 XPC 等待里，`frame_count` 全程为 0。
胜判标准（present + scanout 双侧 `nzrgb>0`）始终 **NOT YET**。

## 这个仓库的价值

不是能跑的系统，而是一份**可证伪的研究档案**：单一事实来源的结论账本、
399 条带预注册判据与负样本自测的防错清单、dyld shared cache 逆向工具链、
以及把具体卡点钉死的只读内核探针。**负结果一律保留，不藏。**

## 合规

本仓库不含任何 Apple 二进制、IPSW、内核镜像、dyld cache 或第三方版权源码。
构建输入的获取方法见 [THIRD-PARTY-REPRODUCIBLE](docs/THIRD-PARTY-REPRODUCIBLE.md)。
所有个人路径已替换为占位符，脱敏审计通过（审计记录由维护者本地留存，不在仓库内）。

## License · 许可

双许可（dual license），均可商用、只需署名：
- **原创工具脚本**（`tools/`）→ **MIT**，见根目录 `LICENSE`
- **文档与研究记录**（`docs/`）→ **CC BY 4.0**，见 `docs/LICENSE-DOCS.md`

第三方代码（Stela=GPL、Apple frameworks、UniXNU upstream）只被引用、不被复制，
获取方法见 `docs/THIRD-PARTY-REPRODUCIBLE.md`。
如需改成 CC BY-NC 或 Apache-2.0，改 `tools/assemble_oss_repo.py` 里的许可常量后重跑即可。

**English:** Dual license — **MIT** for original tools, **CC BY 4.0** for docs and
research records. Both allow commercial use with attribution. Third-party code is
referenced, never redistributed.

---

<a name="english"></a>

## English

**One line:** a **falsifiable research archive**, not a working iOS VM. The
framebuffer is still blank. Over 62 days we booted a **real** iPadOS 17.7.11
(21H461) XNU kernel with its **original userland** on Windows/x86-64 using
QEMU TCG (software emulation) — but never produced a native frame.

- **Achieved**: kernel to EL0, real userland exec, display-driver probe, GUI
  domain, backboardd display connection, 38 real Metal shaders through a
  stand-in, tile/atlas real pixels.
- **Not achieved**: no frame. CoreAnimation never submits a bounded display
  context (`sel=3=0`); the main thread stalls in an early synchronous XPC wait;
  `frame_count=0` throughout. The win condition (present + scanout `nzrgb>0`)
  is **NOT YET**.
- **Contribution**: a falsifiable record — a single-source conclusion ledger,
  a 399-entry checklist with pre-registered verdicts and negative-sample
  self-tests, a dyld-shared-cache RE toolchain, and read-only probes that
  pinned the exact blockers. Negative results are kept.
- **Uniqueness**: no public project combines x86 Windows + TCG + iPadOS 17.7.11
  + display-submission forensics. See [COMPARISON](docs/COMPARISON.md).
- **Ethics**: no Apple binaries/IPSWs/kernel images/third-party source included.
  See [THIRD-PARTY-REPRODUCIBLE](docs/THIRD-PARTY-REPRODUCIBLE.md).
