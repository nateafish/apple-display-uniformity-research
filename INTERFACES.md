# 接口索引：哪些能写、写的是什么

截至 2026-12-18 08:30（北京时间）。以具体运行结果、驱动正常调用、接口定义三个层级区分证据。**没有已验证可写 M4 内屏空间 RGB 增益或位置相关灰阶 LUT 的接口。** 下文的“写入”是指某入口声明或已有正常用途，不指已在这台机器试写。

| 组件 / 接口 | 读写状态、参数及已证功能 | 权限与适用范围 | 后续如何验证 |
|---|---|---|---|
| CoreGraphics transfer table + ColorSync ICC | 本机读取：1024 个 RGB 曲线样点；ICC 的 vcgt 为公式。公开全局曲线 setter 无坐标 | M4 本机只读实测；不是扫描输出或光学响应 | 不再作为空间接口追；[实测记录](https://github.com/nateafish/apple-display-uniformity-research/blob/25571164ae297d2aba560931e8b6258d2f62548a/RESEARCH_STATE.md) |
| DisplayServices / Asahi backlight | 擅长设置整屏亮度，参数是全局标量，而非分区系数 | 不把 Linux 支持直接外推到本机 macOS | [实际驱动](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/dcp_backlight.c#L202)；不作为空间接口追 |
| DCP `set_matrix` / gamma | 驱动正常用全局 3×3 CTM；版本化协议还列 gamma 表、独立帧交换矩阵。未见空间位置参数 | 已见 Linux 正常调用，M4 实机未发 RPC；通用块职责不明，不试发 | [调用点和协议区别](https://github.com/nateafish/apple-display-uniformity-research/blob/c420c945fb032f15cd66fd5d43212cbf7c389f9d/RESEARCH_STATE.md) |
| M4 `uniformity2D` / `PCC2DEnable` | 本机内屏属性已见；布尔或标量，未见 XY/RGB 载荷。其他项目写布尔标志，不代表加载地图 | 未在本机修改；不确定 DCP 或 TCON 哪一层应用系数 | 顺正常调用找载荷消费者；勿把固件→主机属性回调当作入口 |
| `AppleParadeDP855TCON` / SPI | 本机实际绑定。内屏模块声明 EEPROM 和寄存器组件；公开恢复工具能在独立恢复流程中供给厂商 TCON 固件，不是校准上传 | 只读枚举；未开设备客户端或读写 EEPROM。生产写入需独立安全依据与授权 | [三类匹配](https://github.com/nateafish/apple-display-uniformity-research/blob/1d879d2005e2ce4378ef6ee8b7452dd9e7dc8f6d/RESEARCH_STATE.md)；找正常加载/消费链 |
| `AppleSamsungIxoraTCON` / `tcon-epic` | 苹果系统安装清单有两类匹配；M4 当前都没有对应活动实例，OLED 的 Ixora 文件未验证实际消费者 | 仅清单、跨机器的 OTA 与源码对照 | 需要对应 OLED 机型正常运行时证据；[配置资产异同](https://github.com/nateafish/apple-display-uniformity-research/blob/596f0fe458dad49bcbb0e2236729ece874ffc139/RESEARCH_STATE.md) |
| `HIDDisplaySetPreset` | 本机系统框架导出写预设和检查可写能力的符号，未找到对应内屏服务；外接正对照只有亮度 | 私有符号，M4 未开客户端或调用；权限和载荷均未知 | [本机筛选](https://github.com/nateafish/apple-display-uniformity-research/blob/597071c0a2f0946cf6859c9132ee705de347085c/RESEARCH_STATE.md)；除非找到匹配内屏的常规调用，否则暂停此路 |
| CALayer / WindowServer | 公共同窗滤镜可做 RGB 乘法对照；私有 backdrop 两窗程序已编译、仅验证分区矩阵设置，尚未测试渲染 | 不是原生校准；仅本人在场才显示实验窗，不接触系统设置或持久项 | [Codex 本机试验](experiments/CODEX_OWN_WINDOW_HANDOFF.md)；通过后再分别检验跨进程、HDR、局部调光、截图和开销 |

原始技术证据和按时记录保存在 [RESEARCH_STATE](RESEARCH_STATE.md)。相机实测的旧遮罩结果不是 RGB 空间校准；后续可用[四状态测试页](experiments/optical-rgb-factorial-sdr.html)先检验左右是否受彼此图像内容影响。

### 分区系数的两种去向（外部原始设计对照，非 Apple 实装证据）
- [Microsoft US10726801B2](https://patents.google.com/patent/US10726801B2/en#description)（图 6–8）明确把按区修正的背光表和调节 LCD 透光的补偿表分开。其例子先按区压低背光，再看哪些残余需调像素；假定光区之间串光较小，不能照抄此假定到 M4。
- [US20120274669A1](https://patents.google.com/patent/US20120274669A1/en#description)（Source Calibration Tables 850）提供反例：表有真实 LED 索引，但系数是光场模型的一部分，最终只影响 LCD 像素补偿，不保证改变 LED 驱动。即使将来从 J604 找到空间索引，仍须追到系数究竟送往 LED 控制、像素修正，还是仅供估计光场。不能以索引形状单独判定。
- 对 Liquid Retina XDR 的当前优先判断：现有 DCP 查表、同板型更新档和 DP855 节点都未闭合这一去向证据链。保留两种可能，不尝试写入。

### Pro Display Calibrator 官方「完整校准」是可写的用户功能，不是已知分区入口
- [Apple 支持：校准范围与恢复出厂](https://support.apple.com/en-au/guide/mac-help/mchlff4659b7/mac)明确把完整校准的可写范围描述为白点、三原色、亮度、Gamma，并提供 Reset All。这个功能不是只有读数；但文档没有位置选取、逐区采样或导入增益图。另份[官方验证文档](https://support.apple.com/en-us/105101)明确将参考测试仪器对准屏幕中央；这只证明**验证**是中央测量，不证明完整校准里没有未公开的空间处理。
- [完整校准操作文档](https://support.apple.com/en-gb/guide/mac-help/mchl628f5edf/26/mac/26)记有暖机、仪器要求和中途黑屏，并提示 MacBook Pro 的各参考模式可再单独做微调。它不能用现有相机二维图直接代替输入，也不应启动来探测接口。以前读到的 Banyan 色彩矩阵与温度/帧时长 PRC 仍与这些可写色彩目标一致；要重新提高空间优先级须看到定位测量、独立的空间参数类型或实际下游调用。本轮未打开或修改校准。
