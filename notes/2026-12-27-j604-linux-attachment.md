# J604 在 Linux 单独交付 BCAL 附件的条件

2026-12-27 · M4 J604 · Aurora Linux 7.4.0-aurora22 · DCP 27.2（26B123）

**沿用原版刷新补偿的发送方式，描述能到达，样本不一定能到达。** 同版固件的主机服务标志为 1 时，沿用该方式会让块 47 接收函数拿到空附件。标志为 0 时能看到映射请求，实机上的映射结果未知。两种情况都没有找到原版驱动能成功重送完整 BCAL 的证据。

## 原版 A119 实际传了什么

[源码复核](../experiments/j604_linux_a119_abi.py)固定到 [aurora22 对应的内核提交](https://github.com/aurora-silicon/linux/commit/de3d42b76e4f3aaf6b47159955504a79853859b9)，核对 apple 和 epic 目录内 251 份 C 源码、头文件和包含文件的整体摘要。27.x 的 A119 设置方法标识有五处直接使用，分别用于[启动时发送刷新补偿](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6320-L6364)、[按需补传刷新补偿](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6333-L6397)和[清理图层颜色曲线](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6416-L6457)。没有找到同版内核将 BCAL 附件送往块 47 的调用。

编译原版[结构定义](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L2598-L2617)、[两项 PRC 填充函数](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-prc-cal.c#L398-L423)和颜色曲线参数函数，只在内存检查输出。每次把目标缓冲预填为非零再调用。1 份配置和 72 份合成查找表请求均将任务字段、未用数据区和尾部 16 字节清零。整条请求为 4,204 字节，其中参数占 84 字节，内联区 4,096 字节，长度 8 字节，保留区 16 字节。颜色曲线参数选择块 52。

J604 的块 47 v1 要求 288 字节描述和零个索引参数。2,016 个分区各有六个 16 位样本，有效载荷共 24,192 字节。原解析器为附件分配 32,768 字节，并把这一容量写进描述。不能把 24,192 字节按 PRC 那样拆成多份独立的查找表。共享消息本身可容纳多少数据，也不能说明接收器已经取得独立附件。

## 空附件和成功映射的对照

[同版离线实验](../experiments/j604_linux_attachment.py)在私有内存中用合成的原样 A 和清零 B 生成描述。只沿用上面实测的零任务、零尾部形态。假定已找到登记对象、背光未处于活动状态、此前 A 有效。两种输入的结果相同。

| 受测条件 | 块管理器及接收函数的结果 |
| --- | --- |
| 主机服务标志为 1 | 传下去的附件指针与长度均为零。接收函数返回 `0x80000001`，按 A119 的状态转换函数得到 4。原有 BCAL 软件有效位也已清除 |
| 主机服务标志为 0 | 走到映射请求，传入描述中的引用和 32,768 字节容量。此处还没有可用的映射结果 |
| 另设一组，假定外部映射已成功 | 接收成功，状态转换结果为 0。将后 8,576 字节分别填零和非零，接收对象快照相同。接收返回后覆盖模拟附件，背光对象仍保留原先复制的 24,192 字节 |

末行是接收侧阳性对照，不能当作 Linux 已经取得映射。附件复制完成之前仍须保证其有效。软件样本副本与硬件实际采用的分区表也有不同的更新时间。

地址以去掉 4 KiB 头的 26B123 DCP 为基准。实验从 `0x274b54` 运行 A119 入口，进入块管理器，使用模拟服务对象和已登记的块。核对版本元数据后，在 `0x1dbaf8` 的映射请求或 `0x1dba18` 的回调边界停下。另用同版访问函数、回调参数整理、块形状检查、`0x2d37bc` 接收函数和状态转换做分段验证。外部映射、对象查找、锁、缓存服务和真实通信均不在本实验内。主机服务标志、背光活动位和屏幕亮灭各有对应状态，关屏回执无法证明前两者的取值。

## 离线复核

在项目环境运行。第一条命令需要小端环境、Clang 和上述提交的源码目录。第二条只按范围读取 Apple 公开恢复包中的相关成员，已有同版带头解压 DCP 时可改用 `--file` 加本地路径。两个实验均不需要逐屏数据或管理员权限。

```sh
.venv/bin/python -B experiments/j604_linux_a119_abi.py "$linux/drivers/gpu/drm/apple"
.venv/bin/python -B experiments/j604_linux_attachment.py --apple
```
