# NEC SpectraView：量产的用户逐屏均匀度更新，不是 ICC 或角落染色

2026-12-20 18:20 北京时间。读 NEC 自己的 [Display Wall Calibrator 2.1.20 手册](https://medical.sharpnecdisplays.eu/p/download/v/3fd73eeb8f22483a1071b92666a5bbd0/cp/Products/SoftwareProducts/Products/CurrentProducts/Tools-Displays/DisplayWallCalibrator/Manuals/NEC_Display_Wall_Calibrator_Users_Guide_2.1.20.pdf?fn=NEC_Display_Wall_Calibrator_Users_Guide_2.1.20.pdf)，尤其第 8 章 115–117 页、第 9 章 118–120 页、第 10 章 121 页和相容机型表。是其他设备的正式量产功能文档，不是对 M4 或 NEC 实机的独立测量。

- 第 9 章把**二维测量作为用户可输入数据**：水平与垂直各选 3–10 个测量地点，最多 100 网格点。屏内 SpectraView Engine 根据所测数据计算更新的空间校正，结果存在显示器。支持机型能报告当前使用厂商还是用户校正、时间、色度计和点数；回到工厂基准另有正常功能。文档不公开表的二进制字节、网格拟合、颜色通道轴或安全写入协议，不能推测其内部像素校正用多少节点。
- 第 8 章的四角色偏调节可独立指定角和大小，并非第 9 章重新测量；第 10 章的颜色基准更新又是独立入口。均匀级别高会限制最大亮度，亮度设得过高可自动降均匀程度。厂商还明确提醒静态空间校正不能解决换视角才出现的差异，建议先查实际机械压力；不能套为 Nathan 的装配应力实证。
- 与 [Apple Fine-Tune](https://support.apple.com/en-ph/guide/mac-help/mchlee9c1884/mac) 对照，苹果的 x/y 是白点色度，NEC 此处 x/y 才是测量点的物理横纵位置。[Apple Full Calibration](https://support.apple.com/en-gb/guide/mac-help/mchl628f5edf/27/mac/27) 也允许外部测量仪和重新校准，但公开工作流没有承诺用户空间采样或上述工厂/用户空间状态字段。不能由未公开推出 DCP 不支持，只能证明 NEC 有公开文档明确闭合了“用户测量→机内重算→激活/辨识状态”而 M4 尚无同等级证据。
- 屏摄工具的设计差别：能从高分辨率相机获取局部窄斑时，保留足够的刘海附近采样密度；不要仅因商用品有 10×10 输入便强制均匀缩成 10×10。直观算例：若把 10 列均布到 M4 全宽两端，间隔约 336 像素；σ=60 像素的合成窄斑若恰好在两个采样列中点，最近列只见峰值约 2.0%。这里是理想点采样对照，不是 NEC 测量排布、插值效果或 M4 实测。

不操作硬件，不为 NEC 建本机实验。优先保留这个对照框架用于找可公开观察的 M4 用户空间校准激活状态；不要再按“有厂商出厂补偿＝用户可以改”归类。下一轮可追有明确开放 SDK 的商用品是否只允许测量提交或也给直接配置接口。