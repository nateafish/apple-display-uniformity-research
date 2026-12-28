# 把 Linux V3 的关屏步骤对到原厂 macOS

2026-12-28 · J604 内屏 · Linux 7.4.0-aurora22 · 同版 Apple 26B123 · 另与 macOS 26D5036l 比较

**Linux 发给 DCP 的开关屏请求，对应原厂的软件显示电源路径。** 在 26B123，主机用同一个 A534 方法分别控制软件开关屏和硬件电源。Linux 普通熄屏再亮的请求字段与原厂前一种相符。Linux 还单独处理 RTKit 和电源域。要在 macOS 重现接收时机，值得查系统还未请求点亮内屏、显示通信已经可用的阶段。

## 实机与本地构建复核

- [同一批十次重亮](2026-12-28-j604-linux-prelight.md)里，内屏的管线开启提示每次一条，均来自 26B123 的第 5294 行。八份启动归档中，硬件和软件电源比较、设备开关请求、创建 AP 服务和常规管线关闭提示均为零条。关屏分段沿用独立的内屏视频接口关电记录。
- 当前机器仍运行 LUS 读回版。运行模块的构建标记和本地对应模块匹配。逐一核对 V3、V4 Zero、LUS 读回版的 27 系列驱动目标文件，生成关开屏调用序列的 `dcp_s2r_run` 函数均为 138 条指令，指令字节一致。这里只比较该函数，三版在外层插入的实验行为不同。
- 从本机动态调试目录确认，RTKit 系统消息、A451 回调、关屏和沿用运行中固件这几处的调试打印当前均未启用。对应模块包含接收、发送、IOMFB 方法及回调四个跟踪点。没有启用调试、抓取新消息、操作屏幕或发校准。

## 怎样区分两种电源操作

**主机发出的请求。** [Linux 的结构定义](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.h#L269-L291)把目标状态之后的四字节合写成一个未知字段。[关开屏序列](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3241-L3250)使用相同结构，只切换目标。核对生成的指令，四个标志和结果为空标志均为零。[27.2 方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L268)选中 A534。

原厂主机按 26B123 内核集合的函数名与函数内偏移核对。表中只列能走到传输调用的正常分支，未抓取实际请求内容。

| 入口 | DCP 要更新的状态 | 是否要求回填软件状态 |
| --- | --- | --- |
| Linux 普通关屏与重亮 | 软件 | 是 |
| 原厂 `request_power_change` 进入显示 API 的普通分支 | 软件 | 是 |
| 原厂 `setPowerState` 带非空 IOService 参数的硬件分支 | 硬件 | 否 |

1. 原厂 `IOMobileFramebufferUserClient::request_power_change` 在 `+0x358` 把服务参数置空，经 Shim、AP 的 `setAPIPowerState` 进入 `set_api_power_state_gated`。这一路先保存目标再调度工作线程。在普通分支，内层回调取保存的目标，在 `+0x174` 调电源编码器，并提供回填位置。另一入口 `IOMobileFramebufferAP::setPowerState` 的 IOService 重载在 `+0xa8` 调用同一编码器，非空服务选择硬件路径，省去回填位置。
2. 两条路径共用的编码器从 `+0x34` 起分别写四个布尔量和结果指针是否为空。A534 的 16 字节请求中，目标之后的第一个布尔量决定更新哪一侧。8 字节回复前半可回填软件电源状态，后半给出调用结果。Linux 声明为[两个独立的 32 位字段](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L395-L398)。[关屏回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3142-L3153)保存后一个字段，但[等待函数](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3294-L3330)的正常返回只说明等到了完成信号，外层还要[核对 D572 和显示数据流](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L13667-L13700)。
3. DCP 正文从去掉 4 KiB 头后计。A534 分派到 `0x1f101c`，经 `0x1ec7f4` 到 `0x1eb8e8`。`0x1eb980` 按首个布尔量选目标字段，随后进入显示对象的 `0x28b9e8`。硬件状态变化时在 `0x28c08c` 写入，软件状态变化时在 `0x28c0e8` 写入。后者与 `0x1eb9c8` 开始回填的来源相同。这里区分的是 DCP 维护的两个状态，无法据此读取 BLM 的活动位。

## 为什么能看到开屏，却看不到前面的状态比较

在上述 DCP 方法内按直接分支和顺序执行检查，调用视作返回。从方法入口到管线开、关两条提示，都要经过 `0x28c2ec` 的第 5253 行日志调用，比较硬件、时序、控制器、软件和新控制器状态。到第 5294 行开屏提示的路径却可以跳过软件状态写入。单看开屏消息无法判断刚才更新了哪一侧。

[驱动的日志分类](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-syslog.h#L180-L217)明确将上述常规比较、创建 AP 服务、四种设备开关组合以及本机参数下的关屏消息降到调试级。对应的开屏文案没有这条规则。[RTKit 输出处](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L1450-L1471)据此选择调试或普通打印。这个区别可解释旧日志为何不对称。它无法追溯每次启动的调试开关，也无法恢复当时的五个数值。

## 现有 7.4 能补哪一段

| 待判别的问题 | 已核对的观察点 | 判读边界 |
| --- | --- | --- |
| 是否再次建立共享区、收到 INITIALIZED | [发送与接收事件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/trace.h#L79-L109)中内屏 IOMFB 的[消息类型和方向](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L41-L73) | 需区分发送尝试和接收，检查缺失及缓冲区丢失。普通接收调试打印[跳过 IOMFB](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L2420-L2444) |
| A119、A451、A534、A550 的相对位置 | [方法事件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/trace.h#L226-L248)加 27.2 方法表，再看 [A451 完成回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6285-L6295) | 方法事件在[实际发送之前](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L3277-L3293)。事件不带 A119 的块号、附件或单项状态，回调出现也不能确定调用成功 |
| A534 的方向 | 本版[关屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L13666-L13670)选普通通道，[热重启后开屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15380-L15387)和[沿用固件开屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16450-L16458)选带外通道 | 结合[调用深度](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L318-L331)和[上下文定义](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L16-L38)判断。只适用于已区分的这些入口，事件本身不含电源目标 |
| D572、D598 与电源状态的先后 | [回调编号](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/trace.h#L208-L224)配合上述电源比较 | 回调记录没有参数。本机 27.2 不走[只给桌面 26 系列的 D572 参数打印](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L13481-L13488)。电源比较仍需另开相应调试输出 |

旧采集器限定了另一版模块。事件定义可复用，仍须核对当前采集权限、过滤条件及丢失计数。调试输出可能包含其他设备和地址，只适合本地留存。

## macOS 接续

26D5036l 的[软件开关请求](../experiments/j604_first_repeat.py)和[硬件电源请求](../experiments/j604_stopped_hard.py)在已有回放中也按上述条件分开，方法号已经变为 A535。[一次整机唤醒的真实记录](2026-12-28-j604-stopped-ucal.md)中，硬件已开而软件仍关的比较早于主机请求开屏约 2.95 秒。该次没有同步记录进程恢复、链路可用或 BLM 活动位，不能把 2.95 秒当成可发送时长。

[Linux 已证实的属性投递](2026-12-28-j604-linux-upstream.md)由驱动掌握开屏顺序。原生系统优先查[有授权的原厂加载器](2026-12-28-j604-bcal-delivery.md)能否在软件仍关、通信已恢复时取得目标记录，并在下一次配置前得到独立块 47 的接收结果。还要确认背光确实停机、之后没有另一份原表覆盖，以及实际采用的表。单独交付有望避开整包重读引发的 LUS 报错。[清零 S3～S6 仍会改变统计输入](2026-12-28-j604-bcal-single-block.md)，LUS、原统计和动态局部调光还要分别验证。
