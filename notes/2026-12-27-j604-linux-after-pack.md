# J604 打包结束后，Linux 能否赶在硬件取表前只清 S3～S6

2026-12-27 · M4 J604 · Aurora 7.4.0-aurora22 · DCP 27.2（26B123）

**目前没有找到 Linux 能单独控制的取表时点。** 在离线数组里，等打包函数返回再清零，最终保存的分区表可以和[写入时清零](2026-12-27-j604-linux-output-only.md)完全相同。可是在函数返回的一刻，两份表的内容不同。如果电路已经取过表，事后检查分区表、统计或 LUS 都无法判断它当时取了什么。

## 打包结束时，原始偏移已经写完

[时序对照](../experiments/j604_linux_after_pack.py)使用 26B123 原有的打包程序。每次调用向模拟流写出 26,374 个 32 位字。前 166 次之后，余下 26,208 次刚好按分区交替排列，完整覆盖 2,016 区。每区先写 S1/S2 所在的十个字，再写 S3～S6 所在的两个数据字和一个填充字。按 1 起算，第一次写偏移是第 177 次，最后两个偏移数据字是第 26,372、26,373 次。末笔是填充字。

从函数尾部 `0x2c5528` 到完整配置返回点 `0x2c3d68` 或待重装返回点 `0x2cafe8`，没有新增流写入。两处返回点都还在 DCP 内。完整配置下一步分支到 LUS 处理。待重装路径先清待办位。测试里的再次上电分支也会执行 LUS 处理。三条路径在本次调用余下的范围内都没有再写这两组分区数据。观察到的执行顺序没有给出硬件取表的时间。

## 两份最终结果相同的表，取样时可能不同

三组都只接收一次原始 A。第二、三组的清零动作只发生在实验用的 Python 数组里。每次干预只清 4,032 个字内的 8,064 个 13 位偏移字段，保留填充和其余位。

| 取样位置 | 原表对照 | 写入时清零 | 函数返回后再清零 |
| --- | --- | --- | --- |
| 最后一次写完，函数还没返回 | 原值 | 零 | 原值 |
| 回到调用方，第二次处理之前 | 原值 | 零 | 原值 |
| 第二次处理完成，随后重算统计 | 原值 | 零 | 零 |

合成样本与本机已存原始 A 各跑两组 LUS 选择，每组连续六个事件，共 24 次三方对照。其中 16 次启用清零，其余是空闲和恢复。即使上一次保存的是零，下一次待重装仍先写回全部原始偏移。空闲路径保留上次结果。取消干预后再做完整配置，模拟目标恢复原表。

两种清零方式的最终数组、原程序发出的写入、统计读取位置、背光对象和共享区逐项一致。与原表相比，最终数组只在目标字段有差异。35 项统计重算、260 行 LUS 读回、每组选取的 13 页缓存输入通过对照。完整配置和模拟再次上电还核对了 200 个直接写出的 LUS 字。统计是在各次调用后由测试单独发起，不能据此确定真实帧内先后。这里也没有模拟面板取样、光学反馈或全部显示模块。

## 写后回调能不能让 Linux 换掉这笔数据

[同版静态检查](../experiments/j604_linux_after_registration.py)确认，流对象的 `+0x18` 在创建时为空。打包函数内有 24 处可选调用。每一处都先写入、再检查这个字段。沿各处分支追踪到返回寄存器被覆盖或函数退出，打包器没有使用观察函数的返回值。另一个时序包装对象保存了原流，仍然先写再检查。流的模式队列位于不同的 `+0x10`。

[离线观察实验](../experiments/j604_linux_after_observer.py)给模拟流加了一个只记录参数的接收端，分别让它返回 0 和全 1，再与没有接收端的基线比较。合成和本机原表各跑了待重装、完整配置清零、恢复三次。每次带观察的打包都收到 26,374 次通知，包括 4,032 次偏移数据和 2,016 次填充。每次通知的地址和值都和前一笔写入请求完全相同。两种返回值和无接收端的结果一致。

这里还出现了一个容易误判的现象。让模拟目标在收下数据时清零，观察函数仍收到原始偏移。回调发生时，模拟目标中的对应字已经是零。**通知反映的是打包器发出的值。** 它不能充当硬件回读，也没有提供一个让 Linux 同步修改整张表的返回参数。假想接收端不另写内存。实机是否存在带其他副作用的接收端，仍无证据。

属性名也容易引起误解。26B123 的三个登记器共有 194 处直接调用，其中未发现编号 99 的 `registerTraceEnable`。编号 100 的 `frameInfoTraceEnable` 确实登记了。回调先判流存在，再使用另一处帧信息缓冲，每条记录 160 字节。核对显示对象 `+0x5f38` 的 59 处直接读取时，只追到首个分支、返回或直接使用。这个范围内没有找到给原流安装观察者的操作。未覆盖任意别名和全部间接注册。

## 分区数据是写入 Linux 缓冲区，还是直接写到设备映射

[26B123 的目标追踪](../experiments/j604_linux_after_destination.py)给出了更直接的判断。**在追到的正常创建路径中，打包器本身就在向显示设备的映射写数据。** 搜索“打包完成后等 Linux 下发整张表”的前提，在这条路径上没有得到支持。

1. DCP 查询 `service-node-match`，满足条件时取 `adisp-register` 和 `adisp-register-len`。另一条路径使用内置范围。两者都把起点与长度交给相同的映射服务。
2. 新描述对象没有缓存映射。创建和首次请求的标志都是 `0x100`。两者合并后，在 `0x253ae4` 走到设备映射分支。返回值存到映射对象 `+0x30`。空地址诊断指明了 `RTK_vm_map_device`。本项只检查同版代码和方法表，未调用该服务。
3. 流的创建函数从映射对象的 `+0x10` 视图再取 `+0x20`，正好得到上述返回值，保存为流基址。显示对象的 `+0x5f38` 保存这个流。[启动、唤醒及静态配置的流传递](../experiments/j604_linux_output_stream.py)与本轮结果相接。偏移写入指令使用流基址和写方向偏移，随后才查观察者。

设备映射能说明这次写入发往哪里。电路仍可能在内部暂存、按帧切换或分批取用。没有把 DCP 发出存储指令的时刻当作 LED 电流改变的时刻，也没有假定两个写入位置对应两份可任选的校准表。

## Linux 知道寄存器范围，能否接管这批写入

[主机回调对照](../experiments/j604_linux_after_callbacks.py)还编译了 T8132 的硬件配置、D411 的原版处理函数和 D451～D453。地址全部换成虚构数字，外部服务只返回约定值或计数。这里检查的是驱动的响应能力，没有观测本次开机是否实际调用过这些方法。

* [D411](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1969-L2025) 按编号返回寄存器范围。驱动[收集资源](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L8967-L9006)后，允许另有[供固件使用的起点](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L9055-L9073)。使用 [T8132 对应配置](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11537-L11546)时，两个编号、两种起点和两种其余字段填充值共八组答复中，`addr` 和 `dva` 都随固件起点走，长度取资源长度。没有新分配缓冲。另一个使用地址转换的假设配置连续请求两次，同一编号只调用一次模拟映射服务。
* [D451](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L822-L845) 是单独的缓冲申请。为检验仅凭长度能否认出目标，特意用 24,192 字节这个数做合成输入。四种答复按请求决定是否带地址和对齐后的容量，并带有描述编号。没有证据表明 DCP 给这张表发过同样的申请。容量或长度相符不能用于认定内容。
* [D452、D453](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L847-L865) 对有效编号执行写或读顺序约束。两个选项取值下，测试只记录到对应的顺序操作，样本原样保留。调用没有把分区数据送到 Linux，也没有返回硬件已取表的序号。[内核的 DMA 屏障说明](https://docs.kernel.org/core-api/wrappers/memory-barriers.html)解释了这些操作约束的读写顺序。

D411 提供范围描述的方向是 Linux 到 DCP。它没有逐字转发之后的写入。D451～D453 服务于另一类有描述编号的内存，两条链之间缺少把本次打包结果交给 Linux 的步骤。也不能用 D572 管理扫描输出的地址转换来推断它能暂停这个设备的取表。

## Linux 收到的哪种通知能确认分区表生效

在 [aurora22 固定提交](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1057-L1154)中，27.2 的 D594 才是换帧完成，D590 绑定空处理函数。[主机离线对照](../experiments/j604_linux_after_callbacks.py)核对 251 个源文件的摘要，用驱动中的结构、方法表和回调片段处理合成消息。需要外部服务的动作只记录参数或次数。

| Linux 收到或发出的消息 | 可复核的处理结果 | 对本问题的作用 |
| --- | --- | --- |
| [A534 与 D572](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15373-L15400) | 电源请求与答复为 16、8 字节。D572 把开关交给[显示地址转换的数据流管理](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L13481-L13516) | 两处各有自己的完成状态。等待顺序不能确定回执到达次序，均未交付分区表 |
| [D598 背光通知](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2043-L2076) | 相同初态下遍历 256 种低字节，恢复亮度的处理结果相同。另查了 32 种重发状态和时间间隔 | 可触发亮度重发和恢复 EDR 变化，所查代码未读取参数来选择偏移表 |
| [D579～D581](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L1010-L1055) | D579 通过 64 种空闲缓存条件对照，D580 减少等待计数，D581 释放画面 | 这里的等待计数服务于画面缓存 |
| [D594](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1346-L1390) 与取消消息 D597 | 正常、拒绝、错号、重复和取消用例能区分。另构造 64 组完成记录，32 组表示已显示，其中 1 组满足[换算扫描时间](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1220-L1255)的全部条件 | 换算使用事后收到的画面时间戳。另一个名为 [flip_latch](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L1285-L1295) 的提前估算只作用于固定刷新率外接屏 |

这些组合是刻意构造的正反例，不能用 1/64 估计实机成功率。对于已经匹配到普通事务并且预留了背光更新的情况，即使 `shown` 为假，驱动也能[将事务记作完成并确认预留亮度](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L9124-L9166)。[重送计数](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L2347-L2378)在提交应答成功时就增加。[换帧失败](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L1356-L1369)也可能产生解除等待的 DRM 事件，同时在输出栅栏上报告错误。把这些计数或回执当成分区表生效信号，无法区分上面两种清零时序。

另核对了 [A033 的三种客户端登记方式](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6179-L6228)，共 9、9、14 个状态。D006 在两种输入下都返回固定的三个单位值，D589 回传输入中的画面信息，D596 记录换帧号和宽高。所查原版处理代码没有给 Linux 一个让 DCP 在分区打包后停下来、交出本批数据并等待确认的操作。没有给未解释的消息字段指定含义。

## 背光控制器启动、待机和作业完成时报告了什么

[同版 DCP 与背光 M3 的调用顺序](../experiments/j604_linux_blm_timing.py)显示，一条唤醒分支先调用含模块重装的流水线，再按条件启动背光。另一条启动路径可以跳过前一次流水线调用。已经活动时也可能直接返回。上层在 `0x25f614` 调用背光启动后，`0x25f61c` 用另一个模块此前的结果覆盖返回值。单看上层成功无法确认这次有新的分区写入。

M3 启动路径有自己的装载和活动状态。它与决定寄存器流读写偏移的模式分开。初始化消息在 M3 进入调度前发出。DCP 的等待带有条件，停用分支最多轮询 40 次，超时后仍可继续停用。组消息在一条分支上转到显示时序模块 VFTG，另一条分支则由初始化消息触发相应操作。没有发现一个对每批分区数据固定发出的确认消息。作业提交位置可以复用，LEC 计算和 SPI 发送分别有忙标志。已核对的完成处理没有给出分区表号或首次取表时点。

### 260 行 LUS 全部失败，初始化回执能发现吗

[回执对照](../experiments/j604_linux_after_receipts.py)把同一份原始 A 交给四个独立的模拟背光对象，分别组合两种偏移和两种 LUS 状态。失败组沿用[保留 BLSP 后重读的对照](2026-12-27-j604-linux-bcal-only.md)。各组都重新执行完整配置和统计重算，Sloper 请求均为开。

| 函数返回后模拟数组的偏移 | LUS 软件读回 | 第 20 位 | 新写出的 LUS 字 | 与原表相同的统计项 |
| --- | ---: | ---: | ---: | ---: |
| 原值 | 260/260 | 1 | 200 | 35/35 |
| 清零 | 260/260 | 1 | 200 | 35/35 |
| 原值 | 0/260 | 0 | 0 | 35/35 |
| 清零 | 0/260 | 0 | 0 | 35/35 |

给 DCP 内部的 `0x2c6160` 处理函数传入九种消息组合，各重复一次。两份输入、两个 LUS 组、四种状态合计 288 次。每次都跟踪读写，连重复写入同一个值也计入。日志服务只计数。初始化、停用和进入待机各写一个不同的状态字节，其余组合没有写入。这段处理代码没有读取背光对象或访问输出流。四种状态下，对应消息的返回值和写入逐次相同。

这个实验固定了收到的消息，回答的是处理函数会不会自行核对分区表和 LUS。它没有让 M3 实际发消息，也没有假设四种状态在实机上都会收到相同消息。特别是 260 行失败只在模拟负对照中复现，未确认当时 V3 实机的内部状态。

## 离线复核

```sh
.venv/bin/python -B experiments/j604_linux_after_pack.py --apple
```

也可以用 `--files "$dcp" "$dven"` 代替 `--apple`，输入带 4 KiB 头的同版解压 DCP 和 J604 板级 IM4P。默认使用合成原表。指定 `--pair` 和已有副本目录时只额外读取 A-original.adcl。程序只打印汇总。

静态登记检查使用同版解压镜像。观察实验的输入选项与时序对照相同。

```sh
.venv/bin/python -B experiments/j604_linux_after_registration.py "$dcp"
.venv/bin/python -B experiments/j604_linux_after_observer.py --apple
```

Linux 回调对照需要小端运行环境与 Clang。`linux` 指向 [aurora22 固定提交](https://github.com/aurora-silicon/linux/commit/de3d42b76e4f3aaf6b47159955504a79853859b9) 的源码根目录。

```sh
.venv/bin/python -B experiments/j604_linux_after_callbacks.py "$linux/drivers/gpu/drm/apple"
```

同版分区目标检查使用 `.venv/bin/python -B experiments/j604_linux_after_destination.py "$dcp"`。

背光 M3 的调用顺序只做静态核对。回执对照使用同版内存模拟，输入选项与前面的时序对照相同。

```sh
.venv/bin/python -B experiments/j604_linux_blm_timing.py --file "$dcp"
.venv/bin/python -B experiments/j604_linux_after_receipts.py --apple
```
