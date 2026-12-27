# J604 在 macOS 接管时沿用已启用的内屏

Mac16,1，macOS 27.4（26D5036l）。本次原生启动时，内屏在 macOS 请求启用之前就已经处于启用状态。固件在这里复查一次，状态仍为 1 就直接返回。**这让同一次启动中保留校准的设想值得验证。** 这次没有经过 m1n1，没有下发修改版 BCAL，也没有读到接管前后的 BLM 实例或实际样本。

## 原生启动和熄屏唤醒有什么不同

按本机本次开机前 60 秒内留存的统一日志，内屏有一条创建 AP 服务的记录，外接通道共两条。下表以内部 DCP 的创建记录为零点，只列内屏及单独标明的系统加载器事件。各行已按同一启动的计时器重算，表示日志时间差。详见[原厂加载器与内屏开启顺序](2026-12-27-j604-ucal-storage.md)。

| 相对时间（ms） | 事件 |
| ---: | --- |
| 0.000 | 内屏 UnifiedPipeline 的 start_ios_gated 创建 AP 服务 |
| 0.004 | 发出待处理的 HPD 通知 |
| 6.952 | 记录 Flushed RTPs |
| 7.197 | set_device_enabled_gated 报告当前 1、请求 1 |
| 19.276 | 加载 APT M3 指令内存 |
| 16582.244 | UPTSQManager 记录 disabling M3，未标明 BLM |
| 16632.217 | IOMFB_FDR_Loader 报告 ADCL 成功，这条记录没有内屏标签或块号 |
| 16795.322 | PRC 配置记录了极性数量 |
| 16839.415 | 再次加载 APT M3 指令内存 |

该时段未看到内屏关闭请求、BLM M3 加载、ADCL 重读或 BCAL 接收成败标记。两次外接通道的关闭请求已排除。[同机单独熄屏再唤醒](2026-12-27-j604-macos-live.md)则出现 1→0、0→1，并在唤醒时明确记录加载 **BLM** M3 和 `blm_en 1`。APT 与 BLM 要分开统计。即使有 BLM M3 的加载记录，也还要分别检查 DCP 内的 BLM 软件对象和它的校准数据。

## 两次启用共用一个函数

以下地址以本机 DCP 镜像去掉 4096 字节文件头为基准。检查程序限定镜像摘要。Linux V3 用的是另一构建 26B123。

* 启动硬件时，`start_hardware_iboot_gated` 在 `0x283654` 请求启用。函数内通往 `0x283918` 的路径都经过这里。后者经主管线方法表调用模块构建过程。第 22 号模块 BLM 冷初始化会覆盖校准有效位。详见[对象的生命周期](../evidence/local/2026-12-26-bcal/bcal-lifetimes.md)。
* 接管时，`start_ios_gated` 在 `0x2999b0` 先读取显示对象中已有的主管线指针。到达 `0x29a23c` 请求启用前，一定经过创建 AP 服务和 Flushed RTPs 两处日志调用。内屏日志的源行号 3270、3309、2556 与镜像匹配。在核对的代码段中，直接进入上述硬件启动函数的调用位于 `0x281a3c`，主管线构建方法的已知调用位于 `0x283918`，两者都在接管函数之外。
* 两条路径均调用 `0x2843a8`。它先打印显示对象 `+0x6139` 的值与请求值，再在 `0x284428` 重新读取。请求为 1 且重读仍相等时，`0x284430` 跳到 `0x284830` 的函数收尾，跳过状态写入与切换。日志只记录第一次读取。调用者随后仍有主管线调用和有条件的关闭请求，包括硬件启动失败分支。

这个显示开关与 BLM 的活动标志 `+0xc0`、校准有效位 `+0x1d0` 分属不同字段。即使开关保持 1，也可能在更早阶段重建过对象，或在后来重读原厂校准。主管线的资源 7 有整包已处理判断，另有[属性重读路径](../evidence/local/2026-12-26-bcal/bcal-adcl-result.md)。单看加载器的成功消息，分不出 DCP 是沿用原值、跳过整包还是重新接收了 BCAL。

## m1n1 在什么条件下复位 DCP

核对 AsahiLinux/m1n1 的 `1c6e5d8`。这是源码分支分析，未在本机执行这些路径。

* [显示初始化](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/display.c#L616-L700)遇到已经配置好的正常 Retina 内屏，在没有命中重配条件时直接返回。这个结果只适用于沿用现成画面的情形。
* 主动建立显示连接时，[dcp_init](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/dcp.c#L109-L224)检查固件映射。如果补建了映射，就会调用复位。该动作在建立连接前发生，不能用它断言之后的校准一定会丢失。
* [主流程](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/main.c#L172-L206)使用 DCP_SLEEP_IF_EXTERNAL。有活动显示连接时，[内屏收尾](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/dcp.c#L252-L270)请求静止并释放主机侧通信和映射资源。外屏睡眠分支另有显式复位。[RTKit 静止与睡眠](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/rtkit.c#L712-L725)是两个不同请求。这些主机侧操作不能说明固件怎样处理已有的 BLM。
* [虚拟机启动处](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/hv/__init__.py#L2332-L2337)的 [fb_shutdown](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/src/fb.c#L498-L512)清理引导控制台和图像缓冲。单独这次调用没有复位 DCP。[Asahi 报告](https://asahilinux.org/2026/11/progress-report-7-3/)确认 M4 可虚拟化 macOS。这里没有验证经 m1n1 原生启动现有 macOS 的能力。

## 其他启动项目支持到哪里

[macOSOniPad 的公开结果](https://www.ithome.com/1/047/996.htm)是 2020 年 11 英寸 A12Z iPad Pro 运行 macOS 27.3.1，支持亮度和高刷。[该屏为 LED 背光 IPS](https://support.apple.com/en-by/118452)。公开结果没有覆盖 J604 的分区背光和块 47。[OpenCore Legacy Patcher](https://dortania.github.io/OpenCore-Legacy-Patcher/MODELS.html)明确排除 Apple Silicon。

本机实测遭拒的是显示客户端权限。管理员身份与[程序签名获得的受限授权](https://developer.apple.com/documentation/technotes/tn3125-inside-code-signing-provisioning-profiles)分开检查。[Apple 的显示校准微调](https://support.apple.com/en-euro/guide/mac-help/mchlee9c1884/27/mac/27)调整白点和亮度，未提供逐分区 S3～S6 入口。

## 什么结果能证明保留成功

有价值的对照需要在同一轮启动内完成。分别核对接管之前、进入桌面且原厂加载器完成之后、第一次单独熄屏再唤醒之后的状态。若能取得已应用样本，应比对 S3～S6 和保留的 S1/S2，单看有效位无法识别版本。重启后从双系统菜单另选 macOS 无法检验同一次交接。

[Linux V3](2026-12-27-j604-bcal-received.md)还记录了 260 条 LUS 错误。先作不重送、原样重送、仅清零 S3～S6、恢复原样的同条件对照。固定亮度和相机曝光，拍均匀灰场比较左右，再让黑底亮块在两侧交换，观察亮块附近和远处黑位是否随位置变化。若原样重送也引发改善或错误，就要单独评估重送的影响。仅凭灰场改善或 `blm_en 1` 无法确认动态局部调光。

在本机仓库根目录复核，以下命令不会请求关屏或发送校准。第二条只汇总本次启动仍可见的事件，若缺少内屏创建记录就不计算相对时间。

```sh
python3 -IB scripts/j604-macos-lab.py --self-test
python3 -IB scripts/j604-macos-lab.py --boot-handoff
.venv/bin/python -B experiments/bcal_handoff_static.py
```

后续已按本机三次启动复核原厂加载器的块写入日志，并区分 BLM 停机确认与校准有效位，见[原生 macOS 在什么时候重载 BCAL](2026-12-27-j604-native-reload.md)。

对 T8132 的补充见 [Aura 与 M4 原生交接的区别](2026-12-27-j604-aura-guest.md)。Aura 在这颗芯片上通常保留现成显示状态，默认退出会跳过通用 DCP 静止分支。
