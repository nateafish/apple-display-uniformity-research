# J604 分区电流补偿的停用与恢复

本协议适用于 Mac16,1 / J604。保持同一内屏、刺激和显示设置，依次观察原表、仅停用 S3～S6、恢复原表三个阶段。逐区峰值电流与 PWM 分别记录。两项都要有独立读数。当前尚无已核实的正常入口能读回这些量并确认硬件采用状态，因此本协议尚未完成实机验收。

[离线判定脚本](../../../experiments/pza-roundtrip.py)只读取给定 JSON 与本地附件，不访问显示设备、系统诊断接口或固件。结果依赖附件的真实来源及人工核对。

## 刺激与区域

采用[既有窗口记录](../2026-12-20-bcal/pza-order.md)的窗口位置、灰底和亮块。坐标以屏幕左上角为原点，单位为显示点。屏幕为 1512 × 982 点，缩放为 2。灰底和亮块的 sRGB 分量分别为 0.12 和 0.86。

| 区域 | 窗口 [x, y, 宽, 高] | 左亮块 | 右亮块 | 行 / 镜像列 |
|---|---|---|---|---|
| 刘海下方 | [270, 40, 972, 406] | [486, 55, 216, 218] | [810, 55, 216, 218] | 2–9 / 2–9 |
| 下部外侧 | [54, 652, 1404, 300] | [108, 764, 216, 163] | [1188, 764, 216, 163] | 28–33 / 16–23 |

网格按 36 行、56 列计，索引从 0 开始。镜像列 0 对应实际左列 27、右列 28，镜像列每增 1，两侧各向外移动一列。几何近似按既有实验固定。窗口和亮块之间保持相同的遮挡、层级与灰底。现有窗口程序的 `--describe` 可离屏输出几何供核对。该输出无法证明实机画面、层级或设置已按计划显示。

每个阶段按预先封存的顺序完成至少 3 组重复。每组包括 `near_notch.left`、`near_notch.right`、`lower_outer.left`、`lower_outer.right` 各一次。交替或平衡左右顺序，三个阶段使用相同顺序。每次记录全部 224 个指定区的峰值电流和 PWM，并保留时间、刺激和重复编号。每次换图后等待响应稳定，再从已核实的逐区来源取数。记录亮度、刷新率、显示模式、HDR、原彩、夜览、自动亮度、电源、色彩配置，以及遮罩身份和层级。全程核对窗口实际边界、遮挡与刺激状态。屏幕其他内容和环境光也应保持稳定。

## 三阶段的硬件证据

1. 原表阶段记录硬件实际选用的 S3～S6 表身份，核对 S1/S2、`20646` 模式以及统计输入和固定参数。
2. 停用阶段按封存的 `off_mode` 执行。若采用 `zero`，硬件采用的 4032 个有效 32 位字应全为零。若采用 `bypass`，硬件选择状态应明确显示 S3～S6 旁路，活动表身份记为 `null`。旁路时原表可以留在存储中，已知时可另记 `stored_pza_sha256`。两个方案均核对 S1/S2、模式和统计来源保持原状。
3. 恢复阶段重新确认硬件采用原表，复核上述保留项。检查逐区读数和区域差是否回到预先设定的容差内。

规范摘要使用行优先顺序，每个区依次序列化两个有效 PZA 寄存器字，每字为 32 位小端。排除每区填充字。4032 个有效字共 16128 字节。原表摘要和零表摘要都按此规则计算。此处的寄存器字与 Mapper SPI 载荷字节数属于不同记录层。S1/S2 和统计项的规范字节范围、顺序、来源及摘要计算方式需在封存记录中写明。统计项包括固定输入来源和参数，逐帧统计结果可以随驱动变化。

`adoption` 只接受 `hardware_active_readback` 或 `hardware_latched_trace`。附件须能核对实际选表或旁路身份，覆盖该阶段的全部测量时段。软件发包、写入缓冲、待处理位清除、普通画面继续刷新和整屏电流统计均不能单独证明硬件采用。即使电流变化符合预测，也仍需独立核对选表。保留项另用 `preservation` 记录，可用上述硬件证据，或有验证出处的 `validated_active_data_trace`。后者须填写 `validation_reference`，说明所追踪的值确实对应活动链路。

`zone_evidence` 要求 `per_zone_current_pwm_readback` 或 `calibrated_electrical_measurement`，来源必须与采用证据不同。校准、电气量定义、采样时段、区号映射和单位须可从附件回查。整屏汇总、LTS 通道或相机亮度不能充当逐区峰值电流和 PWM。若无法取得任一项或无法证明来源，保留缺项并判为证据不足。

既有块 64 读取在当前 AH 模式下得到 `kIOReturnNotPermitted`。静态代码中的输出为每区一个 16 位值，现有证据没有给出峰值电流和 PWM 的双量解码。`powerlog` 的最大分区电流也不附区号。两者目前都无法生成 `zone_evidence`。[块 64 与系统诊断对照](../2026-12-20-bcal/blm-zone.md)

若以后使用电气量测，须先取得明确的区号、驱动通道和扫描时隙映射。对映射已验证的通道采集校准电流波形，在固定刺激下用稳态导通段估计峰值电流，并用同一时间基准计算完整 PWM 周期的导通比例。对复用通道记录扫描门控，避免把扫行时隙宽度记成该区的 PWM。采集方案目前缺 J604 同板映射与量测记录，未实现实机读取。

## 方向、动态响应与恢复

对每次重复和每个区域，分别计算左亮时左侧区均值与右亮时右侧区均值之差。该有符号差记为区域效应，指标由 `effect_metric` 预先选定。停用减原表得到效应变化。近区须预先写明方向 `off_delta_sign`（1 或 −1）和最小变化量。下外侧可同样设方向，也可用 0 只报告变化。若使用 0 并填写 `off_equivalence_tolerance`，则同时检验下外侧的变化是否在预设等效范围内。

动态局部调光在同一侧区域内比较本侧亮与对侧亮时的读数。左右两侧分别计算，各阶段都须达到 `dynamic_min`。使用 `dynamic_metric` 指定峰值电流或 PWM。若电流幅值固定而 PWM 变化，应在采集前选 PWM。阈值、指标、方向、重复数与设置均须在观察停用结果前封存。

恢复检查同时比较区域效应、左右亮侧均值及每个区在每种刺激下的峰值电流与 PWM。峰值容差以 mA 计，PWM 容差以百分点计，区域效应和动态阈值使用所选指标单位。逐区比较可以发现均值相互抵消的变化。脚本输出重复均值和标准误。判定时以 `se_guard` 乘标准误留出余量，两阶段差值的标准误按平方和开方计算。此规则依赖重复之间近似独立的假设，不提供精确置信区间。重复不足、漂移明显或测量相关时，应补充独立测量并重新制定适用的判据。

可另存同场相机照片及亮度分析，固定曝光、焦距和取景，记录左右镜像亮度比。相机结果同时受 LCD 透过率与光学扩散影响。历史白场只作背景对照，不能与本次电流差直接相减。光学记录不代替选表证据。

## 输入与运行

从仓库根目录生成空模板。输出到私有工作目录，勿把原始固件、逐屏表或测量附件加入公开仓库。

```sh
python3 -B experiments/pza-roundtrip.py --template > "$WORK/roundtrip.json"
python3 -B experiments/pza-roundtrip.py --zone-list
python3 -B experiments/pza-roundtrip.py --plan-hash "$WORK/roundtrip.json"
python3 -B experiments/pza-roundtrip.py --input "$WORK/roundtrip.json"
```

模板中的 `null` 表示待填写。计划中的 `seal_reference` 指向封存记录，`sealed_at` 为封存时间。填写 `off_mode`、构建、设置、四项摘要、顺序及各区域阈值后，将 `--plan-hash` 的输出写入每阶段的 `plan_sha256`。哈希采用 UTF-8、键排序、无多余空白的 JSON。封存记录须保留原始计划及摘要的可信时间。脚本无法仅凭时间字段核实计划何时封存。

每阶段填写 `start`、`end`、`geometry`、`settings`、`model`、`board`、`system_build`。所有时间用同一时钟的秒数。按顺序填写 `trials`，每条含 `at`、`repeat`、`stimulus` 和 `zones`。重复编号从字符串 `"0"` 开始。区键为 `"行,列"`，值为含 `peak_current_ma` 和 `pwm_pct` 的对象。用 `--zone-list` 查看完整键。不得用汇总值填充缺失的区。

四类证据对象 `adoption`、`preservation`、`zone_evidence`、`conditions_evidence` 均需填写 `kind`、`source`、唯一的 `record_id`、`observed_at`、`coverage_start`、`coverage_end`，以及 `attachment` 对象。附件对象含相对 `path`、小写 `sha256` 和可定位具体记录的 `locator`。默认从输入文件所在目录读取附件，可用 `--evidence-root` 指定目录。附件必须位于该目录内。附件内容应由独立采集源产生。脚本核对附件存在和摘要一致，读者仍须核对附件内容、采集方式和 JSON 数值的对应关系。

`adoption` 填写 `selection`（`table` 或 `bypass`）及 `active_pza_sha256`。旁路时后者为 `null`。`preservation` 填写 `s1s2_sha256`、`mode`、`statistics_input_sha256`、`statistics_parameters_sha256`。`conditions_evidence` 使用 `observed_compositor_state` 或 `independent_optical_geometry`，并记录 `unoccluded`、`window_order_verified`、`stimulus_verified`、`settings_verified`。仅在相应记录覆盖整个阶段且确已核实时填写 `true`。

`PASS_ON_SUPPLIED_EVIDENCE` 表示输入符合预设判据且附件摘要一致，硬件证据的真实性仍需人工核实。退出码 0 对应通过，1 对应已提供的观测未满足判据，2 对应缺项、来源类型不符或协议条件不满足。缺少真实采集源时，空模板应得到 `INCONCLUSIVE`。

## 唤醒首帧

唤醒验证单独进行，不计入三阶段通过条件。找到正常入口后，记录唤醒重装、硬件采用、出图放行和首个可见帧的时间关系。若能证明停用状态在首帧前生效，再检查首帧及后续局部调光。恢复原表时重复同一验证。当前没有这些时间对齐证据，脚本固定报告 `NOT_EVALUATED`。

## 离线自测

```sh
python3 -B experiments/pza-roundtrip.py --self-test
python3 -B experiments/pza-roundtrip.py --template | python3 -B experiments/pza-roundtrip.py --input -
```

自测只使用内存生成的合成数据，覆盖零表、旁路、恢复、动态响应、缺区、设置变化和仅软件发送等情况。合成数值不代表 J604 测量结果。第二条命令应以退出码 2 结束。
