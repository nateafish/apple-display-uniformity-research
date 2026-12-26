# LOCAL_EXPERIMENTS｜本机 Codex 交接

Dot 只在这里提出和维护待核实假设；本地 Codex 可链接自己的原始运行记录、提交及结论。已记录的结果请保留，不用重做。以下都未在本轮上机；不使用管理员权限、屏幕录制、SIP 调整、私有驱动提交或持久硬件写入。可见测试和相机拍摄由 Nathan 和本地 Codex 决定何时执行。

## LX-01｜优先：普通窗口间的背景 RGB 乘法

- **证据**：[已有双窗口源码和操作说明](experiments/CODEX_OWN_WINDOW_HANDOFF.md)、[接口索引](INTERFACES.md)。QuartzCore 有背景矩阵分支，既有非上屏测试只证明参数可读回；另一开源应用能替换跨窗背景滤镜，但未证实 RGB 矩阵、目标系统或 EDR。
- **问题/方法**：先用既有两个自建小窗，在 SDR 用无滤镜、原材质、恒等矩阵、左右反向衰减顺序验证；不要新建全桌面覆盖工具。固定亮度和参考模式，至少比较黑、两档灰、黑白锐边；只在通过后换另一个自建进程作底窗，再分别验证 P3 基底和 EDR。当前节点不要求完整开发。
- **判读**：恒等改变画面、黑位抬起、另一侧被污染或细条变模糊，均不成立为准确乘法。若可靠复现两区独立通道响应，只进入「自建窗正常配置及实机效果」阶段；不等于连续增益、全桌面、刘海区域或硬件直出，也不代表能用任意 Gain Map。
- **权限/风险**：仅用户同意时显示两个自有小窗，测试程序可退出/自动退出。无录屏权限，不读其他应用像素；若同时有工作暂停测试而不是常驻运行。
- **旧照片给出的验收优先级，不新增实机任务**：仅在已有 LX-01 拍照档案可复用或本地原计划复拍时，按同一物理像素标记把中央 6 对与较宽近区其余 6 对分开；中央优先报告 50% 灰有符号左右差、周围优先报告白场，两处都保留白／75%／50% 三档最坏绝对差。现装 C106、只分灰阶的中性亮度对照、分色候选若没有同场数据，不跨拍摄组补齐，也不把截图符合当光学通过。[区域定义与旧照片复算](scripts/compare-notch-center-gray.mjs)。

- **12/25 17:10 新的成熟软件正控（不新增强制实机任务）**：BetterDisplay 5.0.1 已把自定义 3D LUT 导入桌面 compositor filter，开发者 [#4284](https://github.com/waydabber/BetterDisplay/issues/4284) 展示多个局部滤镜窗并行；[官方滤镜窗说明](https://betterdisplay.pro/guide/interface-reference/app-menu/tools/video-filter-window/) 确认默认 compositor 模式处理窗后内容，不经过 Screen Recording capture，[官方图像调整](https://betterdisplay.pro/guide/interface-reference/app-menu/device-menu/image-adjustments/) 确认全屏也可配置 LUT。若本机已经有可用版本和授权，在原 LX-01 一次实验中可用该成熟功能作两区独立 RGB 乘法的正控（SDR、相同被测自有窗口，2³ identity / 两个不同通道斜率的合成 LUT，对比原有自建方法）；不安装/购买软件，不录屏，不替代 C109。必须检验黑位、灰阶、RGB 通道独立性及物理坐标稳定，不把 3D RGB LUT 当自带 XY 表。开发者“无延迟”未给测量值；[5.4.0 #6161](https://github.com/waydabber/BetterDisplay/issues/6161) 提供全屏 compositor filter 的区域更新省 GPU 选项，默认关以避免视频游戏冻结，且不适用于滤镜小窗。只在已经通过 LX-01 的候选上考虑借用现有 LX-08 评估时序，不为这项功能单跑大套 A/B；使用视频时只用自有非保护素材。没有发现该软件的底层公开实现，不能推断其内部 API 或硬件直送。

## LX-02｜并行可选：亮度不均是否随邻域变化，而非一次拟合的固定倍率

- **证据**：[镜像光学对照](evidence/notch-mirror-probe-optical-control.md)、[Apple US11475865B2](https://patents.google.com/patent/US11475865B2/en)。苹果设计中背光重建与补偿后的 LCD 输出可以互相抵消，单张均匀灰照片无法区分前者和后者。专利不证明 M4 使用这个实现。
- **问题/方法**：若做新一轮相机实验，用已有定位图、匹配曝光和热状态，先比刘海附近的等码值左右 ROI；改变邻域而保持 ROI 码值和行负载代理尽量一致，采用镜像 ABBA/BAAB。正控是明确出现响应的暗部邻域变化，非示踪 BCAL；灰 ROI 与暗 ROI 分开报告，避免把不同 LCD 灰阶当一个测量。
- **判读**：若暗部响应、灰阶比不变，可能是 LCD 补偿遮住背光改变；不足以证明背光没变或 BCAL 稳定。若灰阶比跨邻域稳定超出重复误差地变化，可反驳固定位置倍率在这些条件下足够；可能同时有光扩散/供电/液晶补偿，不能指到 BCAL。正控不起作用则只记录本条件不可辨别。
- **权限/风险**：只需用户自愿用现有相机和测试图，不进入诊断、重启或变更屏幕设置。RAW 保留本机，可入库的仅是衍生统计和条件元数据。

## LX-03｜低优先级、条件触发：等真正自然启动后再看 BCAL 状态

- **证据**：[已验证的本机日志边界](evidence/m4-fdr-loader-observed.md)；[只读计数脚本](scripts/observe-natural-bcal-boot.py)。此前同一次启动已扫描，不重复。
- **问题/方法**：只在自然经历新启动并且不影响使用时运行已有只读计数，不为实验主动重启、打开日志级别或触发加载器。记录类型级接收与配置/应用能否独立观测。只回传计数和是否有阳性日志，不提交原日志。
- **判读**：类型级接收能回答正常记录有没有送达；已清除软件待处理标志不能当硬件回执。零计数不证明未加载。


## LX-04｜低优先级：公开图层乘法能否看到另一扇窗口

- **证据**：Apple [CALayer.compositingFilter](https://developer.apple.com/documentation/quartzcore/calayer/compositingfilter) 的示例只把同一图层树的两个图层合成；[NSView.compositingFilter](https://developer.apple.com/documentation/appkit/nsview/compositingfilter) 只是转交属性。Apple [Core Image Filter Reference](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Reference/CoreImageFilterReference/index.html) 另列 `CIMultiplyBlendMode` 的两输入乘法。这不证明系统给它的是另一扇窗口，也不证明离屏、HDR 或末层显示处理。
- **验证**：只有已有 LX-01 光学工作不受影响、且本地 Codex 已在复用小窗夹具时，才考虑加一个公开 API 负/正控。先让不透明自有底色与上层共用同一图层树，用纯白乘数和相反两侧 RGB 乘数验证滤镜并记录黑位与两档灰。再把底色换成现成的另一自有进程窗口，待测窗口不保留其自己的底色、图片或私有背景层；用相同模式比较。不要采集其他应用，不改当前稳定版。结果未知，待验证。
- **判读**：同树正控失效时不能定位；同树通过而独立窗不传递、显露彩色前景或改变黑位时，淘汰独立窗公开滤镜路线。两个自有窗都通过才值得继续验证颜色域、锐度与光学，亦不等于硬件直出。即使两个自有窗均通过，工作目标仍是比较相对 C106 的实际收益。
- **权限/风险**：只用自建窗、公开 API 和既有局部观察方式，不新申请录屏、系统或硬件权限，不常驻；优先级低于已在做的光学与动态开销比较。


## LX-05｜未获执行许可：独立验证像素均匀度层对刘海亮差的贡献

**状态更新（12 月 22 日）。** 原任务归档，撤回相机对照。Stillcolor 所记录的可见作用是外围亮度处理。本机已复核布尔开关可恢复，尚未取得可读写 WPC 系数或调整 BCAL 分区电流的入口。以下保留原提案。[实机结果](evidence/local/2026-12-22-bcal/wpc-switch.md)

- **证据**：[实机 WPC 只读结果与模拟](evidence/local/2026-12-20-bcal/pza-uniformity.md)指向一个已标有效、运行对象边长 64 的像素校正层，未读出网格原值。其配置与 BCAL 的 56×36 背光电流偏移分开。[Stillcolor 源码](https://github.com/aiaf/Stillcolor/blob/d50a59f/Stillcolor/Stillcolor.swift#L74-L95)有第三方应用的内屏布尔开关，但目标机实际能不能安全启用、恢复均未验证。
- **问题**：关闭该**像素层**后，刘海附近的固定灰阶左右输出是否改变或变得均匀？不能用它回答是否已停用 BCAL；即使效果显著，也不等同于 BCAL 无贡献。
- **方法（仅另行授权、且有正常可读回与恢复路径后）**：保留并确认原值；同一参考模式、亮度、遮罩/窗口层级、热状态与曝光下比较原状、候选状态、恢复原状。至少保留白场与中灰的同位置有符号差和绝对差；若能同步获得正常背光诊断，只作辅助，不当独立逐区电流。活跃状态不允许或正常恢复未明确时，不继续，禁止提权、改权限、重载固件和未知试写。
- **判读**：读回变化且光学回到基线的往返结果才能支持该候选实现为可逆；无光学变化最多说明此组条件未见贡献或改变未生效，不否定其他灰阶或 BCAL。无恢复基线时结果不能用于因果解释。 若有同一光学尺度的原始左右数据，同时保留两边各自的响应及参考区：设变化为 δ左、δ右（对数百分点），左右差变化是 δ左−δ右，两边共同变化是 (δ左+δ右)/2。两边若均增 1%，左右差会为零，但不能写成像素层没有改变出光；若所有位置共同变化，先排查曝光、整屏亮度或 HDR 状态。只有 ROI 特有且恢复的差异才支持当前像素层具空间贡献。任何读回、光学变化和原状恢复都必须分开报告。**未排期、未下发设备操作**，低于现有无写实拍。

## LX-06｜先只读：内屏自定义预设是否显示「打开局部调暗」

- **证据**：[Apple 的 macOS 27 中文帮助](https://support.apple.com/zh-cn/guide/mac-help/mchl50ecf3c4/27/mac/27)把区域亮度与 HDR 分列；[版本对照](evidence/apple-reference-mode-backlight-policy.md#0710-更正macos-27-官方帮助明确把局部调暗与-hdr-分列)解释 macOS 26 帮助为何有歧义。帮助页面覆盖多种显示器，未逐项声明 Mac16,1 可用。
- **第一阶段，只有本地 Codex 接手且用户同意时**：在内置显示屏所选的「显示器 → 预置 → 自定义预置 → 添加」面板看是否出现这一项、是否可编辑、有无默认提示及是否与 HDR 同时显示。只记录机型、系统构建、选中的是内屏、预设表单的文字与选项状态；不点复选框、不保存、不切换、不上传带私人内容的截图。没有该复选框不解释为固件不支持。
- **第二阶段，未获许可，不安排**：若正常界面确有可编辑项，先提交另行授权方案。只有所有其他预设值可匹配、原预设可回退时才值得 A/B。先用同码值 ROI 的不同邻域比较动态响应，再看像素灰阶左右差；即使动态响应变化，也不表示 BCAL 原表已停用。不要改私有框架、面板数据、启动设置或现用补偿工具。
- **状态：只读核对完成，不再派发本机检查。** Mac16,1 / J604、27.4（26D5036g）返回 `CustomPresetGlobalBacklight=false`，与同版本预置编辑器两切片的显示条件对照，正常界面会跳过 Local Dimming 控件。11 个有效预置无一请求全局背光，0 个读取失败。Codex 看到了「自定义预置」入口，未直接读到添加表单，未新建、保存或切换预置。[实机与代码证据（固定版本）](https://github.com/nateafish/apple-display-uniformity-research/blob/7946fa5b74917b19cd6cd14e2eb372adf39c9872/evidence/local/2026-12-21-bcal/pza-presets.md)。第二阶段不适用于当前机型和构建；不推断动态调光或 BCAL 的硬件状态。只有报告能力变化或正式说明针对该内屏时才重开。

## LX-07｜软件画质优先：C109 的 SDR/EDR 衰减一致性

- **证据**：[本机 C109 精度与合成审查](evidence/c109-software-precision-and-composition.md)；[Apple Tech Talk 10023](https://developer.apple.com/videos/play/tech-talks/10023/?time=663) 明确说明 Pro Display XDR 的 HDR 路径在 EDR 空间完成合成；[Apple EDR headroom API](https://developer.apple.com/documentation/metal/determining-support-for-edr-values)；[Apple 现行校准/色阶测试](https://support.apple.com/en-au/105101)。C109 将目标 g 变为 Alpha=1−g^(1/2.2)，这是经验映射，不是已确认跨色域、HDR 的恒等光学增益。实际最大模型衰减 21.43%，Alpha 最大 10.384%；理想编码域 gamma 2.2 与线性域分别有 21.43% 和 10.38% 衰减，因此差别可能远大于量化误差。不是 M4 实测。
- **具体问题**：开启 HDR/EDR 内容时，C109 对相同 SDR 白及中灰的实际衰减是否改变，HDR 高光是否出现明显压缩或异常色阶？在这之前不改变遮罩 alpha、dither 或默认色彩空间。
- **方法**（仅当 Nathan 和本地 Codex 觉得值得执行）：优先已有自有 Metal/AVFoundation 测试窗口或 Apple 官方带正确色彩标记的 SDR/HDR 测试图；在固定亮度、参考模式、同一物理位置和相同场景下各做遮罩开/关对照。记录公开 NSScreen 的 current/potential EDR headroom（作为场景元数据，不等于位深），比较相同刺激的光学 on/off 比值，以及 SDR 与 HDR 两种内容中共同 SDR 刺激、灰阶阶梯和高光是否保留。使用固定曝光且不饱和的相机或色度计，避免把截图或 headroom 数值当作真实光强；若无需精确测量，先观察官方 ramp 有无明显色带及异常高光。不要改变 Profile，保留原应用可随时恢复的状态。本轮不安排实际设备运行。
- **判读**：相同场景 on/off 比值可估计真实整体光学衰减；若不同动态范围对照明显不同，说明按显示模式/EDR 条件选择校准图可能有收益，但不能仅据光学结果确定 WindowServer 的数学混合域，局部调光与面板响应也会改变结果。若比值与渐变稳定，维持现行软件，不因为它是 Gamma 映射而重写。若头部余量变化但光学比值无变，不能单独判定降位深；21 步测试不足以验证有效 10 位，另需足够细的自有高精度梯度和对照。
- **权限/风险**：仅公共自有内容绘制、常规播放、现有遮罩开关及正常测量，无屏幕捕获、驱动调用、系统权限或硬件数据写入；用户可决定时机。优先级高于省静态纹理存储；不影响 PZA 研究继续。

## LX-08｜当前最高优先：遮罩延迟究竟来自直送丢失还是合成负担

- **新证据**：[Apple Metal Performance HUD 官方讲解](https://developer.apple.com/videos/play/tech-talks/110339/) 明确重叠图层可能引入额外呈现缓冲；[Apple 对 Present Delay 的定义](https://developer.apple.com/documentation/xcode/understanding-metal-performance-hud-metrics) 区分 present 到显示与帧间隔、GPU 耗时。macOS 27 新增 [metalperftrace](https://developer.apple.com/videos/play/wwdc2026/388/?time=189) 支持事后读取性能轨迹，不需要当场显示 HUD，适合避免诊断叠层干扰。官方 overview 示例包括帧间隔、CPU begin-to-present、GPU 时间和 nextDrawable wait，尚未确认导出是否含 direct/composited 或 present delay。
- **验证问题**：已有 C103 约 8.3 ms 增量究竟只发生在原本直送的全屏应用，还是普通已合成桌面也同样增加？该区别决定该找保留直送的系统叠层，还是优化合成开销。
- **建议方法**：本地 Codex 在获得当次许可时，沿用现有自建 Metal 性能探针，固定同一显示模式和渲染内容，分别测原本直送的全屏窗口与原本已合成的普通窗口，每个模式做 C109 开/关配对；不改变现用校准精度和面积，不在测量中显示独立 HUD。已有记录优先复用。若工具存在，可仅采明确实验时段的 metalperftrace，过滤到自有探针并本地留存，不采用户其他应用历史；用原有呈现回调或公开 Instruments 补足模式与 present delay。不要把 GPU 时间/帧间隔当作端到端延迟。
- **解释**：若直送→合成始终多一个刷新周期，而已合成→已合成变化接近零，优化重点是恢复独立硬件路径，而非纹理或重绘。若两种模式都多一帧，检查共同合成/排队成本；若延迟与实际 GPU 工作增长同步，才考虑减少每帧读写或格式转换。保留实际刷新间隔和分布，避免只看平均值。若只发现工具不提供所需指标，不做漫无目的日志采集。
- **15:37 补充：在同一次既有探针中区分调度与呈现，不另起重复测试。** [外部 M2 Max 探针源码](https://github.com/rrva/metal-display-link-pacing/blob/51c1c0ee03f005923825562a54bfed85a4baa644/Sources/PacingRepro/main.swift#L175-L188) 对每个 drawable 已有 callback、预测呈现、实际呈现时间，但其公开汇总只给独立中位数。C103 的已存研究摘要仅有回调到呈现及帧率/功耗，未证明逐帧字段在原始日志中保留。本地 Codex 优先复用既有原始日志，缺字段时只在下一次获准的 LX-08 测量补齐，不为字段缺失重复整套实验。若使用 CAMetalDisplayLink，按 drawable ID 记录 C（回调）、E（[targetPresentationTimestamp](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/update/targetpresentationtimestamp)，预测呈现）、S（应用提交）、G（[gpuEndTime](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpuendtime)，应用自身 GPU 完成）、P（[presentedTime](https://developer.apple.com/documentation/metal/mtldrawable/presentedtime)，非光学）；有独立 producer 时另记实际内容版本或自有输入事件时间，不能用 C 替代。不要将 targetTimestamp（提交期限）与 E 混淆。窗口内开关遮罩配对计算逐帧 E−C、P−E、P−G 及其分布、掉帧率，并对齐真实刷新间隔；不要用两个汇总中位数相减代替逐帧差。E−C 增长可能只是回调提前，也可能代表预计呈现真的推迟，须结合内容年龄及其他字段；P−E 为零不能单独排除延迟，P−G 包含排队及后续工作但不能直接归因 WindowServer。外部 60Hz 示例开关窗口模式的 E−C 中位数均 49.8ms，P−C 为 66.5/49.8ms；120Hz 两个指标的中位数均 41.5ms，证明分开记录有必要而非 M4 遮罩效果。若普通窗口同内容输入/呈现分布无稳定完整一帧增量，按 Nathan 14:19 指示不为日常办公重构遮罩；全屏直送优化仍独立保留。
- **16:10 补充：桌面延迟测试须控制启动环境、输入状态和观测工具。** [Peeknext 开发者的实际键入实验](https://peeknext.com/research/investigating-macos-latency/) 在同一 Qt 测试窗中，60Hz 普通启动 P95 37.742ms、Terminal 直接启动 20.500ms；100Hz 分别 31.182/20.623ms。M4 Air 26.6.1 的 BBEdit/Xcode 等亦有类似差；作者用 Keypress（200次/轮），未定位机制。12 月 26 日核对其 [实际 C 源码](https://github.com/peeknext/keypress/blob/main/keypress.c#L186-L236) 及 [计时循环](https://github.com/peeknext/keypress/blob/main/keypress.c#L332-L409)：合成键入后用 `CGDisplayCreateImageForRect` 轮询截屏像素，以首次达到变化阈值为计时结果；不是实际面板出光，也不能据此确认漏掉一个物理刷新。上述数字只用于提示控制启动环境，不作为 C109 的光学延迟估计。若现有不录屏同进程 LX-08 无法解释用户实际感受，才考虑 [Frameprobe](https://github.com/frameprobe/frameprobe) 的同钟 HID 与光电二极管正控；相同物理位置、固定亮度、双方向过渡、遮罩开关交错，逐次以各自亮度变化的相对阈值比较（遮罩降低绝对亮度，不能共用固定绝对阈值），同时检查波形、上升时间与漏检。该项目已公开的测量不是目标 M4 实证；不新增采购或实机操作。M2 Pro 100Hz 的物理鼠标移动与静止也对应不同延迟，不能归因遮罩。故 LX-08 的同类窗口 A/B 固定同一进程和启动方式、输入设备/状态、空闲时长及刷新状态，尽量在同一进程中交替开关，分别记录从空闲首帧与连续交互的分布；不把启动方式当优化产品的可靠手段，不需要尝试系统权限变更。[zgx 2026-10-27 对照](https://github.com/zeronsh/zgx/blob/main/docs/benchmarking.md#frame-pacing-a-capture-changes-it) 同构应用在 M5 120Hz 用 ScreenCaptureKit 捕获时 CAMetalLayer 跳帧中位6.18%，无捕获0.08%（各3次启动）；M1 Max 的 tiles 为12.19%/0.16%（各6次）。这支持不用录屏或 HUD 作为主测量，不能用捕获下的数值替代未捕获的普通工作。已有日志如有捕获、跨启动或输入状态未记录，只标明限制，不为此追加整套实验。
- **17:38 新增条件性画质验收，不单独启动实验**：如果以后发现真正可用的局部刷新/滚动复用候选，现有 LX-08 对照应将两个等亮标记分别移入、移出固定强补偿区域，并放置不动的参考标记。检查移动后按目标物理位置衰减、没有残影和旧位置增益，再比较原有时延/功耗指标。[DXGI Present1](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/dxgi-1-2-presentation-improvements) 是前一帧滚动矩形复用的成熟例子，但不证明 macOS 使用同一实现。离线七点验证：g=[1,1,0.9,0.9,0.9,1,1]，原亮标记位置1、4（零起点），向右移动一格后先移动再乘 g 得0.9、1.0；移动已校正像素得1.0、0.9。均匀 LUT 的空间平移不改变此关系，位置相关增益则不交换。故只刷新正确变化位置或先更新未校正画面再乘图都可正确；不能由此归因 BetterDisplay 卡顿或 C109 已有问题。没有实际候选时不要重复滚动试验。
- **边界**：`CAMetalDisplayLink.preferredFrameLatency` 只控制自有应用的帧预算，系统可提高实际延迟，不是全局 WindowServer 开关；不修改 SIP、驱动/固件、显示设置或用户日常应用。现未执行测试，也没有证明 C109 延迟能降低。
