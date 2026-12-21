# 寄存器打印与亮度修正实际调用了什么

本机为 Mac16,1／J604AP，Apple M4，macOS 27.4（26D5036g）。为了定位 LEC 何时读取电流表，本轮检查通常可见的 IOMobileFramebuffer 导出和内屏配置。分析沿本机库、匹配的恢复内核和 DCP 一直追到实际处理函数。未调用下列诊断或设置方法，也未写入显示状态。

## 寄存器打印在本构建上没有读表动作

IOMobileFramebuffer 的三个导出 GetDebugTraces、EnableDebugTracing、EnableVBLTraces 在初始化时分别挂到内核连接分发表的 +0xf20、+0xf28、+0xf30。三处实现都直接返回 0xe00002c7（kIOReturnUnsupported），在返回前没有调用驱动。

printDisplayRegs 有实际的调用链。库交给 UserClient 的 0x1a 项，匹配的内核经方法槽 +0xad0 把请求送到 DCP 的 A505，输入和返回缓冲的长度均为零。DCP 入口 0x1f4bb4 检查状态，允许时经 0x1eec8c 到方法槽 +0x610。镜像内两张匹配表均指向 0x1e39ac，单条 ret。因而在已解析的路径上，即使 UserClient 返回成功，也没有寄存器内容可供观察。此处未穷尽不同的诊断或固件构建。[通道图例的独立核对](pza-readout-scope.md)

## 亮度修正与调试标志有各自的目标

| 入口 | 本机代码中可见的处理 |
| --- | --- |
| SetBrightnessCorrection | UserClient 的 0x32 项把一个整数交给 A478。DCP 的 0x1f6cd0 读取四字节标量，调用属性 19，对应 brightnessCorrectionB。0x266470 至 0x266480 的默认路径以 0x10000 设置同一属性。整个请求未传表、区号或分组选择。 |
| SetDebugFlags | UserClient 的 0xf 项按掩码更新 AP 对象 +0x378，发出 A519。DCP 在 0x1f3df4 或 0x1f3e2c 将一个字写到显示对象 +0x59f0。0x1e3308 至 0x1e3314 有一处把该字和另一个软件状态比较。这里没有发现将输入直接交给 LEC 控制字或给逐区写出提供零值的分支。 |

亮度修正的结果说明这条已识别接口只能送出一个标量。调试标志的静态核对未覆盖所有间接下游副作用。第 2～5 位依旧只能确认由同一个 BCAL 有效标志产生，本轮未取得电路分别读取四位的证据。[首个 LEC 作业边界](pza-first-lec.md)

## 复查

[程序](../../../experiments/pza_host_observation.py) · [脱敏输出](pza-host-observation.json)。在匹配构建的仓库根目录运行。依赖同构建的暂存恢复内核、DCP、Capstone 和本机的 dyld_info。程序只读取映像，不打开显示连接。

    python3 -B experiments/pza_host_observation.py
