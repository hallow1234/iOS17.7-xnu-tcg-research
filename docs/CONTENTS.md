# 仓库内容总览 · What's in this repo

按类别列出全部内容。所有文件均为**文本**（文档/脚本），无任何 Apple 二进制、
IPSW、内核镜像或第三方版权源码。

## A. 入门与导航（先读）
| 文件 | 作用 |
|---|---|
| `README.md` | 项目一句话定位、达成/未达成、中英双语 |
| `docs/README-GUIDE.md` | 中文导读：30 秒 / 5 分钟 / 30 分钟 / 深入 阅读路线 |
| `docs/GLOSSARY.md` | 术语表：把 `sel=3`、`nzrgb`、`§89`、`卡点C` 翻成人话 |
| 本文件 `docs/CONTENTS.md` | 就是这份分类总览 |

## B. 结论与证据（核心研究资产）
| 文件 | 作用 |
|---|---|
| `docs/STATE-LEDGER.md` | 有效结论账本：58 条，只记经一手验证的结论 |
| `docs/HANDOVER.md` | 完整交接日志（2.2 万行，530 节，append-only，按需查） |
| `docs/CHECKLIST.md` | 399 条防错清单：带预注册判据与负样本自测 |
| `docs/BLOCKER-EVIDENCE-MAP.md` | 卡点证据地图：当前卡在哪、逐条证据 |
| `docs/REVIEW-2026-12.md` | 12 月审查复盘：方法论纠错记录 |

## C. 评估与对比（这份研究值不值）
| 文件 | 作用 |
|---|---|
| `docs/VALUE.md` | 对相关工程有益吗：能复用什么、不能做什么 |
| `docs/COMPARISON.md` | 与 UniXNU / Corellium / vphone / HakiOS 的重叠与差异 |
| `docs/ACHIEVEMENTS.html` | 62 天全周期成果盘点（可视化纪念页） |
| `docs/NOTES-INDEX.md` | 笔记索引 |
| `docs/PROJECT-INDEX.md` | 项目索引 |

## D. 合规与发布
| 文件 | 作用 |
|---|---|
| `docs/THIRD-PARTY-REPRODUCIBLE.md` | 第三方资产可复现获取方法（不放本体） |
| `docs/PROVENANCE.md` | 引用与继承声明：用了谁的思想/代码，哪些原创 |
| `docs/UPLOADING.md` | GitHub 上传教程（小白版，三种方法） |
| `docs/DESCRIPTION.md` | 仓库简介文案（含 AI 生成声明，可复制到 About） |
| `docs/LICENSE-DOCS.md` | 文档许可 CC BY 4.0 |
| `LICENSE` | 代码许可 MIT（仓库根） |
| `.gitignore` | 排除 Apple 资产/隐私/构建产物 |

> 内部审计件（脱敏报告、文件清单、许可决策记录）由维护者本地留存，不在本仓库内。

## E. 可复用工具（能独立运行）
位于 `tools/`，均有中文文件头说明，纯标准库或明确依赖：
- `_dsc_read.py` / `_dsc_disasm.py` / `_dsc_where.py` / `_name_frames.py`
  —— dyld shared cache 读取/反汇编/符号定位四件套
- `make_metal_stubs.py` —— Metal API stub 生成器
- `qemu-metal-host-wire.py` —— host Metal→Vulkan 桥接配置
详见 `tools/README.md`。

## F. 研究归档（不可独立运行，仅作记录）
位于 `tools/research-archive/`：一次性探针、依赖本机 Linux 家目录的巨型脚本，
保留作为方法记录，**别人拿去跑不起来**，已明确标注。
