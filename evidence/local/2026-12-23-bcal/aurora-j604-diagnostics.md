# Aurora 的 J604 启动时间标记与 DCP 诊断

目标是用现有诊断把 J604 上的 A457、PMP 和首帧与 BCAL、局部调光状态关联。只读 [上一轮已核对的公开报告](aurora-j604-first-power.md) 和 Aurora 内核 `673f61842546c232b904baca0782ace794ad0838` 源码，配对 DCP 固件报告为 26.6.2。本机既有固件路径的证据来自 macOS 27.4（26D5036g）。

## 可用于对齐的主机记录

| 日志标记 | 实际发生的位置 |
| --- | --- |
| `IOMFB startup complete` | A457 完成后，驱动还会处理回调、解析首选时序并检查运行状态，之后才打印。可以界定 A457 已结束，没有记录该调用返回的准确时点。RPC 自身在失败时打印方法编号，成功返回路径没有对应日志。 [会话收尾](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2415-L2449) · [RPC 返回](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L1955-L1983) |
| `Retained DISP enable accepted` | PMP 处理器成功取得电源域回复后打印。复用已有电源请求时可提前返回，因此缺少这条日志无法推出显示未供电。 [PMP 处理](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/soc/apple/pmp-display.c#L432-L453) |
| `KMS scanout activated` | 经过 PMP 检查，首个扫描画面提交和后续运行状态检查均成功后打印。给出主机看到激活已完成的时间。 [首次 KMS 激活](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2866-L2890) |

现成的 `iomfb_m4` debugfs 文件汇总会话、背景、供电、扫描阶段的完成标记、换帧和背光次数，以及主机记录的开关屏耗时。字段没有 A457 返回时间或各阶段事件历史。读取函数会顺带检查健康状态，失败时进入错误处理。本轮只查函数，未打开状态文件。[状态字段和检查](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L5395-L5438)

RTKit 的 SYSLOG 路径可在成功解析时打印固件 context 和文本，主机日志时间对应接收处理。如果会话继承了日志通道但尚未收到新的 SYSLOG 初始化，驱动直接确认该通知，跳过内容解析。OSLOG 路径确认写计数，丢弃日志正文。Aurora 的通用 trace 定义含 RPC 和换帧字段，未在固定版的 M4 专用文件找到相应 trace 调用。已查的公开日志与这些字段均未给出块 47 接收或重写、`13860`／`20646`，也未记录逐区调光。 [SYSLOG 内容](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/soc/apple/rtkit.c#L1141-L1204) · [OSLOG 通知](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/soc/apple/rtkit.c#L1258-L1286) · [通用 trace 定义](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/trace.h#L208-L264)

## 固件侧可核对的事件

既有 26D5036g 证据区分两种操作。收到新的第 47 号块并通过检查会保存样本、置有效字节和重装位。正常上电配置则读取 BLM 对象里已有的有效字节来选择标量，有重装位时可直接用缓存重打包。因而一次 `20646` 写出可以来自已有样本，要确认重新接收过第 47 号块，需另有接收成功记录。反过来，首次写出 `13860` 后，也可能另有块 47 提交引发重新配置。公共源码没有连接 Aurora 的 A457 或 PMP 确认和这段 Apple 固件调用。 [有效位与重装](bcal-validity-default.md) · [两种标量](../2026-12-20-bcal/status.md)

本机构建的默认和逐屏分支都能汇合到同一个 M3 放行点，证明代码允许默认校准和分区背光同时启用。Aurora 实机是否保持动态局部调光，需要同一启动中的逐区输出状态或既有光学对照。所查日志只有整屏亮度、供电和出图信息。 [默认分支与 M3 放行](../2026-12-22-bcal/bcal-default-psf.md)

本轮只读公开源码、既有日志及项目记录，未安装系统、启用跟踪、重扫本机启动日志、执行模拟或写入设备。
