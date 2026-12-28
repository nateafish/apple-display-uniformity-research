# 为什么 macOS 能看到两项能力，Linux 重读时 DCP 却查不到

2026-12-28 · J604 内屏 · Aurora 7.4 · Apple 26B123

**同名属性有两个方向。** DCP 启动时可以把 ALSS 为真、ACSS 为假作为布尔值发给主机显示服务。V3 重读时，解析器在 DCP 一侧取的是有长度的数据。只看 macOS 显示服务上有这两个布尔值，仍然不知道重读时能取到哪份数据。

## 已有记录和本机模块

- [四次属性投递](2026-12-28-j604-linux-capability-order.md)都能取到 ADCL 并报告 BCAL 成功。之后同一次解析又有三次能力查询落空。复查 14 次启动的内屏文本，按完整方法名检索 D108、D400、D565 均未命中。部分服务创建提示在 [Linux 中归为调试消息](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-syslog.h#L192-L200)。不能按文本缺失给回调计数。
- 从 V3、V4 Zero 和 LUS 读回版的三个启动内存盘分别取显示模块，用 D400 专用函数定位 27 系列回调表，并核对重定位及长度。三份均符合下表，两个处理函数的机器码也与各自打包前的目标文件一致。
- [已有 macOS 检查](../experiments/j604_loader_sequence.py)对这两项采用 ALSS 为真、ACSS 为假。[取值位置](../experiments/factory_bcal.py)为内屏对应的 IOMobileFramebuffer 服务。本轮只复核已有代码和记录，未在 macOS 重新采集。

| 回调 | 请求和回复字节数 | 这三份 Linux 模块的行为 |
| --- | --- | --- |
| [D108](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1063-L1070) | 0 和 4 | 回复首字节为 1，没有属性名或数据输入 |
| [D400](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L777-L795) | 76 和 3076 | 核对提供者标记与键，从设备树节点取数据，填写长度 |
| [D565](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1115-L1121) | 72 和 4 | 和 D108 使用同一函数，回复首字节为 1，不保存传来的属性 |

[回调封装](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_internal.h#L92-L100)会经过跟踪点，再写[固定真值](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1032-L1035)。函数自身返回已处理与写给 DCP 的回复是两件事。

## 启动时从 DCP 发往主机

DCP 位置从去掉 4 KiB 头后起算，macOS 位置用同版主机函数内偏移。

1. [A451 入口](2026-12-27-j604-linux-attachment.md)在 `0x2961e0` 设主机服务标志。走到 `0x296a98` 的分支会先在 `0x2964d0` 调 D108，随后通过主管线的 `+0x2f8` 调用 `0x312e80`。启动函数也有其他返回分支。
2. `0x387aec–0x387b0c` 分别用 0 和 1 初始化两个布尔对象。主管线进入上述方法并正常返回时，按顺序经过 `0x313678` 的 ALSSSupported 和 `0x3136b4` 的 ACSSSupported 发布点。前者取用 1，后者取用 0。若主机服务标志仍开启，显示方法在 `0x1ef404` 调 D565。这里发给主机的是属性名和布尔值。
3. 26B123 的 macOS D565 回调在 `+0xb4–0xd4` 选择系统布尔对象，在 `+0x130` 调用方法表 `+0x288`。AP 和 Shim 对应槽位均为 `IORegistryEntry::setProperty`，`+0x134` 保存该方法的结果。这个方向足以解释为何主机能看到相同的布尔值，尚无该次运行的逐条回调。

## V3 重读时 DCP 到哪里取值

- **先找服务。** 读取 `display-data-adcl` 在 `0x2f8594` 取服务，三次能力查询在 `0x32e098` 取服务。都经主管线 `+0xae0` 到 `0x2982a0`。主机服务标志等于 1 时，先在 `0x2982e0` 调 D108 并检查首字节，再看本地缓存。即便缓存已经存在，仍要先做这个检查。因此标志连续为 1 时，这四次取值会在同一位置调用 D108 四次，启动阶段另计。这是路径推算。
- **D108 只确认服务。** macOS 的 D108 回调在 `+0x50` 调用 `create_product_service`。该函数先看缓存，必要时查找、建立代理并尝试登记 PROD，最后按对象是否存在返回。D108 回复不带 ADCL 内容。
- **随后在 DCP 侧读取。** 两处取数调用分别在 `0x2f85bc`、`0x32e0b8` 把第四个参数设为 1。服务方法在 `0x255edc–0x255ee0` 因此转入本地读取，绕过 `0x255fac` 的 D400 请求。实际查询在 `0x255dc0` 使用显示服务保存的提供者对象。结果还要经过类型检查并有非零长度，才到 `0x255e00` 复制数据。单凭第 10114 行无法区分缺键、对象类型不符和空数据。

## 给 macOS 的判据

追查整包重读时，应先分开主机的布尔发布和 DCP 读取的数据。这四次取值都跳过 D400，单改 Linux 的 D400 回复无法直接给这四次查询补值。若原厂主机走[独立块 47](2026-12-28-j604-bcal-single-block.md)，可以直接核对对应内屏的块回执和开屏次序，无需用两个布尔值猜测 BCAL 状态。还缺原生 macOS 的同轮记录、实际构建匹配，以及 LUS 和统计系数能否同时保留的实机结果。
