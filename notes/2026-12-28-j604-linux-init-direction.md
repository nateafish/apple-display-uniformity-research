# 普通重亮时，谁可能再次发出 INITIALIZED

2026-12-28 · J604 内屏 · Aurora 7.4 · Apple 26B123

**普通重亮时，Linux 不会向内屏发送类型 1 来要求 DCP 再次握手。** DCP 收到类型 1 时确实有再次通知就绪的分支，但三份 Linux 内屏模块在这条链路上只构造类型 0 和类型 2。PRC 补传和 V3 属性发布都不产生这条类型 1 请求。若以后看到新的 INITIALIZED，值得先查显示服务是否重新启动。

## 实机记录及其缺口

复核[八次 7.4 启动、13 次关屏和 12 次完整重亮](2026-12-28-j604-linux-dart-order.md)。按内屏 DCP 设备前缀提取 4,551 条内核消息。20 次 PRC 上传完成中，八次在初始阶段，其余每次完整重亮各一次。没有逐条端点收发记录，没有 IOMFB 未知消息警告、共享区映射提示或 AP 链路初始化失败提示。没有整机挂起。

已知第一次启动需要建立共享区，但初始日志里也没有相应地址提示。[驱动将两条常规 AP 链路消息降到调试级](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-syslog.h#L180-L191)。缺少这两条提示时，无法按日志统计共享区交接次数。未启用跟踪或操作显示器。

## Linux 能发出哪些类型

核对从三份启动内存盘解出的 V3、V4 Zero 和 LUS 读回版显示模块。三份与各自打包目录中的模块逐字节一致。V3、V4 的代码段还分别和打包前的构建产物一致。表中位置为每个函数内发起发送调用的偏移。

| 内屏 IOMFB 路径 | 三版位置 | 消息低字节 | 低两位类型 |
| --- | --- | --- | --- |
| [共享区交接](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10529-L10560)，`iomfb_start_rtkit` | `+0x164` | `0x40` | 0 |
| [普通请求](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L3277-L3299)，`dcp_push_context` | `+0x3b4` | `0x02` | 2 |
| [回调应答](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L3434-L3449)，`dcp_ack` | `+0x104` | `0x42` | 2 |

[消息构造](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L288-L306)把通道放在第 8 位以上。地址、长度、偏移也不占最低两位。[发送的消息和端点分开传递](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L1894-L1927)。即便是[启动端点](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L2484-L2515)，请求也走[管理通道](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L235-L245)。V3 更新属性走[另一个 Expert 端点](2026-12-28-j604-linux-upstream.md)。

Linux 按[最低四位](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L41-L66)接收类型，本版 DCP 在下述入口先看最低两位。这里列出的三个低字节在两种取法下一致。其他固件、外接显示和另行建立的通信实例未归入本表。

## DCP 的两个直接调用点

以下位置从去掉 4 KiB 头后的正文起算。在本版代码中，发出就绪通知的函数 `0x1a12c8` 有两个直接调用点。链路对象 `+0x70` 为 1 时它组出类型 1，经 `0x19ec48` 交给端点 `0x37`。其他模式只设置本地就绪标志、唤醒等待者。核对 `0x19ec48` 的五个直接调用点，除就绪通知外，另四处构造的消息最低位都为 0。

1. **接到对端类型 1。** `0x1a0c70–0x1a0c78` 取消息低两位，等于 1 才转到 `0x1a0cb4`，由 `0x1a0cbc` 调就绪函数。上表的 Linux 发送不会进入这个分支。低字节 `0x40` 走 `0x1a0de4` 的共享区映射分支，建立成功后在 `0x1a0f68` 写链路 `+0x4c`，再唤醒等待者。
2. **显示服务启动。** `start_display` 在 `0x332cbc` 调度 `0x332cf4`。沿这段函数到 `0x33320c` 调就绪函数之前，必须经过 `0x333138` 的链路初始化。后者把模式写成 1，先尝试发类型 0，检查 `+0x4c`，置位后才正常返回。若标志已有值，不能据此断定发生了新的等待或映射。

[保留通道的电源回调](2026-12-28-j604-linux-link-resume.md)还有两个前置条件。它在 `0x1a06ec` 和 `0x1a0708` 检查两处状态，分别对应共享区处理后段 `0x1a111c` 和初始化等待完成处 `0x1a01e4` 的置位。恢复分支遍历四个通道，把处于暂停的通道改回空闲，清的是链路 `+0x4d` 的忙标志。这个分支没有直接调用就绪通知函数。

## 同版原厂主机如何收尾

`AppleDCPLinkService` 的启动回调在 `+0x34` 将主机链路模式写为 0。主机收发有两个可以分别保留的进度标志。

- `link_state_init` 在 `+0xa8` 发出低字节为 `0x40` 的共享区消息。成功后在 `+0xbc` 标出已发送，再看是否已收到类型 1。
- `message_handler` 内层回调处理类型 1，沿正常核对分支走到 `+0x154` 标出已收到，再看是否已发共享区。两边条件齐备且本地没有就绪时，两个入口都能调用 `link_state_ready`。按上述模式 0，实际走 `+0x44` 设置本地就绪，不会回送类型 1。

`link_state_init` 的 `+0x90` 有堆大小提示，早于真正发送。`message_handler` 回调的 `+0x140` 有固件一致性检查的日志，早于收到标志置位。其他构建需分别核对。

## 仍待确认

本次可以排除常规 Linux 消息触发类型 1 回送。外部重启显示服务、旧消息延迟送达和未覆盖的间接入口仍需独立证据。未据此给 12 次重亮判定 A451 的实际次数。

若有现成的[双向端点记录](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/trace.h#L79-L109)，应分开统计主机发共享区、DCP 发类型 1 和主机排入 A451。[发送事件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L2887-L2902)早于底层提交结果，[接收事件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L2414-L2444)早于[具体分派](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10390-L10432)。本机早期采集器保留端点接收和方法调用，缺少端点发送方向，无法直接确认共享区消息。
