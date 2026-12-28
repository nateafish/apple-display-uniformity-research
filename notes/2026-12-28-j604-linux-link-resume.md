# J604 熄屏后的 A550 会迫使显示服务重新握手吗

2026-12-28 · Aurora 7.4.0-aurora22 · Apple 26B123 的 J604 主机与内屏 DCP · 另列原生 26D5036l 证据

**A550 之后有一条沿用原共享区、重新开放四个调用通道的路径。** 同版 Apple 主机和 DCP 各自有相应处理。Linux 重亮时恢复 RTKit 通信、补传刷新补偿表（PRC）和收到新的 IOMFB 启动通知（INITIALIZED）是三件事。前两项可以在没有新一轮 A451 的情况下发生。V3 的交付条件里也没有等待第二次 A451 这一步。

## 实机记录能确定什么

沿用[八次启动](2026-12-28-j604-linux-prc-start.md)与[十次普通重亮](2026-12-28-j604-linux-prelight.md)的内屏日志，按每次启动第一条关屏消息分开统计。未新增实验。

| 内屏事件 | 8 次初始阶段合计 | 10 次关屏再亮合计 |
| --- | ---: | ---: |
| 从文件加载 PRC 完成 | 8 | 0 |
| 72 张 PRC 表上传完成 | 8 | 10 |
| 初始化功耗表时的读取提示 | 8 | 0 |
| 创建默认帧缓冲表面的失败提示 | 8 | 0 |
| 加载 CA 数据时的版本提示 | 8 | 10 |

这些提示能区分两段日志的常见特征。它们都不能代替端点消息。四次成功发布（三次 V3、一次 V4）还有两条更直接的证据。

- 每次只见一次 Expert 端点检查，阶段 1 和阶段 2 也各出现一次，全部早于首次 PRC 上传完成。按[内核来源时间](2026-12-28-j604-linux-log-timing.md)重算，阶段 2 到真正发布相隔 28.500～48.493 秒。关屏后进入阶段 3，补传 PRC 后才进入阶段 4。四次均在开屏前收到能与发送配对的属性回复。
- 属性回包到阶段 5 只隔 0.049～0.273 毫秒。补充[上次时间线](2026-12-28-j604-linux-prelight.md)中的等待细节，驱动先等属性回复。若传输及属性状态均成功，还会检查解析器回执，回执为零时最多等 12 轮，每轮约 10～11 毫秒。四次单项成功日志均早于回包，回包后未出现一轮完整等待。成功、失败或重复回执都会结束轮询，等完仍可开屏。阶段 5 只描述传输成功。

本地 V3 与 V4 的 `dcp.c` 第 7407～7408 行先准备 Expert，再启动 IOMFB。`j604-bcal.inc` 第 43～57、117～151、162～212 行限定了行为。驱动只认领一次端点，服务回调登记槽位。发送时仍要等服务就绪、取到有效引用并复核端点。阶段 2 表示端点启动且副本备妥，无法由此确定服务回调发生的时刻。同一槽位可以再次回调。现有证据支持复用了主机的准备结果，无法确认远端对象从未换过。

## Linux 热重启与首次启动的区别

1. [关屏成功路径](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L13690-L13749)先等 D572 并检查显示地址转换单元的结果，再等待调用通道空闲，执行[链路关停请求](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3264-L3292)，然后请求 RTKit 空闲。源码中旧名称为 500，[本版方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L268)对应 A550。
2. [显示热重启](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15231-L15243)调用 [RTKit 的保留式重启](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L3017-L3066)。驱动重置管理消息的等待状态，保留端点位图、缓冲区和环形队列。最后一段[端点表回复](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L433-L459)完成后直接返回，省去普通的端点启动步骤。[管理层等待](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/soc/apple/rtkit.c#L3324-L3394)处理端点发现和电源应答。[随后](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15294-L15386)可用已缓存的 PRC 同步补传。
3. IOMFB 另有[共享区建立、初始化完成、普通调用三类消息](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.h#L41-L73)。[初次启动或从磁盘映像恢复](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10475-L10560)会发 SET_SHMEM。[收到 INITIALIZED](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10390-L10417)才从这个入口进入[带 A451 的启动回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6320-L6386)。上述正常热重启没有直接调用共享区建立函数。本机版本也不会打印仅给 H17P 的初始化消息。

## 26B123 原厂主机和 DCP 的交叉核对

以下来自同版恢复镜像的静态检查。主机位置相对具名函数起点，DCP 偏移从去掉 4 KiB 头后的正文起算。两端各自维护本端状态。

- **A550 的第一个参数决定是否走额外清理。** 原厂主机 `DCPPowerManager::set_power_state` 在目标为 0、链路未忙的分支，取系统休眠状态，与 1 比较产生第一个布尔量。第二个量来自服务对象比较。`+0x324` 调用 `link_shutdown_signal`，后者在 `+0x44` 编码 A550。随后主机调用 `wait_for_idle`，成功才继续关驱动电源。休眠状态不为 1 时，正常分支跳过 `+0x404` 的 `tear_down_link_service`。Linux 在上述源码中将第一个量设为零。
- **同一调用的接收端。** DCP 在 `0x19f1c8` 一带把 A550 分派到 `0x1b33ac`。正常路径在 `0x1b3688` 等待通道空闲。第一个量为零时，在 `0x1b3718` 跳过额外清理。关停通道的循环位于 `0x1a0278～0x1a02e4`，将前四个槽的状态置为 2，置位链路内的忙标志。
- **恢复通道。** 主机 `AppleDCPLinkService` 的 `wait_for_idle` 和 `power_state_handler` 两个内部回调分别暂停和恢复相同的四个槽。恢复分支将状态 2 改回空闲的 0，清忙标志并唤醒等待者。DCP 在 `0x1a0558` 的电源回调中也有对应分支，满足初始化和供电条件后，`0x1a071c～0x1a0764` 执行相同操作。
- **初始化另有等待条件。** 主机的 `link_wait_for_ready_gated` 检查就绪标志，`link_get_stream_by_thread_id_gated` 在没有空槽时等另一个位置。在主机和 DCP 的链路结构内，就绪标志和忙标志的偏移均依次为 `+0x4c` 和 `+0x4d`。DCP 建立共享区后在 `0x1a0f68` 写入前者，启动流程在 `0x33320c` 调用就绪函数，匹配模式下发出类型 1。上述通道恢复循环清的是后者。还有收到类型 1 后调用就绪函数的分支，不能排除其他入口独立触发通知。

## 给 macOS 的建议

[原生 26D5036l 的一次实测](2026-12-27-j604-macos-service-age.md)支持内屏服务和 Expert 注册条目从开机沿用到唤醒后。条目仍存在、调用通道可用、背光已停机须分别核对。上面 26B123 的函数位置不适用于该构建。

V3 通过 Expert 属性触发整包重读。原厂[逐块交付](2026-12-28-j604-bcal-single-block.md)走 IOMFB，两条通信路径分开。下一步优先查[原厂加载器](2026-12-28-j604-bcal-delivery.md)是否能在背光停机、通道可用时取得含目标 BCAL 的记录，单独交付块 47，且早于下一轮背光配置。目前可以优先查重亮时的通道恢复和上电先后顺序，无需预设必须再发一次 A451。仍缺重亮时的端点级实测、原生块 47 的单项结果，以及采用哪张表的独立证据。通道恢复本身不能说明校准、LUS 或统计结果是否保留。
