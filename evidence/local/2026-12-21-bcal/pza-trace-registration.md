# 属性 99 的注册器与常规诊断的记录来源

2026-12-22，Apple M4，Mac16,1／J604AP，macOS 27.4（26D5036g）。只读核对安装版 DCP、同版主机诊断记录代码，并读取当前内屏的三个诊断属性和一次普通状态输出。目标是找出 `registerTraceEnable` 的实际处理器，以及诊断能否看到 LEC 首次读取 `0x6b8800`。

## 195 处直接注册调用都没有登记属性 99

`registerTraceEnable` 的编号为 99，类型表返回 0，属于布尔属性。登记构造器 `0x1a31b0` 把编号写到对象 `+0x18`，把回调写到 `+0x48`。其他两种构造器 `0x21dbfc`、`0x1a329c` 也汇入同一个插入函数 `0x1dd2e8`，后者从 `+0x18` 取编号。类型 0 的设置逻辑可以更新布尔缓存，再调用已登记的回调。类型表和名称存在，只说明解析器能识别编号。

分别解出三个构造器的 105、55、35 处直接调用。三处编号由其他寄存器传入。`0x20a6d8` 的两条上游路径分别设置 66、70，`0x22203c` 传 0，`0x231e78` 在 280、281 中选择。其余调用的编号来自直接常量，均无 99。该结果覆盖直接调用和上述参数来源。它没有穷尽通过任意函数指针或其他方式构造并登记的对象。

实机内屏的 `RuntimeProperty::registerTraceEnable` 和 `registerTraceEnable` 均未发布。作为同构建对照，编号 100 的 `frameInfoTraceEnable` 在 `0x2837d4` 确实登记，当前值为假。其回调 `0x274984` 进入 `IOMFB::FrameInfoBuffer`，分配或上传帧记录。这个正对照给出了“属性解析、实际登记、回调”三步的对应。属性 99 仍缺实际登记的回调。普通整数 getter `0x1dda70` 只对类型 1 返回对象缓存，其他类型或未命中返回零，无法据此区分布尔属性已关还是未登记。[属性名称与原分派](pza-lec-register-definitions.md)

## 常规诊断字段没有硬件读地址和发起方

本机构架的 `GetDebugTraces`、`EnableDebugTracing` 和 `EnableVBLTraces` 默认内核连接实现此前已确认会返回 `kIOReturnUnsupported`。另查到名为 `Last Swap Written Registers` 的诊断字段。主机内核在 `0xaea4078–0xaea407c` 从交换请求 `+0x498` 复制一个 32 位量到交换记录 `+0x44`，`0xaeadd80–0xaeadd90` 把它作为一个 32 位数交给诊断字典。这个字段不包含单笔地址、读写方向或总线发起方。本机执行 `IOMFBDiagnose -s` 返回成功，当次输出未出现该字段或电流表地址。只保留计数，未保存或上传原始诊断输出。[本机框架及寄存器打印路径](pza-host-observation.md)

一次软件写出记录即使能与唤醒或首次提交对齐，也无法观察 LEC 何时读表。当前诊断仍不能区分写出、M3 启动和首个 LEC 作业锁存。

## 原厂的像素背光调制选项写到哪里

在备查的原厂配置里，`requestPixelBacklightModulation` 和 `forcePixelBacklightModulation` 分别以属性 7 和 8 登记。`UPBlock_PCC2DLTM_v1` 在 `0x2df550/0x2df564` 读取两项，经模式判断把结果保存到 `+0xaa`，并置该模块重配置标志。`0x2df884–0x2df8b8` 依据这一状态在一个缓存半字和 `0x1000` 中取值，向流偏移 `0x2a0020` 写一个字。已闭合的这条原厂选择控制 2DLTM 的标量输入，未接到 `0x6b4010` 或 `0x6b8800`。这项追踪没有覆盖该选项的全部间接影响。

仍未找到只旁路 S3～S6、能确认原表恢复的正常设置。20646、S1/S2、整屏统计和局部调光一起保留的实机方案，以及首帧前自动重关，仍取决于找到直接的硬件选表定义或采用记录。本轮未开启追踪、写设备或执行模拟。

## 复现

[脚本](../../../experiments/pza_trace_registration.py)校验同一固件和原有同构建主机映像。加 `--live` 会读 I/O Registry 的三个指定属性，并对 `IOMFBDiagnose -s` 原地筛选。本机存档仅含编号、指令和计数。[输出](pza-trace-registration.json)

```sh
python3 -B experiments/pza_trace_registration.py --live
```
