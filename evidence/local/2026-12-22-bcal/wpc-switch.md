# J604 的 uniformity2D 开关可读回并恢复

2026-12-22，M4 Mac16,1 / J604，macOS 27.4（26D5036g）。

[早期研究记录](../../../RESEARCH_STATE.md#evidence)已收录 Stillcolor 对此开关的描述，其已报告的可见作用是轻微压暗屏幕边缘。开关往返补齐 J604 的属性证据，当前归档为外围处理。用户可操作的参数只有布尔值，仍无可读写的 WPC 系数入口。原定相机对照撤回，刘海下方亮差继续沿独立的背光分区路径研究。[Stillcolor 发布说明](https://github.com/aiaf/Stillcolor/releases/tag/v1.1)

## 实机停用和恢复

为确认能否撤去一层原厂空间校正，沿 [Stillcolor 的用法](https://github.com/aiaf/Stillcolor/blob/d50a59f92316ff142667ce8fb7e2966a078d705b/Stillcolor/Stillcolor.swift#L60-L103)给唯一匹配本机面板的 `IOMobileFramebufferAP` 递交 `uniformity2D` 布尔属性。约 200 ms 后取样，随后写回原值。停用和恢复均返回 0。恢复后用独立进程再读一次。

| 阶段 | uniformity2D | enableBLMSloper | enableLAC |
|---|---|---|---|
| 原值 | 1 | 1 | 1 |
| 暂停 | 0 | 1 | 1 |
| 恢复 | 1 | 1 | 1 |
| 独立进程复读 | 1 | 1 | 1 |

此前同版固件把该请求连到 WPC 64×64 运行网格的使能。该网格和 BCAL/PZA 的 56×36 背光分区表分属两个显示环节。这次测到的是属性切换和恢复，未测光学输出、局部调光响应或跨唤醒状态。本轮没有改动原厂资产、EEPROM、预置、SIP 或 NotchBalance。[网格和控制路径](../2026-12-20-bcal/pza-uniformity.md)

## 其他已找到的空间处理项

| 处理项 | 本轮和已有证据 |
|---|---|
| 二维温度补偿 `enable2DTemperatureCorrection` | 本轮读回为开。同版固件有独立的 18×18 网格和刷新路径，实际可否通过普通应用切换及恢复、现用网格的内容均未验证。[温度补偿路径](../2026-12-21-bcal/pza-temperature-route.md) |
| LAC 分区补偿 | 开关为开。恢复后通过同一块内屏的状态和表读取接口，取得 2016 项，非零项为 0。这份当前可读表没有左右偏移。[表来源与读取对照](../2026-12-20-bcal/lac-pza.md) |
| Sloper | 开关为开。已跟到附加行组选择和初始化等待，未确认有独立可恢复的普通应用入口。[控制逻辑](../2026-12-21-bcal/pza-reload.md) |
| BCAL/PZA | 重新核对了逐屏缓存的匹配和几何。75 个块中 BCAL、PSFM、PSFA 各一块，另有 72 个 PRC。BCAL 有 36×56 个分区，每区 6 项。PSFA 三个零值掩膜和 BCAL 的六个重复向量位置均对应刘海。缓存与该屏匹配，实时取表和选择条件仍未取得。当前也没有实机验证过的独立旁路或全校准关闭入口。[缓存匹配](../2026-12-20-bcal/README.md) · [取表及诊断的证据边界](../2026-12-21-bcal/pza-trace-registration.md) |

## 现有照片能说明多少

历史无软件遮罩的 50 mm 白场，刘海下方 80 对区域平均左亮 9.00%。假定 S6 作为有符号电流偏移参与简单加法，模型左侧高 8.95%，和实拍逐对平均绝对差为 1.54 个百分点。该算例没有取得本机实时电流或未校正的光学基线。两图的相似还包含大尺度趋势。例如 50 mm 白场近区中，S3 与实拍的相关系数从 0.892 降到去除行和距中线趋势后的 0.331。现有数据支持继续检验校正是否放大亮差，也容许面板本底、校正不足及其他处理环节的解释。[S6 算例](../2026-12-20-bcal/direction.md) · [S3 空间趋势对照](../2026-12-20-bcal/README.md)

## 复现属性结果

```sh
build_dir=$(mktemp -d)
clang -Wall -Wextra -Werror -framework CoreFoundation -framework IOKit \
  experiments/wpc-switch.c -o "$build_dir/wpc-switch"
"$build_dir/wpc-switch"
"$build_dir/wpc-switch" --round-trip
"$build_dir/wpc-switch"
```

默认只读。`--round-trip` 会在原值为开时短暂停用并恢复。面板标识只在内存中用于匹配，输出只含这三个状态和调用返回码。
