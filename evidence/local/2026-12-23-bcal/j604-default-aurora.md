# J604 的默认背光写出与 Aurora 内屏驱动对照

本机 Mac16,1／J604，macOS 27.4（26D5036g）。本轮由两位 Luna 分别反推默认背光分支和核查公开实现。仅检查匹配固件和公开源码。

## 两个本机配置调用者都不传默认选择

匹配 DCP 的 A64 代码段内，能直接转入基本配置 `0x2c8214` 的位置为 `0x2c81e8` 和 `0x2cf3b8`。前者随后直接调用分区配置，后者取待处理位决定后续配置。两处均传 BLM 对象和寄存器流，没有另传默认选择。写出 `13860` 前，`0x2c8304–0x2c8310` 在两个分支中分别使用重读或先前读到的 BLM `+0x1d0` 有效字节。扫描普通 A64 立即数构造，整数 `13860` 仅在 `0x2c8318` 的配置写出和 `0x2c833c` 的同一笔写出通知分支出现。这项检查不覆盖经常量池或运算构造的数值。[有效位和唤醒时序](bcal-validity-default.md)

按已查调用，整包 ADCL 可以正常完成解析，背光配置仍单独读取 BCAL 有效字节。此次没有发现一个原厂选项能只改变这个字节的判定并保留其他校准，也没有产生可用于实机验证唤醒或恢复的候选。

## 同机型已有独立于上游 Asahi 状态表的出图报告

Aurora Linux 的维护讨论中，贡献者报告 J604 使用 26.6.2 配对固件及内核提交 `673f618`，由 DCP 驱动内屏运行在 3024×1964、120 Hz。这给出了同机型的新公开对照，超过了上游 Asahi 特性表里的启动帧缓冲范围。报告没有提供局部调光、块 47 或背光校准状态的读回。[J604 实机报告](https://github.com/aurora-silicon/linux/issues/1704) · [上游 Asahi M4 状态表](https://asahilinux.org/docs/platform/feature-support/m4/)

在报告对应提交中，背光代码通过 `calculate_dac` 把亮度级变为标量，普通内屏交换把 `dcp->brightness.dac` 写进 `bl_value`。对同一提交的 `dcp.c`、`dcp_backlight.c` 和 `iomfb_template.c` 查询 BCAL、ADCL、两个 LEC 地址、13860 和局部调光的字面串，未命中。公开主机代码可用于跟踪何时接管 DCP、何时提交内屏亮度，暂未提供可直接复用的 BCAL 开关。是否保留了引导阶段的逐屏校准，以及固件是否继续采用该表，是这份对照下一步要分辨的问题。[亮度标量计算](https://github.com/aurora-silicon/linux/blob/673f618/drivers/gpu/drm/apple/dcp_backlight.c#L811-L818) · [内屏亮度交换](https://github.com/aurora-silicon/linux/blob/673f618/drivers/gpu/drm/apple/iomfb_template.c#L4415-L4424)

本轮未安装 Linux、运行模拟、操作设备或改动原厂数据。
