# J604 的 macOS 内屏服务从开机沿用到了唤醒后

本次启动的证据支持 macOS 保留了同一个内屏帧缓冲服务和内屏 Expert 端点。此前只看到唤醒时没有再次打印 Created AP Services。这次利用注册表编号的分配顺序，能把当前两个条目的存在时间推到第一次切换预设之前，接近开机时内屏创建 AP 服务的时刻。

## 当前服务的编号何时已经分配

[复验脚本](../experiments/j604_macos_service_age.py)在 macOS 27.4（26D5036l）本机内核集合中核对了三个函数。IORegistryEntry 的 attachToParent 在 0xc4efd48 读取现有 64 位编号，非零时保留。为零时，在 0xc4efd64–74 将全局计数加一再赋给条目。另一条 init 路径在 0xc4ec508–51c 使用同一个计数，getRegistryEntryID 读取相同字段。苹果公开 XNU 的[新编号分配](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/iokit/Kernel/IORegistryEntry.cpp#L360-L374)和[首次挂接](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/iokit/Kernel/IORegistryEntry.cpp#L2080-L2092)可作对照。本机结论以当前构建的指令为据。

沿 IOMobileFramebufferAP、UnifiedPipeline2 和 IOMobileFramebufferShim 三个类分别枚举，支持二维背光的唯一服务均指向同一注册表条目。另按角色 DCP 单独选择内屏 Expert 端点。只使用普通注册表属性，没有打开连接。

| 本次启动的核对项 | 结果 |
| --- | --- |
| 内屏 Created AP Services | 1 条 |
| 目前仍在、且编号大于上述两个条目的显示端口代理 | 4 个均在该事件前后 1 秒内已有同类、同编号的内核日志 |
| 最早的代理日志 | 比内屏创建消息早 27.106 毫秒 |
| 上次 PMRD hibernateMode 0x0 记录 | 前后均可找到相同代理编号 |
| 反例 | 换用其他启动标识或移除可匹配的代理，两种情况都不产生时间判断 |

这些代理仅用于提供同一次启动的时间参照，它们属于哪个物理端口不影响编号比较。日志中的代理编号须能与当前注册表同类对象匹配。编号先后只限定注册表条目的存在时间，无法据此确定精确创建时间、服务是否一直活动、同一条目是否经历过 stop 和 start。

## 对 BCAL 保留的意义

若切换预设或这次 Deep Idle 使原主机对象被释放，再新建一个内屏服务，新条目的编号应晚于这些开机时就存在的代理。实测顺序与这个解释相反。[前次核对的 A450 路径](2026-12-27-j604-blm-deep-idle.md)从主机帧缓冲对象 free 进入，因此这条释放路径在本次睡眠中的可能性降低。DCP 内部仍可能单独重置、重建 BLM 或重新接收块 47。此次运行使用原厂校准，没有读回分区表。

运行 `.venv/bin/python experiments/j604_macos_service_age.py` 可在本机按本次启动重新查询。也可追加同一次启动的私有 NDJSON 日志路径。开机日志缺失时只能按现有记录判断。脚本不输出注册表编号或启动标识。
