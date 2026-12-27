# J604 的十核拓扑与 macOS 27.4 客体启动记录

本机 Mac16,1 的原生系统为 26D5036l。[本机检查](../experiments/j604_aura_guest_topology.py)对照运行中的内核版本与本次启动目录的内核集合。内层 kernel 的 LC_BUILD_VERSION 标记 macOS 27.4.0，版本字符串含 xnu-13432.80.42~45 和 RELEASE_ARM64_T8132。四个显示相关代码段均可识别。此检查只确认测试输入与当前系统对应。

## Aura 能区分这台机器的十个核

本机设备树给出 6 个能效核和 4 个性能核，与系统报告一致。CPU 编号从 0 起，标记 running 的是 CPU 6，即第一个性能核。该标记描述这次原生设备树，客体启动时的实际寄存器值没有采集。

在固定的 Aura f4270ab6 上先运行[原版编号测试](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/tests/python/test_smp_guest_mpidr.py)，再把本机十个 CPU 的编号、集群类型和设备树 reg 代入相同测试。使用上游单芯片 E/P 假设，分别让 0 至 9 号核充当模拟启动核。[原版编号函数](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/smp.c#L1813-L1827)在 100 次编号核对中均符合预期。每组十个编号互不重复。测试只在主机编译运行纯编号逻辑，未启动任何客体处理器。

## 同机型的成功记录仍停在 26B123

2026 年 12 月 27 日复核 aurora-silicon 组织的公开议题、合并请求及评论。检索 26D5036l、13432.80.42、27.4 与 J604、27.4 与 guest、J604 与 guest。Aura 主分支仍为 f4270ab6。

* [J604 实测](https://github.com/aurora-silicon/aura/pull/269#issuecomment-7052267237)明确记录了 26B123 六次各运行 300 秒。[后续启动相关修改](https://github.com/aurora-silicon/aura/pull/447)已经合并，[该轮硬件检查的评论](https://github.com/aurora-silicon/aura/pull/447#issuecomment-7688975041)仍列为排队中。[另一个合并后指定布局复测](https://github.com/aurora-silicon/aura/issues/569)依然开放。旧版的运行结果不能替代这些复测。
* [同芯片 J713 的桌面记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/docs/sptm-nv2-virt.md#L22-L29)对应 25G83。[客体指南所述 WindowServer 与 SSH 实测](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/docs/sptm-virt-macos-guest.md#L115-L121)对应 M2 Mac mini。精确匹配 [26D5036l 的记录](https://github.com/aurora-silicon/aura/issues/1019#issuecomment-8045382845)讨论的是 M4 Max 的 USB-C。此次未找到 J604 在这个版本进入 macOS 客体桌面的实测。
* [客体构建不包含 Linux kboot 路径](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/docs/sptm-virt-macos-guest.md#L195-L202)。[前次实测](2026-12-27-j604-aura-27-4.md)发现的四段版本号问题影响 Linux 驱动，不能拿它判断苹果客体内屏会失败。反过来，本次编号一致也不能证明 macOS 会启动。

当前缺少同一台 J604 上对应 26D5036l 的客体启动、内屏显示和唤醒结果。本次没有更改启动项或系统。下一步以原厂校准下的正常显示、休眠和唤醒为基线，再与[样本保留实验](2026-12-27-j604-blm-deep-idle.md)分开验证。

在本机仓库根目录执行 `.venv/bin/python experiments/j604_aura_guest_topology.py /path/to/aura`。需要含指定提交的 Aura 仓库和本机 C 编译器。
