# Aura 的显示调用记录能否证明块 47 被覆盖

2026 年 12 月 27 日。上游 Aura f4270ab6，Linux 对照为 Aurora 7.4.0-aurora22 所用 de3d42b7。实测范围为离线解码，不含新的客体启动。

## 现有记录覆盖哪些显示操作

[Aura 的显示记录器](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/s2r_dcp_pkt.c#L17-L29)处理 IOMFB 端点 0x37，[接收侧也按这个端点筛选](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/s2r_dcp_pkt.c#L249-L262)。[J604 的 Linux V3](2026-12-27-j604-bcal-received.md)成功发送的 24,472 字节属性走 Expert 端点 0x22。这两个端点不同。即便记录了所有 IOMFB 调用，也不能凭其中缺少块 47 排除另一路重读 ADCL。

[上游 #228](https://github.com/aurora-silicon/aura/pull/228)报告的是 K114c（M5 Max）客体，作者也保留了亮度字段含义未验证的限制。[J604 的 #269](https://github.com/aurora-silicon/aura/pull/269#issuecomment-7052267237)给出了 26B123 的运行时间。复核该 PR 的 44 条讨论，没有从中找到逐区表、内屏桌面或局部调光的验收记录。[Linux 的 J604 内屏适配](https://github.com/aurora-silicon/linux/pull/1178)和 macOS 客体验证应分别看待。

## 同一条记录可以有两种长度

[Linux 显示块请求结构](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L2609-L2617)给出 0x106c，即 4,204 字节。把这个数字用作合成输入长度，不假定 macOS 27.4 具有同一封装。

先运行上游 [test_dcp_pkt_decode.py](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/tests/python/test_dcp_pkt_decode.py)，结果为 ok。随后只在本机内存用 TEST 标签、12 字节头和 4,204 字节确定性测试样本，模拟[记录器按 8 字节取整](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/s2r_dcp_pkt.c#L230-L246)。将合成的字交给上游 [Packet.payload](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/tools/auractl/dcp_pkt_decode.py#L49-L74)。四组都核对了输出和原样本对应前缀逐字节相同。

| 输入情形 | 包头声明的输入字节数 | 解码器返回的连续字节数 | 缺少字节数 |
| --- | ---: | ---: | ---: |
| 普通记录，源码初始值 128 | 4,204 | 132 | 4,072 |
| 特选记录，源码初始值 4,096 | 4,204 | 4,100 | 104 |
| 完整合成对照 | 4,204 | 4,204 | 0 |
| 完整对照中去掉编号 6 的 8 字节字，编号从 0 开始 | 4,204 | 36 | 4,168 |

前两行多出的 4 字节来自头长和取整。以源码[初始值](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/s2r_dcp_pkt.c#L56-L66)计算，不能用来推定某份历史记录的实际设置。最后一组说明中间有缺口时，即使后文存在，解码器也只返回第一段连续数据。

## J604 上什么结果可以回答问题

[本机的校准记录和块号](2026-12-27-j604-full-calibration.md)可用来辨别操作。若只见 99、100、5、3，能解释原色、微调和 PRC 更新。若另见 47，应单列发送方、回包与相对开屏时刻。即使完整记录了调用参数，288 字节描述符依然不能替代外部 24,192 字节的实际分区样本。单凭一次成功不能判断送的是原表还是清零表。

如果目标是检验局部调光，校准前、原样重送后、清零后都要做相同灰场与黑底亮块换边的固定曝光对照。普通熄屏和整机睡眠后分别复测。当前没有上述 macOS 实屏结果。

## Expert 的活动和消息内容分别能看到多少

同一版上游有几种范围不同的记录。**通用记录有机会辨认内屏 Expert 端点活动。现成的 IOMFB 解码结果不包含 0x22，Python 通用工具也没能读懂 Linux V3 这类 AFKv2 命令头。** 本轮没有启动 macOS 客体。

| 记录 | 能回答的问题 | 限制 |
| --- | --- | --- |
| [SPTM 通用记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/sptm_virt_s2r.c#L1009-L1026) | 若保留了内屏 DCP 完整的邮箱消息对，可按端点区分活动 | [通用记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/sptm_virt_s2r.c#L219-L228)先于专用筛选。消息通知没有给出分区样本、块号或接收结果。没有本机客体记录可核实覆盖范围 |
| [IOMFB 专用记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/s2r_dcp_pkt.c#L249-L262) | 解释 0x37 上的显示调用 | 其他端点提前返回 |
| [Python 通用 DCP 工具](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/proxyclient/hv/trace_dcp.py#L1394-L1412) | 表中明确将 0x22 命名为 DCPExpertService | [该类只定义名称](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/proxyclient/hv/trace_dcp.py#L949-L951)，沿用 EPIC 解析。它和 SPTM 客体的记录器分属不同代码 |
| [启动交接的 AFK 活动掩码](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/display.c#L1105-L1131) | 显示前一阶段或本阶段留下的会话 | 不记录后续客体的消息。上游 test_live_endpoints_are_reported_and_passed_on 主机模拟测试通过 |

### 本机的服务名称

26D5036l 中，内屏 DCP 下的 DCPEndpoint1 有 system，DCPEndpoint3 有 dcpexpert-service，DCPEndpoint4 有 disp0-service，DCPEndpoint24 下有 AppleDCPLinkServiceSoC。四个序号与从 0x20 开始按 1 计数的 0x20、0x22、0x23、0x37 一致。这里是服务顺序与上游编号的交叉对照，线上 0x22 另有 Linux 实测。内屏 Expert 的 interface-id 为 3，属于接口编号，不能把它当成邮箱端点号。两个外接通道也有同名服务。

实机采样时，内屏角色为 DCP，接口类为 AFKEPInterfaceKextV2。isOpen、session-count、enqueued-commands、handled-responses 均为 0。未观察完整的校准过程，计数的重置条件也未核实。

### 为什么有端点名称仍会解码失败

[通用工具](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/proxyclient/hv/trace_dcp.py#L309-L316)对[队列取出的数据](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/proxyclient/aura/fw/afk/rbep.py#L127-L141)先读 EPICHeader，再读 EPICSubHeader。[EPICHeader](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/proxyclient/aura/fw/afk/epic.py#L36-L56)要求从零开始的偏移 8 处为版本 2。[Aurora Linux 编码器](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/afkv2-codec.h#L126-L151)在同一位置放 token，[这里对照的主机命令](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/afk.c#L4140-L4153)将其设为零。Aura 的 [C 端另有 AFKv2 定义](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/src/afk.c#L78-L109)，Python 这条调用链没有使用它。

[离线测试](../experiments/j604_aura_header_check.py)使用上游指定的 construct 2.10.70，校验 epic.py 的文件摘要后只取五个格式声明。经典 EPIC 的 48 字节对照解析通过。三组 AFKv2 合成头加占位字节总长分别为 24、32、56，均在 EPIC.version 报错。56 包含 8 字节 AFKv2 传输头和 V3 对照中的 48 字节，其余两组只用来排除总长度对该错误的影响。没有输入实际命令、面板数据或客体记录。可运行 `python3 -B experiments/j604_aura_header_check.py <Aura 源码目录>`，在本机附加 --local-registry 可核对服务。

判定[校准结束后是否恢复原厂表](2026-12-27-j604-full-calibration.md)时，加载器的块 47 结果比 Expert 活动更直接。即使 0x22 完全安静，主机仍可能按显示块提交。若看到 0x22 活动，也要另找内屏 ADCL 重读、BCAL 子项结果和样本来源。
