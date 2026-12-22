# 接口索引：哪些能写、写的是什么

截至 2026-12-18 17:30（北京时间）。以具体运行结果、驱动正常调用、接口定义三个层级区分证据。**本机内屏报告支持非合成增益图，宿主编码器已有三个独立通道的证据；还没有经验证的普通应用上传路径，也没有经验证的位置相关灰阶 LUT。** 下文的“写入”是指某入口声明或已有正常用途，不指已在这台机器试写。

| 组件 / 接口 | 读写状态、参数及已证功能 | 权限与适用范围 | 后续如何验证 |
|---|---|---|---|
| CoreGraphics transfer table + ColorSync ICC | 本机读取：1024 个 RGB 曲线样点；ICC 的 vcgt 为公式。公开全局曲线 setter 无坐标 | M4 本机只读实测；不是扫描输出或光学响应 | 不再作为空间接口追；[实测记录](https://github.com/nateafish/apple-display-uniformity-research/blob/25571164ae297d2aba560931e8b6258d2f62548a/RESEARCH_STATE.md) |
| DisplayServices / Asahi backlight | 擅长设置整屏亮度，参数是全局标量，而非分区系数 | 不把 Linux 支持直接外推到本机 macOS | [实际驱动](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/dcp_backlight.c#L202)；不作为空间接口追 |
| DCP `set_matrix` / gamma | 驱动正常用全局 3×3 CTM；版本化协议还列 gamma 表、独立帧交换矩阵。未见空间位置参数 | 已见 Linux 正常调用，M4 实机未发 RPC；通用块职责不明，不试发 | [调用点和协议区别](https://github.com/nateafish/apple-display-uniformity-research/blob/c420c945fb032f15cd66fd5d43212cbf7c389f9d/RESEARCH_STATE.md) |
| M4 `uniformity2D` | J604 本机接受停用和恢复的布尔请求，独立读回确认。DCP 对应 WPC 运行网格使能 | 普通进程可设置此属性，尚无光学往返结果，也未验证提交 XY/RGB 网格 | [实机往返与相机对照](evidence/local/2026-12-22-bcal/wpc-switch.md) |
| M4 `PCC2DEnable` | 本机内屏报告为真。同版固件的已识别回调直接返回 | 尚无独立旁路或自定义分区系数的实机证据 | [BCAL 可逆配置的排查](evidence/local/2026-12-20-bcal/direction.md) |
| `AppleParadeDP855TCON` / SPI | 本机实际绑定。内屏模块声明 EEPROM 和寄存器组件；公开恢复工具能在独立恢复流程中供给厂商 TCON 固件，不是校准上传 | 只读枚举；未开设备客户端或读写 EEPROM。生产写入需独立安全依据与授权 | [三类匹配](https://github.com/nateafish/apple-display-uniformity-research/blob/1d879d2005e2ce4378ef6ee8b7452dd9e7dc8f6d/RESEARCH_STATE.md)；找正常加载/消费链 |
| `AppleSamsungIxoraTCON` / `tcon-epic` | 苹果系统安装清单有两类匹配；M4 当前都没有对应活动实例，OLED 的 Ixora 文件未验证实际消费者 | 仅清单、跨机器的 OTA 与源码对照 | 需要对应 OLED 机型正常运行时证据；[配置资产异同](https://github.com/nateafish/apple-display-uniformity-research/blob/596f0fe458dad49bcbb0e2236729ece874ffc139/RESEARCH_STATE.md) |
| `HIDDisplaySetPreset` | 本机系统框架导出写预设和检查可写能力的符号，未找到对应内屏服务；外接正对照只有亮度 | 私有符号，M4 未开客户端或调用；权限和载荷均未知 | [本机筛选](https://github.com/nateafish/apple-display-uniformity-research/blob/597071c0a2f0946cf6859c9132ee705de347085c/RESEARCH_STATE.md)；除非找到匹配内屏的常规调用，否则暂停此路 |
| `DUCl` 面板网格 | DCP 已识别既存面板坐标表，可触发重载；无普通应用提交系数证据 | 面板像素补偿候选，不能当背光分区系数；未读逐屏标识原值，未写入 | 只追工厂供数和普通读取路径，不绕过授权或签名 |
| `BCAL` 背光分区表 | 内部回调真接收独立分区偏移，且在背光微控制器开启时拒绝该路径。机型共享 `dven` 不含 BCAL | 两份固件静态确认；不能当实时可写 API。单独 ADCL 可重读，但不是自定义表上传 | [电源门槛](https://github.com/nateafish/apple-display-uniformity-research/blob/960a2b0515d723b4959f331f0f9b2d184a7d550e/RESEARCH_STATE.md)；追出厂来源，保持只读 |
| `ABGM` 与宿主非合成 gain map | DCP 有空间块及内部处理。QuartzCore 链接 IOMFB 行/游程编码，宿主量化三个独立系数；内屏的 WindowServer 能力位为“是” | 内屏查询时睡眠，未测试提交。能用的区域、正常应用资格、现有边缘处理是否优先均未知 | [本机能力只读查询](experiments/display-gainmap-capability.c)；找明确的正常内容生产者，不直接发显示命令 |
| `CAGainMapLayer` 普通层内容 | 普通透明背景或 RGBA 位图在离屏实测只是叠色；不能靠挂一张图实现校准 | 仅自有离屏纹理；不能排除非合成提交路径 | [对照程序](experiments/carenderer-gainmap-layer.m)；不要继续重复尝试普通内容 |
| CALayer 背景颜色矩阵 / 跨窗对照 | 自有图层中，三个二维 alpha 蒙版可分别改变底图 RGB；已测裁切、P3 换基与浮点高光 | 不是原生校准；跨独立窗口结果未知，仅用户在场选择后打开两窗，不录屏、不改系统设置 | [Codex 本机试验](experiments/CODEX_OWN_WINDOW_HANDOFF.md)；通过后再检验跨进程、HDR、局部调光、截图和开销 |

原始技术证据和按时记录保存在 [RESEARCH_STATE](RESEARCH_STATE.md)。相机实测的旧遮罩结果不是 RGB 空间校准；后续可用[四状态测试页](experiments/optical-rgb-factorial-sdr.html)先检验左右是否受彼此图像内容影响。

### 分区系数的两种去向（外部原始设计对照，非 Apple 实装证据）
- [Microsoft US10726801B2](https://patents.google.com/patent/US10726801B2/en#description)（图 6–8）明确把按区修正的背光表和调节 LCD 透光的补偿表分开。其例子先按区压低背光，再看哪些残余需调像素；假定光区之间串光较小，不能照抄此假定到 M4。
- [US20120274669A1](https://patents.google.com/patent/US20120274669A1/en#description)（Source Calibration Tables 850）提供反例：表有真实 LED 索引，但系数是光场模型的一部分，最终只影响 LCD 像素补偿，不保证改变 LED 驱动。即使将来从 J604 找到空间索引，仍须追到系数究竟送往 LED 控制、像素修正，还是仅供估计光场。不能以索引形状单独判定。
- 对 Liquid Retina XDR 的当前优先判断：BCAL 已定位到背光管理模块，DUCl 与 ABG 属于其他处理线。仍不能仅凭结果逆推出这块屏的出厂补偿来自哪一资产，或当前物理不均匀由哪个部件造成。

### Pro Display Calibrator 官方「完整校准」是可写的用户功能，不是已知分区入口
- [Apple 支持：校准范围与恢复出厂](https://support.apple.com/en-au/guide/mac-help/mchlff4659b7/mac)明确把完整校准的可写范围描述为白点、三原色、亮度、Gamma，并提供 Reset All。这个功能不是只有读数；但文档没有位置选取、逐区采样或导入增益图。另份[官方验证文档](https://support.apple.com/en-us/105101)明确将参考测试仪器对准屏幕中央；这只证明**验证**是中央测量，不证明完整校准里没有未公开的空间处理。
- [完整校准操作文档](https://support.apple.com/en-gb/guide/mac-help/mchl628f5edf/26/mac/26)记有暖机、仪器要求和中途黑屏，并提示 MacBook Pro 的各参考模式可再单独做微调。它不能用现有相机二维图直接代替输入，也不应启动来探测接口。以前读到的 Banyan 色彩矩阵与温度/帧时长 PRC 仍与这些可写色彩目标一致；要重新提高空间优先级须看到定位测量、独立的空间参数类型或实际下游调用。本轮未打开或修改校准。

### 动态增益图的版本对照

[Asahi m1n1 的 DCP 版本化协议源码](https://github.com/AsahiLinux/m1n1/blob/main/proxyclient/m1n1/fw/dcp/ipc.py#L830-L874)在部分 macOS 14 固件分支中识别了 `remove_gain_maps`，以 `IOMobileFramebufferUserClient` 为参数。可将它作为较早版本存在动态增益图清理机制的旁证；不能仅从参数推断所有权或允许第三方调用，也不能把该版本的消息移植到本机 26C60。源码没有在这组相邻定义里给出对应上传契约，所以不把「有清理」写成「找到提交」。与静态校准表改写分开看。

### 背光静态校准与动态补偿不是同一张表

苹果 [US20260253561A1](https://patents.google.com/patent/US20260253561A1/en) 图 8 的每 LED 亮度值可以根据出厂测量估算；图 18–20 另描述从温度、驱动电流与点亮占空比动态计算并平滑 LED 老化补偿。图 19 的二维点阵是温度采样/估计网格，不是光学均匀度系数。该申请没有给出 M4 上的资产名或主机可写接口，也不能把其算法对应到已识别的 BCAL。后续区分三种证据：工厂导入的静态分区偏移、控制器内部按运行状态计算的修正、液晶像素坐标的补偿。仅发现随时间更新的二维状态或温度点阵，不应计作找到 BCAL 的写入者。

### Apple 支持的用户校准与空间网格的边界

- [Full Calibration](https://support.apple.com/en-gb/guide/mac-help/mchl628f5edf/27/mac/27) 明列 2021 年及以后 14/16 英寸 MacBook Pro，因此 M4 并非没有官方用户重校准工作流。它要求支持的色度计/光谱辐射计，不提供导入二维系数的入口。指南未披露其结果落在哪个组件、是否签名或是否触及原厂 BCAL/DUCl。
- [Fine-Tune](https://support.apple.com/en-euro/guide/mac-help/mchlee9c1884/27/mac/27) 的用户输入是每预设一组实测与目标 CIE xyY，其中 x/y 是色度坐标，不是屏幕位置。[验收方法](https://support.apple.com/en-ca/105101) 也只要求把仪器对准显示器中央，不能据此声称完成了全屏均匀度测量。这个验收说明不是 Full Calibration 的内部执行规格。
- 最优先区分 Pro Display Calibrator 里的两条数据线：随测试画面切换的预置亮度图，和校准结束后的结果交付链。先追后者的数据类型与消费方；只有证据表明它包含二维坐标或分区系数，才值得继续查它与原厂网格的关系。未启动校准、未改变设置。

**26C60 本机只读补充：** 系统 Pro Display Calibrator 主程序的实际导入有 `Banyan.packBacklightPWMGains(curTaps:pwmTaps:pwmGains:timestamp:)`，参数是三组无符号整数，没有显式屏幕行列或 x/y；同一程序的 BLU 数据整理方法名为 `sanitizeAndSaveBLUCalDataToArray:`，并有“背光增益编码”和“提交用户校准”诊断文本。主程序与随附 XPC 都含 `ProDisplay_CommitUserCalibration` 和独立的 Studio Display 变体。后者目前是字符串证据，尚未证明与前述打包函数相连，也未证明 M4 的 Mini-LED 分支可达。不能据 `PWMGains` 猜成每分区增益；要看计算输出的数组长度由电流/PWM 档位还是由屏幕分区数决定，再确认提交的是哪一模型分支。未启动程序或服务。

**跟进：该 PWM 打包路径不是已知的 BCAL 分区表。** 26C60 的 arm64e 主程序在调用 `Banyan.packBacklightPWMGains` 前，以三个固定上限依次构造数组：12 个 16-bit 电流采样点、16 个 32-bit PWM 采样点、192 个 16-bit 增益项（12×16），再按这个顺序传入。这里没有取屏幕分区行列，也没有把每个分区偏移当成参数。结合参数名，这段证据支持电流×PWM 的驱动响应表，而非屏幕 x×y 表；尚未独立验证 192 项的下游索引顺序。这只排除已见的 Banyan 打包调用，不能排除其他型号或其他校准提交路径。独立保留 `BCAL` 的出厂载入线与 ABG 的可见画面增益路线。未调用任何校准接口。

### CAGainMapLayer：独立应用的跨平台边界

[Jinwoo Kim 的独立示例](https://github.com/pookjw/GainMap/blob/main/GainMap/GainMapView.m) 不是在 SpringBoard 内改系统图层：它在独立 UIKit 应用中用 `CAGainMapLayer` 当视图底层，通过 [ViewController](https://github.com/pookjw/GainMap/blob/main/GainMap/ViewController.swift) 对比普通黑底圆角与两种增益模式。项目配置未发现自定义 entitlements 文件，代码只提供几何、模式和黑色背景，没有上传三通道系数。作者[记录](https://pookjw.github.io/Develop/About_CAGainMapLayer/article.html)称 iPhone 14 Pro 系列与模拟器可见效果，并指出其他设备黑屏；这既非 macOS 证明，也非已证实的真实 RGB 写入。不要试运行该项目或用相同方式在 M4 上直接提交。它把待查问题缩小为：macOS 上是否有常规窗口的受支持模式，以及是否有非几何、可由调用方提供的三通道数据。原定普通双窗实验与此互不替代。

**Asahi 运行时背光对照：** [`bl_update` 提交](https://github.com/AsahiLinux/m1n1/commit/5a7b7e411d9696e692862a048ca38556a4e5cc11)确认已识别的帧交换能触发普通背光更新；[已标注结构](https://github.com/AsahiLinux/m1n1/blob/5a7b7e411d9696e692862a048ca38556a4e5cc11/proxyclient/m1n1/fw/dcp/ipc.py#L462-L475)对应该帧的一项标量亮度及电源状态，而不是分区数组。证据只排除把这组已命名字段当作 BCAL 上传，未解释其余未知字段，也不证明此 ABI 适用于 M4。未执行调用。

### PCC 的另一类空间补偿：重建背光后改液晶像素

苹果 [WO2022046569A1](https://patents.google.com/patent/WO2022046569A1/en) 图 7 把 BRC（背光重建）放进 PCC；图 9–10 把重建网格点与实际 LED 位置分离。算法以各发光元件的亮度估计和光扩散权重重建每个网格点收到的光，系数可由局部内存中的 SVD 参数形成；色度路径另加 X/Y 与 Z/Y 项，转到线性 RGB，随后按目标光色与重建光色计算 RGB 增益。它处理的是亮灯方式造成的光学分布，并能调整面板像素；不同于写入 BCAL 的每分区偏移，也不同于固定的 DUCl 面板图。

本机 26C60 的内屏 IORegistry `disp0` 已见 `DisablePCC2DBrc` 和 `BypassPCC2DLed` 布尔属性，外部显示节点没有同样的组合。这只是专利术语与实机命名吻合，不能断言该算法在当前屏幕完整启用、找到其参数所在处，或存在公开可写入口。具体后续判据：若目标灰块的 RGB 码值和画面的全局直方图都不变，移换邻近亮块后目标出现可重复色变，则固定校准图不足以描述该条件；不能仅凭这一试验确认是 BRC，光学扩散和别的局部调光环节也会造成变化。可用私库已有的 `optical-surround-sdr.html` 做这一区分。未运行显示写入。

**20:00，M4 固件只读复核：** 两份本机 Preboot 的 T8132 DCP 镜像均含 `UPBlock_PCC2DBrc_v1.cpp`、`set_brc_calib_data` 和 PSF 缓冲不足诊断。较新一份的代码交叉引用将 BRC 设置标签与同一个函数内的点亮拒绝诊断连到一起：函数入口先做显示状态检查，命中后直接返回，不进后续数据处理。允许进入的分支不是布尔开关：先核对多项头部值与内部配置，计算所需长度；其中一条分支对数据解压，且解压结果长度必须正好匹配。这证实 BRC 是有实际校准数据消费者的模块，不再只靠专利与属性名对照；尚未把字段解释为具体分区、灰阶或颜色维度，也没确定上游数据来自厂商资产还是逐屏资产。不要把显示状态门槛误叫签名检查，或把内部加载例程当主机运行时 API。全程 RAM 静态读取，未调用加载函数或修改固件。

**20:10，J604 的共享 dven 又排除一个误读：** 在暂存软件更新中的 `J604-dven.im4p`，成功重走全部 260 个 BLSP 块。每条 40 字节有效载荷都含两条各 10 个点的曲线：第 19–28 字节单调非降，第 29–38 字节单调非升（有效载荷 0 起计）；2,600 对逐点之和全部为 128。另一个字段遍历同一套 10 个固定节点，每节点正好重复 26 次；两类 3 字节值又各占 130 条。这个结构更像按配置组合选取的一对互补权重曲线，不支持把 260 当作屏幕分区数，也未证明它是刚找到的 BRC PSF 数据。暂无 BLSP 运行时消费者对这些曲线的语义解释。

较新固件中的 `set_brc_calib_data` 未找到直接 ARM64 `BL` 或 `B` 到函数入口的引用。只能据此说不能用直接调用找上游；下一步追内部虚方法/注册关系，不以直接调用缺失推定固件不用这条路径。没有执行调用、没有读取逐屏校准内容。

**20:20，找到一条 BRC 的内置供数支路：** 同一份较新 T8132 固件中，`UPBlock_PCC2DBrc_v1.cpp` 的 `psf_setup` 与 `pack_psf_data` 日志交叉引用落在一段确实保存 PSF 缓冲和容量的代码。该初始化例程会按模块尺寸计算容量需求、检查上限，随后从固件只读常量区复制固定 0x334000 字节（3,358,720 字节）到 PSF 缓冲。前一轮 `set_brc_calib_data` 的后半段也访问这个对象中的同一缓冲字段，并写入一系列 16-bit 项。于是至少确认了两个可区分的数据来源形态：嵌入镜像的预置 PSF 数据，以及解析外来校准输入后填充的数据。前者不来自 14 KB 的 dven，且不能因存在就认定实际启用；后者的启动提供方、输入真实性检查和本机是否采用仍未确认。只读验证了循环和目标缓冲对应，不复制或上传原始字节，不改变系统。

**20:40，两份本机 T8132 固件交叉确认：** 分别从 `psf_setup` 的实际复制循环定位较旧与较新的内置 PSF 源，代码与源的偏移不同；两份均复制 3,358,720 字节，且完整 SHA-256 均为 `0de86a44f3afeb26f09bb11f1421de2295095b2fce542505fb5bc88b1bd89d44`。比较的是固件自带常量段而非逐屏读取结果。它足以排除“这两份镜像的内置 PSF 内容随此次更新而改”，不能将相同结论推广到全部 M4 机型；也未证明当前内屏在选用该支路。下一步以支路选择和屏型号数据的来源为界，不反复验证这一常量。

**20:50，校正选择条件的表述：** 沿 `psf_setup` 里原以为像选择位的那个字节继续追，实际跳入含 `__cxa_guard_acquire` / `__cxa_guard_release` 的例程，只保护一个局部静态量的初始化，两条路最后都回到容量判断。它不是面板配置开关，也不选择“内置 vs. 外部”；函数被调用且容量检查通过才复制内置数据。入口在当前镜像未发现直接 `B/BL` 交叉引用，下一步查实际调用关系。这个修正不影响已确认的内置数据哈希，也不改变 `set_brc_calib_data` 独立的点亮拒绝检查。

**21:00，`psf_setup` 不是没有引用：** 按 [Apple 公布的 Mach-O 链式重定位格式](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h)只读解析 T8132 DCP 的 `__chain_starts`，确认一条重定位确实指向 `psf_setup` 函数开头。它在只读函数表里，前后多项均指向同一 BRC 实现代码，因此间接分派比继续搜直接 `B/BL` 更符合证据。未在已解析的链中找到 `set_brc_calib_data` 函数开头的对应目标；这是有界负结果，不足以断言没有上游。现已证明内置数据初始化例程进入固件函数表，还没证明这块内屏开机走到该项，也未观察到普通应用能送入校准数据。没有执行任何固件消息。

**21:10，官方维修链证据精化：** [14 英寸 2024 M4 的显示模组手册](https://support.apple.com/en-us/120767)明确建议换屏后完成 Repair Assistant，且换显示模组要求同时替换盖板角度传感器。[维修助手机型表](https://support.apple.com/en-us/123128)把 2024 显示模组列为适用；另述的“两天内转移显示配置”只明确应用于 PROLED XDR。这说明目标型号存在官方维修供数机会，但不能把一次维修会话出现的所有校准都归于面板或 BRC，因为同次也有另一类需处理的部件。[Apple 平台安全资料](https://support.apple.com/en-euro/guide/security/seca500d4f2b/web)确认外设处理器固件的验证设计，描述对象是固件，不足以把 BRC、BCAL 或 DUCl 的每份数据判成同一种签名对象。没有运行维修助手。

**21:30，沿正常原厂输入找到了另一条查值线：** [公开 Vision Pro 设备树转录](https://theapplewiki.com/wiki/Apple_Vision_Pro/Device_Tree#Normal)的 `product` 节点同时列 `twod-uc-compensation` 与 `display-eeprom-compensation`，显示的 12 字节条目不是可用的校准表，也不是 M4 实测。回到本机较新 M4 DCP 镜像，两条精确字符串都被代码引用；`display-eeprom-compensation` 一处先匹配属性，随后向对象按键取值，非空才读数据开头并按大端值分流。镜像还含有被代码引用的 `display-eeprom-compensation-2` 和独立的 DPCl 缓存切换日志。它们分别是可追的对象或状态，不足以把 EEPROM、DPCl、DUCl 和 BRC 合成同一条线。按键筛查未在本机所查的几个设备树节点见目标数据属性；不代表固件侧没有集成的对应对象。未读取 EEPROM，也未尝试写入。

**21:40，EEPROM 补偿对象不是一张单用途均匀度图。** 在较新 T8132 固件，将 `display-eeprom-compensation-2` 的 `AppleDCPDisplayService.cpp` 属性分派连到了具体消费例程；该例程还会自己按键取已有对象，将头部按大端解释后走格式分支。代码交叉引用证实它会访问亮度比、首帧响应、电池电流类字段，以及分开的 `llc-red/green/blue`、`oracle-tc-*`、`oracle-sf-*` 字段；相邻旧路径还有 `ptuc-red/green/blue` 字段。多个按色分开的字段是真证据，但没有证明各字段按屏幕位置索引，不能称它们为用户 RGB 增益图。分派把属性标签交给重读取已有对象，不应视为通知附带的数据上传。与 BRC、DUCl 的数据关系仍待核实；没有读取实际 EEPROM 或运行消息。

**21:50，逐屏二维图本身确认有面板身份匹配。** 较新 T8132 DCP 的 `UniformityCompensator.cpp` 中，`reload_2duc_calib` 先按 `twod-uc-compensation` 取已有数据并检验版本/长度。之后用**同一个内部属性提供对象**读取 `coverglass-serial-number`，并把校准数据里的身份字段和返回值比较；比较不匹配会转入 `panel id mismatch` 的拒绝路，不进入正常网格解析。核对到的是身份匹配，不是加密签名验证。它证明至少有这层逐屏关联，但仍不能断言上层签名范围、正在使用哪一版数据、或维修助手是否交付此对象。只看了固定代码和键名；没有读取真实序列号、逐屏图或更改内容。该加载器有两处固件内部直接调用，其中一处附近指向 `UPPipeDCP_H16GSC.cpp`；尚未认定属性对象的主机端发布者。

**22:00，面板匹配在另一份本机 DCP 镜像也存在。** 较旧 T8132 镜像的同一二维加载例程也读取 `twod-uc-compensation` 和 `coverglass-serial-number`，比较失败指向同一 `panel id mismatch` 诊断。另有一处固件例程从内部对象分别取得 `coverglass-serial-number-key` 和 `coverglass-serial-number`，再成对组装到另一临时对象；这把上游搜索缩小到身份数据的映射，但还未查明这些键的提供者，也不能因存在 `-key` 后缀就称之为密码学钥匙或签名。没有取实际值，也没有发固件消息。

**22:10，二维均匀度对象的供数方缩小为 DCP 的产品属性提供器。** 两处已知 `reload_2duc_calib` 内部调用均通过同一个管线虚方法取得属性对象。按固件函数表追到的候选实现转发至延迟创建并缓存的 `PROD` 四字符类别提供器；构造函数设置类别，随后加载器从该提供器取得图与面板身份。它不是直接把面板 EEPROM 地址交给二维解析器。提供器实现具有分支转发，实际使用的后端以及主机端谁填充/核验 `PROD` 尚未确认。函数表与数据流的结论不等于已执行的跟踪，也不是公开 API。另查本机现有系统日志四小时的少数精确校准标签，无命中；不能据此推断开机未加载。未读取属性值或发消息。

**22:20，DUCl 网格再往上接到显示服务的 provider。** 网格读取走 `PROD` 的对象后端，不是同一个实现里处理某些小属性的传输分支。该后端拿属性键去访问由 `AppleDCPDisplayService` 保存的 provider，再取返回对象的地址与长度，复制给加载器。反向找到同一个 provider 字段的初始化保存点，参数由服务初始化调用方传入，旁有 `IOMFB: Provider value` 日志。静态证据因此支持“正常初始化 provider → 产品属性后端 → 按键取 DUCl → 身份比对”，而不是“整张表由重新加载通知上传”。还未找到 provider 对目标键的上游发布或验签实现，不能从内部的指针认证指令推断校准数据签名。未发调用、未访问实际校准值。

### J604 Preboot 设备树模板对照（2026-12-18 23:00，北京）

在 Mac16,1 本机只读检查两份 `DeviceTree.j604ap.im4p`，文件大小 55,504 / 55,497 B。解析 IM4P 容器、解压 LZFSE 后，递归遍历设备树，分别完整消耗 395,072 / 395,064 B。在两份模板的所有节点中均未找到 `twod-uc-compensation`、`display-eeprom-compensation`、`display-eeprom-compensation-2`、`display-data-adcl` 或 `coverglass-serial-number-key`。这是压缩解开、结构解析后的阴性结果，不是对压缩文件跑 strings。未输出属性值、路径中的设备标识或原始资产。

因此可排除这两份静态模板直接内置网格；不能排除引导期间填充活动设备树，或由另一个组件向 DCP 商品属性提供者登记。该对照不能证明有签名限制，更不能定位验签者。下一步只读区分活动树与其他发布者，并保留独立于原厂网格的亮度区补偿研究；不修改签名、提交网格或试探写入。

#### 活动设备树和服务属性对照（23:10，北京）

同一台 M4 上，以当前普通进程权限读取 `ioreg -a -l` 的 IODeviceTree 与 IOService 两个平面；用 XML 属性表递归遍历，不使用文本匹配。前者确认实际访问到 `chosen`、`product`、`dcp0-expert`、`disp0`，后者确认后三者。两平面均未枚举到前述五个键。对照：正常读到 `product-name`；IOService 另读到 `PCC2DEnable`（1 个对象）、`uniformity2D`、`IOMFBBrightnessCompensationEnable`、`IOMFBSupports2DBL`（各 3 个对象）。只记录名称和命中数，未输出任何值。

可排除目标键在此轮通过普通 IORegistry 枚举公开发布；不能排除内核私有属性、DCP 本地产品属性或引导时处理后未保留在 Registry 的记录。因而将研究重心从继续扫 Registry 移至追溯正常初始化时的数据生产者，并保持独立的分区背光线。无签名绕过、无写入。

#### 上游命中：两份 J604 iBoot 固件都含均匀度与背光校准描述符（23:20，北京）

从两份本机 `iBoot.j604.RELEASE.im4p`（1,186,279 / 1,185,902 B）解析 IM4P、分别解压 LZFSE，均得到 3,108,104 B。静态模板与公开 Registry 未出现的 `twod-uc-compensation` 在两份解压固件各出现一次，均位于解压数据偏移 0x2ee0bc；前四字节是 `lCUD`（按小端解释的 FourCC `DUCl`）。它是间距均为 0x24 的记录之一，前后还有 `DPCl` 对应 primary-calibration-matrix、`GLCl` 对应 gamma-calibration-lut、`DBCl` 对应 display-backlight-compensation、`LBCl` 对应 backlight-calibration，以及 display-temp-compensation、vcom-uniformity-compensation 等。这里只证明类型与名称成对编入固件，不把这些记录先验等同于 DCP 的 BCAL 或同一份 EEPROM 数据。两份解压后的 iBootData（各 272 B）未命中上述网格键。

证据把上游调查推进到正常 iBoot 显示校准流程：下一步只读追踪描述符表的引用及解析、发布位置，确认是读取、复制还是发布，以及公开 Registry 与 DCP 接收路径之间的差别。没有抓取面板数据；尚未观察运行时载入、验证成功或签名判据。Asahi 的[正常启动互操作记录](https://github.com/AsahiLinux/docs/blob/main/docs/platform/open-os-interop.md)说明 ADT 可承载启动时机器信息，但不能替代这台机器的发布证据。

#### 确认不是孤立字符串：iBoot 初始化会复制校准描述符（23:30，北京）

在其中一份 J604 iBoot 静态反汇编中，定位到函数主动取描述符表的起始地址（表名列从 0x2ee028 开始；首条类型字段在其前 4 字节），按分组读取并经过分组条件后，把 0x550 字节的整组描述符复制到固件运行时表，递增条目组计数；有一次性初始化标志和直接调用的包装器。本轮证据从“二进制有名称”推进到“可达初始化代码使用这些描述符”。0x550 是描述符数组组拷贝长度，不能当作 DUCl 网格长度。未证明本机实际选中哪个分组，也未找到任何读取逐屏记录、验签或把数据交给 DCP 的直接证据。下一步追初始化产物的消费者，标明查到的是正常校准记录读取还是向下游发布。仍为只读分析。

#### iBoot 按项处理校准记录（23:40，北京）

已静态确认描述符运行时表不只被初始化：同一 J604 iBoot 镜像中，至少一条正常消费分支逐项枚举每组最多 16 项，记录步长 36 B。对一项，处理例程先将记录开头的四字节类型码交给查询辅助函数；有肯定返回后，取长度、准备缓冲区，再以相同类型码调用第二个辅助函数；最后将描述符名称及缓冲相关参数一起交给下游例程。类型查询和名称传递是同一条调用链，不是分别在固件中找到两串字。当前只确认描述符按项传到校准处理，仍未判定查询后端是 EEPROM、制造数据服务还是其他容器，也未判定下游目标是 ADT、私有属性存储还是中转层；未把布尔返回当验签证据。没有调用此例程或读取逐屏值。

#### iBoot 校准交接例程引用 DCP 服务（23:50，北京）

沿上一轮校准记录处理分支跟到下游子例程。确认它调用的参数构造器直接将 `dcpexpert-service` 和 `Display Exclave Regs` 交给下一调用；两段字串由反汇编的立即地址解析并回查解压固件原字节，不是靠邻近字符串推定。早一段取记录的逻辑则遍历已注册的对象并间接调用取数回调，因此不能从该调用点认定固定由 EEPROM 读取。这支持正常引导时的 DCP 服务交接假设，但还不能声称已识别接收对象格式、确认传入网格实际存在，或证明数据只能走 Exclave。没有写接口、验签结论或设备更改。

#### SysCfg 同名记录对照（12 月 19 日 00:10，北京）

公开的 [iPhone 12 d53gap 15.5 / 19F77 设备树转储](https://gist.github.com/pwn0rz/74376e3984688b651fcb5183ed2d40c8) 在 product 节点明确把 `display-backlight-compensation` 表为 `syscfg/DBCl`；同一节点的 `primary-calibration-matrix` 与 `display-temp-compensation` 分别指向 `syscfg/DPCl` 和 `syscfg/DTCl`。三组配对均与 J604 iBoot 描述符同名同类型。这里引用的是公开的实物转储（不是 Apple 官方规格），且 iPhone 12 不是 M4 Mini-LED。它证明在另一平台上 DBCl 是 SysCfg 记录引用，而不是 DCP BCAL 格式的同义词；不能据此判断 J604 当前记录一定从同一后端提供。同份转储没有找到 `syscfg/LBCl` 或 `syscfg/DUCl`，不能用它替这两项作证。Mac 本轮离线，未查实机存储。

#### 两份 M4 DCP 固件均有同名背光属性日志（12 月 19 日 01:00，北京）

Mac 恢复连接后，从两份 T8132 DCP 镜像解压检查。两者各有独立的 `display-backlight-compensation`、`backlight-calibration`、`OLED-backlight-calibration`（避免以子串把后两个合算），另各有 `dcpexpert-service`。前一背光键旁有具体的 `not found` 与 `length=%zu` 诊断文字；这把 J604 iBoot 的 DBCl 属性名对应到了 M4 DCP 的候选查表点。OLED 键单列，不把它混作 Mini-LED 的 LBCl。尚未验证这些日志对应哪个本机硬件分支，不能用字串确认消费端一定启用，更不能证明 DBCl/LBCl 就是分区偏移 BCAL。下一步追 DBCl 的读取函数、长度/维度解释，以及输出是否送到分区控制。未执行任何写入。

#### DBCl 消费者是两套白点校正表加载器（01:10，北京）

在 4,162,461 B 的 T8132 DCP 镜像，从 `display-backlight-compensation` 的字符串引用回到 4 个直接调用点。两处先检查属性存在，再排入后续处理；另两处分别进入诊断名 `loadAndExportWhitepointCorrectionTable` / `loadAndExportWhitepointCorrectionTable2` 的读表流程。名称由实参指向的字符串回查确认。读取函数把属性长度转成 32 位字数、复制数据；两支均做字数低两位判定，读取首字第 4 字节作为日志中的 major。第一支的已确认路径会原样传递 major 1 的数据，对 major 2 的一条路径则逐字转换后再交下游。没有对逐屏数据采样。

这一发现把 DBCl 从泛称“背光补偿”进一步收敛到白点校正表；目前所见校验是字数模式，不是分区的行乘列校验。尚未追到下游表字段或实际执行位置，不能断言白点表必然全屏统一，也不能把它计为 BCAL 分区增益或写入口。下一步先核对逐字转换函数是否是颜色/亮度标量转换，再看白点表的输出如何应用；并保留独立 BCAL 主线。

#### 白点表的去向：两路统一发布给 DCPExpert（01:20，北京）

同一镜像中，两套 loader 下游的 `exportWhitepointCorrectionTable` 与 `exportWhitepointCorrectionTable2` 都以 `display-backlight-compensation-v1` 创建属性名，将转换后的缓冲包装成数据对象，最后从同一个虚表槽调用；成功分支的确切诊断明确写 DCPExpert。第二路在导出前独立调用白点表处理；第一路除 major 2 外还处理 major 3，后者从每组读取 16 位量，经转换并截去负值后输出 16 位小数位的定点数，再归一为 major 1。没有发现行列或每区索引参与这条导出路径。版本规整和内部属性发布是真正发生在代码中的写数据动作，但源头仍然是已加载的属性，不是普通进程输入。另有 `enableWhitePointCorrection` 名称；尚未确认其调用权限，也不是自定义表的证据。未调用内部 setter，未修改屏幕。

#### BCAL 后续：区别白点属性更新与 ADCl 工厂校准重读（01:30，北京）

确认 M4 DCP 中 `display-backlight-compensation-v1` 旁的重载日志为 “reloading KSF compensation”；`display-data-adcl` 对应的是独立的 “reloading ADCl FDR data” 日志，而 `twod-uc-compensation` 有另一条二维均匀度重载日志。ADCl 解析器还分别诊断厂商专用/全局校准数据的选择，以及 BCAL 块是否设置成功。这些名称与既有代码分析结合，优先指向“已加载工厂校准数据 → 选取数据 → 解析 BCAL → 交给背光模块”，而不是“DBCl 白点表 → BCAL”。仍缺本机可观测的 BCAL 实际来源、有效块内容和配置入口。日志用词 FDR 不证明特定密封格式、验签位置或厂商维修端可提交自定义数据。未操作系统设置或写入。

#### 确认 ADCl 属性原数据进入分区校准的解析链（01:40，北京）

在较新 T8132 DCP 镜像确认，`display-data-adcl` 不只存在于重载日志：独立的读取调用取回对象数据地址和长度，对两者做非空检查，再把同一地址和长度交给校准解析器。解析器检查至少 12 字节、ADCL 容器头与声明的字数；同镜像的 BCAL 分支解析其配置并通过内部回调报成功/失败。重载通知则经同步包装器触发下游，不随通知携带新的数组。由此区分两件事：已定位固件内部从属性进入逻辑解析的通道；仍未找到 macOS 普通进程可供应该属性的受支持入口，也未证实这台机器当前属性中确有 BCAL 块。下一步对比该 getter 与 DUCl 的 provider 派发，判断是否同属 PROD，而不是由 FDR 日志推定实际存储或验签方式。

#### 两份固件交叉验证：ADCl 与 DUCl 走同类读取接口（01:50，北京）

两份 T8132 DCP 镜像中，分别找到 ADCl 与 DUCl 的数据读取和属性触发引用。两种数据读取都通过同一类型的虚派发槽调用（相同虚表偏移与调用约定）；属性触发分支则只是比对所通知的键。较新镜像中 ADCl 读取器取得接收对象的上层调用，与已追通的 DUCl 包装器使用相同的上层 getter 槽，支持同走产品属性 provider 的判断。尚未确认两者对应同一物理存储、同一发布批次或同一类签名。不同键、格式与实际应用模块仍须分别区分：ADCl 可调度 BCAL，DUCl 走面板网格逻辑。只读静态验证，未发送 RPC 或修改设备。

### 12 月 19 日 02:30（北京时间）｜LBCl 的已确认用途是亮度—电流换算，不是分区表

- J604 iBoot 描述符把 `LBCl` 映射到 `backlight-calibration`。两版 T8132 DCP 均对该精确属性有两处直接代码引用：新版 `0x97abc/0x98108`、旧版 `0x97950/0x97f9c`（首条指令地址）。前者匹配到属性后排队刷新，后者读取属性并进入控制器校准逻辑。
- 新版可见一条恰好 16 字节的格式分支，检查版本字段并读取固定偏移；另有对缺失、长度和特定配置类型的分支，不能把 16 字节说成所有 LBCl 版本的总格式。两版同一模块均包含 `nits2iDACA/B/C`、`nits2iDAC_quad/log`、`iDAC2nits_quad/log` 及 `exportBacklightCalibration`；输出记录键为 `backlight-calibration-parameters`。这支持将已追到的消费链归为标量亮度到驱动电流码的校准，不是按行列读取分区偏移。共享镜像还包含名称独立的 OLED 校准，不能拿那条路径推断 Mini-LED。
- 研究决策：DUCl 是面板坐标表，DBCl 已追到白点修正，LBCl 已追到亮度换算；三者都不是已证实的 BCAL 分区数组来源。现在回到 BCAL 的 ADCL 解析和正常数据提供方，优先区分板型供应商资产与另一份含分区记录的数据来源。无设备写入、无自定义提交、无逐屏数据外传。

### 12 月 19 日 02:40（北京时间）｜ADCL 解析器确有两条直接供数路径

- 两版 T8132 DCP 中，`display-data-adcl` 读取路径（新版 `0x2fcb4c`、旧版 `0x2fc7b4`）与独立的内存缓冲区处理路径（新版 `0x2ff98c`、旧版 `0x2ff5f4`）都把明确的指针和长度传入同一个 ADCL 解析器。后一路会检查状态，若其检查的状态字节为 1 则记录 `ADCL already set!`、跳过解析；属性路径则直接使用读出的缓冲区。这不是两份同名消息说明，而是两个区别明确的静态调用点。
- 还没有证明第二条路径的缓冲区来自 J604 `dven`、正常 macOS 应用或维修进程。新版第二路径入口前有一个调整对象指针的短跳板，下一步核对其所属接口及注册方，不从相邻函数或调试字符串推断可调用。仅分析系统已有资产，无原厂数据读取、设备写入或自定义提交。

### 12 月 19 日 02:50（北京时间）｜第二条 ADCL 路径通过固件对象的函数表分派

- 只读解码两版固件 Mach-O 的 `__chain_starts` 重定位链，找到第二条缓冲区处理函数及其对象指针调整跳板各有一处表项：新版 `0x880250 → 0x2ff888`、`0x880b48 → 0x2ff880`；旧版 `0x880230 → 0x2ff4f0`、`0x880b28 → 0x2ff4e8`。两组周围均为成排函数引用，跨版本邻项顺序一致。跳板调整对象指针后进入同一个处理函数；这不是两条独立供数路径。
- 结论限于 DCP 内部的对象分派。未找到经系统应用或维修工具可达的外部接收端，也未证明表项属于宿主 RPC。下一项先辨认同表相邻方法、把函数表与对象创建/注册对应起来，再向上追缓冲区所有者。未向任何接口提交数据。

### 12 月 19 日 03:00（北京时间）｜固件把供应商校准和另一条 ADCL 缓冲区路径分开处理

- 新旧 T8132 DCP 同一 UPPipeDCP 模块中，有独立的 `VDCL blob parsing` 分支。两版都比较容器头数值 `0x4144434c`（小端文件字节 `LCDA`）、核对长度，然后识别 `VEND` 子块并分别记录供应商专用校准和全局校准是否应用。新版检查点 `0x2ff340`、`0x2ff45c`、`0x2ff6e0/0x2ff708`；旧版相应头检查 `0x2fefa8`、`0x2ff0c4`。这与第二条 ADCL 缓冲区路径的直接解析调用是不同的代码分支。
- 先前 J604 `dven` 的已验证包头与这一分支相符；但尚未见系统把该资产送入此处理函数的调用，也不能只靠共有的 `LCDA` 头反推来源。已检查的 J604 供应商包不含 BCAL；`VEND` 展示的是固件支持的分块，不表示这个 J604 文件一定含该块。
- 下一项优先区分两个问题：供应商包加载到哪个固件对象，以及不在已知包内的 BCAL 来自另一份校准资产还是面板记录。先找正常初始化调用和记录类型，不试送自制数据。无设备写入。

### 12 月 19 日 03:10（北京时间）｜EEPROM 命名属性不应并入 BCAL

- 较新 T8132 的 `display-eeprom-compensation-2` 在服务通知中对应 `Load DBIN` 日志；检查分支调用处理函数，后者再按属性名获取数据。其后可见一串不同有名字段的四字节查询（包括亮度、首次画面、VBAT 和 DCVR 相关前缀），而不是对 `display-data-adcl` 的读表调用。示踪：服务分支 `0x338380–0x3383cc`，读取 `0x29bff0–0x29c014`，初段字段查询 `0x29c040–0x29c210`。
- 不带 `-2` 的属性也有独立的获取对象并读取首字逻辑（`0x185404–0x185470`），不能直接套用 DBIN 或 BCAL 的结论。这里证实的是软件读数路径有区分；属性名不足以判定物理存储介质，也没有排除同一物理器件保存多种记录。
- 下一轮把精力转回已证实的 ADCL 缓冲区分派对象，优先确认正常启动供数，不把 EEPROM 名称当作逐区表可写的证据。没有读取面板 EEPROM、逐屏数据或执行写入。

### 12 月 19 日 03:40（北京时间）｜两个 ADCL 表项归属同一个固件对象

- 本机重新上线后，在两版 T8132 固件对象初始化代码中确认：同一对象的起始位置和对象内偏移 16 字节处各安装一张虚函数表。新版 `0x28ec38–0x28ec98` 安装表起点 `0x87f1b0` / `0x880540`；旧版 `0x28e8ac–0x28e8e0` 构造相应地址 `0x87f198` / `0x880520`。前轮定位的 ADCL 缓冲区处理及其 16 字节指针调整跳板均落在这些表中。相应项相对于各自表起点的偏移在两版一致，分别为 `0x10a0` 和 `0x608`。
- 因此两项不是两个接收客户端，而是同一固件对象通过两个接口视图调用同一个处理函数。这个推断由构造代码落点与跳板实际调整量共同支持，不仅是相邻符号。下一步按表槽的正常调用追缓冲区发送者，判断是否跨越宿主/DCP 边界；尚无外部写入或签名验证结论。

### 12 月 19 日 03:50（北京时间）｜ADCL 缓冲区上游确认到 DCP 显示资源处理

- 较新固件中，`DCPDisplayInterface.cpp` 标注的 `dcp_resource_set` 查找目标显示实例，然后调用标注为 `save_resource` 的分派函数（`0x1af1b0 → 0x1af224`）。该函数包含 ADCL 映射失败分支；成功后取映射对象提供的缓冲区，再经已定位的分派层进入 ADCL 解析（`0x1afa88 →` 接口包装器 `0x28a194 →` 前轮定位的 ADCL 子对象）。较旧固件有相同的调试归属与间接调用形态，对应回调调用点 `0x1af90c`、包装器 `0x289e08`。这里只在静态分析中追踪正常代码，无调用或注入。
- 这把「固件中有解析器」推进到了「显示资源服务可把映射后的校准缓冲区交给解析器」。目前未找到 AP/macOS 的实际发送者，亦未确认何时、以什么权限提交。下一步只核查正常资源注册/提交的发送方及其数据来源，尤其区分启动期资源预置与运行时应用。未确认写入权限或验签边界。

### 12 月 19 日 04:00（北京时间）｜宿主校准加载器的公开参照

- [Asahi m1n1 的 DCP IPC 定义，UnifiedPipeline2](https://github.com/AsahiLinux/m1n1/blob/main/proxyclient/m1n1/fw/dcp/ipc.py#L627-L659) 在 V13.5 及之后的分支，将 D103 记作无输入参数、无返回值的 `trigger_user_cal_loader` 回调；V13.5 之前该编号对应另一个属性回调。按源码类型，它是固件对宿主发信号的旧版参照，不是一条携带或上传校准数组的调用。此定义未把它与 `dcp_resource_set`、ADCL 或 BCAL 绑定，亦不外推该编号到 M4。
- 判别下一步：若能在本机系统组件找到相应回调接收方，应沿它再找读取数据和提交资源的后续调用，而不以回调名称作为普通应用权限证据。执行环境服务报错，本轮没有接入 Mac 或做本机验证。

### 12 月 19 日 04:10（北京时间）｜M4 主机内核确有 FDR 用户态校准触发路径

- 两个本机 J604 `kernelcache.release.mac16g` 缓存的 Mach-O fileset 均在 `com.apple.driver.AppleMobileDispH16G-DCP` 中含 `UnifiedPipeline2::trigger_user_cal_loader()`。它不只是一个符号：两版函数有同结构的条件分支；其中一支把 `IOMFBLaunchFDRUserCal` 和值 1 交给对象的属性设置调用，然后转另一对象方法。另一支直接返回。新版、旧版缓存内的函数均已逐段核对，不能因此认定当前会话实际触发过。
- 这证实旧版 Asahi 所记的宿主触发动作在这两份 M4 主机内核镜像中有对应实现，且给出了用户态接收方的可检索键。它本身不接收或发送 ADCL 数组，不能与 `dcp_resource_set` 直接画等号。下一步找该键的正常用户态观察者、FDR 数据获取以及后续资源提交三段，不改属性、不重载。仅在内存中读系统资产，没有保存/上传 kernelcache 或逐屏记录。

### 12 月 19 日 04:20（北京时间）｜定位到 macOS 原厂校准加载程序与信任检查

- 本机系统 launchd 清单 `com.apple.iomfb_fdr_loader` 将 `IOMFBLaunchFDRUserCal=true` 匹配为 `com.apple.fdrusercal.load` 事件，并配置 `/usr/bin/IOMFB_FDR_Loader`。也单列 `IOMFBLaunchFDR` 的普通加载事件。至此触发属性到用户态程序是由实际清单确认，不是程序名猜测。
- 该程序的签名权限包含 FDR 访问及 `com.apple.private.iomfb.set-block`。在本机 arm64e 实现的正常 FDR 路径中，`AMFDRSealingMapCopyLocalData` 调用（`0x100003f58`）后，`AMFDRGetTrustError`（`0x100003f7c`）用返回空错误的分支进入取 CFData 的指针与长度并交给下一级（`0x10000431c–0x100004340`）。这是实际信任检查，不是把指针认证或面板身份匹配误认为验签。
- 同一程序有真实 `IOMobileFramebufferSetBlock` 调用，以及 ADCL/BCAL 解析诊断。但尚未把「这次取出的某类记录」逐项追到「与 DCP `dcp_resource_set` 对应的那次提交」。权限存在与正常 FDR 读取的信任检查是已确认的两处边界；不等于所有校准记录都走同一段检查，也不等于已证明 DUCl 自身验签。未运行加载器、未发配置、未读逐屏资料。下一步核对受信任数据的分派以及 DCP 接收端对应的块。

### 12 月 19 日 04:30（北京时间）｜确认原厂用户态解析器会提交 BCAL 块

- 本机 Apple `IOMFB_FDR_Loader` arm64e 不是仅含 BCAL 日志：初始化实际把 `0x10000853c` 注册到解析器的写回调组（`0x100001a34–0x100001a5c`），而该回调实际调用 `IOMobileFramebufferSetBlock`（`0x100008588`）。BCAL 分支把解析结果交给这组回调并按返回值记录成功/失败（`0x10000d498–0x10000d4e4`）；其内部块类型和结构大小与此前 DCP 同类解析逻辑吻合。这是已确认的苹果特权程序写入分区偏移的代码路径，不是布尔开关。
- 仍需区分两个加载阶段：用户态解析器主动提交解析后的 BCAL 块，和固件通过 `dcp_resource_set` 收到整份 ADCL 缓冲区；目前没有证明前者经过后者。另需确认 J604 实际加载的原厂记录含有 BCAL 才能说这块屏开机安装了分区表。未观察调用、未提交块、未读取逐屏 FDR 记录。

### 12 月 19 日 04:50（北京时间）｜内核接收 BCAL 写入所经通用入口会先做授权判定

- 在本机两份 M4 主机内核缓存中，`IOMobileFramebufferUserClient` 都有具名的 `s_set_block`、`isSetBlockEnumAllowed` 和 `detectSetBlockClientType`；较新镜像经反汇编确认入口先校验输入、调用 `isSetBlockEnumAllowed`，该调用返回否时不进入成功分派。权限分类函数在两个版本都直接引用 `com.apple.private.iomfb.set-block-client-profile`，同一权限键也在原厂加载器的签名权限中。不能因为函数可被链接就认为应用能写入任意类型。
- 内核中另外定位到 `IOMobileFramebufferAP::set_block_dcp` 和 H16G 的 `IOMFB::UPPipe2::set_block_dcp`，尚未验证本次解析出的 BCAL 在两分支中具体走哪条，亦未采集该屏运行态确认。结论限于：除了 FDR 数据信任检查，Apple 这条写入入口还有独立的客户端授权检查。未调用、未试权限、未修改设备；不探索绕开签名或权限检查。

### 12 月 19 日 05:00（北京时间）｜把主机的分块提交定位到两个 DCP 消息标签

- 只读解析较新的主机内核：`IOMobileFramebufferAP::set_block_dcp` 与 `IOMFB::UPPipe2::set_block_dcp` 都先组装参数块数据及索引再经调用提交。前者提交标签为 `A491`，后者为 `A119`，不是相同消息。两版 T8132 DCP 固件都含两标签的唯一字面量，可用来查找接收分派。尚未把某次 BCAL 提交映射到其中一个标签；标签存在本身不代表设备实际接收。
- 下一步只读核对接收分派及 BCAL 的最终处理是否与此前验证的背光状态限制一致。尝试读取已经存在的校准日志，仅拟输出合计，因扫描无及时返回已停止；不把它当作「从未加载」。无试写、无运行时状态变更。

### 12 月 19 日 05:10（北京时间）｜两条主机消息均有实际的 DCP 接收逻辑

- 已在两版 T8132 DCP 找到 `A119_callback__` 与 `A491_callback__` 标签的代码引用，而不只是文字。较新固件上，两条接收分支检查消息和分块长度，解出索引和数据，再分派到两个不同对象/方法：`A119` 在 `0x278444` 进入专门的分块包装函数，`A491` 在 `0x1f5d10` 通过对象方法分派。较旧镜像中两条相应回调及长度诊断均存在。结合上一轮主机组包证据，可把两条通用分块消息跨主机与 DCP 对应起来。
- 尚未从这两个接收点把 BCAL 精确追到分区处理例程，不能据此断言此原厂写入可在亮屏时使用。先继续追两个接收点的类型分派与已确认的背光电源限制，再决定是否将 BCAL 从运行时候选降级；不自行构造消息或试写。

### 12 月 19 日 05:20（北京时间）｜原厂 BCAL 写入与背光状态受限的处理函数对上

- 较新 T8132 DCP 的配置初始化明确注册了与主机 BCAL 解析器提交相同的块类型和长度，并绑定 `set_bl_calib_data` 函数（`0x2cfaa0–0x2cfb28`）。登记路径和 DCP 分块接收路径使用同一类型查找函数（`0x1dc880`）；这是把 Apple 加载器提交的分区块连到固件具体处理函数的独立证据，不只是名字重合。未观察实际主机选择哪条消息或本机这块屏安装了什么数据。
- 已核对处理函数会验证分区数与硬件行列乘积，并受背光微控制器状态限制。故现阶段把 BCAL 归为 Apple 内部、受授权与工作状态限制的校准命令，不作为普通 App 的实时二维滑块候选。仍可只读确认哪种正常启动或唤醒阶段发生应用，不尝试让背光停机或重放命令。并行推进已经识别的 RGB 空间增益备选路径，仍与 BCAL、DUCl 分开。

### 12 月 19 日 05:30（北京时间）｜RGB 增益图是另一套可创建和回收的显示资源

- 较新 M4 主机内核的 `IOMobileGraphicsFamily-DCP` 内有独立的 `create_gain_map`、`create_gain_map_dcp`、`delete_gain_map` 和按客户端清理的 `remove_gain_maps`；共同函数名不能代表功能已接通，进一步反汇编确认 `create_gain_map_dcp` 确实把描述参数组成独立的 DCP 请求（`0xfffffe000ae7b5f4` 起），调用后将回复的图 ID 返给调用方。这不是设置 BCAL 的分块路径，也不是更换出厂 DUCl 表。
- 这支持「按显示上下文创建、有生命周期的输出资源」，还未证明普通应用持有内屏输出所需的客户端身份、不经合成即可提交、或能作用于整个桌面。下一项先追创建图与 swap 所用图 ID 的关系以及正常持有者，用静态证据区分 Apple 系统合成器与一般应用。未调用内核方法，没有实机视觉或权限验证。

### 12 月 19 日 05:40（北京时间）｜不要把 LACS 的 gain map 错认成系统合成增益图

- 两版 T8132 中的 `IOMFB LACS_ERROR: setting gain map not allowed` 都有对应代码。较新版本在 `0x2d3ea4–0x2d3f64` 先查 LACS 内状态和输入长度，随后才进入按该对象所需数量读取 16 位数据的处理；相邻诊断是 LAC/LAH 的读写校验和历史合并，而非 QuartzCore 创建的增益图 ID。旧版同一诊断交叉引用也存在。此分支适合作为防止同名误判的反例，不充当运行时 RGB 路径的证据。
- 主机 `create_gain_map_dcp` 返回资源 ID 的证据仍独立成立。暂未在两版固件字面量中找到该创建调用的同名回调标签；不能用 LACS 的拒绝日志去推断普通图层通过 WindowServer 的权限。接下来优先追正常创建者和 swap 对该 ID 的消费，不探索 LACS 测试模式或调用条件绕过。

### 12 月 19 日 06:10（北京时间）｜确认 RGB 编码、资源 ID 与逐帧提交连接

- 本机 `IOMobileFramebuffer` 的 `IOMFBGainEncoderFinishEncoding` 将三段编码数据合并到临时缓冲区，并交给显示连接；成功时把返回的 32 位图 ID 写入引用计数对象首字段（`0x1B61BD3A0–0x1B61BD410`）。`IOMobileFramebufferSwapSetGainMap` 读出同一首字段及图类型，写入待提交的帧事务，并持有该对象的引用；替换时释放旧引用（`0x1B61BD4D4–0x1B61BD520`）。由此可把三个线索接上：RGB 编码、显示端可创建的图资源与随帧应用该资源。该 setter 本身只配置待提交事务，不会直接修改面板。
- `QuartzCore` 对编码完成、释放和帧事务设置有直接导入；此次检查的 `SkyLight` 和 `CoreDisplay` 没有这些同名直连导入。不能由静态依赖认定宿主以哪个线程或客户端身份实际调用，也不能由此认定普通应用可创建内屏资源。下一步验证 QuartzCore 中正常调用所在的渲染上下文及其与非合成能力的关系；不在活跃桌面提交自制图，等待独立普通双窗实验明确授权。

### 12 月 19 日 06:20（北京时间）｜定位 RGB 增益图的 WindowServer 渲染上下文

- 在本机 QuartzCore 的实际反汇编中，`CA::WindowServer::IOMFBDisplay::finish_update` 会在写显示 headroom、HDR 元数据后，以同一份 `Render::Update` 调用 `IOMFBDisplay::swap_gain_map`（缓存地址 `0x18E299BA4`）。后者实际调用两种 `GainMapGenerator::run` 实例，处理的还有显示内容交叠与排除矩形。前半段 `CAGainMapLayer::_copyRenderLayer` 则构造 `CA::Render::GainMapLayer`。因此逐帧增益确实属于物理显示更新线程路径，而不只是一份色彩描述或一个只对应用离屏图有效的函数。
- 尚未证明普通窗口提交的 gain-map 图层会进入这个物理显示的生成分支；应用创建渲染层和 WindowServer 完成显示帧是两个不同证据点。下一步看 Render::Update 的图层收集器会排除哪些窗口、层或覆盖区域。HDR 元数据调用相邻不能当作 HDR 处理正确的视觉证明。在本轮没有打开窗口、设置增益或读取用户画面。

### 12 月 19 日 06:30（北京时间）｜普通渲染树遍历与硬件增益图共享同一份图层列表

- 本机 QuartzCore 的 `CA::Render::Updater::prepare_layer` 在符合图层标记条件时调用 `Render::Update::add_gain_map_layer`，传递实际层和已合成的坐标变换（`0x18E0BAE08–0x18E0BAE1C`）。收集器明确检查子类型与状态，符合条件后将图层引用及变换放入同一帧的更新列表（`0x18E0BF49C–0x18E0BF5F8`）。`IOMFBDisplay::swap_gain_map` 在硬件能力检查通过后实际读取该列表（`0x18E29E520–0x18E29E544`），而非另一份单独的出厂表。
- 同一遍历还会收集一个独立的排除层列表，说明不能把一个窗口的 gain layer 等同于无条件覆盖整个桌面。此前只知道应用侧能构造 `Render::GainMapLayer`、输出侧能生成逐帧增益；本轮把中间的列表接通。剩余分界是一般应用的窗口如何被这份物理显示更新收录、哪些内容会被裁掉或排除。未操作窗口、未写驱动，也未把静态路径当成已实现全屏校准。

### 12 月 19 日 06:40（北京时间）｜应用侧 CAGainMapLayer 传的是描述，不是任意 RGB 数组

- 静态核对 `CAGainMapLayer::_copyRenderLayer`、`CA::Render::GainMapLayer::encode` 与其解码构造函数。本机子类在基类对象编码之外只追加一个单字节枚举和一个四字节标量，模式超出定义范围时解码拒绝（编码 `0x18E247640–0x18E2476C8`；解码 `0x18E2476E8–0x18E247778`）。对象层公开到 ObjC 运行时的属性表包括渲染模式、分辨率过渡强度、内容相交、排除和固定标记，没有任意三通道二维系数的同名属性。
- 这解释了为什么普通图层设置能表达区域和渲染方式，却不能据此说能原样送进任意 RGB 网格。几何、标准图层内容或其他专用系统途径仍待分别追踪；这里没有证明这些路径不能提供数值。此前普通 RGBA 内容离屏表现为叠色，与本轮受限子类字段相符，但不是实机跨窗结论。未提交增益图或更改现机状态。

### 12 月 19 日 06:50（北京时间）｜图层的可见绘制与硬件增益是分开的处理

- 在 QuartzCore 的应用渲染侧，`prepare_layer_image` 的 `GainMapLayer` 分支读取子类渲染模式/标志后只设定绘制状态位（`0x18E0193F8–0x18E019428`），不把图像转换成三通道增益。该子类的 `render_subclass` 另有按矩形变换和相交几何绘制圆角填充的路径（例如 `0x18E017E5C` 至 `0x18E017F7C`）。它与先前在物理屏更新定位的 `swap_gain_map` 是不同阶段。这是不能把可见填充或普通 RGBA 图层误认成硬件乘法的进一步证据。
- 尚未排除物理显示端会从普通图层内容提取增益；需要在 `GainMapGenerator::run` 查到它消费图像采样而不只是几何及标志。目前没有这条正向证据。继续以「保持黑位时各通道输出斜率是否改变」为验证标准，不以看上去颜色变了作为成功。无本机绘制或设备写入。

### 12 月 19 日 07:00（北京时间）｜位图排除不是逐通道增益上传

- 本机 QuartzCore 确有 `BitmapSampleBlend` 与 `BitmapSampleExclude` 模式，但属于 `CAGainMapExclusionLayer`。其子类编码仅携带排除模式、位图采样 alpha 阈值和位图种子（`0x18E247A84–0x18E247B0C`）；它通过单独的 `add_gain_map_exclusion_layer` 进入同帧的排除列表（`0x18E0BF678/0x18E0BF704`），与主要的 gain 图层列表不同。
- 这条通路值得用来理解区域保护与排除，但目前没有证据说它可传递三张相互独立的 RGB 系数图。没有用只有一个 alpha 阈值的事实来否定其他未查明的内容路径；也没有运行样例。下一项若继续查系统增益，优先确认生成器是从边界覆盖构造增益，还是存在直接的彩色数值采样。完成后再决定是否投入跨窗口验证。

### 12 月 19 日 07:30（北京时间）｜WindowServer 生成器确实把三项浮点值交给硬件增益编码器

- 用独立普通进程映射系统库，只读解析自身进程中的已绑定调用桩，未调用显示函数。核对本机 QuartzCore 中四个此前无名的调用目的地分别对应 `IOMFBGainEncoderCreate`、`IOMFBGainEncoderEmitRun`、`IOMFBGainEncoderStartRow` 和 `IOMobileFramebufferSwapSetGainMap`。把它们与 WindowServer 下 `GainMapGenerator::run` 的反汇编对照，确认生成器逐行编码，并在 `0x18E2A46A8–0x18E2A46B8` 将三个浮点量成组提交为一个游程，不是只靠相邻函数名猜测。
- 这把「显示端具备三通道编码器」和「WindowServer 的正常物理显示更新确实使用它」接通。仍不能说明任意普通窗口内容可以决定这三个数，也没有屏幕或截图的实测，因此不直接把它当成可交付的 RGB 校准。下一项沿该三元组向前追生成算法：区分由几何覆盖分别计算的三通道权重，与从用户提供的图像读取的三通道增益。未访问其他进程内存、未提交图、未改变设置。

### 12 月 19 日 07:40（北京时间）｜已追到的扫描分支用子像素位置和边界计算三项增益

- 已复核调用 `IOMFBGainEncoderEmitRun` 的 QuartzCore 生成器实例。它逐行建立边界的 X 区间（`0x18E2A3ED0–0x18E2A3F50`），分别将三组位置偏移加到同一行、列坐标（`0x18E2A3F64–0x18E2A3FF8`），各自进入近似相同的距离运算，包含平方和开根号及边界阈值（例：`0x18E2A41D0–0x18E2A42B4`）。这提供了一个有正向证据的来源：同一像素的三个位置沿边界计算不同权重，而不是从一张用户 RGB 纹理取三个现成系数。
- 结论限于已核对的正常扫描分支；不声称已排除其他上下文的采样模式。对工程选择的影响是：继续把该层当普通 RGB 贴图试错的优先级降低；若要做用户测得的任意三通道网格，保留普通合成的跨窗乘法作为独立路径，等待明确窗口实验许可。这一轮没有运行图层样例或改变显示状态。

### 12 月 19 日 07:50（北京时间）｜合成器确实有对背景采样执行颜色矩阵的分支

- 本机 QuartzCore `BackdropLayer` 的渲染访问器在 `0x18DF77798` 附近选择 `render_in_place_backdrop_with_color_matrix` 回调；另一组可见指令在 `0x18DF777D4–0x18DF77858` 从该背景层滤镜调用 `get_filter_color_matrix` 并传递各矩阵分量。这是背景专用实现在本机系统库中的直接证据，不是将普通 blur 或自己窗口离屏处理类推成跨窗口 RGB 能力。
- 仍需要验证普通窗口提交的矩阵是否到达该路径、是否限制区域，以及 WindowServer 的跨窗背景取样会不会改变颜色空间或压掉 HDR。它支持继续验证独立的背景乘法候选，不意味着已经有能覆盖全屏或附带任意空间场的输出接口。未打开窗口、改变系统设置或读取其他应用的画面。

### 12 月 19 日 08:00（北京时间）｜双窗验证先从单矩阵背景链开始

- 本机 QuartzCore 的背景渲染快路径会先读滤镜列表长度；进入矩阵原位处理分支后要求列表只含一项，并继续检查渲染表面模式、一个浮点参数是否为零及滤镜类型（`0x18DF77030–0x18DF77060`、`0x18DF77730–0x18DF77778`）。不能因此认为其他滤镜组合完全不受支持，但保留系统自带 blur/调色链后追加矩阵，会使结果混入不同路径。独立的 `BlurState::in_place_color_matrix` 也确认会执行颜色矩阵函数，而不只是保存参数。
- 若用户安排双窗实验，先在相同几何和 SDR 输入下比较无滤镜与仅一个 RGB 对角矩阵；将系统原材料、多滤镜、HDR 另列对照。用黑场和至少两档非饱和灰区分色偏偏置与乘法，再用相同输入的另一应用窗口确认范围。快路径证据只用于减少混杂，不能证明实机通过。未启动任何窗口或做设置变更。

### 12 月 19 日 08:30（北京时间）｜对角矩阵走独立通道的渲染分支

- 在本机 QuartzCore，`BlurState::in_place_color_matrix` 的两个分支（直接输出目标与经中间表面）都调用同一个 `color_matrix_function`，参数标志均为 0/0/1（`0x18E007C08–0x18E007C30`、`0x18E007C80–0x18E007CD4`）。
- `color_matrix_function` 在 `0x18E1F2B40–0x18E1F2BCC` 识别对角矩阵，分别取 R、G、B 和 alpha 对角系数。在该分支中三个颜色系数分别乘 alpha 系数后放入不同的 16 位浮点槽，不会被合成成一个统一的不透明度。alpha 系数为 1 时三个参数保留各自的衰减值，只经过半精度舍入。这里与 1 的比较发生在**矩阵系数**上，不是对背景像素亮度执行 SDR 裁切；中间表面和出图阶段是否保留 EDR 仍未确认。
- 这是合成器内的静态实现证据，不是普通窗口跨进程通路已跑通，也不是 Mini-LED 分区写入。未启动测试窗口或改变显示状态。

### 12 月 20 日 13:10｜ABG 主次图可能仲裁，不应默认两图相乘

- [Apple US12706011B2 正式授权文本](https://patents.justia.com/patent/12706011) 图 12–13 区分矩形边缘的独立系数、解压后的静态主图和动态次图。此前只确认两图可并存；这次核对到重叠具体规则：有实施例限制同一位置仅一张图持有非单位增益（两图均为零例外），并给出主次优先的选择。另有边缘系数替代或叠用图内系数的情形。不同实施例不应拼成一个 M4 行为。
- 技术后果：即使未来存在正常动态提交，不能假定新增图能在刘海处叠加现有原厂边缘校正。示例静态 0.90、动态 0.80：两图相乘才是 0.72；静态优先是 0.90，动态优先是 0.80。独立并存和分通道系数只推进到**能力/语义**层级，不能证实这台机器实际硬件仲裁、公开应用能创建图，或影响用户屏幕。
- 文档的正常生产线索是屏内移动/伸缩边界、画面元数据或显示处理器生成；没有给普通应用接受校准测量格的正常 API。结合现有 QuartzCore 静态结果，追 Mac 自带的动态边界来源以及正向渲染对象的字段最有价值；不再把普通 RGBA 位图或同名 HDR 增益图视为上传契约。现在不建议给 Codex 增加新 ABG 实验，直到出现正常图来源或已有带动态边界、可安全观察的场景。

### 12 月 20 日 13:30｜苹果近期空间 resampler 的增益图由像素版图驱动

核对 [USPTO 授权公告 US12818819B2](https://patentsgazette.uspto.gov/week48/OG/html/1553-1/US12818819-20261201.html)、[苹果原申请 US20250218330A1](https://patents.google.com/patent/US20250218330A1/en) 与[授权全文](https://patents.justia.com/patent/12818819)。用图和权利要求 1、15–18 把这条路与 ABG 的一般空间倍率分开：它为传感器上方低密度显示区、正常区及过渡区分别选 resampler；正常数据来源是面板的像素版图及邻近像素。文中 gain map 可为特定位置提供亮度缩放或偏置，并可配合空间滤波；缺失的发光像素可由对应增益为零来表达。这不是对同一种像素排列测得的逐屏亮度校正，也不是应用提交的任意三个通道。若看到局部增益与滤波同时出现，也应核对是像素布局转换还是亮度不均处理。该项 2026-12-01 授权，不是 M4 量产证据或接口；目前不建议为它设计 M4 上机试验。保留本文作为新线索的排除条件，不据此宣称苹果硬件不能对连续测量图做乘法。

### 12 月 20 日 14:00｜macOS 辅助缩放能做空间局部变色，但不暴露校正矩阵

- [Apple 的 macOS 27 Zoom 高级设置](https://support.apple.com/guide/mac-help/change-zoom-advanced-options-accessibility-mh35715/27/mac/27)支持只反转分屏/画中画窗口的内容；画中画可以固定在屏幕，另有共享时是否显示变焦内容的设置。此处证实**系统提供局部作用于桌面派生画面的颜色效果**，不是普通不透明前景可以模拟的行为。它仍是缩放/输出区域而非固定于物理面板像素的校准，文档不说明是否通过 WindowServer 哪个阶段、也不能认定硬件直出。
- [Apple AppKit 的反色属性](https://developer.apple.com/documentation/appkit/nsworkspace/accessibilitydisplayshouldinvertcolors)只读全局 Boolean 状态，不能给 Zoom 窗口注入矩阵；[Quartz 的 RGB gamma 表](https://developer.apple.com/documentation/coregraphics/cgsetdisplaytransferbytable%28_%3A_%3A_%3A_%3A_%3A%29)是每个显示器按输入值的一维曲线，无 x/y。更长或三个通道的表都不能将同输入码左侧和右侧分别处理。
- Windows 的正常对照：[MagSetColorEffect](https://learn.microsoft.com/en-us/windows/win32/api/magnification/nf-magnification-magsetcoloreffect)允许应用为自己创建的 magnifier control 设置 [5×5 矩阵](https://learn.microsoft.com/en-us/windows/win32/api/magnification/ns-magnification-magcoloreffect)，矩阵对该窗口一致；[全屏变体](https://learn.microsoft.com/en-us/windows/win32/api/magnification/nf-magnification-magsetfullscreencoloreffect)同样只是一张全局矩阵。它说明正常 API 能把区域范围与颜色变换拆开，但不是无缝二维图，不证明 macOS 支持同样的输入。Mac 路线若未来能追到正常的“按区域自定义矩阵”，仍要验证窗口映射和边界；当前不建议仅为此改设置或调用未公开服务。

### 12 月 20 日 14:10｜Zoom 可跨显示器取源；焦点输入不是物理坐标校正入口

[Apple 的 Zoom 操作说明](https://support.apple.com/en-euro/guide/mac-help/mchl779716b8/27/mac/27)明确能把一个显示器上的内容放大后显示在第二台显示器。和上一轮局部反色合读，须分开三种坐标：源画面选取区、放大窗口落点、最终输出面板的物理位置。跨屏发生的至少有源画面的复制/重采样，不可能仅由源面板自身的电气或光学增益实现；这不证明同屏效果与跨屏使用同一实现，也不定位反色在哪一帧缓冲。给放大窗固定位置，不会把它变成原画面坐标一一对应的校正。

正常可给 App 调用的 [UniversalAccess.h](https://developer.apple.com/documentation/applicationservices/universalaccess_h) 只列出状态查询及 `UAZoomChangeFocus`（指定 UI 焦点区）。苹果的[配置描述文件](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.universalaccess.yaml)也只确认常规缩放设置与全局反色开关，不提供自定义 RGB 矩阵。另有 [独立操作者技术笔记](https://pubroot.com/cs/hci/reading-the-macos-accessibility-zoom-viewport-from-com-apple-universalaccess/)报告 SkyLight 几何名字但未恢复调用契约、未追到反色消费者；其原项目未能独立核对，不将名字当作可调用或实现证据。停止把 Zoom 当作低开销固定增益候选来反复搜索；仅保留作为「系统能重采样桌面、可按区域变色」的参照。没有运行或修改设备。

### 12 月 20 日 14:40｜非 XDR 的 13 英寸 M2 同样有 DP855 与屏幕 EEPROM 节点

[2022 J493 的公开设备树模板](https://marcan.st/transf/DeviceTree.j493ap.adt.txt) 第 676–742 行声明 `parade,DP855`，同一分支包含 `lcd-eeprom`、`tcon-registers`、`lcd-pmic`、`lcd-ss` 及两处伴随节点；和既有 M4 运行态记录中的前四个名字逐项重合。根节点标识 J493/Mac14,7，与 [苹果的 13 英寸 M2 规格](https://support.apple.com/en-us/111869) 对应：500 尼特 LED 背光 IPS，不是 Liquid Retina XDR。这个对照不是运行数据或 EEPROM 内容，不假定所有 DP855 固件、面板和驱动实例等价。

直接改变判断：**同时出现 DP855 和 lcd-eeprom 也不是 XDR 特有硬件分区表的标志。** 这些是跨面板类别可见的控制拓扑；同名 EEPROM 可能保存各自不同的配置。对 M4 留下的有价值证据应是正常流程中与 XDR 型号区分的记录类型或消费者，而不是继续列同名控制节点。没有访问任何本机 EEPROM、运行诊断或尝试更改参数。

### 12 月 20 日 14:50｜非 XDR J493 已有 16 字节 BLCl 位置和单轴电流表

在 [Marcan 公开的 J493 设备树模板](https://marcan.st/transf/DeviceTree.j493ap.adt.txt) 第 14184–14201 行，`backlight-calibration` 明确声明 16 字节 SysCfg `BLCl` 引用和 16 字节零值后备；这只是模板，有引用不证明运行时填入了实际值。与 M4 另一路固件内部 `BCAL` 类型按物理背光区数验证偏移数组的既有证据不是一回事，四字符大小写也不作为定位同类数据的根据。

实际解析相邻三段**公开板级**数据：`milliAmps2DACTablePart1/2` 按小端 16 位分别为 256/128 项，前段从 0 到 1423、后段从 1423 到 2046，段内无下降且边界重复同一值；`iDAC2MilliAmpsTable` 按小端 32 位为 256 项，从 133 到 65536，也是无下降。结合字段名称和接缝，最可信是分段的一维电流→DAC 曲线及反向性质的电流映射；数值标度、是否精确互逆、运行时所用分支未验证。“2DAC” 在字段名是 ‘to DAC’，不是二维标志。对照 [Apple 13 英寸 M2 规格](https://support.apple.com/en-us/111869)：这些表和 BLCl 占位在非 XDR 机型已存在，不能拿来证明发现 Mini-LED 逐区补偿。没有访问这类记录的实机值或改写设备。

### 12 月 20 日 16:30｜已有 Windows 程序通过同区域回绘实现用户矩阵，不是零拷贝扫描

固定源码 [ColorEffectCmd](https://github.com/9072997/ColorEffectCmd/blob/0dd4973c935efa105309bdd380d45887bd9e4b42/windowed.cpp#L155-L246) 的窗口路径把用户提供的 5×5 矩阵交给公开 `MagSetColorEffect`，按定时器更新，对控件客户区两角调用 `ClientToScreen`，把对应桌面矩形作为取源区。它确实把变色放在与源相同的窗口所占区域，而不是通常放大镜的跟随放大演示。不能据此说高 DPI 下逐像素完全配准、全桌面输入透明或低延迟。Windows 的 [官方流水线](https://learn.microsoft.com/en-us/windows/win32/winauto/magapi/magapi-intro#source-rectangle)明确窗口控件取源复制到离屏位图、施加变换、再陈列；不是硬件最终混合，矩阵仍对整个控件一致。参考代码通过定时器回绘，不是随显示合成每帧完成的证明。

与 Mac 有关的工作划分：把这种「同区域、有用户矩阵、取源回绘」归入转流对照，不列为比当前 C106 更原生的候选。若做二维分区，把它用作空间映射/颜色的参考，不把看到同一位置变色当作访问 WindowServer 的真实输出附件；需独立确认窗口外是否受影响、快照是否重绘、关闭后是否恢复。当前不开发新的桌面捕获替代品、不改设备。


## 12 月 20 日 17:30｜Zed 已合入的双窗口实验提供了独立的正控

先前只查过 [反馈 #64284](https://github.com/zed-industries/zed/issues/64284)；发帖者后来撤回确认，不能单独当成证据。本轮追到不同作者的 [已合并 PR #65361](https://github.com/zed-industries/zed/pull/65361)与 [固定版本的实际 diff](https://github.com/FeodosiiShus/Flint/commit/320b318578aba88f5e1987f210b3ba605a5df999#diff-1)。`blurred_view_init_with_frame` 用 `UnderWindowBackground` 代替 `Selection`，显式指定 `BehindWindow`，保留原有去除着色和饱和度处理。作者在 Apple Silicon / macOS 27.0 (26A428) 使用一个渲染彩色条纹的底窗和半透明前窗，报告同一夹具在旧版条纹清晰、修复后被模糊，并检查层树：修复分支保留 `sdrNormalize` 与 `gaussianBlur`。

这核实了**一个正常应用能在 27.0 获得作用于另一个自建窗口的背景处理**，比离屏对象读回多了一层证据。还没证明 27.3、其他进程、单矩阵、EDR、二维增益或硬件。公开 [tcode #444 的另一路实际提交](https://github.com/Tryanks/tcode/commit/26ade86e6ecedebf832b4e4b1a23d3ee6973eb7d) 使用完整的 `Sidebar` 材质、不改 AppKit 内部子层；是标准模糊对照，不是无着色或 RGB 方案。

对既有 LX-01 的实际影响：不用换材料或写新工程，现有夹具已经使用 `UnderWindowBackground`。原材质能模糊底窗条纹、恒等矩阵又恢复清晰且不染色，才值得看 RGB 左右差。若原材质都无效，首先判正控未复现；若它正常而单矩阵失败，则可把问题缩小到矩阵替换/其路径，而不是说 27 不提供背景。PR 的滤镜列表仍带 SDR 归一化，不能给 EDR 保真背书。没有操作用户设备或添加实机任务。
