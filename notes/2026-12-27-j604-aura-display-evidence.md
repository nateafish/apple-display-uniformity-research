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
