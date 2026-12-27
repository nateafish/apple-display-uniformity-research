# J604 能否保留 BCAL 原表，只清分区输出的 S3～S6

2026-12-27 · M4 J604 · Aurora Linux 7.4.0-aurora22 · DCP 27.2（26B123）

**在模拟器里可以分开。** 给显示协处理器保留整份原始 BCAL，只让模拟输出端把每区的四个偏移字段存成零。背光统计重算后 35 项与原表逐项一致，两组 LUS 的 260 行也都能原样读回。这个输出端是实验增加的内存数组。Linux 是否有相同的控制能力、屏幕实际如何调光，需要分别判断。

## 在写出时清零，和重送清零表有什么差别

[上一轮](2026-12-27-j604-linux-attachment.md)根据打包完成后的记录计算了期望值。[本轮实验](../experiments/j604_linux_output_only.py)让同版打包程序在运行中向独立的模拟目标写入。目标接收每一笔写入并保存结果。随后在同一个模拟背光对象上运行统计重算，再读回 LUS。合成样本和本机已有的 A/B 副本得到了相同的结论。

| 供给打包与统计的输入 | 模拟目标如何保存 | 分区输出 | 与原表相同的统计项 | LUS 软件读回 |
| --- | --- | --- | --- | --- |
| 原始 A | 原样保存 | 原值 | 35/35 | 260/260 |
| 同一份 A | 仅清 S3～S6 | 8,064 个偏移字段为零 | 35/35 | 260/260 |
| 同一份 A | 取消清零后重新打包 | 回到原值 | 35/35 | 260/260 |
| 另一个对象接收清零版 B | 原样保存 | 与第二行的分区输出相同 | 33/35 | 260/260 |

前三行共用同一个背光对象，只交付一次原始 A。打包器读取全部 12,096 个 16 位样本。原始样本区没有新增写入，统计代码仍然读取原表的偏移样本，读取位置和宽度与基线完全一致。与基线相比，分区打包器发给模拟目标的 26,370 次写入顺序、地址和值逐项相同。这个数量只计分区所在的内存窗口，另有四次共享区写入和 35 次统计写入，与上一轮合计 26,409 次的口径一致。

每区占三个 32 位字。前两个字各有两个 13 位偏移字段。模拟目标只对这 4,032 个字中的偏移字段清零，余下 2,016 个填充字原样保存。独立按六项样本计算的期望值与保存结果逐区一致。S1/S2、轴、满量程码 20646、背光对象快照、对象外的行存储与统计共享区均通过比较。检查也覆盖了 BLAH、BLTS 和已测的 Sloper 控制条件。这里没有运行所有显示模块。

完整配置中的打包调用和待重装分支都做了对照，另一次重复打包也得到相同结果。两个调用点都是 DCP 内部的操作。模拟目标的行为由实验指定，程序没有改写 DCP 指令，也没有向设备发出请求。这里的“输出”指打包器的写出结果，实际电路何时采用哪些值、零码是否正好消除可见偏差仍未知。

## 打包器已有的补零分支能否代替模拟目标

[在 26B123 中核对了打包循环和调用位置](../experiments/j604_linux_zone_paths.py)。保留原来的三条轴时，偏移轴有四个点，另两条轴的点数相乘得到 S1/S2 的两项。每区输入长度为六个 16 位数，输出时每区先保存两个偏移数据字，再补一个零字。

* `0x2c53a4` 确实有直接转向补零的分支，条件是偏移轴点数为零。同一个数还参与计算每区输入长度、写出轴及点数、选取统计样本。按零点推算，每区输入会缩成两项，整份有效样本从 24,192 字节变成 8,064 字节。原始六项布局和轴无法同时保留。这里仅做算术和控制流对照。
* 清除 BCAL 有效位会跳过两组样本的打包，无法保证已有偏移被清零。构造主控制字时，第 2～5 位都取决于这个有效位。第 20 位另受 Sloper 条件影响。另一个连续写 8,400 个零字的循环从流内偏移 `0x707000` 起，目标偏移区从 `0x6b8800` 起，两者不重叠。
* 每写出一个偏移数据字后，程序才检查并调用可选的流观察函数。返回后重新从原对象读取轴点数。没有看到用观察函数返回值替换该数据字的步骤。

同版主代码段中，只有完整配置和待重装两处直接转入打包器，均从函数开头进入。另核过直接取址和按八字节对齐的表项，未穷尽运行时生成的指针。这里的地址均为去掉 4 KiB 头后的镜像位置或流内相对偏移。

## Linux 能否利用连续换帧单独控制这四项

[Linux 背光接口](https://docs.kernel.org/gpu/backlight.html)提供亮度和电源控制。aurora22 的 [27.2 方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L209)把提交画面的请求标为 A458。内屏亮度随[包含画面的提交](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L8992-L9015)交给 DCP。[离线检查](../experiments/j604_linux_swap_scope.py)校验了与上一轮相同的 251 份源文件，再编译原版结构和部分构造函数。只看生成的内存内容，未调用发送或调度函数。

* 对比[普通 v27 请求](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L17-L50)的全部 4,084 字节。几何、图面宽度和缓冲地址按预期改变。旧结构的四个背光相关字段单独变化时，生成的请求相同。
* 给成功亮度更新的[编码分支](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L679-L707)输入 0～1,000 共 1,001 个合成整数亮度值。与无更新的请求相比，只有更新标志和整屏亮度数值参与变化。另用 200 尼特白点、两倍动态范围做一个[稳态 EDR 对照](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L519-L625)，变化限于整屏亮度、上限、缩放、余量和对应标志。
* 驱动中的 [BLM 稳定过程](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L2765-L2794)会在条件满足时重复提交静止画面。按[阈值 9](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L2653-L2665)生成九个不同编号的[重复提交请求](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L2182-L2245)，画面描述、区域和缓冲地址保持相同，亮度块为空。测试只构造请求，实机的调度次数取决于画面、EDR 和缓存等条件。

重复画面可以给动态背光更多更新机会。上述请求都在主机提交画面时形成，没有取得 DCP 刚打包的分区数据，也没有给四个偏移字段提供单独的选择项。前一轮的[块 47 接口](2026-12-27-j604-linux-attachment.md)改动的是打包和统计共用的输入。两边都没有实现本轮的模拟目标。

### 亮度校正和颜色矩阵

[主机的 A473 颜色矩阵](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L131-L144)只有九个系数。名字接近目标的 A478 在[矩阵更新后](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L4609-L4622)传入一个数值，原版使用 1.0。两处都没有提供分区输出表。上面的 EDR 测试只检查请求构造，驱动的[默认内屏 HDR 名单](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L6127-L6146)中未列出 J604。

## 关屏、重装与重新初始化

[26B123 的寄存器流](../experiments/j604_linux_output_stream.py)创建时，读写偏移都为零。正常上电按模式 0 → 1 → 2 成功转换、期间没有其他改写时，0 → 1 把读写偏移都设为 `0x1000000`，1 → 2 只把读偏移清零。2 → 1 又恢复读偏移。按目标 5 的两张尺寸表，几何都是 36 × 56，容量参数是 2,800。写偏移为 `0x1000000` 时，S1/S2 在流内从 `0x16c0b40` 开始，每区 40 字节。S3～S6 从 `0x16b8800` 开始，每区 12 字节。前面的零偏移实验用作对照。

主控制字在打包前经历一次写入、一次读回、一次写回。后一次写入保留读回值的第 2～5 位和第 20 位。读写偏移不同时，两个位置在硬件上是否指向相同状态还不清楚。从地址差不能推出存在两张可以自行切换的表。

完整配置会调用打包器，不靠待重装位决定是否执行，也不在这里清除该位。关电时，背光模块通过资格检查后会再次置位。下一次上电若保留有效对象并执行静态配置，程序先处理控制字，再按待重装位调用打包器，返回后清位。若跳过静态配置就没有这次调用。若 BCAL 无效，打包器可以立即返回，外层依然清位。冷初始化还会清除有效标志和样本区，因而需要另查原始数据何时重新装入。

## 动态局部调光还缺什么证据

[同版背光微控制器 M3](../experiments/j604_linux_output_m3.py)确实读取控制字第 20 位。对其代码每隔两个字节检查直接常量和同一寄存器上相距不超过 20 字节的 MOVW/MOVT 组合，能找到控制字地址，没有在对应的两段分区表范围找到同类常量。程序仍可能动态计算地址，硬件内部也可能直接取表。该检查不能确认实际采用哪张表、何时生效或光学响应如何。

实测若要对比局部调光，需固定画面、亮度、图层、刷新率、EDR、静置时长和拍摄曝光。额外图层会影响[静止画面的重送条件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L2026-L2082)。可将[重送计数与合成画面校验值](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L3033-L3110)用于排查输入差异。动态表现仍须比较相同黑底亮窗移动或熄灭时的亮区峰值、近端光晕、远端黑位和响应时间，同时保留未改动与恢复后的重复测量。

## 离线复核

在项目环境中运行。默认使用合成 A/B。可加 `--pair` 和已有本地 A/B 目录，仅输出汇总。使用 `--apple` 时按区间读取 Apple 公开恢复包到内存。已有本地公共材料时可完全断网运行第二条命令。

```sh
.venv/bin/python -B experiments/j604_linux_output_only.py --apple
.venv/bin/python -B experiments/j604_linux_output_only.py --files "$dcp" "$dven"
```

`dcp` 是带 4 KiB 头的解压 DCP，`dven` 是 J604 板级 IM4P。测试会校验两者的版本摘要。

单独复核打包循环可运行 `.venv/bin/python -B experiments/j604_linux_zone_paths.py --apple`。已有同版解压 DCP 时，可把最后一项换成 `--file "$dcp"`。

用小端环境和 Clang 复核主机请求，`linux` 指向 [aurora22 固定提交](https://github.com/aurora-silicon/linux/commit/de3d42b76e4f3aaf6b47159955504a79853859b9)的源码根目录。

```sh
.venv/bin/python -B experiments/j604_linux_swap_scope.py "$linux/drivers/gpu/drm/apple"
```

下列两项仅读取同版解压镜像，分别检查重装与 M3 的直接地址。

```sh
.venv/bin/python -B experiments/j604_linux_output_stream.py "$dcp"
.venv/bin/python -B experiments/j604_linux_output_m3.py "$dcp"
```
