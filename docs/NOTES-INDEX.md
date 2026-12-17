# XNU / iPadOS GUI 项目笔记总索引（NOTES-INDEX）

生成时间：2026-12-11 13:2x（GMT+8）
> **【2026-12-13 整理追加的时效声明】** 本文件 §0「一句话现状」及 L14/L78/L118 的「display 查询从未发出 → definesDisplayBounds context 不提交 → ignore_update_p=1」为 **12-11 快照**，其中"查询从未发出"已被 §89.567/568 的 gdb Z1 实测推翻（display 链一直在被调用、Start 成功）；"卡点=context 提交"已被 §89.569.1 修正为更早一层的门、非当前卡点。当前唯一权威卡点见 HANDOVER §89.572 / §89.569.5（cpf encoder 未把已 wire 纹理绑入 display pass）。正文原样保留作历史。
性质：**只读盘点 + 结构化索引**。未删除、移动、修改任何既有笔记；本文件为新增索引。
目标版本：**iPadOS 17.7.11 / 21H461**（不碰 26/27，与 Minecraft 26.x 无关）。
当前状态：内核启动链通、stand-in 生效、GPU 墙已拆；**仍未出帧**。胜判 `present` + `scanout` 双侧 `nzrgb>0` 仍 **NOT YET**。

---

## 0. 一句话现状（截至 §89.517，2026-12-11）

SpringBoard 进程活着、backboardd 连着 display client，`mainDisplay=<CADisplay: LCD primary>` 800×600；
但 SpringBoard 主线程跑到 t≈350s 仍在 CFPrefs 同步读取循环里，**display 查询（msgh_id 0x4003 / MIG 0x304003）从未发出**
（§89.514.5 内核 send path 实证），`definesDisplayBounds` context 不提交 → `ignore_update_p=1` → 帧缓冲停在 DarwinBoot。
补 xVanTuring 全套偏好 plist 后仍零帧（§89.516）；唯一未决盲点是 addon blob 的 `../mobile/...` 相对路径是否真的写入 Data 卷。

---

## 1. 权威文档链（按优先级读）

| 文件 | 大小 | 作用 | 时效 |
|---|---:|---|---|
| **HANDOVER-XNU-20261109.md** | 2.32 MB / 20346 行 | **唯一权威**：§1–§89.572 全部调查记录、判据、翻案、方法教训 | 最新 §89.572（12-13 15:4x）；原表为 12-11 §89.517 快照，已更新 |
| **NOTES-INDEX-20261211.md**（本文件） | — | 当前资产地图 + 状态分级 + 快速定位 | 12-11，替代过时的 PROJECT-INDEX-20261122.md |
| **CHECKLIST-防错备忘录.md** | 341 KB | 下结论前必读：判据层 / 工具环境层 / 结论层铁律（A–D 组） | 12-05 更新，规则仍有效 |
| **DECISION-方向重置-20261129.md** | 8 KB | obs5enqptr/copy A/B：display texture 是孤儿，内容合成断 | 11-29，结论仍有效；注意当时"等评审"语境已过 |
| **DECISION-像素后端-20261128.md** | 9 KB | 像素后端 A/B：CA 真 commit 但替身 Metal 无渲染后端 | 11-28，部分被 11-29 重置修正，按时间顺序读 |
| **PLAN-复盘与规划-20261129.md** | 23 KB | 五阶段认知演进表 + 方向重置后的规划 | 11-29，历史规划；其中的 CTX 切口需按 §89 新卡点重估 |

**HANDOVER 三端**：`$PROJECT\HANDOVER-XNU-20261109.md` ↔ `$APPLE_ROOT\unixnu-port\HANDOVER-XNU-20261109.md`
↔ WSL `$BUILD_ROOT/HANDOVER-XNU-20261109.md`。历史 `.bak-*` 共 140+ 份均为中间快照，**不作权威**。

---

## 2. 笔记全清单（按用途分组）

### A. 权威 / 决策 / 规划（当前有效）
| 文件 | 性质 | 状态 |
|---|---|---|
| HANDOVER-XNU-20261109.md | 唯一权威调查记录 | **最新 §89.517** |
| NOTES-INDEX-20261211.md | 本索引 | 当前 |
| CHECKLIST-防错备忘录.md | 判据与血泪教训手册 | 有效，动手前必读 |
| DECISION-方向重置-20261129.md | 内容合成断链的决策依据 | 有效 |
| DECISION-像素后端-20261128.md | 像素后端 A/B 决策 | 有效，按时间顺序读 |
| PLAN-复盘与规划-20261129.md | 五阶段认知演进 + 规划 | 历史规划，需重估 |

### B. 已过时 / 带撤回声明（读前先看文件头部更正）
| 文件 | 状态 | 说明 |
|---|---|---|
| PROJECT-INDEX-20261122.md | **过时** | 停在 §255.13（11-23）时代，卡点写的是 lsd getServerStore，已被 §89 系列取代；仅作历史资产地图 |
| NEXT-STEPS-接下来的解法.md | **部分作废** | 文件头部已有 11-25 一致性更正：getServerStore 依据作废、stat/semwait 伪墙翻案、4-syscall 循环已解码作废；**不要照 §3 原样跑机** |
| PLAN-GUI-20261120.md | 历史 | 三阶段方案 A/B/C/D；阶段 A 已由 §245.6 完成，载荷已变 |
| PLAN-ulocktrace-p70-dryrun.md | 历史 dry-run | 11-24 ulock A/B 死锁预演，探针结论已并入 HANDOVER |
| cfprefsd_reply_路径_反编译.md | 历史参考 | cfprefsd reply 路径伪 C；cfprefsd 线已被 §244 封死；§89.515 又证 reply OOL 只有 shmem 握手、无偏好内容 |
| WORKSPACE-INVENTORY-20261109.md | 早期盘点 | 磁盘数字/进程状态过时 |

### C. 章节草稿片段（已并入 HANDOVER，原件保留）
`_sec25547.md`、`_sec25548.md`、`_sec25549.md`、`_sec25550.md`、`_sec25551.md` — 11-24 的 §255.47–51 草稿，
11:xx 已整合进 HANDOVER；**要读就读 HANDOVER 对应章节**，不要拿草稿当权威。

### D. 成果可视化 / 清理记录
| 文件 | 性质 |
|---|---|
| ACHIEVEMENTS-全周期-20261017-20261201.html | 全周期成果可视化（12-01） |
| DAILY-ACHIEVEMENTS-20261117.html | 阶段成果可视化（11-17） |
| CLEANUP-MANIFEST-20261109.txt / .md | 早期可清理候选清单（**当时一个都没执行**） |
| CLEANUP-DELETED-LOG-20261123-001758.txt | 11-23 清理执行日志 |
| completion-read3-unslid.txt | 符号化 unslid 地址表（辅助数据） |

### E. 支线（用户已明确「先不管」）
`appleid-20261209-export.txt` — 12-09 的 Apple ID / Anisette / GrandSlam SRP / 2FA / FairPlay 讨论导出。
**当前不推进**，保留备查；回主线后再动。

---

## 3. 当前卡点与已封死方向（速查）

**卡点**：§89.490 第 5 步 —— `definesDisplayBounds` context 未提交 → `ignore_update_p=1`；
§89.514.5 实证 SpringBoard 卡在偏好读取、display 查询这道门没推开。

**已实测封死，勿重跑**：
- 后装 gdb 断点 / 随机采样够不到 t<100 一次性事件（§89.512）
- dlopen 死循环假设（§89.511）、cfprefsd 死锁（§89.498）、Data seed 未挂（§89.513 自我纠错）
- cfpay 探针读偏好内容（§89.515.1：reply OOL 只有 shmem 握手，协议上就看不到 key/value）
- 内核重编路线（§89.516.1：`direct_build2.py` 每次 prelink 布局不同，破坏项目硬编码显示补丁 → 确定性 createsurf panic）
- 补 xVanTuring 全套偏好**（仅当 `..` 写入被证明生效后**才算被否证；§89.516.4 唯一盲点）

**已解（§89.518，决定性纠错，纯静态）**：`..` 写入**根本不可能生效**——内核 `native_gpu_addon_install` 的验证循环（kern_exec.c:7583-7588，上游原有、两份源码树都有）在任何写文件之前检查 `..`，命中即 `EINVAL; return`，整个 blob 一个文件都不写。prefs2 blob 的 5 个偏好条目全是 `../mobile/...`，⇒ §89.516 那轮根本没补进任何偏好，其"补偏好非卡点"判决**整条作废**。`..` 这条路不必再试。

**仍开放**：
- (B) **路径语义（§89.517.5）**：iDroid 把 `SBDontLockEver=true` 写在 `/private/var/Managed Preferences/mobile/com.apple.springboard.plist`（managed preference），明确警告不能写 `com.apple.springboard.plist`（会被 SpringBoard 重写）；另有同目录 `.GlobalPreferences.plist` 写 `CAEnableDeepFramebuffer=false`。但写入通道 (`..`) 已断，暂不能验证。
- (C) **三条写入通道全封（§89.518.5，纯静态）**：(a) addon `..` → 内核 EINVAL 整体拒；(b) 改内核前缀 → 重编必 panic；(c) host 改 seed → DBRDISK1 自定义格式、diskutil 仅 macOS、libfsapfs 全库只读，Windows/WSL 无解。⇒ **偏好方向整体暂停**（通道不可达，非内容错）。总前置只剩"重编内核破坏硬显示补丁"这个独立工程问题。

**新增参照（§89.517）**：`tiann/iDroid` + `steelbrain/reims-vgpu` 证明同代 XNU + TCG + paravirtual vGPU 可出帧到桌面；
是终局 GPU 加速蓝本，**不是当前卡点的解药**。可搬机制：device record、ABI 真机对照、managed preference `SBDontLockEver`、
AHardwareBuffer 无拷贝 scanout、逐 pipeline 诊断、metal2vulkan 四条 attachment-read 修复。

---

## 4. 方法铁律（详见 CHECKLIST-防错备忘录.md）

1. 地址先减当轮 `slide`；禁止跨轮拼接证据。
2. 瞬态 ≠ 定案；多项全 0 且跨时段稳定才算「真没发生」；MIG reply id = request id + `0x10000000`。
3. `grep -c 进程名` 数的是崩溃次数，不是进程是否存在。
4. gdbstub 读变量后必须发 `c`，否则 guest 冻结会造成「变量全 0」假否证。
5. 改动进目录 ≠ 生效：`UNIXNU_PATCH_LIST=prepared` 会跳过补丁应用；boot 前查 marker。
6. boot-args ≤ 1023 字节硬上限；换内核探针时对照轮 boot-args 必须逐字节 IDENTICAL。
7. Windows Git Bash 调 WSL：复杂脚本一律写文件再 `python3 /mnt/d/...`，别塞进 `bash -lc '...'` 嵌套引号。
8. 新文件（尤其日志/镜像）只走 D 盘，不落 C 盘。
9. **发现自己的解读/工具错误当场撤回并写进文档**，不让错误结论留文档误导后续。
10. 交付纪律：真内核真跑通；零假 UI、零灌图案、不改 clear、不做替身补线；卡住就正面啃或诚实报告。

---

## 5. 下一步（严格按此顺序，不可颠倒）

1. **【总前置·✅已静态定案 §89.519/520/521】重编破坏补丁 + 保布局判决 + 注入时机** —— §89.519：不是 vtable 漂移，是 `libNativeLegacyDisplay.late.a` 里 ~30 个**链接期绝对函数地址**（`OSSymbol::withCString`=`0xfffffff00beb258c` 等）写死，panic caller=`zone_invalid_element_panic`。纠正 §89.516.1 两处错误（"§8950 先例"编造；"布局漂移"机制错）。§89.520：**保布局重编=不可行**（绝对地址是驱动根基，`slide` 恒 -0x1000000 但 `native_sha256` 每次重编都不同）。§89.521：**注入时机=可行**——源码坐实 M 包写与 m 包读同走 `cpu_memory_rw_debug`→`cpu_get_phys_page_attrs_debug`（TTBR0 补丁所在，`is_write` 贯穿），写用户 VA 成立；exec 时停有 Z0→EXCP_DEBUG→VM stop + `-S` 起步 + 早期内核断点窗口（§89.493 实证）；TCG plugin 无 write API 已排除。**卡点转移到「写什么」**：managed preference 三通道全封（§89.518）+ completion 逻辑逆向失败（§89.486/511），无验证过的目标字节。§89.522：**内容侦察前提翻案**——读 reply 内容属重复劳动（§89.506.1/515 已查清 OOL 只有 shmem 握手），撤回；但挖出真正根因差异：**当前 Data seed（owner-data-1g.dbr）完全没有 xVanTuring first-install 偏好**（实测 5 组 key 全 0 命中、无 plist 文件），直接解释 SpringBoard 卡偏好读取。我方补的 plist key 本就是 xVanTuring 同代正确值（纠正 §89.517.5 暗示）。写入受限于"APFS 新建文件"能力缺失（apfs_write_file.py 只能改已存在文件，hdiutil 仅 macOS）。**§89.524 重大纠错：写入通道并未全封**——工作区 `apfs-seed-lab/apfs_rw.py`（29KB 纯 Python APFS FS-tree writer）一直存在，能从零建整卷（文件+B-tree+omap+APSB），`run_step10b1.py` 已把 39 个真实 /private/var 文件编码成 `owner-data-1g-varseed.dbr`（sha `e07c86df…`），且源目录 `Preferences/.GlobalPreferences.plist` 齐备；新增 plist = manifest 加条目 + source_root 放文件 + 重跑 writer，全程无 hdiutil。上面"三通道全封"只对既有 addon/原地改链成立，须收窄。varseed 自标 `xnu_verified=false`，HANDOVER 对 varseed 零命中 ⇒ **完整 Data 卷链被遗忘、从未进烧机**，当前每轮仍用空 seed（`owner-data-1g.dbr` sha `4d2a86d8…`）。**§89.525 注入链判决=可控**——`payload.py:201` 无条件 `shutil.copyfile(--data-ramdisk FILE → scratch-data.img)`，`initrd` 文件名写死但内容来自参数，换 seed = 换 `--data-ramdisk` 一个参数，不动内核/配置；当前 seed 与 varseed 同格式（DBRDISK1 packed，`PackedRAMDisk` mapping 已开），varseed 曾进过项目根 `Payloads/`（`e07c86df…`）后被空 seed 换掉 ⇒ 是选择问题非技术不兼容。**§89.526 偏好内容已定案**——从 `seed-data-skip-setup.py` 逐 key 提出 5 个 plist 的确切值（普通 Preferences、binary plist、0600/uid501）：`migration`(LastSystemVersion="21H461" 字符串 + DMUserDataDisposition 嵌套 dict)、`springboard`(BKNoWatchdogs=True/FBLaunchWatchdogExceptions={purplebuddy:100.0 float}/MCForceShowCloudConfigurationUI=False，+可选 3 个 no-auto-dim)、`purplebuddy`(SetupDone/SetupFinishedAllSteps=True,SetupVersion=11 int,daemonizeNeedsToRun=False)、`purplebuddy.notbackedup`(7 key 全 False)、`managedconfiguration.notbackedup`(1 key False)；当前 source_root 这 5 个均不存在=全新写入无覆盖。我方 addon key 名称本就一致，问题从不是 key 而是写入链。**§89.527 writer 输入全部确认=技术前提齐备**——`build_records`(:425-531) 两遍扫描自动为新增 file 建 inode+drec+隐含父目录，`add_file_records`(:533-584) 写数据块+DSTREAM+extent；manifest file 条目字段=`{path,type:file,bytes,sha256,mode:'0100600'}`；containers 四目录 source_root 里全不存在但不影响偏好（可选补）；容量 62144 空闲块≈243MB 绰绰有余。生成流程=建 5 plist→manifest 加 5 条目→跑 writer→packed_ramdisk.pack→apfs_ro 验证。**§89.528 产物已落地=首次真正把偏好写进 Data seed**——`$APPLE_ROOT\seedgen-20261211\out\seed-with-prefs.dbr`（DBRDISK1 6,997,504B/1GiB/94 extents，sha `40a53d4d…`），5 个 binary plist 读回 match=True（32 records 全对）、56 块读回一致、经 apfs_ro.RawImage 独立解析全命中（inode 220–224），生成脚本+manifest+report 同目录、中间 2GiB raw 已清理。C 盘原件零改动（D 盘库副本仅 winpath 改 POSIX no-op）。**下一步=待授权单变量跑机**（复制能跑 ESP，唯一变量 --data-ramdisk 指向新 DBR，保留内核/trustcache/adt/boot-args/native_bksq，观察 0x4003 display 查询/ignore_update_p 翻转/双 nzrgb>0）。这是本轮唯一可推进的实机验证，需用户授权。**§89.529 已授权跑机=负结果**：单变量 diff 实测只有 scratch-data.img 变（内核 `25f89a18`/boot-args/trustcache/adt 逐字节不变），但内核极早期 panic `offline scratch Data mount failed: 2 @kern_exec.c:8447`——串口根因 `disk4 failed to find valid checkpoint: 2` + `checkpoint superblock has a lower XID 17/16/15 than main 18` + `checkpoint data ... couldn't be loaded: 92`。即 `apfs_rw.py` 从零重建卷的主 APSB 与 checkpoint 链不一致，内核 mount 不认；§89.528 的 `apfs_ro` "5 plist 读回一致"是静态假阳性（只读主超块+omap、绕过 checkpoint 校验）。varseed 自标 `xnu_verified=false` 准确。写入通道存在但产物当前无法被真 XNU 挂载=偏好仍进不了 guest。**下一步=零烧机静态查 checkpoint 链修复**（对比能挂的 `owner-data-1g.dbr` 主超块/checkpoint 结构，找出 writer 产物 XID 落后原因及修法）；修不了则偏好方向以"内核 mount 不认 writer 卷"受阻，回归 §89.490。证据 `seedprefs-20261211/serial.log`，脚本 `tools/run_seedprefs_verdict.py`。**§89.530 已静态定案：根因=选错基底容器**（§89.528 用 lab `owner-data-1g.dbr` 93 extents/XID=18 带历史 checkpoint 环 15–18 作 SRC，非能挂的 `ac6a14a8` 5 extents/XID=1 干净世代双副本；writer `patch_apsb` 只改 live APSB、不动容器 NXSB/checkpoint，故产物继承坏头）。**修法=换基底**：用 `ac6a14a8` 空 seed 重跑 §89.528（它有活 APSB block1015 XID=1 可 patch、双 NXSB 一致、无历史环）。**下一步=零烧机用 ac6a14a8 作 SRC 重生成 + 验证 NXSB 干净世代/5 plist 写回**，产物过后再谈跑机。证据 `seedgen-20261211/dump_nxsb*.py`/`find_apsb.py`。**§89.531 已完成重生成=静态验证全过**：`$APPLE_ROOT\seedgen-20261211\out_clean\seed-with-prefs-clean.dbr`（856192B/1GiB/6 extents，sha `32a3014b…`），脚本 `generate_seed_clean.py`（基底换 ac6a14a8、APSB block4→1015、NEW_XID18→1、incompat/role 保留基底原值并重新 seal）；dump 确认主超块 obj_xid=1、checkpoint 字段 2/1、NXSB 双副本 block0+2 都 XID=1 无历史环、APSB block1015 单份 omap@200190、新结构全在尾部零区——上次失败的容器头判定点已消除。5 plist match=True、56 块读回一致。中间 2×1GiB raw 已清，D 盘余 49G。**下一步=需授权单变量跑机**（复用 run_seedprefs_verdict.py 改 NEWSEED 指向 out_clean），观察 panic 是否消失/0x4003 display 查询/ignore_update_p/双 nzrgb。
2. **总前置解开后** —— 二选一按证据走：(a) 预置 hook 覆盖 t<100 的 `definesDisplayBounds` context 提交（§89.490 核心卡点）；(b) 若先走偏好，正确 key 是 xVanTuring 同代 first-install 5 组（§89.522，非 iDroid 的 `SBDontLockEver`/`CAEnableDeepFramebuffer`，后者属 iOS27 替身内核不适用），通道走 host 侧 seed 新建 plist，而非内核 `..`。
3. **并行低风险（纯静态）** —— 核对 `CAEnableDeepFramebuffer=false` 与 `luma_boost_lph`/`fixed_frag_lph_c` 着色器 in-place 读 alpha plane 的关系；不烧机。
4. **GPU 终局** —— 以 reims-vgpu 的 guest 注入 + QEMU 设备 + host Vulkan 为蓝本做可行性设计；在出帧问题解开前不启动实施。

---

## 6. 红线（不变）

只 17.7/21H461；零假 UI、零灌图案、不改 clear、不做替身补线；
用户已授权放宽「零 guest 改动」，**仅限预置内核探针 / addon blob 改动**；
GPU 不可舍弃，是性能终点；新文件/日志/镜像只走 D 盘。三端 HANDOVER 同步。
