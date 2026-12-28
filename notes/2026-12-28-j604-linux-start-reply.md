# 默认帧缓冲区报错时，A451 已经通过 D120

2026-12-28 · J604 内屏 · Aurora 7.4 · Apple 26B123

**14 次内屏接管中都能找到比[第 13947 行](2026-12-28-j604-linux-start-marker.md)更晚的证据。** 默认帧缓冲区创建失败的第 3293 行只出现在启动回调 D120 返回真之后。按匹配的调用路径推断，后续函数正常返回时，A451 的回复首字节应为 1。旧日志没有直接保存该字节。

## 已有实机记录

- 每次启动只取内屏。8 次 7.4 和 6 次 7.3 各有一次第 3293 行，宽高都是 3024 × 1964。它比第 13947 行晚 11.733～25.277 毫秒，比本次电源查找表属性读取失败的第 1362 行晚 0.235～0.401 毫秒。各取同次启动的[内核来源时间](2026-12-28-j604-linux-log-timing.md)之差，已更正原先按日志服务接收时间计算的间隔。
- 其中[四次发布实验属性](2026-12-28-j604-linux-upstream.md)都比第 3293 行晚 28.475～48.458 秒。其余十次也都有同一条报错。它发生在实验属性发布之前，不能拿它判断 V3 的 BCAL 接收或 LUS 写入状态。
- 这批内核记录未见 D120、D586、D122 的逐条标签，未见 Linux 报告默认帧缓冲区尺寸无效或布局不支持。以下方法归属按 26B123 和 7.4 的实现判断，7.3 只用于比较日志现象。

## 同一次启动里有两层回复

核对 V1、V2、V3、V4 Zero 和 LUS 读回版五份启动内存盘中的 Linux 显示模块。按 27 系列回调表的重定位和大小表检查，三个入口及其请求和回复长度相同。三个处理函数的机器码分别与打包前目标文件一致。

| 回调 | 请求和回复字节数 | 7.4 的处理 |
| --- | --- | --- |
| [D120](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1079-L1084) | 0 和 4 | [开始启动回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2527-L2532)，排入 A390，随后请求 A504，完成后续初始化才在 [boot_done](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2301-L2309) 写入 1 并确认 |
| [D586](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1132-L1136) | 8 和 4 | [按宽高、格式、压缩和可用区域处理表面](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1474-L1551)，可直接回复 0，也可交 A533 后按注册结果回复 |
| D122 | 0 和 4 | [固定回复 0](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1037-L1040)，对应 26B123 主机的休眠映像恢复查询 |

D120 里 [A504 返回假时继续查布局](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2477-L2502)，[尺寸校验失败有单独的否定回复](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2386-L2407)。第 3293 行对应的是 D120 结束后的 D586 路径。方法号见 [27.2 表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L237)。

## 从第 3293 行往前和往后核对

DCP 位置从去掉 4 KiB 头的正文起算。

1. 在 `0x296ae8` 调 D120 后，`0x296af0` 检查回复首字节最低位。位为零时转向 `0x296ca4`，无法到达 `0x296b20`。该位为 1 时才会调用显示对象方法表的 `+0x5d8`，对应 `0x1e349c`。已核对同版方法表及相符调用点。
2. `0x1e3500–0x1e3508` 先检查创建标志和非零宽高，再在 `0x1e3538` 经 `+0x5e8` 调 `0x1efdcc`。后者把宽高交给 D586。回复字节为零，或回复非零但本地对象仍为空，都会到 `0x1e3590` 记录第 3293 行。仅凭该行无法区分两种情形。
3. 这次表面创建返回后，启动函数不再按其结果选择失败分支。所有正常返回都经过 `0x296d70` 的 D122，随后在 `0x296d84` 返回 1。D122 的真假只影响相邻的一次状态更新。调用包装在 `0x1ecf78` 把真转成状态零，外层在 `0x1f75ec–0x1f75f4` 把状态零转成回复首字节 1。

## 给 macOS 的对照点

同版 macOS 的 `IOMobileFramebufferAP::start_signal` 请求 A451 的 4 字节回复，在函数内 `+0x58` 和 `+0x5c` 读取首字节并保留最低位。Linux [直接继续](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6285-L6295)。macOS 的 D120、D586、D122 分别调用硬件启动、创建默认表面和休眠映像恢复查询。对照时应分别记录这三项与 A451 的返回值，另查 BCAL 单项回执。尚未取得原生系统这几项的同轮回复，也没有从启动成功反推出背光校准种类。
