# 引用与继承声明 · Provenance

开源诚信要求写清楚：哪些是**我们原创**，哪些**借鉴/继承**了别人，哪些是
**第三方资产**。本文件逐项说明。一句总纲：

> 主项目（本研究档案）**没有复制任何人的代码进仓库**；它引用的是思想、
> 方法和公开事实。唯一带"继承"性质的代码在**子项目 apfs-seed-lab**，
> 且它继承的是构建流程与格式知识，不是把别人的源码搬进来。

---

## 一、主项目（本仓库）引用/继承了什么

### 1. UniXNU（最重要的上游，思想与构建链继承）
- **是什么**：开源项目，把 XNU 内核移植到 Linux/QEMU 环境（作者 tihmstar 等）。
- **我们引用/继承的**：
  - 构建与引导链思路（UEFI → DarwinBoot → XNU hand-off）；
  - `qemu_root_defconfig` 里"需要一个可写 APFS Data seed"这个前提；
  - `packed_ramdisk.py`、`offline-owner-systemos-mount.patch` 等流程的**方法**；
  - 成功对照物 UniXNU-qemu 的具体配置（同一 iPadOS 17.7.11 用户态）。
- **边界**：本仓库**不含 UniXNU 源码**；只记录我们自己的实验、探针和结论。
  UniXNU 有自己的许可证，见其上游仓库。
- **关系定性**：**继承构建方法 + 用作对照物**，非复制代码。

### 2. Apple（事实来源，非代码继承）
- **引用的是公开格式事实**：APFS 的 NXSB/APSB 结构、Fletcher-64 校验、
  `initWithBundleIdentifier:fetchingPlaceholder:error:` 等系统行为——这些来自
  对 IPSW / dyld shared cache 的**独立逆向观测**，不是抄某份代码。
- **边界**：不含任何 Apple 二进制、IPSW、内核镜像、dyld cache。
- **关系定性**：**逆向观测对象**，非继承。

### 3. 第三方参考项目（只借鉴思路，未复制代码）
| 项目 | 许可证 | 我们借鉴什么 | 是否进仓库 |
|---|---|---|---|
| **Stela** (`tylertms/Stela`) | GPL-2.0-or-later | Metal→GPU 前端/驱动架构思路 | 否，只给复现方法 |
| **guPu / metal2vulkan** | 版权不明 | Metal AIR→SPIR-V→M2VR stream 的翻译方法 | 否，只留方法说明 |
| **Corellium** | 商业闭源 | 仅作能力对照（ARM 真机 hypervisor） | 否 |
| **vphone-windows / HakiOS / iosvm** | 各自开源 | 仅作公开项目对比 | 否，见 COMPARISON |
| **默认.metallib** | Apple 官方 | 真 Metal 库的行为参照 | 否，给哈希提取法 |

逐项获取方法与校验和见 [THIRD-PARTY-REPRODUCIBLE](THIRD-PARTY-REPRODUCIBLE.md)。

### 4. 完全原创（无任何外部继承）
- 62 天的实验设计与执行、有效结论账本（STATE-LEDGER）、
  399 条防错清单（CHECKLIST，含预注册判据+负样本自测）、
  只读内核探针方法、卡点证据地图、DSC 逆向工具链（`_dsc_*`）、
  以及"把负结果也保留"的研究方法本身。

---

## 二、子项目 apfs-seed-lab 继承了谁

> 子项目是**独立仓库**（`apfs-seed-lab-github-v030.zip`），与主仓库并存。
> 它的 README 已写明来源，这里汇总成一句话清单。

- **继承 UniXNU 的**：`qemu_root_defconfig` 前提、packed ramdisk 打包思路、
  `scripts/unixnu/util.py` 的 lzfse 查找约定、`xcrun` 是 UniXNU 自有工具这一点。
- **继承 Apple 格式的**：从 IPSW 取现成 APFS 容器重打标签的思路、NXSB/APSB
  checkpoint 重封（Fletcher-64）、从 decmpfs type 4 读 FS 树。
- **独立原创的**：`apfs_rw.py`（纯 Python APFS B-tree 写者）、
  用真 `apfs.ko` + kcrctab 匹配绕开 errno 92 墙、`write_prefs_via_apfs.py`
  写首次安装偏好并做 checkpoint 自洽 + remount 复核。
- **明确不继承/不含**：不含 Apple 固件、不含 UniXNU 源码、`apfs.ko` 是注入
  (`--packed-module`) 不 vendored。见子项目 README 的 Ethics 段。

### 子项目的目标有没有先例？（2026-12-17 联网核查）
目标定义：**不依赖 macOS / hdiutil / diskutil，在 Linux/WSL 上生成一个能被真
XNU 内核挂载的可写 APFS Data 卷 seed**。核查结论分三层：

- **同目标的公开先例：没有找到。** UniXNU 官方 userdata 指南原文明确写
  "扩大 Data 种子（第 4 步）需要 macOS 的 `hdiutil` 和 `diskutil`"；
  `seed-data-grow.py` 靠 hdiutil 连接镜像、diskutil 调整 APFS，根卷 UUID 也要
  在 Mac 上用 `diskutil apfs list` 查。也就是说上游自己的 Data seed 生成链
  **依赖 macOS**，这正是本子项目要去掉的前提。
- **相邻先例（不同目标）**：UniXNU 各设备移植（sirius/muyu/sheng 等）确实在用
  Data seed 并让真内核挂载，但 seed 本身来自 macOS 构建或在线 resize；
  apfs-fuse / libfsapfs / linux-apfs 等第三方实现偏只读或实验性，未见"生成可被
  iOS 17 XNU 挂载的 Data seed"的公开成功记录；越狱社区（checkra1n/palera1n）
  走的是 macOS 侧工具。
- **结论**：**"Data seed 让真 XNU 挂载"这件事有先例（UniXNU 生态）；
  "纯 Linux/WSL、无 Mac、重打 Apple 现成容器标签来生成该 seed"这条具体路径，
  在公开资料里没有找到先例**。这是子项目相对上游的真正差异点，而非"首次有人
  让 XNU 挂 APFS"。核查来源：unixnu.com/zh/guide/userdata 及 UniXNU-sirius/
  UniXNU-muyu 公开文档。

---

## 三、法律边界（一句话）
引用思想与公开事实不产生再分发义务；本仓库与子项目都**不含第三方版权代码本体**。
Stela(GPL) 只被"借鉴思路"，因此本仓库不受 GPL 传染。若对未来某处不确定，
以 THIRD-PARTY-REPRODUCIBLE 与各上游 LICENSE 为准。
