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

## 系统框架怎样把记录交给显示器

继续核对本机 26D5036l 的 IOMobileFramebuffer。用户校准的数据处理函数登记显示块回调，要求解析全部记录，再进入 ADCL 解析器。这里的“全部”指输入里现有的子记录。分派器比较四字符标签后分别调用处理器。以下是处理器走到回调时的目标，不代表各条都在一次实机校准中执行。

| 输入或处理阶段 | 块号 | 传入参数字节数 |
| --- | ---: | ---: |
| UPCl | 99 | 40 |
| AFTG | 100 | 4 |
| PRC 配置 | 5 | 308 |
| PRC 查找表 | 3 | 1,548 |
| UBCl | 152 | 248 |
| BCAL | 47 | 288 |

字节数是回调参数长度，和文件里的记录长度不同。块 47 的 288 字节是描述符，分区样本另占 24,192 字节。

当前框架中指向 process_bcal 的具名直接分支只找到一处。它来自 process_block 中匹配 BCAL 标签的分支。原色矩阵、微调和 PRC 经各自处理器提交，未发现收尾时由它们生成 BCAL 的路径。框架另有从已保存资料读入再解析的流程。保存分支在解析成功后还会请求写入 EAN。完整校准可能改变已有用户校准，不能把它当作无副作用的试验。

本次检查最近三天留存的统一日志，没有找到归属 Pro Display Calibrator 或其同包 XPC 程序的事件，不能用这些历史日志判断一次真实校准是否触发了额外重载。即使以后看到 47 的回执，也要区分原厂载荷和偏移清零的载荷。

在同一版本运行 `python3 -B experiments/j604_calibration_blocks.py`。[框架检查](../experiments/j604_calibration_blocks.py)仅分析本机系统镜像的反汇编文本。已用改错目标块号的内存文本验证检查会失败，没有改程序。和[较早系统的分析](../evidence/local/2026-12-20-bcal/pza-led-route.md)分开记录。

## 结束校准后，原厂加载器会送哪份块 47

在 J604 的 26D5036l 上，**如果加载器读到了用户校准请求，且来源 2 成功取得这台内屏的原厂 ADCL，它会准备向块 47 提交原厂分区样本**。本机离线复验在回调前停下。若内屏接受这次重载，原有的 S3～S6 清零效果就会被原表覆盖。是否每次点“完成”都会触发、显示器能否接受，需要分别确认。

### 结束校准时有两处可能恢复预设

* Pro Display Calibrator 的 arm64e 方法 `-[Calibrator calibrationEnd]` 先经 0x100036e64 调用结束例程，0x10006e688 调到 SLSDisplayCalibrationEnd。应用随后检查 enablePresetSwitch 和保存的索引。开关允许且索引不为 −1 时，0x100036edc 还有一次 SLSDisplaySetActivePresetIndex 调用。
* SkyLight 处理结束请求时，CAWSManager 的 mig_display_calibration_end 在 0x182b0d848 调用 SLCADisplay::calibration_end。开始校准时，保存区 +0xe20 的 16 字节包含位于 +0xe28 的索引。结束时若前面的恢复步骤允许且保存状态仍在，0x182ad6f2c 取回索引，0x182ad6f34 调用 ProDisplayController::set_active_preset。前一步失败可以跳过这次设置。这里的系统框架地址取自本次 dyld_info 输出。

[DCP 的常规预设处理](../evidence/local/2026-12-26-bcal/bcal-preset-led.md)在 0x32fee8 检查校准状态。状态至少为 2 时，0x32ff18 发请求 3。这个判断早于 0x32ff58 对预设变化标志的检查。所以即使恢复同一个预设，只要请求确实到达这段代码，仍可能触发退出。请求 2 可以将状态设成 3，随后的请求 3 正常退出会将状态降回 1。两处主机调用不能累计成两次重载。

中间缺的是本次内屏预设调用是否下达到 DCP 的常规分支。即使到达，[请求 3 还有跳过刷新的分支](../evidence/local/2026-12-26-bcal/bcal-user-exit.md)。正常刷新通过 D103 请求主机发布 IOMFBLaunchFDRUserCal。D106 可能在上电时移除这个属性。

### 加载器何时决定重送原表

加载器在 0x1b78 读取用户校准属性。读到真时，0x1b90 把标志保存在进程内，随后才在 0x1be8 请求关屏。0x1bec 没有先检查电源请求的返回值。0x1db4 另外读取 ADCLLoadAll，来源 2 的全量判断可直接使用之前保存的用户校准标志。正常收尾在 0x34e4 请求上电，0x34f4 才清掉这个标志。属性在读取前消失和读取后消失的后果不同。仅在事后查不到属性，无法判断这一轮是否走了全量解析。

[离线复验](../experiments/j604_usercal_replay.py)用匹配本机面板的原厂 BCAL，分别执行已核对版本的 arm64e 加载器中保存标志、选择全量解析、解析 BCAL 和复制样本的指令。属性读取结果是模拟输入。来源固定为 J604 首项 2，分配器由模拟内存代替。没有执行系统调用、回调或其他来源的加载流程。

| 读到 UserCal | ADCLLoadAll | 停止位置 |
| --- | --- | --- |
| 假 | 假 | 0xd4d0，略过块 47 |
| 假 | 真 | 0xd480，块 47 回调前 |
| 真 | 假 | 0xd480，块 47 回调前 |
| 真 | 真 | 0xd480，块 47 回调前 |

三个选中分支的描述符都是 288 字节、2016 区。另一个缓冲区分配 32,768 字节，实际样本为 24,192 字节，和原厂输入逐字节一致。S3～S6 共 8,064 项，8,038 项非零。这个流程会带回原偏移，未发现它能生成 Linux V3 的清零样本。[接收端仍会检查背光状态](../evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)。

### 本机是否曾实际执行

2026 年 12 月 27 日查询最近 30 天留存的统一日志，匹配当前镜像的仍只有 3 个启动会话、3 个加载器进程。ADCL、PRC 配置与查找表各成功 3 次。加载器的用户校准电源消息、BCAL 结果调用位置和 BCAL 文本命中均为 0。内核 6 条 UserCal 消息全部为 calling get_aft_gain。未找到校准器及其 XPC 服务日志。查询跨度不代表完整留存。当前内屏 ADCLLoadAll 为假，两个加载请求属性均未出现。

在同一构建运行 `.venv/bin/python -B experiments/j604_usercal_replay.py --history`。省略 --history 可只做路径和原表对照。DCP 分支另由 bcal_preset_led_static.py 和 bcal_user_exit_static.py 核对。后续判断一次真实覆盖，要把同次用户校准结束、加载器 UserCal 电源消息、来源 2 的 BCAL 成功结果和内屏接收证据对应起来。仅有 ADCL 成功或恢复预设都不能定位块 47。
