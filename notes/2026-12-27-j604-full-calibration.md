# J604 完整校准的用户数据不含 2016 区 BCAL

2026 年 12 月 27 日，Mac16,1，macOS 27.4（26D5036l），Pro Display Calibrator 214.3.5。实机核对内屏型号，静态检查主程序 arm64e、arm64e.x1 两个切片。没有运行完整校准，没有写显示器。

**在 J604 的内屏校准编码器中，找到了原色、刷新补偿和微调记录，没有找到编码 S3～S6 的 BCAL 记录。** 当前证据不支持用校准器的完整校准单独清零偏移。退出用户校准后系统能另外请求原厂数据，需独立判断这一步有没有重交块 47。

## 内屏型号选到了哪段程序

CoreGraphics 给出的内屏厂商和产品型号为 0x610、0xa05e。两份程序的型号表都用 0xa04e 为起点，索引 16 的条目指向同一个机型组 J604614。后续针对基础款 M5 的改选不适用于实测的 Apple M4。AppDelegate 的 calibrationProcess 在这个组跳到 calibrateInternal。这里的识别值是机型信息，不含屏幕序列号。

沿 calibrateInternal 找到了创建编码缓冲、两条 gamma 路径、原色校准、微调、提交和结束校准的调用。代码存在条件分支，调用列表没有按执行时序排列。commitInternal 检查的必需标志掩码为 0x1d。下表逐项核对写入的标签、长度和完成标志。

| 记录 | 版本 | 含自身头部的字节数 | 标志 | 关联的处理 |
| --- | ---: | ---: | ---: | --- |
| ADCL 容器头 | 5 | 36 | 0x01 | 用户校准容器 |
| UPCl | 1 | 48 | 0x10 | 原色校准或微调写入的矩阵 |
| PRC | 2 | 每条 1,572 | 0x04 | gammaCalibrationTwo 和 gammaCalibrationAPT |
| AFTG | 1 | 16 | 0x08 | autoFineTuneInternalInside |

这四位的并集正好是 0x1d。非 OLED 的缓冲容量是 113,284 字节。按 72 条 PRC 计算，36 + 48 + 72 × 1,572 + 16 = 113,284。这个等式核对的是容量，不能证明每次都填满。用户容器与[本机 1,528,040 字节的 v3 工厂 ADCL](2026-12-27-j604-calibration-tracks.md)用途不同。后者的 BCAL 正文就有 24,424 字节。

## 两种容易误认的背光数据

UBCl 的末尾是小写 l。它的编码器有两处来自 wprecalK11p 的直接调用，另一次来自检查 OLED 标志的辅助函数。[DCP 上 UBCl 进入 WPC 的用户补偿曲线](../evidence/local/2026-12-26-bcal/bcal-user-exit.md)，[BCAL 有独立的分派项](../evidence/local/2026-12-26-bcal/bcal-adcl-dispatch.md)。另一个名为 packBacklightPWMGains 的打包函数要求 12、16、192 个元素，后者为 12 × 16，和 2016 区每区六项的输入布局不符。不能用它的名字认定本机有逐区编辑功能。

## 块 47 可能在另一个时点出现

两份主程序都没有看到直接引用 IOMobileFramebufferSetBlock。普通内屏提交经过系统校准工具命令，另有结束校准的调用。主程序的[签名授权](2026-12-27-j604-calibration-tracks.md)说明权限范围，不能作为调用记录。[苹果列出的完整校准项目](https://support.apple.com/en-ph/guide/mac-help/mhlp275mr4b19/27/mac/27)是白点、原色、亮度和 gamma。

校准期间若出现块 47，需要再看发送方和载荷。用户记录直接提交、原厂加载器重新解析原表、DCP 自己重读资源是三种不同事件。[原厂加载器](2026-12-27-j604-native-reload.md)在用户校准请求成立时可以检查 BCAL。即使用户流程间接触发原表重载，校准器仍需要一份包含修改后分区样本的数据，才能复现 Linux V3。没有在这台机器上观察到一次完整校准的真实回执。

## 复核

在这个构建上执行 `python3 -B experiments/j604_calibrator_records.py`。[检查脚本](../experiments/j604_calibrator_records.py)验证主程序签名、内屏机型分支、记录常量的实际加载和写入、直接调用者及提交检查。只打印汇总，遇到未知构建或代码布局时停止。实际动态分派、系统服务内部处理和面板响应不在检查范围内。
