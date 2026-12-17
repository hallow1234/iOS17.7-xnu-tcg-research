# XNU / iPadOS GUI 项目资产索引（PROJECT-INDEX）

> ⚠ **时效声明（本次整理追加）**：本文件为 2026-11-22 历史资产盘点，**已被 `NOTES-INDEX-20261211.md` 替代**；其"当前状态"仅反映当时认知，勿作当前判据，保留供历史追溯。

生成时间：2026-11-22 22:50（GMT+8）
性质：**只读盘点 + 结构化索引**。未删除、移动、修改任何既有文件。
目标版本：**iPadOS 17.7.11 / 21H461**（QT：iOS 26 是最终目标，17.7 完成前不可启动、不可混淆版本）。
当前状态：内核启动已跑通；**GUI 未出画面**（`commits=0`），`xnu_verified=false`。硬判据：`commits != 0` 且帧哈希变化。

---

## 0. 一句话现状（截至 §255.13，2026-11-23 17:xx）

SpringBoard 主线程阻塞在发给 **lsd（com.apple.launchservices）** 的同步 XPC
`getServerStore*WithCompletionHandler:`（§245.6 A5STR 服务名铁证，§248.1 最终恢复"同步 XPC"定性）。
内核 mach IPC reply 机制正常（§244，72 条 send `mr=0`）。
⇒ 卡点不在内核 IPC 层，在 **lsd 用户态为何不产出 getServerStore 结果**。

**§251–253 静态方法打开黑盒**：服务端实现在 CoreServices（不在 lsd 独立二进制），
逻辑链 = GetServerStore → `_LSServer_CopyLocalDatabase`(检查 seeded) → unseeded 走 recovery rebuild →
`_LSCreateStoreWithFileContents` → 回调 completion。§253 用 gdbstub Z0 断点（字节级验证地址）
实测：completion 回调 / CopyLocalDatabase 返回 / unseeded 判词三处**900s 全零命中**
（地址/slide/gdbstub/系统存活均已逐一排除），硬结论=getServerStore 服务端"产出 store/回调 completion"
三段代码**未执行**。判据 A（缺数据有解）vs B（TCG 真墙）**仍未判定**——lsd 是"没走到"还是"卡在建库前置"
现有手段区分不了。下一步须在更早的确定执行点（服务端 XPC 接收入口）下断点确认请求是否到达 lsd。

**已作废、勿再引用**：§246"iconservicesagent listener 不 dequeue 消息"（§247.1 P48KQ 语义读反，已翻案）；
§249.3"lsd 卡在 persona/锁"与 §250 初稿"lsd 卡在 kevent 是死因"（§250 自查纠正：kevent_id+bh16
是 libdispatch workloop 的**健康空闲态**，§152.2 早已定案）。连续 §246/247/249/250 四次同款翻案
印证"线程停在 syscall X ⇒ X 是死因"的判据不可靠；§253 已严格防止第 5 次翻案。
**§254–255.10 最新**：Z0 六断点多轮取证，脚本连续暴露 3 个 bug，所有旧判词作废。§255.3 观察窗被 guest 启动吃掉（已修）；§255.4 continue 的 stop 包被吞（已修）；§255.5 第四轮发现三个决定性 bug——① resume 记录命中后未再发 `c`，guest 被冻结 600s（致前几轮全部"零命中/ROUTE NOT TAKEN"作废）；② 机制对照点 kevent 是共享 syscall VA，stop 包 `p01`=pid1 非 lsd，不可归因；③ z0 缺 `,4`（E22）。v5 重构（`patch_probe_v5.py`）：drive loop 每 stop 记录后立即恢复、新增 pid 归因（只认 pid==lsd）、z0 格式修正、verdict 重写；离线回放 `replay_v5.py` PASS。**当前真实状态：lsd 是否调用 getServerStore handler 仍未被任何可靠取证回答**；第五轮 v5 发现 Bug D（共享 kevent 断点风暴 0.4s 耗尽 max_hits、饿死目标端点）；v6 修为 mech one-shot + OTHER 不计 max_hits，回放 PASS；第六轮 v6 首版干净跑满 600s（A–D bug 全规避、guest 存活 50129 行），但发现 Bug E：lsd_pid 单次固化=97，97 启动期一次性 abort(signal 6/BRK, line5378)后 respawn 成健康 pid=101，其命中全被误判 OTHER。**意外实质线索**：内核 EXITPROBE 抓到 lsd 完整符号化栈——libsystem_c abort() ← CoreServices+0xcf6cc/+0xd475c ← libdispatch ← CoreServices+0x397a0/+0x3927c/+0xcf914/+0x12a344，静态 strrefs 显示 LS 数据库 mapdb/schema 迁移/HMAC 校验链（`Failed HMAC validation; lsd may have crashed`、`_LSDispatchWithTimeout` 超时同步等待）。**已修正**：abort 仅 1 次，是一次性启动事件非崩溃循环；respawn 后 lsd 健康但 commits 仍=0，故 abort 非充分病因。**§255.10 首个不依赖 gdbstub 的硬结论（第六轮现成日志 IPC 对账）**：lsd 服务健康（注册成功、收 59 条消息、IPC 通畅，排除"起不来"）；但 lsd 全轮仅发 2 条 reply（pid=97 为 0），收到的 3 条 264/272 字节 getServerStore 请求**有去无回**。与内核源码 mach_msg.c P60 注释"272-byte request handed to lsd ... and lsd never sends anything again"互证。**卡点锁定：请求已送达 lsd，卡在 lsd 内部——收到请求后不产生/不发送回复**（可能 completion 前 abort/卡在 _LSDispatchWithTimeout 同步等待或数据库未 seed）。一次误判已纠正：ChatKit 的 getServerStoreBlockingWithCompletionHandler selector 被排除。下一步用内核 comm 采样高频抓 lsd 主线程 pc 定位内部停点。历史自查误判已纠正：P93SAMPLE 的 93 是 tag 非 pid；"lsd 卡 dyld"为单帧误判（§21593）。

**因果干预已全封死**：强制唤醒/伪造超时(§198→自杀)、伪造合法 reply(§231→无模板)、
patch SB 绕过(§204)、补 persona(§249→不复现)、启动通知(§175→无效)、dyld interpose(§178/181/227/234/235→证否)。
**红线**：iOS 26 在 17.7 完成前不可启动、不可混淆。

---

## 1. 权威文档链（按优先级读）

| 文件 | 大小 | 作用 | 时效 |
|---|---:|---|---|
| **HANDOVER-XNU-20261109.md** | ~1.94 MB / ~29110 行 | **唯一权威**：§1–§255.13 全部调查记录、判据、翻案、方法教训 | 最新 §255.13（11-23 17:xx，加 LSDROP 状态日志、重建内核 ee2bdc1c、部署 esp265-lsdrop、弃 gdbstub 改纯串口取证运行中）；双端 sha `377c8962` |
| PLAN-GUI-20261120.md | 6 KB | GUI 卡死三阶段方案（A 拿服务名 / B 止血 / C 对症 / D 边界） | 11-20；**阶段 A 已由 §245.6 用 A5STR 完成**（走内核路线非离线 A1-A4） |
| cfprefsd_reply_路径_反编译.md | 9 KB | cfprefsd reply 路径人工反编译伪 C | 11-21；注意 cfprefsd 线已被 §244 封死，作历史参考 |
| WORKSPACE-INVENTORY-20261109.md | 19 KB | 早期空间/产物清单（只读盘点范式） | 11-09，部分内容过时（磁盘数字/进程状态） |
| CLEANUP-MANIFEST-20261109.txt | 21 KB | 可清理候选清单（**一个都没执行**） | 11-09 |
| DAILY-ACHIEVEMENTS-20261117.html | 16 KB | 阶段成果可视化 | 11-17 |
| **PROJECT-INDEX-20261122.md**（本文件） | — | 当前资产地图 + 快速定位 | 11-22 |

**HANDOVER 双端**：`$PROJECT\HANDOVER-XNU-20261109.md` 与 WSL `$BUILD_ROOT/HANDOVER-XNU-20261109.md`
sha 一致（`19d6a8722f14ef94`）。历史 .bak 共 140 份，均为中间快照，不作权威。

---

## 2. 方法手册（血泪教训，动手前必读）

这些是反复翻案的根源，编号对应 HANDOVER 章节：

1. **地址先减本轮 slide**（§185/§190/§243）：串口里是运行时地址，查符号表前必须减本轮 `slide`（每 boot 不同）；把运行时基址当 unslid 基址会解出错误符号。
2. **禁止跨轮拼接证据**（§242）：不同 boot 的探针配置/地址/slide 不同；"零 reply"（§201）与"reply 一直在回"（§241）的矛盾就是跨轮配置差异，非事实冲突。
3. **采样目标要看 boot-arg**（§245.2）：`native_task_sample=cfprefsd` 时 P118 栈全是 cfprefsd，看不到 SpringBoard。裁决主线程问题前先确认采样目标。
4. **srpsent 是瞬时标志**（§244.1）：收到消息即 reset，"恒 0"不能证明 reply 从未产生；判 send 成功与否要看 `ipc_kmsg_send` 的真实返回码 mr（SRCSEND 探针）。
5. **"发送意图"≠"成功入队"**（§244.2）：P48REPLY/CFSEND/ALLREPLY 都挂在 send 之前，只能证明"准备发"，不能证明入队。
6. **fp 链会掺沙子**（§186.3）：arm64 大量省略帧指针；判据是"返回地址前一条指令必须是 bl/blr"，否则不是真返回点。
7. **探针绝不能抛异常 / 不能改目标**（§67/§184）：远程线程调真代码会踩目标堆锁，把目标进程直接搞死；观测轮次只读，remote 实验默认 gate 关。
8. **补丁放进目录 ≠ 生效**（§管线铁律）：构建会跳过未 `git apply` 的补丁；boot 前查内核字符串 marker（本轮 A5STR/SRCSEND 都做了 marker 核验）。
9. **单变量、可回滚**（PLAN-GUI）：每轮只改一件事；内核探针加 boot-arg gate；不改 guest 文件系统。
10. **交付纪律**：真内核真跑通；禁止假 UI / 外观仿真冒充交付；卡在研究级障碍就正面啃或诚实报告。

---

## 3. 当前有效产物（最新一轮）

### 3.1 内核
- 当前内核：`$BUILD_ROOT/qemu/kernel/kernel.macho`，sha **`580af22cff9742b7...`**（含 A5STR 探针，11-22 22:38 编译）。
- marker：`A5STR tag=0x93`×1、`P118STACK`×1（已核验）。
- 上一版 `6917bf04...`（SRCSEND，仍可用，esp259）；更早 `7de6dd0f...`（ALLREPLY，esp258）。
- 备份内核 20+ 份（`kernel.macho.bak-*`），不删。

### 3.2 ESP（242 个，最近有效）
| ESP | 内核 | 用途 | boot-arg 关键点 |
|---|---|---|---|
| **esp261-a5str** | 580af22c | A5STR 拿服务名（当前主线） | `native_task_sample=SpringBoard` + 全部 reply 探针 |
| esp260-sbstack | 6917bf04 | SpringBoard 主线程栈重采（§245.4） | 只把采样目标翻成 SpringBoard |
| esp259-srcsend | 6917bf04 | SRCSEND 决定性实验（§244） | `native_task_sample=cfprefsd` |
| esp258-allreply | 7de6dd0f | ALLREPLY 全进程探针 | `native_allreply=1` |
| esp257-cfsend | — | CFSEND 探针 | — |
| esp251-sbwait | — | SB 主线程 send 目标 / cfprefsd 接收快照 | `native_sbmainsync=1 native_cfpreq=1` |
| esp234-stackwalk | 920a693b | §190 P118 内核栈遍历（历史裁决点） | `native_task_sample=SpringBoard` |

### 3.3 关键日志轮次（412 个 probe-*，最近有效）
| 轮次 | 结果 | 结论章节 |
|---|---|---|
| **probe-a5str-20261122-223831** | 服务名 `com.apple.launchservices` ×28 + getServerStore selector | §245.6 |
| probe-sbstack-20261122-222228 | 20/23 拍主线程复现 FBSystemShellInitialize 链 | §245.4 |
| probe-srcsend-20261122-220905 | 72 条 send `mr=0`，reply 机制正常 | §244.5 |
| probe-allreply-smp2-20261122-190629 | 多核对照，翻案 TCG 单核假设 | §241 |
| probe-oolscan-20261120-185701 | OOLSCAN 服务名探测，P48REPLY 61 条 | §243 |
| probe-m3device-20261119-233625 | §186/§190 主线程链原始样本（slide 0xa5ec000） | §186/§190 |

---

## 4. 代码工具（1140 个脚本，按用途分类）

均位于 `$PROJECT\tools\`。绝大多数是一次性补丁/分析脚本，**按前缀即可识别用途**：

| 类别 | 数量 | 前缀/命名 | 说明 |
|---|---:|---|---|
| 补丁应用 | 122 | `_apply_p*` | 把探针补丁应用到内核源码（历史累积） |
| ESP 构建 | 72 | `_make_esp*` | 从基线 ESP 派生新 ESP（含内核/ boot-arg） |
| 跑机 | 60 | `_run_esp*` | QEMU 启动脚本 |
| 文档碎片 | 44 | `handover_section_*` | HANDOVER 中间章节（已并入主文档，历史） |
| handover 追加 | 39+ | `*_append_handover_*` / `append_handover_*` | 写文档的辅助脚本 |
| patch 探针 | 14 | `patch*.py` | 往内核源码注入探针（当前有效见下） |
| probe 探针 | 30 | `probe*.py` | 用户态/运行时取证 |
| run 跑机 | 12 | `run_*.py` | **当前主线跑机脚本**（见下） |
| analyze 分析 | 47 | `analyze*.py` / `_analyze*` | 日志解析 |

### 4.1 当前主线工具链（§244–245，最新且有效）
| 工具 | 作用 |
|---|---|
| `patchSrpSendRC.py` | 注入 SRCSEND 探针（抓发往 srp 的 send 真实 mr） |
| `patchA5Str.py` | 注入 A5STR 探针（读主线程栈指针指向的 ASCII → 服务名） |
| `run_srcsend.py` / `analyze_srcsend.py` | SRCSEND 跑机 / 分析 |
| `run_sbstack.py` / `analyze_sbstack.py` | SpringBoard 主线程栈重采 / 符号化 |
| `run_a5str.py` / `analyze_a5str.py` | A5STR 跑机 / 字符串提取 |
| `_make_esp_srcsend.sh` / `_make_esp_a5str.sh` | ESP 构建 |
| `run_allreply.py` / `analyze_allreply.py` / `run_allreply_smp2.py` | ALLREPLY 探针（历史翻案用） |
| `_name_p118_chain.py` / `_name_p118.py` / `_analyze_sbstack.py` | P118 帧链符号化 |

**复用范式**：`run_*.py` 内 QEMU 命令形状统一（QEMU + edk2 + RAW/DMG + ESP + shared-window），
新实验只改 ESP 路径、输出前缀、SECS、boot-arg；`_make_esp_*.sh` 从上一版 ESP 复制 + 换内核/ boot-arg。

---

## 5. 构建与运行环境

- **WSL**（Ubuntu）：`$BUILD_ROOT/qemu/` 为构建树根。
- **内核增量编译**：
  ```
  cd /mnt/c$HOME/WorkBuddy/2026-10-17-13-37-40/tools/native-init
  export PATH="$HOME_LINUX/unixnu-tools-shim/bin:$PATH"
  export NATIVE_LLVM_PREFIX=$UNIXNU_TOOLCHAIN/llvm
  python3 build_display_kernel.py kernel
  ```
  产物 sha 从日志尾部读；编译约 10–45s（增量）。
- **ESP 结构**：`<esp>/EFI/UniXNU/{unixnu.toml, Payloads/kernel.macho}`。boot-arg 在 toml 的 `args = "..."` 行。
- **跑机**：`python3 tools/run_*.py`，后台运行，输出 `run/probe-<name>-<timestamp>/serial.log`。
- **镜像**：RAW `$BUILD_ROOT/qemu/tree/.cache/firmware/target-volumes/044-76040-038.raw`；
  DMG `.../044-76034-038.dmg`；IPSW 21H461（iPad Pro HFR）。
- **符号化**：dyld shared cache 全在本地（3GB+），`_dsc_*.py` 系列工具；注意 slide 与 subcache 映射完整性。

---

## 6. 待办与边界

**主线（决策点，非自动继续）**：§248.4 + §250 已确认纯观测 + 因果干预两条路都到边界。
不要再用"线程停在 syscall X ⇒ X 是死因"跑常规探针（四次翻案）。
真正未闭合：lsd 用户态 getServerStore 为何不回调——内核看不到该分支决策（§229.8/§231）。
需要用户二选一：① 投入能区分"正常空闲 vs 病态等待"的新型取证（成本高、成功率未知）；
② 保持 17.7 主线等待新思路（iOS 26 在 17.7 完成前不可启动）。本文件不擅自选。

**边界（写进任何结论）**：
- 内核启动已跑通，这是已达成目标；GUI 出画面是额外目标。
- 若 lsd 链路多轮仍无解，明确报告边界，不无限试；不做假 UI 冒充交付。
- 磁盘：$APPLE_DRIVE\ 余量曾报 116G，注意不要无限累积 124MB 的内核/ ESP（当前 242 ESP + 412 轮次已占相当空间）；清理需用户逐项确认（见 CLEANUP-MANIFEST）。

**版本纪律**：全程 iPadOS 17.7.11 / 21H461；iOS 26 在 17.7 完成前不启动、不混淆。
