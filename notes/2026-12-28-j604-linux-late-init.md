# J604 初次接管时，Linux 和 macOS 给 A000 的参数不同

2026-12-28 · Aurora 7.4 内屏 · Apple 26B123 · 27.2 方法表

**按同一版 DCP 对应的两套主机代码，Linux 的晚期初始化请求 A000 首字节为 0，macOS 的 H16GSC 路径为 1。** 两边给请求和回复各留 4 字节。DCP 保存这个参数，随后即使读不到电源查找表的横轴，仍可返回真。这个差别出现在首次启动回调里。现有记录没有把它与 S3～S6 或熄屏后重装 BCAL 联系起来。

## 实机日志中的顺序

14 次启动的内屏都各有且仅有一次下列三条消息，全部出现在首次关屏前。用同一次启动的[内核来源时间](2026-12-28-j604-linux-log-timing.md)相减。

| 内核 | 启动数 | 第 13947 行到第 1362 行 | 第 1362 行到第 3293 行 |
| --- | ---: | ---: | ---: |
| 7.4 | 8 | 11.498～21.764 毫秒 | 0.235～0.401 毫秒 |
| 7.3 | 6 | 11.893～25.023 毫秒 | 0.237～0.307 毫秒 |

[第 13947 行](2026-12-28-j604-linux-start-marker.md)在 A451 启动过程中，第 1362 行报告未读到 `power-lut-data-x`，[第 3293 行](2026-12-28-j604-linux-start-reply.md)对应 D120 返回之后的默认帧缓冲区创建失败。内屏日志没有记录 A000 标签、请求内容或回复。7.3 只比较消息次序。下文的 Linux 参数取自 7.4。

## 两个主机如何处理 A000

- **Linux。** 本次内屏设备树标为 T8132，固件版本与兼容版本均为 27.2.0。驱动[按版本与机型选择方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11688-L11705)，依据[匹配数据](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L19668-L19673)使用[通用 27.2 方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L383-L405)，随后[切换到 T8132 的 27 系列配置](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11870-L11873)。[该配置](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11537-L11546)的[方法类型](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L479-L496)为默认值 0。[boot_4b](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2331-L2344)比较它是否等于 H17G 的 1，因此发送 0。
- **打包核对。** 对照运行中模块的类型信息和 V1、V2、V3、V4 Zero、LUS 读回版五份启动内存盘，各自的显示模块与构建产物在上述配置、27.2 表和对应的 `boot_4b` 函数上相符。五份中该函数都将相等比较的结果存入 4 字节请求。
- **顺序。** D120 走到 [boot_2](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2347-L2371) 后，按[实际方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L237)依次为 A027、A528、A035、A000、A385、A525。A000 前的查询在这版表里是 A035。源码旁的注释提到 A033，在这张表中 A033 属于另一项。[boot_5 到 boot_done](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2301-L2329)继续处理后两项，未用 A000 的回复值来决定 D120 的成功字节。
- **macOS。** 同版主机的 `D120_callback` 在函数内 `+0x50` 调用 `start_hardware_boot`。后者在 `+0x2f8` 经方法表进入 H16GSC 的 `late_init`。正常收尾在 `+0x210` 准备值 1，经 `+0x234` 进入 `late_init_signal`。这里 `+0x2c` 保存输入首字节，`+0x54` 至 `+0x68` 发 A000，返回时取回复首字节的最低位。[另一版原生启动](2026-12-28-j604-first-gain.md)也有同名方法，位置按各自构建核对。

## 第 1362 行能说明什么

DCP 位置按 26B123 去掉 4 KiB 头的正文计算。A000 经 `0x19f0bc` 进入 `0x3321a0`。两条分支分别取最低位或首字节，经主管线方法 `+0x10b8` 到达 `0x2ff240`，在 `0x2ff26c` 存入主管线的 `+0x3da2`。无论输入是 0 还是 1，两种取法都会保留原值。

属性查询在 `0x2ff694`。返回指针为空或长度为零都能走到 `0x2ff958` 选择第 1362 行，随后在 `0x2ffc8c` 记录并从 `0x2ffcb8` 的成功分支返回 1。更早的角色判断可以跳过 `0x2ff46c` 的模式请求，因此看到第 1362 行也无法单独确认发生过模式切换。

## 还需要核对

首次接管的参数差异和[第二次重亮未重发](2026-12-28-j604-linux-deep-return.md)属于两个时间段。后续应区分固件是否沿用原主管线、是否保留有效表、[静态配置是否重新装入分区](2026-12-28-j604-v5-static-reload.md)。现有资料没有给出把 A000 改为 1 就会恢复或改变 BCAL 的依据。本次仅核对已有记录及匹配构建，未改启动参数或校准。
