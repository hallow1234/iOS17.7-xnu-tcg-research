# iPadOS 17.7.11 / 21H461 防错备忘录（定案前 checklist）

用途：**每次下"卡点/根因/定案"结论前，逐条过一遍。** 本文件是把散落在 HANDOVER §255.40/41/42/45/48/51/52 等章节的铁律集中到一处，避免"翻全文找规则"导致漏查。

红线（不变）：17.7 完成前不碰 iOS 26；零假 UI；不预设、不跨轮拼接；只认反汇编/寄存器/日志/gdb 实证。

---

## A. 判据层（最容易翻车，伪墙 90% 出在这里）

1. **瞬态 ≠ 定案**：任何"恒 0 / 恒 1"判据先查探针【读取时机】（link 时刻 vs reply 后）和【上限饱和】。
   已知会饱和的探针：SRPLINK<100、P55<64、R3SBMAIN<400、P76 原 512（后提到 8192）。
   `srpsent=0` 在 link 时刻是正常瞬态，不是"永不置位"。
2. **先立判据再谈因果**：`commits=4` 是假温度计（恒 4 = 只有 boot-mode），不能当帧计数。
   真判据：`NLDM:val sel=3`、`swap_validation_calls`、QMP 帧缓冲采样。
3. **多项全 0 且跨时段稳定才算"真没发生"**：单项为 0 可能是瞬态。§255.42 用七项全 0 + 跨 24 分钟稳定才定案。
4. **禁止从单条日志片段下定案**：先画完整时序（send → queue → recv → reply → completion）再归纳。
5. **MIG reply id 有偏移**：reply id = request id + `0x10000000`。禁止用"同 id 回包数"判回包有无。
6. **sender ≠ 被查询进程**：回包可能来自最终 service（cfprefsd 90 / notifyd 92），不是被查询的 lsd(100)。
7. **错误码不可混淆**：`0xe00002c2` = kIOReturnBadArgument；`0xe00002c7` = kIOReturnUnsupported。两者不同，不能因为"反汇编看到 2c2、日志是 2c7"就判"对不上作废"。
8. **判据来源要能追溯到源码**：`NLDM:val sel=X` 判据源码不在当前工作树，只在编译产物 `LegacyDisplayProbe.o` 里——改它需要找回源码。`NLDM:sel ... pid=57 backboardd` 则实测带 pid 字段，判据可靠（曾怀疑被误记为 SB，已证伪）。
9. **函数入口 brk 未命中** 只能证明"函数未执行"，**不能推断"请求没到该进程"**（可能到进程但卡在函数前的用户态准备）。
10. **栈采样 A5STR 扫的是栈 slot 残留指针，不是当前执行函数**；低频字符串（如 rebuild 只 1/8 块）不能称"稳定出现"。定案需：执行流证据 + 词频显著 + 跨采样一致，缺一降级为线索。
11. **多线程 STRACE 按收到目标请求的线程归因**，不能只看条数最多的"主导线程"——本项目因此误判三轮（§255.25/26/27）。真卡住的线程可能只有个位数 syscall。

## B. 工具 / 环境层（白跑与假否证的来源）

12. **符号必须对应当前内核**：旧符号表不可套新内核（地址漂移）。每轮用 `make_kernel_syms.py` 对当前 ESP kernel 重生成。
13. **gdbstub 读变量后必须发 `c`**（用 `gdb_read_and_continue.py`），否则 guest 冻结，会伪造成"变量全 0"的假否证。读时 guest 处于 stop 态，需确认串口计数同步停住。
14. **改动进目录 ≠ 生效**：补丁要 `git apply` 到 `.cache/xnu-work`；`UNIXNU_PATCH_LIST=prepared` 会跳过补丁应用。boot 前用 `_kernel_markers.sh` 查 marker、`_verify_esp.sh` 查 ESP 内核一致。
15. **`#if` 分支陷阱**：先确认宏真实值，别假设分支编进去了。
16. **boot-args ≤ 1023 字节硬上限**（DarwinBoot）：超限报 `DARWINBOOT: boot args rejected at 1023`，guest 停菜单。换内核探针时 ESP boot-args 必须与对照轮逐字节 IDENTICAL（diff 验证）。
17. **用户态 VA 必须先减当轮 `slide`（report.json）** 才能用离线 DSC 工具定位，否则 subcache/image 归属全错。
18. **mach_msg2_trap 是 8 个寄存器标量参数**（`munge_llllllll`，x0-x7 = data/options/bits_ss/rp_lp/vp_id/dc_rn/rs_pr/timeout），**不是指向 args 结构体的指针**。旧探针 `copyin(a0)` 读的是用户消息 buffer，输出 rport/to 全是垃圾（§255.52 已作废，不得再引用）。
19. **shell 坑（Windows Git Bash 调 WSL）**：嵌套 `$` 会被 Windows bash 提前展开；heredoc 里的 `$` 同样。复杂脚本一律用 Write 工具写文件再 `python3 /mnt/d/...` 执行，别塞进 `bash -lc '...'` 引号里。变量赋值在 `wsl -d Debian -- bash -lc` 单引号内会被外层展开，用字面路径。
20. **`pkill -f` / `pgrep -f` 会自匹配**当前 shell，exit 15 / 误报；停进程用明确 PID。
21. **`/tmp` 脚本与 Windows 路径隔离**；`/tmp/dis.py` 会遮蔽标准库 `dis`。脚本放 WSL `$HOME_LINUX` 或 `$PROJECT/`。
22. **grep -c 进程名 ≠ 进程是否存在**：正常运行不产生该日志，那样数出来的是崩溃次数。

## C. 结论层（纪律）

23. **区分"已钉死事实"与"待验证假设"**，不把语义未知的 selector 硬定为根因。
24. **发现自己的解读/工具错误必须撤回**，不让错误结论留在文档误导后续（§255.45 三个 bug 全是自身错误，已撤回）。
25. **corpse 风暴是"守护进程自身起不来"的结果，不是"拖垮 GUI"的原因**；不能与 iOS 26 项目 §49/50 的因果方向类比套用。
26. **高成本方向（用户态抓栈/符号化）在收益不明确时不贸然投入**；依赖工具链修复的先标为开放问题。
27. **声称某方向是"新线索/未解码/唯一信息增益"之前，必须全文 grep 历史章节（尤其 §255 系列）**：本轮把 §255.50.3 早已解码、§255.52 早已作废的 4-syscall 循环（mk_timer_arm_leeway/cancel→work_interval_ctl→mach_msg2）误当"新线索、mach 号未解码"抛给用户。重复发现已作废方向浪费轮次，且违背"自查基于原文"原则。发现后再 prominently 撤回（附5.19.7）。
28. **"某 tid 是主线程"必须有直接归因证据**，不能只看它 STRACE 条数多就定为主线。跑固定循环的 tid 通常是个 workloop 线程（历史 503/562/384/363、本轮 505），主线程 tid 每轮漂移（364/384/371）。**源码级定案（附5.19.13）：`sleh.c:568-580` 的 `P118F ... t=%d` 打印的是遍历索引 `i`（`for i in 0..n: snap[i]`），既非 tid 也非主线程**。实测三个 QC 热点全在 t=5..12、t=0 出现 0 次——附5.3/5.6"主线程 t=0 深陷 QC"标签已撤回。严谨表述用"该进程某线程（遍历索引 t=5..12）的栈落在 QuartzCore"，别硬贴"主线程"（附5.19.9 类 2 + 附5.19.13）。
29. **中途探索（含失败/误判）当场写进文档**，不要只在对话里说。反例：本轮 4 个符号化脚本（qc_sym_hot/diag_objc_split/objc_methlist_sym/dump_methlist）和"514 符号是垃圾当场撤回"只在口头讲了、没进 HANDOVER，下轮会当成没发生过再重复发现。每轮收尾 grep 一遍新脚本名确认已留档（附5.19.9 类 1）。
30. **自查也要基于原文，别用记忆制造伪墙**：曾担心"执行流铁证在 stat 后是跨 run 比行号"，回查 bbsample 单 run 原文（stat 末 35437 行、栈采样 24316/35984/47496 在其后）即自洽，担心撤回。先查原文再报问题（附5.19.9 类 3，重申附5.12.1 教训）。
31. **判"需新建工程/成本高/止损"前，先 `ls tools/ dsc-tools/` 查现成工具**：附5.19.13(C) 说"GOT 目标反查需新建全 DSC VA→image 映射工程、成本高"，实际 `_dsc_images.py --find`（3354 image 表）和 `_dsc_stub.py` 早已具备，一行命令就解出 5 个 GOT 目标（附5.19.15(A) 撤回）。#27 的"查历史"扩展到"查工具箱"——别因没查工具而错误止损或错误投入。
32. **`_dsc_stub.py` 输出的 GOT 目标必须先手工去高位编码 `0x20000000000` 再查 image**：工具直接拿 `0x201dd62e230` 查表，输出垃圾 `libAppleTypeCRetimerUpdater.dylib+0x1ffb42b5230`；减 `0x20000000000`→`0x1dd62e230`=libsystem_pthread+0xf230（经 `_dsc_images.find` 验证）才对（附5.19.15(B)，同类 handover 129.1）。任何 arm64e DSC 指针高位编码 `0x2_`/`0x8_` 都要先解码再用。
33. **"结构头存在"≠"数据实体存在"，宣布"符号表可用/重大突破"前必须读出实体验证**：读到 QuartzCore `LC_SYMTAB` 头（nsyms=12820、stroff/strsize 有值）就口头宣布"WSL 侧符号表完整、附4.2 死路过时"，是误判——按全局拼接视图定位，`symoff=0xe288a40` 落在 `.05` 读出的是机器码 `c8 02 80 b9`(ldrp)，`stroff` 落在 `.07` 也是机器码，`.symbols`/`.dyldlinkedit` 全 0 字节，**符号数据确实不存在**（附5.19.17.2，当场撤回）。同理导出的 `lc_s.` 结构声明 nsyms 不代表 nlist 有内容。先看数据字节再下结论。
34. **"缺 ipsw"要区分固件文件与 CLI 工具**：本机 `$BUILD_ROOT/ipsw/21H461/` 有完整固件（kernelcache 45MB+DeviceTree+trustcache）、`$DSC_ROOT` 有 3GB DSC，但 `which ipsw`=NOT FOUND。附5.16.3/5.17.1 说的"缺 ipsw"是缺 `ipsw dyld a2s` 这个 **CLI**，判断成立；但别误读成"没有原始材料"（附5.19.17.1）。
35. **同一会话内警惕"宣布突破→撤回→再宣布→再撤回"的循环**：本轮三次误判（符号表突破、导出工具坏所以止损、QC 查 service 升级根因）都是"看局部就下结论"。定案前至少做一步反向验证（数据实体 / 源码失败点 / 完整函数体字符串），宁可多花一条命令，不要抛给用户再撤回（附5.19.17.3，重申 #27/#30）。
36. **"某状态值 6/6 全命中"前先看探针在什么时刻采样**：P55ST 全 6 条 `transit=1`、`transit=0` 零条，看似"接收权永久卡在传递中"；但读源码 `mach_msg.c:1724-1737`，P55ST 按 port 去重、**只在 SpringBoard 发送瞬间记录一次**，`transit=1`(=active && receiver_name==NULL && dst!=0) 是 special reply 接收权转移的预期瞬态。发送瞬间采样不能推断稳态（附5.19.18.3，重申伪墙 #2）。全文权限于"探针采样时刻"的判断，必须先读探针触发条件源码。
37. **"符号表数据不存在"前先查 AppleDouble sidecar**：`dyld_shared_cache_arm64.symbols` 数据叉 0 字节，不代表符号没了；本目录同时有 `:com.apple.decmpfs`（magic `cmpf`, type 14 = CMP_RSRC_LZBITMAP）和 `:com.apple.ResourceFork`（真实压缩 payload）。附5.19.17.2 只读数据叉就宣布"符号表死路"是误判。本轮解压出 symbols 685817856B、`.34.dyldlinkedit` 27410432B、`.52.dyldlinkedit` 404865024B，`ipsw` 随即获得 3354 images / 52 subcaches 的完整符号能力（附5.19.19）。判"缺材料/高成本/需用户决策"前先看 sidecar 与解压工具。
38. **"函数语义"必须来自精确符号，不能来自字符串邻近或最近 imp**：三个 QC 热点精确符号是 `CA::Render::Server::server_thread+572`、`thread_fun+28`、`CA::WindowServer::IOMFBServer::thread_body+428`；此前"display-mode/EDR 协商""display service 名构造""objc trampoline"标签全部降级。即使拿到符号，也要区分"长期存在的 server thread 被采到"与"卡在该函数内"；没有调用/等待实证不得升级为根因（附5.19.19.3，重申 #23/#27/#35）。
39. **跨采样稳定的同步等待栈仍不等于零帧根因**：`AXBackBoardGlue _loadAuxiliaryBundles → NSXPCConnection → xpc_connection_send_message_with_reply_sync → LSCopyServerStore → mach_msg` 在 bbsample/pathprobe 两轮都稳定命中，且 `dispatch_group_wait_slow` 跨多块存在；但语义是辅助包/LaunchServices 查询，块 6 消失后零帧仍在。必须先证明该等待在 `sel=3` 关键路径上，才允许升级（附5.19.20.2，重申 #28/#33/#35）。
40. **有界重试循环（带计数器 + sleep）≠ 永久卡点**：`___CAMetalContextCreate_block_invoke+220` 的完整函数体是轮询 `IOAcceleratorES` 的 `IOMainPort/IOServiceMatching/IOServiceGetMatchingServices/IOIteratorNext/IOObjectRelease`，未命中就 `usleep(100000)`，计数上限 `0x12b`（约 30s）。它能解释启动延迟，不能当永久零帧根因；"Metal 零命中"旧说法只能按旧口径理解（附5.19.20.3，重申 #31/#38）。
41. **同一个 syscall 号在每个内核版本/探针里语义要回查当前源码**：`sleh.c` 现行 PATHPROBE 里 `tno=5` 是 `open`，`338/340/33` 才是修复后的 `stat64/lstat64/access`；`PATHPROBE ... tno=5` 贯穿到日志 13.9 万行是 AX bundle 文件打开，不能直接复辟"stat/access 稳态死循环"（附5.12 伪墙 #11，附5.19.20.2）。
42. **静态反汇编出的"条件判退"必须用实测证明该分支真的走**：反汇编 `shared_server_init` 见 `objectForKeyedSubscript:@"local" → boolValue → tbnz → 跳过 _detectDisplays`，静态上能完美解释 `sel=3=0`；但附5.19.20.3 精确栈在 pathprobe/bbsample 两轮都命中 `_detectDisplays`/`AppleDisplay::new_server`（pathprobe `serverWithOptions` 命中 5 次），证明运行时走"不跳过"路径，该判退未生效、不得当根因。"静态存在完美解释"≠"运行时触发"，重申 #23/#27/#35/#38（附5.19.21.3）。
43. **objc_msgSend 目标在 `__objc_stubs` 段，a2f 报 "not in any function" 是正常的，改用 a2s**：`0x18977f240` a2f 失败但 `a2s -d` = `_objc_msgSend$boolValue`。不要因 a2f 失败就断言"地址无符号/是新线索"。批量用 `tools/ipsw_a2s_batch.py`（内部 subprocess，避开 Windows 外层 `$变量` 展开与 a2f --in 的 OOM）。CFString key 解码：isa `__CFString`，+0x10 内联字符指针带 `0x4_0000_0000` tag，须减 tag 才是有效 VA（附5.19.21.2）。
44. **撤销"源码丢失"结论：替身驱动源码一直在 `$HOME_LINUX/src/unixnu/drivers/GopFramebuffer/NativeLegacyDisplay.cpp`**（1085 行 + 11 个 .bak）；"丢失"的只是 `LegacyDisplayProbe.cpp` 判据探针。此前"需源码"才说高成本，是没找对路径（附5.19.22.1）。判"无源码/需用户决策"前先全盘 `find`，不要只 grep 工作树。
45. **gdb 读计数器必须交叉验证地址有效 + 避开冻结瞬态**：先发 `c` 让 guest 跑几秒再 `\x03` 中断读（`tools/gdb_read_counters_live.py`）；读到的值必须用一个已知非零量交叉验证（本轮 `client_calls=4` 与历史吻合才采信）——否则全 0 可能只是冻结瞬态。符号类型 `t` 只是局部符号标记，不代表在 `__TEXT`；用 Mach-O 段表确认真段（本轮计数器都在 `__DATA`）。落在 `__TEXT_EXEC` 的 `swap_checkpoint/observed` 读到的是指令字（`ret`/`sub sp`），是函数非变量，不得当计数器（附5.19.22.3）。
46. **"default surface 缺失"伪墙的正确撤回理由**：附3.2 用"时序反了"撤回（蒙对结论但论据不准）；真正理由是 sel=3 handler 走 slot 174（family 原实现），而 slot 316 在 17.7 内核 family 从不调用（历史全段扫描 0 命中）——override slot 316 无用。且 sel=3 实测从未被调用，没人来取 surface，补 default surface 不改变零帧（附5.19.22.2）。

---

## D. 已确认的伪墙清单（10 条，不得再当依据）

| # | 曾被当作卡点 | 推翻原因 |
|---|---|---|
| 1 | `commits=4` 当帧计数 | 假温度计，恒 4 = boot-mode |
| 2 | 接收权永久卡 transit 无人取 | 接收权已落地、lsd 消费了；transit=1 是 MOVE 瞬态 |
| 3 | SRP 回包机制没触发（srpsent=0） | 探针 100 饱和 + link 时刻读取的正常瞬态；回包实际在跑 |
| 4 | 回包丢失（同 id 回包=0） | MIG id 偏移 0x10000000，判据本身错 |
| 5 | getServerStore 请求没到 lsd | brk 铁证证明到达（函数未执行 ≠ 请求没到进程） |
| 6 | sel=79 是零帧根因 | 修归零（slot 224 / OKCAP(224)）后仍零帧 |
| 7 | 缺 TimingElements/ColorElements 导致 CA 停 | 属性已完整发布仍零帧 |
| 8 | 缺 vsync client / tick 导致零帧 | 强制 3.2 万次 tick 仍零帧 |
| 9 | backboardd 忙轮询等 mach 回包 | 探针解码错；真实是无限阻塞 receive（正常 idle） |
| 10 | CA 不读 IORegistry 属性是最后鸿沟 | ATTRPROBE=0：CA 根本不走这条路径 |
| 11 | backboardd 稳态 stat/lstat/access×1036 + semwait×300 死循环，等一个永不来的信号（附5.12） | 附5.19.5 PATHPROBE 逐条打印 + 行号分布翻案：这些全在启动前 2 万行内，是 dyld 加载 framework/bundle 的一次性探测；行 21388 后归零。指针地址集中≠同一路径，是栈槽复用。 |

**伪墙共同模式**：把瞬态 / 饱和 / 错误解码的局部日志片段当定案 → 违反 A 组第 1、4 条。
**新增模式（第 11 条）**：把**启动期一次性爆发**误当**稳态死循环**——统计 syscall 条数不看时间分布就会中招。定案前必须画"事件数 vs 串口行号/时间"分布，确认贯穿全程而非集中在一小段。

## E. 当前状态快照（截至 2026-11-26，仅 17.7）

- **断点（唯一站得住）**：backboardd 连上 IOMFB、走完 16 selector、读到 800×600，但 `sel=3`（建 layer 的默认 surface）从未调用 → CA 建 layer 前停住 → 零帧。本轮 run `pathprobe-20261125-123637` 复证 `sel=3`=0。
- **根因（开放）**：CA 为何不建 layer 未定案。backboardd **某线程**（栈采样遍历索引 t=5..12，非主线程，见附5.19.13 撤回）反复落在 QuartzCore 的三个函数（精确符号见下），但"display/render-server 协商卡死"语义已降级，不得当根因。
- **已排除**：内核侧全部低成本因素；mach port 等待（附5.18 铁证否证）；**stat/semwait 稳态死循环（附5.19.5 翻案，实为启动期一次性 dyld 加载）**。
- **翻案记录**：附5.12 的 1036 stat + 300 semwait"稳态空转"已撤回（伪墙 #11）；PATHPROBE syscall 号错位真 bug 已修（`sleh.c.bak-prePathfix-20261125`，189→338/20→33/+340）。
- **当前内核** SHA256 `6c0a529b...`；ESP `esp-pathprobe`；run `pathprobe-20261125-123637`（177173 行，已停）。
- **剩余方向**：无已证实可修的根因。内核侧低成本探针信息增益耗尽（stat/PATHPROBE/mach/mode/vsync/属性全查尽）；稳态 tid=505 的 `tno=-94/-95/499` mach 循环早已解码且作废（§255.50.3/52）。**用户态符号化已解锁**（附5.19.19，翻案附5.19.17）：`ipsw` v3.1.752 + AppleDouble/LZBITMAP 解压后，DSC 完整符号可读；三热点精确符号为 `CA::Render::Server::server_thread+572`、`thread_fun+28`、`CA::WindowServer::IOMFBServer::thread_body+428`。旧"display 协商/display service 名构造/objc trampoline"标签降级，不等于卡点。**display 初始化首段已反汇编**（附5.19.21）：`serverWithOptions → shared_server_init → _detectDisplays → initWithCADisplayServer → addDisplay → attach_contexts → Server::start` 成功链精确符号化；静态判退 `local=true→跳过 _detectDisplays` 被实测命中否证（#42），不得当根因。断点仍在 `_detectDisplays` 是否产出有效 display、`Server::start` 到 IOMFB `sel=3` 之间是否被调用——静态看不到，需运行时探针/用户态栈；`sel=3=0` 零帧事实不变。

---

维护约定：每轮若新增铁律或推翻旧结论，同步更新本文件与 HANDOVER，双端 md5 保持一致。

## F. 2026-11-26 新增铁律

- **#43 配置可比性铁律**：拿某轮跑机的诊断量（如 `metal_opens=0`）下结论前，必须逐字核对该轮 QEMU 命令行的相关配置。**反例**：`metalprobe-20261126-1335` 无 `-object memory-backend-file,share=on` / 无 `-fw_cfg opt/org.unixnu/shared-window`（`-m 6144`），而 `QemuMetalPublish.cpp` 第一行就是 `if (native_shared_window_stage < 4) return;`——服务根本没发布，`metal_opens=0` 是配置错配，不能当成"用户态 Metal 栈尝试过但失败"的证据。不同配置的轮次（`probe-shared-window` stage=4 vs 本轮 stage=0）结论不可混用。
- **#44 grep 调用点不能只搜主目录**：判断"函数有没有被调用"时，调用点可能在别的子目录、用不同命名或从别的头文件 extern 进来。**反例**：本轮两次断言 `native_qemu_metal_publish` 是"孤儿函数/无调用点"，真实调用在 `kits/qemu/LegacyDisplayProbe.cpp:631`（不在 `QemuMetal/` 子目录）。下"无调用点"结论前，必须对整个 tree 用函数裸名 + 全限定名各搜一遍，且用已有运行时数据（如 metal_diag stage=4）交叉验证——运行时证明它被调用过，静态 grep 没找到就是 grep 的错，不是函数的错。
- **#45 栈采样字符串 ≠ 调用语义**：`A5STR tag=0x93`（`sleh.c` 30s wall-clock 栈采样）里出现的字符串指针值（如 `"IOAcceleratorES"`）只证明某采样帧的参数指向该字符串，可来自任何子栈/任何进程；不得据此宣称"某进程正在查 X service"（与 #23/#35 同类）。语义升级必须有 call-site 或返回值实证。

## G. 2026-11-26 再新增铁律

- **#46 判据形态不能预设**：找"实测证据"时不得预设证据必须是截图。反例：复核 iOS 27 出帧时只找截图，漏判了 tomacco 的 `docs/virtual-ios/how-it-works.md` 里日志/帧率数值（2-6→10-15 changed fps）/ GPU 提交计数（2847 次、none declined）/ PPM 抓帧——这些都是实测，只是形态不同。判据按实际形态认：截图、日志、数值、PPM、单测结果都算，先看项目用什么方式记录证据。
- **#47 "公开仓库里没有"必须有搜索范围**：说"某个生态没有 X"之前，必须枚举该生态的项目集合并逐一核过，不能只查一个仓库就推广到全局。反例：只查了 macos_gg_qemu 就说"Reims vGPU 生态里 iOS 27 无实测"，被 tomacco 反例推翻。正确写法是分范围陈述：A 仓库无实测 / B 生态有实测。

- **#48 最终运行环境必须先核实**：动技术选型前先确认"代码最终跑在哪个 OS/环境"，并**实测**该环境是否具备方案依赖的底层能力。反例：整个项目默认 WSL 开发，但用户最终要 Windows 原生；Windows QEMU 11.1.0 根本没有 `memory-backend-file`/ivshmem，shared-window 方案无法原样移植。WSL 有的能力 ≠ Windows 有。文档/跑机不得以开发环境代替交付环境。

- **#49 计数器盲区铁律**：文本日志里"某方法 0 次"必须先查该方法是否真被 hook 且计数。反例：附5.19.32 把 `enc=27` 误读成"27 个 encoder 一个都没 end"，实际日志有 3 条 `endEncoding`；`logSel` 每个 selector 只写前 3 次文本、之后仅计数（qemu_metal_m19.m:341）。`draws=0` 也可能是盲区（`dispatchThreadsPerTile:` 走通用 G 日志不进 gDraws）。判定必须读独立二进制块（QM_STATS 0x11000，magic 校验）并区分"计数器盲区"与"真没发生"；只有 `commits=0` 无此盲区（三种 commit 形式都计数）。

- **#50 TCG 下 guest 时间 ≠ wall-clock 时间**：判断按 guest 秒触发的探针/事件是否发生，必须读串口内 `1970-01-01 HH:MM:SS` 时间戳测 guest 实际推进量（实测约 24:1，420s wall-clock 只推进 17.4s guest）。反例：附5.19.32–34 用 17 秒窗口的 `commits=0` 下"稳定停点/CA 不提交"结论，而 beat4 的 probeDisplays（20s）、beat6 的 probeContexts（30s）根本没触发——判据窗口不足。所有历史跑机 guest 跨度都只有 17–20 秒，从未测过 settled state。跑机前先算 guest 时间预算，跑完先看时间戳跨度。

- **#51 guest 时间戳的适用范围**：串口 `1970-01-01` 时间戳只在 launchd 启动阶段打印（本轮只到第 488 行），之后不再出现；不可用它的跨度推断 guest 全程运行时间，也不可用 `hostBeat`（host 侧 10ms 循环计数）代替 guest 时间。判断 guest 是否持续运行要用贯穿全程的探针（P118STACK、STRACE 内部计数 `tno=499 a4` 等）；判断按 beat 触发的事件是否发生，必须让心跳日志自带 guest 单调时钟值。

- **#52 插件寿命 ≠ 跑机时长（取代 #50）**：guest 插件在 TCG 下可能要到 **380–400s wall** 才加载（实测 `logWritten` 由 0 变 15947 的时点），beat 是从插件加载起算的。禁止用 launchd 时间戳或总 wall-clock 长度推断 beat 是否发生；禁止把"只有 hb 1 / 没有 hb"说成心跳冻结——那可能只是实验在插件刚起步时结束。定案前必须：① 周期性采样 guest 文本环的 `logWritten` 找到插件零点；② 让 hb 自带 guest 单调 tick；③ 跑机时长至少留出插件启动后若干 beat 的余量（本类配置 ≥1200s）。反例：两次 420s 跑机分别抓到 `hb 1` 和 0 条 hb，据此推出的"前端安静/CA 不 commit"全部撤回。
- **#53 内核栈 `lr` 带 slide**：`P118F … lr=` 是运行时 dyld 地址，必须先确定 slide 再送 `ipsw dyld a2f`，否则会得到完全无关的符号（曾误得 JSC/NL/AV1）。定 slide 的办法：拿已知热点 unslid 值与实际 `lr` 求差，多帧一致才算。另：`a2f` 批处理会 OOM，必须单地址调用。
- **#54 观测探针会扰动时序**：TCG 下新增的 IORegistry/跨进程枚举探针本身可能耗时数百秒 wall（实测 beat1 的 `probeDisplays()` 让 hb1→hb2 的 guest tick 差涨到正常值的 ~16 倍）。因此：① 心跳必须带 guest 单调 tick，不能只靠 beat 序号；② "连续 beat 缺失"先怀疑探针阻塞，不要直接判进程/线程死亡；③ 判据取探针**输出内容**而非探针是否按时返回。



## H. 2026-11-26 晚间 自查翻案（观测侧错误）

- **#55 禁止用 `tr -d \0` 清洗 WSL/Git Bash 输出**：MSYS 下它删的是反斜杠与数字 `0`，不是 NUL 字节。曾把 `commits=0` 读成 `commits=`、`mt=32854534602` 读成 `mt=3285453462`，据此误判「mt 不单调」。数值判据必须走 `cat -v` 或 Python 直读原始 JSON，不经该管道。
- **#56 panic 字符串要查源码出处再归因**：`handshake structure not initialized` 来自 `osfmk/kdp/output_stages/out_shmem.c:499`，是 coredump 输出阶段日志，与 QemuMetal 设备握手无关；名字相似不等于因果。panic 根因要看 pc/lr 符号化 + far/esr，不能看 coredump 附言。
- **#57 探针无输出先查节拍门槛，再看停点**：m26≥24、m28=5/15/30、m29=8/20/40、m34=24/60/96/150、m36=12/24/60；某拍没有某探针输出属正常，不代表卡死。判断心跳是否停要看 `hb` 本身是否继续打印。guest 日志冻结后必须再看 serial.log 尾部是否有 panic，不能凭日志停就断言「进程仍活着/原因未定」。
- **#58 「某机制没产出」先查开关是否打开**：M29 从未运行真因是 boot-args 无 `native_m29=1`（`m32RemoteWanted()` 恒 0）+ 心跳到不了 beat8，不是机制本身失败。下结论前先确认 boot-args、节拍门槛、日志三者都满足。



- **#59 心跳停摆/panic 要看是否可复现**：`…193754` 那轮 hb5 停 + 内核 panic（`_cpu_xcall_internal+0x78` data abort far=0）在 `…201142` obs2 轮完全没复现（panic=0，hb 健康到 hb18，beat15 M28 正常）。偶发的晚期 panic 不能当常态卡点；判断常态必须多轮对照。
- **#60 ownership 字段读数要有阳性对照且区分「字段 0」与「selector 未实现」**：obs2 的 `remote=0/pid=0/conn=0/rmt=0` 与 `contextId=非0/layer/bounds/contents 可读` 并存，说明 responds→objc_msgSend 链路正常；但 CAContext 是否实现 `isRemote/processIdentifier` 未离线证实（dsc 工具对 split cache 映射出 0 方法），因此只能当待证线索，不能当「SpringBoard 未提交」的铁证。

- **#61 dsc split-cache 类名指针编码未解出（工具链障碍，如实记录）**：QuartzCore 的 `__objc_classlist`/`__objc_data`/`__objc_const` 段可读（class highbase `-0x20000000000`、ro highbase `+0x100000000` 已验证），但 class_ro.name 字段是带 tag 的编码（`0x80189707a40`/`0x2018970b4a0`/`0x40186d47829` 等），简单低位掩码解出的地址落在 `__objc_methlist` 区而非 `__objc_classname`，无法枚举 CAContext 的方法表。`objc_sym_fixed.py` 当前 lists=0。结论：obs2 的 `isRemote/processIdentifier` 是否实现无法离线确认，ownership 字段维持「待证线索」级别，不得当铁证。


- **#62 探索性探针的停点逐轮不同，单轮不得当确定性卡点**：同内核同 boot-args 的三轮，心跳分别停在 hb1/hb5/hb18；obs3 那轮卡在 `probeContexts()` 的 `[CAContext allContexts]`（obs2/obs3 共有代码，非新增字段），但 guest 整体仍在跑（无 panic，backboardd mach_msg2 循环继续）。判定「卡在哪」必须区分「addon 心跳线程停」与「guest 整体停」，且多轮对照后才下结论。



- **#63 观测窗口要按 guest 到达目标 beat 的时间定，不能按固定 wall 秒数**：TCG 下 guest 插件到 hb1 的 wall 时间从 ~390s 到 ~840s 波动（obs vs obs5），`--wait` 若卡在目标 beat 之前就截断，目标探针一行不出，不等于探针 bug。把探针提前到更早 beat 仍可能被截；定窗口前先看已有 hb 打点时间线。
- **#64 研究级路线失败要设止损点**：M29 远程注入连续多轮（从未成功产出）后，按「再修一次仍拿不到就停手」的承诺止损，如实交付未定案，不无限追加长跑机。空转跑机不产生新信息时，停手比重试更有价值。


## I. 2026-11-26 晚间 离线拆盒与 B 方案纪律

- **#65 汇编里的立即数 `#3` 不等于 IOMFB selector 3**：`CA::Render::Server::server_thread+0x710` 的 `mov w0,#3` 是 `add_callback` 的 `CallbackBehavior` 枚举。判定 selector 必须以调用目标 + 参数位置（本例是 IOMFB 的 `mov w1,#3` / `mov w2,#3` → IOConnect 调用）为准，不能只看数字相同。
- **#66 `ipsw dyld xref` 会 OOM，改走直接字节扫描**：在 3GB split DSC 上 xref / a2f --in 触发 `getHeaderInfoRO` 大分配 OOM。直接按 subcache mapping 读 `__TEXT` 并解码 `bl/b` 立即数（`dsc-tools/find_bl_xref.py`）或扫 8 字节指针（`find_ptr_xref.py`）是可靠替代；不要因工具 OOM 就断言"无调用者"。
- **#67 断点函数必须先做字节哈希校验**：运行时 VA = unslid + slide，slide 每轮不同。脚本启动时对 7 个目标函数从 DSC 读原始字节比对 sha256，不一致即中止；命中时要记录 pc / x0 / x1 / x2 / lr，不能只记"有命中"。
- **#68 B 方案是唯一未试过的"动态拆盒"手段，但仍需实证**：静态反汇编只能证明"存在这条链"，不能证明"运行时走到"。不要用"静态看到 sel=3 调用点"推出"CA 已经调用 sel=3"；运行判据只有命中/未命中两种，未命中不得改写成"函数不存在"。

- **#69 `grep "sel=3"` 会误命中 sel=33**：判据必须带尾随空格或完整正则（`NLDM:val sel=3 `），否则 `sel=33` 被计成 sel=3，凭空造出"调用过一次"的假象。同理任何 selector 计数都要防前缀/子串误匹配。
- **#70 Z0 断点窗口要覆盖到目标线程真正启动之后**：本轮 t=240 装断点，CA 线程 t=405 才命中；必须记录 armed 时刻与命中时刻，并确认目标函数在断点安装前没被调用（用贯穿全时段的内核侧计数交叉验证），否则"0 命中"可能是窗口截断。


## 附5.19.50 CA 判退点第二轮：帧事务真实存在，缺口收窄到 render_for_time 内部（2026-11-27 02:37–02:57）

### 5.19.50.1 配置与机制
- 产物 `$BUILD_ROOT/qemu/run/probe-ca-gate-20261127-023700/`；ESP `esp-m19obs2`、内核 `6c0a529b76af02`、ADT/boot-args/host/QEMU 命令全部未变。
- 唯一增加 `-gdb unix:...` + 19 个只读 Z0 断点；17 个函数体启动前从 DSC 读字节比对 sha256，全部 MATCH；slide `0x17310000`（t=200 从 launchd 读出），19/19 断点安装成功。未写 guest 内存、未改内核/规范 addon、未碰 26/27、无假 UI。
- 命中记录含 pc/x0/x1/x2/x3/lr；对 6 个函数在首次进入时按 LR 装返回断点，只取第一次返回。

### 5.19.50.2 硬数据（全部命中集中在 t=418–436）
| 层 | 断点 | 命中 | 返回值 |
|---|---|---:|---|
| 客户端 | `CA::Context::commit_transaction` | 8 | 首次返回 1 |
| 客户端 | `CA::Layer::commit_if_needed` | 4 | 首次返回 1 |
| 客户端 | `CA::Transaction::run_commit_handlers` | 4 | — |
| 服务端 | `CA::Render::Server::server_thread` | 3 | — |
| 服务端 | `CA::WindowServer::Server::render_for_time` | 8 | 首次返回 **0** |
| IOMFB 判退 | `IOMFBDisplay::can_update` | 8 | 首次返回 **0** |
| IOMFB 判退 | `IOMFBDisplay::can_update_` | 8 | 首次返回 1 |
| IOMFB 判退 | `IOMFBDisplay::is_ready` | 8 | 首次返回 1 |
| 初始化 | `update_framebuffer_locked` | 4 | — |
| 初始化 | `swap_set_layer` / `fb_swap_set_layer` | 4 / 4 | — |
| 下游 | `IOMFBGetLayerDefaultSurface` / `_kern_GetLayerDefaultSurface` / 两处 `mov w#,#3` | **0** | — |

交叉验证：串口 `NLDM:val sel=3 ` **0** 条；host 只有 1 次 `QM_OPEN`，无 PRESENT/SUBMIT；guest 计数器仍是 `calls=1673 commits=0`。未知停机 0，panic 仅为启动期 `gPanicBase`/`DumpPanic` 字样，无 `Kernel data abort`。

### 5.19.50.3 重要翻案：撤回「CA 根本没产生帧事务」
上轮 5.19.49 把缺口表述为「SpringBoard UI layer tree 没送到 render server，或 CA 提前判退」；本轮实测证明**客户端事务确实存在**：`commit_transaction` 命中 8 次且返回 1，`commit_if_needed` 命中 4 次，`run_commit_handlers` 命中 4 次。服务端 `server_thread → render_for_time` 也真实进入。因此「没有帧事务」「SpringBoard UI 完全没到 CA」这条路作废（记入 checklist #71）。

### 5.19.50.4 另一个必须纠正的误读：sel=84 空 swap 不是帧提交
串口出现 1 次 `NLDM:val sel=84 st=0x0 in=0x0,0x0,0x0`，时间上和 `fb_swap_set_layer` 命中相邻，但把返回地址符号化后：
- `update_framebuffer_locked` 的调用者是 `IOMFBDisplay::IOMFBDisplay(...)+2272`（display 构造函数）；
- `swap_set_layer` 的调用者是 `IOMFBDisplay::set_all_layers_to_null(bool)+184`；
- `fb_swap_set_layer` 的调用者是 `swap_set_layer+1496`。
入口寄存器：`swap_set_layer x1=0/x2=0/x3=0`；`fb_swap_set_layer x1=0/x2=0/x3=0x16fa1ee60`，但函数体在 `x2==0` 时把 `x3` 清零后下 sel=84。故这是**显示初始化时的空层重置**，不是真实帧 swap；不能拿它当「已经提交一帧」的证据，也不能拿它解释 QemuMetal commit=0。

### 5.19.50.5 新钉死的唯一缺口
`render_for_time` 被真实调用，但首次返回 0；`can_update` 返回 0 而 `can_update_` / `is_ready` 返回 1。由于返回断点只抓首次返回，且 8 次调用可能走不同分支，`can_update=0` 不能强行推广到全部调用（记入 checklist #72）。当前可站住的表述只有：**帧事务到达 CA 服务端，render_for_time 进入后返回 0；下游 IOMFB sel=3 与 QemuMetal commit 从未发生。**

### 5.19.50.6 下一步（已启动，短窗口）
同一 gdbstub 机制加 `render_exit` 最小档：只打 `render_for_time` 入口、两个 `ret` 出口（`0x189521694`/`0x189521dac`）和四个早期分支出口（`0x189521628`/`0x1895218a0`/`0x189521968`/`0x1895219ac`），8 个函数体哈希已离线校验。判据：哪个出口命中 + 出口处 x0，直接回答「返回 0 是哪条判退分支」。预计 700s 窗口，仍不改内核/addon/boot-args/26/27。


## J. 2026-11-27 凌晨 新增铁律（CA 判退点第二轮）

- **#71 不要再说「CA 没产生帧事务」**：`probe-ca-gate-20261127-023700` 实测 `CA::Context::commit_transaction` 8 次、`CA::Layer::commit_if_needed` 4 次、`CA::Transaction::run_commit_handlers` 4 次，且客户端返回 1；服务端 `render_for_time` 8 次。上轮「UI 未到 CA」表述作废。剩余缺口是 `render_for_time` 内部为何返回 0。
- **#72 首次返回断点不能推广到所有调用**：本轮对 6 个函数按首次 LR 装返回断点，只抓第一次返回。`can_update` 首次返回 0，但 `can_update_` 首次返回 1，二者来自不同调用。除非逐次配对 LR/调用序号，不得写「can_update 永远返回 0」。
- **#73 初始化期 IOMFB selector 不等于帧提交**：本轮 sel=84 1 次、入参全 0，符号化 LR 后确认来自 `IOMFBDisplay::set_all_layers_to_null(bool)`；`update_framebuffer_locked` 来自 display 构造函数。判定「是否提交帧」必须符号化调用者 LR 并检查 surface/update 参数，不能只看到 IOMFB selector 命中就算出帧。
- **#74 GDB `g` 包 FPSIMD 偏移未验证**：本轮 d0/d1 解析为 None，未用于任何判据。后续若要读 `can_update` 的 double 参数，必须先用已知寄存器/浮点值校准偏移，不能凭猜测使用。


## 附5.19.51 render_exit 最小档：零返回走唯一早退分支（2026-11-27 02:59–03:11）

### 5.19.51.1 配置
- 产物 `$BUILD_ROOT/qemu/run/probe-render-exit-20261127-025944/`；ESP/内核/ADT/boot-args/host 与上轮逐项一致。
- 同一 `_probe_ca_gate.py` 新增 `render_exit` 档，只装 8 个只读 Z0 断点：`server_thread` 入口、`render_for_time` 入口、两个 `ret` 出口、四个早期分支出口。8 个函数体哈希全 MATCH；slide `0xb72c000`；t=200 装断点 8/8。未改任何系统状态。

### 5.19.51.2 硬数据
| 断点 | unslid VA | 命中 | 出口 x0 |
|---|---|---:|---|
| `CA::Render::Server::server_thread` | `0x189444818` | 3 | — |
| `render_for_time` 入口 | `0x18951dde0` | 4 | — |
| 早退分支 `br_628` | `0x189521628` | **4** | — |
| 第一出口 `exit_early` | `0x189521694` | **4** | **0x0** |
| 第二出口 `exit_late` | `0x189521dac` | 4 | `0x100c0f2c0`（非零） |
| `br_8a0` / `br_968` / `br_9ac` | — | **0** | — |

命中时点：t=397 `server_thread`，t=404 `render_entry → br_628 → exit_early`，t=413–414 `exit_late`。串口 `NLDM:val sel=3 `=0，`sel=84`=1（仍为初始化空 swap），`Kernel data abort`=0。

### 5.19.51.3 定性
从 `server_thread` 发出的 `render_for_time` 调用（4 次）**全部**走 `0x189521628` 早退分支并从 `0x189521694` 返回 `x0=0`。另三个早期分支一次未命中。`exit_late` 的非零 x0 属于另一条调用路径（LR `0x1895ea78`，在 render_for_time 内部），不能拿来推翻「server_thread 这条调用返回 0」。

### 5.19.51.4 早退条件（静态，最后一轮在读）
`0x18951de94 ldrb w9,[x27,#0x1e0]`（x27=render_for_time 的 this），`0x18951de98 cbnz w9,0x189521628`；若 w9==0，再走 `0x18951de9c tbnz w8,#0,0x189521628`，其中 w8 来自 `[vtable+0x30]` 的 bit5。故返回 0 的二选一条件是：**Server 对象 +0x1e0 标志非零**，或 **vtable capability bit5 置位**。已备 `render_cond` 档，在 `0x18951de98`/`0x18951de9c` 读 x9/x8/x27 做最终裁决。


- **#75 同一函数两个 ret 出口要按调用路径分开**：`render_exit` 档里 `exit_early` 4 次 x0=0（来自 `server_thread` 经虚表的调用），`exit_late` 4 次 x0 非零（LR 指向 render_for_time 内部的另一路径）。不能把非零出口混进来宣称「render_for_time 有时返回 1」，也不能用它否定返回 0 那条路径。
- **#76 最小 profile 的 summary 字段是占位**：`render_exit`/`render_cond` 档的 summary 仍保留 `client_commit`/`iomfb_can_update` 等字段且会显示 0，因为那些断点根本没装。判据只看 `hit_sites` 与各 site 的 hits；不要把占位 0 读成「客户端没提交」。


## 附5.19.52 render_cond 档：早退 100% 成立，但静态条件与运行时寄存器冲突（2026-11-27 03:12–03:45）

### 5.19.52.1 三轮排查过程（都是零改系统，只加只读 Z0）
1. 首轮 cap=4：`cond_w9` 4 次、`cond_w8` 4 次均读到 x9=0/x8=0，但 `br_628` 4 次命中。最初误判为「tbnz 条件成立」，后自查发现前 4 次条件为假，断点被移除后才有后续早退，故撤回。
2. 第二轮 cap=20、max-total=200：`render_entry/cond_w9/cond_w8/br_628/exit_early` 各 20 次，条件仍全 0。仍不能排除「20 次之后条件才变真」。
3. 第三轮 cap=100、max-total=500，产物 `$BUILD_ROOT/qemu/run/probe-render-cond-20261127-033413/`；slide `0x1db48000`，t=200 装断点 5/5，命中集中在 t=402–428。最终数据：
   - `render_entry` **100** 次（x0=this=`0x101705e80`，lr=`server_thread` 内 `0x1894449b8`）
   - `cond_w9` **100** 次，**x9 全为 0**（`ldrb w9,[x27,#0x1e0]` 读出的字节为 0）
   - `cond_w8` **100** 次，**x8 全为 0**（bit0=0）
   - `br_628` **100** 次
   - `exit_early` **100** 次，**x0 全为 0**

### 5.19.52.2 静态与运行时的冲突（不硬猜）
静态反汇编（`ipsw` + 独立 aarch64 objdump 双验证）显示全函数只有两条指令跳向 `0x189521628`：
- `0x18951de98 cbnz w9, 0x189521628`
- `0x18951de9c tbnz w8,#0, 0x189521628`
若运行时 w9=0 且 w8=0，两条都不该跳；但 100 次调用全部到达 `br_628` 并从 `exit_early` 返回 0。离线扫描 QuartzCore 全段，也只找到这两条指向该地址的条件分支，未发现第三处直接跳转或寄存器间接跳转。

**因此不能宣称「Server+0x1e0 标志非零」或「vtable bit5 置位」是早退原因**——两者在运行时都读到假。这是一个未解开的观测矛盾，需要单步轨迹或硬件分支追踪才能裁决；继续靠静态立即数推理会重犯 #65/#68 类错误。

### 5.19.52.3 可站住的最终结论（到此为止）
- 帧事务确实存在：客户端 `commit_transaction` 命中，`server_thread` → `render_for_time` 每次都进入。
- `render_for_time` **100/100** 走到 `0x189521628` 早退块，并从 `0x189521694` 返回 `x0=0`；QemuMetal `commits=0`、IOMFB `sel=3=0`、host 无 PRESENT/SUBMIT 全程未变。
- 零帧的最后缺口已收窄到 `render_for_time` 入口后的早退块内部；但**触发该早退的具体谓词尚未定案**。这是诚实边界，不用假 UI、不改内核/规范 addon/boot-args、未碰 26/27。

### 5.19.52.4 下一步（若继续）
唯一有意义的手段是从 `0x18951de9c` 做 GDB 单步，记录后续 20–50 条指令的真实 PC 轨迹，看到底哪条指令跳到 `0x189521628`；或改用硬件分支追踪。不再追加同类「多打几个入口断点」的跑机，因为已经证明那只会重复同一矛盾。


- **#77 断点命中上限会造成伪相关**：`cond_w9`/`cond_w8` 若 cap=4 或 20，会先被移除，后面的 `br_628` 命中看起来像「条件成立」。必须用足够高的 cap（本例 100）并核对各 site 命中数/顺序，才能把条件与结果逐次配对。
- **#78 静态条件与运行时寄存器冲突时不得选边**：本例 w9=0、w8=0 但 100/100 仍早退。不得为了给出漂亮结论而宣称其中某个标志为真；应标记为未定案，转单步/硬件追踪。违背此条就是重犯 #65/#68。


## 附5.19.53 重大自查撤回：Z0 断点没有「越过」步骤，所有命中计数皆为伪影（2026-11-27 04:00–04:10）

### 5.19.53.1 触发点
按用户「再跑 3 小时」的要求做跑前自查。核对 `probe-render-cond-20261127-033413/render_cond.json` 的 `hits` 时间序列时发现：

| site | 命中数 | cap | 命中时间 |
|---|---:|---:|---|
| `render_entry` | 100 | 100 | 401.6..406.7 |
| `cond_w9` | 100 | 100 | 406.7..411.9 |
| `cond_w8` | 100 | 100 | 411.9..417.0 |
| `br_628` | 100 | 100 | 417.1..422.2 |
| `exit_early` | 100 | 100 | 422.3..427.7 |

若真是同一次调用穿过五个点，日志应呈 `entry→cond_w9→cond_w8→br_628→exit_early` 交替；实际是**每个点各 100 次、按断点顺序分段、每段约 5 秒**。

### 5.19.53.2 根因（代码级铁证）
`_probe_ca_gate.py` 命中处理末尾直接 `gdb.send('c')`，**没有** QEMU gdbstub 软件断点必需的
`z0,<addr>,4`（恢复原指令）→ `s`（单步越过 brk）→ `Z0,<addr>,4`（重装）三步。
CPU 因此停在同一条 `brk` 上反复触发同一个断点，直到该 site 命中数达到 `max_hits` 被移除，才轮到下一个断点。`_probe_sel3_chain.py` 同样是 `gdb.send('c')` 直连，同一缺陷。

交叉验证：`probe-ca-gate-20261127-023700/ca_gate.json` 里 **13 个 site 的命中数全部恰好等于各自 cap**（8/4/4/8/8/4/8/8/4/4/8/3/3），`probe-sel3-20261126-232922` 中 `server_start`/`server_thread`/`iomfb_thread` 各 3 次也等于 cap。这不是巧合，是同一 bug。

### 5.19.53.3 撤回清单（以下旧结论一律作废）
- 撤回附5.19.49–52 中所有**基于命中次数**的推断：`Server::start`/`server_thread`/`IOMFBServer::thread_body` 各「3 次」、`commit_transaction`「8 次」、`commit_if_needed`「4 次」、`render_for_time`「4 次/100 次进入」、「100/100 早退并返回 x0=0」、各 site 的 x0/x1/x2/x8/x9/x27 寄存器值（它们来自同一断点被反复触发的同一现场，不是逐次采样）。
- 撤回「帧事务确实存在」「帧已走到 swap 边缘」「render server 线程确实跑起来」等由上述计数支撑的结论。它们现在**全部无证据**。
- 撤回附5.19.52.2 的「静态与运行时冲突」提法：冲突本身是 bug 产物，w9=0/x8=0 的 100 次读数只是同一个现场被重复读取。此前「不得选边」的谨慎是对的，但原因说错了。
- 撤回附5.19.51.3 关于 `exit_late` 非零 x0 的调用路径判断（同样来自伪计数）。

### 5.19.53.4 仍然成立的部分（不依赖断点命中计数）
- `NLDM:val sel=3 ` 串口精确计数 = 0；`sel=84` = 1 且入参全 0（初始化空 swap），来自内核串口文本本身。
- QemuMetal `calls=1673 commits=0`、host 侧仅 1 次 `QM_OPEN`、无 `QM_COMMIT/PRESENT/SUBMIT`，来自 addon 计数器与 host 协议日志，不受 gdbstub 影响。
- 静态反汇编结论仍成立：`_kern_GetLayerDefaultSurface` 中 `w1=#3`，QuartzCore 全段只有两条条件分支指向 `0x189521628`。
- 因此「没有人走到 IOMFB `sel=3`」这一方向性结论仍站得住（断点 0 命中意味着确实没执行到；没命中就不存在卡在同一 brk 的机制）。但**上游到底停在哪一步重新变成未知**。

### 5.19.53.5 修复与重跑
给两个探针改为：命中后先 `z0` 移除当前断点 → `s` 单步越过 → `Z0` 重装 → `c` 继续；返回值断点同理。重跑前先做**小窗口自检**：若各 site 命中数不再等于 cap、且时间序列呈交替出现，才算修复成功；否则继续撤回。3 小时长跑只在自检通过后进行。


- **#79 软件断点命中后必须单步越过**：QEMU gdbstub `Z0` 是替换首字节为 `brk` 的软件断点。命中后只发 `c` 会在同一地址反复触发，直到 cap 用完才移除。必须 `z0,addr,4` → `s` → `Z0,addr,4` → `c`。两个探针 `_probe_ca_gate.py`/`_probe_sel3_chain.py` 都曾缺这一步。
- **#80 「每个 site 命中数恰好等于 cap」是伪计数铁证**：真实调用不会让所有断点同时命中各自上限。看到这种模式先怀疑探针，不要解释成业务行为。附5.19.49–52 全部因此撤回。
- **#81 命中时间序列必须交替才可信**：同一函数链上的多个断点应呈 `A→B→C` 交替；若呈 `A×N→B×N→C×N` 分段，就是断点未越过。跑机后先查时间序列再读寄存器。
- **#82 撤回要分清依赖链**：伪计数只污染「基于命中次数的推断」；串口文本、addon 计数器、host 协议日志、静态反汇编不受影响。不要把有效证据一起扔掉，也不要把失效证据继续当结论。


## 附5.19.54 Z0 修复自检通过：伪计数消失，但暴露 br_628 新 anomaly（2026-11-27 04:03–04:20）

### 5.19.54.1 修复内容
`_probe_ca_gate.py` 与 `_probe_sel3_chain.py` 命中处理改为 `z0 → s → Z0 → c`（checklist #79）。新增 `tools/check_z0_fix.py` 做客观判定：看时间序列是否重叠、首 25 命中是否交错、单步次数是否等于命中数。

### 5.19.54.2 自检产物与判据
产物 `$BUILD_ROOT/qemu/run/probe-render-cond-20261127-040325/`，720s，slide `0xa188000`，5/5 断点装上，step_overs=500=hit_count。
- 命中序列：`render_entry → cond_w9 → cond_w8 → br_628 → exit_early` **逐次交错**（首 20 命中重复该 5 元模式），不再是修复前的分段伪影。
- 五个 site 时间范围全部重叠（405.3..447.6），同一 site 的 x0 逐次变化（如 `render_entry` x0 在 `0x11bf05e80`/`0x11bf076a0`/`0x11bf04240` 间变化）。
- `check_z0_fix.py` 判定 **FIX WORKED**。修复前的判据 `all_at_cap` 是假阳性：因为 `max_total=500` 恰好等于 5 个 cap×100。

### 5.19.54.3 真实寄存器：旧矛盾消失，新 anomaly 出现
修复后的真实读数（每次调用交错采样，非重复同一现场）：
- `cond_w9` 100 次：x9 **全为 0**（`ldrb w9,[x27,#0x1e0]` 读出 0），x27 = 合法 this（`0x11bf04240` 等）。
- `cond_w8` 100 次：x8 **全为 0**（bit0=0）。
- `br_628` 100 次：x27 = `0x1`/`0x3`（**不再是 this**），x9 = `0x1f7934000`（**不再是字节**），x8 = 变化的堆地址。
- `exit_early` 100 次：x0 全为 0（返回 0 仍成立）。

**这推翻了附5.19.52 的观测矛盾提法**：旧矛盾（w9=0 且 w8=0 却早退）本身是伪计数造成的假象。修复后 w9=0/x8=0 仍成立，但 `br_628` 的寄存器上下文与 `cond_w9/cond_w8` **完全不同**——说明到达 `0x189521628` 的**不是**那两条条件分支，而是另一个执行上下文/调用路径。静态扫描只找到两条条件分支指向该地址，因此必然存在我们尚未识别的入路（可能是 tail-call/共享尾块/另一函数的 `b` 复用该地址，或 gdbstub 地址解析偏差）。

### 5.19.54.4 当前可站住的结论
- 帧事务存在、客户端 `commit_transaction` 命中、服务端 `render_for_time` 进入——这些**仍需重跑确认**（旧计数已撤回，本轮只打了 render_cond 5 点，没有 ca_gate 全档）。
- `render_for_time` 从 `0x189521694` 返回 x0=0 这一出口在自检中 100/100 成立（真实交错采样）。
- 到 `0x189521628` 的入路未定案，且已确认不是 `cbnz w9`/`tbnz w8` 这两条（运行时条件为假且上下文不同）。
- QemuMetal `commits=0`、`sel=3=0`、host 无 PRESENT/SUBMIT 全程不变。

### 5.19.54.5 下一步
3 小时 ca_gate 全档长跑：用修复后的探针重采所有 19 个断点，确认帧事务/客户端提交是否真的存在（这次计数可信），并在 `0x189521628` 上游用单步 PC 轨迹找真正的入路。


- **#83 「所有 site 命中数=cap」要区分两种成因**：真 bug 是分段命中+同现场重复；若 `max_total` 恰好等于 `sum(caps)`，各 site 到 cap 是正常的。判定要看时间序列是否重叠、首 N 命中是否交错、同一 site 的 x0 是否变化，不能只看 `all_at_cap`。
- **#84 探针 bug 会制造「看起来合理的矛盾」**：附5.19.52 的 w9=0/x8=0 却早退，是伪计数把同一现场重复 100 次造成的。修复后 w9/x8 仍 0，但 `br_628` 的 x27/x9 上下文完全不同，揭示真正问题是「另有入路」。遇到静态与运行时冲突，先验证观测工具本身。
- **#85 单步越过软件断点后，寄存器的上下文归属必须核对**：`br_628` 命中时 x27=1 而非 this，说明到达该地址的不是预期调用路径。不要因为地址匹配就认定是同一逻辑分支。


## 附5.19.55 单步 PC 轨迹翻案：br_628 命中是多核撞点假象，render_for_time 走的是正常路径（2026-11-27 04:17–04:30）

### 5.19.55.1 实验设计
新增 `_probe_ca_gate.py --profile trace`：只在 `cond_w8`（`0x18951de9c`，`tbnz w8,#0`）放 1 个 Z0 断点，命中后连续 `s` 单步 8 次，每步用 `g` 读 PC。判据是 PC 轨迹本身，不依赖寄存器归属。产物 `$BUILD_ROOT/qemu/run/probe-pctrace-20261127-041752/`，560s，slide `0x24e4000`，函数体哈希 MATCH，6 次命中全部记录轨迹。内核/ESP/addon/boot-args 未动。

### 5.19.55.2 硬数据（unslid）
6/6 次轨迹**完全相同**，且 x8=0、x27=合法 this（`0x100c05e80`/`0x100c076a0`）：
```
0x18951de9c (cond_w8, w8=0)
  -> 0x18951dea0 -> 0x18951dea4 -> 0x18951dea8
  -> 0x18da81418 -> 0x18da8141c -> 0x18da81420
  -> 0x1cb780cc0 -> 0x1cb780cc4
```
即 `tbnz` **没有跳**，顺序执行 `add x25,x19,#0x2,lsl #0xc` → `bl 0x18da81418`（IOKit stub）→ 继续向渲染路径深处。**从未出现 `0x189521628`。**

### 5.19.55.3 翻案与定案
- **撤回附5.19.54.3 的「br_628 另有入路」提法**：`br_628` 的 100 次命中不是 `render_for_time` 的真入路。它的 x27=1/x9=0x1f7934000 现场来自**其他 CPU**：QEMU 多核 guest 里 8 个 CPU 并发，gdbstub 只暴露单线程视图 `T05thread:p01.01`，别的 CPU 撞上同一地址断点被记到同一 site。多点断点在 TCG 多核下会把不同核的停点混在一起——这不是同一次调用链。
- **定案**：`w9=0` 且 `w8=0` 时，`render_for_time` 条件分支不跳，走正常渲染路径。附5.19.52 提的「两条条件之一导致早退」彻底作废；附5.19.51 的「4 次调用全部早退返回 0」同样作废（伪计数 + 撞点双重污染）。
- 因此**不能再声称 `render_for_time` 早退是零帧卡点**。相反，帧事务正沿正常路径向下推进，缺口在**更下游**——需要重新定位（IED/IOMFB swap 的真实提交、或 QemuMetal commit 为何没触发）。
- 交叉验证：串口 `NLDM:val sel=3 `=0、`sel=84`=1（初始化空 swap）、`Kernel data abort`=0；`panic` 字样 2 处均为启动期 `gPanicBase 未初始化` 日志噪音与 `EXECOK DumpPanic err=0`，非内核崩溃。

### 5.19.55.4 方法论硬教训
TCG 多核 + gdbstub 单线程视图下，**不能用多点断点的命中序列推断同一次调用链**；必须用单点 + 单步 PC 轨迹，或核对寄存器上下文是否属于同一 this。此前附5.19.49–54 的「交错序列」看着漂亮，实际混了多个核的停点。

### 5.19.55.5 下一步
缺口回到 `render_for_time` 正常路径的下游。用同一 trace 手段，把单步窗口从 8 步延长到覆盖 `render_for_time` 全程（约 4100 条反汇编），或用稀疏断点沿正常路径找真正的停点/返回值；不再打 br_628 这类尾部块地址。3 小时长跑应聚焦下游 IOMFB swap 提交链与 QemuMetal commit。


- **#86 TCG 多核 + gdbstub 单线程视图下，多点断点的命中序列不能推断同一次调用链**：QEMU 8 核并发，别的 CPU 撞上同一地址断点会被记到同一 site，stop 包统一报 `T05thread:p01.01`。判定调用链必须用单点 + 单步 PC 轨迹，或核对寄存器上下文（this/x27）是否同一对象。
- **#87 「交错命中序列」也可能是假象**：附5.19.54 看到 5 元交错模式就判定修复成功且同链，实际混了多核停点。交错只能证明断点被越过，不能证明属于同一次调用。
- **#88 单步 PC 轨迹是裁决调用走向的最终手段**：`cond_w8` 命中后连读 8 步 PC，6/6 显示顺序执行 dea0 而非跳 br_628。遇到「静态条件 vs 运行时命中」冲突，一律用单点单步轨迹，不用寄存器值或命中计数猜。


## 附5.19.56 根本性静态翻案：0x189521628 是共享尾声，不是早退出口（2026-11-27 04:30–04:45）

### 5.19.56.1 触发
用户要求再跑 3 小时。跑前检查 QEMU 命令行发现 `--profile` 各轮 QEMU 均为 **`-smp 1`（单核）**。故附5.19.55.3 用「多核撞点」解释 `br_628` 现场是**错的，立即撤回**——单核不存在跨核撞点。

### 5.19.56.2 真正的静态事实（反汇编铁证）
把 `/tmp/render_for_time_full.txt` 的 `0x189521608..0x189521694` 整段读出来后确认：

```
0x189521610: bl 0x18da81418
0x189521614: sub x8, x0, x21
0x189521618: adrp x9, 0x1ed7ac000
0x18952161c: ldr x10, [x9,#0x960]
0x189521620: add x8, x8, x10
0x189521624: str x8, [x9,#0x960]      <- 统计累积
0x189521628: adrp x8, 0x1ed7ab000     <- 两条条件分支跳到这里
0x18952162c: ldr x0, [x8,#0xc28]
0x189521630: bl 0x18da81b44
0x189521634: cbz x0, 0x189521648
...
0x189521648: mov x0, x20
0x18952164c: bl 0x18970392c
0x189521650..0x189521690: 恢复 callee-saved 寄存器/ldp fp,lr
0x189521694: ret                       <- 全函数唯一 ret
```

- `0x18951de98 cbnz w9, 0x189521628` 与 `0x18951de9c tbnz w8,#0, 0x189521628` 只是**跳过中段大块工作直接到尾声**，不是异常出口。
- `0x189521628` 同时是**正常顺序流的落点**：从 `0x18951df1c b 0x189521610` 到 `0x189521624` 顺序执行后自然到达。
- `0x189521694` 是 `render_for_time` **唯一的 `ret`**。所有路径（早退、正常、其它分支）最终都汇合到它。因此「exit_early 命中且 x0=0」**根本不能证明早退**，只能证明函数返回了 0。

### 5.19.56.3 撤回与定案
- 撤回附5.19.51–55 中所有基于「br_628=早退块 / exit_early=早退出口」的推断：包括「render_for_time 100/100 早退返回 0」「卡在早退谓词」「早退导致零帧」以及附5.19.55 的「正常路径」与「多核撞点」两种解释——两者都错在把共享尾块误标为早退。
- 撤回附5.19.55.3 的「多核撞点」说法：QEMU `-smp 1`，不成立。`br_628` 命中时 LR=`0x189521614`/x27=1 是**顺序流到达尾声时寄存器已被中段代码改写**的正常现场，不是错位。
- 定案：`render_for_time` 每次调用都走到共享尾声并从唯一 `ret` 返回；`w9/w8` 条件只决定**是否跳过中段提交工作**。真正要回答的是：**w9/w8 到底有没有成立导致跳过中段**——单步 trace 显示 `cond_w8` 后顺序走到 `0x18951dea0`（未跳），故 w8=0 分支未跳过；w9 条件（+0x1e0）此前读到 0，也未跳。**因此中段提交工作应该被执行了**，缺口在中段内部，不在条件判退。

### 5.19.56.4 当前可站住的结论
- QemuMetal `commits=0`、`sel=3=0`、`sel=84=1`（初始化空 swap）、host 无 PRESENT/SUBMIT —— 全部仍成立（串口/host 证据，不受断争议影响）。
- 客户端 `commit_transaction` 是否存在**仍未定案**（旧计数已撤回，尚未用修复后探针重测）。
- 零帧缺口重新定位为：`render_for_time` 中段（`0x18951dea0..0x189521610`，约 0x3770 字节）内的某个下游调用/判退，使帧未到 IOMFB `sel=3`。

### 5.19.56.5 下一步（3 小时长跑方向）
用修复后的探针 + 单步轨迹，沿 `0x18951dea0 → 0x189521610` 中段稀疏布点，找真正的停点；同时用 ca_gate 全档确认客户端提交。不再把 `0x189521628`/`0x189521694` 当判据。


- **#89 先确认函数有几个 ret 再谈「早退出口」**：`render_for_time` 只有 `0x189521694` 一个 ret，所有路径汇合于此。把唯一 ret 当「早退判据」是根本错误——附5.19.51–55 全链条因此作废。分析出口前必须先 `grep ret` 数出口、看代码是否为共享尾声。
- **#90 共享尾声不能当分支判据**：`cbnz/tbnz → 0x189521628` 只是跳到函数尾声，正常顺序流也到同一地址。要判断分支是否跳过工作，必须在分支后做单步 PC 轨迹（已证 `cond_w8` 顺序走到 dea0，未跳）。
- **#91 撤回要追到底**：附5.19.55 刚用「多核撞点」解释，下一轮发现 QEMU 是 `-smp 1` 就立即撤回。每次解释前先核对环境事实（smp、命令行），别用听起来合理但没验证的机制。


## 附5.19.57 三小时 ca_gate 全档长跑定案：卡在 can_update 之后、update_framebuffer 之前（2026-11-27 04:29–07:29）

### 5.19.57.1 配置与可信度
产物 `$BUILD_ROOT/qemu/run/probe-ca-gate-20261127-042917/`，10800s（3 小时），`-smp 1`，slide `0x1cf2c000`，17 个函数体哈希全 MATCH，19/19 Z0 断点装上。修复后的 `z0→s→Z0→c`；`--cap-scale 30`（每点上限 ×30，90–240），`max_total=3000`。step_overs=1064 = hit_count 1054 + ret 10，**修复后计数可信**（交错、x0 逐次变化，非分段伪影）。内核/ESP/addon/boot-args 未动，未碰 26/27。

### 5.19.57.2 真实命中分布（3 小时累计）
| site | hits | 说明 |
|---|---:|---|
| `client_commit` | 4 | 3 个不同 Transaction 对象（0x10104dc00/0x101060600/0x101816800） |
| `client_handlers` | 21 | 提交处理器真实执行 |
| `client_layer_commit` | 11 | layer 提交 |
| `server_start`/`server_thread` | 2/2 | render server 起来 |
| `iomfb_thread` | 6 | IOMFBServer 线程 |
| `server_render` | 240（打满 cap） | render_for_time 反复进入 |
| `iomfb_can_update` / `_impl` / `is_ready` | 各 240（打满 cap） | **反复查询可更新性** |
| `iomfb_update_fb_locked` | 18 | update 内锁路径有进 |
| `iomfb_swap_set_layer` / `fb_swap` | 15/15 | 带 layer index 0/1/2 的真实 swap |
| `iomfb_update_fb` | **0** | `IOMFBDisplay::update_framebuffer` 从未进入 |
| `iomfb_finish_update` | **0** | `finish_update` 从未进入 |
| `wrapper_entry`/`kern_entry`/`kern_sel3_call1/2` | **0** | IOMFB `sel=3` 链全无 |

返回值：`client_commit`→1、`client_layer_commit`→0/1、`server_render`→0、`iomfb_can_update`→0、`iomfb_can_update_impl`→1、`iomfb_is_ready`→1。

### 5.19.57.3 定案
1. **客户端帧事务确实存在**（撤回附5.19.53 的「全部无证据」）：3 小时内 4 次 commit、21 次 handlers、11 次 layer_commit，Transaction 对象真实变化。
2. **IOMFB 能力查询通过**：`is_ready=1`、`can_update_impl=1`——硬件侧不拒绝。
3. **卡点精确定位**：`iomfb_can_update`/`is_ready` 各 240 次打满，但 `iomfb_update_fb=0`、`finish_update=0`、`sel=3=0`。即**CA 反复查询"能否更新"并得到肯定答复，却始终没有进入实际的 framebuffer 更新/提交**。缺口在 `can_update`/`is_ready` 判退查询之后、`update_framebuffer`/`finish_update` 之前的分派逻辑。
4. **长时行为**：3 小时内 backboardd/SpringBoard 反复 respawn（procs 在 0–187 振荡），`metal_stage=4` 稳定；后期稳定在 `procs=184 bb=True sb=True` 仍零新帧。`metal_opens=2 metal_refusals=1`——Metal 设备有 1 次被拒但 device 整体可用。host 全程仅 1 次 `QM_OPEN`，无 PRESENT/SUBMIT；QemuMetal `commits=0`。
5. 串口 `sel=3=0`、`sel=84=1`（初始化空 swap）、`Kernel data abort=0`。

### 5.19.57.4 可站住的最终结论
零帧缺口不再是"CA 没帧"或"判退拒绝"，而是：**CA 服务端收到帧事务、IOMFB 报告可更新（can_update_impl=1/is_ready=1），但更新路径的分派没有从 can_update 走到 update_framebuffer(0 次)/finish_update(0 次)，也没有下发 IOMFB sel=3(0 次)**。下一步应聚焦 `render_for_time` 中段 `0x18951dea0..0x189521610` 里 can_update 之后是否有一条条件使更新调用被跳过——用单点单步轨迹沿正常路径走完中段，不用多点命中序列（避免 #86–#88 的坑）。


- **#92 3 小时长跑确认的是稳态行为，不是启动瞬间**：前期（t=400–550）帧事务集中发生，后期 2.5 小时零新帧但进程持续 respawn。判据要区分「启动窗口」与「稳态」，别用前期命中数代表全程。
- **#93 can_update=1 但 update=0 是明确缺口**：`iomfb_can_update_impl=1`/`is_ready=1` 却 `iomfb_update_fb=0`/`finish_update=0`/`sel=3=0`，说明能力查询通过但更新调用未被分派。这是比「判退拒绝」更精确的卡点，下一步只查这条分派链。


- **#94 can_update 返回值不能用单个样本定案**：3h 返回断点只抓到 1 个样本 w0=0（启动期），据此定的"卡在 can_update"是误判。单点单步 40 条证明常态 w0=1 走 update 路径。返回断点的 hit cap 会让它只覆盖启动期，别拿单样本当常态。
- **#95 静态"应返回 X" vs 运行时"抓到 Y"冲突时，用单点单步读真实 w0 + 首步 PC**：本轮就是靠 `cbz w0` 断点读 w0=1、首步 `0x18951e350` 裁决，不是靠 wrapper 的静态分支推断。
- **#96 函数间不要按名字线性串联调用链**：`render_for_time` 全文只有 `0x18951e348 blr x8` 一处虚调用，没有直接 `bl update_framebuffer`。`iomfb_update_fb=0` 不代表"没走到 update 路径"，而可能经 IOMFBServer 线程/其它对象间接完成。下结论前先 grep 全文确认调用点是否存在。


- **#97 update_framebuffer 全库唯一直接调用者是 clone_update+4656**：`0x1896db394 bl 0x1896e5b3c` 在 `IOMFBDisplay::clone_update` 内；`finish_update` 无直接调用点。逆向找出口比沿中段追虚调用高效（#96 延伸）。
- **#98 区分"没被调"与"中途早退"要同时打入口+出口+对照点**：clone_probe 4 点证明 clone_entry=0/ufb_call=0 而 render_entry=60，是"出口函数从未被调用"，不是"被调用后判退"。
- **#99 唯一 ret 不是早退出口（再证 #89/#90）**：clone_update 唯一 ret 在尾声 0x1896da548，0x1896da508 也是尾声一部分；别把尾声当早退判据。
- **#100 render_for_time 的 can_update 与 clone_update 内的 can_update_ 是两次独立调用**：前者=1 不能推断后者；能力查询通过 ≠ 提交出口被调用。


- **#101 Update 构造后 cbz x8 不是零帧判退**：x8=0x16f87b290 恒定非空，60/60 走 FALLTHROUGH-submit，0 条 skip。别把"Update 被跳过"当卡点（附5.19.60 实测否证）。
- **#102 render_for_time 同步栈全正常但提交全 0 → 缺口在线程边界**：can_update=1、Update 构造成功、cbz 不跳，但 clone_update/update_framebuffer/sel=3/commit 全 0；提交动作在 IOMFBServer 线程/另一上下文，不在 render_for_time 调用栈。别再沿 render_for_time 同步栈挖。
- **#103 DSC C++ vtable 重定位使离线 find_ptr_xref/ipsw xref 均失效**：clone_update 调用者无法静态定案（前者 0 命中、后者 OOM），改走运行时线程侧观测。


- **#104 IOMFBServer 线程活着≠出帧**：thread_body=6、set_next_update=60，但 begin_skylight_update=0。vsync 调度在跑不代表帧被提交，别把 set_next_update 高频当出帧证据。
- **#105 线程边界缺口已锁定 begin_skylight_update**：render_for_time 健康 + 线程活着 + begin=0，是"Update 没被投递进 IOMFB 提交管线"，下游 clone_update/update_framebuffer/sel=3 全 0 是必然结果，不要再回头查下游。
- **#106 协作约定（16:22）**：用户停机时会主动说；此前持续推进、不逐步问；只在重大进展/成果/问题时汇报。


- **#107 别再说 render_for_time 只有一处 blr**：vcall_map 实测 ~90 处（0x18951de18..0x1895260a8）。附5.19.56.4/58.5 的「一处虚调用」是 grep 局部片段造成的错误，已撤回。分析间接调用要先出全量 vcall_map。
- **#108 blr 站点哈希可能全相同**：`blr x8` 编码固定（`00013fd6`），hash 只校验 DSC 读取一致性，站点身份靠地址，别用 hash 去区分。
- **#109 全局 __DATA_DIRTY flag 不能在文件里读到就断定值**：`0x1f491b37f` 这类地址 DSC mapping 无文件 backing，初始零填充，但运行时可被写；需运行时读，不能离线推断。


- **#110 零帧根因已闭合到投递谓词**：`[display vt+0x138]`(0x18952288c) 因 `[display+0x24b] bit4==0` 恒返回 0；render_for_time 在 0x18951ef70→0x18951ef38 空转，Update 投递点 vt+0x1a8 从不执行。别再查 IOMFB/线程/vsync 下游。
- **#111 高频命中可能是空转不是进展**：submit_loop/x23_v138/set_next_upd 都打满 cap，但后续站点全 0。命中数高只能证明"循环在跑"，必须用**下游站点是否为 0** 判断有没有真的前进（#104 的具体化）。
- **#112 同一 x0/x1 反复出现 = 同一帧反复重试**：x23_v138 40 次全是同一 display/同一 Update，不要当成 40 个不同帧。判据要看对象指针去重。
- **#113 函数 xref 要看整个 vtable 调用图**：begin_skylight_update 静态 BL xref=0 不代表没人调；真正的调用在 vt+0x1a8 尾跳。静态找不到调用者时先用运行时 x8 拿目标地址再反汇编（本轮 0x18952288c 就是这么定位的）。

- **#114 静态读条件必须运行时确认（再犯一次）**：附5.19.63 只看 `ldrb [x0,#0x24b]; tbnz #4` 就定 bit4 未置位；A/B 读回 `0xff`，bit4 一直是 1。#88/#95 的教训再次生效——任何"某条件导致返回 X"都要读运行时寄存器/内存。
- **#115 A/B 写之前先读原值**：`--fix-flag` 先 `m` 包读再 `M` 包写，正因为这样才发现 no-op 并翻案。以后所有"置位验证"必须先读后写并打印原值。
- **#116 撤回要连根**：附5.19.63.5 的具体条件错了，但"缺口在 vt+0x138 谓词"仍成立。撤回时区分**定位**和**条件**，不要把整章全丢。

- **#117 谓词返回值必须读到 ret 处的 x0，不能从输入字段推**：predtrace 8 条全轨迹显示 `[display+0x24b]=ff`、latch=00、update=0 → 返回 x0=1。附5.19.63 的"返回 0"整条因果撤回。
- **#118 TCG gdbstub 单步可能是 TB 级不是指令级**：从 `0x18951ef74` 单步一条直接到 `0x18951f2d8`（跨 0x560 字节）。用单步 PC 序列判断"中间指令没执行"之前，先确认步长语义；密集布点比单步序列可靠。
- **#119 blr 上做 step-over 会跨 TB 时，下游 Z0 命中可能漏报**：handoff 的"下游全 0"可能是这个伪影。裁决办法：把断点移到 blr 的下一条指令（读返回值），不在 blr 本身做 step-over。

- **#120 先看指令助记符再讲跳转语义（本轮最大坑）**：`0x18951ef74` 是 `tbnz w0,#0,0x18951f2d8`，不是 `cbz w0,0x18951ef38`。把 tbnz 读成 cbz 导致连续两轮翻案（"谓词返回0"→"返回1所以不是根因"）。任何跳转结论必须打印原始 4 字节 + capstone 反汇编，不能凭印象。
- **#121 返回值的"真/假"含义要按跳转指令定义**：谓词返回 1 在 `tbnz` 下是"跳过投递"，不是"允许提交"。函数命名/直觉不能替代对调用点条件的逐位分析。
- **#122 撤回 #118/#119**：TCG 单步从 0x18951ef74 到 0x18951f2d8 是 tbnz 真跳转，不是 TB 级伪影；handoff 的下游 0 命中可信。
- **#123 因果链闭合标准**：根因必须同时解释"上游正常 + 卡点命中 + 下游全 0 + host 无提交"。tbnz 这条满足；之前 bit4/latch 返回0 的解释不满足。

- **#124 A/B 闭环是根因判据**：latch 0→1 后谓词 x0 1→0、tbnz 目标命中→0、投递点 0→非0、sel=3 0→3。只有这种"改一个量、整条链反向翻转"才算根因闭环；单看命中数不算。
- **#125 第一道墙通了不等于出帧**：latch 修复后 Metal 链活了（texture/commandBuffer/enqueue），但 host 仍无 QM_PRESENT，sel=3 返回 kIOReturnError。不要把"有渲染活动"当"出帧"，判据仍是 host PRESENT/SUBMIT + QemuMetal commit。
- **#126 运行时 GDB 写只作 A/B，不是修复交付**：latch 置位验证因果，治本要在正常初始化路径设置该字段，且必须确认是同一个 display 对象（本轮观察到 12 个不同 display 地址）。

- **#127 第二道墙有明确内核错因**：`IOMFB: default_fb_surface: No Default FB Surface found`，sel=3 返回 0xe00002bc。别再猜 IOMFB 内部，直接查 default surface 注册路径。
- **#128 串口紧邻行是强证据**：`NLDM:sel` → `IOMFB:` error → `NLDM:val st=` 三行连续，把 selector、内核错误、返回值绑定在一起；比单独 grep 计数可靠。
- **#129 不要因为 host 有 Metal 活动就宣布出帧**：latch 实验出现 texture/commandBuffer/enqueue，但 sel=3 仍失败且 host 无 QM_PRESENT。判据保持 host PRESENT/SUBMIT + QemuMetal commit。

- **#130 撤回一个结论前记住它依赖的前提**：附3.2 撤回 default-surface 的理由是"sel=3 没人调用"。本轮 latch 实验让 sel=3 被调用 7–10 次，前提消失，方向必须重开。别把历史撤回当永久禁忌。
- **#131 版本 ABI 不能混用但语义可借鉴**：27 的 slot 316 死钩子 ≠ 17.7 的 slot 174。别人"BGRA IOSurface → default-surface field"的语义可参考，具体 slot/偏移必须按 17.7 内核实测。


- **#132 vtable 字节偏移 ≠ C++ override 名**：`[vt+0x570]` 的 `0x570/8=174` 含头两个隐藏槽；`llvm-nm` 才是映射依据——该槽实际是 `IOMobileFramebufferLegacy::opaque172`，`getWorkLoop` 在 `[vt+0x560]`、`opaque174` 在 `[vt+0x580]`。下结论前先 `llvm-nm -n` 查地址，别按偏移/8 猜方法名。
- **#133 "No Default FB Surface" 不等于"没有 IOSurface"**：17.7 原 `opaque172` 不写 w0，sel=3 handler 拿残留 display 指针当 IOReturn，必然失败；补 `mov x0,#0` 即可让该调用成功。不要照搬 27 的 slot 316 去建 surface，先查返回值由谁产生。
- **#134 改驱动源码必过构建守卫**：owned Legacy archive 的 build-report 记有每个 source 的 sha256；只重建内核会报 "Rebuild and qualify the exact owned Legacy archive"，必须先跑 `build-native-legacy-display.py`。新增 override 还要同步更新脚本里的 owned-method 白名单与 exact-set 断言（两处，tuple/list 各一）。
- **#135 内核修复验证三件套**：`_kernel_markers.sh` 查标记 → 反汇编新内核 vtable 槽确认字节（`000080d2c0035fd6`=`mov x0,#0; ret`）→ `_verify_esp.sh` 确认 ESP 内核哈希一致。三者都过才值得开机。


- **#136 内核修复生效不等于业务失败消失**：opaque172 override 已证实进入内核 vtable（字节 `mov x0,#0; ret`），但 sel=3 仍 6/6 返回 0xe00002bc。必须追运行时对象身份，别把"补丁进内核"当"问题已修"。
- **#137 capstone.disasm 遇数据岛会静默截断**：`find_kernel_str_xref.py` 原实现只扫了 295844/5111808 条指令，"0 命中"是伪阴性。内核全量 xref 必须按原始 32-bit 指令字扫描（ADRP 页 + 近窗 ADD imm），扫描数必须打印出来核对。
- **#138 内核与用户态的 slide 不同**：dyld slide `0x6718000` 只适用于用户态 DSC 地址；本 QEMU 内核串口地址与 `llvm-nm` 的链接 VA 一致，内核断点不能加用户态 slide。新 profile 用 7 元组标记 kernel 站点。


- **#139 对象 vptr ≠ `__ZTV` 符号地址**：vptr 指向第一个虚函数（ZTV+0x10）。调用点 `[vptr+0x570]` 实际是 `[ZTV+0x580]`。本轮把 OKCAP(172) 装到 ZTV+0x570 白跑一轮；下结论必须在运行时读 `blr` 前的 x8，再反查 nm，别只 dump ZTV 基址。
- **#140 gdbstub `m` 包地址要按 little-endian 解析**：`read_mem_hex()` 返回原始字节的小端 hex（如 `00c0e083f8ffffff` = `0xfffffff883e0c000`），直接 `int(hex,16)` 会得到错误地址。内存链追踪一律 `int.from_bytes(bytes.fromhex(h),'little')`。
- **#141 内核修复的判定要看运行时目标寄存器**：补丁进内核 vtable ≠ 调用会走到它。`k_sel3_call` 的 x8 是唯一能证明"这次调用分派到哪个函数"的字段；w0 在 TCG step-over 后可能不可靠。


- **#142 别把 IOReturn 语义套到"是否存在"的 getter**：sel=3 的 `cset eq; tbnz` 表示 w0==0 → 报错，非零才是"有 surface"。先按调用点的条件逐位推导再写 override；`OKCAP(n)` 的 `mov x0,#0` 不是万能成功。
- **#143 内核文本 A/B 可以做但要标明边界**：`--fix-surf` 用 gdbstub M 包把 ours opaque174 改成 `mov x0,#1`，只用于判断下一道墙；交付修复仍须回到驱动源码/内核重建，不能把运行时补丁当成品。


- **#144 一道门通过不等于整链通过**：sel=3 错误归零后，IOMFB 三个提交站点仍为 0。每次拆墙后必须重跑全链判据，不可沿用上一轮的"下游必然跟着通"推断。
- **#145 撤回"default surface 是零帧根因"的强表述**：它只能解释 sel=3 被拒；在 sel=3 人为通过后仍零帧，说明另有缺口。保留"sel=3 门存在"这一事实，撤回"它是最后一道墙"。


- **#146 停机交接必须写明"源码状态 ≠ 最后验证状态"**：本轮最后验证靠两处运行时 A/B（latch + `--fix-surf`），而源码仍停在 `OKCAP(174)→mov x0,#0`。交接文档若不写清，下次会误把已否定的补丁当成品。

### #147 --fix-flag 方向搞反（2026-11-27）
谓词 `0x18952288c` 是 `ldrb [display+0x24b]; tbnz #4; mov w0,#0; ret`：**bit4=0 才直接返回 0**（调用点 tbnz 不跳，继续投递）。历史 `--fix-flag` 置位 bit4，反而进入会返回 1 的复杂分支。做 A/B 前先把谓词完整反汇编到 ret，不要只看入口第一条。

### #148 静态字段必须有写入者证据（2026-11-27）
谓词 `0x1895228c4` 自己 `strb` 写 latch `+0x6bee`，值为 `old_latch | ((Update.flags & 0xa)!=0)`。之前把 latch 当外部状态去猜写入者，是漏看了函数后半段。规则：看到字段为 0，先全量反汇编该函数到 ret，找 str/strb 到自己，再判断根因在别处。

### #149 禁止用中途快照下否证结论（2026-11-27）
`probe-cleargate-run.log` 在 t=350 仍 hits=0，我据此写下"清 bit4 使 CA 不进渲染"；同一运行到 t=790 命中 56 次，与 latch 路径等价。该系统进入稳定渲染的时间在 t≈570–700 之间波动。规则：A/B 运行必须等 `--wait` 到期或至少 t>wait*0.8 后，以完整命中分布和串口为准；中途日志只能写"进行中"，不能作否定证据。


### #150 错误路径的运行时站点必须由完整 dispatch 链确定（2026-11-27）
看到内核函数里有 entitlement 字符串和 0xe00002c1 常量，不等于 sel=3 会走它。0x57792fc 的 helper 与 sel=3 真实外层分派 0x577925c 是两个不同 dispatch entry；sel3ent 实测前者 0 命中。规则：先用运行时 x8/vptr 和调用链把 selector→dispatcher→handler→vtable slot 串起来，再在链上布点；字符串 xref 只能生成候选，不能当路径证据。

### #151 A/B 补丁站点零命中 = 该补丁方向否证，禁止固化（2026-11-27）
`--fix-gfxent` 改 `0x5778b400` 的 tbnz→b，900s 全量运行 `op242_call`/`op242_result` 零命中：opaque242 在 `0x5778b3e4` 因 `[self+0x1618]==0` 已提前 return。预演过的永久固化（sha 2f79a7d9→89255645）随之撤回。规则：运行时 A/B 若目标站点 0 命中，只有两种解释——路径错误或条件在此之前早退，二者都不支持固化；必须先解释"为什么没走到"再决定是否改这个站点。

### #154 "字段非空"≠"字段是正确对象类型"（2026-11-27）
copy1618 A/B 把 [display+0x1608]（合法 VA、在 opaque174 路径当 container）复制到 [display+0x1618]，门1/门2/entitlement 全通过、0xe00002c1 消失，但 thunk→IOSurfaceRoot 访问容器内部字段时 data abort panic（pc 0x4b9eba0 ldrb [x0,#0x3b2]，'handshake structure not initialized'）。规则：一个指针字段"非空且像合法 VA"只能证明有对象，不能证明是下游期望的具体类型；跨 vtable slot/不同 thunk 复用同一对象前，必须确认类型一致或实测下游访问不崩。

### #153 GDB `m` 包返回小端字节流，不能 int(hexstr) 当数值（2026-11-27）
`op242_entry` 读指针字段时 `int('3833f6f5ffffff',16)` 得到 `0x3833f6f5ffffff`（看似踩坏的值），实为 GDB 按地址递增返回的字节 `00 38 33 f6 f5 ff ff ff`。正确解法：`int.from_bytes(bytes.fromhex(raw),'little')` = `0xfffffff5f6333800`（合法内核 VA）。规则：凡用 gdbstub `m` 包读多字节字段，一律按小端还原；看到"高 32 位像地址碎片"的怪值先怀疑字节序，别急着判"字段被踩坏"。

### #157 函数入口断点读的 x0 是入参，不是函数内部稍后才加载的全局/字段（2026-11-28）
`createA_entry` 断点下在 `0x4bb78b8` 第一条指令，读到 `x0=0xfffffff26ed68300`，我一度把它当成"全局槽 `[0x6aeac90]` 的内容 = surface 对象"，进而推出"surface 自己就是 IOSurfaceRoot 实例"的错误结论。实际代码 `0x4bb78d4: adrp x0,0x6aea000; add #0xc90; ldr x8,[x0]` 在入口之后才把 x0 覆盖成全局槽地址——入口 x0 只是 caller 传入的 surface 参数。规则：函数入口断点的寄存器 = 调用参数；要读函数内部加载的全局/字段，必须把断点下在那条 load 之后（如 `createA_call` 在 `blr` 前读 `inst` 才拿到真 factory 实例）。下断点前先看反汇编，确认读的时机。

### #155 E14 / 日志 0 命中 / 断点 0 命中，三种"absence"都不能直接定案（2026-11-28）
上一轮据"工厂 6 站点 0 命中 + 全局槽读 E14 + 串口 IOSurface 0 次"断言"IOSurface.kext 未 start、工厂实例不存在"，全错。逐条：(1) 工厂 0 命中是因为没开 fix 时 `[+0x1618]=0` 在门1 `0x5778b3e4` 早退，根本到不了 thunk；一开 `--fix-copy1618` 工厂立刻被调用并深入 panic，反证工厂可用。(2) gdbstub `m` 包在内态走当前 CPU 页表 VA 语义，`__PRELINK_DATA` 页未映射即 E14（§255.20/21/50 早已实证），是工具限制不是 guest 事实。(3) 日志计数不作存在性判据（#149）。规则：把"没观测到"当结论前，先问"观测路径在那个条件下是否被前面某个门挡住"；E14 先查页表上下文而非对象是否存在。

### #156 panic 点前移也是实质进展，字段复制 A/B 要逐个源试完（2026-11-28）
copy1618（源 +0x1608）崩在 `0x4b9eba0: ldrb [x0,#0x3b2]`，far=container+0x3b2（对象连 flag 字段都读不到→不是 IOSurface）；改源为 +0x1600 后崩在 `0x4b9f784`，反汇编链显示 `ldrb [x0,#0x3b2]` 已通过、`ldr x11,[x0,#0x178]; ldr [x11,#0x18]` 才失败（far=0x18，state 子对象空）。虽都 panic，但后者证明 +0x1600 是"部分初始化 IOSurface"，认知推进一层。规则：同类 A/B 换源时，比较 panic pc/far/寄存器的变化，而非只记"还是崩了"；panick 点前移说明新源更接近正确类型，值得继续沿该源深挖。

### #152 字段恒 0 要先查"有没有写入者"，再查"写入值对不对"（2026-11-27）
`[display+0x1618]` 全代码段扫描显示只有 `str xzr` 清零、无一处非零写入；源码里唯一 `installDefaultSurface()` 调用被未定义宏 `NATIVE_LEGACY_DEFAULT_SURFACE` 包成死分支。之前花多轮猜 entitlement/GPU 权限，都是在"值不对"的假设里打转，而真实问题是"根本没人写"。规则：偏移字段为 0 时，第一步全段扫 str/strb 写入者 + 源码 grep 该函数有无定义/是否被 #if 掉；确认无写入者后再谈取值语义。注意区分相近字段：opaque174 用 `+0x1608`，opaque242 用 `+0x1618`，不可混为同一容器。

### #158 不要把 vtable slot 返回值当成 selector 的全部输出（2026-11-28）
我曾据 `0x5777464` 反汇编断言"sel=3 的 out 来自 opaque174 返回值"，并准备改 slot174 去返回 send right。完整追到外层 dispatcher `0x577925c` 才发现该调用 `x1=0`，handler 的 `str w0,[x1]` 被跳过；真正输出来自成功后的 out_helper `0x5779148` → opaque242 → thunk → `0x4bb8434` → `0xbf51c14` 生成 mach send right。规则：一个 vtable slot 的返回值也可能只是布尔/状态码；必须把外层 selector 分派、输出 helper、最终 `str` 到 args 的路径全部反汇编，才能确定用户态拿到的字段来自哪里。

### #159 IOKit matching 先分清"服务本体 / provider 子对象 / 名字"（2026-11-28）
`IOService::serviceMatching("IOSurfaceRoot")` 与 `CreateKernelClassMatchingDictionary("IOSurfaceRoot")` 在本内核都生成 **IOProviderClass** 条件，拿到的是 provider 为 IOSurfaceRoot 的子对象：`rootfields vt=0x5d3b2b8 e0=0 f0=8 tab=0 cnt=0 flg=0`，把它当 root 传给 `0x4bafd90` 会在 `IOSurface::init` 里因 provider=8 触发 far=0x58 data abort。`nameMatching("IOSurfaceRoot")` 返回空，只能否证"这个名字当前可匹配"，不能否证 IOSurfaceRoot 本体存在。规则：要拿类本体，按 **服务自身属性** 匹配 `IOClass == IOSurfaceRoot`（或等价的本体判据），并在传给工厂前用 `+0xe0/+0xf0/+0x100/+0x108/+0x120` 字段确认像 live root；子对象即使能从 `+0xd8/+0xe8` 找到 provider，也不能直接当 root 工厂参数。

### #160 panic 点前移要改上下文，不要退回对象类型猜测（2026-11-28）
把 matching 子对象的 `+0x18` provider 当 root 后，`f0=8` 的 `IOSurface::init` data abort 消失，改为 `Taking non-sleepable RW lock with preemption enabled @lock_rw.c:1400`。静态反汇编确认是 `lck_rw_lock_shared` 在 `get_preemption_level()==0` 时主动 panic，不是对象字段错误。规则：A/B 后 panic 点从"对象字段解引用"前移到"锁/上下文断言"时，优先还原原调用上下文（如 `disable_preemption`），不要因为新 panic 而撤回已经实证的对象方向。

### #161 外层包住整个函数可能同时违反两种锁约束（2026-11-28）
把整个 IOSurface 工厂包在 `disable_preemption()` 里后，RW 锁断言消失，但工厂内部创建 OSSymbol 时又因 `OSSymbolPoolStorage` mutex 要求 preemption enabled 而 panic（`lock_mtx.c:194`）。规则：遇到"同一调用链先后要求相反上下文"时，不要把外层 disable 当成修复；要么定位具体锁/断言做单点处理，要么证明原调用路径如何分段切换。任何全局包裹都要检查链上所有锁原语。

### #162 boot-arg 有 1023 字节硬上限（2026-11-28）
新增长开关 `sheng-skip-rw-preempt-assert=1` 后，`unixnu.toml` 的 args 从 1009 变成 1040，`DARWINBOOT: boot args rejected at 1023` / `Bad Buffer Size`，内核完全没启动。规则：每次新增 boot arg 先解析 args 字符串长度，必须 ≤1023；接近上限时用短名（如 `sheng-norp=1`），并在内核字符串与 ESP 配置两端同步改名。不要把"串口无任何 NLDM/panic"误判成内核补丁生效。

### #163 裸对象偏移拿 provider 前先用 llvm-nm 校验 vtable/函数符号（2026-11-28）
把 matching 对象的 `+0x18` 当 provider 后，工厂在 `lck_rw_lock_shared` 里对 `0xfffffff00be8d9ec` 做 `stxr` 并 fault；`llvm-nm` 显示该地址其实是 `OSObject::taggedRelease` 函数，而 `+0x18` 对象的 vptr `0xfffffff0071bea80` 落在 OSDictionary vtable 区间。规则：用裸偏移推断 IOKit 关系前，把得到的 vptr/锁指针拿去 `llvm-nm` 查最近符号；若落在函数或无关 vtable，立即停止该方向，改用正式 API。字段"看起来像内核 VA"不等于对象类型正确。

### #164 prelink 不要依赖远端 IPSW；显式用本地 kernelcache（2026-11-28）
内核编译成功后，`direct_build2.py kernel` 在 prelink 阶段尝试联网取 21H461 IPSW，因 `Network is unreachable` 失败；内核源码本身没问题。规则：构建命令固定带 `UNIXNU_KERNELCACHE=$BUILD_ROOT/ipsw/21H461/kernelcache.decompressed`，或只跑 `_prelink_only.py`。看到 `== ipsw: remote ...` 后报错，先看是不是网络，别回头改源码。

### #165 服务匹配结果要用运行时类名验收（2026-11-28）
`propertyMatching(IOClass,"IOSurfaceRoot")` 的 `copyMatchingService` 与 `getProvider()` 返回对象分别落在 IOHIDDevice/OSDictionary 和 IOResources vtable 区间，均不是目标。规则：拿到任何 IOKit 候选对象后，先调 `getMetaClass()->getClassName()` 打印并精确比较类名，再交给下游工厂；不要只看字段形态或 vptr"像不像"。可用 `getMatchingServices` + OSIterator vtable `+0x98` 遍历所有候选。

### #166 C++ vptr 已含 vtable+0x10，且属性匹配要对齐值类型（2026-11-28）
运行时 iterator 的 vptr 是 vtable+0x10（`_ZTV20OSCollectionIterator` 基址 0x71be760，对象 vptr 0x71be770）。用 `vt[slot/8]` 按基址偏移索引会读到 0 并 `blr x0` 取指 panic；正确为 `vt[(slot-0x10)/8]`。另外 `IOClass` 属性是 `OSSymbol`，用 `OSString("IOSurfaceRoot")` 当 propertyMatching value 只匹配到 OSObject。规则：手写 C++ vtable 调用前先确认对象里的 vptr 是否已跳过 header；IOKit 属性匹配前查属性实际 OSObject 类型，key/value 类型都要对齐。

### #167 诊断虚函数不能直接调基类实现（2026-11-28）
直接调用 `__ZNK8OSObject12getMetaClassEv` 得到的所有对象类名都是 `OSObject`；因为它是虚函数，基类实现只返回 OSObject 的静态 metaclass。规则：要读运行时类名，必须通过对象 vptr 的 `getMetaClass` 槽（本机 vptr 已 +0x10，槽为 `vptr[(0x48-0x10)/8]`）拿 metaclass，再调 `OSMetaClass::getClassName()`（非虚可直接调）。任何"所有对象都是同一个基类"的诡异结果，先怀疑诊断绕过了虚分派。

### #168 类名匹配成功不等于它是工厂的合法 receiver（2026-11-28）
`IOSurfaceRoot` 本体通过虚类名诊断确认为真对象，但字段 `e0=0 f0=8`，传给 `0xfffffff004bafd90` 后在 `IOSurface::init` 以 `x0=8` / `far=0x58` data abort。规则：matching 只证明"找到了某个类名的服务"，不证明该对象满足被调函数的 receiver ABI；工厂要的是 UserClient 还是 root 本体，必须看被调函数首层解引用的字段与 panic 现场。本次据此改为匹配 `IOSurfaceRootUserClient`，跑机验收前仍不得宣称工厂成功。

### #169 驱动 start 期不能在 IORegistry 里等懒创建的 UserClient（2026-11-28）
按 `IOClass == IOSurfaceRootUserClient` 匹配，在 `IOMobileFramebufferLegacy::start()` 期返回空（连 `first=`/`match[0]=` 都没有）。规则：UserClient 是进程打开 service 后才懒创建的对象，display 驱动启动早于该过程；不要因为"真实路径最终会用到 UserClient"就在 start 期按类名等待它。要么改到用户态触发后再取，要么使用内核已有的工厂全局/实例；每次换对象仍须用字段与运行时类名验收。

### #170 全局槽可能是 vtable/分发表，不是 receiver 对象（2026-11-28）
`0x6aeac90`/`0x6aeacb8` 的值落在 `_ZTV11IOHIDDevice` 区间，其 `+0x68` 是代码指针；把这类全局当对象会让字段读变成 OSObject retain/release 函数地址，误导后续类型判断。规则：create path 里的 `ldr x8,[global]; ldr x8,[x8,#0x68]; blr` 表示"全局槽存 vtable-like 表，+0x68 是函数"，不是"全局槽存对象，+0x68 是字段"。要拿 receiver 必须另找 live 实例，或按被调函数实际字段契约自己构造。

### #171 IOSurfaceAddress 是 task 虚拟地址，不是 framebuffer 物理地址（2026-11-28）
用物理地址 `0x1bf110000` 创建 surface 时，工厂下游 panic 在 `mach_vm_region → vm_map_region → lck_rw_lock_shared`，`x0/x19` 变成无效的 `0x432a5690`。规则：真正 IOSurface 工厂会把 input `+0x00` 的地址按 receiver task 的 vm_map 校验；必须传 `IOMemoryMap::getVirtualAddress()`，并让 receiver `+0x110` 的 task 与它处于同一地址空间。看见 `vm_map_region` panic 时先查地址空间匹配，不要回头改对象类型。

### #172 同一 panic + 只有一个寄存器变化，不证明该寄存器是根因（2026-11-28，撤回 #171 的因果判断）
把 `IOSurfaceAddress` 从物理改虚拟后，`x9/x11` 确实变成 virt，但 panic 位置、`lr=_vm_map_region`、坏锁指针形态全部不变。规则：A/B 中"预期的输入寄存器变了"只证明改动生效，不证明它命中根因；若失败点、caller、异常地址形态都不变，应撤回该因果判断，转查同一调用链上还没变的字段（本次是 receiver `+0x110` 的 task/map 语义）。

### #173 合成 receiver 连续同点失败时，停止猜字段，换真实调用时机（2026-11-28）
receiver `+0x110` 从 task 改 kernel_map 后，panic 位置、caller、坏指针形态仍不变，说明启动期手工构造对象缺少真实上下文，不是某一个字段能补的。规则：同一失败点连续跨两个以上字段 A/B 不变时，不要继续排列组合字段；应回到真实调用链（如 sel=3 触发时）取现成对象/上下文，或先把候选对象的存在性诊断清楚。

### #174 等待"用户态稍后会触发"前先确认它在实验窗口内真的会触发（2026-11-28）
在 OKSURF(174) 里挂诊断，600s 完整跑机零行日志，`kern_sel3_calls=0`，说明当前替身环境根本没走到 sel=3。规则：把解法寄托于"后续用户态会调用 X"之前，必须先把 X 的触发诊断跑通；否则只是在等待一个不会发生的事件。此时应改从内核侧主动创建所需对象，而不是延长等待。

### #175 工厂注册表属于 receiver，不一定属于 service root（2026-11-28）
`0x4bafd90` 成功返回 `id=1` 后，从 `IOSurfaceRoot+0x100/+0x108` 读到 `count=0`，surface 取不到；从实际 receiver `IOSurfaceRootUserClient+0x100/+0x108` 读到 `count=512`，client/surface 均有效。规则：先确认被调函数把结果写到哪个对象的表，再按同一对象回读；不要因为输入字段 `e0` 指向 root，就把输出注册表也假设在 root 上。



### #176 selector 返回值等于对象指针低 32 位时，先查字段所有权而不是当错误码（2026-11-28）
`sel=15 st=0xb6033428` 与 surface `fffffff4b6033428` 低 32 位一致；历史同入参返回 0。规则：看到这种非 IOReturn 形状的 `st`，先反汇编该 selector 的 handler → thunk → vtable 调用，确认它读的是 display 哪个字段、对字段对象调用了哪个虚槽；再比较本轮前后该字段是否被覆盖。不要把它归类为“奇怪的 entitlement 错误”或忽略。

### #177 family 已建立的字段不能整体覆盖；只写缺口字段（2026-11-28）
17.7 family 在 display 上已有 `+0x1600`(surface)、`+0x1608`(container)，缺的是 `+0x1618`。上一版把真实 surface 同时写三个字段，导致 sel15 的 opaque180 读 `+0x1608` 时把 surface 当容器调用虚方法。规则：新增对象前先逐字段确认“谁创建、谁消费、是否已有值”，只写真正空缺的字段；其余字段保留并打日志验证。宁可多做一次 preserve 日志，也不要用同一对象填满多个语义不同的槽。


### #178 运行时 A/B 变量要只加一个，并把“成功”和“出帧”分开记账（2026-11-28）
`sel=3 st=0x0` 出现 3 次、out 为端口名，只证明 default surface 已交给 backboardd；同轮 `client_commit/iomfb_update_fb/swap/host QM_PRESENT` 仍全 0。规则：selector 成功、surface 端口拿到、真实 present/commit 是三个独立判据，不能互相替代；每个 A/B 只改一个变量（本轮只加 latch），并记录 host 与 guest 两侧计数。

### #179 探针 summary 计数器和实际站点名可能脱节（2026-11-28）
`sel3kern` 的 `summary.kern_sel3_calls` 只累加 `kern_sel3_call1/kern_sel3_call2`，当前站点实际叫 `k_sel3_call`，于是 `hit_sites` 已有 `k_sel3_call`、串口有 3 条 `sel=3 st=0x0`，summary 却报 0。规则：任何计数为 0 的结论，必须回查 `hits`/`hit_sites` 或串口原文；发现脱节先修统计器，不能据 summary 下“从未调用”的结论。


### #180 latch 在 CA 用户态 Display 对象上，不能从内核 display 驱动写（2026-11-28）
`--fix-latch` 的写入地址是 `regs[x0]+0x6bee`，而 pred_entry 的 x0 是用户态 VA（如 `0x133e09000` → 写 `0x133e0fbee`）；同一个内核里的 IOMFB display 是 `0xfffffffac5a84000`（来自 `client+0xd8`）。规则：`[display+0x6bee]` 这里的 display 指 **CA::Display::Display**，不是内核 IOMobileFramebuffer display；不要试图在 `NativeLegacyDisplay::startHardware()` 里写 `this+0x6bee`，那会写到无关内存。治本必须在用户态 CA/DSC 侧让 Update 带 bit1/bit3 或直接改谓词/latch 逻辑。


### #181 A/B 开关只在对应断点站点存在时才生效（2026-11-28）
`--fix-latch` 的实现挂在 `pred_entry` 命中处。`handoff` profile 的 SITES 不含 `pred_entry`，所以两轮 `--fix-latch` 的 handoff 运行 `latch_fixes=[]`、串口零 `LATCH`、零 `sel=3`，实际是无 latch 基线。规则：使用任何 `--fix-*` 前先确认 profile 的 SITES 包含它依赖的站点，并用运行日志中的 `LATCH/FLAG/GATE` 行与 JSON `latch_fixes` 验收；参数传了但站点不存在等于没做 A/B。


### #182 地址命名不能替代反汇编：`0x18953ffb0` 不是短早退（2026-11-28）
反汇编显示 `0x18953ffb0` 之后仍有大量字节读取、多个全局开关分支和 `cbz x28` 等，它只是从主路径 `b.eq 0x18953ffb0` 分出去的**长尾路径入口**，不是立即返回。规则：给断点起名（如 `nu_earlyret`）只能表达“离开主路径”，不能据名字断言“函数在此早退并返回”；下一次若命中该站点，必须继续反汇编并补点，或用 PC 轨迹确认最终出口。

### #183 profile 不含 selector 站点时，kern_sel3_calls=0 不能再记一次“selector 没发生”（2026-11-28）
`h1a8trace` profile 没有布 `k_sel3_call`，所以 JSON `summary.kern_sel3_calls=0` 只能说明“该 profile 没统计”，串口仍有 `NLDM:val sel=3 st=0x0`。规则：看到某个 summary 字段为 0，先确认当前 profile 是否包含它的上游站点；同一现象不要在多个 profile 里重复记为新证据。已经由 #179 修正过的统计器，也要防止在别的 profile 中再次被误读。


### #184 dyld slide 来源错了会产生“33/33 装好但 0 命中”的伪墙（2026-11-28）
`probe-h1a8trace-20261128-070407` 从 `apfs_boot_util` 取到 slide=`0xbe40000`，33/33 断点 Z0 全部 OK，但整轮 `hits=0`；上一轮从 `launchd` 取 slide=`0xd2a0000` 时同样站点命中 15 处。`apfs_boot_util` 不是 dyld shared cache 客户端，它的基址不能当作 DSC slide。规则：slide 只能从已知 DSC 客户端（launchd/backboardd/SpringBoard 等 PREFERRED）取，并对多个客户端投票；如果只从任意进程取到值，即使断点安装成功，零命中也必须标记为**采样源错误**，不能当作控制流没走到。已改 `find_slide()` 为 PREFERRED 投票。


### #185 现场读取分支被 profile 白名单挡住 / 关键寄存器未采集，会产生“工具没输出”的假阴性（2026-11-28）
为了读 `apply_blr4` 的真实虚调用目标，先在字段采集块加了分支，但该块原本只对 `privcheck/sel3ent/gfxent/iosurface` 开放，h1a8trace 被排除，跑完没有任何 `APPLY_TARGET`。把 h1a8trace 加进白名单后，又因为 `parse_g()` 和 hit row 没采集 `x20`，JSON 里出现 `apply_self: None`。规则：新增现场读取时先核对三件事——(1) profile 是否进入该字段采集分支；(2) 依赖的寄存器是否真的被 parse/row 采集；(3) 日志是否有专门输出行。以 JSON 字段名是否出现来验收，不要用“没打印=目标不存在”。


### #186 返回点零命中不等于“函数不返回”；先用历史现场的 x8 解出目标再反汇编（2026-11-28）
`apply_blr4(0x189436344)` 命中但 7 个返回点全零,一度写成“虚调用不返回或从别处离开”。实际上历史 `probe-h1a8trace-20261128-082810` 的 JSON 现场已含 `pc=0x19e7aa344`、`x8=0x19e7aa4a4`,配合 `armed.slide=0x15374000` 即可解出 `vt+0x68` 目标为 unslid `0x1894364a4`;反汇编显示该函数有两条正常尾段（`0x1894365b0 ret`、`0x1894365e4 b 0x18944e654`）。规则：遇到 `blr` 后无返回命中,(1) 先查同一现场是否已记录目标寄存器（x8/x16 等）并换算 unslid;(2) 反汇编目标确认是否存在 ret;(3) 再给目标内部布点,而不是把“我的返回断点没响”升级成“函数不返回”的墙。另:探针每次命中都会 `z0 → s → Z0` 单步越过,命中数=step_overs 属正常,不要误判为断点被吞。


### #187 分支两侧都要布点；只看一侧会把“走了另一侧”误判成墙（2026-11-28）
`0x18944a430` 停在 `0x18944a4a8 → 0x18944a4b8 cbz x1`,现场 `x1=0` 明确是 taken,但该轮只在 non-taken 侧布了 `d4bc/d524/d52c/d540/后续 blr/ret`,全部零命中,差点写成“函数卡死”。下一轮补 taken 目标 `0x18944a5a8` 一侧后立刻看到完整命中序列。规则：遇到条件分支（`cbz/tbz/b.cond`）当墙,先从现场寄存器算出条件真假、确定 taken/fallthrough 哪一侧,再确认两侧都有断点;只布一侧的零命中不构成“停住”证据。


### #188 连续多轮 latch_fixes=0 是启动时序波动,不是路径反证（2026-11-28）
`probe-h1a8trace-20261128-135721`(900s)与 `...-141241`(1200s)都是 151/151 Z0 OK 但整轮 `latch_fixes=0`、零命中;后者 backboardd 到 t≈1130 才 bb=True,而有效轮次 t≈690 就 bb=True。WSL 无残留 QEMU、load≈1.1、内存充足。规则:连续零 latch 时先查 `latch_fixes`、`LATCH` 日志、bb/sb 时序与系统负载;确认 latch 未触发就记为时序波动并重跑,绝不据此推翻已在其它有效轮次实证的链路段。更进一步:用串口判据区分——有效轮 `EXECOK backboardd`×2、backboardd 出现数十次、串口上万行;无效轮 backboardd×0、串口仅几百到一千行停在早期 IOKit 授权阶段。**准入条件**:开跑后先确认串口出现 `EXECOK backboardd` 再判定断点命中;backboardd 没 exec 的轮次,零命中只反映 guest 启动没到位。另:`Only allowed processes can check the trustcache` 在有效轮与无效轮次数相同(均14),不要把它误当本次零 latch 的根因。

### #189 profile 没布提交站点却把 summary=0 写成"未提交",是 #183 的重犯（2026-11-28 复盘）
`h1a8trace` 的 151 个站点里没有 `client_commit / server_render / iomfb_update_fb / clone_entry / iomfb_swap_set_layer / iomfb_fb_swap / render_entry`,但多轮 HANDOVER 都写了"guest commit/update_fb/clone/swap=0"。规则:引用任何 `summary` 计数前,必须先跑一次脚本 import 该 profile 的 SITES 名单并确认字段名在名单里;不在名单里的计数只能标注"本 profile 未统计",不能跨 profile 复用为零证据。已于 15:30 把 10 个提交站点补入 `H1A8_FUNCTIONS/H1A8_SITES`(151→161),py_compile 通过。唯一与 profile 无关的零帧判据是 host `QM_COMMIT/QM_PRESENT`。

### #190 追到一个函数不等于找到出帧函数：先看它有没有调用提交路径（2026-11-28 复盘）
`0x18944a430` 的 taken / non-taken 两侧都收敛到 `0x18944a740 ret`,全文只有状态拷贝与引用计数释放,没有任何 IOMFB swap/commit 调用;我们却把它当"最后一堵墙"追了十几轮。规则:给某个函数下"墙"的定义前,先反汇编它全部出口并确认是否出现 `update_framebuffer / swap_set_layer / IOMFB selector 调用 / host present` 的调用链;若没有,它只是状态对账/调度函数,继续深入不会出帧。同样,`set_next_update` 是 vsync 调度函数,它的高频命中早已被 #104 定为非出帧证据,不能因为链路深就升级成提交链。

### #191 外部成功经验只能迁移机制,不能迁移版本与软件渲染假设（2026-11-28）
iOS 16 的 `CA::OGL::SWContext / sw_new_context` 让 ios-sweet 用 CPU 跑出完整 SpringBoard,但在 17.7 DSC 中这两个符号零命中,`SWContext` 的命中全是 WebKit Service Worker——不能把 iOS 16 的软件合成结论套到 17.7。同代(xnu-10063 / iPadOS 17)UniXNU 的真 GUI 走 Metal→Vulkan。规则:引用外部项目结论时必须同时核对(1)内核/系统版本;(2)渲染后端是否存在于本版本;(3)硬件差异(真机 GPU vs QEMU TCG)。只迁移"自己实现 IOMFB/IOSurface 应答 Apple 调用"这类机制,不迁移具体符号地址与渲染路径。

### #192 判断"站点零"要看 JSON 的 sites 字典,不能看 summary 有没有这个键（2026-11-28）
历史复核时,`summary` 里普遍存在 `client_commit/iomfb_update_fb/clone_entry` 等键且值为 0,但 JSON 的 `sites` 字典往往没有这些站点(#189)。反过来,`probe-sel3probe-*` 的 `sites` 里有 `update_fb/clone_update/begin_sky`,这些 0 才是真零。规则:验收任何零计数前,先打开对应 JSON 的 `sites` 字典确认站点名确实装了,再用 `hits` 按真实站点名统计;两套命名(`update_fb` vs `iomfb_update_fb`)不能混用。

### #193 找不到 BL / 8 字节指针引用不等于函数没被调用（2026-11-28）
`clone_update(0x1896da164)` 在全 DSC 没有直接 BL xref,也没有 8 字节虚表指针,只在 dyldlinkedit 符号表出现;但它在有效轮里仍可能被 ObjC relative method list 的 IMP 调用。规则:xref 工具只覆盖 BL/BLR immediate 与 8 字节指针,不覆盖 Objective-C relative method list、GOT 间接、运行时计算目标;不能用"静态 xref 为 0"下"函数从未调用"的结论,要用运行时按 selector/objc_msgSend 或函数入口断点判定。

### #194 selector/IMP 解析工具失败不等于 selector 不存在（2026-11-28）
`objc_methlist_sym.py` 与新写的 `_imp_selector.py` 在当前 split DSC 上只解析出 3 个 selector;这不是"QuartzCore 只有 3 个方法",而是把相对偏移基准搞错了(`__objc_methlist` 的 name/IMP offset 基准与已有工具假设不一致)。规则:工具输出 `pairs=0/3` 且已知库有上百方法时,先标为**工具解析失败**,不要据此推出"没有 selector / 函数未被 ObjC 调用";应改用运行时入口断点或先修正格式解析。

### #195 启动准入用串口 token,不用进程采样当作判定（2026-11-28）
`bb=True` 的 allproc 采样比串口 `EXECOK backboardd` 晚,且无效轮可能长时间 `bb=False`;连续零 latch 的根因是 guest 启动随机性而非路径。规则:开跑后每 10s 读 `serial.log`,以 `EXECOK backboardd` 作为准入 token;超过 900s 仍无 token就提前结束并记 `startup-not-ready`,不烧满 1200s,也不把该轮零命中写进链路结论。probe 已在 `--admission-timeout/--admission-token` 实现。

### #196 host.log 里 grep 到的 "QM_COMMIT/QM_PRESENT=0" 不是 host 独立判据（2026-11-28）
host 脚本 `qemu-metal-host-linux.py` 的协议常量只有 `QM_OPEN = 1`;不存在 QM_COMMIT/QM_PRESENT op。host.log 中的 `commit 0 / presentDrawable 0` 是脚本把 guest 日志 ring 复制到 stdout 后的文本,前缀 `[guest]`,不是 host 自己的观测。规则:引用 "host present" 作为零帧判据前,先确认该计数由 host 端代码产生、且对应真实协议 op;从 guest 日志复制来的文本只能说明 guest 自己怎么说,不能当作独立证据。唯一与 profile 无关的 guest 提交计数是插件 `QMStats.commits` / `! commit n=` 行。

### #197 Metal 的 -enqueue 也是提交路径,空实现会让 commits=0 变成假象（2026-11-28）
`qemu_metal_m19.m:2698` 的 `-[QemuMetalCommandBuffer enqueue]` 只有 `logSel`,不 publish、不递增 gCommits、不触发 handler;而 guest 日志实测有 `C enqueue #1`。规则:统计 Metal 提交时,除 `-commit / commitAndContinue / commitAndWaitUntilCompleted` 外必须同时覆盖 `-enqueue`;看到 enqueue 命中而 commit=0,先读源码确认 enqueue 是否真的接到提交动作,不能据 commit=0 断言 "CA 没提交"。

### #198 guest commit 命中不等于出帧:host 协议与像素后端必须独立验收（2026-11-28）
guest 插件的 `publish()` 只把计数器写进 shared window 的 QMStats 块;host 脚本只回答 QM_OPEN,不处理绘制/呈现请求。规则:"出帧"必须同时满足 (1) guest 真实 commit/present (QMStats.commits>0 且日志有 `! commit`),(2) host 端**独立**记录到提交/呈现请求并给出应答,(3) 替身显示驱动把真实 surface 搬到 scanout。三者缺一只能记为"链路推进到某一段",绝不能宣称出帧;不要因为 guest 计数器增长就把 host 侧的空白补成想象中的成功。

### #199 启动准入超时不能卡在历史有效轮的准入时刻附近（2026-11-28）
有效轮 `...-164022` 的 `EXECOK backboardd` 在 t=870.1 出现,而我把 `--admission-timeout` 设为 900s;随后 enqueue A/B 的三轮(attempt1 gdb reset、attempt2/3)串口到 t=900 只有 867–919 行、backboardd 0 次,全部 ADMISSION_FAIL。对照有效轮:backboardd 在串口 line 1136(t=870),停滞轮 t=900 才 913 行,按同速率需 ~1120s 才到该行。规则:准入超时的取值必须显著大于已知最慢有效轮的准入时刻(留 ~30–50% 余量),否则会把"尚未到位但正在推进"的有效轮提前掐断,产生假阴性;判定时还要看串口行数/增速,若仍在增长就不要归因为路径不通。本轮已改 1300s 重跑。

### #200 Unix socket 文件出现不等于 accept:探针连接 QMP 必须重试 connect 本身（2026-11-28）
`_probe_ca_gate.py` 原先用 `qmp_path.exists()` + 固定 `sleep(2)` 后直接 `s.connect()`,但在 enqueue A/B 中 attempt1 报 `ConnectionResetError`、attempt4 报 `FileNotFoundError`,两轮直接报废。根因:QEMU bind socket 路径与实际 accept 之间有窗口(TCG 负载下更长),path.exists() 为真时未必有监听者。规则:启动外部服务并连接其 Unix socket 时,重试循环要包住 `connect()` 本身(捕获 FileNotFound/ConnectionRefused/Reset),并在循环内检测子进程是否已退出;不要只看文件存在就认为服务就绪。已改脚本并备份 `.bak-preQmpConnect-20261128`,py_compile 通过。

### #201 日志 ring 与 QMStats 快照冲突时两者都记,不能挑一个当真相（2026-11-28）
enqueue 修复有效轮 `...-175449`:guest 日志 ring 有 `[guest] ! commit n=1 passes=27`(证明 commit() 执行、gCommits=1),但 shared.bin 的 QMStats(0x11000,magic QAST)`commits=0, passes=27`。`passes=27` 两边一致证明读的是同一块;gCommits 在源码里只增、publish() 每 selector 都写 `s->commits=gCommits`,理论上不该回 0。最可能是 commit 与后续覆盖 stats 的 publish 分属不同 guest 实例或snapshot时刻不同。规则:文本 ring 是 append-only 历史,QMStats 是可覆盖快照;两者冲突时如实并列记录,不要用"日志有"就说 commits=1、也不要用"stats=0"就说 commit 没发生;进一步定位前,判据取"日志行存在=commit 方法执行过"这个弱而稳的结论。

### #202 探针 JSON 的 hits 是事件列表、sites[name]["hits"] 才是站点计数（2026-11-28）
`h1a8trace.json` 里 `hits` 是断点命中**事件列表**（每项含 t/stop/site/pc/寄存器）,而每个站点的命中**次数**在 `sites[name]["hits"]`;`summary` 只有 15 个聚合键（client_commit/server_render/iomfb_swap 等）,不含 `iomfb_update_fb_locked/iomfb_swap_set_layer/iomfb_fb_swap` 等 10 个新站点。我用 `hits.get('iomfb_swap')` 读列表（list.get 抛 AttributeError/或误读）会得到 None,差点再次制造 "伪零"（#189 同类）。规则:读站点计数必须走 `sites[k]["hits"]`, summary 只当聚合速览;看到某站点 "0" 前先确认读的是计数字段还是事件列表。

### #203 读内核计数数组前先确认元素宽度:swapstat 是 uint32[16] 不是 uint64[16]（2026-11-28）
`native_legacy_swapstat` 源码（NativeLegacyDisplay.cpp:89）是 `volatile uint32_t[16]`=64 字节,我的 read_swap_diag 按 `16*8` 读成 uint64[16]=128 字节,把相邻两级拼成 `25769803778`（=`stat[1]<<32|stat[0]`）、`513628404419919872` 等天文数字,差点据此误判"验证通过 257 亿次"。规则:从符号名猜数组宽度是危险的,必须回到源码确认元素类型与字节数;读完后用独立标量（accepted_count/frame_count/transfer_bytes）交叉自洽。uint32 解码后 `stat[0]=2=accepted_count`、`stat[8]=2=frame_count`、`transfer_bytes=1920000=800*600*4`,三项吻合。已修为 `16*4` uint32 并同步双端加载路径。

### #204 现场解释要先验算判定条件,别急着归因为"偏移错位/读错"（2026-11-28）
读到 `validation_reason=5`(blank)时我第一反应是"偏移错位读到全 0 造成伪 blank"。但验算 `native_legacy_blank_state()`（NativeLegacyRequest.h:22）发现它要求 `updated!=0 && updated==disabled`,读到全 0 会返回 0、根本走不到 reason=5;且 reason=5 还要求 dims 恰好等于 800×600,错位不可能偶然满足。规则:看到"计数器/状态异常"先读它的判定函数、逐条验算现场值是否可能由假设产生,再决定是"读错"还是"真实状态";无法验算就并列记录两种可能,不要抢着下结论。本次结论改为:CA 真的提交了 blank swap,墙在 CA 的 layer 内容而不是 ABI 偏移。

### #205 guest 日志 "P pass ... layers N" 的 N 是 Metal renderTargetArrayLength,不是 CA layer 数（2026-11-28）
看到 16 个 pass 全是 `tex 776x24 ... layers 0`,一度想推断"CA layer 树为空所以提交 blank"。查源码 qemu_metal_m19_obs5enq.m:2829 发现 `layers` 来自 `safeField(descriptor,"renderTargetArrayLength")`,是 MTLRenderPassDescriptor 的数组长度,正常就是 0,与 CA layer 树无关。规则:插件日志字段名不等于其语义,引用某个计数字段作路径结论前先读它的数据来源（哪个对象的哪个属性/字段）。CA layer 树的探针是 `CTX:`(probeContexts,beat 1/2/6/60),本轮 0 命中属观测缺口,不能用 pass 的 layers 代替。

### #206 "CA 发起 tile dispatch" 不等于 "插件渲染了像素"：void 绘制方法走空壳兜底（2026-11-28 21:xx）
§5.19.89.55.1 写"CA 确实发起了真实 tile 绘制与 blit"——这句话只对了一半,且容易误导。精确事实:guest 日志 `G dispatchThreadsPerTile: ×3` 里的 `G` 标签来自 `forwardInvocation` 的通用兜底(sed 479 `logSel("G",sel)`),因为插件源码里**根本没有** `dispatchThreadsPerTile:` 的显式实现(grep 只有注释)。插件头部注释(:12–18)写明设计原则:"never claims to have drawn";所有返回 void 的 encoder setter/draw 故意留给 `-doesNotRecognizeSelector:`(:2419),只记录 selector 并 `zeroReturn()`,不搬任何像素。只有显式实现的 `drawPrimitives/drawIndexedPrimitives`(:2684/2688/2693/2699)才 `gDraws++`。所以本轮 `draws=0` 与"tile 是空壳"完全自洽。规则:(1)"日志出现某 selector"只证明调用发生,不证明该方法产生了副作用;(2)断言"真实渲染/像素产生"前必须确认该方法在插件里有显式实现且递增了像素计数(gDraws)或真正写了 surface;(3)CA 发起调用 + 插件空壳 = 调用有、内容无,这两件事要分开记。blank swap 与"插件不产像素"是自洽的,不是矛盾。

### #207 日志里的 selector 全名要对上插件里的参数个数,否则"实现了"是假象（2026-11-28）
guest 日志 `G replaceRegion:mipmapLevel:slice:withBytes:bytesPerRow:bytesPerImage:` 是 **7 参数**变体,但插件源码 `qemu_metal_m19_obs5enq.m:2513` 只显式实现了 **5 参数** `replaceRegion:mipmapLevel:withBytes:bytesPerRow:`。两个 selector 名字不同,7 参数那个没有实现、走 `G` 兜底丢弃 bytes。规则:看到日志里某 selector 命中,必须把**完整 selector 字符串(含所有冒号参数)**拿去插件里 grep 精确匹配,不能只看前缀就认为"已实现";参数个数不同是两个不同的 Objective-C selector。CA 传像素的真实入口很可能就是 7 参数变体,资源盘点时差点漏掉。

### #208 "替身 Metal 能出帧"的隐含假设必须显式验证：插件可能根本没有像素写入路径（2026-11-28）
追 blank swap / surface 绑定 8 小时,隐含假设一直是"surface 附上去就有像素可搬"。逐行复核插件后发现:头部注释明说 "never claims to have drawn";所有 void draw/replaceRegion/getBytes/blit 都是空壳(`(void)bytes` 丢弃),`memcpy/memset` 绘制路径零命中;`draws=0` 与之自洽。规则:在"修好上游就能出帧"这类结论前,必须沿链路逐段确认**每段都有产生真实副作用的显式实现**,尤其是最终产出像素的那一段;诊断型替身(inventory-only)即使 selector 覆盖再全,也不等于渲染后端。blank swap 不是独立 bug,而是"插件不产像素"的自洽下游。

### #209 别假设 guest 的 IOSurface id 等于替身驱动的 surface id（2026-11-28）
obs5enqpx 用 `IOSurfaceLookup(guest texture 的 surface id)` 想拿 baseAddress,返回 nil。对照串口发现替身驱动 `NLDM:createsurf ... id=1`,而 guest `T surf 131448544`(=0x7d5bee0),两者完全不同。且本轮没有 `NLDM:val sel=3`,即 default surface 端口未交付 backboardd——guest 的 texture 用的是 CA 自己的 surface id,不是驱动的。规则:guest 侧拿到的 surface id 必须与驱动侧 `createsurf id=` 现场比对才能确认是同一块;跨 IOSurfaceRoot 命名空间的 id 不可直接 lookup。要拿像素写入地址,优先让驱动经 shared window 直接暴露 baseAddress,不要猜 id 相等。

### #210 swap 诊断每轮都要读,不能跨轮套用（2026-11-28）
202712 轮 swap diag `accepted=2 reason=5`(blank),215546(像素后端)轮 `accepted=0 validation_calls=0`——同一 ESP 基线、仅换插件,驱动收到 swap 的状态却不同(本轮根本没收到)。原因:本轮没有 sel=3、链路时序不同。规则:swap 诊断是每轮现场量,不能把上一轮的 accepted/reason 当成本轮事实;判据脚本必须每轮重读 swap_diag,并在结论里注明"本轮 accepted=N"而非引用历史。

### #211 大串口上 grep -a 超时=假阴性；子串 "sel=3" 会误匹配 "sel=33"=假阳性（2026-11-28）
查 215546 轮 sel=3 时先用 `grep -a 'NLDM:val sel=3' 22MB串口` 超时返回 none,误判"本轮无 sel=3";随后用 Python 子串 `if "val sel=3" in ln` 又命中 2 条 `sel=33`,误判"有 2 条 sel=3"。两次方向相反都错。正确做法:(1)大文件用 Python 流式逐行读,不用 grep -a 卡死;(2)数字结尾的 selector 必须用词边界正则 `re.compile(r"NLDM:val sel=3\b")` 或精确匹配 `st=` 前的完整 token。精确结果:215546 轮 sel3=0,175449 轮 sel3=1,历史有效轮 sel3=1~6。规则:任何"某事件在不在"的判据都要用精确 match,并对超时/子串污染做双向自检。

### #212 驱动 createsurf id / sel=3 mach port / guest texture surface id 是三个不同量纲,不能直接比"相等"(2026-11-28)
#209 写"驱动 createsurf id=1 vs guest surface id=131448544 不匹配"——这句话把三个量纲混为一谈了。精确区分:(1)驱动 `NLDM:createsurf id=1` 是 IOSurfaceRootUserClient 工厂分配的内部 surface ID;(2)sel=3 交付给 backboardd 的是 **mach port 名**(历史 `NLDM:val sel=3 ... out=0xe20b/0xe30b/0xc603`),不是 surface ID;(3)guest `T surf 131448544` / `PX lookup id=131448544` 是 backboardd 进程里 IOSurface 对象的 surface ID,由 guest 自己的 IOSurfaceRoot 命名空间分配。三者跨进程/跨命名空间,本来就不该数值相等,"不匹配"不能作为 lookup nil 的根因证据。正确根因表述:guest 用哪个 surface 对象由 CA 决定,它与驱动 id=1 的映射关系**尚未实证**(决策文档 §3.3 已诚实标注此不确定性);要拿到可写 baseAddress,不能靠猜 id 相等。规则:比较跨进程 ID 前先确认它们是否同一命名空间/同一量纲,否则"相等/不等"都是伪判据。

### #213 日志里 selector 命中 ≠ 该调用作用于目标对象：3 次 PX write 是字形 atlas，不是 display surface（2026-11-28）
215546 轮 3 次 7 参数 `replaceRegion` 命中曾被当作"CA 传主画面像素入口"的证据。完整 guest 日志时序显示:这 3 次 `PX write 4096x1/1024x1` 发生在 `T surf 800x600` **之前**,且前面紧跟 16 个 `T tex 776x24`(字形 atlas)——它们是 atlas/普通 texture 的上传,`base=0x0` 是预期(非 IOSurface-backed),不是 display surface 缺像素的证据。撤回"7参数 replaceRegion = 主画面像素入口"表述(#207 里"很可能"的判断要降级)。规则:(1)selector 命中要连同**作用对象**(哪块 texture/surface)和**时序位置**一起判读,不能只看调用次数;(2)小尺寸 4096x1 行上传 + 紧跟小 texture 创建 = atlas 上传,与 800x600 display surface 无关。真正的 display surface 写入要看 `PX write` 是否带 800x600 texture 的 base。

### #214 Metal `newTextureWithDescriptor:iosurface:plane:` 的 iosurface 是 64 位 IOSurfaceRef 对象指针,不是 unsigned surface ID（2026-11-28，A/B 修复）
obs5enqpx 声明 `iosurface:(unsigned)surface` 并把值传给 `IOSurfaceLookup(surface)`,返回 nil、copied=0。反汇编插件 bundle 入口 `0x133f8`:`mov x20,x3`(64位参数)但 `str w20,[x19,#0x50]`(低32位存 _surface),`mov x0,x20; blr x8`(传 lookup)。根因:CA 传入的是 IOSurfaceRef 对象指针(如 `0x107d5bee0`),低32位 `0x7d5bee0`=131448544 被当 surface ID 查 `IOSurfaceLookup`,必然 nil。而同进程 `probeIOSurface` 用 `IOSurfaceCreate` 成功拿到 `base=0x1037f9000`,证明 framework/baseAddress 都可用。修复(obs5enqptr):参数改 `iosurface:(id)`,**直接用传入对象**读 baseAddress/bytesPerRow,去掉 lookup。规则:跨 framework 的 ABI 参数类型必须按真实头文件/反汇编寄存器宽度核对,不能用裸整数猜;把对象指针截断成 unsigned 再当 ID 查是典型误用。

### #215 "插件不产像素是唯一缺口"再度降级：CA 的 27 个 render pass 全是 776x24 字形,display texture 从未当渲染目标（2026-11-28）
有效轮 235238 显式实现 copyFromTexture 后实测:(1)20 次 BLIT 全是 776x24 小 texture 间 8x8 块拷贝(`srcWh=dstWh=776x24 sBase=dBase=0x0 region=8x8`),**没有一次目标是 800x600 display texture**;(2)插件原有的 `P pass` 日志(专门记录 colorAttachment)显示 16/27 个 pass 的 render target 全是 `776x24 fmt 552/115/550/554`,**没有一个 pass 渲染到 800x600**。即 CA 创建了 display texture(`T surf 800x600`)、commit、IOMFB swap、驱动搬 1920000 字节出 2 帧,但 display texture 从不作为任何 render pass 的 colorAttachment,也不作为任何 blit 目标——它是孤儿。规则:追"没出帧"时,除了"插件有没有写后端",必须查 **CA 有没有把 display texture 接进 render pass/blit**(`P pass` colorAttachment 尺寸 + BLIT dstWh);若 display texture 从未当目标,再完美的插件写后端也无像素可搬,根因在更上游的 UI 场景/内容合成层。§5.19.89.60"插件无渲染后端是根本"要降级为"下游必要但非充分条件"。

### #216 撤回"CTX 日志被 ring 冲掉、需改插件才能拿"——数据一直在盘上,零 wrap（2026-11-29 审查）
`PLAN-复盘与规划-20261129.md` 初稿把"修 selector census 对日志 ring 的覆盖、跑一轮拿 CTX root/contents"列为 P0 切口,依据是 HANDOVER 里"host.log 只有 hb: started、CTX 被冲掉"那句旧描述。**实证推翻**:有效轮 225936/235238 的 host.log 各有 12 条 `[guest] CTX:`(CAContext/CALayer/count/c0/c1/currentContext 全在),`grep -c "ring wrapped"`=0;更早的 20261115/16/19 轮同样稳定输出 `count=0x2 / root 800x600 / contents=0`。即 CTX 从未丢失,根本不需要改插件日志。规则:(1)HANDOVER 里某句"日志被覆盖"的描述可能是**特定轮次**的现象(那一轮 selector 洪流把 ring 冲了),不能跨轮推广成结构性缺口——下结论前必须直接 `grep` 当前有效轮的 host.log 计数;(2)规划里把"改代码"列为 P0 之前,先花 2 分钟查数据是否已经在盘上,避免用工程动作替代只读核查;(3)本条是对初稿规划的自查纠错,初稿该切口作废。

### #217 root layer 存在(800x600)但 contents=0——"layer tree 不存在"假设也被否证,且此读数跨多轮稳定（2026-11-29 审查）
CTX 实测:225936/235238 `count=0x2`,两个 context 的 root 都是 `800x600`、`subs=2`,子 layer 为 `800x600 contents=0` 与 `600x800 contents=0`,`currentContext=0x0`。这与"SpringBoard 没建 UIWindow/layer tree"的旧假设**相反**——layer tree 建出来了、尺寸正确、没隐藏,但 `contents=0`(无内容),`currentContext=0x0`(无当前上下文)。跨 11/15–11/28 多轮完全一致(只 id 指针随 slide 变)。规则:(1)"没出帧"的 UI 层定性必须精化为"**layer tree 存在且尺寸正确,但 contents 空、无 currentContext**",不能笼统说"UI 场景未建立"——那是更早阶段、exec MACF 拒绝未修时的状态;(2)`contents=0` 只说明 CALayer.contents 属性为 nil,不能推出"CA 内部完全没有可提交内容"(仍有字形 pass 27 个),两者要分开;(3)这条把 §52/§176"UIWindow 老墙"重新定义为"**有 window/layer 骨架但无内容注入且 currentContext 空**",下一步应查谁该给这些 layer 塞 contents / 设 currentContext,而不是重查"window 建没建"。

### #218 M29 `windowCount=4315971584` 是把对象指针当计数读——研究级远程注入读数的伪值（2026-11-29 审查）
225936 轮 `M29 D windowCount=4315971584 err=0`,换算 `4315971584 = 0x101408000`——一个典型 dyld 基址/对象指针,不是 window 数。M29 的 task_for_pid 拿到 task port 后,远程读 UIApplication/windows 的字段返回的是地址值而非 NSUInteger count,且 235238 轮这个探针根本没输出。`err=0` 只表示 mach 调用成功,不表示读到的是正确语义的量。规则:(1)远程注入读到的"计数"若数量级异常(>1e6)或与 pointer 同形(0x1xxxxxxxxxx),先当指针误读,不能当真值下"windowCount>0 所以有 UIWindow"的结论;(2)M29 这条线历史已多次未拿到真数(附5.19.44),本条给出具体伪值形态,以后见到直接排除;(3)真正的 UIWindow 证据回到 #217 的 CTX(本地进程内、objc_msgSend 直读,可信)。

### #219 撤回 #217 的过度解读：CTX 是 backboardd **自己的** pre-launch context,不是 SpringBoard UI 证据（2026-11-29 二次审查）
#217 写"root layer 存在否证了'SpringBoard 没建 UIWindow'的旧假设、§52/§176 老墙精化为'有骨架无内容注入'"——**再次翻案,撤回**。HANDOVER §5.19.39.2(11/26)早已写明同一批 CTX 数据并明确警告:"**这些是 backboardd 自己的 pre-launch 上下文,层 contents 全为 0,不能当作 SpringBoard UI 已到达**(原源码 beat 6 注释已提醒这一点)";§5.19.41.3 又标注 `contents=0` 可能是 CAMetalLayer drawable 读数而非"真空",是**待证线索非铁证**。我犯的错:把 backboardd 进程的 `allContexts` 当成了 UI 场景。`probeContexts()` 只观测**当前进程**(backboardd),SpringBoard(pid=27)的 UI layer 是否到达 render server **至今无证据**(§5.19.40.4/41.5)。规则:(1)进程内探针读到的对象只属于该进程,跨进程推断前必须确认观测对象所属进程;(2)"layer tree 存在"与"UI 场景建立"是两个不同命题,前者在 backboardd 上 11/26 就已知,不能当后者进展;(3)写"新事实"前先在 HANDOVER 全文 grep 该数据,避免把历史已记录且已标注边界的数据重新包装成突破。#217 中"否证旧假设/精化老墙"两句作废;数据本身(CTX count=2$HOME_LINUX 800x600/contents=0/currentContext=0x0,跨轮稳定)保留,但定性回归 §5.19.39.2 原边界。

### #220 M29 远程注入的四步返回值全部相同=调用根本没发生,不是"windowCount 读到指针"（2026-11-29 二次审查）
#218 说 M29 把对象指针当计数读,只说对一半。完整序列(225936 host.log):`M29 A getClass cls=0x101408000`、`B sharedApplication app=0x101408000`、`C windows=0x101408000`、`D windowCount=4315971584(=0x101408000)`——**四步返回完全同一个值**,且 A 之前 `T2 getClass(NULL) r=0x0`,之后突然变 0x101408000 再不变。这不是"读错字段",而是远程调用链压根没被执行,x0 停在同一个残留值(很可能是 park gadget 返回的原 x0)。`err=0` 只说明 mach 消息发出去了。规则:(1)远程注入探针的多步返回值若**完全相同**,先判"调用未执行/残留",不要逐步解读为"拿到了 app/window/count";(2)判断远程调用是否真发生,要看相邻步骤返回值是否随 selector 语义变化(getClass 与 sharedApplication 与 count 不可能返回同一地址);(3)M29 这条线历史 0 成功(附5.19.44/§5.19.40.4),本轮实证其"有输出"也是假阳性——**不得**据此下任何 SpringBoard UI 存在性结论;真正的 UI 到达证据仍然缺失。

### #221 "27 个 pass 全是 776x24 字形"是把前 16 条样本当全体——后 11 个 pass 从未观测,display composite 可能就在其中（2026-11-29 三次审查,最重要）
`gPassLogged < 16`(插件源码 :2859)是 P pass 几何日志的**硬上限**;实际 `! commit n=1 passes=27`(235238 host.log)。即 27 个 pass 里只记录了前 16 个的 colorAttachment,**后 11 个的尺寸从未被观测**。此前所有结论——§5.19.89.66.B/C、#215、DECISION-方向重置 §1/§3、PLAN 初稿——写的"27 个 render pass 全是 776x24 字形""没有一个 pass 渲染到 800x600""display texture 是孤儿"**全部是把 16 条样本过度推广到 27**,必须降级为"**前 16 个 pass 全是 776x24;后 11 个未知**"。20 次 BLIT(776x24→776x24)没有 16 条上限吗?需另查 gBlitLogged——但若 BLIT 也无上限,则 BLIT 全 776x24 仍成立,只是它不能证明没有独立的 display render pass(render pass 未必走 copyFromTexture)。规则:(1)任何"全部/没有一个"的全体断言,先确认日志有无计数上限;`gPassLogged<16` 这类 cap 必须写进结论;(2)commit 报告的 passes=27 与日志条数 16 不一致时,以 27 为总数、16 为样本,禁止相等化;(3)**最重要**:这可能推翻"根因=CA 没画 display texture"的整个定性——display composite pass 可能在未记录的后 11 个里。下一刀优先提高/取消 pass 日志上限,或直接从 guest 侧读第 17–27 个 pass 的 colorAttachment。这是当前最高信息增益动作,优先于任何 UI 层/QC 符号分析。

### #222 三次审查总教训:连续两轮"翻案后的新结论"都错在把样本/单进程/单轮当全体（2026-11-29）
回顾三轮审查的错误模式,高度同构:(1)#216 初稿把 HANDOVER 单轮的"日志被 ring 冲掉"跨轮推广 → 错;(2)#217 把 backboardd 单进程的 CTX 当 SpringBoard UI → 错;(3)#218/#220 把 M29 单轮四步同值的残留当读数 → 错;(4)#221 把 16 条 pass 样本当 27 全体 → 错。共同根因:**从局部观测直接跳到全体断言**,且每次"翻案"都因为没回头核对原始数据的覆盖范围而产生新的过度断言。规则:每写一条"新事实/翻案",强制回答三个问题:(a) 这条数据的观测范围(时间/进程/条数上限)是什么?(b) 它被推广到的对象是否超出该范围?(c) 原文(HANDOVER/源码)是否早有边界警告?三问答完再落盘。审查的价值在于阻止错误传播,不在于制造新的"突破"。

### #223 撤回 #215 "display texture 是孤儿"：cap40 有效轮实证 pass 28 以 800x600 display texture 为 colorAttachment（2026-11-29 P0 结果,最重要）
P0 单变量轮 `probe-h1a8trace-20261129-100406`（obs5enqpass,cap 16→40；ADMISSION at=850/hits=92/171 函数体 match）实测:
- `P pass 28 tex 800x600 fmt 552 load 2 store 1 layers 0`,与 `T surf 100b75d80 tex 800x600 fmt 552` 尺寸+格式完全吻合。**CA 确实发起了以 800x600 display texture 为 colorAttachment 的 render pass**。#215"CA 从未画它/display texture 是孤儿"、§5.19.89.66.B/C、DECISION-方向重置 §1/§3 全部作废——它们的唯一依据就是 16 条截断样本(#221)。
- 时序(已逐行核对):行 444 `Q newCommandBuffer #2` → 447 `! commit #1 / passes=27`(第一个 cb,全字形) → 452 `P pass 28`(第二个 cb 的 display composite) → 453-456 setViewport + `fixed_frag_lph_cpf`/`fixed_vert_lph_spc` pipeline + setScissorRect → **此后无任何 dispatchThreadsPerTile/setTileTexture/draw、无第二次 commit**。全文 `drawPrimitives=0`,tile dispatch 仅 3 次(行 85/96/107,全属早期字形 pass 且是 G-fallback 空实现)。
- 心跳 hb2–hb8 全程冻结 `calls=1673 enc=27 draw=0 pres=0`,guest 侧静默。
- **精确新卡点**:不是"CA 没请求画 display texture"(已证伪),而是"**display composite pass 已建立、pipeline 已加载,但绘制命令(dispatch/draw)从未发出,第二个 command buffer 从未提交,guest 在配置完 viewport/scissor 后冻结**"。墙从"UI 层有没有 composite pass"前移到"pass 28 为什么不发 draw/不 commit"。
- 规则:(1)"某 texture 从未作渲染目标"这类全称否定,必须在确认日志无 cap 后才成立(#221 的具体化);(2)pass 存在 ≠ pass 完成——必须核对 commit 时序与 draw/dispatch 计数,不能只看 colorAttachment 出现就宣称"合成成功";(3)重要:pass 28 在 commit #1 之后,属**未提交的第二个 cb**——把它当"已提交帧"会重复 #206 式命中≠出帧错误。仍未出帧,不宣称成功。

### #224 cap40 轮仍 blank swap:display composite pass 存在但下游搬运仍空,不能当成进展证据
同一有效轮 swap 诊断与 225936/235238 完全一致:`reason=5`(blank)、`swapstat[7]=0`、`accepted=2`、`transfer_bytes=1920000`、`frame_count=2`、scanout 未变。即 display composite pass 的建立**尚未**传导到 IOMFB 的内容搬运——第二个 cb 没提交,被 swap 的仍是第一个 cb 的字形/空白内容。规则:判据层级铁律不变(帧缓冲 sha > swap 计数 > 串口文本 > selector 命中);"发现 composite pass"是**上游诊断进展**,不是出帧进展,禁止在文档里混用两类措辞。

### #225 判据脚本的 guest_lines 过滤列表漏关键字 = 假阴性（2026-11-29 P0b 自检）
`check_pixel_result.py` 的 guest_lines 只收 `PX lookup/PX ptr/PX write/BLIT/! commit/surf /replaceRegion/P pass/T surf`,不含 `B contents/setVertexBuffer/drawPrimitives` 等。第一次给 P0b 加判据后用旧轮 100406 回归,这些键全读成 0——但旧轮实际有 `B contents #1`(host.log 行457)。即"判据脚本没抓到"被误当"CA 没调用"。规则:(1)给判据脚本加任何新观测项,必须先确认该关键字已进 guest_lines 过滤列表;(2)新判据写完后用**已知阳性的旧产物**回归一次(此处应读到 B contents=1),不能只用新轮;(3)"脚本读数=0"与"guest 没发生"是两件事,中间还隔着过滤/采样/日志上限三层(#211/#221 同类)。已修过滤列表并回归通过。

### #226 pass 28 = display texture 的证据是"尺寸+格式匹配"而非指针级同一（2026-11-29 P0b 等待期反证）
#223 说 `P pass 28 tex 800x600 fmt 552` 是 display composite,依据是它与 `T surf 100b75d80 tex 800x600 fmt 552` 尺寸+格式吻合。反证核查:100406 全文 `T surf` 仅 1 张 800x600(行441,PX ptr 同一对象 0x100b75d80),P pass 日志的 tex 宽高/格式来自 `field(texture,...)` 本地直读(源码 :2951 起)。故匹配成立、#223 站得住。但**证据强度要标清**:P pass 日志没打 texture 对象指针,不能做指针级同一性证明(#212 量纲教训的正面应用)。措辞用"尺寸+格式与唯一 display texture 一致",不要写成"证实同一对象"或"证实是 IOSurface-backed 那张"。若后续要指针级铁证,需另派生打印 colorAttachment texture 指针的插件——当前不必,因为尺寸+格式唯一匹配已足够支撑方向判断。

### #227 判据脚本第二次假阴性:只匹配 drawPrimitives 漏了 drawIndexedPrimitives（2026-11-29 P0b 结果）
104747 有效轮 `QMStats draws=2`、host.log 行462/487 明写 `R drawIndexedPrimitives:... #1/#2`,但 check_pixel_result.py 的 guest_lines 过滤与 n_draw 计数只写 `drawPrimitives`——`drawIndexedPrimitives` 不含该子串(前缀是 drawIndexed),读成 0,与 #225 同类。已补 `drawIndexedPrimitives` 进过滤+计数,新轮回读 2、旧轮 100406 回读 0,双轮正确。规则:selector 名匹配必须按**完整 selector 家族**枚举(drawPrimitives/drawIndexedPrimitives 是两个不同方法);与 QEMU selector census 的"精确 selector 名"教训(#207)同源。任何 draws=0 的判据先核对计数实现再下结论。

### #228 P0b 阳性:NULL buffer contents 是 pass28 停住的断点,CA 已发真 draw——但插件 draw 是空操作（2026-11-29,最重要）
单变量 A/B(obs5enqpass NULL → obs5enqbuf 真实 backing,有效轮 `probe-h1a8trace-20261129-104747` ADMISSION at=960/hits=92):
- **阳性实证**:行457 B contents → 460/461/486 setVertexBuffer ×3 → 462/487 `drawIndexedPrimitives` ×2;第二次 commit #2(行474,`! commit n=2 passes=28`)、cb#3(行471)、P pass 29 也 800x600(行479);心跳 `hb5: commits=2 enc=29 draw=2`,QMStats draws=2、commits=2、passes=29、cmdbuffers=3。对照 obs5enqpass 轮 100406:无 setVertexBuffer、无 draw、commits=0。**NULL contents 确为断点**,#70 候选升级为定案。
- **但下一堵墙立刻出现**:`QemuMetalRenderEncoder` 的 `drawIndexedPrimitives`(:2748–2758)实现是 `gDraws++; publish();` 后 `(void)` 全部参数,**无任何像素写入**。即 CA 现在把真正的绘制请求送到了插件,插件接住了 selector 却不光栅化 → 这正是两天前被 #215 错误降级为"必要非充分"的**插件无渲染后端**(#206/#208)。#215 撤回后它重新成为当前最下游断点。
- **仍未出帧**:swap `reason=5`、`swapstat[7]=0`、PX/BLIT copied=0、presents=0、transfer 搬的仍是 blank。draw 发生 ≠ 有像素(命中≠副作用铁律)。
- 规则:(1)修复一个上游断点后必须**立即**检查下游是否还有空实现,不要把"draw 计数>0"当出帧;(2)A/B 阳性只证明该变量是必要断点,不等于充分;(3)"唯一缺口"类断言每次修复后都要重排——历史已三次犯"唯一"错误(#196/#215/#221)。

### #229 "替身光栅化出真画面"不可行:CA composite 用专有预编译 shader,替身无执行引擎（2026-11-29 P1核查,技术天花板）
用户问"插件实现光栅化往 display texture 写内容"。离线核查(obs5enqbuf.m + 104747 host.log)封死三条路:(1)替身画测试图案 = 伪造UI,碰红线,**绝不做**;(2)接住 CA 真实 replaceRegion 字形像素(现 copied=0 因 t->_base=0)可行但目标是小 atlas,BLIT 全 776x24→776x24 不到 800x600,合成靠 shader 不靠 copyFromTexture;(3)执行 CA composite shader 不可行——`newLibraryWithFile:`(:3408)直接丢弃预编译 .metallib,`makeNamedFunction`(:2626)只返回占位对象无 GPU 指令,pass28 的 `fixed_frag_lph_cpf` 是 CA 专有 shader。规则:(1)上游 CA→draw 全通(#228)不等于能出像素,"draw→CA 真像素"缺的是 shader 执行引擎不是胶水代码;(2)任何"替身自己生成像素"的方案先过红线:像素不是 CA 算的就是伪造,不能算出帧;(3)遇到"缺执行引擎"级障碍要如实报天花板,不要用假像素制造进展错觉(交付纪律红线);(4)真链路方向只剩"替身转发 draw+数据+shader 给 host 真 GPU 执行"(工程大)或重估架构,需用户拍板。仍未出帧。

### #230 外部 GPU 资料的三层边界:同版本先例≠我们的证据;翻译通过≠出帧;lib 名相同≠字节相同（2026-11-29 GPU资料复核）
复核 `ShueiTsuki/data-a-live GPU_PLAN.md` 一手原文,防止把"别人能用"误当"我们能用":
- **iPadOS17 同版本先例(UniXNU backboardd GPU 合成 works)只能证明架构可行**,不能当我们的进展。它是真 Adreno740 硬件+内核驱动,TCC 是 TCG+替身插件;可借形态不可整包搬。
- **iOS16 CA 141/141+451/451 翻译全通过,边界是"带 VK_EXT_rasterization_order_attachment_access 的 lavapipe/Turnip profile"**。本机 lavapipe 用 strings 实证有该扩展(api 1.4.305),必要条件满足;但原文明确"drm-shim 不执行任何命令,执行结果未验证"——**spirv-val 通过/能编机器码 ≠ 出像素**,与上游 README "valid ≠ computes what Metal computes" 互证。不得用翻译成功率当出帧判据(#196 同类)。
- **"我们根盘里的 default.metallib SHA 11c74cc4"是 iOS16 的**,不是我们 17.7 的;我们本地无 .metallib 文件,Esp warm 也只在文档里。且我们 pass28 的 `fixed_frag_lph_cpf`/`fixed_vert_lph_spc` 在该原文里**未出现**,不能声称已被翻译验证。规则:引用外部资料的数字前先过三问(a)它的 iOS 版本/硬件/profile (b)被推广到我们时哪一维变了 (c)原文自己标了哪些"没验证到"。
- 上一轮 §75 把"译器兼容性待验证"说成唯一未知不够准确:真正未知是**我们 17.7 的 AIR 字节能否被读+替身 selector 流能否转成命令流**,不是"译器存不存在"。结论修正写入 §76。

### #231 从还原镜像提取文件时的 fat slice base / tag 长度两次 bug（2026-11-29 17.7 metallib 解析）
离线解析 17.7 `QuartzCore.framework/default.metallib` 时连续两次自错:(1)头 `cafebabe` 是 fat/universal,MTLB 在 slice0 base=48,我把 section 相对偏移当绝对偏移读 → file_size 读成 2^62 天文数字;(2)metal2vulkan 的 tag 布局是 `fourcc(4)+u16 长度+bytes`,我误用 u8 长度 → 167 个函数名全空,差点得出"这库没有目标 shader"的错误结论。修正为 M=48 + u16 后,167 个具名函数全部解析出来、`fixed_vert_lph_spc`/`fixed_frag_lph_cpf` 命中。规则:(1)解析任何 Apple 二进制前先确认是否 fat/universal(magic cafebabe/cafebabf),section 偏移要加 slice base;(2)照抄上游源码的字段宽度(u16 vs u8),不能凭印象;(3)"没找到目标符号"前先验证解析器本身能读出已知存在的符号(这里先看到 167 个 named 才敢下结论)——与 #225 判据假阴性同类。

### #232 译器实测成功的正确读法:读到了 metallib≠出帧,descriptor 脚手架≠shader 真实绑定（2026-11-29 译器 PASS 轮）
17.7 真 metallib 的 pass28 两 shader 译成 SPIR-V 且独立 spirv-val PASS,是本轮第一个真阳性,但三处易错必须写死:(1)**能被译器读到 ≠ 出帧**——CLI 成功找到 `fixed_vert_lph_spc`/`fixed_frag_lph_cpf` 只能证明 metallib 字节与 AIR2.6 格式兼能被解析,与"计算正确/有像素"完全无关(#230 的三层边界再次适用)。(2)**descriptor 脚手架 ≠ shader 真实输入**:attempt3 给的 8 个 Float4 attribute 只是为过 `check_layouts` 校验,meta 显示 shader 实际只用 2 个顶点属性,真数据口是 `interface.slots` 里 Vertex Buffer index2/Fragment Buffer index1 的 device-address 窗口;把脚手架 attribute 当"CA 的顶点格式"会误导下一步 host 绑定。(3)**错误跳变是有用信号**:attempt1 报 attribute0、attempt2 报 attribute3,说明逐变量补齐在推进,不是原地打转;但补到 PASS 后要回头确认"PASS 的判据是什么"(这里是 spirv-val,不是像素)。规则:译器/编译类工具的 PASS 必须紧跟一句"这个 PASS 覆盖了什么、没覆盖什么",否则会被下一轮当出帧证据传播(#196/#230 同型)。

### #233 别用 xxd 存在性假设:WSL 最小环境无 xxd（2026-11-29 译器轮小错）
独立复核 SPIR-V 头时 `xxd -l 20 -g4` 报 command not found,而 `spirv-val`/`sha256sum`/`python3` 都可用。规则:查二进制头用 `od -An -tx1 -N20` 或 python `open(...,'rb').read(20).hex()`,不要假设 xxd 存在;此类小工具缺失不影响主线判据,不要为它中断流程。

### #234 "引擎 ok / 设备打开成功"不是出帧——空 stream 也会 ok（2026-11-29 command-replay CPU 实测）
command-replay play 用空 stream(16 字节纯 header)在 `--device-type cpu` 上 `EXIT=0`、末行 `ok`、`device llvmpipe ...`,但这只是引擎与 lavapipe 可用的实证,`calls=0 draws=0 pipelines_created=0`,零像素。规则:(1)"工具/引擎 PASS""设备打开成功"与"业务结果达成"是三个层级,与 #232 的"译器 PASS≠出帧"、#230 的"翻译通过≠执行正确"同型;空输入跑通尤其容易误读成"整条路通了"。(2)引用引擎报告时必须同时报出 `calls=/draws=/pipelines_created=` 的计数,让"空"显而易见。(3)真 stream 播放时,host gauge(draws/passes/bytes_copied)是"真执行"判据,仍不是出帧判据——出帧判据始终是 display surface 非黑且是 CA 画面 + swapstat[7] 变化 + scanout 非黑。

### #235 自研念头出现前先查仓库自带工具（2026-11-29 replay 引擎发现）
§79 曾把下一刀定为"自写 host Vulkan pipeline 把替身 selector 转成命令流",是项目级工程。实际上 metal2vulkan 仓库自带 `command-replay play --device-type cpu` 就是 selector 级命令流引擎 + CPU(lavapipe)执行 + 像素读回(`--check-presents`/`--dump-command-buffers`),替身日志的 selector 名与引擎期望逐条一致(#81)。规则:(1)规划"自写 X"前先通读所依赖仓库的 `src/bin/` 与 docs,确认没有现成工具;(2)"现成工具 + 格式适配"与"自研引擎"工程量差一个数量级,必须先排除前者再评估后者;(3)但"格式适配"仍需逐条实证(此处 library selector 有 `newLibraryWithFile:` vs `newLibraryWithData:` 差异,#81),不能因"名字像"就跳过。

### #236 "作废/不做"是过度断言：现成工具替代 ≠ 备选项消失（2026-11-29 用户质询后修正）
本轮发现仓库自带 command-replay 后,我把"自研 host Vulkan 引擎"写成"作废""不做（已有现成）"。用户质询"为什么不弄？不好弄记为备选项，可以参考其他项目吗？"——**对,我错了**。准确表述:①现成引擎可用 → 自研**暂缓但不排除**,若格式适配/device-address 重定位走不通就启用;②自研备选有成熟参考(UniXNU host 渲染后端、Reims guest paravirt 契约、Stela command_buffer.rs 的 CA selector 契约),只借形态不搬码;③"暂缓/不优先"与"作废/不做"是完全不同的决策状态,后者会把备用路错误关闭。规则:(1)写"作废/不做"前自问"如果这个方案的前提失效,还有没有退路?"——有退路就必须写"暂缓+触发条件";(2)路线优先级调整用"主线/备选+切换条件"三段式,不用绝对词;(3)**同样地,"录制"层要讲清因果**:播放器(command-replay)只能吃文件,CA 的 draw 是 guest 实时事件,录制是把实时事件写成文件的必经桥梁,不是凭空多出的层——用户困惑时就回到"播放器需要输入"这个第一性解释。

### #237 录制空间估算:一次性 9.3MB + 每轮 KB~MB 级,别把 shared.bin 的 2GB 算进来（2026-11-29 量化评估）
用户问"录制会不会很占磁盘空间"。基于实测产物 + stream 格式源码的**估算(尚未有录制端,非实测)**:(1)一次性最大块是 metallib **9.3MB**(`ref/guPu/default.metallib` 9,670,832B),但 `StreamWriter::blob()` 用 `HashSet<Hash>` 按 SHA-256 **去重,同一份字节只写一次**,所以不随帧数线性增长;(2)call record 本身极小:有效轮 `104747` 整个 host.log 才 **30KB**,selector 逐条计数 setVertexBuffer=3/setFragmentBuffer=2/drawIndexedPrimitives=2/newCommandBuffer=3,几十条调用量级;(3)真正的大头是 §6 CPU writes / completion invariant:800×600 display texture 按 4B/px ≈ **1.92MB/张**,但按 4KiB chunk **只记变化块**,不是每帧全量;开启 flag bit1 会在每个 command buffer completion 后记录所有可写 chunk,量级放大,关闭则播放器报告会注明"可能与实际运行不同"。**防错**:`shared.bin` 2.0G 是 **guest RAM 快照**,不是 stream,绝不能拿来当录制体积;SPIR-V(frag 439K/vert 2K)是译器产物,也不录进 stream(metallib 才是 `newLibraryWithData` 的 blob)。控制手段已实证存在:`--blobs DIR` 外置 blob、segments 分段、header flags 可取 0/1/2/3 子集、只录 pass28 相关 selector 可把流压到 KB 级。规则:估算必须标注"未实测",且区分一次性/每轮/上限三档。

### #238 EXIT 码不是执行判据:conformance 的 EXIT=1 可能是"已知 gap 已修复"（2026-11-29 CPU 执行实证）
四个 case 的 verdict 全是 `exact 1`，但两个 `EXIT=1`。查完整输出才看到判词 `not what known-gaps-rt.tsv expects: ... no longer diverges ... it now matches` / `the gap looks fixed`。即 ledger 预期有差异、实跑却完全一致，工具按设计报 EXIT=1。规则:(1)**verdict 层(exact/divergent/refused)回答"执行是否正确"，EXIT 层回答"ledger 治理是否完全符合预期"，不可互换**；(2)看到非 0 EXIT 先抓完整输出的短行(`awk 'length($0)<220'` 过滤超长 known-gaps 行)找判词，不要直接当失败，也不要反过来把 exact 当"全绿";(3)此陷阱与本轮 #234"引擎 ok≠出帧"、#232"译器 PASS≠出帧"同型——工具的每一层成功都要标注覆盖边界。

### #239 conformance CPU 实证不等于我们的 shader 能跑（2026-11-29 边界）
`conformance replay --cpu` 的 exact 用的是**仓库自带 case 的 shader 与 Metal oracle**，走 runtime 直接路径;我们的 pass28 SPIR-V 走的是 command-replay stream 路径，且含 `PhysicalStorageBufferAddresses`/`OpConvertUToPtr` 的 device-address 重定位，本轮 case 输出 `0 dispatches bound, 0 at their device addresses` 明确不含此机制。规则:引用 conformance exact 时只能写"CPU 后端执行正确"，不得写成"我们的 shader 已跑通"或"接近出帧";把别人的 case 通过当自己的输入通过，是 #222/#230 同型的偷换。

### #240 官方录制器需要 macOS Metal,WSL 不可用;recordings/*.json 不是 stream
本轮查证:`conformance/src/record.rs` 明确 "runs only where Metal does",无 Metal → `NoMetal`;录制结果按 chip/macOS 版本键控,别的机器写的无效。所以 WSL 上不能靠官方录制器产出 `.m2vr`。同时 `crates/metal2vulkan-conformance/recordings/*.json`(1339 个)是 **Metal 行为答案(oracle)**,不是可播放 stream,不能当输入。规则:(1) planner 说"用现成录制工具"之前先确认它运行的平台,跨平台的"录制"名字可能指完全不同的东西(runtime 的 Vulkan command-buffer 录制 ≠ stream 录制);(2)自写格式适配 ≠ 自研引擎,不要因为"要写录制端"就误判回退到自研方案(#236 的反向错误)。

### #241 "参考其他项目"要分清用户指的是哪个生态;Vulkan 参考的正确定位是方法论背书不是搬码
用户说"我说的是vulkan的"纠正我此前把参考对象列成 UniXNU/Reims/Stela(XNU/IOS 侧)。规则:(1)用户说"其他项目"时先确认生态/层次(Vulkan 虚拟化 vs XNU guest paravirt vs iOS 渲染),不要按自己熟悉的就近列举;(2)Vulkan 生态的可参考项:Venus(guest Vulkan 调用序列化→host 真 ICD,薄转发)、gfxstream/Rutabaga(QEMU upstream 的 guest API 转发,与我们 VM 场景最接近)、RenderDoc(.rdc 可从外部数据生成 + Vulkan deviceAddress 用 MAP_FIXED 重定位)、DXVK/vkd3d(API 翻译+shader 编译);(3)**关键防错**:我们的 replay 引擎 `replay/addresses.rs` 已实现 device-address map 重定位(含写进字节里的地址词),所以"参考 Vulkan 项目"的价值是确认架构不离谱 + 格式分层参照,不是拿来补我们缺的引擎——本轮差点把已实现的能力当缺口去找外部方案;(4)没有任何 Vulkan 项目能替我们做 guest Metal selector→.m2vr(那是 Metal 跨界,只有 metal2vulkan 录制器做且需 macOS #240)。

### #242 "播放器 ok / calls>0"仍不是函数可用——用假名字对照才证明真解析（2026-11-29 stream 探针）
`probe-lib.m2vr` 播放 EXIT=0/末行 ok/calls=6,极易被误读成"我们的 shader 已被播放器加载成功"。但 translations=0/pipelines_created=0/draws=0,function 是 lazy 的,光 ok 只证明"六个调用没报错"。真正的判据来自**单变量对照**:把 function 名换成 BOGUS 后 EXIT=1 且报 `EntryNotFound { requested: ..., available: 167 }`,真名字才 ok。规则:(1)验证"名字/入口是否存在"必须有阴性对照(换成保证不存在的名字),否则"ok"可能只是没走到校验;(2)available 计数(167)是"真的打开并解析了 metallib 入口表"的证据,比 ok 强;(3)即便函数入口确认存在,仍是 lazy 未翻译未执行,离出帧还差 pipeline+draw+像素(#230/#232/#234 同型)。生成器放 `ref/guPu/stream-gen/`,独立 crate 不进参考仓库 workspace,只借公开 API 不搬码。

### #243 pipeline_created=1 是"编译成功"不是"画出像素"——三档证据分层再确认
stage3 播放 `pipelines_created=1/translations=2/finished_pipelines=1/2 lowered 1 VkPipelines`,是强阳性,但 `draws=0/passes=0/bytes_copied=0`。规则:(1)"shader 编译成 VkPipeline"是译器链第三层(§79 译出 SPIR-V、§85 播放器定位函数、§86 编译成 pipeline),仍不是执行第四层,更不是出帧;(2)引用时必须同时报 draws/passes=0,让"还没画"显而易见(#234 同型);(3)stage2 两种格式都报同一 `VertexAttribute { attribute: 0 }` 错误、stage3 补 vertexDescriptor 即通过——错误与颜色格式无关,是 descriptor 缺失,别误判成"格式不兼容"或"shader 坏了";(4)脚手架 vertexDescriptor(8 Float4)只是过校验,meta 真数据是 buffer index 2/1 的 device-address 窗口(#232),别把脚手架当 CA 真实顶点格式。

### #244 【本条结论已翻案,见 #245】读回跟随 clearColor 的对照——初判"shader 真写像素"是错的
初稿把 draw3 改红后读回变红解读成"shader 覆盖了 clear、真写像素"。**这是逻辑写反了,已撤回,正确结论见 #245**。保留本条仅为审计轨迹,不要引用其结论。

### #245 读回"非黑"可能是 clear 色残留;判据是"读回是否跟随 clearColor",跟随=shader 没写（2026-11-29 翻案 #244）
执行链探针 draw2 读回 1.92MB 全 `(0,0,0,255)`,我初判"shader 真写黑"并写进 HANDOVER §87——**错,已撤回(§87.1)**。单变量对照 draw3 只把 clearColor 改红 `(1,0,0,1)`,读回随之变 `(0,0,255,255)`(BGRA 红)。**读回完全跟随 clearColor → shader 没把片元写进 texture,读的是 loadAction=Clear 的结果**。逻辑要点:(1)若 shader 真覆盖,两轮输入相同(假 buffer 未变)则输出应相同,不会随 clear 色变;(2)"改 clear 后读回变红"正是"读回=clear色"这个假设的**预测**,不是反驳——我初稿把支持证据当成了反证,这是典型确认偏误;(3)报告 `texture_clears=1 texture_clear_bytes=1920000` 佐证整张被 clear,且无 fragment 写入计数。规则:任何"读回非黑"都必须做 clearColor 对照——**读回跟随 clear 色 = shader 没写;读回不随 clear 变(恒定 shader 输出)= 真写了**。这与 #196/#232/#234/#238 同型:工具 gauge(draws=1) 只证命令提交,不证副作用。验证读回机制本身能捕获 shader 输出,需阳性对照(仓库 `a_draw_into_a_pass...` 画绿色 + `m2v.check` 校验绿),正在跑。仍未出帧。

### #246 阳性对照测试失败要归因到正确层:llvm-as fixture 语法 bug ≠ 渲染失败（2026-11-29）
跑仓库 `a_draw_into_a_pass_plays_on_the_new_runtime` 作"读回能捕获 shader 输出"的阳性对照,失败于 `llvm-as ... expected ')' ... captures(none) "air-buffer-no-alias"`。本机 llvm-as 是 19.1.7,fixture 内嵌 IR 的 property attribute 位置与该版本不兼容——是仓库测试自身的兼容 bug,不是 lavapipe 渲染失败、不是我们的链路问题。规则:(1)阳性对照失败时先读失败判词定位到哪一层(编译/fixture/设备/渲染/读回),不要把"对照没跑起来"误读成"被对照的方案失败";(2)已有可用阳性证据要一并列出(device-less present 读回 test PASS、conformance 4 case exact),不要因为一个对照挂了就推翻所有;(3)修仓库 fixture 属维护任务,不为它中断主线判据。

### #264 strings(1) 扫不到 marker ≠ 插件里没有:编译器会合并公共前缀字符串（2026-11-29 pass37 误判撤回）
我用 `strings -a plugin | grep ATLASDUMP` 得到 0 命中,就判"guest 加载的不是 pass36 插件"。**错**:插件源码同时有 `ATLASDUMP` 和 `ATLASHEX`,编译器把公共前缀合并,二进制里只留 `ATLASHEX`,`strings` 默认最小长度 4 也影响短 token。规则:(1)查字符串是否存在必须用 Python 字节级 `b"TOKEN" in data`,不要信 `strings` 的 0 命中;(2)日志字符串可能被改写/合并,源码字面 ≠ 二进制字面;(3)据"marker 不在插件里"推断"插件没加载"之前,先用字节扫描确认。这与 #257(观测插件无 INFO 不当阴性)同型。撤回已写入 §89.102。仍未出帧。

### #265 日志 tag 归属必须先 grep 源码:内核探针的 tag 会被误当成插件 marker（2026-11-29 P80 误判撤回）
pass36 轮 guest 日志出现 `P80=4`,我一时把它当"pass36 插件已加载"的证据。全源码 grep 确认 `P80` 不在任何 QemuMetal 插件里,它来自内核探针。**规则**:(1)任何日志 tag 要先 grep 出它的产生处(插件源码 vs 内核源码 vs host 脚本),才能拿它做归属证据;(2)插件 marker 与内核探针 tag 不能混用——"有 tag X"只证明产生 X 的组件活着,不证明别的组件活着;(3)正/反证据都要定位到产生处再用。§89.102 已据此撤回两处误判。仍未出帧。

### #266 启动 admit 失败是随机波动,不是路径阴性:backboardd 未 exec 时整轮作废（2026-11-29 pass37 轮）
pass37 轮 `--wait 1300 --admission-timeout 1200` 得 `ADMISSION_FAIL: EXECOK backboardd absent by 1200s`,guest `hits=0`、零 guest 行。历史 5 个有效轮 backboardd 都在 serial.log 1097–1205 行正常 exec;本轮 `EXECOK` 113 条 vs 有效轮 427,`backboardd` 全串 0 次、`EXECMAC=0`(非被拒)。判为启动时序随机波动(#248 同型),整轮作废。规则:(1)admission token 缺失 → 立刻标"无效轮",不读任何 marker、不改任何结论;(2)排除插件 bug 要单变量核查(内核/initrd/系统卷 md5 与有效轮一致、只有插件 addon 不同),本轮已做;(3)不要因为"这次没到 backboardd"就调小 admission timeout 或简化启动脚本——复现有效轮必须同脚本同参数(#249)。仍未出帧。

### #267 wsl.exe bash -lc 里的 $变量会被吞:一切带变量的诊断写成 .sh 文件再跑（2026-11-30 pass37 排查）
我至少十几次写出 `bash -lc 'f=/path; grep "$f"'` 这种命令,结果 `$f` 被吞成空,grep 报 `No such file or directory`,我却差点据此判"文件不存在/无数据"。**规则**:(1)凡是在 `wsl.exe -d Debian -- bash -lc '...'` 里用到 shell 变量(`$f`/`$tag`/`$d`/`$m`),一律先写成 `/mnt/d/.../tools/xxx.sh` 再用 `bash /mnt/d/.../xxx.sh` 跑,已验证稳定;(2)看到 `grep: : No such file or directory`(空文件名)立刻认出是变量被吞,不是数据缺失;(3)for 循环里 `$tag` 被吞会输出 `===== =====` 空标签,同样作废重跑。这与 #260(shell 反引号破坏文档)同型:Windows→WSL 的 shell 引号层会吃掉内容。仍未出帧。

### #263 写"下一步"前必须回查该前提是否已被后续章节翻案——旧章节里的错误结论会假装成当前前提（2026-11-29 §89.101 自查）
我在 §89.101.C 初稿写"§89.64 说 display texture 全程是孤儿,本轮没有推翻它",但 §5695 早已把这句话降级为"16 条样本误当全体",§6397/有效轮 `P pass 28..35 tex 800x600` + `draw=2..8` 更直接推翻它。**规则:引用旧章节做下一步前提前,先 Grep 同一关键词(如"display texture 孤儿""无 draw")看后面有没有翻案/撤回;把"某节说过"改成"当前权威状态是";写完自查一遍再同步**。同型:#253 用已翻案前提推新结论、#258 猜测当结论。
### #262 能力验证不能顶替路径证据:shader 能真写像素 ≠ CA 在用它写 display texture（2026-11-29 §89.101）
`buffer_image_blit_*` 经 2×2 阳阴对照证明 host replay 真写像素(src255→白、src0→透明黑,两清色下 md5 相同),但有效轮 `probe-h1a8trace-20261129-191657/host.log` 的 170 条 `F: fn` 里这两个函数 **0 命中**。**规则:任何"库里存在/本机跑通"的能力证据,必须与 guest 实际请求 census 分两层写;缺请求命中就只能叫能力验证,不能说 CA 显示链走它,更不能说快出帧了**。同型:#254 copied>0、#245 clear 跟随、#257 观测打不出数据。

### #261 设备格式不支持要停在纹理创建层,别误判成 shader/执行链失败（2026-11-29 blit BGRA10_XR 首轮）
第一轮 blit replay rc=1、`draws=0`,错误是 `newTextureWithDescriptor:: no texture of BGRA10XR is made on this device for the usage`——lavapipe 不支持 BGRA10_XR 纹理,不是 shader 无输出。用 BGRA8Unorm 重译(`color_outputs` 仍 1)后 4 轮全部 rc=0、`draws=1`。**规则:replay 早退先看 error 行和 `calls/commits/draws` 计数,定位到设备/格式/管线哪一层;换格式重译并保留原失败证据,不许把"纹理建不出来"写成"shader 跑不通"**。

### #260 用 bash -c 传 Python 代码时,反引号会被 shell 当命令替换吃掉——写文档带反引号必须先写独立 py 文件（2026-11-29 22:3x §89.100.E 破坏事故）
在 `bash -lc 'python3 -c "...`反引号函数名`..."'` 里,反引号内容被 shell 执行,函数名变成空,写进 HANDOVER 的 §89.100.E 整段丢失所有函数名,md5 还显示"同步成功"。修复靠独立 py 脚本(`tools/_fix_handover_e.py`)绕过 shell。**规则:写入含反引号/`$`/反斜杠的文档内容,一律用 Write 建独立脚本再执行,禁止经 bash -c 内联;写完必须 tail 检查内容而非只比 md5**(同型:#250 解析误判、WSL $ 变量被吞)。

### #258 译器产物"没有输出"先怀疑函数本身,别急着怪命令参数——用对照实验否证自己的猜测（2026-11-29 22:2x pass28 fragment）
发现 `composite.frag.spv` 无 Output 后,我第一反应是"attempt1-3 漏传 `--color-format`"并准备写成结论。带 `--color-format 0:BGRA10_XR` 重译(attempt7),产物 md5 与原件完全相同(`511de7f1…`)、meta 仍 `color_outputs=0/write_mask=0` —— 猜测被自己的对照实验否证。**规则:提出"漏了某参数"的假设后,必须重跑一次带该参数的对照,md5/产物相同就撤回,不许把猜测写进文档**。真正的根是函数 `fixed_frag_lph_cpf` SPIR-V 本身零 Output/零 ImageWrite/1707 store 全写局部变量后 OpReturn 丢弃(§89.100)。同类:#253 替身拿走资源的假象、#245 读回跟随 clear。

### #259 "喂真数据就能画"的前提要先做 2×2 阳性对照——矩阵×clear 色四格全跟随 clear = shader 根本不写（2026-11-29 stage6）
乙路(host replay)推进前做 stage6 离线实验:unit-matrix/zero × black-clear/red-clear 四格读回,矩阵完全不影响、全部跟随 clear。按 §87.1 判据直接判"shader 没写 texture",省掉一轮 28min guest 跑机和整个导出桥工程量。**规则:任何"播放器/替身能画出真像素"的假设,必须先在本机用已知有 Output 的对照跑通并做 clear 色对照,再谈喂真数据;四格全跟随 clear 就立刻止损**。

### #257 观测插件调试要设止损线——同一观测点连续 2 轮打不出数据就停手,别再派生同类插件（2026-11-29 pass28/pass28b 两轮）
pass28 的 buffer dump 没出(疑 && buffer 条件),派生 pass28b 去掉所有条件+无条件 INFO,跑第二轮仍一行不出,而方法第一行 logSel 证明方法真被调、ESP md5 证明新 bundle 真加载、draw/commit 正常。一个纯观测日志点连续两轮疑难,继续派生第三轮收益为零。规则:观测插件如果在第 2 轮还打不出预期日志,立即止损,转向不依赖该观测点的路径(如此处的"draw 空壳不写像素"已足够定性最后一道墙,不必再纠结 buffer 参数)。每次跑机 28min,观测黑洞是最贵的浪费。

### #256 dump 条件静默 ≠ 被观测对象为空——日志只记 selector 名不记参数时,先查触发条件再下阴性结论（2026-11-29 pass28 有效轮）
pass28 探针 FBUF/VBUF dump 全 0,差点判"composite 不用 buffer 输入"。原始日志时序却显示 pass28 后紧跟 setFragmentBuffer/setVertexBuffer + drawIndexed——buffer setter 真被调。真因:dump 触发条件 `index<8 && count<3 && buffer` 任一不满足即静默,而 logSel 只输出 selector 名 + `#N`(N 是同 selector 第几次调用,不是 index!),不输出参数,无法区分 buffer=nil / 非目标类 / index 越界。规则:(1)观测插件的 dump 若带前置条件,条件不满足和对象为空在日志里长得一样,必须让日志无条件记录对象指针/类/length,把"没触发"和"空"分开;(2)不要把 logSel 的 `#N` 计数后缀当参数值(同 #250 hex 偏移误读);(3)阴性结论前,用原始日志时序(selector 是否紧邻 draw)交叉验证,别只信判据脚本的计数。修正:派生 pass28b 去掉 && buffer,无条件记参数。

### #255 "数据被接住了"要写清是哪条通道——同一对象的不同写入口结果可能相反（2026-11-29 atlasdump 有效轮）
atlasdump 有效轮实测:同一批 atlas texture,`replaceRegion`(PX write)写入的非零率 99.7%/88.8%/99.7%、sum 各异、hex 有结构(递增表/float/指针);但 `copyFromTexture`(BLIT)写入全 `0/256`、`sum=0`、12 行 hex 全 00。规则:(1)§89.93 把 replaceRegion/copyFromTexture 并列"数据写入通道"不够精确——**别用通道 A 的阳性替通道 B 背书**,导出/录制要盯真有数据的那个写入口(PX write 目标),不是 BLIT 目标;(2)阳性结论必须落到"哪个 selector、哪个 base、哪块 backing"的具体粒度,不能停在"CA 写字形数据了"的笼统层;(3)扫前 8192B 非零而 backing 有 74496B 时,结论限定在"已扫范围非零",不外推整块(#250 同理)。仍未出帧。

### #254 copied>0 只证明 memcpy 发生,不证明拷的是非零数据——阳性计数器也要设数据对照（2026-11-29 atlasdump 设计）
atlasback 有效轮 `PX write copied=8192/4096/16384`、`BLIT copied=256 ×20`,极易被读成"接住了真字形像素"。**但 copied 是 memcpy 的字节计数,源 bytes 若本身全 0,copied 照样>0**——与 #245(读回非黑可能是 clear 色残留)同型伪阳性:计数器/gauge 非零≠被测量的数据真实。规则:(1)凡"数据被写入/读出 N 字节"类阳性,必须再 dump 实际字节(nonzero 计数 + 校验和 + hex),确认非零且有结构,才能称"真数据";(2)对照要主动设计在结论之前(本轮 atlasdump 在 §89.94.D 之后立刻加,不等到用它支撑下游结论时才发现没验);(3)阴性同理——nonzero=0 要写清扫描范围(#250),别拿前 64B 的 0 判整个 backing。仍未出帧。

### #253 "CA 不写真数据"是替身没给内存造成的人为假象——阴性结论前先排除"是我把资源拿走了"（2026-11-29 atlasback 有效轮翻案 §92/§93）
dump2 有效轮实测 vertex/fragment/index backing 前 64B 全 0,我据此定案 §92 "guest 无真数据可录"、§93 "替身空壳使 CA 写什么落空且当前不可改"。**错,已撤回(§89.94.D)**:单变量实验只给非 IOSurface 纹理分配真 backing(atlasback 插件,内核 md5 三端一致),同一 CA 立刻写出 `PX write copied=8192/4096/16384`、`BLIT copied=256 ×20`,base 全落新分配范围,且渲染从 enc=29/draw=2 推进到 enc=32/draw=5。规则:(1)**观测到"零"先问"是不是我的替身/桩把资源或数据通道掐了"**——空壳对象返回的 0 是替身造成的,不是被测对象的真实行为;(2)"当前不可改变的限制"是强断言,下之前必须做一次"把限制解开看会怎样"的单变量实验,不能把"我没实现"当成"系统不支持";(3)观测点有效性(#248)、阴性覆盖范围(#250)、归位到正确方法(#251)之外,再加一层**"观测基础设施是否改变了被测行为"**——这是观察者效应,替身越假越容易制造假阴性;(4)翻案后要把所有以此为前提的下游结论(录制端终止/转上游)一并作废重推(§89.96)。仍未出帧,但"guest 无数据"这道墙已不存在。

### #252 WSL 里跑长轮别用 nohup & + 工具后台双重 detach:进程会被会话回收（2026-11-29 atlasback 首启）
第一次启动 atlasback 有效轮用了 `wsl bash -lc 'nohup python3 ... & echo PID=$!'` 又叠加工具 `run_in_background=true`——结果 launch.log 根本没创建、无 probe 目录、无 QEMU 进程,`nohup &` 的子进程在 WSL 会话结束时被回收,那条 "screen size is bogus" 是无关残留。规则:(1)长轮要么工具后台**直接持有探针本身**(不加 nohup、不加 &),要么 WSL 内部 nohup& 但**外层工具同步等待返回**——二者只取其一,不要叠加;(2)启动后必须立刻验证"进程真存活 + 日志在增长 + probe 目录已建",别只看 `echo PID` 就当成功;(3)判"没起来"要看 launch.log/目录/进程三件套,不要被一条无关 stderr 行误导。改用工具后台直接跑后,确认 `OFFLINE all 171 match=True`、QMP connected、probe 目录建成、QEMU 进程在。仍未出帧。

### #251 别把不同对象的 selector 混成一条"数据流水线":replaceRegion 是 texture 的、copyFromTexture 是 blit 的,都不是 buffer 写入口（2026-11-30 离线深挖翻案 §91.C）
§91.C 我把 `newBufferWithLength×3 → replaceRegion:slice:×3 → copyFromTexture×3 → contents×2 → set*Buffer → drawIndexed×2` 整串叫"buffer selector 全序列",还写"数据写入走 replaceRegion/copyFromTexture"——**错,已撤回(§89.93.A)**。源码逐条定位:`replaceRegion:slice:withBytes:bytesPerRow:bytesPerImage:` 是 QemuMetalTexture 的方法(写 `t->_base`),`copyFromTexture:toTexture:` 是 QemuMetalBlitEncoder 的方法(texture→texture memcpy),`setTileBytes:`/`dispatchThreadsPerTile` 是 tile pass 数据口(插件零显式实现、落 forwardUnknown);真正的 buffer 工厂是 `newBufferWithLength:options:`(CA 全文 3 次全走它,零次 `newBufferWithBytes:`,所以"创建时 bytes 被丢"的翻案点否证)。规则:(1)列 selector 序列必须带**接收对象类型**(buffer/texture/blit encoder/render encoder),不同对象的 selector 不能串成一条流水线;(2)判"数据写入口"要看方法实现写的是谁的存储(`t->_base` vs `_store` vs `(void)`),不能凭 selector 名字里带 region/copy 就归为 buffer 写;(3)归因层次要往下追一层——§92 停在"CA 不写 backing",深挖后是"替身返回的对象全是空壳(texture 无 backing、tile 口无实现、buffer 口 `(void)`),CA 写什么落空",现象对但归因浅。这与 #245(读回跟随 clear 色)、#250(阴性范围)同型:**先把观测对象与方法归位,再谈结论**。仍未出帧。

### #250 阴性的覆盖范围要写清:只 dump 前64B≠证明整个 backing 空,但足以否定"开头窗口有数据"（2026-11-29 dump2 有效轮）
dump2 有效轮(hits=92,三种 buffer 全覆盖)证明 vertex/fragment/index backing **前 64B 全 0**。规则:(1)报阴性必须带范围限定——"前64B全0"不等于"262144B全0",CA 若把数据写在 offset>64 就漏了;(2)但当 meta 明确 shader 读的窗口就在开头(vertex64B/fragment216B)时,开头全0足以否定"真数据口有数据",可据此判录制端喂真 backing 无意义;(3)解析 hex dump 时别把偏移量 `+0`/`+10` 当数据位——独立脚本解析要先切掉 `<tag> +<off>` 前缀再取 hex token(我第一版分析脚本就犯了这错,误报"16行全非零")。这与 #248(没触发≠零)、#249(单变量别简化)同型:**观测工具本身也要验证解析正确,再信它的结论**。仍未出帧。

### #249 复现历史有效轮必须带上"看似无关"的探针动作:--fix-latch 是推进条件不是噪音（2026-11-29）
前两轮 dump backing 卡在 enc=27 draw=0,我误判为"随机波动"。真因:104747 用了 `_probe_ca_gate.py --fix-latch`,通过 gdbstub 在 pred_entry 把 `[display+0x6bee]` 0→1,让 CA 的 Update handoff 不被跳过——这是从 enc=27 走到 enc=29 出 draw 的**决定性变量**。我自写简化脚本只起 QEMU+host reader、起了 gdb socket 但没连接执行 fix-latch,破坏了单变量原则。规则:(1)复现历史有效轮要用**同一脚本同一参数**,只换目标变量(ESP),不要自作主张"简化"启动方式;(2)gdb 探针动作(写 guest 内存的 A/B)可能是推进条件,不是可省的诊断噪音;(3)两轮精确停在同一点(enc=27)就是确定性差异的信号,不是随机波动——"连续同样失败"要查变量差异,别归给运气。有效轮复现后 hits=92/draw=2 与基线逐项一致。仍未出帧。

### #268 中途快照不能写成轮次终值;pres=0 是长期常态不是本轮退化（2026-11-30 自检 pass37 轮）
2026-11-30 凌晨我把 `probe-h1a8trace-20261130-001436` 的**中途快照** `hb 8 commits=2 enc=29 draw=2` 写进 §89.105 当终值。07:05 自检读磁盘终态:`hb 18 commits=5 enc=32 draw=5`,`R drawIndexedPrimitives` 全轮 3 次不是快照时的 2 次。**错因**:轮次还在跑就读了增量日志,把某一拍的心跳当成最终结果。规则:(1)引用轮次计数前先确认进程已退出或读到 `ADMISSION ... fail=False` 的收尾行;(2)hb 心跳是持续累加的,任何单拍都是快照,必须取**最后一拍**;`pres=0` 在全部 6 个历史有效轮都是常量(CA 走 IOMFB swap 从不调 `presentDrawable:`),不能当作某轮独有的人工退化,也不能据此判"present 链断了"(那是另一个层的事)。已修正 §89.105 并同步。仍未出帧。

### #269 dyld cache 反汇编必须先减 slide:运行时 PC 直接查 DSC 会读到另一个库的代码（2026-11-30 §89.107 撤回）
有效轮 hit 里的 `pc` 是**运行时地址**,而 `$DSC_ROOT/.../dyld_shared_cache_*` 是**静态地址空间**。昨晚我把 `pc=0x1965890c0` 直接喂给 `_dsc_read.locate`,读到 `Espresso.framework` 里一段 f16 像素乘法循环,差点写成"IOMFB 内部有真像素合成"。**错**:slide `0xd084000` 没减,正确静态地址 `0x1895050c0` 属于 `QuartzCore.framework`,正确反汇编只是函数入口 `sub sp,sp,#0x180`,没有像素运算。规则:(1)任何 guest PC → DSC 查询前先 `static = runtime - slide`,slide 从该轮 `h1a8trace.json["slide"]` 读,不要硬编码;(2)归属查完要交叉验证 image 的 `__TEXT` 段范围确实覆盖该 VA;(3)`_name_frames.all_images()` 返回 `(va,name)` 元组不是对象,别用 `getattr(im,'base')`;(4)函数入口断点的反汇编只能确认"进了这个函数",不能当"函数干了什么"的证据——要追函数体内的 bl/store。这与 #264(strings 前缀合并)、#268(快照当终值)同型:工具输出读懂之前先验证读法。仍未出帧。

### #248 观测点没被触发 ≠ 观测对象为零:dump 轮没到 draw 不能判 backing 全 0（2026-11-29 dumpbacking-1）
obs5enqdump 跑 1103s 得到 `DUMPBUF=0 draw=0 enc=27`,我差点判"guest backing 没数据"。**错**:这轮停在 enc=27(104747 有效轮是 enc=29/draw=2),压根没执行到 drawIndexedPrimitives,dump 代码从未运行——没观测到≠观测为零。规则:(1)读观测结果前先确认**观测点被触发**(这里要有 draw/commit),否则结果是"无数据"不是"零数据";(2)历史同 ESP 只有 2 轮,100406 draw=0 / 104747 draw=2,"没到 draw"是已知随机波动(launchd 时序),不是插件 bug;(3)排除插件 bug 要做单变量核查(contents 逐字节一致、QEMU 参数逐项一致),别凭一次无效轮改结论。这与 #245(读回跟随 clear 色)、#246(对照失败归因层)同型:**结果为空先查"观测是否发生",再查"被观测量"**。仍未出帧。

### #247 escape note 必须在含地址词的 write 之前录,否则 noted_words 恒为 0（2026-11-29 stage5 实测）
metal2vulkan replay 的 `m2v.bufferEscaped` 让 buffer 内地址词在播放时被重定位。坑:`player.rs place_words()` 在 `m2v.write` **当场**执行并查 `self.escaped`;若 escape note 记录在地址词 write **之后**,当场 escaped 为空 → `if escaped.is_empty(){return}` → `noted_words=0`,即使报告显示 `escape notes 1 address_looking_words=2`。规则:(1)stream 顺序必须是"write 数据 → bufferEscaped → write 含地址词的 write"(引擎自带测试 `a_noted_buffer_s_address_in_written_bytes_moves_and_a_kernel_follows_it` 即此顺序);(2)看到 `noted_words=0` 别急着判"重定位机制不支持",先 dump stream 查 note 与地址词 write 的先后;(3)单变量对照(note 前/后)是判据,`noted_words 0→2` 才叫实测通。这与 #245 同型:机制 gauge 为 0 要先查录制/观测方法,不要跳到能力结论。仍未出帧。


### #270 跨 image 的 stub 桥接区不能用 "image base 排序" 归属,必须按真实 __TEXT 范围 + 追跳板（2026-11-30 §89.109）
我把四个 QuartzCore 函数体里大量 `bl 0x18daxxxxx` 用 `all_images()` base 排序归属成 `vImage+0x301xxx`,差点写成"CA display 合成走 vImage 图像处理"。**错**:vImage `__TEXT` 只到 base+0x2e3fd0,这些地址根本不在内;反汇编显示它们是 **stub 跳板**(`adrp x16;add;br x16`,12B),真实目标散在 CoreFoundation/IOMobileFramebuffer/pthread/trace 多个 image。**规则**:(1)DSC 里有一段无单一 image `__TEXT` 覆盖的 stub 桥接区,按 base 排序归属必然错;(2)地址归属后必须用目标 image 的 `__TEXT` [vmaddr,vmaddr+vmsize) 交叉验证覆盖(#269 同型);(3)落在 stub 区的 BL 要再跳一层(解析 adrp+add+br x16)拿真实目标,不能停在 stub 地址谈归属。已写 §89.109.C。

### #271 capstone arm64 的 bl 操作数带 '#' 前缀,int(x,16) 会抛 ValueError 被吞成"零调用"（2026-11-30 §89.109 撤回）
我写 `int(ins.op_str,16)` 解析 `bl` 目标,capstone 输出是 `#0x18948a39c`(带 `#`),全部 ValueError 被 `except: continue` 吞掉,脚本输出"BL calls in body: (空)",我差点据此判"这四个函数不调任何外部函数"。直接数 `ins.mnemonic=='bl'` 证明真实有 36/18/12/37 个。**规则**:(1)解析 capstone 操作数前先 `.lstrip('#')`;(2)`except ValueError: continue` 静默吞掉解析失败时,必须加一个独立计数(直接数 mnemonic)交叉校验,别让"计数=0"无声通过;(3)看到"某类指令/调用为 0"先怀疑是解析 bug,不是对象真没做(#250/#264/#269 同型:工具输出的 0 要先验证读法)。已写 §89.109.D。


### #272 "无输出"结论要审计全部写入路径,别只看 color_outputs;spirv-dis 的 id 有命名形式（2026-11-30 §89.110 差点翻案）
我据 §89.100"fixed_frag_lph_cpf 的 color_outputs=0"判定 display fragment 不写像素。本轮扫 `composite.frag.spv` 看到 `OpCapability PhysicalStorageBufferAddresses` + `OpConvertUToPtr`→`OpAccessChain`,差点写成"它经物理设备地址把像素写进 IOSurface,§89.100 翻案"。**自查否证**:(1)全量解析 1707 个 OpStore 的目标变量存储类,100% 是 Function 局部变量,非局部写入=0;那些物理指针对应 struct 全带 `NonWritable`,是只读采样。(2)过程中首版脚本正则只认 `%\d+` 数字 id,而 spirv-dis 大量用命名 id(`%_ptr_Function_uint`),变量表全空→误报"1707 NO_VAR 写入"——修正为命名/数字都认才拿到真结论。**规则**:(1)判"shader 写不写像素"必须审计所有写入路径(color output / OpImageWrite / storage buffer store / physical pointer store),`color_outputs=0` 只排除一路;(2)看到可疑 capability/instruction 先查 decoration(NonWritable)和 OpStore 方向,别急着翻案;(3)解析 spirv-dis 文本时 id 有命名和数字两种形式,正则要都覆盖;(4)"差点翻案"要在写进文档前做完严格复核——这次拦住了,与 §89.107(没拦住、事后撤回)形成对照。已写 §89.110.A/B。仍未出帧。


### #273 `grep | tail -N` 的 N 不能当全轮计数:"全轮 F:fn 30 行"实为 170 行（2026-11-30 §89.113 自查）
我在 §89.112.A 写"全轮 `F: fn ` 共 30 行",依据是 `grep -an "F: fn " ... | tail -30` 的输出行数——那是我为了看尾部上下文主动截断的 30 行,不是全轮总数。真实全轮 170 行。由此还连带把"唯一一对 display 函数"写得不精确:`fixed_frag_lph_cpf` 全轮 10 次(9 次配 `fixed_vert_lph_gen` 字形 pass、仅 1 次配 `fixed_vert_lph_spc` display),只有后者唯一。**规则**:(1)`grep | tail -N`/`head -N` 的输出行数永远不等于全量计数,要计数必须单独 `grep -ac`;(2)凡写"全轮/总共/唯一",先用不带截断的计数命令复核(#250 阴性范围、#268 快照当终值同型);(3)"某对象唯一"要拆成"该对象在哪个子集唯一"——fragment 复用、vertex 唯一是两回事。已在 §89.113.A 修正双端文档。

### #274 `logSel` "at most three per distinct selector":日志里的"×3"是记录上限不是调用次数（2026-11-30 §89.115 自查）
审计 guest 替身 selector 时,我发现每个 selector 都恰好出现 3 次(`newLibraryWithFile:error:`×3、`drawIndexedPrimitives:`×3…),差点写成"每个 selector 只被 CA 调用 3 次"。查源码 `qemu_metal_m19_obs5enqatlasdump.m:382` 注释明确:"One line per call, at most three per distinct selector, plus a census every 4096 calls"——`logSel` 对每个 selector 最多打 3 行,真实计数在 `gSel[].calls` / hb 行(`calls≈1797, commits=4, draw=4`)。**规则**:(1)观测日志里的重复次数上限(3/固定值)要先查日志实现是否有去重/限次,不能直接当调用频次;(2)"selector 名字集合"可用,"调用次数"必须取 census/hb 汇总字段;(3)这是 #250(阴性范围)、#268(中途快照)、#273(`tail -N` 当计数)同型的"记录机制当真实世界"陷阱。已在 §89.115.B 修正。

## #280 "当前在用的产物"必须确认到运行时真实路径,别拿同名中间候选代判;启动参数有 fw_cfg 形式别只 grep CLI 标志(2026-11-30 §89.126)
我据 `build/xnu-prelink/*candidate` 里没有 `native_qemu_metal_publish`,判"当前内核没链接发布机制、需重建内核"。**错**:那些是旧中间候选;当前实际跑的是 `qemu/kernel/kernel.macho`(sha ba3cd719)和 `build/native-prelink/*candidate`(sha 0546c459),完整含发布机制。又据 command.txt 里 grep `--shared-window` 为 NONE 判"shared-window 没开",**错**:它用 `-fw_cfg name=opt/org.unixnu/shared-window,string=...` 形式,不是 CLI 标志。规则:(1)判"某功能在不在当前构建",必须先定位运行时真实用的产物路径(shasum 对比 ESP 里 kernel 与候选),不能随便挑同名文件;(2)`build/xnu-prelink/` 与 `build/native-prelink/` 是不同阶段产物,别混;(3)启动参数要按实际注入方式查(fw_cfg/env/quirk 都可能代替 CLI flag),grep 单个模式得到 NONE 不等于功能没开;(4)最强证据看运行时行为——`serial.log` 里 Metal 真去 load `QemuMetal.bundle`、`host.log` 里 `F: fn ... via QemuMetalLibrary`,证明发布链+发现链都通,比静态 grep 可靠。本轮连翻三次(§89.124/125/126)最终回到起点,规则写全。

## #279 归属:内核里的"AGXAccelerator"可能是我方替身不是 Apple 真驱动;personality 可能是运行时 setProperty 不是静态字典(2026-11-30 §89.125 连翻三处)
我在 §89.124 把原始内核里的完整 `AGXAccelerator`/`AGXDeviceUserClient` C++ 类当成"Apple 原生驱动骨架",又据"当前 candidate 缺 MetalPluginName 静态字典"判"发现链不启动"。**两错**:(1)一手源码 `kits/qemu/QemuMetal/QemuMetalAccelerator.cpp` 显示这两个类是**本项目自己写的软件替身**,故意用 Apple 类名过发现契约——铁证是类里 `kOpenType=0x514d('QM')` 与我反汇编 `newUserClient` 里的 `mov w8,#0x514d` 吻合;"open 无硬件依赖"的理由从"真驱动开源友好"反转为"我方假驱动本就纯软件"。(2)`QemuMetalPublish.cpp` 证明 personality 是**运行时** `setProperty("MetalPluginName","QemuMetal")` 动态发布的,门控 `shared_window_stage>=4`,不是预置静态字典——"缺静态字典→发现链不启动"的因果错。规则:(1)判"某内核类是原生还是替身"必须读编译它的源码(`kits/`+`drivers/`),不能只看类名/符号——同名伪装是此项目的常规手法(§89.109 stub 同型);(2)判"personality/属性在不在"要先搞清它是静态 plist/字典还是运行时代码设置(读发布函数),两种机制的"缺口"完全不同;(3)机制/归属搞错时,基于它推出的"卡点"要整段撤回重写(本节连撤 §89.124.D 理由+E 因果),别只改句子留着错误结论。已写 §89.125。

## #278 "骨架只是字符串"和"符号在=实现在"都是未验证假设,必须查 LC_SYMTAB 的 n_type(2026-11-30 §89.124)
我先据 candidate 里 AGXAccelerator 只有 3-7 处字符串命中、C++ 符号被 strip,判断"内核里 AGX 只是 property 字符串空壳"。**错**:candidate 是 strip 过的,符号表被删不代表代码没有。查原始 unstripped kernel 的 `LC_SYMTAB`:AGXAccelerator/AGXDeviceUserClient 各 46/54 处字符串 + 48 个 `N_SECT` 真定义(metaclass/vtable/C1/C2/D0/D1/D2/newUserClient/start/clientMemoryForType)——是完整 C++ 类实现。规则:(1)判"某类在内核里是否真实现"要用 unstripped 产物的符号表(`n_type & 0x0e == 0x0e` 是 N_SECT 定义,0x0 是 N_UNDF 引用),别用 strip 过的 candidate 或纯字符串 grep;(2)N_UNDF 与 N_SECT 同名并存是正常的"引用点+定义点"布局,看到 N_UNDF 别判"整体空壳",要找对应 N_SECT 定义;(3)翻案要分层:"骨架是完整实现"翻了,但"personality 已发布/真硬件路径/host 接线"三层仍各自未验证,不捆绑翻案(与 #277 规格≠实现同型)。已写 §89.124,新增 `tools/_scan_agx_defined.py`。

## #277 脚本+精确断言在 ≠ 可运行地基:三层缺失的"孤儿脚本"不能当现成成果(2026-11-30 §89.123)
我一度据 `check-original-gpu-provider.py` 等脚本里精确到 slot 195/84、status 0xe00002c7、736-byte provider/215 项 vtable 的断言,判断"真 IOGPU provider 接管有现成地基、复用脚本+短跑机即可验"。**错**:核查后那批脚本依赖的 5 个 build fixture、3 个 archive、`original-iogpu-*-abi.json`、参照 candidate、以及 `kits/NativeOriginalProvider`/`NativeOfflineGPU` 源码**全部不存在**,HANDOVER 零引用——是**孤儿脚本**(脚本+golden 断言在,源码/产物/golden 三层全缺)。规则:(1)看到"完整脚本链+精确 golden 断言"先查它依赖的 build 产物/源码/参照是否真的在(`ls`+全盘 `find`),断言精确只证明作者曾在别处跑过,不证明此树能跑;(2)判断"现成地基可复用"必须做一次依赖闭包检查(candidate→源码→archive→ABI json→fixture),断一层就不能叫可运行;(3)区分"规格可复用"(slot 语义/生命周期契约)与"实现可复用"(代码+产物)——前者在不等于后者在,把前者说成"现成地基"会误导工程量估算。已写 §89.123,修正 §89.122.B 的乐观措辞。

## #282 "历史日志里被 MACF 拒绝" ≠ 当前仍被拒：必须查当前 boot-args 与运行时门控打印(2026-11-30 §89.129)
我据历史轮的 `AGXDeviceUserClient failed MACF` 断言"B 路被权限门挡住"。**错**：读一手 `IOUserClient.cpp:4720` 发现 MACF 检查前有 `native_sandbox_grant(service)` 旁路，boot-arg `native_grant_iokit_open=1` 时对所有 service 无条件放行；查当前 `unixnu.toml` 发现该参数**早就开着**，且 `serial.log` 有真实 `IOKGRANT ...` 打印证明运行时生效。历史拒绝是老轮未开参数时的现象。规则：(1)日志里的失败要先确认是哪个轮、当时的配置，不能跨轮套用；(2)判"某门是障碍"必须查当前配置的门控参数值 + 运行时生效打印（`IOKGRANT`/`GPUPRIV allow`），不能只看失败字符串；(3)"文档上一轮刚写的结论"也可能是错的——本条就修正了 §89.128.E/§89.127。

## #281 "host 后端只应答 QM_OPEN" ≠ 回写通道不存在：必须读 wire 协议的完整 opcode 集(2026-11-30 §89.128.C)
看到 Linux host 脚本（`qemu-metal-host-linux.py`）只实现 `QM_OPEN`，我一度推断"替身路没有像素回写通道、是死路"。**错**：那只说明当前是观察版插件没发真命令。读一手 `QemuMetalWire.h` 发现完整双向协议早就定义好了——`QM_COMMIT`（host 执行完再答）、`QM_COMPLETIONS` ring、`QM_TEXTURE_GET_BYTES`（host 把像素读回 staging）、`QM_HEAP`（共享 staging/buffer），且 Mac 后端 `QemuMetalHost.mm` 实现全部 opcode。规则：(1)"当前实现只做了 X"要先分清是"协议没有"还是"这版没用全"，读协议定义而非某个实现文件；(2)判断某路是否"从零写"，先盘点协议/后端/数据三样各缺什么，不能凭一个观察版脚本下死结。这次虽纠正了过度悲观，但 A 路最终仍被 cpf 时序（§89.128.D）判死——纠正归因不等于翻案结论。

## #276 序列化器/格式层"验证通过"必须端到端 play 出像素,不能停在 dump/shapes(2026-11-30 §89.121)
我用 `command-replay dump`/`shapes` 确认 `m2vr_writer.py` 产出的 stream 语法正确,就写"格式验证通过"。**不够**:dump 只证明 reader 能按 typed Value 解析字段,不证明播放器能真的执行 draw 并在 present 读回像素。§89.119 抓到的 NAME 顺序错位(name id 与 reader 顺序分配不一致)恰恰是 dump 可能"看起来对"但 play 出错的一类 bug。**规则**:(1)凡写"序列化器/格式层验证通过",必须至少跑一次真实 `play --check-presents` 并读回 present 帧判非空,不能只报语法;(2)接收端有"内部 id 顺序分配"语义时(dump 按 id 解析、play 按序分配),两种验证缺一不可;(3)"格式通"要写清它证明的是执行链可用,不等于上游数据/业务语义对——本轮 blit shader 有输出能出非黑,但 display 真用的 cpf 零输出仍不出帧,不可混为一谈。已写 §89.121,新增 `tools/_verify_pywriter_play.py`。

## #284 "写一个新探针去验证 X"之前先搜已有探针与该实验是否已跑过(2026-11-30 §89.131)
我准备写"15 行探针"记录 display draw 的 fragment 名,动手前核查发现 `qemu_metal_m19_obs5enqpass36.m` 的 `logPass36Draw()` 早已实现同样功能,且 225717 轮实际就加载了 pass36 插件(sha f3805cea,字节扫描确认 PASS36DRAW marker 编进二进制)。规则:(1)写"最小探针/判决实验"前,先 grep 插件目录里有没有同功能的 marker(如 PASS36DRAW/PASS37DRAW),再查该 marker 是否已跑出日志、对应轮次实际加载的插件 sha(用 `_extract_esp_plugin.py` 读 addon 容器,别信 build-report 的名义名);(2)"从没被直接观测"要先排除"已经观测过但 marker 因插件 bug 没打出来"——两者结论完全不同;(3)确认是重复劳动就停手,别用"我又做了个实验"冒充进展。仍未出帧。

## #283 display backing 全零是"像素从没生成"的铁证,别再解释为"搬走/覆盖"(2026-11-30 §89.131)
225717 有效轮替身收到 3 次 draw、commit 30 个 pass、IOMFB 搬了 1920000 B,但共享窗口 `shared.bin`(2GB,fw_cfg base=1c0000000 size=80000000)的像素区(800×600×4)全零——64KB 分块统计只有 8 块非零,唯一大块 0x1f0000(31428 B)是 128KB 控制/元数据区。规则:(1)判"有没有出像素"必须按窗口布局精确检查 backing 区字节,不能看文件总非零数(会被控制结构误导);(2)"搬了 1920000 B"只证明搬运发生,不证明搬的是像素——全零搬运是替身空壳的正常表现;(3)backing 全零 + cpf 零输出 + draw 空壳三证合一 = 像素从没生成,钉死替身天花板,不要再用"也许被覆盖/被搬走"做无根据翻案。仍未出帧。

## #285 判决跑机必须对齐有效轮的 wait/admission 参数,不能凭感觉缩短(2026-11-30 §89.132)
pass36fix 判决实验首轮用 `wait=900`(15min)重跑,结果 backboardd 从未启动(serial 1166 行 vs 有效轮 25702 行)、breakpoint hits=0、marker 全 0——初看像"插件没加载/信任链卡死",实为 wait 不够:有效轮 `wait=1700`(~28min)才走到 backboardd 渲染。规则:复刻有效轮的判决实验,wait/admission-timeout/profile/ESP 全部参数必须与有效轮一致,只改那一个待测变量;serial.log 行数/进度是判断是否真卡死的硬指标,不要臆断成信任链问题。首轮 900s 已作废,用 1700s 重跑。

## #275 logSel 限次假象不能当调用次数(2026-11-30)
用日志里某 selector 的出现次数推断真实调用次数前,必须先查记录通道是否有上限。`logSel` 硬限 3 行/selector(`if slot->logged < 3`),census 只报 top-4——"3 次"可能是限次假象(#274 已立原则)。具体翻车案例:§89.112 据 `setRenderPipelineState:` 的 3 行推断"三次 display draw 都在同一个无输出 pipeline",实际第 4 次起静默、真实次数未知,已撤回(§89.117.A)。规则:关键推断要用独立日志通道(如 `F: fn` 的 `newFunctionWithName:` hook)交叉验证,不能依赖限次通道;看到"恰好 3 次"先怀疑限次。



## #286 判决实验的「单变量」必须覆盖启动脚本与探针动作，不能只比 ESP 内容；「没到 draw」是观测点未触发（2026-11-30 §89.133 重大翻案）
我用 pass36fix 判决轮 `probe-h1a8trace-20261130-231413` 的 `draw=0/commits=0` 判「CA 从没向替身发 draw、A 路更上游否证」。**错**：对照有效轮 225717 发现，两轮 QEMU command.txt 逐字节相同、ESP 只差 gpuaddon+trustcache，但有效轮有 `h1a8trace.json`（`fix_latch: true`、全套 Z0 断点），判决轮**根本没有 json、没有 fix-latch、没有 Z0 断点**；而 #249 早已实证 fix-latch（在 pred_entry 把 `[x0+0x6bee]|=1`）是从 `enc=27/draw=0` 走到 `enc=29/draw=2/commits=2` 的决定性变量。判决轮只把 wait 从 900 修到 1700（#285），漏了探针动作，复现的正是已知的「未推进」态。规则：(1)复刻有效轮做判决实验时，单变量清单必须包含**启动脚本路径 + 全部 CLI flag + 探针动作 + host reader 参数**，不能只做 ESP 内文件 diff；(2)判据字段为 0 之前，先确认该判据的触发前提在日志里出现（这里要有 draw 实例），否则是「观测未发生」不是「对象为零」(#248/#257 同型)；(3)刚立的防错条要自洽适用——#285 说「全部参数对齐」，本轮自己只对齐了 wait；(4)撤回下游结论要分层：§89.132 的「无 draw」撤回，但 §89.128 替身 draw 空壳、§89.130 cpf 零输出、§89.131 backing 全零是独立证据，不连带撤回。已写 §89.133。仍未出帧。



## #287 探针的 phase/booleans（bb/sb/metal）是滞后采样,不能据此判"进程未 exec/整轮作废"(2026-12-01 §89.134)
修正判决轮 t=400–1220 一直显示 `bb=False sb=True`,我据此怀疑 backboardd 未 exec、轮次要按 #266 作废。但真查 serial.log 行 7506 早有 `MSGPORT SpringBoard[27] -> backboardd[57]` + 行 7998 `NLDM:sel c=0 pid=57 backboardd`,`EXECOK` 149 条、`EXECMAC` 11 条——backboardd 实际在跑。探针的 `bb=True` 直到 t=1230 才翻,是 allproc 采样滞后(TCG 下 gdb 读进程列表慢)。规则:(1)判"某进程没起来"必须直接 grep serial.log 的 EXECOK/进程名 token,不能信探针 phase 行的 boolean 字段——那是采样快照不是实时状态(同 #268 快照当终值);(2)ADMISSION token 的 `seen` 才是权威判据,本轮 t=1240 seen、fail=False,轮次有效;(3)进程 boolean 滞后约 1–2 分钟不奇怪,别据此中止有效轮或改参数。已写 §89.134。

## #252 复犯记录:nohup& + 工具后台双重 detach 导致进程被回收(2026-12-01 §89.134)
启动修正判决轮时我又写成 `wsl ... nohup python3 ... &` 并叠加工具 run_in_background=true,结果 launch.log 空、无进程、目录未建。#252 早已明令二者只取其一。改由工具后台直接持有 `wsl.exe -d Debian -- bash -c "python3 ..."`(不加 nohup/&)后进程立即存活(QEMU PID 在)。规则:启动长轮前先默念 #252,只用一种 detach;启动后立刻查 `ps -ef | grep qemu` 三件套确认存活。仍未出帧。



## #288 同源证据不能当独立验证（2026-12-01 §89.135）
§89.130 的"cpf 零输出四重确认"全部来自同一个 metal2vulkan 翻译器及其产物（SPIR-V / reflection / 两次重译），是同源证据。用 spirv-dis（翻译产物）+ llvm-dis（原始 AIR）+ 翻译器源码三条独立链验证后翻案：cpf 原始有 3 路颜色输出，零输出是 FC 未传值的 specialization 结果。**规则：凡"四重确认/多重确认"，先数确认是否来自同一工具/同一数据源；同源多算一，必须换工具链做独立验证。**

## #289 "shader 零输出"先排除 FC/specialization 门控（2026-12-01 §89.135）
看到 fragment 翻译后 `color_outputs=0 / OpReturn void`，不能直接判"shader 无输出"。Metal function constants 未 supplied 时按语义求值为 0，谓词门控的输出会被合法裁掉。**规则：判 shader 无输出前，先查原始 AIR 是否有 Output/返回值、是否有 `air.function_constant` 门控；用真实 FC 值重译后再下结论。** 配套：vertex 配对也要核对（cpf 真配对是 fixed_vert_lph_gen，不是默认 path_blit_vert_lph）。


## #290 一次实验只改一个变量，归因必须做 N-1 对照（2026-12-01 §89.135.G）
§89.135.F 把 replay `translations 0→2` 归因给"传 FC"，但同时改了 FC 和 vertex（spc→gen）两个变量。补做"有 vertex 无 FC"对照后发现 translations 仍是 2、红帧与有 FC 完全相同 → 真变量是 vertex，FC 在 replay 层无可见贡献。**规则：判决实验一次只改一个变量；若已改了多个，必须补 N-1 对照把每个变量的贡献分离，再做归因。** 与 #286（判决单变量要覆盖启动脚本+探针动作）、§89.133（只对齐 wait 漏探针动作）同族。


## #291 离线分析的 API 路径/vertex 配对必须先对真机 selector 日志核验（2026-12-01 §89.135.I 重大翻案）
§89.135.A–H 全程基于两条**离线假设**：(1) 真机用 `newFunctionWithName:constantValues:error:` 传 FC；(2) cpf 的正确 vertex 配对是 `fixed_vert_lph_gen`。读 pass36fix 有效轮 host.log 才发现：真机走的是 `newFunctionWithDescriptor:error:`（F-tag），vertex 是 `fixed_vert_lph_spc`；且我 grep 用的 tag（`L newFunction`）写错，得出"constantValues=0"的假阴性。**规则：(1) 任何"真机调用路径 X"的断言，必须先在真机 selector 日志里逐字命中该方法名，不能用插件"有这个 hook"代替"真机走了这个 hook"；(2) grep selector 前先确认日志 tag 格式（这里是 `[guest] <tag> <sel> #N`，tag 有 F/D/R/=/B 等），tag 写错 = 假阴性(#248/#275 同型)；(3) vertex/function 配对不能只凭离线 descriptor 构造失败反推真机不用它——先确认是不是我的 descriptor 构造不完整。修正：#289 结尾"cpf 真配对是 fixed_vert_lph_gen"作废，以 §89.135.I 为准。仍未出帧。

## #292 观测 dump 的大小/偏移上限必须写进判决边界，不能外推到未覆盖区（2026-12-01 §89.135.K）
§89.135.K 的 config buffer dump 插件把读取上限设为 256B（`lim>256→256`），且 hook 丢弃 `offset:` 参数；实际 buffer 是 256KB。判决"config buffer 无图像配置"**只在已覆盖的前 256B 成立**，不能直接说"整个 buffer 全零"。历史假设"config buffer=216B"恰好落在覆盖区内，所以判决对该假设有效。教训：写 dump 类观测时，(a) 记录实际对象大小 vs dump 覆盖大小的差异；(b) 若对象远大于覆盖区，判决措辞必须限定到覆盖区；(c) 不要因"日志里看到的都为零"就说"整个对象为零"——这是 #248「观测点未触发≠对象为零」的近亲：**观测区外≠观测区内**。

## #293 插件/源码派生必须做单变量 diff 与产物三方 sha 核验（2026-12-01 §89.135.K）
从 pass36fix 派生 cfgbufdump 时，先 `diff -u` 确认只加一处 dump，再核 source sha（报告↔磁盘）、bundle sha（报告↔ESP addon）、cdhash（报告↔trustcache）三方一致，并核内核 md5 与基线逐字节相同。缺任一环都可能让"单变量"实验实际混入了未察觉的变化（#286/#290 的近亲）。


## #294 外部参考项目只能提取「实测契约」，不能当作自己平台的已通路径（2026-12-01 §89.138）

K90 项目在 iOS 26 真机实测 `IOServiceOpen(IOAcceleratorES, type 1) = kIOReturnUnsupported`，据此否证我们的 B-a 前提。要点：(1) 别把别人平台的实测当作我们平台的结论——它是"iOS 26 上此路封死"的证据，17.7 仍需自己确认；(2) 别把我们替身 open 成功外推为标准 IOGPU 路可用（#292 近亲）；(3) 外部参考只提取可复用的契约（initWithAcceleratorPort、注入注册、AIR→NIR），不搬代码、不启动其版本、不越许可红线。

## #295 "外部实测失败"外推前必须对齐具体 API 参数，不能把某 type 失败说成整条路封死（2026-12-01 §89.138.F）

我在 §89.138 把 K90 的 `IOServiceOpen(IOAcceleratorES, Apple type 1) = kIOReturnUnsupported` 写成"证否 B-a / IOGPU 标准发现路封死"。逐字核对后发现两边 open 契约根本不同：K90 失败用的是 **Apple type 1**，我们 17.7 用的是**自定义 `kOpenType = 0x514d`**（`QemuMetalAccelerator.cpp:35` / `QemuMetalPlugin.mm:81`），且 K90 自己的成功路径也是"自定义 plugin + type 0 + 私有服务"，与我们同构。所以那条实测不是反例而是同类正例。

规则：(1) 引用外部"某路封死"的结论前，必须把两边调用的**具体 selector / 参数值 / 服务类**逐项对齐；任一不同就不能用"证否/封死"这类词，只能写"在 X 条件下失败"。(2) 禁止把外部平台的失败外推为自己平台的结论（#294 已写，本条是它的具体执行细则）。(3) 禁止把"我这边某条路通了"反向外推成"标准路也通"（#292 近亲）。(4) 写判决前先问：两边测的是同一个实验吗？

## #296 A 路"draw 空壳/backing 全零"证据归属禁令（2026-12-01 §89.139）

§89.135.K 把"当前观察版插件 draw 是 `(void)` 空壳"和"display backing 全零"列为 A 路（替身录制桥 + host replay）的独立死刑证据。但 A 路假设的是**录制桥版**插件（draw 录命令送 host 真跑，而 replay 端 `new_runtime/render.rs:1034` 确实真执行 draw）。全盘 44 个 guest 插件里没有任何一个含 M2VRSTRM 录制能力——录制桥版从未实现。因此观察版的 draw 空壳/backing 全零**不能**外推到录制桥版，这与 §89.132 已承认的同类错误（#292 近亲）重复。

规则：(1) A 路判决只能用**不依赖插件 draw 实现**的证据：真机零 FC、cpf name 路径门控、display pass 无纹理、config buffer 无图像配置。(2) 引用"某插件的观测"前先确认跑的是哪一版插件、与结论指向的目标版是否同版。(3) "X 路被证死"之前先确认 X 路是否真的被实现并跑过——未实现的候选只能叫"未验证"，不能叫"被实证关闭"。


#296.5（补充 #296）外部参考的契约移植必须逐条对齐本版本反汇编，不能只搬方法名
- 现象：K90（iOS 26）记录的 MTLAddDevice 契约是 4 项；17.7 反汇编实证有 3 个额外 selector
  （initLimits/initFeatureQueries/initWorkarounds）会被主动调用，少实现任一项当场断言崩。
- 规则：移植外部"最小契约"时，必须在本版本 dump 符号地址 + 反汇编函数体，逐条核对 callee/断言字符串；
  外部契约只作为线索，不能当完整清单。地址必须按版本重定位（17.7=0x187aa4b7c, K90=0x181a1875c）。


#296.6 区分"主链实现"与"host 对照测试程序"，不能凭文件名/注释里的平台字样判后端
- 现象：present_host.mm / scanout_host.mm 里的 "Mac's device / MoltenVK" 是 host 上验证拷贝契约的对照程序；
  真正 guest→host 渲染主链在 NativeMetalObjects.rs:2/20 的 metal2vulkan_runtime（Vulkan）。
  我据此误判"host 只有 macOS Metal server"，写成需从零写 Vulkan 后端（§89.141.H 作废该判断）。
- 规则：判后端类型必须追到实际执行的 device/queue 对象来自哪个 crate/runtime，不能看测试文件名或文件头注释里的平台字样。


#296.7 两套 host 消费机制不能混：m2vr replay（机制①）vs QemuMetalHost.mm 共享窗口（机制②）
- 现象：agent 报告"host 链路完整/Vulkan"指机制①（m2vr stream → metal2vulkan replay）；
  §89.141.J 的"26 个 QMOp 数据面缺口"指机制②（QemuMetalWire.h → QemuMetalHost.mm/Mac host）。
  两者 guest 侧来源、wire 格式、host 后端都不同，混用会导致"host 完整"和"host 缺数据面"自相矛盾。
- 规则：谈 host 后端前先声明是哪条机制；A 路关闭针对机制①的 guest 录制侧，不代表机制①的 host Vulkan 端不能用，
  也不代表机制②的 Linux 桩有数据面。

## #297 “CA 不给图像输入”必须按通道分层，不能把 setFragmentTexture=0 外推为全空（2026-12-01 §89.142 翻案）
有效轮 host.log 一手证据：`newTextureWithDescriptor:iosurface:plane:` + `PX ptr base=0x144108000 row=832` + `T surf 800x600 fmt 552`；`replaceRegion` ×3 写入非零字节（nonzero=8171/3637/8165）；`setTileTexture:atIndex:` ×3 与 `tile_downsample_*`/`tile_simd_blur_*`；`copyFromTexture:` ×3。只有 `setFragmentTexture`/`setVertexTexture`/`pres` 是 0。**规则**：判“没有图像输入”前必须枚举通道（fragment texture / vertex texture / tile texture / blit / replaceRegion / buffer / IOSurface backing），逐通道给命中或零命中；单一通道为零只能写“该通道为零”，不能写成整链无输入。同类错误：#248（观测点未触发）、#292（观测区外）、#296（证据归属）。

## #298 判 display 是否已有真像素，必须 dump display IOSurface backing，不能用 atlas/LUT 非零代替（2026-12-01 §89.142）
`ATLASDUMP P` 的非零字节证明 CA 写了纹理，但那是 4096x1/1024x1 的 atlas/LUT，不是 800x600 display surface。**规则**：真帧判据必须落到 display surface（或 host present 读回帧），不能用中间纹理非零替代；观测插件需在 `newTextureWithDescriptor:iosurface:plane:` 记下 800x600 backing，在 commit 时 dump 其首行/中部行并报 nonzero/sum，明确标注“这是观察，不是 host present”。

#299. 能力门控是变量，不是背景：观察插件 `supportsFamily:` 恒 YES 会诱使 CA 选 tile（60 条 tile function、setTileTexture×3），把 “CA 用 tile” 写成 17.7 的必然属于把测试支架行为外推（§89.145）。判能力路径必须先做 N-1 门控轮；原版 frontend 不支持 tile，但 CA 在 family<1003 时改走 fragment，故 “必须补 tile 支持” 是伪墙。

#300. surface 全零的归属边界：在 draw 空壳/tile 空壳的观察插件里，display surface 5 次 commit 全零只能证明“替身没有执行像素”，不能证明真 frontend/replay 也黑（#296 的同型错误）。反过来，atlas/LUT 的 replaceRegion 非零也不能当帧（#298）。真帧判据仍必须是 CA commit→render pass→IOMFB swap→host 提交→surface 非黑→scanout 非黑。

#301. 截断观测不能当全量结论：CFGBUF 前 256B 的 8 个非零值曾被用来推“config 无图像/无参数”，全 256KB 扫描发现非零 run 恰在 +e0–+1e8（越过 256B 截断线），共 38–54 字节、21–29 段（§89.146）。凡以“前 N 字节”作证据，必须标注观测边界，并在结论前做全量或带 offset 的复测。

#302. 配置数据也要分类：全量非零不等于有图像。§89.147 把 display config 的非零字节解成 800×600、1/128、±1、0.0025/-0.00333 与 u16 索引，证明“config 有非零”不能推“有像素输入”；同理 FCPROBE 全 nil 不能再被写成“FC 已录到”。图像、uniform、句柄、索引必须逐类判定。

#303. 派生链必须逐行验意图，不能只看文件名/注释：`hicapnotilecfghex` 名字里有 notile，但它的祖先 `cfgfull` 没有 tile 拒绝块，实际仍是 tile 路径（D: tile 60 / setTileTexture 3 / TILEREFUSE 0）。跑机前必须 grep 关键标记并核对 diff；否则会用 30 分钟跑一个假实验。已修正为 `hicapnotiletile` 并双标记核验。

#304. 观测限定词不可丢：§89.147 的“必须执行上游合成/无 FC 必黑”只在观察版替身条件下成立，不能外推到真 device/frontend；cpf 是 FC 门控纹理输入的 uber shader（§89.135.H）。写判决时必须带“当前观测条件下”，否则就是 #294/#295 同型错误。

#305. 高能力 + 无 tile 不是伪墙（§89.148.C）：修正后插件实测 D:tile/TILEREFUSE/tile function/setTile* 全 0，CA 自然走 fragment，commits=10 正常；但 surface 全零、pres=0、FC 全 nil。结论只到“路径选择可行”，不能写成“出帧可行”或“A/B 路已通”。


#306. 录制/序列化桥的“写头 + 写名字”不等于“写了调用”：m2bridge2 因 `m2_end` 只写临时缓冲而漏 `m2_record(KIND_CALL)`，stream 955B/CALL=0。以后任何自定义 serializer 必须做 round-trip 自检（parse 出的 CALL 数 > 0、dump 无 unknown kind），不能只看 stream 长度或非零头字节就认为导出成功。


#307. 录制桥“写出字节”≠“发出绑定”：m2bridge3 录了 m2v.write×15 但漏 setVertexBuffer/setFragmentBuffer 的绑定 CALL，host replay 报 no buffer is bound at index 0、draws=0。校验 stream 时不能只数 CALL 总数/字节数，要按 pass 的实际 selector 集合逐项核对（绑定、pipeline、draw、commit、present 缺一不可）。


#308. 验证脚本的 stdout/stderr 重定向必须与实际读取路径一致：_play_m2bridge.sh 把 play 输出写到 $D/stdout.txt / $D/stderr.txt，而 _verify_m2bridge_run.py 用 subprocess.run(capture_output=True) 却没把返回文本落盘，导致事后 grep 找不到错误行、只能看到 report 计数器。写完验证脚本后必须确认 error 文本可读，否则“draws=0”只能记为现象，不能定位根因。

#309. 先拿确切 error 行再定位，不要凭现象猜根因（2026-12-01）：#308 修复后手动 play 拿到 `error drawPrimitives:vertexStart:vertexCount:: no buffer is bound at index 0`。metal2vulkan 源码实证（`render_encoder.rs:292 find()`）该错来自 pipeline 的 vertex descriptor 读某 index 而该 index 无 buffer。录制桥 `m2_vdesc()` 自行合成 bufferIndex 0..7 的 layout/attribute，但 stream 真绑定只有 vertex index 1/2、fragment 1 → index 0 必失败。**规则**：报 draws=0 时先落盘 stderr 读确切 error，再回到 stream 里逐项对账 selector 与参数，禁止用"object id 不连续"之类猜测代替证据。

#310. draw 语义降级 ≠ 真命令，修绑定前先确认 draw 是不是 CA 真发的（2026-12-01）：CA 真机 host.log 发 `drawIndexedPrimitives:indexCount:indexType:indexBuffer:indexBufferOffset:`（#931/#1013），但录制桥 `m2_draw()` 无论哪种 draw hook 都统一录成 `drawPrimitives:vertexStart:vertexCount:`（primitive 硬编码 4、indexCount 当 vertexCount、丢 indexBuffer）。**规则**：即使补上 index 0 让 draw 跑通，也是用错误解释画替身空壳，撞"零假 UI"红线；必须先把 drawIndexedPrimitives 按真 selector/参数录制，才有资格谈非黑帧。禁止用"修 vdesc/补绑定就能出真帧"的自我安慰推进。


#311. 第一次 draws>0 不等于出帧：draws=1/commits=1/passes=1 仍可能 NO FRAME（2026-12-01 §89.154）
m2bridge5 首次把 draws 从 0 推到 1，但 play 仍报 `the command buffer is already committed`，NO FRAME。**规则**：draws/commits/passes 计数非零只证明 player 执行了绘制命令，不代表命令序列有效、更不代表帧非黑；仍须逐项查 error 行 + present 帧字节 + scanout。禁止把"draws 破零"写成"出帧"。

#312. 录制桥必须用被调用对象的 self，不要用全局"最近一次"指针（2026-12-01 §89.154 P3）
CA 可在 commit 前预建下一个 commandBuffer；桥的 `m2_commit()` 用 `gM2CurCB`（最后 commandBuffer）而非 commit 方法的 `self`，把含 draw 的 CB49 留成未提交、却提交了空 CB58。**规则**：凡录制"对某对象的方法调用"（commit/wait/endEncoding 等），必须从 hook 的 `self` 取对象 ID；全局游标只用于设备/队列等单例。同类风险：m2_bind/m2_draw 已用 gM2Enc（当前 encoder），需在 encoder 切换边界复核。


#313. "commit hook 覆盖了"不等于"含 draw 的 CB 被提交了"（2026-12-01 §89.155 P4）
P3 把 commit 改为用 self 后错误不变，因为 CA 在 display draw 后走的是 `commitAndWaitUntilSubmitted`，而替身没实现它、落到 forwardInvocation 当 getter 转发，提交是空操作。**规则**：查提交链必须看 host.log 里 draw 之后紧跟的 selector（本例是 `G commitAndWaitUntilSubmitted`），确认它是真提交还是被转发成 getter；不能只看到 `-commit` hook 存在就断定提交被录制。替身缺方法时要补方法契约（走真 `[self commit]`），而不是伪造 commit 对象或像素。


#314. draws>0 + 无 error ≠ 出帧；黑帧必须分层定位（2026-12-01 §89.156/157/159）
离线把 m2bridge6 的 commit CB 从空 CB 改成 draw CB 后，play_rc 1→0、draws=1/commits=1/passes=1、无 error，但 present 帧 1920000B **全零**。逐层实证：索引缓冲有效（0,1,2,2,3 对应 indexCount=6）；顶点 buffer off=224 是 uniform 变换参数（0.0025/-0.00333）不是显式顶点；uber shader `fixed_frag_lph_cpf` 靠 FC 特化打开采样，而桥只录无 FC 的 `newFunctionWithName:`（player 支持带 FC 版）。**规则**：黑帧要逐层问——commit 配对？索引？顶点/uniform？shader FC/纹理输入？present 读回？任一层非零都不能替代"帧非黑"最终判据；也不能因黑帧就说"CA 没给数据"（索引是给的）。禁止用合成 FC/纹理调像素（红线），只能取 CA 真值或真机 FC 表。


#315. 桥录的 selector ≠ CA 真调用的 selector，会静默降级（2026-12-01 §89.160）
CA display shader `fixed_frag_lph_cpf` 真机走 `newFunctionWithDescriptor:error:`（host.log #786/790/798），录制桥只 hook 了 `newFunctionWithName:`，把带 FC 的 descriptor variant 降级成无 FC 默认 variant → present 全黑（§89.156 commit 修好后仍黑）。这与 P4 `commitAndWaitUntilSubmitted` 未 hook 被吞是同一类 bug。**规则**：每当"命令都跑通但仍黑/仍不符"，必须拿 host.log 的 selector 序列逐条对账 bridge 白名单，找出"真机调了 X、桥录成 Y"的降级；禁止只看 stream 里"有 function/draw/commit"就以为语义等价。helper shader 的 FCPROBE cv=NIL 不能外推到走 descriptor 路径的 display shader（#303 类错误）。修 FC 只能从 CA 真 descriptor 读真值，禁止合成 FC 调像素。


#316. selector 名不同 ≠ 参数内容不同，禁止从 selector 外推 FC/参数存在（2026-12-01 §89.161）
§89.160 从"真机用 newFunctionWithDescriptor:error:、桥用 newFunctionWithName:"外推出"descriptor 带 FC、被桥丢掉致黑帧"——这是 #303 类外推，已撤回。host.log 只证明 selector 名，未证明 descriptor 内含 FC；§89.135.J 倾向真机零 FC，§89.147 又禁止把 FCPROBE 全 nil 写成"真机必无 FC"。**规则**：遇到"真机调 X、替身调 Y"，只登记 selector 降级为事实；"参数是否不同"必须另行实测参数字节（本例=打印 descriptor.constantValues 的 count/value）。另：插件源码里 `F: fn` 后必跟 FCPROBE 只在源码版本一致时成立，轮的 source_sha 不匹配时禁止用当前源码反推该轮行为。修 FC 只能取 CA 真值，禁止合成调像素。


#317. 复盘卡点要看"覆盖集合"而非"单个 selector 调参"（2026-12-01 §89.162）
m2bridge 把 draw/commit/pass 从 0 修到 1、离线 play 无 error，present 仍全黑。此时别继续追 FC/selector 单个开关——先看录制桥的 selector 白名单是否覆盖了**像素产生链**：本例白名单无 `replaceRegion`/blit `copyFromTexture`/`setTileBytes`/`setFragmentTexture`，而真机 host.log 里这些全在、stream 里一个都没有，present 黑是结构性缺口。**规则**：黑帧先做"真机实际 selector 集合 vs 录制白名单"的**差集**，差集里若有写图像字节的命令，优先补覆盖；同时追问"当前录的这条 draw 是否本就不产像素"（§89.104 blit 假说），别在一条注定黑的命令上调参。事实与推断分级登记，禁止从替身观察条件外推真 frontend 行为（#315/#316）。


#318. "命令存在"不等于"写到了目标"——必须做对象归属对账（2026-12-01 §89.163）
host.log 里 `replaceRegion` ×3 nonzero=8171/3637/8165，看起来"真像素进来了"，但目的纹理 base 是 0x10054c000/0x10036a000/0x1005ef000（字形 atlas），blit 的 dst 是 776x24 atlas 且 nonzero=0；display IOSurface base=0x144000000 从未出现在任何 dst。**规则**：判断"像素是否到了 display"，不看命令计数、不看数据 nonzero，只看**目的纹理的 backing 指针是否等于目标 surface base**。同理，假说"真机像素来自 blit 链"在真机成立 ≠ 替身条件下补录 blit 就能出帧——替身可能把整条链降级成 atlas 内部操作，必须分层取证（#303/#316）。若对账证明目标 surface 无写入者，停止调参、切主线，别在一条注定黑的命令上继续投入。


#319. 路线分歧时先找"所有分支的共同前置动作"（2026-12-01 §89.164）
不要在未验证假说（如 blit 假说）之上继续叠加决策。正确问法是：无论假说成立与否，哪一步都必须先做、且能产出新事实？本例答案是"换工程原版真 frontend 跑短观测"——真 frontend 既能验证替身是否为瓶颈，又是 B 路的起点，两条分支都绕不开。**规则**：先做共同前置，用事实收敛分支；不押注、不调单点参数、不把假说写成定案（#303/#316/#318）。


#320. 判决性实验要写死"黑即死"判据，触发后不得回头调参（2026-12-01 §89.165）
§89.115.D.4 早就写死：喂真 stream 后 present 仍黑 ⇒ 替身桥彻底死、转真 driver。我们执行到第 4 步拿到全黑后，却又回去追 FC/selector/白名单等单点参数，属于在已判决死的分支上重复投入。**规则**：设计实验时先写死"什么结果 = 哪条路死"，判据触发就切换主线，不因为"不甘心"重开调参；路线状态（哪一步已判决、哪一步被阻断）必须显式记录，避免后来者误以为"卡在第 4 步还没做完"（#317/#319）。


#321. 「现成插件可以直接换上」必须先验符号闭包与编译日志
- 现象：`qemu-metal-plugin.bundle` 有合法 Mach-O 头、有 CDHash、有 `QemuMetalDevice` 类符号，
  看起来像可加载插件；实际 51 个 frontend 符号未定义，是编译探针。
- 规则：判断插件可用性至少查三项——(1) `llvm-nm -u` 的未定义符号是否能在 guest/依赖里解析；
  (2) 所有源文件的历史编译日志是否真的 rc=0；(3) 依赖的静态库是否真实存在。
  只看文件名/大小/签名/CDHash 会制造伪墙。
- 附带：翻案一个结论时要检查它依赖的「现成」前提是否真实；§89.164 的「可立即做」就栽在这里。


#322. Rust/C ABI 桥不能用「看起来同源」的源码拼——必须跟着项目固定的构建脚本走
- 现象：`NativeMetalObjects.rs` 与本地 `ref/metal2vulkan` 同在项目里，直接拼一个 Cargo.toml 就报 145 个 API 错误；
  真正可用的是 `build-adreno-metal-bridge.py` 指定的 pinned commit + 30 补丁 + `NativeMetalBridge.rs`。
- 规则：构建图里的每个外部依赖都要问「项目用哪个脚本、哪个 pin、哪些补丁、哪些 env」，
  不要因为文件名相近就自行组装。校验顺序：pin 文件 SHA256 → 补丁全部干净应用 → 夹具能汇编 → 构建 rc=0 → `llvm-nm` 验符号。
- 附带：LLVM 夹具语法版本也是 pin 的一部分；19 汇编 21 的 .ll 会失败，不能用「删掉新属性」代替真工具链。


#323. 静态库「编译成功」之后还要按调用点逐个验符号
- 现象：产物 353 MB、RC=0 看似完成；但 Darwin 目标符号带前导下划线，
  用 `nm | grep ' nmb_x$'` 会误报全部缺失。
- 规则：验符号闭包必须 (1) 按 Darwin 口径去掉前导 `_` 再比对；
  (2) 从所有真实调用点（插件 + frontend + libraries + remote）抽调用名，
  而不是凭头文件里的声明数量；(3) 记录 `have/need/missing` 三个数。
  本轮实测 have=169 / need=164 / missing=0。


### §89.175 从语法层跨到真实 arm64 MH_BUNDLE：frontend 全绿 + 对象生成 + 符号闭包闭环（2026-12-02 00:0x，纯离线交叉编译）

**A. 编译闭包 v10（`tools/_probe_frontend_compile_v10.py` / `_build_bundle_v10.py`）**
- §89.174 的 frontend 1126 err 全部收敛为 **0**（`rc=0`，仅剩 30 条无害 warning：`MACH_PORT_NULL` 宏重定义、fast-enumeration 提示、printf 格式）。四个 plugin/libraries/remote/gaps 同步保持 rc=0。
- 修法（全部在 host 侧 compile-only shim，**未改任何项目源码**）：把 v9 自动生成的「类→NSUInteger」typedef 换成真实 `@interface`/`@protocol`（MTL*Descriptor、NS* 容器、MTLTexture 属性、render-pass attachment 泛型数组）；补 `NSObject` 根接口上的 id 型属性访问、dispatch 对象为 ObjC 类、mach 类型、AIR/Metal 常量真值（MetalEnums.h 权威表，未猜值）。
- 关键认知：`id` 上的点语法属性不会查 NSObject 分类，必须给根接口或具体泛型元素类型声明；`MTLBindingAccess` 等既是类型又作枚举值处，按实际用法分别声明。

**B. 真对象 + bundle（不再停留 `-fsyntax-only`）**
- 5 个源文件全部 `-c` 生成 arm64-apple-ios17.0 Mach-O 对象：`frontend.o` 1,094,656 B、`plugin.o` 10,816 B、`libraries.o` 33,736 B、`remote.o` 147,528 B、`gaps.o` 43,216 B。
- **链接出真实 MH_BUNDLE**：`QemuMetal`，50,843,632 B，MD5 `73664e6522c629a3221b97a9e3444a22`，magic `cffaedfe`（arm64），`llvm-nm` 见 177 个已定义 `nmb_*`。命令用 `-fuse-ld=lld -nostdlib -Wl,-undefined,dynamic_lookup -bundle`，Foundation/Metal/objc 全部留给 guest dyld。
- 产物目录：`$CROSS_PROBE/bundle-v10/`（`$PROJECT` 无对应 Windows 副本，属 WSL 编译产物）。

**C. 两套后端互斥的结构澄清（此前混淆，今予定案）**
- `QemuMetalRemote.cpp` 自带 **125** 个 `nmb_*` 实现（host replay wire 后端）；`libadreno_metal_bridge.a`（§89.173）定义 **169** 个（metal2vulkan/Adreno 后端）。二者**互斥**，同时链会 duplicate symbol——先前我误把两者一起链才报错，是构建配置错误，不是源码问题。
- 实测 frontend/plugin/libraries/gaps 四个对象共需 **158** 个 `nmb_*`；remote.o 只覆盖 125、缺 40；Rust 静态库对这 40 个**覆盖率 100%**，对全部 158 个也**零缺口**。因此最终 bundle 用「frontend 四对象 + Rust 库、不放 remote.o」链接，符号闭包闭环。
- 这份 bundle 是交叉编译可行性产物，**未签名、未装 trust cache、未跑机**。

**D. 红线与边界**
- 本轮无跑机、无内核/ESP 改动、无 guest 执行、无帧、无 present/scanout。不宣称「可加载插件已验证」——可加载性只能在真 iOS 17.7 guest 里由 dyld + AMFI + 4 KiB 页签名验证。
- `-Wno-c++11-narrowing` 只是压掉 float→uint64_t 的告警（编译期），未改任何运行时值。
- 只碰 17.7；未启动 26/27。**仍未出帧、不宣称胜利。**

### #325 签名工具真伪 / 后端依赖（2026-12-02）
- **哑 codesign 陷阱**：`/usr/bin/codesign` 与 `scripts/linux/codesign` 都是 exit-0 空壳，不能用来签 guest 插件。
  真签名只用 `tools/sign-darwin-adhoc.py`；判断标准：它能产出 CDHash 并内建逐页 verify。
- **编译成功 ≠ 可加载**：`-nostdlib -undefined dynamic_lookup` 产物需 (a) headerpad ≥16 B 放 LC_CODE_SIGNATURE、
  (b) ad-hoc 签名 + 真 CDHash、(c) CDHash 进 owner trust bundle、(d) guest dyld 解析所有未定义符号。缺一不可跑机。
- **后端依赖必须单独核对**：metal2vulkan Rust 库 ≠ 自包含；它需要 Turnip `libvulkan_freedreno.dylib` 一起打包签名。
  QemuMetalRemote wire 后端则需要 host `qemu-metal-host`（macOS Metal.framework）。两者在 Linux 上都不现成。
- **不得把「符号闭包零缺口」写成「可跑」**：闭包只证明链接完整，不证明运行时依赖（Vulkan ICD/host 服务）齐备。

### #326 selftest 的 loader 语义与判决力（2026-12-02）
- `nmb_selftest` 的 loader 参数是 **Vulkan loader**（`libvulkan.so.1`），不是 ICD 的 `.so`；ICD 用 `VK_ICD_FILENAMES` 选。
  传 ICD 路径会得到 `0x6501 LoaderNotFound`，别误判成 runtime 坏了。
- selftest 的 `*_bad` 是**逐元素数值比对**（compute 1000 / render 64 / import 4096），全 0 才是真像素产出；
  只看 `RC=0` 不够，要三个 `*_bad` 全 0 且 STEP 走到 0x650f。
- host 侧编译 bridge 缺 `sys_dcache_flush`（Darwin extern）：只在 runner 加 x86_64 no-op，不改 Rust 源码。
- 软件 Vulkan（llvmpipe）的精度降级警告是预期行为，不构成失败；但也不能据此推断真 GPU 的行为完全一致。

### #327 不能把「runtime 能用 lavapipe」外推成「guest 能找到 Vulkan ICD」（2026-12-02 §89.177/178）
- host selftest 证明 metal2vulkan runtime 在 lavapipe 上真渲染；guest 侧 Rust 后端却把 Turnip
  `libvulkan_freedreno.dylib` 作为 vkGetInstanceProcAddr 提供者（iPadOS 无 Khronos loader），而 Turnip 依赖
  QEMU 没有的 Adreno KMD。规则：先问「这个 Vulkan 实现跑在哪里、依赖什么硬件/内核服务」，再谈部署。
- 可绕开该依赖的候选是 `QemuMetalRemote.cpp` wire 后端：guest 只发 QMOp 到共享窗口，host 用 Vulkan/lavapipe 执行。
  v11 已用 125 wire 符号 + 40 轻量 stub 完成 arm64 bundle；**别再同时链 Rust 静态库**（重复符号）。
- 40 个 stub 只允许中性值或委派给已存在的真 wire 实现；不得在里面造像素、造命令或伪造设备能力。否则「出帧」会退化成风味饮料。

### #328 `unsupported=0` 不等于「wire 无请求」，先查 magic/grant/open（2026-12-02 §89.179）
- v11 首轮 host 日志 0 请求，但 window `magic=0x0`、`opens=0`、`grants=0`；同时串口证明 backboardd 读取了 bundle。
  这说明 guest 根本没进入插件初始化，没写共享窗口；把零请求归咎于 wire 实现是伪墙。
- 规则：wire 排障先看三个门——(1) `QMControl.magic` 是否非 0；(2) `metal_opens`/`metal_grants` 是否有值；
  (3) 只有前两者成立后，host.log 的 `op N unsupported` 才是数据面缺口。
- `probe_shared_window.py` 故意不发布 `metal-clients` grant；需要单独加 `fw_cfg opt/org.unixnu/metal-clients=<proc>` 才能测真 frontend 的 QMOp。


## #329 一个共享计数器不能代表一个客户端：opens/refusals 必须按进程与调用分别读（2026-12-02 §89.181）
§5.19.26 的一手数据是 `opens=1` 且 `refusals=1`——前者是 backboardd 成功，后者是**另一个进程**的失败。
我把 `refusals=1` 读成「backboardd open 被拒」，进而在 §89.179/180 里把它当 user-client 门的证据，错了。
规则：(1) `refusals++` 这类跨进程共享计数只能说明「发生过」，不能说明「谁发生的」；(2) 判 open 是否成功
只看 `opens` 与 `owners[slot]` 的名字；(3) 要区分进程，必须在计数点记录 `proc_selfname` 与 `type`，或写
不同槽位；(4) 与 #292 同型：聚合观测不能外推到个体。

## #330 「换内核修好了/回归在内核」必须先做 A/B 把插件固定住（2026-12-02 §89.181）
v11 失败时我先怀疑内核 user-client 契约，但 `esp-v11-on-oldbase`（历史成功内核 + v11 bundle）同样失败，
才把回归定位到 bundle。规则：(1) 系统同时变了内核和插件时，先做单变量 A/B，不要靠「哪段代码看起来更可疑」
选方向；(2) 找历史上**真正成功**的那轮并逐文件 diff（不是找「看起来接近」的那轮）；(3) A/B 的判据要取
不依赖探针地址的直接观测量（这里用 window magic 与 guest log，而非可能错址的 diag 符号值）。

## #331 编译期常量不能声明成 extern const：shim 会把 enum 变成 dyld 依赖（2026-12-02 §89.183）
`$HOME_LINUX/frontend-shim-v10/frontend_extra.h` 把 `MTLStoreActionStore`、`MTLLoadActionClear`、
`MTLStorageModeShared` 等 38 个 Apple enum 写成 `extern const NSUInteger`。真 Metal.framework 不导出它们，
于是 bundle 平白多出 38 个运行时符号依赖；v11 375 个未定义符号 vs m19 52 个，读 bundle 时不报错、
运行时却不进插件。规则：(1) 头文件里凡是「值由 SDK 决定、不是外部对象」的常量，必须写成
`enum`/`#define`/`static const`，严禁 `extern const`；(2) 链接完成后要用 `llvm-nm -u` 过一遍未定义符号，
逐项问「谁导出它」；(3) 判断某个符号是否在 guest 存在，必须用 `ipsw dyld tbd` 的真实 export 列表，
不能用 `grep -a` 在 symbols blob 上搜字符串（#330 的同型错误）。

## #332 别把「串口看不到 stderr/NSLog」当成「插件没加载」（2026-12-02 §89.183）
v1/v2 traced v11 插件用 `write(2, ...)` 与 `NSLog` 写 `QMPLUGIN` 标记，480s 后串口里一个都没有。
我一度准备据此判定 dyld 没加载 bundle。事后核对：成功轮 `probe-sw-host-20261202-021328` 的
`command.txt` 里**根本没有** `native_console_stderr=1`，guest userspace 的 fd2 与 syslog 从未被接到
QEMU serial；m19 的日志之所以可见，是因为它写的是共享窗口的 log ring（`QM_LOG`），不是串口。
规则：(1) 用某个日志通道做探针前，先用一个**已知会输出**的样本证明该通道在当前 boot 参数下可见；
(2) 本工程当前唯一被证明可见的 guest 日志通道是 window log，且 `qemu_metal_log()` 在
`gWindow == NULL` 时直接返回，所以 `initWithAcceleratorPort:` 之前的状态**无法**用它观测；
(3) 判 bundle 是否进入 wire，优先用不依赖日志的直接观测量：`QMControl.magic`、`metal_opens`、
`owners[slot]`；不要用不可见的 stderr 反推。

## #333 反算 PC 归属函数必须用 nm 边界，不能靠地址差巧合（2026-12-02 §89.191）
我把崩溃 PC 减 slide 得到文件偏移 `0x64d28`，再减「我以为的」`nmb_device_open` 入口 `0x63664`
得到 `0x16c4`，于是连写两节称崩溃在 `_nmb_device_open+0x16c4`。实际 `llvm-nm -n` 显示
`_nmb_device_open` 在 `0x63170`、`completionLoop` 在 `0x64ac4`，`0x64d28` 属于后者；
`0x16c4` 纯属用错锚点的巧合。规则：(1) 任何「PC 落在哪个函数」的结论，必须先把该文件
`llvm-nm -n` 的函数边界表拉出来，用区间包含判定，不许只做一次减法；(2) 同一轮若还有
CACHESYM 栈，先看栈里有没有目标镜像地址——041541 轮 16 帧全在 QuartzCore/Metal/dispatch，
根本没有 v11 bundle，这就是「不在该函数」的独立反证；(3) 遵照 #292/#330：一个进程里
同时存在多条 C++ 异常路径时，先分清是哪条线程/哪条栈，别把主线程卡住和另一线程的 abort 合并解释。

## #336 占位 plist 必须完整：残缺 XML 会让 addon 静默不挂载（2026-12-02 sretfix 三轮）
我在 `_assemble_v11_sretfix_esp.py` 里找不到历史占位 plist 就回退成
`b'<?xml version="1.0" encoding="UTF-8"?>\n'`（39B）。结果三轮真轮 `QemuMetal=0`、`opens=0`、
guest log 空、magic=0，串口走了 16000+ 行说明 guest 启动正常——即 bundle 根本没挂载。
历史成功 addon 里的同一文件是 381B、含 `CFBundleIdentifier=org.unixnu.NativeAdrenoMetal.placeholder`
与 `CFBundlePackageType=BNDL`；内核 `native_gpu_addon_mount()` 的 union probe 要解析这些字段。
规则：(1) 任何「占位/最小」配置文件都按真实成功轮逐字节复制，禁止临时拼一个空壳；
(2) 生成 addon 后必须解包核对每个 entry 的大小与关键 key（本例加断言 `CFBundleIdentifier in data and len>100`）；
(3) `QemuMetal=0` 这类「bundle 无日志」先怀疑挂载/信任，再怀疑素材语义，别反过来归因到 stub/内核/CA。

## #335 PC 反算必须用「当轮真正加载的那个二进制」的符号表（2026-12-02 §89.191 二次纠错）
我拿原始 `bundle-v11/QemuMetal` 的 `_nmb_device_open=0x63170` 去解释 fulltrace 轮的
pc 偏移 `0x64d28`，误判它落在 `completionLoop`；而 fulltrace bundle 的 `_nmb_device_open=0x63664`、
`completionLoop=0x64fb8`，`0x64d28` 明明白白是 `nmb_device_open+0x16c4`。同一工程里
`QemuMetal` / `QemuMetal.fulltrace` / `QemuMetal.sretfix` 三个二进制函数地址不同。
规则：(1) 反算前先从当轮 `command.txt` / ESP 的 gpuaddon 确定**具体哪个二进制**在跑，
再用那个文件的 `llvm-nm -n`；(2) 直接 objdump 该偏移看段标签，不靠减法推断；
(3) 一个 serial.log 里可能有多个 signal 6，先按 pc 分组、逐条反算，别合并成一条叙事（#292/#333 同型）。

## #334 C++ mangling 不含返回类型：补 stub 必须按头文件真实返回类型守 AAPCS64（2026-12-02 §89.191）
`frontend_extra.h` 里 `MTLSizeMake`/`MTLOriginMake`/`MTLRegionMake*` 返回 24/48B 结构体，
`NSMakeRange` 返回 16B 结构体；我却把对应 6 个缺失符号全定义成 `unsigned long long` 返回。
链接器因为 C++ mangling 只看名字和参数类型而放行，运行时调用约定却完全错位：>16B 必须
sret（x0 是结果指针），16B 用 x0/x1，只有 4B 的 SwizzleChannels 用 w0。
规则：(1) 补任何符号前先读头文件原始声明，逐项确认返回类型与参数个数；(2) 返回 struct 的
helper 必须用真实 struct 类型定义，不能用 u64「凑合过 dyld」；(3) 这类错误在链接期零告警，
只能靠运行期数据面判据（magic / dev 返回值）暴露，别把 dyld 通过当成修复完成。

## #337 cross-compile bundle 的 std::mutex 在 guest 里第一次 lock 就死锁（2026-12-02 §89.196）
`QemuMetalRemote.cpp` 用 `-nostdlib -Wl,-undefined,dynamic_lookup` 编成 guest bundle 后，
`std::mutex gCallLock` 的第一次 `lock_guard` 永不返回（实测日志停在
`BK: call acquiring mutex`，host 看不到第二个 request）。同一根因让
`qemu_metal_log()` 内的 `static std::mutex` 也写不出任何日志，表现为
`logWritten=0`——很容易被误判成「backend 没执行」。
规则：(1) 诊断「函数没返回」时，先在函数第一句和锁获取前后各打一个独立标记，
不要只看函数入口/出口；(2) 在这类 guest bundle 里，`std::mutex`/`condition_variable`
不能假定可用；wire 是严格请求-应答且 host 串行时可用空锁过渡（见 `_make_v11_nomutex.py`），
但最终要确认并发路径；(3) backend 日志为空不等于 backend 没跑，先排除日志实现自身被锁住。

## #338 magic=0 先查目标进程是否起来，别当成 bundle 加载失败（2026-12-02 §89.199）
240s 轮 `magic=0x0 opens=0`、串口 `SBOTHER comm=backboardd notfound`、无任何插件日志；
我差点归因到新 bundle 坏了。但静态证据全过（未定义符号集合与成功版完全相同、签名 verified、
新 cdhash 已入 trustcache），对照历史成功轮全部是 600s——真实原因是**观察窗口不够，backboardd 还没起来**。
规则：(1) 判「bundle 是否加载」前，先在 serial.log 查目标进程（backboardd）是否已出现、
在 diag 查 metal_opens 是否已 >0；(2) 系统仍在早期启动时 `magic=0` 是「还没轮到」，
不是「加载失败」，先延长观察窗口再判；(3) 静态证据（符号/签名/trust）通过时优先怀疑时长与启动进度，
不要反过来归因到 bundle/插件损坏（#332/#333 同型）。

## #339 诊断探针本身可能是伪墙：心跳只剩 hb 1 时先查探针内 ObjC 调用（2026-12-02 §89.202）
三轮 600s 日志都只有 `hb 1` 一拍，日志停在 CADisplay 几何探针的第一个调用前。我一度把
「没有后续诊断数据」当成系统状态，实际是**探针线程在 beat 1 就死了**，后面 beat 2/4/6/8/60
的采样从未跑。规则：(1) 周期性/心跳式诊断，先核对实际拍数是否符合时长，拍数骤减到 1 就是
线程死亡信号，不是「系统安静」；(2) 日志停点若紧邻某个 ObjC selector 调用，优先怀疑该调用，
用删调用的重编版做 A/B（保留其他逻辑）；(3) 诊断代码引入的副作用要用「删掉诊断后再跑一轮」
排除，不要拿残缺诊断数据下因果结论；(4) 区分「诊断链路伪墙」与「目标系统因果墙」——
探针杀的是观察者，不是被观察对象（本例 backboardd signal 6 在 syscall499 循环，与探针无关）。

## #339 撤回（2026-12-02 §89.203）：本条为误判，保留作反面案例
我据「日志停在 d0 desc=、hb 只有 1 拍」判定 CADisplay 几何探针杀死心跳线程，裁掉后跑 600s 轮，
结果探针完整跑完、心跳仍 1 拍、calls 仍 1673——完全证伪。根因是我**混用了两个日志通道**：
window 64KB ring 的尾部是 `D newLibraryWithFile:error: #3`（无 hb/CA 行），
hb/CA/IOS 在 host.log（串口通道）。规则修正为：(1) 定位停点前先确认它在哪个通道，
用 grep 直接查该 tag 在最终日志里是否存在、是否完整；(2) 怀疑诊断副作用时，
先在同一轮里确认被怀疑的探针是否真的中断（打印是否齐全），齐全即当场证伪，不必裁代码重跑；
(3) 裁代码属于改动，必须有「裁前停点在该代码块内」的直接证据，不能靠通道混用的间接印象。

## 防错 2026-12-02：动手前必须读正文主线最新章节 + 核对内核 sha，别被文档尾部回声室骗了（§89.206）
我连续两天基于 `esp-pathprobe`（内核 6c0a529b 旧基线）做 wire 桥和探针，反复测到 `calls=1673 commits=0`，
以为这是项目瓶颈。实际文档正文 §5.19.63-89 两年前就用 gdbstub 解析并修掉了这道墙，
前沿早已到「CA→IOMFB swap 的 surface 绑定」。根因：我只看了文档尾部（正是我自己追加的 §89.19x，
形成回声室），没读正文主线最新章节。规则：(1) 任何新一轮开始前，先 `grep 章节标题 | tail` 找到正文
主线最新章节号并读它，确认当前公认断点；(2) 核对当前要用的 ESP 内核 sha256 与文档最新修复内核
是否一致——旧基线测出的现象不能当项目当前状态；(3) 若结论与文档正文冲突，先怀疑自己用错基线，
不要用旧基线的重复测量去「推翻」正文；(4) 文档尾部若都是自己近期追加的内容，警惕回声室，
回到正文中段找主线。


### 对上述 2026-12-02 防错条的纠正（§89.207）
那条规则里「本轮用错基线、重复劳动」的定性是错的。真相：文档存在**两条并行轨道**——
§5.19.x（历史，新内核，已推到 surface/IOMFB/驱动搬运全通、只差 guest 真渲染）与
§89.17x+（今天，旧内核 6c0a529b pathprobe，故意选的对照基准，做 v11 wire 后端/桥）。
旧内核是 §89.181 为定位 bundle 问题而有意保持的同一对照，不是误用。
规则修正为：(1) 读到冲突结论时，先判断是不是**不同轨道/不同插件组合**的语境差异，
而不是急着定性谁错；(2) 核对记录的**日期**——今天新追加的章节和数月前的历史章节
可能描述不同实验；(3) 旧基线若是刻意对照（如同一内核做 A/B），不要当成错误。


## #340 探针缺少某机制时，该机制的阴性结果不是路径结论（2026-12-02 §89.210）
用 `probe_wire11_with_clients.py`（600s、无 --fix-latch/profile/admission）测 m19bridge，
QM_STATS `commits=0 draws=0`，我一度判「wire 桥回归、CA 不走 display pass」。
真相：有效轮 §89.144 用 `_probe_ca_gate.py --profile h1a8trace --fix-latch --wait 1700`，
`--fix-latch` 是在 pred_entry 经 gdbstub 把 `[display+0x6bee]` 置 1 的运行时补丁（§4283 未固化），
没有它 CA 根本进不了 commit；600s 也短于有效轮 commit 发生的 1000s 之后。`commits=0` 是探针能力缺失的预期结果。
同一轮我还把 backboardd signal 6 当成 commits=0 的因果——这正是 §89.202 已裁决否证的推断（abort 现场是正常阻塞 receive），
属于重犯。规则：(1) 拿阴性结果下路径结论前，先逐项对齐「有效轮的全部 CLI 参数/机制」与「本轮实际参数」，
缺任何机制则结果只判该探针，不判路径；(2) 跨探针对比先看 help/源码里的机制清单，不只看 ESP/插件；
(3) 已裁决否证的因果不要在后续轮次换个说法重新采用；(4) 判据必须在启动前按有效轮参数写死，
避免事后找补。


## #341 派生插件必须核对模板代次：旧 obs 的 contents 返回 NULL 砍断 CA（2026-12-02 §89.211）
m19bridge 从旧 qemu_metal_m19_obs.m 派生，漏了有效轮 surfdump 里的 -[QemuMetalBuffer contents]
真实 backing（mach_vm_allocate -> _store），仍返回 NULL。CA display pass 在 setFragmentBuffer 后
经 contents 写 staging uniform，拿到 NULL 后停止编码：guest log 精确停在 B contents/B length，
calls=1673 commits=0（有效轮 1745/2），host 无 op 22。定位花了两轮 600s+1700s，
因为先误判为探针缺 fix-latch（#340）和 backboardd abort（§89.202 已否证）。
规则：(1) 从模板派生插件做单变量实验前，先 diff -u 有效轮插件 本轮插件 | wc -l 和
grep 关键修复点（至少 contents/_store/supportsFamily/replaceRegion），确认没有无意回退到旧代次；
(2) 阴性结果先找 guest log 的最后一行 selector，它比 QM_STATS 计数器更早、更精确地指向断裂点；
(3) 对照轮必须只换目标变量——插件代次差异不是目标变量时必须先补齐。


## #342 早期 t<600 的 sb/hits/metal 状态不能预判终态 commits（2026-12-02 §89.211-212 期间）
修复轮 t=400 起 `sb=True`，我一度当作「contents 修复让 SpringBoard 存活、CA 不再断裂」的正面早期信号。
同时间点对比证伪：旧的无修复对照轮 200630 在 t=300 起**同样** `sb=True` 且持续到 t=490，
它的 `sb=False` 是后期才翻转；`hits=0` 在两轮 t<600 也完全相同（有效轮 hits 到 t≈790 才起跳）。
规则：(1) ca_gate 早期 phase 行的 sb/hits/metal/procs 是启动进度指标，不是 commit 因果，
判据只在终态看 `commits`/host op 22/guest log 尾；(2) 拿早期状态做"修复生效"解读前，
必须先对同探针、同 profile 的旧轮做**同 t 值**逐项对比，不同就算不上信号；(3) 这与 §89.202
（backboardd abort 不是 commits 因果）属同类错误——把旁证当因果，务必先对照再下结论。


## #343 selector 覆盖必须按运行时实证的最后一行，不能只按模板注释的"已知列表"（2026-12-02 §89.213）
storefix 轮 contents 修复生效、draw=2，但 commits 仍 0：guest log 显示 CA 走的是
`commitAndWaitUntilSubmitted #1/#2`，而模板/有效轮插件只覆盖了 `commitAndContinue` 和
`commitAndWaitUntilCompleted`（两者 `[self commit]`）。源码注释明明写着「CA submits through split forms,
not -commit」，却漏了这一个 split form；`!` tag 零次、wire COMMIT 从未发出。
有效轮 surfdump 也缺这个 selector（commits=2 来自另外两条路径），所以这不是回归而是共有覆盖缺口。
规则：(1) 判断"提交/呈现类"是否发生时，先 grep guest log 的**实际 selector 名**，
再逐字对照插件实现清单（`grep -n "^- (void)<name>"`），不要相信注释里的枚举；
(2) ObjC 站插件对 CA 的 selector 覆盖要做"运行时出现集合 vs 已实现集合"的差集检查，
差集里的每个 selector 都要么实现要么证实不走；(3) 一个 bug 修完后重跑，阴性结果要用新的最后一行 selector
重新定位，不能沿用上一个根因解释——本轮 contents 修好后真正的墙换成了 commit selector。


## #344 原地覆盖型计数器（QM_STATS）在多实例下会假阴性，commit 要认 append-only 双源（2026-12-02 §89.214）
commitwait 轮 QM_STATS 读 `commits=0 draws=0 textures=32`，但 host op 有 `op 22 COMMIT ×1`、
guest log 有 `! commit n=1 passes=28`——后者才是真 commit。根因：QM_STATS 是 `publish()` 对
`gSlot+0x11000` 原地覆盖，backboardd 双实例（pid57 完成 commit、pid115 respawn 重新建资源）里
后者的 publish() 把计数覆盖成自己的小值，冲掉了前者的 commit。
规则：(1) 判「某事件是否发生」优先用 append-only 源（host 独立计数、guest log ring），
原地覆盖的快照计数器只反映**最后一个写入实例**，多实例下不可用来判历史事件；
(2) 计数器与日志矛盾时，先看是否多实例（同一 bundle 被多个 pid 加载 / respawn），
不要急着判「事件没发生」；(3) 判据里的计数器口径要在发现覆盖机制后立即修正并留痕，
说明为何不是事后找补（本轮有 host+guest 两个独立源印证）。


## #345 半截桥接比空命令流更糟；ivar 不能用 ObjC property 反射读（2026-12-02 §89.224-226）
- 真轮 221040 证实 guest encoder selector 全空壳 → `COMMIT bytes=0`。我一度要补 encoder 桥，
  写出半截补丁（用 `field(obj,"_wire")` 读 C++ ivar），当场发现两个致命错误并删除：
  ① `_wire` 是 `@public` C++ ivar，不是 ObjC property；`field()` 走 `objc_msgSend`，
     对不响应的 selector 返回 0 → 会产生「命令流非空但全是空 handle」的静默假阳性，比空流更有害。
     正确写法是强转具体类指针直接读：`((QemuMetalBuffer *)buf)->_wire`。
  ② clearColor(float[4])/CGRect/MTLViewport 是结构体，`field()` 只读 NSUInteger，取不到真值。
- 规则：(1) 跨层桥接必须一次做对「创建↔bind↔draw↔end↔commit」全链；时间不够时停在编译验证，
  不重签、不跑 1700s，避免半截产生假阳性或引入回归（重蹈 #341/§89.211）；
  (2) 读 ivar 与读 property 是两条路：ivar 直接强转指针读，property 才用 `objectField`；
  (3) 离线验证判据必须检查**最终像素字节**（`nz>0`），不能只看 status=4——
  本窗口 `_verify_host_render.py` 旧版用 load=1(Load) 且判据不查像素，
  把「无像素」误记为「已验证真像素」，直到改成 load=2(Clear)+nz>0 才坐实（§89.223）。

## #346 跨层「偏移」和「FC 类型」必须按真实 ABI 对账，不能按离线构造的约定想当然（2026-12-02 §89.230）
- 偏移：guest remote 的 wire 偏移是**绝对窗口偏移**（`gFree[QM_HEAP]` + `gWindow+offset`），
  host v4 当成相对 heap 又加一次 `QM_HEAP` → 第一次真实 `COMMIT bytes=32` 报 `bad command length`。
  规则：改 host 解码前先读 guest 分配器/`at()`/`Staging::data()` 的真实定义，
  不要只信自己写的离线 verifier（后者用相对偏移，所以一直「通过」）。
- FC：name-based、type=0 的特化能返回 function handle，但 pipeline 编译会报
  `FunctionConstantType index 5`；必须给**数值 index + 真 MTLDataType**（49 UChar / 53 Bool）
  并用 `*_zero_rest` 补齐未声明常量。handle 非空 ≠ pipeline 可用。
- 规则：跨 ABI 的「句柄有效」分三级：对象 handle 非空、状态创建成功、真绘制产出非黑像素；
  只在第三级才允许说链路通。离线 verifier 若与 guest 构造约定不同，必须同步修正并重跑。

## #347 wire buffer 外部指针必须用 no_copy；`T surf` ≠ draw attachment（2026-12-02 §89.232）
- `nmb_buffer_new(dev,len,opt,bytes)` 的第 4 参数只是**一次性初始内容**（memcpy 进 heap），
  `buffer->guest=NULL` → commit 后无 copyOut，IOSurface/scanout 永远拿不到渲染结果。
  要回写外部内存必须 `nmb_buffer_new_no_copy(dev, ptr, len, opt)`：它设 `guest=ptr`，
  且 `textureOnBuffer()` 把该 buffer 记为 `texture->import`。
- ObjC 替身里访问自定义类 ivar 前必须确认 `@interface` 已出现；只有 `@class` 时编译报
  `incomplete definition`。解法：前置 prototype，函数定义放到 `@implementation` 之前。
- 日志里出现 `T surf` 只证明 surface texture 被创建，**不等于** draw attachment 就是它。
  必须核对 render pass 的 attachment 与 surface 是不是同一张纹理。v5 实测证据：
  pass1-4 = `776x24` op5 texture，surface = `800x600`，二者不同。

## #348 观测/桥接盲点会让「无证据」被误读成「无行为」（2026-12-02 §89.233）
- 日志上限（如 `gPassLogged < 16`）截掉的部分不能当成没发生；v5 的 16 条 pass 全是
  776x24，但第 17+ pass 可能才是用 800x600 surface 的 composite。
- 空桥接（blitCommandEncoder 只 logSel、不编码 QC）会让 CA 的合成步骤被静默丢弃；
  未覆盖的 selector（dispatchThreadsPerTile 等）同理。判断"链路走到哪"前，先确认
  该 selector 真的有 wire 编码，而不是只有一行日志。
- copyback 有严格前提：host 只在 attachment 命中 op6-登记 surfaces 时才回写像素。
  op5 普通 texture 即使 draw 成功也不会 copyback。要多源交叉验证：host copyback 行 +
  guest `use()->writes->copyOut` + 帧哈希，缺一不可。

## #349 blit 路径是双端空壳（2026-12-03，待 v0H39i 验证优先级）
- guest 桥 `blitCommandEncoder` 只返回空壳 QemuMetalBlitEncoder，从不调 nmb_blit_encoder_new；
  `copyFromTexture`/`generateMipmaps` selector 完全没桥接。CA 真轮确实发了 3x copyFromTexture + 1x generateMipmaps。
- host `case QC_COPY_TEXTURE`/`BUFFER_TO_TEXTURE`/`GENERATE_MIPMAPS` 全是空 break，
  但 libadreno 有 7 个真 nmb_blit_* API（含已声明的 nmb_blit_copy_texture）。
- 16 个 render pass 目标全是 776x24，800x600 surface 在 draw 之后创建 → 中间纹理到 surface 的搬运疑似靠 blit。
- 判据：若 v0H39i 的 P1(pipeline)=OK 但 P2(copyback)=NO，则 blit 桥为首要修复项；
  备选实现：QemuMetalBlitEncoder 加 _wire=nmb_blit_encoder_new(cmdBuf->_wire)，
  copyFromTexture → nmb_blit_copy_texture，host case QC_COPY_TEXTURE 补真调用。

## #350 surface import 失败点诊断法（2026-12-03）
- surface3 真轮 `T surf`=1 但 `T: wire surf`=0，说明 wireSurfaceTexture 静默失败，
  surface 仍走 op5 → host 无 surface 登记 → copyback=0（即使 pipeline 103 条全成功）。
- surface4 桥给每个 return 加了 `T: ws fail N` 日志（N=0 args/1 dlopen/2 dlsym/3 lookup/
  4 geom/5 buf/6 tex）。下一轮 host.log 直接定位失败点，不要猜。
- 预判修复：fail1→换 dlopen 路径(/usr/lib/libIOSurface.dylib)；fail3→surface ID 无效或权限，
  改从 texture backing 直接取；fail5/6→查 host nmb last error。
- 单变量纪律：surface4 相对 surface3 只换 bundle CDHash(3b323d3b)，内核逐字节一致(ba3cd719)。

### #350 补充：T surf 值不是典型 IOSurface ID
- 历史四轮 T surf unsigned：24637968 / 22540832 / 20376064 / 131550368，每轮随机、
  量级 0x1800000~0x7D80000。IOSurfaceID 通常是小整数，这些更像对象指针低32位或 kernel handle。
- 若 surface4 日志是 `fail 3 lookup`，说明把该值当 IOSurfaceID 查是错的；需改从 texture
  的 backing/已知 surface 拿内存，而不是 IOSurfaceLookup(unsigned)。

### #350 补充：surface import 指针修复执行顺序（已离线编译验证）
- `_fix_surface_import_ptr.py` 改的是**真正的构建源** `plugin/qemu_metal_m19_obs.m`（不是
  `qemu_metal_m19.m` 副本！build 脚本 SRC=m19_obs.m）+ `_encoder_bridge_transform.py`。
- 离线副本测试：所有断言通过、py_compile OK、完整 build `compile rc=0 / link rc=0`
  （签名脚本因临时目录缺文件失败，无关）。
- 执行顺序（surface4 证实 fail 3 后）：①应用修复 ②_build_m19_wire_bridge.py 重编签名→新CDHash
  ③组装 surface5 ESP ④预检内核逐字节一致+CDHash入trustcache ⑤跑 surface5 真轮(host v7)。
- 判据：surface5 应出现 `T: wire surf ptr=0x... base=0x... -> OK` + host `[render] copyback nz>0` +
  frame_count/swap 非零且 screen 非黑（screen 抓帧仍待解决）。


## #351 READ_FAIL 不是零：判据脚本必须区分 NO 与 UNKNOWN（2026-12-03 §89.242）
- surface4 的 `native_legacy_swap_accepted_count="READ_FAIL"` 会让 `int()` 直接抛
  ValueError，历史脚本崩掉；更危险的是把它当 0 判「没 swap」。
- 修复：`_round_verdict.py` 用 `as_int()`，无法转整数时 P3=UNKNOWN， verdict 永不因
  UNKNOWN 变成 VICTORY；同时别把 QMP 读失败写成「零帧」证据。
- 与此相对，`frame_count=2` / `transfer_bytes=1920000` 是明确非零计数，但仍是黑帧候选，
  必须配合 host `copyback nz>0` 才能宣称非黑像素。

## #352 surface4 实证：诊断日志要看对文件（2026-12-03 §89.242）
- guest 的 `T:`/`T surf`/`W pipe` 诊断行被混进 **host.log**，不要只在 serial.log 里 grep；
  surface4 的 `T: ws fail 3 lookup` 就在 host.log 第 516 行。
- `iosurface:(unsigned)` 截断的是 64 位对象指针（0x101248fb0→0x1248fb0），呈现为看似
  随机的千万级整数；不要用「不像 surface ID」当作结论，直接按指针处理。
- 修复顺序：先改 selector 签名（`id`），再改 `wireSurfaceTexture` 接收 id+base+row+alloc；
  两处必须同步，否则 transform 的字符串断言会在构建时失败（这是好事）。


## #353 RowPitch 错误要同时看「描述子格式」和「真实 surface 几何」（2026-12-03 §89.243）
- `T: ws fail 6 tex` 不等于 buffer 分配失败；要看紧邻的 host op6 错误行。
  surface5 是 `BufferTexture(RowPitch { bytes_per_row: 832, row_bytes: 6400 })`：
  `bytes_per_row` 来自 IOSurface，`row_bytes` 来自 Metal 描述子格式 × 宽度。
- 552(BGRA10_XR) 在 host 运行时是 **8B/texel**；内核实际 display surface 是
  BGRA8/4B、row=3200。`IOSurfaceGetBytesPerRow` 报 832 是另一套几何，不能直接喂 host。
- 修法不是把 832 硬放大到 6400（那会让 guest copyOut 写 3.84MB 进 1.92MB surface），
  而是把 pipeline 与 texture 的格式一起翻译到真实内存布局 80(BGRA8Unorm)，
  并用 `width*4` 推 row。这是格式适配，不是伪造像素。
- 日志分层：guest 的 `T:` 行混在 host.log 里；host 的 `[render] op N ... status=-1 ...`
  紧跟其后。两者必须成对读，单看 guest 只知道「fail 6」，不知道为什么。


## #354 非零字节 ≠ 非黑像素；alpha 会让 nz 判据假阳性（2026-12-03 §89.245）
- BGRA 不透明黑 `ff 00 00 00`：每 4 字节里 alpha 恒非零，4096 字节必有 1024 个非零。
  `copyback nz=1024` 是黑帧的典型特征，不是胜利。
- 判据必须按像素看 RGB：`nzrgb`（host v9）；旧日志只有 `nz` 时标 LEGACY/UNKNOWN，
  绝不能当 P2=OK。离线 clear-color 验证要用 `nzrgb>0`。
- 交叉验证：直接 mmap `shared.bin` 的 copyback 区域，按 4 字节采样算 distinct/nonblack，
  比日志计数更硬。surface6 的 300 个采样像素全 `0xff000000`。

## #355 guest -contents 的独立 backing 必须同步进 wire heap（2026-12-03 §89.245）
- `QemuMetalBuffer->_store` 是 `mach_vm_allocate` 的真实可写内存，CA 往它写顶点/索引/
  片元暂存数据；`nmb_buffer_new` 建的是 wire heap 里的另一块，默认全零。
- 只在 `contents` 分配 backing 不够；必须在 `setVertexBuffer:`/`setFragmentBuffer:`/
  `drawIndexed` 绑定前 `nmb_buffer_contents(_wire)` 取 wire 地址并 memcpy。
- 判据：host 命令流里三个 QC_BUFFER 指向的窗口偏移若全零，说明同步缺失，
  不是 shader 或 pipeline 的问题。先查输入数据，再查渲染。


## #356 通路打通 ≠ 有画面：先看 CA 提交的 clear/输入，再看后端（2026-12-03 §89.246）
- surface8 已完成 guest buffer→wire heap 同步、surface op6 登记、host 真渲染、
  RGB copyback、guest copyOut、IOMFB swap。三项里 P1/P3 为真，P2 仍 NO，
  因为 **CA 的 pass 自己就是 `clear=(0,0,0,1)`、64x64、无 texture 绑定**。
- 离线回放真实 wire 命令流可区分「后端渲染错」和「CA 输入本来黑」：
  同一 host/真实 metallib/真实 buffer 重放仍 `nzrgb=0` → 后端如实执行。
- 真正内容路径是 `setTileTexture`/`dispatchThreadsPerTile`/`copyFromTexture`，
  当前都是 `G` 兜底仅记 selector；display 收尾 draw 没有它们的输出。
- 禁止把 clearColor 改成红色、灌 atlas 内容或自绘色块来「证明出帧」；
  那只是离线执行链探针（§89.151 draw3），不是 CA 画面。


## #357 ObjC 方法必须落在 @implementation 内；tile 命令不能直接塞给 render encoder（2026-12-03 §89.247）
- 字面错误 `missing context for method declaration` 只有一个意思：方法写在
  `@interface ... @end` 与 `@implementation ...` 之间。不要去改 clang 参数。
- guest 的 `nmb_compute_dispatch` / `nmb_compute_set_pipeline` 确实会发
  `QC_DISPATCH` / `QC_COMPUTE_PIPELINE`，但 host 必须能执行；v10 只加 host case
  不够，因为 encoder-kind 仍是 render。
- metal2vulkan 明令：一个 command buffer 有 encoder open 时拒绝再开 encoder。
  所以 tile 桥不能「同时持有 render + compute encoder」。
- 正解（host v11）：按 wire 顺序临时切换：stage0 绑定/QC_COMPUTE_PIPELINE/
  QC_DISPATCH → render 先 end，再开 compute；render pipeline/draw 等 → compute 先
  end，再用保存的 pass descriptor 重开 render。全程单 encoder open。
- 判据：host.log 出现 `TILEENC render->compute` / `TILEENC compute->render`，
  且 commit 不报 `pipeline outside compute encoder`；否则是 encoder 错配，不是像素问题。


## #358 tile shader 不是 compute shader：必须保留 tile attachments（2026-12-03 §89.248）
- `newRenderPipelineStateWithTileDescriptor` 被接成 `nmb_compute_pipeline_new`
  时，host 报 `Compile(NeedsInput(TileAttachments))`，pipeline handle=0；
  再怎么改 QC_DISPATCH 都不会有真内容。
- 正解是 `Device::new_tile_render_pipeline_state`，并把 CA descriptor 的
  8 个 color format 原样传给 compile；不能剥 attachment、不能换 blit shader。
- guest tile descriptor 用 op13 topology sentinel `TILE`；stage3 绑定 tile
  texture/bytes；绑定 kind-17 tile pipeline 后的 QC_DISPATCH 走
  `dispatchThreadsPerTile`，仍在 render encoder 内，不开第二个 encoder。
- 上线前必须离线跑 `_verify_tile_pipeline_v12.py`，看到
  `TILE_PIPELINE -> OK` 再开 28 分钟真轮。
- 另一个格式坑：`550 = RGB10A8_2P_XR10` 也无 TileShading lowering，
  与 552 一样翻成 BGRA8Unorm(80) 才能编译（surface11）。


## #359 endEncoding 后 selector 还在来：别把 `_wire` 永久清空就算完（2026-12-03 §89.249）
- guest 日志顺序可能是 `endEncoding #3` 之后才 `setRenderPipelineState` /
  `setTileTexture` / `dispatchThreadsPerTile`；transform 的 endEncoding 会把
  `_wire` 置 0，于是 tile 方法全部静默 return。
- 判据：host.log 有 `TILE_PIPELINE -> OK` 却没有 `TILEBIND` / `TILEDISPATCH`，
  先查 guest selector 时间线，不要先怀疑 host pipeline。
- 正解：encoder 记住 `_cbWire` 与 pass descriptor，tile 选择器前按需重开
  render encoder，dispatch 后立即 `nmb_encoder_end` 并清空；全程单 encoder open。


## #360 selector 日志的 `#N` 不是对象编号（2026-12-03 §89.251）
- `logSel()` 的 `#N` 只表示该 selector 第 N 次被调用。不要用它推断哪个
  commandBuffer/encoder 被提交，尤其不要因为 `Q newCommandBuffer #2` 出现在
  `commitAndWaitUntilSubmitted #1` 前面就断言提交的是 CB#2。
- host 的 `COMMIT cb=N` 是 guest wire commandBuffer handle，不是 commit 序号。
- 判定对象归属必须显式打印 receiver 指针、wire handle 和 encoder 的 `_cbWire`。
- surface12 就是这种纯诊断包；运行中只作证据采集，不得把“强制 commit”
  或任何 clear-color 改动当成原生胜利。


## #361 tile 链要看 guest stub 限制和 host 分支顺序（2026-12-03 §89.252）
- tile stage 是 3。guest `nmb_encoder_set_bytes/_texture` 若仍拒绝 `stage>2`，
  日志里再多的 `setTileTexture` selector 也不会变成 QC_BYTES/QC_TEXTURE。
- host `QC_DISPATCH` 不能先 `switchToTile()` 再判断 tile pipeline；那会让
  `dispatch_threads_per_tile` 分支永远不可达。tile pipeline 绑在 render encoder，
  必须在同一 encoder 上 dispatch。
- `logSel()` 每个 selector 最多记 3 次；`C renderCommandEncoder #4+` 和
  `E endEncoding #4+` 不会出现。跨 CB 归属必须用无条件 `logLine()`。
- `COMMIT cb=N` 是 guest `gLastCommitted` 的 commit 序号，不是 CB 句柄。
- 修复后仍只认 `nzrgb>0` + 真 CA 命令；v13 离线 tile pipeline OK 不等于真轮出像素。


## #360 黑帧取证：先解提交流再谈 FC / tile（2026-12-03）
- 判 display draw 是否有图像输入，直接解析被提交 QC 流里的 QC_TEXTURE/QC_BYTES 数量，
  不要只看 pipeline handle、function name 或 FC 配方。
- surface14 证据：QC3/QC16/QC9×3/QC26/QC6，0 texture；a0=295 SURF；pass 64×64。
  cpf/spc 都已补 numeric FC，不能再说"FC 缺失"。
- fragment uniform 38B 非零 ≠ 图像配置：只有 viewport/缩放参数，无纹理索引/采样器/矩阵。
- "前 128 字节全零"是不完整描述；非零区在 0xe0–0x1f8，必须全 buffer 扫描后再下判词。
- 当前构建源缺 `copyFromTexture:` 实现 → G 兜底只记日志不写 wire；历史版本有桥接。
  不要把日志里出现 selector 当成"真 host 执行了"。


## #362 符号化与因果判读的两个坑（2026-12-03 §89.259）
- `ipsw dyld a2f/disass` 要喂 **unslid 地址 = pc - slide**。直接喂 CACHESYM 的 raw pc
  会解出完全无关的函数（FigWiredMemory、VNImageAnalyzer 等），进而误判"cache 不匹配"。
  判据：符号化结果的 dylib 必须与 CACHESYM 同一行的模块标注一致；不一致先怀疑地址换算。
- `ipsw dyld disass --demangle` 会触发全量 ObjC 解析并 OOM；用 `--quiet` 绕开 markup。
- 时间相邻 ≠ 因果：`request_power_change` 只有一次紧邻 backboardd abort，
  另两次不紧邻。不要据此把 abort 归因于 display power change。
- backboardd signal 6 的栈 f9 = `CA::WindowServer::IOMFBServer::thread_body`；
  这是 IOMFB server 线程，定位根因时优先查它，而不是笼统写"QuartzCore 异常"。


## #363 __TEXT_STUBS 跳板要手工解码（2026-12-03 §89.260）
- `ipsw dyld a2s` 对 stub island 只返回 `?`；不要据此说"符号不可解析"。
- stub 是 12 字节 `adrp / add / br`：目标 = sign_extend_21(adrp imm)<<12 + add imm12。
  adrp 立即数是**有符号 21 位**，漏掉符号扩展会算出 0x387f... 这种错误高位地址。
- surface14 的 `bl 0x18da7e9d0` 解码后是 `_CFRunLoopRun`，与栈帧 f7/f8 完全一致。
- 符号化结果必须与栈帧模块自洽后才下结论；不自洽先查地址换算，不要宣称工具不匹配。


## #364 异常 reason 不要从寄存器/字符串猜（2026-12-03 §89.261）
- FAULTRGS 的 x1/x3 常常是代码地址或对象指针，不一定是字符串。先用 Mach-O 段表把
  虚拟地址换成文件偏移、读字节确认可打印，再谈"reason"。
- dyld cache 里搜到错误字符串 ≠ 调用点引用。必须反汇编确认 xref 才能归因。
- `DYLD_INSERT_LIBRARIES` 对平台二进制无效（历史多轮实证）；QemuMetal 替身靠内核 addon
  注入，新增 hook 必须改 bundle 整条链路。


## #365 因果链必须有"无因有果"反证：SpringBoard 被杀不等于黑帧（2026-12-03 §89.262）
- 把 A→B 写成因果前，先在历史轮次里找"A 不发生但 B 仍发生"的反例。
- 本例：surface8 的 024343/032758/040750 三轮 SB 未被杀（`EXITPROBE SpringBoard`=0），
  仍有 `PASS 64x64` + `nzrgb=0` 黑帧 → "SB 被杀→黑帧"被否证，只能降级为伴随现象。
- backboardd signal 6 在 80+ 轮里普遍出现（多数 1–3 次），同样不能区分出帧与否。
  普遍存在的扰动不构成某一结果的解释。
- 写栈帧函数名必须以 a2f 实际输出为准：f1=`__aligned_malloc_with_fallbackEm`、
  f3=无符号；当时写的 `__cxa_throw` / `objc_exception_throw` 是脑补，已撤回。
- 同一现象在不同阶段可由不同缺陷造成：surface10/11 的 TILEBIND=0 是 stage3 被拒，
  surface14 的是 CB#1 未提交。不得用后一阶段的原因否定前一阶段。
- 防错清单编号曾重复 #360（CB 编号条 / 黑帧取证条），本次新增条目顺延为 #365。


## #366 日志 tag 不是语义证据；计数范围要看代码（2026-12-03 §89.263）
- `nzrgb` 只扫前 4096B（1024 texel），不是整幅 surface。说"全黑"必须限定到被扫范围。
- `G`/`B` 等 tag 只标记日志来源的类别，已实现的 tile 方法也用 `G`；
  判断是否真桥接必须 grep selector 名 + 看实现，不能按 tag 猜。
- `logSel` 每 selector 3 次上限只作用于 `logSel` 自身；独立 `logLine` 不受限。
  先确认日志是哪个函数打的，再推断"是否截断"。
- 文档注释会过时，判据以代码行为准（判据脚本已用 nzrgb，注释仍写 nz）。
- CB#1 无提交已四路确认：commit 四个 selector 全覆盖、区间零命中、enqueue 属 CB#2、
  唯一 commit recv 是 CB#2。


## #367 日志环形缓冲不等于单进程：先证日志归属再谈跨对象时序（2026-12-03 §89.264）
- "CB#1 先建、CB#2 后提交"的时序只在**同一日志来自同一进程**时才有因果意义。
- 替身的 gSlot/gSel/gCalls 是进程内静态全局，多进程各映射各的 slot；
  host --slot 只服务一个窗口，但内核未打印 slot→pid 映射，无法从日志反推。
- heartbeat 也是独立证据源：若两路日志都 0 命中，说明没有第二时间线可交叉验证。
- 没有 pid/tid 诊断之前，不把跨 CB 的行为解释为同一渲染事务的因果；
  只能陈述"被提交流里有什么、没什么"。
- 补 pid/tid 是纯诊断改动，不得随带改 commit/clear/texture 内容。


## #368 pid/tid 诊断：同进程不等于同线程（2026-12-03 §89.265）
- surface15 实测 CB#1 与 CB#2 均 `pid=57`，§89.264 的"日志跨进程"地基疑虑被否证。
- 但 tilebind/tiledispatch 在 `tid=0x205030d40`，唯一 commit 在 `tid=0x16ffd1000`；
  同一进程内不同 pthread，不能把两段写成同一线程的连续调用链。
- `pthread_self()` 是 opaque thread id，不等于内核线程名；未做映射前，不得把某个 tid
  指认为 IOMFBServer 线程，也不得恢复"IOMFBServer abort 导致 CB#1 未提交"的因果判词。
- 纯诊断改动只能加日志字段；commit/clear/texture/tile 内容一律不动，否则诊断轮失去对照价值。
- surface15 判据 P3=0/0 与 surface14 的 2/2 不同；不能当胜利，也不能单凭一轮差异宣称回归。


## #369 站点标签要用 a2f 正名；w28 分支不能等于纹理绑定（2026-12-03 §89.266）
- `nu_build_update` 是历史 site 名，真实函数是 `CA::OGL::Renderer::render(...)`，
  被调 `0x189440900` 是 `CA::OGL::prepare_layers`，不是 "build update"。
- `w28_taken` 表示 `tbz w28,#0` 成立，路径跳过 `Context::push_surface` 与
  `emit_combine`，直接 `render_layers`；不要把它写成「纹理已被绑定」。
- 单个断点命中与最终 commit 之间没有 per-frame 对齐前，只能说机制相容，
  不能说因果定案。
- 判断分支语义要看 unslid 反汇编 + a2f 符号化，不能照探针作者当初的注释照抄。


## #370 w28 是三段合成，别把单一寄存器当最终 flag（2026-12-03 §89.267）
- 初始 `x28` 来自入口虚调用（`nu_after_blr`）；中段 `x25=x28` 只在
  `[[x19+8]+0x1c8]!=0` 时发生；末段 `[Renderer+0x320] bit1` 决定 OR 是否执行。
- `nu_tail_b0` 的 `x8=0x1c` 可能是 flags，也可能是被复用寄存器，不能单凭一个值断言 bit1。
- 要定案 `w28=0` 来源，必须加 `0x18953e948` / `0x18953e9b0` / `0x18953e958` 断点；
  不能靠脑补 vtable slot 语义，也不能把「机制相容」升级成「因果已证」。


## #371 两条路径都写 x25，别用 x25 非零反推分支（2026-12-03 §89.268）
- `0x18953e938 cbz x8,0x18953e9a0` 的 taken/fallthrough 两条路径分别有
  `mov x25,x28`（`0x18953e93c` / `0x18953e9a0`）；`x25` 非零不证明走了非零分支。
- surface16 直接证据：`w28_cond_cbz` 未命中 ⇒ `[[x19+8]+0x1c8]==0` ⇒
  `0x18953e9a4 mov w28,#0`；`w28_flag_gate` 命中 `x8=0x1c bit1=0` ⇒ OR 跳过。
- 断点「未命中」只有在确认站点已安装（本轮 `173/173 OK`）时才可作为分支证据。
- 机制闭合 ≠ 因果定案；没有 per-frame 对齐前不得把 w28 路径写成黑帧原因。


## #372 `Update+0x1c8` 是 vector begin，别拿它当任意 flag（2026-12-03 §89.269）
- `0x18951f790 ldp x8,x9,[Update+0x1c8]` + `cmp` + `b.eq` 证明
  `+0x1c8`/`+0x1d0` 是一对 begin/end 指针；`Renderer::render` 只测 begin 是否为空。
- 「begin==0 ⇒ w28=0」已由 surface16 `w28_cond_cbz` 未命中支撑，但
  「谁该填充 vector」未定案；不要脑补成 layer 不存在或 SpringBoard 未绘制。
- 在 commit_transaction 内看到的 `str xzr,[x19,#0x1c8]` 属于
  `CA::Transaction::get_value` 的输出缓冲，不是 Update vector，别串错对象。


## #373 `upd_ctor_done` 的 E14 是探针 bug，`m` packet 字节序别搞反（2026-12-03 §89.270）
- 就地构造的 Update：`0x18951e3a4 add x0,x19,#0x3d0`，
  `upd_ctor_done` 处 `x0` 才是对象地址；`[x19+0x3d0]` 是对象首字段(vtable)，
  再解引用一次会得到 0xa0451f7001000000 这种垃圾，读 E14 不是「内存不可读」。
- gdb `m` 包返回 raw 十六进制字节串（小端序）。`int(raw,16)` 按大端解释
  会把 `10 00 08 00` 读成 0x10000800，正确小端值是 0x00080010。
  全零字段（如 b1c8/b1d0）不受影响，非全零字段必须标端序。
- surface17 的 `upd_ctor_done` 那行 `upd_mem` 全部作废，不能写进结论；
  有效数据是 `nu_entry` 的 b1c8/b1d0 全零。
- 同一 Update 指针（0x1701f4290）只能串起 CA 侧 `ctor→nextupd→render→w28`，
  host.log 无 t 锚时不要跨成「就是那个 COMMIT」。


## #374 同一个 `+0x1d0` 在不同基址寄存器上不是同一个字段（2026-12-03 §89.271）
- `0x18951f790 ldp x8,x9,[x27,#0x1c8]` 的 x27 是 Update；
  `0x18951f390/f3b0/f43c str xzr,[x19,#0x1d0]` 的 x19 是 Context。
  只按偏移数字比对会串错对象，必须先定基址寄存器语义。
- `0x18951ea94 str x25,[x24,#0x1d0]` 的 x24 身份未证，不能写成「Update end 写入」。
- `CA::Context::commit_transaction` 里 `+0x1c8` 是 `CA::Transaction::get_value`
  的输出参数，不是 Update vector。


## #375 CB#1 有真渲染但没 commit，别只盯 CB#2 的空 pass（2026-12-03 §89.272）
- surface17 host.log：16 条 776x24 P pass 全在 CB#1(obj=0x1010462d0)，
  最后一次是 tiledispatch(line 689)，之后零引用；无 commit/enqueue/present。
- 唯一 commit 是另一线程 tid=0x1701fb000 新建的 CB#2，内容 64x64 clear 黑、0 texture。
- 旧因果（SpringBoard 被杀 / main display 缺失 / SECURITY_POLICY）本轮计数为 0，
  不得再套用；每轮都要重新按 serial.log 实测。
- 同进程不同线程的 CB#1/CB#2，没有 per-frame 对齐前不要写成同一事务。


## #376 `P pass` 是 guest encoder 日志且有 16 条上限，别当 host 执行证据（2026-12-03 §89.273）
- `P pass` 出自 `qemu_metal_m19_obs.m:2807 renderCommandEncoderWithDescriptor:`，
  `gPassLogged < 16` 封顶；恰好 16 条只说明打到上限，不代表 pass 总数或归属。
- host 真正执行/commit 的 pass 以 `[render] PASS` 为准；surface17 只有 1 条
  `[render] PASS 64x64`，对应唯一 `COMMIT draws=1 passes=1`。
- `T tilebind` / `T tiledispatch` 是 guest wire encode 记录，不是 host 已执行；
  用 `[render]` 前缀区分 guest 日志与 host 执行日志。
- §89.272 的「16 条 CB#1 真实渲染 pass」已撤回；只保留「CB#1 无 commit、
  唯一 commit 属 CB#2」这一有 receiver/wire 证据的部分。


## #377 看真实提交流，别用 guest encoder 日志推 pass 尺寸（2026-12-03 §89.274）
- surface17 `shared.bin` 的 `QC_RENDER`（abs 0x62c600）里
  a0 texture handle=295、a1=296，尺寸字段只有 64/64，没有 800/600。
- handle 295 在整个 2 GiB 窗口只出现 1 次（0x62c610，唯一提交的 pass）。
  800x600 surface 建了、wire 注册 OK，但从未被完整尺寸 pass 引用。
- 这是 guest 写的 pass 尺寸，不是 host 截断；要拿 `shared.bin` 提交流当证据，
  `P pass`（guest encoder 日志，16 条封顶）不能替代。
- copyback nzrgb=0 的直接结构解释：只 64x64 在 pass 内，其余 800x600 未被该进程写。


## #378 时序相容不等于因果；hits[] 是断点子集（2026-12-03 §89.275）
- surface17：最后一次 `w28_taken`@t=1021.3 之后无 `iomfb_fb_swap` 命中，
  与 `frame_count/swap=0/0` 相容，但只能写「相容」。
- `h1a8trace.json` 的 `hits[]` 只含断点命中；未命中不等于未发生。
- host.log 无 t 锚，guest 的 render/swap 时序不能跨成对 commit 做因果断言。


## #379 按 wire 做 tag 直方图，别把无标签日志归到某个 CB（2026-12-03 §89.276）
- surface17 CB#1（obj=0x1010462d0 / wire=0x101052620）250 行只有
  cbnew×1、encmap×27、tilebind×162、tiledispatch×60；
  无 render pass / draw / commit / enqueue / release / present。
- 16 条 776x24 P pass 无 wire 标签，不能归到 CB#1（§89.273 已撤相关判词）。
- 四个 commit 变体全桥接到真 commit；CB#1 无 commitrecv ⇒ 是 guest 没调用，
  不是 selector 漏实现。

- #380 64x64 pass 是 bridge fallback：`MTLRenderPassDescriptor` 没有 width/height，
  `field(descriptor,"width")` 必返回 0 → `if(!pd.width) pd.width=64`。真实尺寸在
  `colorAttachments[i].texture` 的 `_width/_height`。别把 64x64 说成「CA 传入」或「host 截断」，
  也别把 800x600 texture 存在等同于「它已被 pass 覆盖」。

## #381 pass 尺寸来自 color attachment，不是 render pass descriptor（2026-12-03 §89.277/278）
- `MTLRenderPassDescriptor` 无 width/height，`field(descriptor,"width")` 必 0；
  修法是读 `colorAttachments[0].texture._width/_height`，无 attachment 才退回 64。
- surface18 用 `V passdim WxH att=WxH tex=0x...` 无条件诊断核对，
  不要再用 64x64 当「CA 传入尺寸」或「host 截断」。
- pass 尺寸修对 != 胜利；仍以 present + scanout 真非黑像素为唯一判据。

## #382 draw 成功与 RGB 非零是两回事（2026-12-03 §89.279）
- surface18：`COMMIT status=4 draws=1` + 800x600 pass + 合法 quad 索引，
  但 copyback `nzrgb=0`（只 alpha 非零=clear 黑）。draw 执行 != 有像素输出。
- `indexType=6` 不是非法值：host replay 同样传 6 且 status=4；
  别用 Apple 的 0/1 枚举去否证 metal2vulkan 的命名空间。
- 下一段只查真因（FC 等价 / uniform / procedural vertex），
  不改 clear color、不灌测试图案，判据不变。

## #383 fragment 没输出先查像素来源，别只盯 FC（2026-12-03 §89.280）
- surface18 display fragment 的 reflection 显示输入是 `FetchedColor`（framebuffer fetch）
  + 3 个 Psb buffer，**无纹理采样**；QC 流也确实无 QC11、frag buffer 基本全零。
- 所以「FC 打开 color_outputs=1」只证明有输出能力，不证明有内容可写：
  fetch 来源 surface 若只有 clear 黑，输出必然黑。
- 推论不是观测：离线 CLI 产物与 host numeric-FC 特化非同一份，别把 reflection
  当 host 实测；更不得改 clear color / 灌测试图案凑非黑。
- 下一步仍回到 §89.271 的开放点：谁该填 Update vector（w28=0 上游）。

## #384 pass loadAction=Clear 黑时 fetch combine 必黑（2026-12-03 §89.281）
- QCAttachment=80B（6u64+4double），QCRenderPass payload=840B；解析别用错步长。
- surface18 display pass 实测 load=2(Clear)/clear=[0,0,0,1]、800x600。
- fragment 是 framebuffer fetch（§89.280）时，本 pass clear 黑 ⇒ fetch 到黑 ⇒ RGB=0；
  这与 nzrgb=0 自洽，不是 shader 特化/uniform 的锅。
- 别改 clear color 凑非黑。要出真像素必须让 w28=1 走 emit_combine，
  让上游把真实内容写进 surface（谁填 Update vector 仍未定位）。

## #385 别把 render_for_time 的 layer 循环误当 Update vector 填充（2026-12-03 §89.282）
- 0x18951ea94 的 `str x25,[x24,#464]` 在 `ldr x24,[x28,x23,lsl#3]` 的 layer 对象循环里，
  x24 是对象数组元素，不是 Update；416/464/504 是被遍历对象的字段，不是 Update+0x1c8。
- 未证 ≠ 值得跑断点：先用 DSC 原始字节反汇编确认语义（工具 `_disas_ca_region.py`），
  别为未符号化的 str 直接加 Z0 空跑 28 分钟。
- Update vector 填充者仍未定位；胜利判据不变。

## #386 别用立即数扫描找 std::vector 填充者（2026-12-03 §89.283）
- DSC 扫描 `[reg,#0x1c8]` 得 656 命中，CA 区 28 个，全是临时保存-清零字段或 get_value 缓冲，
  没有一处是持久 vector begin/end 写入。
- std::vector append 用计算 base + 变址，不含立即数 0x1c8，扫描法原理上找不到；
  别把"扫不到"写成"没填充"。
- 真要找填充者需 gdb 观察点（现探针只有 Z0），是有成本的方向选择，需先确认值得。

## #387 别把 tile pipeline 失败归入笼统 "other"（2026-12-03 §89.284）
- surface18 op13 失败 46 条：RasterOrderGroups×6 + **tile pipeline TileShading NotImplemented×40**
  （tile_simd_blur_* / tile_downsample_*），前序 776x24 blur 内容根本建不出 pipeline。
- `_round_verdict.py` 只报 "other:40"，要看细节得 grep `status=-1` 按错误串归类。
- 绕行：notile 能力形态（supportsFamily 门控）已证 CA 会改用 fragment blur（§8081），
  合法非伪造；但需把门控移植到当前 bridge 构建链才算可执行。
- 两堵墙：display pass clear 黑 + fetch（§89.281）、前序 tile 内容无法渲染（本节），
  任一未解都出不了真像素。判据不变。

## #388 别把 Renderer+0x320 bit1 当动态开关（2026-12-03 §89.285）
- 0x320 存的是对象指针（8 字节对齐），`ldrh bit1` 很可能是结构恒 0，
  `w28_flag_gate tbz` 恒 taken；不是"没 layer"的动态信号，别据此 patch。
- w28 主因仍是中段 `[[x19+8]+0x1c8]==0`（Update vector 空）。
- 跨函数"同一对象"未运行时证实，属强推论；判据 NOT YET 不变。

## #389 撤回「tile pipeline 全失败」判词（2026-12-03 §89.286）
- `TileShading NotImplemented ×40` 是 op13 RENDER_PIPELINE 的**冗余重复请求**；
  专用 `TILE_PIPELINE -> OK` 80 条，tile 实际建成。别把它当黑帧根因。
- 全轮 host `[render] PASS` 仅 1 条 800x600；CB#1 776x24 pass 从不 commit，
  对 present 无贡献。唯一真实障碍仍是 w28=0 / Update vector 空 + clear黑+fetch。
- notile 绕行对 CB#1 不提交无效，不要据此更新 bundle。NOT YET 不变。

## #390 surface19：在 prepare_layers 返回后重读 vector（2026-12-03 §89.287）
- surface18 的 b1c8=0 是填充前状态；w28 裁决点是 `0x18953e934 ldr x8,[x8,#456]; cbz`。
- 本轮只加只读诊断：nu_entry 记 Update VA，nu_after_build/w28_flag_gate 重读 b1c8/b1d0，
  并读 [[x19+8]] owner 对比。不改 guest/host/ESP/kernel。
- 三分支判据见 HANDOVER §89.287；NOT YET 不变，未灌图案未改 clear。

## #391 surface19：prepare_layers 执行了但 vector 仍空（2026-12-03 §89.288）
- 真轮有效（ADMISSION 1010.1，hits=92）；nu_build_update 命中证明 bl prepare_layers 执行；
  nu_after_build/nu_after_enqueue 重读 b1c8=b1d0=0 → 填充后 vector 仍空。
- 探针 int(regs['x19'],16) 类型 bug 使 owner/layer_head 全 None，已修；surface20 重跑补证。
- 不能据本轮断言 w28 读的对象≠Update（owner 未拿到）。NOT YET，未灌图案未改 clear。

## #392 surface20：w28 vector owner 身份确认（2026-12-03 §89.289）
- 真轮有效（ADMISSION 1170.0，hits=91）。`[[x19+8]] == nu_entry Update`（0x16fba8290），
  关闭「读错对象」假设；填充后 b1c8/b1d0 仍 0，w28=0 三轮独立复现。
- 撤回 `layer_head` 字段：x2 是 prepare_layers 的 x_link_struct 参数，不是 layer 链表。
- 未解：谁填 Update+0x1c8 vector（静态扫描原理上找不到 append）。NOT YET，未灌图案未改 clear。

## #393 Update+0x1c8 确为被迭代的对象 pointer vector（2026-12-03 §89.290）
- 反汇编 `ldp x8,x9,[x27,#456]; cmp; b.eq` + 非空时 blr 每元素 → 真实 layer/surface 列表。
- 「谁填」新线索：commit_transaction 用 &+0x1c8 作 get_value 输出缓冲，可能间接填充；
  但未证与 render_for_time 读同一字段，属假设。
- layer commit ×5 发生但 vector 空，缺口在 commit→vector 填充之间。NOT YET。

## #394 get_value 填充 vector 假设撤回（2026-12-03 §89.291）
- 反汇编 get_value(0x18948ea88) + 子调用(0x189430b08)：后者是类型化标量属性读取器
  (strb/strh/str/ldp q 写单值)，无 vector append/begin-end 推进。§89.290 末段线索作废。
- 且 commit_transaction 在客户端、render_for_time 在服务端，跨进程不同对象，
  客户端 +0x1c8 属性值缓冲 ≠ 服务端 Update+0x1c8 vector。
- 「谁填 Update vector」仍唯一未解，保持开放。不得写成 get_value 因果。NOT YET。

## #395 surface21 Z2 写观察点抓 Update vector 填充者（2026-12-03 §89.292）
- 静态扫描找不到 append（用计算地址），改用 gdb Z2 watch [Update+0x1c8]。
- 在 upd_ctor_done(x0=Update) arm 一次；watch 命中记为 unknown_stop(含 pc)。
- 判据：命中→减 slide 反汇编定位写入者；零命中→CA 从未写该字段，w28=0 是
  「本帧无 surface 更新」合法结果；arm 失败→TCG 不支持，如实报告。
- 纯诊断，未改 guest/host/kernel/图案，未启动 26/27。NOT YET 不变。

## #396 surface21 Z2 观察点实测（2026-12-03 §89.293）
- Z2 在 TCG 下 arm OK；t=1030 捕获到对 Update+0x1c8 的真实写(PC=0x1f5465c9c)。
  否证「CA 从未写 vector」。写入者身份未符号化(PC 减 launchd slide 落在 CA 段外)。
- 时序在出帧(iomfb_fb_swap t=1013-14)之后，不能断定是本帧 combine 填充。
- 探针 bug：Z2 命中后未摘除→重复 trap 3933 次刷屏，强停无 json。修法：命中即
  z2 摘除再 c，记录首帧 PC/写入值。NOT YET 不变。

## #397 watch trap 是清零循环，非 vector 填充（2026-12-03 §89.294）
- trap PC 反汇编 = `stp x1,x1,[x3,#16]` 在 memset 式 64B 步进清零循环中(x1 常 0)。
  与重复 trap 3933 次、PC 在 CA 段外、读到的 vector 全 0 三者自洽。
- 修正 §89.293：写发生了但是清零写，非填充写。不能说"已填充"。
- 不证明"本帧从未填充"(可能出帧后清零)。探针已修(watch 命中即 z2 摘除+读值)。
- NOT YET 不变。

## #398 surface22 修复版 Z2 判决（2026-12-03 §89.295）
- 修复版 watch 命中即摘除，无刷屏；全轮仅 1 次 watch hit，val_after=0
  (unslid PC=0x1dd569c9c 同 §89.294 清零 helper)。
- 全程同一 Update(0x16fc6b290)贯穿 client_commit→ctor→pred→nu_entry→
  nu_after_build→w28_flag_gate；+0x1c8/+0x1d0 每次采读均 0，owner 二次对齐。
- 结论：该对象 vector 恒空、唯一写为清零，无非空填充观察 → w28=0 直接证据。
- 边界：不证明"从未填充"(arm 前不可见)、不证明"CA 认为无 layer"(可能空事务/
  其他路径)、写入者 PC 未符号化。NOT YET 不变。

## #399 w28 门控链离线闭合（2026-12-04 §89.296）
- 排除 set_next_upd：反汇编证实是 vsync 时间戳虚调用，x2 非 surface，
  t=1176-1195 高频活动与 surface 提交无关。
- w28=0 完整链：vector 空(cbz e938→e9a0 mov w28,#0，w28_cond_cbz 未命中
  排除 [Renderer+0xf8] 入路) + [Renderer+0x320] bit1=0(x8=0x1c，跳过
  e9d0 orr 回补)，两条件同时满足。
- 地址核对：unslid 0x18953e9b0 + slide 0xceb8000 = 运行时 0x1963f69b0 一致。
- 开放：+0x320 bit1 上游写入者未定位；arm 前填充不可见；不证明无 layer。
- NOT YET 不变。

## #400 帧活动普查 + 撤回单帧误判（2026-12-04 §89.297）
- 自查撤回："CA 只提交一次帧事务后永久静默=新根因"是误判——即 checklist #92
  启动窗口 vs 稳态已知现象；fb_swap=4 是 §3452 初始化空层重置非真实帧；
  bb/sb 波动是 allproc 采样假象（串口 respawn/Terminate 各 2 次，bb 稳定 pid178）。
- site 安装态全 True/OK，iomfb_update_fb/clone/begin_sky 零命中是真实零，非漏装。
- 交叉验证：surface21 与 5 个历史轮命中指纹一致(commit=1/render=8/swap=4/
  set_next_upd=13~15/nu_entry=2)，确认稳定、与 Z2 摘除无关。
- open 路径可行性：①bit1 上游写入者离线漏检计算地址写、收益有限；②arm 前填充
  需改探针提前 arm+跑机 28min；③layer backing 本 ESP 无 CTX 探针数据、需换探针。
- NOT YET 不变。不重复跑同款 watch 探针（无新信息）。

## #401 反汇编 Update ctor 关闭边界#1、取消路径②跑机（2026-12-04 §89.298）
- 新证据：Update::Update @0x189469688（ctor 调用 0x18951e3c4 bl 0x189469688）
  对 +0x1c8/+0x1d0 纯清零：`stp xzr,xzr,[x19,#448]`(写 0x1c0/0x1c8) +
  `str wzr,[x19,#464]`(写 0x1d0)，无先填后清。
- 边界#1 关闭：ctor 是置零起点 + surface22 ctor 后全程空 ⇒ vector 从生到死为空，
  非观察时机问题。
- 路径②(Z2 提前到 ctor 前 + 跑机28min)取消：假设已被反汇编否证，白跑。
- 三路径收敛：②关闭；①翻 bit1 无效(vector 空仍 mov w28,#0)；③layer 无内容早已
  证伪(atlas 真像素 §89.94-97，tile 第二墙 §89.286 已撤回)。
- 净结论：w28=0 是该 Update 真实完整状态；上游回到 §89.269"谁/为何不填 vector"，
  倾向空事务/他路径但未证。NOT YET 不变；无明确跑机靶子。

## #402 待核登记：w28 来源对象身份章节间表述不一致（§89.299）
- §89.267 写 Renderer+0xf8/+0xb0/+0x320；§89.296 写 Update+0x1c8/
  [[Renderer]+0x320]。x19 可能指不同对象(Context vs Renderer)，历史寄存器误读高发点。
- 不下判词：surface22 实测 w28_flag_gate x19=0x157f054f0=Renderer，x8=0x1c、
  x28=0 是直接观测，对象命名不一致不改变 w28=0 事实。
- 若要核需新增 Z0 采样点跑机，当前非必做项。NOT YET 不变。

## #403 收紧 §89.299：w28 对象身份自洽（§89.300）
- surface22 JSON 直接证据：call_nextupd x0=0x157f054f0 = w28 x19 (Renderer)；
  ctx8.owner=0x16fc6b290=[Renderer+8] 指向的 Update，其 b1c8/b1d0=0；
  upd_ctor_done x0 三次同一 Update，upd_mem 六次 vector 全空。
- 裁决：§89.267 vs §89.296 是 w28 不同来源分支的术语不一致，非对象误读；
  x19 始终是 Renderer。§89.299 的"加采样点跑机核身份"降级为可选。
- 冻结 JSON 无全对象 dump；读全对象需改探针+跑机，但 vector 空已三方交叉确认，
  边际收益低、不列必做。NOT YET 不变。

## #404 路径①②离线收敛（§89.301）
- ①真机对照：公开资料无 Update+0x1c8 真机实测(纯私有字段)；功能对照(HackiOS/UniXNU 同框架出帧)
  只证明空vector非宿命、版本设备差异大不能照搬。EDR死锁先例、"CA卡EDR协商"均已历史撤回，
  vsync/mode/CoreBrightness ALS已否证——不得重复。①不给成败判据。
- ②搬运环节：已历史查透——替身Metal后端全空壳(draw/blit/replaceRegion/copyFromTexture/tile dispatch
  全zeroReturn)、BLIT 20次全776x24无一到800x600、display texture全程孤儿、CA从不往它写像素、
  接住atlas真像素也需composite shader、host回放全0属红线零贡献。再查无新信息。
- 三条路径①②③全收敛；真瓶颈是架构级：替身后端不产真像素+缺composite执行能力。
  不重启用户停手的M29方向、不伪造UI、不改clear。NOT YET 不变。

## #405 自查纠正 §89.301 + host replay 闭环（§89.302）
- 纠正：host 端是真 Metal(llvmpipe)非"替身空壳"；空壳措辞只适用早期 guest 内替身架构。
- surface22 host.log：OPEN llvmpipe、PASS 800x600 surfs=1、COMMIT draws=1/passes=1、
  CMDHIST 无QC5/6/11(无纹理)、copyback nz=1024 nzrgb=0。surface18 wire未到commit。
- 因果：display fragment framebuffer fetch + load=Clear黑 + 无纹理绑定 → fetch到黑 →
  host真执行仍是黑帧。与 CA 侧 vector空/w28=0 自洽：CA 没把 layer 放进 pass。
- host replay 非独立堵点，是 CA 空事务的下游忠实呈现；改 host 渲染器无意义。
- surface22 serial 无 PX/BLIT 埋点，数据搬运全零引用历史 §89.6251/5824 非本轮新证。
- NOT YET 不变；§89.301 三路全收敛结论不变。

## #406 surface23 上传修复尝试 + 自查止损（§89.303）
- 真 bug 已修：7 参数 replaceRegion 空壳(CA 实测调它)→ m19bridge addon 加 extern+5/7 参数真上传，
  编译签名成功(m19bridgepixel.signed,cdhash d5010b00),surface23 ESP 单变量=addon。
- 根因判错已自查纠正：display pass 读 buffer(262144B setFragmentBuffer)不读纹理，那3次上传是
  字形atlas且发生在display texture创建前；更致命 fixed_frag_lph_cpf 零颜色输出(§89.110 三次确认,
  1707 OpStore 全 Function 局部)——喂真像素也写不出颜色。跑机48s主动 TaskStop止损。
- 严格区分：真bug(已修保留) / 判错根因(字节到host非根因) / 真未解(§89.106.C:CA如何把atlas变
  display像素,合成不在替身可见draw里)。
- NOT YET 不变，无假进展。教训：修接口前先确认下游是否需要该数据+shader有无输出，再跑机。


## #407 cpf image-FC 判决（§89.304）
- 纠正 §89.303 过时措辞：'cpf 零颜色输出'已被 §89.135 翻案（零输出=离线翻译未传 FC，传真 FC 后
  color_outputs=1）。止损动作仍成立，但判死理由以 §89.135 为准。
- 新证据：host v13 op12 只注入最小 FC(attachment_0)，无 fc_has_image_*(idx15-20)；cpf AIR 有完整
  image 输入通道 + 门控(FC=0→null texture)。完整 FC 真翻译→cpf_fullimg.spv：color_outputs=1/
  wm=15、spirv-val PASS、OpImageSample 0→49、Output 变量在——静态像素管线能力门打通。
- 播放器基线：有输出的 blit shader 出 nzrgb=480000(白)，最小 FC cpf 出 nzrgb=0(黑)，工具链正常。
- 边界：guest display pass QC_TEXTURE=0 从不绑纹理；只改 host FC 不够(image 槽仍 null texture)。
  出帧需同时 guest 绑真 atlas 纹理(CA 真像素 nonzero=8171,非图案)+host 扩 FC。未跑机未出帧。
- NOT YET 不变。新增产物 cpf_fullimg.spv/.json/.log + /tmp/cpf_fullimg.dis。


## #408 二次自查 + 替身补线红线否决（§89.305）
- 纠正 §89.304 措辞："replaceRegion 真上传已在 surface23 修好"只有代码层证据——surface23
  只跑 48s(host.log 164B)未到 COMMIT、零 T upload 运行期记录；surface22 的 3 次 replaceRegion
  是 G(forwardUnknown 转发)不是真上传。代码改了≠跑到了（防错：证据分层）。
- 取证 display pass 无真实纹理输入(3 条独立证据)：setFragmentBuffer+2 vertex buffer(有 B sync
  memcpy)、全 pass 零 setFragmentTexture(hook 无条件 logSel,没记录=真没调)、CMDHIST 无 QC_TEXTURE、
  CTX CALayer contents=0。结论：CA 替身环境无 layer 纹理可合成，是输入不存在，非 FC 门控。
- 红线判定：否决"绑 atlas 到 display pass 出帧"——CA 本就没打算采样纹理，人为绑是替身补线/
  风味饮料；atlas 776x24 字形贴到 800x600 是"真数据画假画面"，数据真≠语义真。违反"禁止
  测试图案/改 clear 冒充胜利"+"最终原生"。§89.304 C.1(host 扩 FC)静态结论保留，C.2/C.3 不执行。
- 治本唯一正路=B 路真 IOGPU/AGX+paravirt(§89.135.G/§89.129)，大工程、用户曾停手，不擅自重启。
- NOT YET 不变。新防错：代码改了≠跑到了；数据真≠语义真。


## #409 纠正"用户曾停手 B 路"（§89.306）
- 核实：全档唯一"按用户承诺停手"是 M29 远程注入(附5.19.47:3360)，不是 B 路；B 路用户表述是
  §89.137.H:7545"路径选择暂缓[B-a/B-b 待定]"，非停手。§89.305.D"用户曾停手 B 路"是把 M29
  停手错误外推，纠正之。不擅自重启的只是 M29 远程注入。
- B 路真实状态：§89.218 明确"完整 v11 frontend 已实证可行、不是从零写"——m19bridge 观察插件
  补 ~30 selector 的 nmb_* 桥；真 frontend 源码/构建脚本/host v13 都在盘。历史堵点(编译体系冲突、
  guest 动态类崩溃)已被 m19 壳+v11 backend 共存(§89.198)部分绕开，缺 selector→QMOp 桥。
- 替身补线仍否决(§89.305)；完整 v11 frontend 是原生正路、符合"最终原生"、不被红线禁。
- 决策点留用户：是否投入"补完整 v11 frontend"(工程量小时级)。此前不擅自大改。NOT YET 不变。


## #410 收尾：SB 存活新证据 + frontend 盘点（§89.307）
- 新证据：surface22 serial.log:133244 EXECOK SpringBoard[210]，之后 total 54680→56716 全程存活、
  大量 MSGPORT 通信。§49"SB 被 backboardd respawn 杀"是早期瞬态(128901 SB[180] signal 9)，后期
  已恢复 → display 空内容不能归因"SB 死了"，上游改查"SB 活着却 contents=0"。
- 补桥盘点(只读)：m19 插件 182 方法/26 种 nmb 桥；真 frontend 4887 行/约 40 种 nmb 桥；差距=
  完整 v11 frontend ~30 selector(§89.217.C)，小时级。距 9 点不足 1h，不启动半吊子大改。
- 本窗口产出：§89.304-306 纠错 + 替身补线否决 + SB 存活证据 + 补桥盘点。完整 frontend 下窗口立项。
  NOT YET 不变。


## #411 证据引用纠错（§89.309）
- §89.305.B 第三条证据 contents=0 误引：surface22 host.log 零 CTX/contents 命中；真实出处是
  11-27 probe-ca-gate-20261127-023700/host.log:414-431（8天前、不同ESP/插件）。删除该条。
- surface22 证据收紧为 2 条：零 setFragmentTexture(hook 无条件 logSel) + CMDHIST 无纹理命令。
  结论方向不变(替身补线仍否决)，但"layer tree 空"降为跨轮假设，须在当前 ESP 重新观测。
- 本轮第四处自查纠错。共同模式：跨轮次/跨层引用未核对出处。新防错：证据须标出处轮次与日期。
  NOT YET 不变。


## #412 观测通道丢失（§89.310）
- 当前 m19bridge 插件确实编入 probeContexts()(wire_bridge.m:945/2386/2390, beat 2/6/60 触发)，
  但 surface22 host.log(1411行)/serial.log(137724行) 对 CTX:/[guest]/hb/BT 全零命中——观测点存在
  但 guest logLine 日志不落地。#275 镜像：观测点触发了但日志通道断了。
- 影响：§89.305 替身补线否决仍成立(与 contents 无关)，但"CA 无内容可画"降为未验证假设；当前轮只
  能证明 display pass 无纹理绑定，不能证明 layer tree 有无内容。
- 下一窗口第一优先：恢复 guest logLine 落盘(native_msgstr/boot-arg 路由, logLine:391)，当前 ESP
  短观测拿 CTX contents 真值，先于 frontend 大改。
- 新防错：源码有观测点≠日志落盘。NOT YET 不变。


## #413 surface24 CTX 观测实验（§89.311，跑机中）
- 纯观测 addon：第一个 render encoder 一次性 probeContexts()，读当前轮 CA layer contents。从
  surface23 派生，唯一变量=观测调用；内核/host/boot-args/clear 不变。CDHash 34e65d3b。run dir
  probe-h1a8trace-20261204-080709。相对 esp 名失败(QEMU fat:需绝对路径)，已改绝对路径。
- 预注册判据：①contents 全0x0 → CA 真的无内容，§89.305 否决依据成立；②有非零指针 → "无内容"
  被推翻，替身补线否决仍成立但改查"有内容为何没进 display"；③CTXOBS 未出现 → 无法判定。
- 纯观测不改出帧行为，不宣称胜利。NOT YET 不变。


## #414 surface24 CTX 观测结果（§89.312）
- 观测通道恢复：host.log 出现 CTXOBS + 5 行 CTX dump(allContexts=0x0/nil)。guest logLine→QM_LOG→host
  转发全链工作。§89.310 的"通道断了"已修复。
- 关键限制：触发在 renderCommandEncoder #1=776x24 CB#1 字形 atlas pass(非 800x600 display)，一次性
  guard 在首个 encoder 消耗。早期 allContexts=nil 不能外推到 display 时点(跨时点外推禁令)。本轮不能
  判定 display 时刻 layer tree。
- display 本身与 surface22 逐字节一致：PASS 800x600、nzrgb=0、CMDHIST QC3/6/9/16/26、无纹理绑定。
  观测未改渲染。NOT YET。
- 下一窗口：把 CTX dump 触发点改到 800x600 attachment 的 encoder(读 pdw/pdh==800x600)，才是判决性。


## #415 surface25 判决性 CTX 观测就绪（§89.313）
- 触发点从"首个 encoder(CB#1 776x24)"改到"pdw==800&&pdh==600 的 display encoder"，CDHash 4ff77afe。
- ESP esp-m19bridge-surface25 就绪(内核 28d70caa 一致)，下一窗口直接跑(命令见正文，esp 用绝对路径)。
- 预注册判据：display 时 allContexts 非 nil+contents 真值→"无内容"撤回改查上游；nil→替身补线否决成立。
- 窗口剩余不足再跑一轮，产物备好不冒半吊子风险。NOT YET 不变。


## #416 surface25 判决性观测跑机启动 + 观测器有效性自查（§89.314，08:39 起跑）
- 跑机：08:39 启动 `python3 -u _probe_ca_gate.py --profile h1a8trace --esp .../esp-m19bridge-surface25
  --host-script host-v13-metallib.sh --fix-latch --wait 1700 --admission-timeout 1300`，
  run dir `probe-h1a8trace-20261204-083935`，后台任务 OuSQoX 由任务管理器托管(不用 nohup)。
  早期日志：OFFLINE 175/175 函数体匹配、QMP 连通、phase=A metal=4、launchd REAP/EXECOK，引导正常。
- **观测器有效性自查(关键)**：怀疑 `[CAContext allContexts]` 私有方法在 render server 侧假阴性(nil)，
  查历史 `probe-dumpbacking-1/host.log:465-472`：曾取到 `allContexts=0x143258840, count=2`，
  两个 CAContext 有 800x600 root layer，但**所有 CALayer contents=0**。证明观测器完全有效，
  能取 context 数/layer tree/contents 真值；surface24 的 nil 是特定时点(CB#1 早期)状态，不是观测器失效。
- **两种故障状态必须区分**：(A)`allContexts nil`=render server 侧无 context；
  (B)`allContexts 非 nil + layer tree 存在但 contents 全 0`=有 context 无内容。
  两者后续路径不同，禁止合并成一句"CA 无内容"。历史轮属 (B)，surface24 属 (A)但时点无效。
- **判读脚本加固** `_judge_surface25_ctx.py`：要求 CTXOBS marker 必须是 `CTXOBS: display 800x600 encoder`；
  若出现旧 `CTXOBS: first render encoder` 判为无效(addon 跑错)。自测：surface24 被正确识别为旧 marker、
  probe-dumpbacking-1 无 marker 被拒绝下判决 —— 跨轮次误引被脚本层堵住。
- **产物核对**：签名 bundle 只含 display marker 字符串、旧 CB#1 guard 已删；CDHash 4ff77afe；
  内核 md5 28d70caa 与 surface22/23/24 一致，唯一变量=display-pass CTX 观测 addon。
- 纯观测不改出帧语义、不灌图案、不改 clear、不碰 26/27。胜利判据 NOT YET 不变。


## #417 surface25 判决：display 时有 context 无内容 + 7 参数真上传首次跑通（§89.315）
- display 800x600 encoder 触发 CTX dump（旧 CB#1 marker 0 次）：allContexts=0x131d76d60 非 nil、
  count=1、root 800x600 subs=2、两个子 layer contents=0。归第三类"有 context 无内容"，
  非 surface24 的"nil"、非"有内容没进 display"。surface24 早期 nil 不可外推获实证。
- display 侧铁证不变：setFragmentTexture=0、CMDHIST 无纹理命令、nzrgb=0。
- **新证据**：7 参数 replaceRegion 真上传首次运行期跑通（T upload7 ok=1 ×3，8192/4096/16384B），
  闭合 §89.305"代码改了没跑到"缺口。但上传的是 CB#1 字形 atlas，非 display 绑定；upload≠出帧。
- 新防错：真上传通 ≠ 纹理进 display；有 context ≠ 有内容。胜利 NOT YET。


## #418 撤回基于 §89.220 的 opens=0 治本建议（§89.316）
- §89.220 的 "完整 frontend device-open opens=0" 引用 13:26 旧轮，其真因是 39B 占位 plist 挂载失败，
  不是 device-open 语义门；中间 §89.195-201（15:31-18:38）已实证四道门全通，§89.220 漏读。
- 新防错：判词引用的证据轮次日期必须核对是否被同日更晚的轮次推翻；"完整 frontend"与
  "m19 壳+backend 混血"是两条路，不得互相套用墙。
- 今日 09:xx 建议"三堵墙 opens=0"作废。真实前沿=§89.315 display 无纹理绑定 + contents=0。NOT YET。


## #419 surface26 就绪：display buffer 判决性观测（§89.317）
- 自主排序：A1 display buffer dump 优先（判据可落地、纯观测、定根因），B 完整 frontend 暂缓，A2 补 FC / C blit 已证伪不走。
- 新 addon gDispEnc 严格限定 800x600 encoder；logBufDump 在 set*Buffer 里无条件 dump _store 的 nz/sum/head，
  显式记 nil/空态 —— 修 §89.98"条件静默挡住"假阴性。
- 判据脚本先写先自测：surface25 旧轮无 BUFDUMP 被正确判 INVALID。max nz==0=buffer 空(走 B)；nz>0=有数据没进 scanout。
- 内核 md5 28d70caa 一致，唯一变量=addon；CDHash 216f745d。
- 新防错：黑屏根因未一锤定音前不投小时级 B 工程（§89.316 opens=0 教训重演风险）。胜利 NOT YET。


## #420 surface26 判决：display 三输入全空，黑屏根因闭环（§89.318）
- 有效性门通过（display marker、3×BUFDUMP、copyback 齐全；旧 CB#1 marker=0）。
- 实测：fragment buffer nz=0、vertex#1 nz=0、vertex#2 nz=34(0.013%参数级)、setFragmentTexture=0、layer contents=0、nzrgb=0。
- 闭环：CA 替身环境未给 display 任何颜色源 → nzrgb=0。非"有内容没进 display"，非纹理绑定问题。
- 防错：判据脚本初版按 max_nz>0 误判 BUFFER_HAS_DATA(34B)，已改 fragment 优先+密度阈值→SUBSTANTIALLY_EMPTY。
  数据真≠语义真：稀疏 vertex 非零字节≠真像素；fragment 全零=无颜色源。
- 回归：surface25 旧轮仍判 INVALID。胜利 NOT YET。路径收敛到 B（原生 layer composite 治本）。


## #421 B 路切入点自查纠正：补桥承诺与三候选全部已关闭（§89.319）
- 上一轮"补 §89.217.C ~30 selector 桥"是 12-02 旧判词：当前已有 26 种 nmb_*，命令流 bytes=1032 draws=1 早通（§89.235 起）。撤回。
- 我列的三候选切入点也全是已关闭路：①Z2 提前 arm 被 §89.298 ctor 反汇编取消；②bit1 翻位无意义；③layer 探针 surface25/26 已做。
- 新防错（本日第三次跨轮次误引）：读收敛章节必须连读紧邻的下一节——§89.297 的"未验边界"被 §89.298 立刻关闭，只读前者就重开死路。
- 唯一根因：Update+0x1c8 vector 全程空 → w28=0 → CA 不合成 → host 忠实画空 → nzrgb=0（§89.295/298/301/302）。
- 不再用"再跑一轮/再翻 flag"制造进展。胜利 NOT YET。


## #421 补：纯 v11 frontend 路已实证走死（§89.319.E）
- 资产在盘（directclass.mm 4898 行 + signed bundle + 十余轮），但 §89.187-197 三道硬墙实证否决：
  opens=7 却 magic=0/host 零 QMOp；objc_allocateClassPair SIGSEGV；绕过虽 native device OK 但 selector surface 装不上。
- §89.197.D 已转向 m19 壳+v11 backend=当前正路。B 路两形态都到头，无低风险"换 frontend 出帧"选项。
- 唯一墙 CA 空事务 w28=0；新方案必须正面解决"为何 layer 不进 vector"，红线不变。胜利 NOT YET。


## #422 WSM / reims-vgpu 评估：外部新方向，弱证据不得升格为结论（§89.320）
- WSM = 半开源产品壳：主 CMake 只建 proto/core/compositor/services/runtime；manager/guest-agent/arm64 backend
  不在主构建；release 给安装包+source zip，macOS 在线下载、runtime 是 Tahoe(26)。本体不搬、不启动 26。
- 真正相关的是其 GPU 依赖 reims-vgpu：开源 paravirt GPU，arm64 guest 可在 x86-64 host 以 QEMU TCG 跑
  （实测 macOS 14/15/26；macOS 14 与 iPadOS 17 同 Darwin 23 世代）。修正上一轮"无路可走"：
  m19bridge 路内无路，外部 reims 路存在但未验证。
- 防错（本轮自查）：iPadOS kernelcache 里 AppleParavirtGPU 只在字符串表出现；零 IOPCIPrimaryMatch /
  apple-gfx-mmio / com.apple.driver.AppleParavirt* → **不得表述成"iPadOS 已有可挂 paravirt 驱动"**。
- reims kext 是 MacOSX/arm64e/MinKernel23、匹配 PCI 1234:5247、依赖 IOFramebuffer+IOAccelerator；
  与 iPadOS IOMFB 栈不同协议，不能即插即用。本机 QEMU 原版无 apple-gfx；WSL 内核 6.6 < 要求 7.2
  （软件渲染未必触发）；有 IPSW / lavapipe / 845GiB。
- 胜利 NOT YET；零跑机、零代码改动、未碰 26/27。


## #422 补：用户问"是不是 Intel 版 Mac" → reims 路下调为架构参考，硬否决（§89.320.F）
- WSM 主体 = x86_64 macOS Tahoe(26) + WHPX（README 明示 native x86-64 preferred；arm64 整机模拟只是
  optional/兼容性测试）；reims arm64 路径仍是 **arm64 macOS**，不是 iPadOS。
- 硬否决：reims kext 依赖 IOFramebuffer/IOPCIFamily/IOAccelerator + PCI 匹配；我方 iPadOS 17.7 KC 实测
  IOFramebuffer=0、IOPCIFamily=0、IOPCIDevice=2、IOAccelerator=4，而 IOMobileFramebuffer=47、IOGPU=66。
  内核里没有它依赖的类 → 注入也 attach 不上，不是签名/配置问题。
- 修正 §89.320.B 措辞：reims 价值 = 证明 paravirt GPU 工程可行、架构可参考；不可移植到 iPadOS 17.7。
- 防错：外部项目"支持 arm64"不等于支持 iPadOS；必须核对 guest 图形栈类名，不能只看架构与内核版本。
- 胜利 NOT YET；未碰 26/27、零跑机。


## #423 Z2 唯一清零写符号化：libc memset，写入者开放点关闭（§89.321）
- 上一轮"填充者身份仍未定位"不得再用：PC 0x1dd569c9c 已符号化 = DSC .29 段 libc memset 循环
  （stp x1,x1 写 64B 块 + strb 补齐），surface22 实测 x1=0。CA 文本段外，非 CA 填充逻辑。
- 与 §89.298 ctor 纯清零反汇编两侧闭合：静态扫描找不到 + 运行时唯一写是 memset + ctor 全零。
- 防错：不得再把"静态立即数扫描找不到填充者"当作开放判据重开跑机；先查运行时观察点结果。
- 仍未排除：稀疏/空事务、surface 走 +0x1618 其他提交路径（§89.295 边界保留）。
- 胜利 NOT YET；零跑机、未碰 26/27。


## #424 `+0x1618` 逃逸口关闭：11-28 --fix-latch A/B 已实测覆盖（§89.322）
- §89.295/296/298/321 反复保留的"surface 走 +0x1618 其他提交路径"是历史遗留注释：
  +0x1618 是 IOMFB 容器槽，不是 CA vector；5.19.84/89 已源码级 installDefaultSurface 打通，
  5.19.89.27 的 --fix-latch A/B 实测 client_commit/iomfb_update_fb 仍 0。当前 surface18-26 全跑 --fix-latch。
- §89.282 的"另一路径"0x18951ea94 已反汇编否证（对象字段规整化，非 vector）。
- 所有已记录可判定路径全关：m19bridge 路内 / B 路两形态 / reims-vgpu 硬否决 / CA 填充者=memset、
  ctor 纯清零、w28 链闭合、+0x1618 关闭。剩下是研究级根因，无现成判据、无可安全翻的 knob。
- 防错：不要再把 §89.295 的历史边界注释当"未验逃逸口"重开跑机；查它是否已被后续/更早实测覆盖。
- 胜利 NOT YET；零跑机、未碰 26/27。

## #425 「CA 空事务」根因表述作废 + 排序第一项预研结论（§89.323）
- 防错：不要再说「CA 空事务/CA 认为本帧无 layer 需合成」。#71（11-27）已实测
  client `commit_transaction` 8 次返回 1、`commit_if_needed` 4 次、`run_commit_handlers` 4 次。
  surface22 JSON 复核：`client_commit` hits=1 ret=0x1、`client_layer_commit` hits=5 含 ret=0x1，
  x1 均为同一 CA::Context 0x15804d400。client 侧非空是铁证。
- server 侧 Update+0x1c8 vector 空 ≠ client 没提交；两者分属 SpringBoard / render server
  不同进程不同地址空间（12012 行）。不得跨进程外推。
- 真缺口 = client transaction → server Update vector 的跨进程翻译层（§89.291 唯一未定位点）。
  静态扫描/Z2/ctor 三路都没找到填充者；此层历史上追过 8 小时但基于旧内核基线（§89.206），
  旧结论不外推。
- 排序第一项预研结论：无可落地的单点探针/knob；机制级缺口，需换方法或接受架构级限制。
- 胜利 NOT YET；零跑机、未碰 26/27、未灌图案、未改 clear。

- §89.324 换方法对比真出帧环境：真 UniXNU+A740 出帧插件在 backboardd 强制关
  CAEnableFramebufferCompression/IOSurfaceCompression、setenv TU_DEBUG=sysmem,nocb、
  用 8-bit BGRA framebuffer、按 sheng-fb-bgra NOP 掉虚拟-device deep 分支；我方 addon
  与 surface26 日志对这些键零命中。候选解释，未证实，需判决性观测。
- 防错：真插件的 framebuffer NOP 地址 0x184461928 是 24A446（27），不可照搬 17.7；
  preference 键存在 ≠ 本轮确实走 deep/compressed；候选解释不等于根因。
- 零跑机；胜利 NOT YET；未碰 26/27、未灌图案、未改 clear。

- 归档脚本双端写纪律（连续第二次犯）：_append_89xxx 脚本若只写 $BUILD_ROOT 漏写
  $PROJECT，md5 必不一致。修法=脚本内显式双路径 + marker 幂等 skip，重跑验证
  两侧 md5 相等后才算归档完成。§89.323、§89.324 两次同型，务必固化。

- surface27 preference 观测：kCFBooleanTrue/False、kCFPreferencesCurrentApplication 是全局
  符号指针，必须 dlsym 取真值比较；当整数/NULL 会假报 TRUE/UNSET（数据真≠语义真）。
- 观测 addon 红线自检：bundle 内不得有 CFPreferencesSetAppValue/TU_DEBUG/sysmem,nocb，
  纯读不写；判读脚本无 FBPRObe 行一律 INVALID，拒跨轮次误引。
- 未出帧；胜利 NOT YET；未碰 26/27、未灌图案、未改 clear。

- dlsym 返回全局变量（kCFBooleanTrue/kCFPreferencesCurrentApplication 等）的**地址**，不是值；
  当 CF 引用直接用 = 野指针崩溃。surface27 观测器因此自崩、backboardd respawn、零数据。
  修法：解引用 *(void**)sym 或改用 objc 高层 API（NSUserDefaults + responds/nil 保护）。
- 观测器崩溃判据：guest 日志在 availability 行后全断 + 无 M8 device vended + backboardd respawn
  次数翻倍 + serial 行数骤降 → 观测器自身 bug，不是被观测对象的状态，不得当判决数据。
- 未出帧；胜利 NOT YET；未碰 26/27、未灌图案、未改 clear。

- surface28 判决：三 CA preference 全 UNSET → UNDECIDED，不是 BGRA_NOCOMPRESSED/REFUTED；
  UNSET=无显式覆盖，不能当成默认值判定（真插件显式设 false 恰因虚拟 device 默认 deep+压缩）。
- 新硬事实：copyback bpr=3200 / 800px = 4BPP = 8-bit BGRA（非 10-bit deep 的 8BPP）；
  display/scanout 通路本身 8-bit，格式不匹配假说缺直接支持。
- 未出帧；胜利 NOT YET；未碰 26/27、未灌图案、未改 clear。

- §89.328 纪律（第四次"数据真≠语义真"）：**同一符号名在不同构建产物里语义可相反**。替身调 `nmb_device_open(0,0)`，
  `$HOME_LINUX/src/unixnu/.../NativeMetalObjects.rs` 里首行即拒空 loader/cache，但 surface28 实测 host.log 有真实
  `OPEN device=llvmpipe` / `wire=...` / tilebind 流 → guest 链接的是 host renderer 那份构建。
  **禁止拿一份源码的签名去推断另一份构建的行为**；下判词前必须先读该轮实测 host.log/serial.log。
- §89.328 真插件 vs 替身 deep diff：真出帧三要素 = discovery 注册真 device + CARenderServer 用它渲染 UI +
  `serveScanout` 线程写 scanout。我方(1)(3)有 wire 等价物，缺口仍在(2) CA layer contents=0；本轮否证
  "真插件有未抄的初始化步骤"假设，未产出新可操作靶子。objc_allocateClassPair 在 guest SIGSEGV 是
  guest runtime 环境差异，真插件在 A740 上同样只 class_createInstance。

- §89.335 新类型错误（判读脚本编造数据）：`_judge_connprobe.py` 首版在 JSON 无 per-hit 进程字段时，
  因 `all(x for x in [] if cond)==True` 空集为真 + 未检查 proc 是否可信，编造出 "backboardd 命中" 判词。
  **判读脚本不得从缺失字段推断归属**；数据里没有的维度（进程/身份/语义）必须输出 UNATTRIBUTED/UNKNOWN，
  不能从上下文"猜一个看起来合理的"。已修（proc 字段缺失→CONN_HIT_UNATTRIBUTED，空集不再 all=True）。
- §89.336 第五次"数据真≠语义真"：conn_create_1 命中 7 次 x0 恒 0 是数据事实；但 bl 目标 libxpc+0x171c4
  的函数身份（xpc_connection_* vs strerror）未定案，NULL 语义（失败/成功/别的）因此不可判。
  stub 字节解析可靠≠函数身份可靠；strrefs 跨函数边界的字符串引用可能归错函数。不得把 x0=0 写成"连接失败"。

- §89.337 方向纠正（读寄存器时机）：断点下在 call **之后** 读 x1/x2，拿到的是被 callee 破坏的 caller-saved 残留，**不是传入参数**。
  connprobe 读到 x1=0x1e339ad80 曾猜"服务名对象"，实际传入参数是 call **之前** 的 x1=0x18973b1c5="com.apple.CARenderServer"。
  要读调用参数，必须在 call 前/函数入口下探针，不能在 call 后的寄存器快照推断。
- §89.337 strrefs 跨边界陷阱：strrefs 按 --len 扫固定字节数会跨越函数边界，把邻居函数的字符串归给目标函数。
  libxpc+0x171c4 被误归 bootstrap 错误串（实为 0x1dd67d224 邻居函数）。先反汇编确定函数边界（找 sub sp prologue），再判身份。
- §89.337 第六次"数据真≠语义真"：conn_create 返回 x0=0 是数据；但 [x21+1504] 是状态机开关（可清零可置位），
  x0=0 可能是"没连上"也可能是"用缓存连接的正常路径"，不得直接叫"连接失败"。

- §89.338 第七次"数据真≠语义真"（控制流兜底）：connprobe 命中 7 次 x0=0 是数据事实，但反汇编证明该 x0=0 是 helper 内部一次可失败调用，
  随后 `cbz → 0x18951d78c → 置标志 → b 0x18951d4c8 → 用 [x20+1508] 缓存值返回`，失败被兜底。
  **单次调用的返回 0 ≠ 函数对外返回 0**。判"连接失败/成功"必须看整个控制流的最终出口，不能只看中间某条 bl 的返回值。

- §89.342 第八次"数据真≠语义真"（Z0 执行前寄存器）：takeall 判读脚本机械按 x24=0x1/0x2 判 client 有内容——假阳性。
  Z0 软件断点在指令**执行前**停，断在 `ldr x24,[x25,#48]` 时 x24 是上条指令遗留值，不是 ldr 结果。
  真数组头必须用 gdb m 读内存 [x25+48]（小端解码）。**断在 load 类指令前，目标寄存器是旧值；要读被加载的内容须读源地址内存。**
- §89.342 队列消费语义：take-all `ldr x24,[x25,#48]` 后紧跟 `str xzr,[x25,#48]`（取走即清空）。
  "多次读到空"不等于"本来没内容"，可能是已被前次消费。判"是否产生过内容"只看是否出现过非空，不按空值占比统计。
- §89.343 新观测点纪律（发送载荷 ≠ take-all 数组）：take-all 非空只证 client 曾有待提交 layer 数组，
  不能替代"IPC 发送时 Encoder 字节区间是否非空"。sendprobe 必须在 `CA::Render::Encoder::send_message`
  函数入口（Z0，指令执行前）读 x0=this，再用 gdb m 读 [this+24]=begin、[this+32]=cursor；
  真载荷长度 = cursor-begin。**不得读执行后的 caller-saved 寄存器，也不得把 x3 指针误当字节缓冲。**
- §89.343 预注册先于跑机：判据 A/B/C/D 已在跑前写入 HANDOVER；跑后只按预注册判，
  不能因结果不如预期临时换判据。发送点非零 ≠ server 收到；胜判仍是 present+scanout nzrgb>0。
- §89.343a 十六进制长度禁止心算：`0x1894dfcd4 - 0x1894df8b0` 被我错算为 0x224（真值 0x424），
  导致首轮 sendprobe 在 OFFLINE 哈希校验处 ABORT。函数哈希必须由脚本按 `end-start` 实际读 DSC 计算，
  不能手工心算长度后复制；OFFLINE 校验失败时不得启动 QEMU、不得改判据救场。
- §89.344 server 侧观测不要只看 `server_thread` 命中：线程活着≠命令流到达。必须同时抓 `Decoder` 构造或
  `CmdStreamMsg::run`，并读 `[decoder+72]` 数据指针与 `[decoder+24/+40]` 范围；`opcode_at_16` 是事实，
  不能单独当合法/非法判据。判据 A/B/C/D 已在跑前写死，结果出来后不得改口。
- §89.345 返回码语义：`mach_msg` 返回 0 是成功。`Message::send_message` 把 mach_msg 返回值原样返回，
  caller `cbz w0 → 0x1894fbae8` 是成功清理路径，非零才走错误日志。不得从 `cbz`/分支方向猜失败；
  必须先符号化被调函数并确认 0 的语义。
- §89.345 x4 缺失边界：probe 的 parse_g 不导出 x4，sendprobe JSON 中 x4=None 只表示探针没采，
  不等于调用参数为空。判据不得依赖未采字段；需要 x4 时先扩 parse_g 再跑，不能事后补猜。
- §89.346 指针语义纠正：`[decoder+72]` 是 Mach 消息 data/header 指针；`[decoder+24]→[decoder+40]`
  才是 Decoder 实际消费的命令字节区。`ldr w1,[x8,#16]!` 读消息头字段，不是 switch opcode；
  switch opcode 来自 `Decoder::decode_int8()`。判"命令流非空"必须 dump begin 区，不能 dump data 区。
- §89.346 字段命名纪律：首版 `opcode_at_16` 已作废，改名 `word_at_16`；不得拿头字段当操作码写判词。
- §89.347 parse_g 缺字段会静默产出 None（x4 缺失曾让 decoder_ctor length=None）。观测字段缺失时
  只写"未采到"，不得写成"对象为空"；需要字段就先扩 parse_g 再跑。
- §89.348 Decoder 构造函数入口的 x4 是长度不是绝对 end；绝对 end = x3+x4，并写入 [decoder+40]。
  在 cmd_run 读 [decoder+40] 才可信；在 ctor 入口直接拿 x4 当 end 会得到 None/假空，不得据此下判词。
- §89.349 Update+0x1c8/+0x1d0 是 begin/end 地址对，判非空必须 end>begin；end=0 或 end<begin 记 UNKNOWN。
- §89.350 Update+0x1c8 的消费者语义：`update_handle` 不填充该字段，只调用 invalidate_backdrops；
  `invalidate_backdrops` 在 `[Update+0x1c8]==0` 时直接返回。不能把 update_handle 命中写成"vector 应被填了"。
- §89.350 新候选不等于结论：SetSkipsBackdropCollect 写 Update+0x308 bit15 是静态事实；
  是否真的置位、是否导致零帧，必须靠 backdropprobe 实测，不能先写因果。
- §89.352 静态签名不等于调用语义：`BackdropState::collect(uint)` 的 x0 是 uint generation，不是 this。
  不要把 collect 入口的 x0=0x16 误读成对象指针；x1 是 caller-saved 残留，不参与判词。
- §89.352 排除 C1 只表示 skip 标志未置位且 collect 被调，不表示 collect 有效产出；
  "collect 执行"≠"Update+0x1c8 被填"。表是否为空/候选是否合格仍需另测。
- §89.353 分支语义铁律：判"某字段空导致整条显示链跳过"前，必须把条件跳转两侧都反汇编并符号化。
  w28=0 只走 0x18953ebbc → render_layers；w28=1 多做 backdrop push/emit 后也走 render_layers。
  不得把 backdrop-only 分支写成 display total gate。
- §89.353 撤回不等于推翻所有旧证据：client/server 送达链与 display pass 无输入仍是独立事实；
  需要重新排序因果，但不能把已测事实一起丢弃。
- §89.354 主路径重排：w28=0 只跳过 backdrop push/emit；render_layers 两侧都跑。
  判 display surface 是否存在必须直接观测 push_surface，不得再从 +0x1c8 空推"没有 surface"。
- §89.354 判据 A 只证明 Surface 被压入，不等于 present/scanout 出像素；仍需 display pass 与胜判证据。
- §89.355 预注册判据里的特定站点不可被"同类控制点"顶替：C 指定 nu_after_build，
  server_thread 只能证明线程存活；首版把两者混算导致 VERDICT=C 误判，已撤回并修脚本。
- §89.355 断点零命中时先怀疑断点地址是否落在该 build 执行路径，不能直接说成"没有 surface / 路径没跑"。
- §89.355 renderprobe 全程 server_render/client_commit/iomfb_*=0，胜判 nzrgb>0 未达，NOT YET。
- §89.356 标签纠正：`0x18953e8e0` = CA::OGL::Renderer::render+0x400，不是 render_for_time 入口；
  render_for_time 真实入口 `0x18951dde0`。此前凡用 0x18953e8e0 当服务端入口的判词需重新审视。
- §89.356 零命中前先确认站点覆盖该函数的入口与 guard，不得只布内部点就下"没执行"结论（§89.355 教训延续）。
- §89.356 Z0 在 ldr 前停，`[x0+8]` 必须读内存，不能用执行前旧寄存器值。
- §89.357 render_for_time 入口 12 次命中但 Renderer::render 零命中 ⇒ CRITERION_B，墙在 server render 上游；
  不得再用 Renderer::render 内部零命中当"server 没渲染"的证据（那是下游）。
- §89.357 同一函数可布多站点（func key + offset），分段定位前先逐段离线校验哈希，不得跨函数猜偏移。
- §89.357 §5.19.63 的投递谓词旧判词已被撤回，若重新引用必须用本轮独立证据，不能历史套用。
- §89.358 符号归属：`0x18952288c` 属独立的 IOMFBDisplay::ignore_update_p，不是 render_for_time 内部偏移；
  不得按函数内 delta 布点（§89.356 标签错配教训）。
- §89.358 分段判据必须先读 `0x18951ef74` 的 w0 与 `0x18951f2d8` 是否命中，再决定谓词是否跳过；
  不得根据历史 §5.19.66 直接下结论，历史判词曾被撤回/重估。
- §89.358 同一函数多站点需逐段离线校验 first_word；任何站点 first_word 与反汇编不符则该轮无效。
- §89.358a 同一个 skip_land 落点有 cbz(0x18951ef5c) 与 tbnz(0x18951ef74) 两个跳入源；
  命中落点只能判"被跳过"，归因到具体谓词必须同时读对应谓词的返回值，禁止单点归因。
- §89.59 判读脚本字段陷阱：ignore_pred 行的 w0 是入口 x0(display ptr) 低32位，不是返回值；
  谓词返回值只在 pred_branch(0x18951ef74) 处读 w0，禁止把入口低32位当谓词结果。
- §89.59 B 判据靠 pred_branch 直接命中 w0=1 证明 tbnz 跳过，不用 skip_land 单点归因（§89.358a 两跳入源）。
- §89.59 历史 §5.19.66 判词本轮独立复现，但旧 --fix-latch 是运行时写入，未经单独授权不得重施；
  只读观测与运行时改写是两类动作，不得混同。
- §89.360 ignore_update_p 有副作用 strb latch([x0+0x6bee])；Z0 在执行前停，读的是进入时字段值，
  但连续命中会由函数自身改写 latch，判读须逐条看、不得假设所有轮 latch 相同。
- §89.360 字段真值是事实、语义后写；ret 由 w9/latch/bit4/csel 推导，须与 pred_branch w0=1 对照，
  不一致先查调用点，不得强行套 §5.19.66.3。
- §89.360 本轮纯只读，`--fix-latch` 运行时写入属另一类实验，未单独授权不得做。
- §89.360a 派生 readblock 局部变量禁止遮蔽主循环变量（f/gdb/row/regs/matched）；
  字段名一律用带前缀的新名（fld/pp）。首轮 fieldprobe 因 `f = {...}` 覆盖 QMP 句柄崩溃，
  已修；该轮工程失败不计入判据。
- §89.61 字段实测闭合因果链：bit4=1 / w9=0(update+0x104 无 bit1/bit3) / latch=0 / byte2=01(eq=False)
  ⇒ ret=1 ⇒ 投递跳过。这是只读实测，不是历史引用；胜判 nzrgb 仍 0，NOT YET。
- §89.61 治本切口在用户态 CA::Render::Update::add_context 的 bit1/bit3 setter 条件，
  不在内核对象；历史"内核写 this+0x6bee"设想已撤回（§5.19.76.3），不得重施。
- §89.61 --fix-latch/清 bit4 属运行时写入，需单独授权，禁止在只读轮里顺手做。
- §89.362 `--fix-latch` 只在站点名恰为 `pred_entry` 时触发；segprobe 原名 `ignore_pred` 不会触发，
  派生 latchseg 必须改名，且必须核对日志 `LATCH ... write-ok` 才算写入发生。
- §89.362 这是**运行时写入诊断**，不是修复；重启即失效，掰出来的像素不得混入胜利结论。
- §89.362 历史上 `--fix-latch` 已跑过多轮（surface18-26 等）且从未出帧，本轮增量价值是
  新发现的 render_for_time 分段观测点，不是「第一次掰 latch」；不得把历史无帧遗忘后宣称新发现。
- §89.362 Z0 在执行前停：写入在谓词体执行前生效，`pred_branch` 的 w0 才是越谓词结果，
  谓词入口的 w0 只是 display 指针低 32 位，不能当返回值（§89.59 已犯过）。
- §89.364 nzrgb 由 host replay 打印到 **host.log**，不是 live.log；判读脚本只扫 live.log 会把
  "没读到"误当"没有"。已修为同时扫 host.log。任何 nzrgb 判词必须注明日志来源。
- §89.364 `skip_land` 有两个跳入源（cbz w0 / tbnz w0），本轮 pred_branch w0 全 0，
  8 次 skip_land 来自 cbz（另一堵墙），不得当成谓词仍关；反之也不能因 pred_branch w0=0
  就说"完全没有跳过投递"。
- §89.364 `render_entry` 命中 ≠ 渲染主体完整执行；`call_render`/`before_render` 仍 0，
  可能是入口 guard 早退。不得把入口命中包装成"render 成功"或胜利。
- §89.364 这是 --fix-latch 运行时写入诊断，重启即失效，nzrgb=0 且不算胜利；
  历史上 fix-latch 已跑多轮，不得遗忘这点后宣称"第一次掰 latch"。
- §89.365 render_entry 命中 ≠ 渲染主体执行；入口 guard `[x0+8]` 可能直接 ret（0x189540764）。
  任何"render 成功"判词必须先读 guard 真值，不得凭入口命中下结论。
- §89.365 主体会自己写 `[x0+8]=x1`（0x18953e544），所以第一次之后的 guard 非空是 expected，
  不等于外部异常写入；但反过来也不能据此认为主体每轮都执行。
- §89.365 本轮纯只读，不带 --fix-latch；与 §89.364 诊断轮严格单变量区分，不得混判。
- §89.365a 预注册判据必须覆盖「前提不成立」的情况：无 fix-latch 时 Renderer::render 不被调用，
  guard 站点零命中是 expected；判读脚本首版硬套 D 是错的，已加 E。
- §89.365a 「guard 零命中」本身不含 guard 语义；不得用它证明重入锁存在或不存在。
- §89.365a 判词 E 是「判据未覆盖」，与 D（无效轮）严格不同，不可互换。
- §89.366 `[fp-0xb8]` 是静态推得的栈槽；历史 §89.61 曾写 `[sp-0xb8]`，二者不一致，
  本轮以运行时 x29 真值判，不得静态定案。
- §89.366 Z0 在执行前停，`[x21+0x104]` 读的是进入 setter 决策区时的值，不是写后值。
- §89.366 本轮纯只读、无 fix-latch；与 §89.364 诊断轮严格区分，不得混判。
- §89.367 `[fp-0xb8]` 小端原始 `2000000000000000` = 0x20（bit5），不是 0x28000；
  判 `&0x28000=0` 必须按小端解码，不得把 hex 字面当数值。
- §89.367 `[sp+0xf8]` 有非零位（08/80/01）但 bit22/bit24 为 0；不得因"整体非零"就判直通条件成立。
- §89.367 bit3 有两条路径（sp_f8 bit22 直通 / x9!=0 且 layerflags bit17==0）；
  本轮两条都不满足，不可只查一条就下结论。

### §89.368 srcprobe 预注册：只读追 add_context 两个输入字段的上游来源（2026-12-05 15:5x，跑机前）
承接 §89.367（主路径 setter 输入全零）。本轮不写内存，只把两个字段再往上追一层。

**A. 静态来源（本轮新查，符号化已确认）**
- `add_context(Update*, Context*, Layer*, Transform*)` = `0x189467800`（2832B，哈希 `2297ec68…5b2b`），
  由 `CA::WindowServer::Server::render_for_time` 在 `0x189520284 bl 0x189467800` 调用。
- `[fp-0xb8]` 在 add_context 内**只读不写**（唯一读点 `0x189467f90 ldur x8,[fp,#-0xb8]`），
  prolog 为 `add fp,sp,#0x50; sub sp,sp,#0x210`，故 `fp-0xb8 = caller_sp - 0xc8`。
  即该 flags 槽由调用者 render_for_time 的栈帧提供。
- 调用点传参：`x0=x19+0x2c00+0x910`、`x1=x20`(Layer*)、`x2=layer list or 0`、`x3=x26`。
- `[sp+0xf8] bit22`：属于 `prepare_layer(GlobalState&,LocalState&,LayerNode*,LayerShapes&,uint64_t*)`
  （`0x189494e38`，25688B，哈希 `d814a65b…2d4e0`）的输出参数（x4=`sp+0xf8`）。
  唯一显式置位 `0x1894967e0 orr w22,w22,#0x400000`，条件为 `w26 bit0 != 0` 且
  `ldrh w9,[x8,#0x2c]` 的 `bit1 != 0`（x8=`[x19+0x338]`），随后 `str w22,[x20,#0x14]`。

**B. 站点与函数（全部离线哈希匹配后才跑）**
- `rft_call`@`0x189520284`（rft +0x284，Z0 停在 bl 前）：读 sp、x0..x3、
  `[sp-0xc8]` 与 `&0x28000`、x1 指向的 Layer flags 的 bit15/bit17。
- `addctx_flags`@`0x189467f90`（addctx +0x790）：读 `[fp-0xb8]`、x24(Layer*) flags、x20(Context)。
- `prep_entry`@`0x189494e38`（入口 Z0）：读 x0..x4、x4 输出指针当前值、x2+0x2c bit1。
- `prep_bit22`@`0x1894967e0`（prep +0x1da8，Z0 停在 orr 前）：读 x8+0x2c bit1、
  x26 bit0、x20+0x14 bit22。
- 控制点 `server_thread`。本轮**不带 --fix-latch**、不写内存、不改源码/内核/ESP。

**C. 预注册判据**
- A：`[sp-0xc8]&0x28000==0` 且 `[fp-0xb8]&0x28000==0` 且 Layer flags bit15/bit17 为 0 ⇒
  setter 上游调用者栈本来就没带标志，源头继续往 client commit / 上游 layer 构造查。
- B：`[sp-0xc8]` 与 `[fp-0xb8]` 不一致 ⇒ 栈槽在调用链里被改写，不得套 A。
- C：`prep_bit22` 处 `[x8+0x2c] bit1==0` 或 `x26 bit0==0` ⇒ `sp+0xf8 bit22` 不置位的
  直接原因成立（与 §89.367 实测 bit22=0 闭合）；若两者都为 1，则须查输出被谁覆盖。
- D：`prep_entry` 输出指针 x4 非空、但后续 bit22 仍为 0，且 C 的前提成立 ⇒ 输出在
  prepare_layer 内部被清零/覆盖，需另查。
- E：无 admission/slide/armed、OFFLINE 不全匹配、关键站点零命中 ⇒ 无效轮。
- 胜判仍 `present`+`scanout` nzrgb>0，未达 NOT YET；红线不变（不碰 26/27，不灌图案，不改 clear，不替身补线）。

### §89.369 srcprobe 结果：两站有效、两站读取失败；纠正 fp-0xb8 来源假设（2026-12-05 15:40–15:56）
承接 §89.368。跑机目录 `$BUILD_ROOT/qemu/run/probe-srcprobe-20261205-154049`
（15m01s 正常结束，纯只读，无 --fix-latch）。

**A. 原始事实**
- offline 全匹配；admission seen at=290.0 fail=False；armed=True；slide=0x11bd0000。
- 总命中 51：rft_call 12 / addctx_flags 12 / prep_entry 12 / prep_bit22 12 / server_thread 3。
- **字段读出成功的只有 addctx_flags 与 prep_entry（各 12）**：
  - addctx_flags：`fp=0x1701c9ea0`，`[fp-0xb8]=20 00 00 00 00 00 00 00`（=0x20），`&0x28000=0`；
    x24(x2 参数) 指向的 flags `bit15=0, bit17=1`；`x20+0x10=0x0c8181f8`，`x20+0x178=0`。
  - prep_entry：`x2(LayerNode*)=0x100a5c000`，`[x2+0x2c]=0000`（bit1=0）；
    x4 输出指针 `0x1701c9d38`，`[x4]=08 00 00 00 00 00 00 00`（bit22=0）；与 §89.367 闭合。
- **rft_call 与 prep_bit22 的字段记录是 `{'err': 'non-hexadecimal number found in fromhex() arg at position 3'}`**：
  gdb 读 `[sp-0xc8]` / `[pnode+0x2c]` 返回非 hex 错误串，`u64()` 解析失败。
  判读脚本输出 **VERDICT=E KEY_SITE_MISSING**（不是 A/C，不得硬套）。
- prep_bit22 原始寄存器仍有信息：`x8=0x1`、`x2=0x0`、`x19=0x1701c97b0`、
  `x20=0x1701c9790`、`x26=0x100a5c058` ⇒ `[x19+0x338]` 此时读到 1（非有效 LayerNode 指针），
  与静态置位条件 `ldrh w9,[x8,#0x2c] bit1` 对不上，属于另一条路径/状态。

**B. 重大纠正：§89.368 的"flags 槽由调用者栈帧提供"假设被否证**
- prolog 算术：`fp = caller_sp - 0x10`，故 `fp-0xb8 = caller_sp - 0xc8`。
- 但 render_for_time 的调用点 sp（x19、栈帧 0x4d60）处，`[sp-0xc8]` 落在调用者栈帧之外，
  实测 gdb 读取失败 ⇒ 该地址在调用者侧**不是有效栈槽**。
- 对 add_context 全函数（2832B）静态扫描：栈帧 `sub sp,#0x210`，但所有 `str/stp/stur` 到 sp 的
  最高偏移仅 `0x159`；**`sp+0x1a8`（= fp-0xb8）从未被写，也从未作为指针参数传给任何子函数**
  （所有 `add x?,sp` 只有 0x40 / 0xc8 / 0xf8 / 0x100）。
- ⇒ `[fp-0xb8]=0x20` 是 add_context 自己栈帧里的**遗留/未初始化值**，不是调用者有意传入的 layer flags。
  §89.368 预注册中"由 render_for_time 栈帧提供"的措辞作废；§89.363/§89.367 把它叫"layer flags"
  也不准确（静态文档已明确 `x25 = Update+0x308` 才是 Update 的 40-bit flags）。

**C. 判词与下一步**
- 本轮**不能**判 A/B/C/D：rft_call 与 prep_bit22 读取失败，预注册的关键前提缺失，判 E。
- 但 prep_entry 的 `node_2c_bit1=0` + `out_bit22=0` 是独立只读复现：
  prepare_layer 没有为 `[sp+0xf8]` 置 bit22，与 §89.367 的字段实测闭合。
- 下一跳排序（仍纯只读）：
  1. 查 add_context 中 `[fp-0xb8]` 是否由更早的栈帧遗留（对照同层调用序列），
     或确认它在本 build 中就是 unset 槽 ⇒ 决定 bit1 setter 是否有可用的上层开关。
  2. 查 prepare_layer 中 `[x19+0x338]` 为何为 1（`0x189494ff0 str x25,[x19,#0x338]`，
     x25=`[x2+0x18]`），以及 x2=0 的入参路径。
  3. 如需判 guard 是否堵，仍需一次带 fix-latch 的写入授权（本轮未做）。
- 状态：胜判 present+scanout nzrgb>0 未达，NOT YET；零写入、零源码/内核/ESP 改动；红线不变。

### §89.370 callerprobe 预注册：按 LR 归属确认 add_context 的真实调用者（2026-12-05 16:2x，跑机前）
承接 §89.369。本轮先撤回一条过早判词，再用只读 LR 归属定案。

**A. 对 §89.369-B 的纠正（静态新证据）**
- `find_bl_xref.py 189429000 360000 189467800` 全 QuartzCore __TEXT 扫描得 **12 个**直接调用点：
  - `0x189467160/0x18946718c` OGL AsynchronousDispatcher::tick
  - `0x1894a10f4/0x1894a1144` Server::render_display_layer
  - `0x1894dc57c` Update::add_context(Context*) wrapper（tail b）
  - `0x189520284` Server::render_for_time
  - `0x18960fea0/0x18960fef4` CARenderUpdateAddContext / AddContext3
  - `0x1896a949c` Server::render_display、`0x1896a9a9c` render_display_context_list、
    `0x1896ac60c` flipbook_render、`0x1896b2e68` replay_render
- §89.368/369 只布了 `render_for_time` 一个调用点，**不能**把 addctx_flags 的 12 次命中归因给它。
- §89.369-B 的"`[fp-0xb8]` 是未初始化栈槽"结论**撤回**，改为待定：不同调用者的栈帧布局不同，
  必须先按 LR 归属确认哪个调用者在跑，再谈该槽语义。

**B. 站点与函数（离线哈希匹配后才跑）**
- `addctx_entry`@`0x189467800`（函数入口，Z0 停在 prolog 前）：读 x30(LR) 作为返回地址，
  减 slide 后与上述 12 个调用点+4 比对；同时读 x0..x3、x1(Layer*) flags、`[sp-0xc8]`（失败单独记 err，
  不影响 LR）。
- `addctx_flags`@`0x189467f90`：读 `[fp-0xb8]`、`x25`(=Update+0x308 40-bit flags)、
  `[x21+0x104]`、`x24` flags。
- 控制点 `server_thread`。本轮**纯只读**，不带 --fix-latch，不改内存/源码/内核/ESP。

**C. 预注册判据**
- A：LR 主要归属 `render_display` / `render_display_layer` / `flipbook_render` / `replay_render`
  （display 直连路径）⇒ 之前盯 render_for_time 的方向偏窄，下一跳改查 display 路径的 add_context 输入。
- B：LR 主要归属 `render_for_time` ⇒ §89.61 的 render 主路径归因成立，继续查该调用点栈槽。
- C：LR 分散在 ≥3 类调用者且无主导 ⇒ 不能单点归因，需按调用者分组分别判。
- D：无 admission/slide/armed、OFFLINE 失配、addctx_entry 零命中或 LR 无法匹配任何调用点 ⇒ 无效轮。
- 判词只描述归属，不等于胜利；胜判仍 present+scanout nzrgb>0，未达 NOT YET。
- 红线不变：不碰 26/27，不灌图案，不改 clear，不替身补线。

### §89.371 callerprobe 结果：判词 B — 经 wrapper 的 render_for_time 唯一主导；纠正静态 BL xref 盲区（2026-12-05 15:59–16:15）
承接 §89.370。跑机目录 `$BUILD_ROOT/qemu/run/probe-callerprobe-20261205-155941`
（15m02s 正常结束，纯只读，无 --fix-latch）。

**A. 原始事实**
- offline 全匹配；admission seen at=290.0 fail=False；armed=True；slide=0x13120000。
- 命中 35：addctx_entry 16 / addctx_flags 16 / server_thread 3。
- 16 次 addctx_entry 的 LR **全部**为 unslid `0x18951ea5c`（slid 后 0x19b51ea5c），无分散。
- addctx_flags：`[fp-0xb8]=0x20`、`&0x28000=0`；`[Update+0x104]=0`、`&0xa=0`；
  `x25`(=Update+0x308 40-bit flags) 与 `[Update+0x308]` 均为 `0x0a0100`；
  `x24_flags=0x01f9a4d070`。
- 首版判读输出 `VERDICT=D NO_MATCHED_LR`，**是判读脚本缺口，不是无效轮**（见 C）。

**B. 重大纠正：静态 BL xref 的 wrapper 盲区**
- `0x18951ea5c` 符号化 = `CA::WindowServer::Server::render_for_time + 3196`：
  ```
  0x18951ea50 add x0, x19, #0x3d0
  0x18951ea54 mov x1, x24
  0x18951ea58 bl 0x1894dc53c        ; Update::add_context(Context*) wrapper
  0x18951ea5c ldrb w8, [x19, #0x22f]  <- LR
  ```
- `0x1894dc53c` 是 `Update::add_context(Context*)` 的两参数 wrapper，内部 `0x1894dc57c b 0x189467800`
  尾调用 4 参数版本 ⇒ 在 4 参数版本入口看到的 LR 是**外层** `0x18951ea5c`，不是 wrapper 内的地址。
- `find_bl_xref.py` 只扫直接 BL/BLR 到 `0x189467800`，因此把 `0x1894dc57c`（tail b）当成调用点，
  却漏掉真正被执行的 `0x18951ea58 bl wrapper` 路径。§89.370 的 12 点表不完整。
- ⇒ 本轮按 LR 实测归属：**判词 B（`RENDER_FOR_TIME_DOMINANT`，16/16）**。§89.370 的"display 路径主导"
  假设 A 未成立；§89.368/369 只布 `0x189520284` 的调用点也是**错点**（那条 BL 本轮未走到），
  所以 srcprobe 在 rft_call 处读 `[sp-0xc8]` 失败不能用来否定 fp-0xb8 来源。

**C. 判读脚本两处工程 bug（已修）**
1. `RET` 表缺 `0x18951ea5c` ⇒ 全部 LR 归 UNKNOWN，误判 D。
2. `named = {k:v for k,v in attrs.items() if k in RET}` 用标签字符串去查**地址整数**键集合，恒空；
   应为 `k in set(RET.values())`。两处修正后重判得 B。
- 这类"判读脚本自身缺口"与 GPU / 渲染无关；凡出现 D/UNKNOWN 必须先查脚本再下语义结论。

**D. 下一跳与状态**
- 真正的运行时调用点是 `render_for_time+0x270 bl 0x1894dc53c`（unslid `0x18951ea58`）。
  下一轮只读探针应改布该点（或 wrapper `0x1894dc53c` 入口），读 Update 对象与调用者栈槽，
  验证 `[fp-0xb8]=0x20` 的真实来源；旧点 `0x189520284` 作废。
- Update 自带 flags `0x0a0100`（bit16/bit8 等置位），但 `[Update+0x104]=0` 仍未带 bit1/bit3，
  与 §89.61/367 闭合；根因链未变。
- 胜判 present+scanout nzrgb>0 未达，NOT YET；本轮零写入、零源码/内核/ESP 改动；
  QEMU 无残留；红线不变（不碰 26/27，不灌图案，不改 clear，不替身补线）。


## 附 §89.572 复查铁律（2026-12-13 15:2x，零烧机）

- **#132 fixed-dsc 才是符号源**：`ipsw dyld a2f $TOOLS_ROOT/ipsw-3.1.752/fixed-dsc/dyld_shared_cache_arm64 <unslid>` 对 CA 全部关键地址可用；
  `$DSC_ROOT/` 那份 `.symbols`=0 是另一副本。别再说"ipsw 对当前 dsc 无符号表能力"——那是指错了文件。
- **#133 0x18952288c = IOMFBDisplay::ignore_update_p**，不是匿名"vt+0x138 谓词"。附5.19.63/66/67 的盲反汇编翻案史到此为止；直接用真名。
- **#134 AccelServer::render_update(0x1894c5eb0) → Display::render_display(0x1894c60e0) → OGL::Renderer::collect(0x18955ef3c)**
  是 **CA OpenGL backend** 链，不是出帧链！collect 仅 0x6c 字节转发尾跳（`br x2`=Renderer vtable+0xd8）。
  **别沿 OGL 追纹理绑定**（15:4x 自查翻案）：display composite 走 Metal（§89.376/§5.19.73 的 QemuMetalRenderEncoder + fixed_frag_lph_cpf），
  OGL 与出帧无关；且 §89.80–227 已把 Metal/wire/frontend 链反复推进过，静态追 OGL = 第三次重复劳动，停。
- **#135 arm64e selref 是 chained fixups**：全 dsc 搜 setFragment* 的裸 8 字节 selref slot 0 命中是**编码盲区**，不是"没有引用"。
  别用"8 字节指针 xref=0"下"没调用"结论（再证 #103/703 行规则的 arm64e 版）。
- **#136 (a) 静态符号化能力 GO，但别用它追 OGL**：撤回 §89.571 把 (a)/(b) 一起判死的措辞——fixed-dsc+a2f+capstone 符号化能力是真的、可用。
  (b) NO-GO 不变。但沿 OGL::Renderer 追绑定是老墙（见 #134），符号化能力另作知识保留，不再据此追 OGL。

- **#137 CA::OGL 就是 Metal 路径，不是 OpenGL 老路（推翻 §89.572.4/#134 的"无关"定性）**：setFragmentTexture 全 dsc 唯一调用点
  在 `CA::OGL::MetalContext::draw`(0x18942bb44..0x18942e650) 内 0x18942d39c。CA 的 Metal 渲染实现挂在 CA::OGL namespace 下，别望文生义判"OGL=OpenGL=无关"。
- **#138 symaddr 批量查询可用**：`ipsw dyld symaddr <fixed-dsc> --in '[{"pattern":name},...]' --all --output out.json`，一次返回上千符号。
  上一轮"symaddr 失效"是命令行精确匹配 + JSON 格式错（须对象数组，非字符串数组），不是工具无能。见 §89.573.2。
- **#139 cpf 纹理绑定判决点**：全 dsc 唯一 `bl setFragmentTexture stub(0x189785e40)` 在 `MetalContext::draw` +6232；
  门控 = `[x25+0x7b]` 的 **bit5**（`tbnz w8,#5`），未置位走旁路永不绑。这是"建了纹理没绑入 pass"的直接机制（§89.376b）。
- **#140 objc_stub 绕过 selref 盲区**：CA 走 `_objc_msgSend$setFragmentTexture...` objc stub 直接 bl，不是 selref 字符串引用。
  盲扫 selector adrp / 裸 8 字节 selref slot 0 命中是方法错，别据此判"没调用"。

- **#138 §89.574 gdb Z1 绑定门控观测 = DRAW_NOT_REACHED（全 0 命中，未坐实）**：4 断点(draw入口/tbnz门控/setFrag/tex旁路)全 0，slide=0xc4cc000。前两轮成功轮 slide=0x1583c000/0x17b20000——疑点=slide可能错。内核源码证 slide 取自 DSC mapping0 与退出进程 pc 无关、取法可靠(前轮被6条交叉验证)；但本轮仅1条CACHESYM无法交叉验证。**读数=0，但不定论**。下一步=加对照断点(BKS Start 0x18f65c834,已知命中4次)同轮验证：对照命中+draw仍0才坐实卡点在更上游；对照也0则本轮作废。方向级再烧机，需授权。

- **#139 §89.575 Z1 对照轮坐实 DRAW_NOT_REACHED_CONFIRMED**：阳性对照 FBSystemShellInit×2 + BKS Start×4 命中(证明slide/Z1/时序正常)，
  同轮 draw 4点(draw入口/tbnz/setFrag/旁路)全0 → 真阴性，§89.574假疑点排除。卡点前移到"CA 为何没调用 MetalContext::draw"；
  §89.573 的 bit5 门控静态真实但运行时未被执行，非当前卡点。与§89.490/568心跳冻结自洽。下一步方向级需授权。

- **#139 §89.576 CA 提交链 Z1 实测**：对照 2+2 命中；`render_for_time` 69、`add_context` 47（lr=render_for_time+3196，vsync_callback 驱动）⇒ **帧心跳/帧事务活跃，推翻 §89.490「心跳冻结」旧定性**；`AccelServer::render_update` 0、`render_display` 0。
- **#140 render_update=0 有两个假阴性疑点，勿下铁证**：(1) 脚本 `len(hits)>=120` 提前 break，窗口仅 t=412~422s（上轮跑 694s）；(2) render_update 是 blr 虚调用，有 Accel/Virtual/Server 三实现(0x1894c5eb0/0x1895bcab0/0x1896a8720)，只装了 Accel；`added_all_contexts`(0x1894b41ec) 也未装。补轮需跑满窗口+全覆盖三实现+对照。

- **#141 §89.577 CA 补轮坐实**：跑满 540s（t=744 结束）；对照 2+2；add_context 5761、added_all_contexts 5727；render_update 三实现(Accel/Virtual/Server)全 0、render_display 0 ⇒ verdict=`REACHED_ADDED_ALL_NO_RENDER_UPDATE`，卡点精确在 added_all_contexts 之后。§89.576 两疑点（窗口截断/虚分派漏装）全排除。
- **#142 render_update 是纯虚 blr**：全 DSC 里 0 个直接 bl 调用三个实现；入口 Z1 断点对 blr 同样命中，故全 0 是真阴性。§89.572 称其为"render_for_time 直接 bl 目标"是批量扫描误判，勿再引用。
- **#143 下一落点**：render_for_time 0x18951eb58 `ldr x24,[x19,#0x488]; cbz → 跳过提交段`；[x19+0x488] 疑似渲染目标，为空则跳过。下轮 Z1 读 x24 实值。


- **#144 §89.578 门控轮判决 GATE_X24_ZERO + 自我纠正**：slide=0x1640000，对照 2+2，跑满744s；
  `CA_gate_cbz`(0x18951eb5c) 命中读 x24=[x19+0x488]=0 属实，但**上一轮把它定性为"渲染目标空导致跳过提交"是误读**——
  x24 只是 objc 消息/通知对象（post_notification），跳过段后仍有大段 blr，不构成零帧卡点。GATE_X24_ZERO 仅旁路读数，非根因。
- **#145 真·Update 投递门 = 两道 blr 虚调用门**：`0x18951ef5c cbz w0` + `0x18951ef74 tbnz w0`（vtable+0xc0/+0x138，
  =ignore_update_p 谓词，§89.490 已证=1，§89.569.1 卡点已后移）。跳过目标 0x18951f2d8 非函数尾是另一段 frame 处理。
  **再烧读 w0 是重复历史，不做。** 生效卡点仍 §89.569.3 cpf encoder 纹理未绑。
- **#146 Update 投递链静态定案（fixed-dsc）**：clone_update×3 + ignore_update_p×2 + finish_update 全 0 直接 bl 调用者
  → 全走 vtable blr（历史匿名 vt+0x138 的根因）。`update_framebuffer`(0x1896e5b3c) 唯一调用者 0x1896db394
  **在 IOMFBDisplay::clone_update 函数体内(+4656)** → 它是 clone_update 内部调用，非独立投递步骤。
  IOMFB::clone_update=0x1896da164。静态到此为止（vtable 运行时对象类型需运行时取值）。


- **#147 §89.579 场景差异假设否证**：Z1 7 轮全用 esp-sbearly-tick1b+keystore argv。与 surface28 的 diff：
  boot-args 都带 sheng-gpu-addon=1/offline 全套/AMFI 全放开，仅 native_sb_tick=1 vs 300、bksq/task_sample 观测旋钮不同；
  kernel md5 不同但同技术路线。**"场景不同致 draw 全 0"不成立**，Z1 负结果有效。
  **但不得反推 cpf 卡点坐实**——§89.578 那句"权威卡点=纹理没绑"是旧表述，见 #148。
- **#148 回声室撤回（关键）**：§89.376b"800×600 纹理没绑入 display pass"早在 §89.377.A 被推翻——
  那是 drawable/输出目标(color attachment)，本就不作 fragment 采样源。当前缺口正确表述 =
  **client 内容→server fragment/uniform 跨进程翻译层未产可合成内容**（fragment/vertex 全零、Update vector 恒空、
  setFragmentTexture 零、drawable 已建已 wire）。clientdraw 链 §89.379/380/382/383 反复翻案，
  §89.383 对照命中但绘制入口零命中，保留样本量/进程归属两项余地，未铁证。
- **#149 不再重复**：同型 Z1 门控轮(client 提交链负结果已穷尽)、clientdraw/contentprobe 重跑(§89.382 修工具后 §89.383 已答)
  均无增量。未判决点=跨进程翻译层/client UI 为何不产内容，需新 instrumentation 视角，方向级须授权。


- **#150 §89.580 新落点（全 HANDOVER 此前零出现，非重跑）**：`CARenderServerProcessClientMessage`=0x18955864c、
  `CAIOSurfaceCodingProxy` init/encode/decode=0x1895b0240/0x1895b0350/0x1895b0340、
  `IOSurfaceCreateMachPort`=0x1a85f8b04、`IOSurfaceLookupFromMachPort`=0x1a85f4dd4。
  9 断点全 accepted，对照 2+4，跑满 744s。方案见 PLAN-跨进程翻译层IPC观测-20261213.md。
- **#151 verdict=IPC_MESSAGE_NO_SURFACE_PAYLOAD（正反双证）**：`ProcessClientMessage`=4
  （lr unslid=__dispatch_client_callout+16 ⇒ server GCD 回调；x1 unslid=CA::Context::client_port block_invoke）
  ⇒ **消息确实到 server 并被处理，否证「消息没到」**；IOSurface 编码/解码/Mach port 传递全 0
  ⇒ **消息里没有位图内容**。结合 §89.386/388 ⇒ 不是跨进程丢包，而是 client 未产可编码位图。
- **#152 保留项 + 不再重复**：CAIOSurfaceCodingProxy 非唯一可能编码路径（但两条 Mach port 载体也全 0）、
  样本量 4 次、单线程视图不定进程——故未升铁证。禁止再烧 IPC 边界矩阵 / 同型门控轮 / clientdraw / contentprobe；
  下一步 = client UI 为何不产位图（方向级，须另行授权）。


- **#153 verdict=SURFACE_NEVER_BOUND（Z1 surface 绑定轮，用户授权）**：`gdbz1-surfacebind-20261213.json`；
  slide=0x4e2c000，8 断点全 accepted，对照 FBSystemShellInit=2 + BKSDisplayStart=4 命中，跑满 540s（elapsed=750.1s）。
  Metal/Metal_volatile/GLES/SW/Null 五个 set_surface + draw **全 0** ⇒ server 从未把任何 surface 绑进任何渲染上下文。
  方案 PLAN-client-surface绑定判决-20261213.md，脚本 tools/run_gdbz1_surfacebind.py。
- **#154 静态自查排除漏装假阴性**：CA::OGL 共 7 个 set_surface 变体，漏装的 2 个经纯 Python capstone 反汇编
  （tools/_probe_setsurface_aux.py，不经 ipsw——ParseAllObjc 在 split cache OOM）确认：
  基类 set_surface_volatile(0x1895edae0)=空桩 mov+ret；cache_set_surface(0x1894ffe70)=缓存记账，均不绑 surface、不调主入口 ⇒ 判决成立。
- **#155 教训 + 下一步**：ipsw disass/a2f 在本 fixed-dsc split cache 上 ParseAllObjc OOM（非系统内存不足，11Gi 空闲）；
  静态核实改用现成 `_dsc_disasm.locate` + capstone（纯 Python，可用）。不再重复：surface 绑定矩阵/IPC 边界矩阵/同型门控轮/clientdraw/contentprobe/glyphprobe。
  缺口坐实在"server 未绑定任何 surface"，下一步方向级（须另行授权）：区分 client 未产可绑 surface vs server 绑定前置条件失败。
  胜判双 nzrgb>0 仍 NOT YET。


- **#156 §89.582 纯静态核实（用户"那你继续"）**：零烧机；`_probe_ipc_decode.py`/`_probe_addcontext.py`（locate+capstone）。
  IPC 入口 `process_client_message`(0x18955864c) = 校验/错误上报 wrapper（objc stub + post_notification），无静态可见内容组装 ⇒ 印证 vtable 墙，停挖。
- **#157 澄清老结论矛盾（重要）**：§89.577「add_context=5761」是**函数入口次数**，不是写入数。静态反汇编证明 add_context 内
  到达写入点 `bl 0x1894b4f60`(Update+0x1e0 list) 前要过 `cbz x24`/两道 bl 判真/`fcmp`/`tbnz [x21+0x308]bit2` 多道门，
  失败汇聚 0x189467924(清0+通知)不写 ⇒ **入口≠有效写入**，解释"入口高频 vs Update vector 恒空/nzrgb=0"并存。禁止据此误判"Update 有内容、卡点在下游"。
- **#158 边界 + 不再重复**：门的实际取值/写入内容须运行时读寄存器或 instrumentation（方向级须授权），静态到此为止。
  不再重复：IPC 入口静态深挖、add_context 门控静态再扫、同型 Z1 门控轮、surface 绑定矩阵、IPC 边界矩阵。
  当前权威卡点不变（§89.569.3 cpf encoder 未绑纹理；§89.581 server 从未绑 surface）。胜判双 nzrgb>0 仍 NOT YET。


- **#159 §89.583 纠错（重要）**：§89.582.2/#157 的"写入点 bl 0x1894b4f60"是误判、撤回——a2s 实查它是 `invalidate_backdrops`，
  且不在 add_context 的 49 个 bl 目标内。真写入链 = 三道门(0x189468474/0x18946840c/0x189468310)全过 → `bl 0x189453cbc`(add_included_context)。
- **#160 UPDATE_HAS_CONTEXT（烧机实证，零 guest 改动）**：`gdbz1-updatewrite-20261213`。slide 0x166b8000，7/7 Z1 accepted，对照 2+2 命中，跑满 745s。
  入口 add_context=3863；三道门 3822/3829/3815（几乎全过）；写入点 add_included=3817>0 ⇒ context 引用确被写进 Update。
  强自证：4 条命中 lr 减 slide 后逐字节 = 静态 bl+4 返回点（0x1894678b4/8d0/8f4/908）。nzrgb=0。
- **#161 边界（防新误判）**：写入的是 context **引用**，非位图/纹理内容。"Update 有骨架"≠"有可采样位图"。
  推翻 §89.582.4/#158"写入点从未执行⇒恒空"极端解读，但与 §89.569.3(encoder 未绑纹理)+§89.581(server 未绑 surface)自洽：骨架进 Update、内容注入仍缺。
  写进 Update 的 context 内有无有效 layer、encoder 为何不绑 = 用户 VA 运行时值，须 instrumentation（方向级须授权）。
  不再重复同型 Z1 门控轮/surface 矩阵/IPC 矩阵/门控静态再扫。胜判双 nzrgb>0 仍 NOT YET。


- **#162 §89.584 文档自查（用户质疑准确性）**：零烧机只读复核。① §89.582.2 错因 = 凭片段望文生义 + 未交叉检索——CHECKLIST 第2329行 §89.350 早有正确结论(invalidate_backdrops 不填充 vector)，写判词前必须全文检索函数名。② §89.583 纠正本身也过头：§89.583.2/5"唯一写入 included-context list"撤回——反汇编 add_included_context 只证"更新 Update 多字段(x21=x0)+context 引用计数/链表操作"，函数名≠已证语义。③ 保留硬事实：两地址 a2s 两次一致、49 bl 不含 0x1894b4f60、计数与 lr=bl+4 自证。④ 准确表述：context 处理链高频执行、Update 字段被更新 ≠ 有可采样位图；与 §89.569.3/581 自洽，nzrgb=0。⑤ 防再犯：下语义判词前 CHECKLIST 全文检索函数名；handle/invalidate/backdrop/included 类符号先反汇编确认写入目标；结论分"实测事实"与"语义推断(待证)"两层写。


- **#163 §89.585 自查第二轮（回声室回流，重要）**：① §89.581/583/584 反复写的"权威卡点=cpf encoder 未绑 800x600 纹理"是**已作废措辞**——§89.377.A(12-05)早证该纹理是 display drawable/color attachment 本就不作采样源；§89.579.D 已撤回过一次，因文档乱序追加又回流。一律不再引用。当前唯一站得住的缺口 = **client 内容→server fragment/uniform 跨进程翻译层未产出可合成内容**(fragment/vertex 全零、setFragmentTexture 零、可合成内容恒空、drawable 已建未采样)。② "Update vector 恒空"精确定义 = `[Update+0x1c8]/[+0x1d0]`(BackdropState 地址对)恒 EMPTY(§89.350/352)；§89.583 的 add_included_context 写的是 +0x250/+0x288/+0x298/+0x304 等**不同字段**，3817 次命中不与"恒空"矛盾，也不能说"推翻恒空"——§89.583.5 该措辞撤回。③ 防再犯四条：下语义判词前 CHECKLIST 全文检索函数名/措辞；handle/invalidate/backdrop/included 类符号先反汇编确认写入字段；声称"推翻"前确认引用的是结论当前版本非作废旧表述；结论分"实测事实"与"语义推断(待证)"两层。④ 文档准确性：一手数据(地址/计数/lr自证/nzrgb)可靠，语义层出过三次望文生义/回流均已更正。⑤ 下一步(需授权)：A 用 TTBR0 补丁增强 gdbstub 读 server Updater fragment/uniform 实际内容；B instrumentation(预置 hook/可读写用户 VA 后端)。不再重复同型 Z1 矩阵与 cpf 静态深挖。胜判双 nzrgb>0 仍 NOT YET。


- **#164 §89.586 TTBR0+Z1 读 Update 字段（工具进展，无判决）**：选 A 路。首轮 `CONTROL_MISSED_INVALID` 作废（TCG 启动慢 slide 203s + g 包阈值 bug 34*16≠536），修 g 阈值=33*16+8、窗口 540s 重跑。有效轮：slide 0x1148000，7/7 Z1 accepted，对照 2+2，跑满 744s；三 UP 断点 x0 同一 Update 对象 0x16fd22290、el=0（EL0），字段采样 145/142/109 次、0 读错误 ⇒ **TTBR0+Z1 读用户态对象字段工具链路实战可行（实质进展）**。
- **#165 verdict 撤回（第四次同类望文生义）**：脚本判据用 [Update+0x1e0]=1 判"有 context"撤回——静态反汇编证 add_context 对 Update 读写的是 +0x48/50/300/104/308/240/244/1d0/1c8 等，**无 +0x1e0/220/250/288/298/304**；我据 §89.582/583 文字描述套偏移、未静态确认写入目标，又犯 §89.584/585 同类错。§3491 的 +0x1e0 是 Server 对象标志非 Update。唯一确证 [+0x220] 链表头入口恒 0 但可正可反（生命周期清空）不判决；[+0x1c8/1d0]=0 是 backdrop 恒空老结论。**防再犯**：读字段前必须静态反汇编确认偏移在该函数体被读写+对象基址语义，判据每字段要有静态出处。权威卡点不变（§89.377/585 跨进程翻译层不产内容），双 nzrgb>0 仍 NOT YET。下一步需授权：先静态定"哪偏移何值=有可合成内容"+选帧间峰值时机。


### #166 "新落点"不能用 grep 命中数判定（2026-12-14 §89.587 第六/七次回声室）
本周第 6–7 次：本轮以为发现 ignore_update_p 字段(bit4/latch/byte2)和 Update+0x104 bit1/bit3 两条新路，结果 §89.61/362/373 早已实测闭合（第20228/2535行 12-13 刚读 +0x104=0&0xa=0）。规则：grep 命中少 ≠ 没测过（乱序追加+只出片段）。主张"新落点"前必须完整读该符号所在主题的全部相关节 + CHECKLIST 全部相关 #，不得用片段计数当判决。

### #167 ignore_update_p 全链已封顶，禁止再实测（2026-12-14 §89.587）
字段实测 §89.61 闭合：bit4=1/w9=0/latch=0/byte2=01(eq=False)⇒ret=1⇒投递跳过。CHECKLIST #147(#147 --fix-flag 方向反了：bit4=0 才直接返回0)/#148(strb latch 在 0x1895228c4 自己写,不是外部状态)/#149(禁止中途快照否证,系统 t≈570–700 才稳定)是现成防错条目。--fix-latch/--fix-flag/写 bit1/bit3 全做过并否决（§89.362/518、第19284行）。任何再测这些字段的轮次都是回声室。

### #168 用户授权"继续"不等于授权方向级 instrumentation（2026-12-14 §89.587）
"授权+继续执行任务"承接的是 §89.586.5 的"静态定字段+跑第二轮字段轮"。静态审查发现字段全是老路后，正确动作是停手报告（红线：不用假动作制造进展），不是改跑 instrumentation 或重编内核。方向级（预置 hook/可读写用户 VA 后端/改 addon 源码）必须用户单独明确授权，不因"继续"二字自动获得。


### #351 glyphprobe 历史用 Z0 封顶于 E14≠没产字形（2026-12-14 §89.588）
§89.400 两轮判"无判别力、走死"是工具够不到（后装 Z0 + 单线程视图 + E14），不是"没产内容"。§89.588 用 Z1（host 侧 TB 断点，命中即执行、不读 guest 内存、覆盖所有 vCPU）重开，历史两重限制都已解除。禁止再把 §89.400 的"无判别力"读成"没产字形"的负证据。

### #352 判断"函数是否被调用"只有本地执行流断点作数（§89.567/588 再证）
send-path 快照 0 帧、串口符号名 0 命中、gdb m 读内存 E14 都不能判"未调用"。§89.567 Z1 抓到 BKSDisplayServicesStart（推翻"t<100 不调"）、§89.588 Z1 抓到字形站点 0 命中——都是本地执行流断点的结果。今后"某函数没执行"的判决必须来自能覆盖目标执行流的断点，且要用阳性对照证明工具链有效（本轮 FBSystemShellInit×2 + BKSStart×4 + client_commit×3/4）。

### #353 首次正面实测：client CPU 字形光栅化路径零执行（2026-12-14 §89.588）
> ⚠️【2026-12-14 审查复盘补标】本条"支持 client 没产可合成位图"**撤回**，同 #354：§89.396 已证 CA 走 IOSurface/tile/atlas 真内容。仅保留"CPU 字形路径窗口内零执行"这一手事实。
两轮不同 slide（0x14bf0000 / 0xa96c000），5 个字形判决点（ripc_drawglyphs/glyphbuilder_lock/glyphbitmap_create/glyphbitmap_simple/aa_cache_render）全 0，client_commit 多次命中。判据 CLIENT_NO_GLYPH_RASTER。边界：只判"观测窗口内、client 事务活跃时该路径未执行"，不升级为"client 永远不产字形"铁证（窗口外/启动瞬间可能）。与 §89.377/581/580 闭环，支持"client 没产可合成位图"。脚本 bug（cmd 缺默认值致 window_full=False）已修，R2 干净复现。


### #354 backing-store 绘制四入口 Z1 正面复验零执行（2026-12-14 §89.589）
§89.383 的四入口零命中原本是 Z0（单线程视图 + E14 封顶），本次换 Z1（覆盖所有 vCPU、命中即执行、不读 guest 内存）两轮不同 slide（0x1ed3c000 / 0x91f4000）正面复验：setNeedsDisplay×2 / drawInContext / CGBitmapContextCreate 全 0，对照 FBSystemShell×2 + BKSStart×4 + client_commit×3/4 命中，判据 CLIENT_NO_BACKING_STORE_DRAW。解除了「Z0 伪零」疑点；【16:xx 撤回】原"支持 client 未产可合成位图"措辞错误：§89.396 事实表已证 CA 走 IOSurface/tile/atlas 真内容，"client 无内容"=证据不足/已撤回；四入口零命中仅排除 CPU 绘制路径（见 §89.590）。边界：只判窗口内该 VA 未被任何 vCPU 执行，不升级为「永不产」铁证（窗口外/启动瞬间可能）。R1 因收尾 socket.timeout 致 window_full=False 已另存作废、修 bug 后 R2 干净复现。脚本收尾异常路径必须统一计算 window_full 标志，否则判决虽实质跑满仍留瑕疵。


### #426 形态 III vtable 静态预研出局（2026-12-14）
- 9 个投递链函数地址在 fixed-dsc 主 cache 数据段 0 命中（精确 + PAC-mask 两轮），
  仅在 `.dyldlinkedit`/`.symbols.real` 的函数指针符号（`_ptr.` 前缀）出现——**无静态常量 vtable 表**。
- 加 §89.577 render_update 运行时全 0（真阴性）⇒ 形态 III 既静态不可行、又无运行时判决力，出局。
- 教训：排序前先查"该函数是否真的执行过"（§89.577），再查"静态能否定位"——
  两道任一失败即不烧该轮。避免用"能读 vtable"当增量假动作。


### #427 instrumentation 三形态排序执行判决全出局（2026-12-14）
- III vtable：函数地址只在 _ptr. 符号、无常量 vtable 表 + render_update 运行时全 0（§89.592）→ 出局。
- II 内核 paydump：CA command 走 XPC mach service（com.apple.CARenderServer），不经内核 send-path，
  cfpay 轮 CARenderServer 零命中（§89.505.1.2）→ paydump 够不到 → 出局。
- I server hook：平台二进制不可注入 + ProcessClientMessage 是 objc/vtable wrapper（§89.486/487/582）→ 出局。
- 纪律：三条全部静态封死后不硬推假动作轮；转收尾报告或用户指定全新方向，不自行开工。


### #428 UNSTICK 唤醒后深挖:真实卡点=HomeKit HMB 查询(非 CFPrefs)(2026-12-14)
- 唤醒后 SpringBoard 立即 BRK 崩溃(signal5/ec0x3c/x0=0x10004003),§89.536"不推进"定性漏记崩溃。
- 卡住 pc 0x1cbc08b58 符号化 = HMBModelInfiniteQuery initWithSQLPredicate+76(HomeKit SQL 查询),
  lr=HMBModelCloudReference initWithCoder;多进程(SB/cfprefsd)多线程复现 49+ 次。
- 教训:深挖唯一改变过系统状态的实验的"唤醒后区间",比再烧同型观测轮更有增量;
  a2f(start/end 自洽)+多进程交叉验证,避免单次 a2s 望文生义。
- 边界:采样等待点≠因果铁证;HMB/HomeKit 全文零命中=全新方向,需下一步查等待源。


### #429 offline-hid-home 不是 HomeKit（2026-12-14 望文生义纠正）
- `offline-hid-home` = HID 的 Consumer Menu/Home **按键**离线输入源（`probe-darwinboot-xnu.py:113`），与 HomeKit/家庭数据模型**无关**。
- 禁止再用"boot-args 带 offline-hid-home=1 所以 HomeKit 应被 bypass"这种望文生义推理；内核无任何 bypass HomeKit/HMB 的 boot-arg。
- 配套：SBOTHER tag 归属必须读 header 的 `comm=` 确认，不能凭 P69 注释（那是早期 lsd 轮）推断；本轮 tag=147=SpringBoard 已实证。


### #430 第 10 次回声室：网络调研结果需先比对 HANDOVER 再当新发现（2026-12-14）
- xVanTuring 链条/stand-in/definesDisplayBounds/springboard plist/补偏好 —— §89.483–558 全部走过并判决（stand-in 生效 §89.490、plist 4 轮 §89.516、seed 单变量 §89.558）。网络调研"发现"这些时必须先 grep HANDOVER，禁止当新方向重做。
- 网络 deep 调研 + WebFetch README 是有效的**外部佐证**，但不是"新进展"来源；本项目的真实增量来自一手日志/静态反汇编（如 §89.594 HMB）。
- 参考项目定位纠正：ref/Stela-main 不是 iOS 项目（是 x86 跑 macOS 的 UEFI + arm64e JIT）；同版本成功项目是 xVanTuring/UniXNU-qemu（iPadOS 17.7.11/21H461）。


### #431 homed stand-in 方案被静态+反证否证（2026-12-14）
- HMBModelInfiniteQuery 函数体全 objc stub（0x1ce078xxx）+ HomeKit 内部（0x1cbc4/7xxxx），与 CA/BKS 显示链无静态连接（`_static_hmb_callers.py`）。
- 成功项目 xVanTuring 同版本 17.7.11 完全无 homed 处理却能出帧 ⇒ homed 缺失非出帧必要条件 ⇒ 造 homed stand-in 不治卡点，不启动。
- HMB 等待保留为并行/次要等待，不升级为出帧卡点。
- 重申：DYLD_INSERT_LIBRARIES 对 SpringBoard 无效（platform binary，§89.503），禁止再提 libsbinject 方向。


### #432 BKS 返回码运行时推翻静态 -0x134 推断（2026-12-14）
- GetMainScreenInfo 第一次调用 w0=0（成功）×3，重试/失败分支全 0 命中（两轮独立 boot）⇒ §89.561 的"返回码 -0x134→重试→brk"静态推断被运行时推翻。
- 教训固化：static 反汇编看到的错误分支≠实际走的分支；凡"静态链条推到某失败码"必须运行时读返回码确认，否则又是一个望文生义。
- 脚本 bug 复发已修：socket.timeout 外层异常跳过 window_full 赋值——统一移到 try/except 后按 DEADLINE 置位（第 3 次同型，见 glyphprobe/backingstore R1）。


### #433 display 查询链运行时证明完全正常（2026-12-14 重大判决）
- GetMainScreenInfo 深层 reply 返回码 `[sp,#0x1c]`=0x5b91d7（正常 reply id，非 0x47）×3；输出参数宽 800/高 600/1.0 ×3；上层 w0=0 成功。一轮干净（window_full=True, read_err=0）。
- §89.561 静态失败链（0x47→-0x134→brk）与 provider 全 NULL 假设被运行时彻底推翻。静态错误分支 ≠ 实际执行分支。
- 卡点从「display 查询失败」正式移到「拿到有效 800×600 info 之后」的 context 创建/CA 跨进程翻译层。零重编用 TTBR0+Z1 读 EL0 栈（替代重编 native_paydump）。

### #434 WAKE 探针重编判决轮无效：重编总闸门第 N 次实证，勿再重跑（2026-12-14 23:4x）
- 补 `native_p50_wake_note()` 探针（纯观测、stage=1/2/3 跑前写死）+ 重编内核 90eb5ec3（探针字符串已编入），判决轮 `probe-wake-verdict-20261214-232818` **无效**：900s 串口零增长，createsurf 确定性 panic。
- panic 与 §89.519.3 **同一**：`NLDM:createsurf globalB=fffffff005d3dbb0` 后 pc=`0xfffffff00beb258c`(=OSSymbol::withCString 写死 VA) 数据 abort。非探针 bug，是重编破坏驱动绝对地址。**结论：重编路线作废，不要再"改内核→重编→烧机"攻 completion/WAKE**。
- 陷阱澄清：现役 e713e06c 带 P50 探针且能跑 ⇒ 不代表"重编可行"；§89.520 已定案编译链非确定性、保布局重编不可行，e713e06c 是不可复现的幸运布局。
- 已恢复 sys_ulock.c 为 fe67743d（编译树+D 盘副本），基线内核 e713e06c 未动。补丁/脚本/日志在 D 盘 patches/ 与 tools/，可复核。
- WAKE 侧观测仍空白（不证实不证伪）。现役内核无 unfair-lock WAKE 探针（P70WAKE 已删、P71 仅 semaphore、P70PORT/WQ 是 port 快照）。下一步若做须方向级授权，优先 gdbstub 断 ulock_wake 读寄存器（先解决函数 VA），不再重编。

### #435 现役内核自带符号表 + 短轮否证勿泛化 + 高频 syscall 不可断（2026-12-15 09:2x–10:0x，零烧机）
- **纠错**：现役 e713e06c 自带 52910 个符号，`ulock_wake=0xfffffff00bd6ca68`/`sys_ulock_wake=0xfffffff00bd6c734`/`native_p50_note`/`p50_tab` 全现成。上轮"现役无符号、带符号内核被重编覆盖、必须另找 VA"是错的——那是把今天重编的 unstripped 当唯一符号源。**gdbstub 断内核函数的 VA 障碍不存在**。
- **但不要断 ulock_wake**：全系统高频，Z1 每次命中停 CPU+RSP 往返，900s 几十万次命中拖垮 TCG；且 Z1 命中≠卡点（§89.382/467）。不是"先解决 VA"而是"高频断点不可判"，后者无解。
- **§89.601.7 短轮否证勿过度泛化**：v2 短轮(420s)的 0x15c=dyld 早期锁竞争、被正确否证；但 v3 长轮(960s)的 0x15c **全程存活**(32 采样,行1335→18145)，248s 起进入 wqt=2 新等待态到轮末，700s p50_tab 主线程 owner=0x15c ⇒ 是有效持锁者候选。此前因过度泛化被丢弃，已恢复。两轮内核不同(e713e06c vs v3)，勿混采样。
- **P50 表打印门控**：只 `why="stall"`(主线程 recv 60s 不动, mach_msg.c:1325/1330)才打印 p50_tab；`native_sb_tick` 的 "recv" dump 不打印。completion 轮 P50T=0 是主线程一直 recv 未 stall，非探针坏。v3 轮有表是 gdb RSP 直读内存。
- 胜判仍 NOT YET，零帧未变。未闭环：0x15c 后期 pc=unslid 0x1cb779970 落在 udf 区、lr 无 CACHESYM，函数归属待一次 P118F 完整栈回溯+符号化（未做）。详见 HANDOVER §89.601.10。

### #436 榨已有日志优先于烧机 + dyld cache 多 image base 不可当单一（2026-12-15 09:5x，零烧机）
- **教训1：动手烧机前先查日志是否已有数据**。上轮(§89.601.10)写"需另做一次 P118F 完整栈回溯(未做)"，其实 v3 轮 serial.log 早有 P118F 1650 条——sleh.c 662-737 内核沿用户 x29 链抓的完整 lr 栈。`P118F t=` 与 `SBOTHER idx=` 同源同 i 循环，0x15c 恒 idx=1 ⇒ `tag=147 t=1` 300 帧=持锁者完整栈。纯离线符号化即闭环，省一轮 900s。
- **教训2：iPadOS dyld shared cache 有 3354 个 image，unslid 地址必须按 `_dsc_images.py --list` 各 image base 逐地址定位，不能拿单一 base 减**。上轮把 pc=0x1cc0bc970 用 kernel base 0x1cb77f000 算成 0x1cb779970 落 udf 区、误判"符号化歧义"——错。正确：slide=0x93c000 后按 image 表定位，0x15c 稳态栈=CoreServices+0x13228→CF+0x85f1c(NSSet 枚举)→FrontBoard+0x541ac→libdispatch(block invoke trampoline +0x62cc0)→libsystem_platform，14 帧重复 20 次恒定。
- **定论**：0x15c=GCD worker，正执行一个 FrontBoard/CF/CoreServices 的 block；700s P50 主线程 0x11d 锁 owner=0x15c ⇒ 主线程等的锁被卡在 GCD block 的 worker 持有。与 §89.462 workq 死锁同构但对象不同（首次在 SpringBoard 持锁者自身栈坐实）。
- **边界**：定位层闭环≠修复；block 具体等哪个 service/port 仍空白。胜判仍 NOT YET 零帧。工具 `tools/_sym_015c_holder.py`/`_sym_015c_images.py`。详见 HANDOVER §89.601.11。

### #437 P50 表要整表读，别只看一行；0x11d↔0x15c 是 unfair_lock 双向环（2026-12-15 10:0x，零烧机）
- 上轮只看 p50_tab 里 tid=285 那一行就断言"0x15c 单方持锁"——错。整表读发现 v3 700s：slot0 tid=285 等锁 0x1f517d580 owner=348，slot2 tid=348 等锁 0x1f51c0878 owner=285 ⇒ **双向环**；v2 短轮同构（不同 slide 不同 addr）⇒ 跨轮一致。另有 458/449/451、581/645/582 多组环。教训：判 P50 先整表列出所有行再下结论，勿锚定单行。
- otid 来自内核 ulock_resolve_owner(value) 从锁值解码，可信。主线程 0x11d 同时 ith=0x10004001 wqt=3（§89.595 HMB/HomeKit port 等待）+持锁 B 被 0x15c 等；0x15c ith=0 wqt=2（turnstile）。两机制并存不矛盾。
- 仍非修复：找到环≠知道谁该放锁；不追 service 名(§89.473 翻案)、不 gdb 解 wq→port(§89.595 走过)、不重编(§89.601.9)。胜判 NOT YET 零帧。详见 HANDOVER §89.601.12。

### #438 TCG 语义假设被成功项目一手反证 + 解开 ulock 环被强唤醒轮预先证伪（2026-12-15 10:4x–11:0x，零烧机）
- **不要再做"TCG ulock/futex 语义审计"**：本地成功项目 xVanTuring run-qemu.py 原文与我方逐项一致——`cortex-a710` + `tcg,tb-size=384` + `-smp 1` + 6144MB + 同 QEMU virt。它在此配置下靠 stand-in 就出 CPU 帧。**同 TCG 同核同参数能出帧 ⇒ TCG 语义不是我方零帧原因**。§89.601.8 路线 α 的这一治本候选封顶。
- **"我方 -smp 1"不是新发现**（HANDOVER 3646/3675/3689 早记），成功项目也 smp=1；本轮一度当突破口，动手前自查拦下（§89.587 回声室谱系）。解释机制前先核对 smp/命令行等环境事实。
- **不要再设计"解开 0x11d↔0x15c ulock 环 / 注入 wake 破环"**：§89.536 已对同一主线程 tid=285(0x11d) 做 clear_wait 强唤醒（kr=0/woken=1），SpringBoard 仍未推进到 display/context。解开环=强唤醒的症状层变体，预先证伪，且需改内核红线。
- 净状态：无剩余有证据支撑的治本路径。封顶清单见 HANDOVER §89.601.13。胜判 present+scanout 双 nzrgb>0 仍 NOT YET 零帧。真正的空白是 H2（context 为何不提交），无可执行抓手；进程内观测已封死。不再烧同型机。
- **【2026-12-15 13:3x 就地撤回本条末段】**：「无剩余路径 / 无可执行抓手 / 进程内观测已封死」三句已被 §89.601.14/16 推翻——TTBR0 是 QEMU host env 门控、从未被拆，读+写用户 VA 能力都在（§89.506/521/586）；Z1 host TB 断点 A/B 12/12 可用（§89.567）。空白 H2 仍在，但**不是"无抓手"，是"缺一个打在 context 提交那一刻的判决点"**。封顶清单以 STATE-LEDGER 第 5 节为准，不再以 §89.601.13 为准。

### #439 开工前必读 STATE-LEDGER：方法层总闸门（2026-12-15 13:3x）
- **背景**：HANDOVER 21814 行 append-only、乱序追加，grep 只出片段、命中少 ≠ 没测过（§89.587.2），过去一月把历史已闭环结论当"新发现/新封顶"至少 11 次。12-14 REVIEW 只复盘十二月、且自身 §5 已被后续翻案部分推翻，不能当权威。
- **新增单一事实来源**：`$PROJECT/STATE-LEDGER-有效结论账本.md`（SSOT），集中记录：当前有效结论、全部已作废结论（#1–15 带撤回出处）、互斥叙事对账（§89.585.1/601.4/255.43）、已封顶路线、工具能力、元层可达性。
- **强制流程（每轮开工第一步，优先级高于一切 grep）**：
  1. 先读 STATE-LEDGER，而不是 grep HANDOVER/CHECKLIST。
  2. 凡主张"新落点/新方向"，先查账本第 3、5 节是否已作废/封顶——命中即当场撤回，不进方案、不烧机。
  3. 凡下"卡点/根因/封顶"判词，先查账本第 4 节是否与互斥叙事冲突——冲突必须写清谁取代谁、依据是什么，不许各封各的顶。
  4. 判决轮判据先写先自测、跑完不许改（#165/#248/#285）；复刻有效轮全参数对齐（#249）；进程存活判据直接 grep EXECOK（#151/#268）。
  5. 每轮结束若结论变化，**先改 STATE-LEDGER 再改 HANDOVER**，保证 SSOT 不被 append 稀释。
- **本次同时纠正**：§89.601.14 曾"恢复 §255.43 为有效"，未对账 §89.456.7-3（12-08 已判其框架过时、不能套用当前真插件路线）。净判定：sel=3=0 数据有效，但"CA 不建 layer"框架过时；A(翻译层) 与 C(sel=3) 是同一断点不同层的表现，非两堵墙（账本第 4 节）。

#440. `nzrgb>0` ≠ iOS 出帧——判读层假阳性（2026-12-15 observer-clean-163608 实测，血的教训）
- **经过**：observer-effect 第 2 轮有效跑满 900s、30 张 screendump 全部 nzrgb=351210/73.17%，判读器第 2 版直接报 BRANCH1「observer effect confirmed」。差点当突破上报。
- **为何是假的**：30 张 sha256 **完全相同**（静态帧缓冲，900s 一像素未变）；肉眼转 PNG = **DarwinBoot 引导菜单**（"source 4K XNU"+kernel 参数表+绿条白字），不是 iOS GUI。历史 verify-fb-20261113 那张 73.186% 是**故意灌的测试图案**（红条绿方块）。两者都满足 nzrgb>0。
- **规则**：(1) 任何 screendump 判"出帧"前，先查整轮 sha 是否全同——全同即静态帧、直接 INVALID；(2) 非黑像素计数只是必要条件，**必须内容鉴别**（是 iOS GUI 还是引导菜单/测试图案）；(3) 这与"不灌图案凑非黑"红线同源——假阳性不来自灌图案也会来自本就存在的 boot menu；(4) 已修 `judge_observer_clean.py` 加 `static_all_same_sha` 判据。真胜利仍是 present+scanout 双 nzrgb>0 且内容为 iOS GUI。

### #441 闸门前移到"提出前"：方案先在账本对账，命中就不提（2026-12-15 17:1x）
- **病根**：#439 规定"开工前读账本"，但实际顺序是"先想方案→说服自己→查证→撤回"。每轮以撤回收尾、消耗授权，因为闸门装在执行前而非提案前。
- **规则**：任何"新方向/新方案"在对用户说出口之前，先查 STATE-LEDGER 第 3、5 节。命中作废/封顶就**不提**。闸门前移一步，撤回不该占用用户一轮注意力。

### #442 判据必须带负样本自测：判据对已知"不算胜利"的样本返回真即无效（2026-12-15 17:1x）
- **病根**：`nzrgb>0` 判据从写下就是错的——引导菜单/测试图案都满足，烧了两轮 + 一次假阳性才发现。#165/#248"判据先写先自测"缺了"用什么自测"。
- **规则**：写任何出帧/成功判据，必须同时指定一个已知负样本（DarwinBoot 引导菜单图、灌的测试图案），判据对它返回胜利⇒判据无效，先修判据再跑。负样本自测零成本，当场抓语义错误。

### #443 生成层：因果表驱动，禁止 grep 驱动（2026-12-15 17:1x）
- **病根**：一个月来只有否决系统（账本/判据/假阳性防御），没有生成系统。封顶九条是"九种观测手段"不是"九个证伪的因果假设"。grep 只答"做过什么"，永不答"还差什么"。
- **规则**：从断点往上游建因果链表，每环节标【已检验(出处)】/【未检验】/【已翻案】，**只对【未检验】环节设计方案**。把已检验环节重包成新方案＝回声室（#439 拦）。
- **目标函数**：目标是"出帧"不是"不误报"。否决层保不误报，生成层推进度；“停”必须来自因果表全环节已检验，不能来自"我只会否决"。用户已明确授权：敢想敢做、自制工具allowed、错了即改并保证不重犯。

### #444 判据通道先对齐再判据：screendump 抓的是 boot framebuffer，与 iOS 出帧无关（2026-12-15 17:3x）
- **病根**：observer-effect 判决轮（PLAN + judge）全篇用 `screendump PPM nzrgb` 判出帧，但历史 §89.240 早在 11 月就写明"验证像素只能靠 guest swap surface 内容 / host copyback nz，**不能用 screendump**"——screendump 抓的是 edk2 GOP boot framebuffer（`video base 0x1BF110000`），guest 交权后不再写。30 张 sha 全同、画面停在引导菜单是**通道特性的必然结果**，不含"guest 出没出帧"的信息，既不能证成也不能证伪。#440 只抓了 nzrgb 假阳性，没抓"整个通道选错"。
- **铁证（本轮零烧机）**：`completion-210716`/`observer-clean-163608` 的 `shared.bin` 实际占用 4KB、`QMStats@0x11000` magic=`00000000`、全文件 12 个非零字节 ⇒ host render/QemuMetal 插件未部署，胜判 `present+scanout copyback nz` 这两轮根本没有数据来源。
- **规则**：(1) 写判据前先回答"这个观测通道的数据是谁写的、什么时候写、guest 出帧时它会不会变"——答不出就不许拿它当胜判；(2) screendump 只能判"UEFI 是否还在显示"，永远不能判 iOS 出帧；(3) 出帧判据只能是 guest swap surface 内容 / host copyback nzrgb / 内核 frame_count，且通道必须确认已部署（magic 校验）；(4) 本轮 observer effect"排除"结论保留，但推理依据从 screendump 换成 `NLDM:sel` 21 条 + `sel=3=0` 跨轮不变（内核功能日志，不受观测旋钮控制）。

### #445 ramfb/vgabios 缺失是无害噪声，不是独立墙（2026-12-15 17:3x，防重复提案）
- `qemu.log` 的 `Failed to open vgabios-ramfb.bin` 在 completion 主轮与 observer 轮**完全相同**，但两轮 `IOMobileFramebufferLegacy::start` 成功、GOP 由 edk2 提供（`video base 0x1BF110000 800x600 32bpp`）。⇒ 该报错既非 observer 特有变量也非独立断点。差点当"新落点"提出，规则 1 命中当场撤回。
