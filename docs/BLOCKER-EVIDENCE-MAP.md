# 卡点证据地图（iPadOS 17.7.11 / 21H461，QEMU TCG）

> 生成 2026-12-12，来源：HANDOVER-XNU-20261109.md §89.486–548 全链逐段核对。
> 目的：终结"观测→干预→纠错→再观测"兜圈。动手前先查这张图，不得再发已否证候选。

---

## 0. 胜判与当前状态

- **唯一胜判**：present + scanout 双侧 `nzrgb>0`。
- **当前状态**：**NOT YET**。所有轮次 `nzrgb=0`；帧缓冲哈希恒为 `c73d268c…`（DarwinBoot 引导菜单 + 内核自检文字 + 绿条），guest 跑 4 分钟无 UI 帧（§89.490.4）。

---

## 1. 卡点精确画像（收敛链，按证据时间顺序）

| 环节 | 实证结论 | 出处 |
|---|---|---|
| stand-in / 进程存活 | keyevents_stage=3、service 非零、refused=0；liveactivitiesd 不崩、SpringBoard 活着、backboardd 连 GPU 发背光 | §89.490.2/.3 |
| xVanTuring 五步链 | 前四步全满足（stand-in→completion→chronod→liveactivitiesd）；**唯一未闭环 = 第 5 步** | §89.490.5 |
| 第 5 步症状 | 带 `definesDisplayBounds` 的 context 从未提交 → `ignore_update_p=1` → display update 被忽略 | §89.490.5 / §89.485 |
| 内核侧 display 查询 | `native_bksq` send-path：`0x4003` / `0x304003` 从未发出 | §89.514.5 |
| 用户栈侧独立互证 | 397 个 t<100 早期栈（符号化率 99.96%），`0x4003`/`0x304003` 全程 0 命中；偏好查询在正常发出 | §89.543 |
| 不是"卡在等" | cfprefsd reply 正常送达（死锁证伪）；UNSTICK 强制唤醒 tid=285（kr=0）后仍不推进 | §89.498 / §89.536 |
| 也不是"display 链在跑但失败" | t<100 栈里 `BKSDisplayServices`/`FBSystemShell`/`GetMainScreenInfo`/`definesDisplayBounds`/`CoreAnimation` **0 帧**；晚期落点是 lazy-init 字段访问，非发送点 | §89.545 / §89.544 |

**一句话画像**：SpringBoard 在真 XNU 上完整跑完初始化（dyld→UI 框架→偏好/通知→IOKit→FrontBoardServices XPC），偏好查询正常发出、reply 正常收到；但"触发主屏查询 `0x4003`"的那条分支**从未被进入**，context 分支从未触发。性质是"分支没进过"，不是"卡死在一点"、不是 GPU、不是 stand-in、不是进程被杀。

---

## 2. 已否证 / 已闭合路线清单（逐条，不得再发同类候选）

| # | 路线 | 判决 | 根因 | 出处 |
|---|---|---|---|---|
| 1 | 补偏好走 addon `..` 相对路径 | 负 | 内核 `kern_exec.c:7583-7588` 验证循环命中 `..` → `EINVAL` 整体拒，一个文件都不写 | §89.518 |
| 2 | 改内核 snprintf 前缀 / 放行 `..` | 负 | 需重编；重编触发 `_zone_invalid_element_panic`（3 个绝对 VA 失效） | §89.519/520 |
| 3 | host 侧 `libfsapfs` 改 seed | 负 | DBRDISK1 自定义格式 + `libfsapfs` 只读 + `diskutil` 仅 macOS | §89.518.5 |
| 4 | 纯 Python `apfs_rw` 造带偏好 seed → 真内核 mount | 负（两轮） | ①lab 基底容器头 XID=18 + 历史 checkpoint 环 → lower XID；②干净基底仍 checkpoint FIXUP 找不到 fs[0] oid 1026（errno 92）。writer 不实现 CoW/checkpoint ring，静态 reader 假阳性 | §89.529/532 |
| 5 | dyld 注入 dylib 进 SpringBoard | 负 | `dyld_flags` bit1 未置位 + 平台二进制 `DYLD_INSERT_LIBRARIES` 无效，整支作废 | §89.503/486 |
| 6 | UNSTICK 强制唤醒冻结主线程 | 机制成功 / 假设否证 | tid=285、kr=0、woken=1，但唤醒后不推进 → 不是"单次阻塞等待" | §89.536 |
| 7 | 后装 gdb 断点打 `GetMainScreenInfo` | 负（两轮 0 命中） | t≈208s 装点远晚于 t<100 一次性调用；"观测够不到"≠"函数没被调用" | §89.512/392 |
| 8 | 反汇编晚期落点找 display 发送点 | 负 | `FBS+0x29278`/`BS+0x3a30` 是 lazy-init/字段懒加载，普通调用链帧 | §89.544 |
| 9 | 内核 `vm_map_write_user` 装 brk（SBPROBE） | 负（重编两轮） | 40+ 历史轮 UBRK 全 `FAILED(prot=2 wr=1)`；§255.22 早定案 guest 态写用户 `__TEXT` 结构性不可行；正解是 hypervisor PhyMemMode，但这轮走错通道 | §89.547 |
| 10 | cfpay reply payload dump 找偏好内容 | 负 | OOL 只有 shmem 握手（`CPX@`/`CFPreferencesShmemName`），无 domain/key/value | §89.506/515 |
| 11 | "早期 PhyMemMode 抢写"预研 | 重复劳动 | §89.521 已源码级正面定案（写能力 + exec 时停 + 早期断点三项齐备） | §89.548 |
| 12 | "currentContext=0 证明 SpringBoard 内容缺失" | 证据误用，撤回 | 那是 backboardd 自己的 pre-launch 上下文，SpringBoard UI 是否到 render server 至今无证据 | §89.486.1 |

---

## 3. 能力边界（工具不是瓶颈，别再试错）

- **能**：hypervisor QEMU PhyMemMode 物理写用户 `.TEXT`（§255.23/24 验证）；`-S` 起步 gdb attach 停在第一条指令前（§89.521）；早期内核断点 t<100 命中 SpringBoard 并读其用户态字符串（§89.493/494）；send-path 用户栈观测（§89.543 已采 397 帧）；内核 VA gdb 只读（§89.490）。
- **不能**：guest 内核态 `vm_map_write_user` 写用户 `__TEXT`（§255.22 铁证）；后装断点够 t<100（§89.512）；`apfs_rw` 产物过真内核 checkpoint mount（§89.532）；平台二进制动态库注入（§89.486）。
- **时序死锁**：能写时 shared cache 还没加载、没稳定页表；能定位 PA 时（launchd t≈200）已过 `GetMainScreenInfo` 的 t<100。§89.521 证明"若抢在前面则能写"，但从未有实机证明真的抢到了。

---

## 4. 唯一未验证假设（真正该证的东西）

- **H1（上游候选，未验证）**：seed 缺 xVanTuring 5 组 first-install 偏好（SetupDone/LastSystemVersion/BKNoWatchdogs 等）导致 SpringBoard 不进 display 分支。§89.540 已降级为推断，不是定案。唯一有效 A/B = 带偏好 seed 过真内核 mount（路线 4 卡住，从未做成）。
- **H2（精确卡点，完全未知）**：即使补上偏好，`definesDisplayBounds` context 到底为什么没提交？没有任何 A/B 定位到具体缺哪个字节/值/配置。
- **关键辨析**：H1 和 H2 是两个问题。H1 成立不等于解 H2。§89.516 曾以为"补偏好非卡点"，但那轮偏好根本没写进去，判决已作废——**没有证据排除 H1，也没有证据证实 H1**。

---

## 5. 防呆清单（这几天反复犯的错，动手前逐条对照）

1. **定方案前先全文检索既有定案**（§89.544/545/547/548 四次同类错误：把已证伪/已正面定案的路当新方案）。
2. **心算不可作定案依据**，用 Python 精确复算（§89.544 误判 annotate 工具坏）。
3. **不抬高证据等级**：观察快照 ≠ 因果定案；"0 命中"先分辨"够不到"还是"没发生"（§89.512/540/543）。
4. **读全函数/全文档，不读片段**（§89.518 漏读 `..` 校验循环；§89.547 漏读 §255.22）。
5. **静态 reader 通过 ≠ 内核 mount 通过**（§89.529/532 两次静态假阳性）。
6. **烧机工程纪律**：唯一新目录（避免残留串口）；boot-args 先算字节数（≤1023，§89.536 r1）；删探针前穷举依赖（删 `native_msgport` 毁了 sampler arm，§89.536 r2）；单变量断言通过后才能跑。

---

## 6. 给用户的三个战略选项（互斥，择一，不再并列）

1. **攻 APFS checkpoint 写路径**（§89.532.3 路径 3）：实现完整 CoW 事务（descriptor/data ring + cpm_map + spaceman bitmap + XID 推进），让带偏好 seed 过真内核 mount，做唯一有效 A/B（H1 定案）。工程量大，但这是唯一能证实/否证 H1 的路。
2. **换观测对象，做不依赖 t<100 的持久状态法**（§89.507/532.4 留的路）：找一个启动后持续存在、能反映 display 分支是否被触发的状态位，绕开"一次性事件够不到"的工具限制，重新定位 H2。
3. **接受能力边界，转配置对齐 / 借 restore 基底**（§89.539 vphone 路线）：借 Apple 官方 restore 造首装状态齐全的基底做对照，或评估 TCG + 用户代码页不可写约束下 17.7 零帧的可突破性。

**红线不变**：只 17.7/21H461；零假 UI、零灌图案、不改 clear、不替身补线；新日志只走 D 盘；GPU 不舍弃（性能终点）。


---

## 7. §89.559 更新（2026-12-12 晚，① 判决后）：H1 已否证、dyld 卡死归因撤回、卡点回到第5步

- **H1 已 A/B 否证（§89.558）**：真 APFS 驱动写入 5 组 first-install 偏好、被真内核成功挂载（errno 92 / mount_failed / security policy exec 拒绝全部归零），但 display 查询仍 0、仍不出帧。H1 从"未验证推断"升级为"已否证"——偏好必要（消除 exec 拒绝）但非黑屏根因。上面第 4 节 H1 段落据此作废。
- **"backboardd 卡 dyld dlopen 循环"归因撤回（§89.559）**：13824 次 madvise 的 a2=0x7=MADV_FREE_REUSABLE 是正常页回收；页在 backboardd 自有堆（0x100d–0x1084），不在 dyld shared cache（0x183b6c000+）；1124 个不同页；两轮 host-only EL0 采样显示 backboardd 的 pc 分散在 malloc/objc/CoreFoundation/dyld，栈上是多路径 + 自有 Metal 插件缓存。**backboardd 是活且健康的，不是卡点**。
- **唯一剩余卡点 = §89.490 第5步**：SpringBoard 在 t<100 早期不提交带 definesDisplayBounds 的 context → ignore_update_p=1 → 零帧。gdb 后装够不到该一次性事件（本轮两轮采样再次实证）；需 guest/kernel 侧预置 hook 或可读写用户 VA 后端，属方向级改动须授权。
- **防呆补一条**：grep 计数要匹配日志真实字段（本轮 `STRACE pid=57 tid=484 tno=75`，旧模式漏 `tid` 曾误报 0）；a2=madvise behaviour 要先查语义再判"错误循环"；EL0 采样的 pc unslid 减法若与 pc 相同 = 解析 bug，不作证据。


---

## 8. §89.560 更新（2026-12-12 晚，配置对齐方向闭环）：无剩余可对齐项

- **"拼什么"清单已定死且拼完（§89.560.1）**：xVanTuring `seed-data-skip-setup.py:71-86` 的 5 组偏好 + 4 目录，已由 §89.558 真 APFS RW 写入并回读验证（SetupDone=True/SetupVersion=11）；H1 A/B 判为必要非根因。再拼一遍 = 重复劳动。
- **逐项 diff 实做（§89.560.2）**：kernel_args 我方含 xVan 全部三项且多出 native_*/offline-*/sheng-* 门控（差异是多出不是缺）；Data seed 每轮经 initrd 挂载（§89.513 字节级铁证，§89.512.3 已推翻）；保亮三项已并入 springboard 域；display addon/stand-in/trustcache 与成功配置一致（§89.493.5）；argv 块设备 + shared-window 与成功链一致。
- **配置对齐无剩余项**：上面第 6 节战略选项 3 的"配置对齐"子路到此闭环为负；"借 restore 基底"子路仍需 iPad7,x 真机 + 换 Apple 工具链，用户未拍板。
- **三条路线全部闭环为负**：补首装偏好（H1 否证）、预置 hook（§89.547 通道证伪 + §89.533 写什么全否决 + §89.548 重复劳动）、配置对齐（本节）。唯一未闭环 H2 = t<100 为何不进 display 分支，是用户态逻辑黑盒，不是配置差异。
- **对照物证据降级（§89.493.4）**：xVanTuring README 出屏是项目声明，本地工具只验到门控调度，未一手验证真出帧——"对齐配置"不保证出帧。
- **剩选项**：guest/kernel 预置 hook（须授权，写能力可行但"写什么"无解）、借官方 restore 基底（需真机 + 换路线）、或接受能力边界收尾。胜判双 nzrgb>0 仍 NOT YET。


## 9. 【2026-12-12 23:2x 重大纠正】H2 不再是"黑盒/分支没进过"——静态逆向把 display 链逐指令化（§89.561）
- **推翻第 6–8 节的"t<100 display 分支没进过"叙述**：真机 restore 路关闭后，对 dyld shared cache 做逐指令反汇编（`tools/disasm_display_gate.py`，一手符号 `sbtrace-symbols.json`）。`BKSDisplayServicesStart`(0x18f65c834) **无条件**调 `BKSDisplayServicesGetMainScreenInfo`(0x18f65cb20)，返回码 ==`-0x134` 时**重试一次**。§89.543 早期栈 0 帧只是"send-path 快照没采到"，被误读成"没调用"——同 §89.543.3 自己警告过的"快照≠未发生"。
- **失败点逐指令**：`BKSDisplayGetMainScreenInfo`(0x18f65cc08) 请求 msgh_id=0x304003(3162115)、请求头 0x1513；reply 服务端返回码在 payload `[sp,#0x1c]`：`==0x47` → `-0x134`(触发重试)、`==0x5b91d7(6001111)` → 正常解析。失败分支 os_log 判词 `Boolean BKSDisplayServicesStart(void)` + `failure in %{public}@...`，末尾 `brk #0`——§49 FrontBoardServices brk 判词族同源点。
- **双向实证**：msg2fix 轮 `MSGPORT backboardd[57] -> SpringBoard[27] id=6001111`、`P53REPLY from=57 id=6001111 sz=68` ⇒ reply 确实发出；seed 轮 `0x4003` 28 次命中全是子串垃圾（`lport=0x4003`/`a1=0x400314003`，非 msgh_id），未重犯历史误判。
- **上游候选**：`-[CAWindowServer _detectDisplays]`(0x189697728) 遍历 3 组 display provider，`blr` 取列表后 `cbz x0` 跳过 NULL 组；全 NULL → 无 main screen → reply 返回 0x47。与 §89.494 三重前提缺失 + NativeLegacyDisplay(IOMFB 替身) 自洽。provider 指针数组在 data 页 0x1e6928d80 不可静态读，需运行时观测。
- **唯一未观测环节**：reply payload `[sp,#0x1c]` 的实际值。下一步①host `native_paydump` 扩 id=6001111 dump OOL（重编内核，须授权）；②继续纯静态深挖 new_server 的 IOKit 匹配条件（零烧机、不需授权、受 data 页边界限制）。胜判双 nzrgb>0 仍 NOT YET。


## 10. 【2026-12-12 23:5x 纠错】第9节"reply 确实发出/失败在返回码"撤回 —— MSGDUMP 实证 reply 从未出现（§89.562）
- 用户授权读 reply 内容。零烧机评估发现不需重编内核：`native_msgdump` 白名单已含 6001111，只需 boot-arg `native_msgdump=1`（用户上一条"需重编"判断已撤回）。
- 判决轮 msgdump-display-20261212：唯一变量 ESP toml `-native_msgstr=1 +native_msgdump=1`，kernel/seed/trustcache/adt/argv 逐字节不变。结果 `MSGCOUNT total=5000 6001111=0`、`MSGDUMP 6001111=0`、display 查询 0、nzrgb 0。门控正常（boot-args 已传、内核含探针、CACHESYM 495 条），非工具问题。
- **纠错**：第9节据 msg2fix 老轮 MSGPORT 说"reply 确实发出"是过度解读——那轮没开 msgdump、不同 seed/阶段，读不到 reply 内容。本轮正确门控下 reply 一条都没有。⇒ §89.561 的"服务端返回码 0x47→brk"是静态可达路径但非本轮实际路径（静态可达≠运行发生）。
- **卡点回退到最上游**：SpringBoard t<100 走了完整初始化序列但 display 查询 msgh_id=0x304003 从未发出——不是查询发了 reply 错、也不是偏好缺（H1 否证）。读 reply 的路无效（回复不存在）。剩三方向均不承诺出帧：静态挖初始化分支（data 页受限）、guest/kernel 预置 instrumentation（须授权、写什么无解）、官方 restore 基底（需真机、用户无）。胜判双 nzrgb>0 仍 NOT YET。


## 11. vphone 官方镜像来源定案 + "必须物理真机"误判纠正（2026-12-13 00:1x，一手源码零烧机）
- 用户问：vphone-windows 的官方固件是下载还是用户真机上传。一手核 `create-vm.sh`：
  - **直接下载**：`resolve_firmware()`(:248) 从 vphone-cli fw catalog 解析 DEVICE+iOS→URL；`fetch()`(:279) `curl -C -` 断点续传下到 `~/.cache/vphone`；`IPSW_URL=`/`CLOUDOS_IPSW_URL=` 可手动指定。无用户设备上传环节。
  - **GPU bundle** 从下载来的 stock cloudOS 自己 restore 提取（:316-346，cryptex keys 非公开 Apple 403），非真机提供。
- **纠正（撤回前几轮结论）**：ECID = `make-bundle.py` 脚本生成（:212/:215），DFU = QEMU 模拟设备 `dfu-up.sh` + `vusb-restore` + usbip（:395/:414/:422，README build phase3），**不需要用户插 iPad7,x 物理真机**。此前 §89.540.3/§89.562 "换官方 restore 基底需真机、用户无→关闭"的理由作废。
- **真实门槛**（不是设备门槛）：① 17.7.11 不在 vphone fw catalog 配对表；② 缺 Apple SEP/bootrom/nvram 整机套件；③ cryptex keys 非公开 + GPU 替身未通。属工具链/套件级，且与我方"不依赖 Apple 在线服务"冲突。
- 本纠正不改"换不换路线"决策，只改原因。胜判双 nzrgb>0 仍 NOT YET。


## 12. 纯配置对照轮评估撤回（2026-12-13 00:2x，零烧机）
- 用户授权"换官方 kernelcache + 砍探针跑干净配置"。评估后撤回：
  - boot-args 里 offline-*/sheng-*/amfi_* 是**必需功能门控**（替代真机硬件/驱动+绕安全策略），非观测探针，砍掉连启动都完不成；
  - 官方 kernelcache（j120ap）无我方 exec-mac-refusal 补丁、地址体系不同，换回=退回 §49 exec 全拒；且 j120ap ≠ 签名窗口 iPad7,1-7,6，套件不能混用；
  - 唯一可砍的 native_* 是只读 send-path 打印，砍掉不使 display 查询 0→1。
- 结论：host-only 单变量轮全闭环为负，无更多便宜轮次。唯一真未知=t<100 SpringBoard 为何不调 BKSDisplayServicesStart，只剩 guest/kernel 预置 instrumentation 或可读写用户 VA 后端（方向级，写什么五候选全否决，不承诺出帧）。胜判双 nzrgb>0 仍 NOT YET。


## 13. 预置 instrumentation 授权后评估撤回 + 早期栈重挖（2026-12-13 00:3x-00:4x，零烧机）
- 用户授权预置 instrumentation。评估：能力层（§89.521 -S 早期断点/PhyMemMode 写、§89.543 397 帧早期栈）全验证，工具非瓶颈；真瓶颈 §89.548.4 = "写什么/抓什么"无定案（§89.533 五候选全否决），vm_map_write_user 通道 §89.547 证伪。直接做=观测目标未定就烧，撤回。
- 零成本重挖 `reanalyze_sbstack_display.py`：397 session/7453 帧里 11 个 display 链入口符号（FBSystemShellInitialize/BKSDisplayServicesStart/GetMainScreenInfo/definesDisplayBounds 等）在 JSON + 87006 行串口**全 0 命中**。结合 §89.562 查询 0 发出 + §89.561 无条件查屏×2 ⇒ BKSDisplayServicesStart 几乎确定从未被调用。但早期栈是 send-path 快照，仍是"确认卡点"非"解开卡点"。
- 反汇编 _FBSystemShellInitialize 无直接 bl BKSDisplayServicesStart（异步/通知触发，不在静态调用图）；bl 目标符号化落大偏移不可靠，不采信。静态挖到顶。
- 净：所有便宜/中等手段穷尽闭环为负，唯一真未知只剩方向级不承诺出帧工程。不再"提方案→撤回"空转，待用户战略决策。胜判双 nzrgb>0 仍 NOT YET。


## 14. SBLIVE receive-path 早期采样判决：门控补齐仍 0，通道封死（2026-12-13 10:4x–10:5x，两轮 host-only 烧机）
- 用户授权 t<100 预置埋点。零烧机核查得语义纠正：`native_sb_tick` 是起始 receive 计数非秒数（mach_msg.c:2812 + sleh.c native_sb_sample_live），探针走 **receive-sleep path**、非 send-path，本可补 397 帧盲区。
- tick1 轮（tick=1）：SBLIVE=0。自查发现 `p9w_on()` 只读 native_other_comm（缺则总闸关）。
- tick1b 轮（补 native_other_comm=X 开闸 + 删哑参数 native_sbmainsync 守 1023B，tick=1）：boot-arg 三项全实传、内核含探针、EXECOK SpringBoard[27]，**仍 SBLIVE=0**。门控铁证 P93SAMPLE=1（闸已开）但 MAINTID=0/SBWAIT=0/P17recv=0/SBLIVE=0 ⇒ p9x_is_main 从未识别 SpringBoard 主线程。
- 判决：当前 seed 的 SpringBoard 主线程只走 send path、不进 receive-sleep path，receive hook 永不命中。与 §89.547.1 r1 同因；门控不是根因（tick1b 证伪 tick1 自查假设）。§255.34.2 的 SBLIVE=80 属 p71v2 旧 seed/阶段，不可互推。
- 净：SBLIVE 通道封死，不再烧同类。唯一对着真卡点的剩余手段 = -S 起步 + 早期内核断点（§89.521 可行）在 GetMainScreenInfo 预置 hook，方向级、不承诺出帧、需战略决策。胜判双 nzrgb>0 仍 NOT YET。


## 15. 【2026-12-13 12:2x 重大突破】gdb Z1 硬件断点：display 链一直在被调用（推翻"未调用"定案）

- **手段**：gdb Z1 硬件断点跟随（TCG 下 `cpu_breakpoint_insert`，TB 入口 PC 比对，**不写 guest 页**，绕开 §89.547 写页墙）。
  slide 从串口 `CACHESYM … slide 0x1583c000`（guest 00:03:23）动态取，VA=一手 unslid+slide。guest/kernel/seed/argv 逐字节不变。
- **判决**：`DISPLAY_CHAIN_REACHED`。阳性对照 FBSystemShellInitialize 命中 2 次（工具证有效）；
  `BKSDisplayServicesStart`×4、`GetMainScreenInfo`×3、`BKSDisplay_GetMainScreenInfo`×2，分两轮（t≈353/459，间隔~106s）。
- **自洽佐证**：GetMainScreenInfo 的 lr=Start入口+0x50（吻合 §89.561 反汇编"无条件调用"）；两轮间隔吻合"-0x134 重试一次"；
  串口符号名 0 命中但 gdb 抓到 4 次（再证"grep 串口判未调用"是错的）。
- **推翻**：§89.562/§89.545/§89.566.4"t<100 不调 BKSDisplayServicesStart"被硬证伪——那是 send-path 快照盲区误读成"没发生"。
- **卡点重定位**：真卡点在调用之后——reply 返回码 → definesDisplayBounds context 提交 → ignore_update_p=1 → 零帧。
  下一步 Z1 应装 reply 返回点/函数内分支/context 提交点（需一手反汇编内部分支 unslid），非入口。
- **胜判**：nzrgb=0，present+scanout 双 nzrgb>0 仍 NOT YET（本轮观测轮，非出帧轮）。
- **证据**：`$PROJECT\gdbz1-display-20261213.json`（9 条命中全寄存器）、`gdbz1-display-20261213.runlog`、`tools\run_gdbz1_display_follow.py`。
- **字段更正**：报告 `offset_in_func` 值=slide(=0x1583c000)，因断点在入口故 pc-unslid==slide，非函数内偏移。
- **防呆**：判断函数是否被调用，send-path 快照 0 帧/串口符号 0 命中都不可作定案，只有本地执行流断点命中/未命中才作数。


## 16. 【2026-12-13 13:0x】gdb Z1 函数内分支抓返回码：Start 成功，卡点后移到 context 提交

- **手段**：Z1 装到 6 个函数内分支点（disasm_display_gate.py 一手 unslid + 动态 slide=0x17b20000），命中读 w8/w19 判走向。guest/kernel/seed/argv 逐字节不变。
- **判决**：`START_SUCCEEDED`。reply payload `w8=0x5b91d7`（正常 magic）×3；`Start_final_w19=0x0` ×3；Start_OK_ret×3；retry/second_call/fail_exit 全 0。
- **字段标注**：Start_OK_ret 的 `w0=0x0` 是执行 `mov w0,#1` 前的旧值，不是返回值；该点只证控制流到成功路径。
- **推翻**：reply 返回码/Start 失败不是卡点（\$89.561 的 -0x134 重试分支本轮一次未走）。卡点再后移：**Start 成功拿到 main screen info 之后，definesDisplayBounds context 没提交 → ignore_update_p=1 → 零帧**。
- **定位链**：§89.545/562（误判未调用）→ §89.567（Z1 证一直调用）→ §89.568（Z1 证调用完全成功）→ 当前卡点=context 提交。
- **下一步备料**：definesDisplayBounds 字符串在 dsc 分片 .01/.03；符号 unslid 需 ipsw dyld 解析（工具 $TOOLS_ROOT/ipsw-3.1.752/ipsw 在）。
- **胜判**：nzrgb=0，双 nzrgb>0 仍 NOT YET（观测轮）。证据：`$PROJECT\gdbz1-returncode-20261213.json`、`tools\run_gdbz1_returncode.py`。


## 17. 【2026-12-13 13:1x 零烧机审查】方向纠正 + 真卡点收敛到 cpf encoder 纹理绑定

- **撤回上一轮"下一步"**：definesDisplayBounds 是属性标签字符串、无 unslid，不能做 Z1 断点；"context 没提交"经 §89.371/375 证非当前卡点（fix-latch 开门后 draw 1→4 但内容仍空）。
- **回声室**：正文只到 §89.371，工具目录已到 §89.376b（12-05）。动手前必须查 `tools/_append_89*.py` 最高号，别只读正文尾。
- **真卡点（§89.376b）**：CA 建了 800x600 IOSurface 纹理并 wire 成功，但 cpf composite encoder 未用 setFragmentTexture 绑入 display pass（handle 三者不等、setFragmentTexture=0、F buffer nz=0）→ 零色 → nzrgb=0。绑定决策在 CA 用户态 encoder 构造期。
- **定性纠正（§89.376）**：CTX contents=0 是 ObjC accessor 读值，backing-store 路径本就 nil，不等于 layer 无内容；缺口在 backing-store→cpf image 槽绑定。
- **偏好方向否证**：干净 seed（32a3014b…）已烧机，仍 `offline scratch Data mount failed: 2` + checkpoint xid1 fixup fail，EXECOK SpringBoard=0、nzrgb=0。writer 卷 checkpoint 链真 XNU 不认，不重复。
- **工具缺口**：ipsw 3.1.752 对当前 dsc 的 a2s/str 均 invalid argument（.symbols 0 字节无符号表）⇒ 静态定位需 capstone 分片反汇编。
  - **【12-13 纠正，覆盖本条"工具缺口"】**：§89.572.1 实测确认——能符号化的是 `$TOOLS_ROOT/ipsw-3.1.752/fixed-dsc/dyld_shared_cache_arm64`（4.8G，符号齐全），`ipsw dyld a2f` 对 CA 全部关键地址完美可用；`$DSC_ROOT/` 那份 `.symbols`=0 只是另一副本。故"ipsw 无符号表能力⇒必须 capstone"是**指错了文件**，符号化能力本身 GO（但沿 OGL::Renderer 追绑定仍是已关闭老墙，见 HANDOVER §89.572.4）。本条原文保留作历史。
- **待授权两路（择一，不并列）**：(a) 静态 capstone 定位 cpf encoder setFragmentTexture 分支条件；(b) addon 加只读 hook 观测 client 绘制路径（改 addon 属方向级需单独授权）。
- **胜判**：nzrgb=0 仍 NOT YET。本轮零烧机、零写入、零新产物。
