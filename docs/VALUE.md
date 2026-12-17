# 对相关工程有没有用？（诚实版）

结论：**有用，但不是"拿来就能出帧"的那种用**。价值集中在三处：方法论、
负结果、可复用工具。下面按"谁可能受益"说清楚，也说明边界。

## 一、做 iOS/XNU 虚拟化的人

**可复用的**：
- 启动链上的一整套"替身"经验：AppleKeyStore（AKS）stand-in、`vmm-present`
  骗过 watchdog、PMGR 桥避免 AMFI panic、owner-signed root、SystemOS union
  mount。这些是让原厂 iOS 用户态在非 Apple 环境跑起来的必要条件，公开资料零散，
  我们按实测整理在 HANDOVER 里。
- 数据卷生成：Data seed 能被真 XNU 挂载（见姊妹项目 apfs-seed-lab，MIT，
  可在 Linux/WSL 无 macOS 生成）。

**边界**：我们没有出帧，所以"显示链怎么打通"给不了成功方案，只给"哪里会卡"。

## 二、做 CoreAnimation / 显示链逆向的人

这是最有价值的部分。我们把卡点钉到了具体符号和指令：
- `render_for_time` 的 path B、`clone_update` 的提交出口、`Update+0x1c8`、
  `sel=3=0`、`ignore_update_p`。
- 38 个真 shader 名、tile 管线通过、零断言——证明替身桥能跑真命令流。
- 区分了两种像素载体：字形 atlas/tile 的**内联字节** vs IOSurface 的 **Mach port**；
  只盯 port 会误判"没像素"（这是一条真实的观测裂缝，已记录）。

这些一手坐标能让人少走几个月弯路——哪怕结论是"这条路不通"。

## 三、做研究方法论的人

这是最独特、别的开源项目少见的贡献：
- **有效结论账本**：每条结论标 有效/作废/未决，强制开工先读、提案前查重。
  解决了"把历史做过的事当新发现"的回声室问题（我们自述犯了 11 次以上）。
- **399 条防错清单**：预注册判据、负样本自测、复刻必须全参数对齐。
- **"不做风味饮料"红线**：拒绝画假 UI / 灌测试图案冒充真帧，判据必须对
  引导菜单图返回失败。这种自我约束在出帧类项目里少见。

## 四、可直接用的工具

`tools/` 下有 6 个纯标准库、能独立运行的工具：dyld shared cache 定位/反汇编/
函数命名三件套、最小 Metal stub 生成器、QemuMetal wire 协议 host。
详见 [tools/README.md](../tools/README.md)。

## 明确的"不能"

- 不能下载来当 iOS 模拟器用（没画面、没交互）。
- 不能替代 Corellium（那是 ARM 真机 hypervisor，我们是软件模拟）。
- 不能给出"在 x86/TCG 上出 iPadOS 17 帧"的成功配方——公开能出帧的方案都依赖
  ARM 真机 GPU（Turnip/A740）或 Mac GPU，见 [COMPARISON](COMPARISON.md)。
- 不含任何 Apple 二进制或第三方版权源码，无法直接复现完整环境；构建输入的
  合法获取方法见 [THIRD-PARTY-REPRODUCIBLE](THIRD-PARTY-REPRODUCIBLE.md)。

## 一句话

把这份仓库当**地图和病历**，不要当**成品系统**。它最有价值的地方，是
清清楚楚告诉你 62 天里哪 30 多条路走过、各自死在哪、证据是什么。
