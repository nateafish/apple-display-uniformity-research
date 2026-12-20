# 用户校准工具的第 22 号块和 ADCL 加载分支

2026-12-20，Mac16,1 / J604，M4，macOS 27.4（26D5036g）。要保留 20646、整屏参数和局部调光，用户校准工具中最值得查的是两处能接收外部数据的调用。一个恰好接收 2800 个字，和 PZA 容量相同。另一个加载 ADCL 后能直接返回，没有接着写 EAN。两处都没有给出单独停用 PZA 的办法。

## 2800 个字送到了 LED 处理器

本机构建的 IOMobileFramebuffer 中，IOMobileFramebufferCalibrationToolboxCommand 在 0x1b6ccc578 至 0x1b6ccc5fc 处理 11200 字节输入。它通过 +0xf58 调用 SetBlock，块号 22，描述大小 40 字节。主机描述表中指针和长度位于 +16 和 +24。对照用的 BCAL 块号 47，描述大小 288 字节，指针和长度位于 +272 和 +268。

DCP 在 0x2ead04 至 0x2ead94 给 22 登记 0x2eb488。描述 +8 为 1 时，0x2eb4e0 一带查询 PCC 模式。模式 3 经 0x300a6c 取得管线 +0x3da0 的 LED 对象，调用 +0x108 的 0x2e38dc。BLM 对象在 +0x3d98。另一分支 0x2eb62c 复制到 PCC2D 自身 +0xf8，本文没有追完该副本的所有下游。

[本机属性](pza-modes.json)显示 PCC2DEnable 为真、BypassPCC2DLed 为假。内部 PCC 模式本次没有读回。属性 173 的回调在 0x2e36ac，检查 LED +0x47，诊断信息明确提到显示开启时无法进入旁路。允许更新的分支才设置 +0x48。启动配置在 0x2e62b0 附近将它放进 LED 共享区 +0xb574 的第 12 位。

在模拟内存里执行模式 3 的接收方法和 0x2e65f0 写出函数，给两组完全相同的 2800 个连续整数。配置字其余输入固定。地址均为流偏移，未向设备发出请求。

| LED 旁路 | 模拟配置字 | 待处理掩码 | 数据写入 | LED M3 跳转 |
|---|---|---|---|---|
| 关 | 0x4003 | 0 | 无 | 0x102034 |
| 开 | 0x5003 | 4 | 0x50790c 至 0x50a4c8，共 2800 字，另在 0x50f584 通知 | 0x102024 |

内嵌 LED M3 在 0x10113c 附近取第 12 位，0x101214 构造共享数据地址。旁路关闭时 0x102038 调用 0x101896，开启时跳过这次正常处理。M3 地址沿用[分包实验](pza-inputs.md)的模拟器排列。两组都没有写入从 0x6b8800 和 0x6c0b40 开始的 [PZA 表](pza-generations.md)。这一选项会影响 LED 工作流程，无法据此保留原局部调光并单独停用 PZA。

## ADCL 的短分支仍要交给原来的接收器

框架里有三个调用 UserCalibration_SetCalibrationData 的位置。下表中的供电请求来自对 +0xe20 的 RequestPowerChange 调用，只描述代码意图。未在实机运行，也没有将“不接着写 EAN”当成可恢复的保证。

| 位置 | 输入 | 成功路径的供电请求 | 本处分支后续 |
|---|---|---|---|
| 0x1b6ccc430 | 调用者提供 | 0、1 | 尾调用返回 |
| 0x1b6ccc674 | ReadEAN 结果 | 跳过 | 读取第 100 号块 |
| 0x1b6ccc7cc | 调用者提供 | 0、1 | 调用 WriteEAN |

0x1b6cccc30 至 0x1b6cccc80 登记回调并要求解析全部记录。若输入含有合规 BCAL，框架的 process_bcal 在 0x1b6c9cd68 选择 47，回调在 0x1b6ccbe6c 使用 SetBlock。这个入口仍把表头和分区数据作为整块接收，提前清零样本会影响[全局计算](pza-generations.md)。

本机 WindowServer 的签名声明 windowserver 配置。与[暂存恢复内核的五份发布配置](pza-inputs.md)对照，只有 windowserver 列出 22，只有 iomfb_fdr_loader 列出 47，均未列出 24。这说明在该映像的普通分块设置路径，WindowServer 不能靠改选工具命令取得第 47 号块的设置权限。没有在活动内屏上试写，也没有推定本机执行过上述工具命令。

同一工具还引用 NormalModeEnable。DCP 属性 124 在 0x267614 至 0x267638 注册，回调 0x268400 的可用分支经主方法表 +0x750 到 0x30ffec。0x310048 至 0x310068 把布尔值换成运行模式 2 或 4，通过检查后在 0x310210 交给 0x30b714 的 set_run_mode_safe。它改变整条管线的运行模式，没有提供 PZA 的单独选择。

## 复现

沿用[第 47 号块实验](pza-inputs.md)的本机版本和依赖，另需系统 dyld_info。脚本只检查框架、签名、暂存映像和 DCP 的代码，模拟选定方法与 LED M3 片段，不会调用校准服务。后续应找只写 PZA 控制字段或切换打包源的既有调用。

```sh
python3 -B experiments/pza_led_route.py
```

[脚本](../../../experiments/pza_led_route.py) · [结果](pza-led-route.json)
