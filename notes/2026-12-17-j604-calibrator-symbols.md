# Mac16,1 / J604：校准器导入项与随系统提供的校准资源

## 已核实：在机只读检查 macOS 27.3（26C60）

- Mac16,1 的设备树 target-type 为 J604。系统更新包 `boot/Firmware/displaycalibration` 下有 `J604-dven.im4p`，13,983 字节。DER 外层为 IM4P，四字符类型 `dven`，其 OCTET STRING 长 13,960 字节，开头标签样式为 `LCDA`，随后可见 `HALB`。这是板级命名的更新资源，不是从面板读出的逐屏数据。未证明该文件已经装载、包含空间参数或与设备序列号绑定。没有复制上传原文件。
- `Pro Display Calibrator` 主程序的动态导入包括 `SLSDisplayCalibrationBegin`、`SLSDisplayCalibrationToolboxCommand`、`SLSDisplaySetUserAdjustmentForPreset` 与对应读取接口。主程序和同包 XPC 依赖 `ProDisplayLibrary`；依赖关系不等同于证明哪一条 XPC 方法为目标机器写了数据。
- Swift 导入里有 `Banyan.packCalibrationCCM`、`packPRC`、`packBacklightPWMGains`。`PRCEntry` 参数带温度、帧时长和 PRC；PRC 构造函数是 R/G/B 三列。单凭名称或三列曲线看不到 `(x,y)`；PWM gains 三数组也不能先验等同于背光分区表。
- 主程序包含阶段写入 PRC LUT 的字符串，也有带 J427 后缀的方法名。**一个可执行文件支持多个显示型号**。因此不能用字符串断言 Banyan 路径或某个 PRC 写入方法是当前 J604 机器使用的路径。未运行校准器、未调用私有接口、未改任何显示参数。

## 候选应区分的三个层次

1. **每个位置独立调 RGB**：需要可验证的位置索引 `(x,y)` 或等价空间网格，加 R/G/B 分量，才能补偿稳定红绿残差。全屏 PRC 或 3×3 矩阵不满足。
2. **空间 LUT**：在上一步基础上，还需色阶或码值轴。只有实测不同灰阶下同一位置的相对色偏变化超出测量噪声，才判定这层对 Nathan 当前屏幕必要；用原始 RAW 的多档等曝光/配准比较，避免把感测器噪声或局部调光变化算作通道非线性。
3. **物理亮度分区**：只具备白背光分区增益不能独立处理红绿偏差，不算等效方案。

## 下一步的判别条件

先查公开 Apple 固件清单和普通校准器中是否有 J604 的正常选择分支，并验证 `dven` 块目录边界，避免从 ASCII 标签猜功能。只有证实块字段存在空间索引后，才值得继续追加载者和调用关系。另将软件内的 RGB PRC 当作可能的全局曲线对照，而非已找到空间 LUT。
