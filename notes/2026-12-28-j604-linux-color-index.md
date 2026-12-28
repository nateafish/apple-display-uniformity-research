# 原厂 LUS 的颜色索引能否来自 Linux

2026-12-28 · J604 内屏 · Aurora 7.4 · Apple 26B123 的 DCP 和主机内核集合

**这版 Linux 的内屏 D124 回调无法给出板级校准解析所需的有效索引。** DCP 可以自行查询属性。原厂 macOS 收到同一个 D124 时会查询主机属性。判断数据从哪里来，要同时看属性所在的对象、数据类型和查询结果。

## 实机记录与本地驱动

- [没有重读的启动](2026-12-28-j604-lus-readback.md)已经读回两组完整 LUS。复核八次 7.4 启动的内屏日志，均未记录 D124、`read_edt_data` 或 `color-accuracy-index`。每次另有两条 EDT 错误，全部来自时钟频率比较，未提及颜色索引。
- 分别检查 V3、V4 Zero 和读回版的 27 系列驱动目标文件。三份 `trampoline_read_edt_data` 的 376 字节函数体一致。正常返回前，函数把请求首个默认值复制到回复开头，并把回复中偏移 `0x20` 的成功标志设为 0。函数自身向上层返回已处理。
- [内屏回调实现](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2027-L2041)跳过 eDP 的这条调试打印。所以历史日志无法给出内屏请求次数。本次没有启用跟踪。

## 为什么回了默认值仍不能用

以下 DCP 偏移从去掉 4 KiB 头起算。沿[资源 13 的板级解析入口](../experiments/j604_lus_sources.py)核对。

1. `0x2facbc–0x2facfc` 请求一个 32 位颜色索引，保存返回的成功标志。即使查不到，新到的厂商包仍可在 `0x2fad30` 缓存。进入解析前，`0x2fad5c–0x2fad78` 同时要求缓存、解析器和查询成功。
2. 主管线方法 `+0xe28` 经 `0x25acec` 到 `0x29b6b0`。主机通信尚未就绪时走本地属性读取 `0x336e9c`。已就绪时还有一次服务判断，也可能继续本地读取。该路径取属性实际长度和请求字节数的较小者，要求非零且能取得数据。
3. 若转到主机，DCP 发送 D124，请求 100 字节、回复 36 字节。它先复制返回数据，再在 `0x29b86c–0x29b894` 提取成功位。Linux 侧的[方法登记](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1079-L1089)、[长度](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1180-L1190)和[数据布局](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L424-L433)相符。仅回显默认值不会通过第一步的检查。[外接显示的同号回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_m4.c#L1753-L1765)另有含义和长度。

## 对照同版原厂 macOS

在 26B123 主机内核集合中，找到两条容易混同的路径。偏移从各自函数入口计。

| 路径 | 查到什么才继续 | 结果传给谁 |
| --- | --- | --- |
| `UnifiedPipeline_RemoteCalls::D124_callback__` | `UnifiedPipeline2::read_edt_data` 通过 `getProperty` 取得 `OSData`，长度恰好等于请求字数乘四，能取出相应字节 | 回调在 `+0x140` 调用读取函数，`+0x144` 把成功位写到 DCP 回复的 `+0x20`。本例要求 4 字节 |
| `DCPDPServiceProxy::publishColorIndex` | 从传入的服务取得字符串类型的 `color-accuracy-index-key` 和数值类型的 `color-accuracy-index` | 在设备树平面的 `/product` 下，以前一个属性的内容为键，发布后一个 `OSNumber` 对象 |

第二条由 `DCPDPServiceProxy::start` 在位置值为 1 时调用。`DCPAVProxy::start` 读取 `EPICLocation` 字符串，与 `External` 比较后取反。发布函数在 `+0xcc` 调用属性设置，未将该调用的返回值当作 D124 回执。上述类型分别由主机的类型检查、`OSData` 长度与取数方法、注册表读写方法核对。

这给 macOS 留下一个可区分的观察点。若只在 `/product` 看到数值型属性，优先核对它是否出自代理发布。要判断主机是否提供过索引，还需找到对应内屏读取对象上的数据型属性和成功回复。两条路径之间若存在转换或转发，需要另找证据。

## 尚未确定的启动顺序

[iBoot 的资源顺序](2026-12-28-j604-aura-handoff.md)只限定同批投递。DCP 本地还有一条候选路径。`0x12396c` 检查能否读取详细面板信息，`0x184cbc` 和 `0x184d38` 分别检查长度与版本，符合条件可在 `0x184e78–0x184ecc` 发布颜色索引。本机是否经过它、索引何时可读、板级包第一次成功解析是在逐屏 ADCL 之前还是之后，现有接管日志均未覆盖。原厂主机对照来自同版代码，尚缺该路径的 macOS 运行记录。其他构建要重新核对方法和类型。
