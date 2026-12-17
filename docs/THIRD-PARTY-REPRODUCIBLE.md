# 第三方资产可复现清单（不进仓库，给出获取方法）

> 原则：仓库只放**自研**内容。第三方版权资产一律不放二进制/源码本体，
> 但每项给出**可验证的重新获取方法**（上游地址 + 固定版本 + 校验和），
> 让任何人能重建研究环境。校验和均为本地副本实测 sha256。
> 生成：2026-12-17 · 半长期任务第 2 轮

---

## 1. Stela（GPU/驱动参考实现）

- **本地路径**：`ref/Stela-main/`（5943 文件）、`ref/Stela.zip`（24.7 MB）
- **许可证**：GNU GPL-2.0-or-later（部分组件 GPL-2.0-only / GPL-3.0-or-later，见 NOTICE）
- **为什么不进仓库**：GPL 传染性 + 非我方版权。放进来会让整个仓库被迫 GPL，且我无权再分发。
- **如何复现**：
  ```bash
  git clone https://github.com/tylertms/Stela
  cd Stela && git checkout <记录用的 commit>   # 见下方备注
  ```
  - 本地 zip sha256：`bc6745042d337c71f582156ab3a8cf46…`（完整值见 `sha256sum ref/Stela.zip`）
  - 备注：本地副本来自 releases page 的 zip，无 git 元数据；正式仓库应记录精确 commit 或 tag 以固定版本。
- **用途**：Metal→GPU 前端、驱动架构参考。我们只借鉴思路，未复制代码进自研产物。

## 2. guPu / metal2vulkan（翻译与工具链参考）

- **本地路径**：`ref/guPu/`（33 文件：stream-gen/*.rs、translate/*.m2vr、*.spv、attempt*.log）
- **来源**：第三方翻译工具链片段，含 `default.metallib` 与生成的 SPIR-V/M2VR 样本
- **为什么不进仓库**：来源为第三方研究产物，版权不明；`.m2vr`/`.spv` 是中间产物。
- **如何复现**：
  - `stream-gen/*.rs` 与 translate 流程：由 metal2vulkan 工具链生成，参考 `unixnu-port/tree/.cache/gpu-reference/metal2vulkan/`（本机缓存副本）。
  - 仓库内保留**方法说明**（如何把 Metal AIR 翻成 SPIR-V、如何构造 M2VR stream），不放生成物本体。

## 3. default.metallib（Apple 官方 Metal 库）

- **本地路径**：`ref/guPu/default.metallib`（9.6 MB）
- **sha256**：`606f913adf520420f9b4bb666efb782a…`（账本 §89.152.F 记录同一值，确认真库）
- **为什么不进仓库**：Apple 版权二进制，不得再分发。
- **如何复现**：从目标 iOS 17.7.11 IPSW / dyld shared cache 的 Metal 库中按哈希提取；脚本见 `tools/` 中 DSC 相关工具（脱敏后放入仓库）。

## 4. 大二进制资产（构建/内核产物）

| 资产 | 大小 | 处置 | 复现方法 |
|---|---|---|---|
| `build/cross-probe-bundle-v10/QemuMetal`、`.signed` | ~50 MB | 不进 | 由 `_make_m2bridge_plugin.py` + 编译链从源码重建；给出构建命令 |
| `kernel.macho.gpuaddon.*`、`kernel/bzImage` | 13 MB / 16 MB | 不进 | 内核重编脚本 + boot-args 记录在 docs |
| `tools/Module.symvers.kallsyms-fake` | 11 MB | 不进 | 构建副产物，构建时生成 |
| IPSW / 内核镜像 / keys | 大 | 不进 | 说明从 Apple 官方 IPSW 获取 + 解包脚本，仓库不含本体 |

---

## 校验方法（写入仓库 README）
任何人克隆后，可对照本清单的 sha256 验证自己获取的第三方资产是否与研究时一致：
```bash
sha256sum <文件>   # 与清单前缀比对
```

## 边界
- 本清单只解决"第三方资产如何复现"，**不解决隐私清理**（535 个个人路径文件另由脱敏流程处理）。
- 授权绕过 / DRM 相关（ohook 等）不在本清单，属默认排除档，且不提供复现方法。
