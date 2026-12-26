# 本机实验结果

按上下游查证据见 [研究总图](RESEARCH_MAP.md)，复跑入口见 [验证记录](validation.md)。本页按时间索引已完成的本机实验和相关发行包核对。Dot 的待验证问题见 [LOCAL_EXPERIMENTS.md](LOCAL_EXPERIMENTS.md)。

## 2026-12-26 · J604 · macOS 27.4（26D5036l）

[J604 唤醒时的模式选择与背光控制字](evidence/local/2026-12-26-bcal/bcal-stream-phases.md) · 三处次接口表项均恒返零，排除了先经 `0x290fa4` 切模式再开时序。另两处目标模式请求晚于背光启用调用。主机 `A018` 只能请求既存目标，`A017` 对应空方法。

[两个 ADCL 解析对象，哪一个会收到 BCAL](evidence/local/2026-12-26-bcal/bcal-parser-identity.md) · 管线同时构造了两个解析对象，逐屏、属性重读和厂商两处记录分派的实参都来自 `+0x158`。未见 `+0x1c0` 可选备用校准。

[BLM 的间接写入和另一份 2016 区缓冲](evidence/local/2026-12-26-bcal/bcal-indirect-stores.md) · 此前 310 处间接存储和 43 处首参数变址已分类。另一份 2016 区数组按每区 8 字节累加，单独清它不会改动原表。

[块 47 接收时能改变选择的运行状态](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md) · 接收器 56 处读取中 4 处来自 BLM。固定行列和来包后，仅活动标志能改变接收判断。活动时会先清软件有效位再拒绝，缺少同步停用和恢复。

[块 47 的登记、缓冲区和撤销条件](evidence/local/2026-12-26-bcal/bcal-manager-slots.md) · 按块分配和释放缓冲区的实现只对应 158、160、161 的直接构造点。块 47 仅登记操作 1，已定位的摘除会清空整条链。

[系统类型 2 会改变二维背光模式，块 47 仍有接收路径](evidence/local/2026-12-26-bcal/bcal-system-type.md) · 自动识别和显式选择的类型 2 对二维背光不同。保留 BLM 的分支仍登记块 47，且会改变 LTM 资源和控制器启动。

[启动解析器剩余 33 处调用的参数来源](evidence/local/2026-12-26-bcal/bcal-boot-keys.md) · 304 个直接调用点中，原来未定的 33 处已对上来源。属性 301 筛选主机一侧的 BCAL，DCP 仍能接收。

[ADCL 解析成功时，背光可能仍用默认值](evidence/local/2026-12-26-bcal/bcal-adcl-result.md) · 整包返回值由九项延后检查合并。资源 7 另看面板类型和 BLM 对象，属性重读可以延后或合并刷新。

[RTKit 分开重放的两组参数写到哪里](evidence/local/2026-12-26-bcal/bcal-rtk-tunables.md) · 内屏两组启动表各有 3、36 条记录。两组能分别重放，默认写入窗口和 LEC 分开。

[J604 的通用行表为何不能充当另一份内屏校准](evidence/local/2026-12-26-bcal/bcal-display-roles.md) · iBoot 内屏描述符 `role=0x01000000`。两份外接描述符会绕过 BLM 构造。角色稳定时，44 行通用时序需满足的条件和正常创建 BLM 相冲突。

[退出用户校准时清理的请求和可切换的背光曲线](evidence/local/2026-12-26-bcal/bcal-user-exit.md) · 用户校准退出后的 D106 删除加载请求。可切换的两点备用表归 WPC，三组 17 点写到 `0x900508`。主机复位先走 EAN 擦除，已排除该试验。

[参考预设在 LED 上电时改变两个输入](evidence/local/2026-12-26-bcal/bcal-preset-led.md) · 块 62 和 EAN 同用一字节。LED 上电按它选择两个计算条件，已追到一个标量修正和曲线，后续 BLM 仍可按原有效位重装。

[关屏再开会保留哪份校准](evidence/local/2026-12-26-bcal/bcal-lifetimes.md) · 请求 2、资源 7、BCAL 的状态分属三层。29 处 BLM 获取点里，时序开关不重建背光模块。正常关电会预先登记分区重装。

[跳过整份 ADCL 还会影响光场重建](evidence/local/2026-12-26-bcal/bcal-psf-fallback.md) · 资源 6 可先为 BRC 写入 2560 项，目标 5 计算 2016 项的提交长度。跳过全部逐屏来源会同时影响光场系数。

[iBoot 允许 ADCL 回退时仍能把原包交给 DCP](evidence/local/2026-12-26-bcal/bcal-iboot-adcl.md) · `ADCL` 在八项描述符中独有回退许可。面板比对的回退保留原载荷，资源 7 仍可送出。`load-status` 与回退列表的顺序和长度不同。

[同一份校准包在 DCP 和主机上会处理哪些记录](evidence/local/2026-12-26-bcal/bcal-adcl-dispatch.md) · 两端识别同一批 47 种标签。主机查全量标志的 8 种和 DCP 查的 25 种没有重叠。DCP 的非全量路径仍可提交 BCAL、PSFA 和 PSFM。

[休眠恢复时谁请求原厂校准，哪些请求会重送 BCAL](evidence/local/2026-12-26-bcal/bcal-hibernate.md) · 休眠恢复状态 2 可触发主机请求。J604 默认按 FDR、系统文件、EAN 的顺序取数。两处提示共用文案，三路走同一 BCAL 条件。普通请求本身不会强制提交。

[两组留空、清有效位和重新初始化 BLM 的区别](evidence/local/2026-12-26-bcal/bcal-validity-writers.md) · 块 47 成功必置有效，两组同时留空会被拒绝。另核 1,834 处存储与 39 处批量操作，已定位的整段复位只在冷初始化。

[厂商包先到，逐屏 BCAL 还能接管背光吗](evidence/local/2026-12-26-bcal/bcal-vendor-replay.md) · 同一资源批中 13 先于 7，厂商索引可触发缓存重配。厂商包没有 BCAL 也能再次使用本屏已接收的 BCAL。

[ADCL 提交后的跳过条件还用于识别 OLED 设备](evidence/local/2026-12-26-bcal/bcal-panel-predicate.md) · 这个条件同时用于 OLED 设备的缩放检查。J604 两套目标表的低位初值均为零，跳过当次刷新也不会撤回已提交的 BCAL。

[块 47 的登记顺序与同号处理器](evidence/local/2026-12-26-bcal/bcal-registration.md) · 114 处直接登记对应 109 种块号，只有 13、14、123 多次构造。块 47 唯一的设置处理器由 BLM 登记。管理器为空会跳过同段 15 个背光块。

[iBoot 首次上电、校准交付和时序启用](evidence/local/2026-12-26-bcal/bcal-boot-order.md) · 首屏模板先请求供电，之后才有条件发资源 7。初始化把显示控制器状态置 1，同时允许 BLM 活动位为 0。背光能先写 `13860`，在设模式前再接收原 BCAL 并重配。DCP 推迟启动仍可重试同一首屏。已组装标志会让两处调用跳过整批资源。

[BCAL 整块回退、行组配置与 LEC 取表](evidence/local/2026-12-26-bcal/lec-axis-consumer.md) · 在本屏的 36 行时序下，原表与默认分支可给 Mapper 相同的五个行组参数字。默认分支改用 `13860`，统计跳过原样本。13 份内建显示配置中只有 `604` 带二维背光项。33 处直接清零中只有冷初始化覆盖 BCAL 有效字节。未找到保留局部调光的正常切换方式，也未见 M3 根据 `0x6b44c8` 选择电流表。

[S3～S6 的样本来源、轴配置与补零位置](evidence/local/2026-12-26-bcal/pza-sample-source.md) · 原 A=4 时，打包器先写每区两个有效字，再填第三字。两套 J604 几何参数共用容量 2800。核对 162 字配置区和唤醒时第二次模块遍历，未见另选零样本的入口。统计和打包仍取同一组原码。

[RXTK v1 的记录来源与通用单字写入](evidence/local/2026-12-26-bcal/pza-legacy-writers.md) · 本机加载器和 DCP 的正常 RXTK 解析路径都输出内部版本 2。旧版分槽容纳每组六点、五间隔。通用单字写入另有两处 PCC2DLed 构造，已解析的写入均与 PZA 电流表分开。

[从电流表地址反查第二写入者](evidence/local/2026-12-26-bcal/pza-write-window.md) · 按实写区间核对 PZA 相邻表、固定配置、SFM、BLM M3 行反馈和批量填充，未找到单独覆盖电流表的原厂写入入口。

[S3～S6 写表前的回调与配置分派](evidence/local/2026-12-26-bcal/pza-writer-dispatch.md) · S1/S2 写完后的回调只拿到已写出的偏移和值。随后打包器从原背光对象重读 A。唤醒创建的时序写入对象仍使用原流，完整配置的另一静态方法项直接返回。已定位的两条正常路径共用原背光对象、配置流和打包器，未找到独立的电流组补零输入。

## 2026-12-24 · J604 · macOS 27.4（26D5036l）

[背光 SPI 的连接器与屏侧接收器](evidence/local/2026-12-24-bcal/j604-board-spi-connector.md) · 旧款 A2485 板图把背光 SPI 和同步线接到背光排线，把 TCON SPI 接到 eDP 排线。A3112 原厂图定位了背光接头，公开同代屏侧照片仍无法辨认接收芯片或走线。复核了后续辨认长包所需的 Mapper 包头和既有包长。

[公开 LEC 逆向资料与 `0x6b4010` 位域核对](evidence/local/2026-12-24-bcal/lec-public-defs-and-bitfield.md) · Asahi／`m1n1`／`aurora-silicon` 及公开专利（US20190005898A1、US12548528B2）均无 `0x6b8800` 取表时点或 `0x6b4010` 旁路位定义。整理出 J604 `0x6b4010` 完整逐位表：第 2～5 位绑定同一 BCAL 有效标志，第 8～9 位仅留在掩码 `0x1117bc` 内且从未置位，无已知独立 S3～S6 旁路位。

[LEC 完成状态与诊断读回收口](evidence/local/2026-12-24-bcal/lec-completion-receipts.md) · 静态核对 BLM M3 向量 84 及邻近 9 个完成向量、`0x406b4010..0x406b4080` 与 `0x406b8000..0x406dffff` 读取、7 处 M3→DCP IPC、DCP 3 处 `0x6b8800` 常量与全部 15 项 BLM 块登记。均无绑定到作业的选表或锁存回执，现有诊断读回线收口。

[Power Trace 的两个软件事件缓冲](evidence/local/2026-12-24-bcal/powertrace-records.md) · 块 134 读取 DCP 事件环，块 135 读取 AP 事件环。主机按软件事件号、线程和通用参数解码，已核对的生产者没有交付 LEC 取表或锁存回执。

[背光更新时的 LEC 读回](evidence/local/2026-12-24-bcal/lec-runtime-observation.md) · 块 47 没有读回登记。原模式实读块 64 返回 `0xe00002e2`，同进程块 63 读取成功。左右亮块切换期间两侧均见 LTS 时间戳更新，正常诊断仍未交付目标寄存器值。

[管线模式与 LEC 作业](evidence/local/2026-12-24-bcal/run-mode-h-bypass.md) · 列出可见的管线转换键、PCC 模式和六类 LEC 作业。已追到的原厂模式转换没有提供独立的 H 旁路。硬件取表行为仍待查。

[S3～S6 独立写出条件](evidence/local/2026-12-24-bcal/s3-s6-isolated-entry.md) · 完整配置和唤醒静态重装共用接收器保存的 A 点数。正常路径中未发现只影响 `0x2c9834` 的另一个输入，清 A 会影响整屏统计和轴配置。

[停用与恢复往返协议](evidence/local/2026-12-24-bcal/roundtrip-protocol.md) · 固定两个区域的左右亮块。离线判定工具要求原表、停用、恢复各有硬件采用记录，并在同一批次验证对应区域的电流、PWM 与参数保留。当前可复核自测和几何，仍缺真实逐区双量读回。

[背光 SPI 的片选和 DP855 的接收边界](evidence/local/2026-12-24-bcal/bcon-receiver-boundary.md) · 暂存设备树的 DP855 在主机 `spi4` 下，DCP 的 `twod-backlight/spi-cs` 另由显示固件处理。两份 DP855 对照的接收中断均交付定长短请求，`0x3c` 命中是寄存器偏移。4032 字节对应的接收芯片与区码格式仍待定。

[背光电流统计与实际发送帧](evidence/local/2026-12-24-bcal/current-report-spi.md) · `current_ma` 来自 LEC 统计作业的分区码，最终缩放读取由板级 BLAH 分组数决定的系数。Mapper 出图经单独的 SPI 描述符发送 4032 字节的逐区载荷。硬件电流表选用、载荷中电流与 PWM 的位域仍待核。

[BCAL 两组空间校准与实拍](evidence/local/2026-12-24-bcal/axis-optical.md) · 复查当前暂存 DCP 和匹配本屏的逐屏缓存，S1/S2 与 S3～S6 同块交错存放，打包后分写两个窗口。刘海下方的镜像不对称在两组都存在，原码方向相反。S1/S2 的物理量仍待核，白场留出验证也未显示电流组在两次拍摄中都占优。

## 2026-12-24 · 25G83 公开发行包

[J604、J614 与 J616 的板级校准对照](evidence/j604-25g83-board-calibration-comparison.md) · J604 和两个 J614 变体由发布清单指向不同文件，IM4P 内容逐字节相同。三者共用的 ADCL 只有 BLAH、BLSP、BLTS。J604 的 `displaycalibration` 目录项只有这一份板级资产。逐屏 ADCL 和两条整包加载路径需单独验证。

## 2026-12-23 · J604 · macOS 27.4（26D5036g）

[J604 25G83 块 46 缺席时的整包解析](evidence/local/2026-12-23-bcal/j604-25g83-bcal-registration.md) · 启动时管线创建共享块管理器，BLM 成组登记块 46 和其他块。缺少 46 的设置回调时，BCAL 报错，整包循环仍处理后续有效块。未找到只调节该回调登记的原厂条件。

[25G83 用户态加载器来源与两路共用的块 46 设置](evidence/local/2026-12-23-bcal/j604-25g83-loader-block46.md) · 公开安装器及其安装文件目录没有单列加载器。两路整包进入同一设置回调，按块号及处理器登记选择块 46。CalibrationCapture 相关代码生成采集字典，未见在交付中跳过块 46 的分支。

[25G83 主机端的 Expert 绑定和 FDR 通知](evidence/local/2026-12-23-bcal/j604-25g83-adcl-host.md) · 同版 J604 主机内核缓存确认 AppleDCP 的 Expert 绑定、短电源 RPC 及显示驱动的 FDR 启动标志。未找到属性键的内核字面引用，真实发布者和唤醒重发需同版用户态或运行记录。资源 7 独立于主机侧属性写入。

[25G83 的 ADCL 属性写入与重读通知](evidence/local/2026-12-23-bcal/j604-25g83-adcl-notification.md) · 同版 DCP 处理属性变化通知，在显示对象已建立且键为 display-data-adcl 时重读整包。写入者到 DCP 的实际运行记录仍缺，首次资源和这条通知均未见独立绕过 BCAL 的参数。

[25G83 iBoot 的 ADCL 选择与 J604 原厂板级包](evidence/local/2026-12-23-bcal/j604-25g83-boot-calibration.md) · 同版 iBoot 用面板标识选资源 7 的整包 ADCL。原厂 J604 dven 不含 BCAL 或 VEND。DCP 的厂商索引选择整个匹配段，另一路属性重读仍可重新提交块 46。

[J604 25G83 首帧的背光计算与块 46 的输入](evidence/local/2026-12-23-bcal/j604-25g83-first-swap.md) · A407 的可选计算会读 BCAL 有效位，Aurora 启动空白和首帧的请求跳过该分支。块 46 由资源 7、属性重读和厂商段的共同解析器提交。ADCLLoadAll 与 ModeBlm 的同版实现未提供单独选择默认 BCAL 的条件。

[J604 的 25G83 BCAL 块号与重配调用链](evidence/local/2026-12-23-bcal/j604-25g83-bcal.md) · 同版公开固件静态核对。BCAL 在 25G83 交给块 46，27.4 的块 47 不能用于辨认同版日志。A473 可以进入读取有效位的上电配置并从缓存重打包，Aurora 首次激活未发送 A473。A457 的已解析路径不进入基本配置。

[Aurora 的 J604 启动时间标记与 DCP 诊断](evidence/local/2026-12-23-bcal/aurora-j604-diagnostics.md) · A457 后的初始化完成、PMP 确认与首帧后的 KMS 完成有主机日志标记。M4 状态文件只有阶段标记和计数，RTKit OSLOG 处理器只确认通知，均无块 47、背光配置标量或局部调光状态。

[Aurora 的 J604 启动日志与首次供电](evidence/local/2026-12-23-bcal/aurora-j604-first-power.md) · 公开记录确认保留启动画面并注册背光接口。A401/A457 无输入，PMP 只传电源请求，初始画面无亮度更新。KMS 首次激活和已熄屏后的 A473 加电走不同路径，公开记录仍无 BCAL 或局部调光读回。

[Aurora 接管 J604 内屏时的 DCP 和背光状态](evidence/local/2026-12-23-bcal/aurora-j604-handoff.md) · 公开源码对照。M4 内屏路径要求 DCP 已运行，随后建立新的 RTKit 和显示会话、请求显示供电并提交首帧。亮度更新传一个 nits 标量。未取得 BCAL 分支和局部调光状态的读回。

[J604 的默认背光写出与 Aurora 内屏驱动对照](evidence/local/2026-12-23-bcal/j604-default-aurora.md) · 两个基本配置调用者都未提供独立默认参数。Aurora 有同机型 DCP 驱动内屏的实机报告，专用内屏路径见上一条。

[第 9 号 LAC 资源后的控制字回调](evidence/local/2026-12-23-bcal/lac-control-word-observer.md) · 启动资源更新受一次处理标志和整包 ADCL 状态限制。完整控制字只交给主配置流的可选回调，初始化为空，未找到正常安装者或主机读回。

[DCP 帧记录从哪些寄存器取数](evidence/local/2026-12-23-bcal/frame-info-source.md) · 闭合了 160 字节帧记录的寄存器采集、DCP 缓冲和上传路径。已识别的读取范围不含 BCAL 控制字、标量或电流表。LAC 配置更新另有一次完整控制字读回，可选回调的正常安装及输出仍待确认。

[11:15 启动再次验证了匹配内屏的 ADCL](evidence/local/2026-12-23-bcal/boot-adcl-1115.md) · 新启动约 20 秒后，主机加载器再次验证了对应内屏的 ADCL。仍缺 BCAL 交付、硬件采用和 13860／20646 的读回。

[第 47 号块提交前的分派条件](evidence/local/2026-12-23-bcal/bcal-block47-dispatch.md) · 合法 BCAL 固定交给第 47 号块。DCP 分派不读 ADCLLoadAll，ModeBlm 分支也不改变这项登记。厂商包与整包 ADCL 共用提交回调，整包状态另用于 LAC 更新。未发现单独关闭 BCAL 的正常入口。

[BCAL 有效位在首次配置和唤醒时的取值](evidence/local/2026-12-23-bcal/bcal-validity-default.md) · 块 47 接收成功后置位，首次配置和唤醒都读同一对象。属性缺失时不会撤销已装载的 BCAL，厂商包刷新还可复用缓存。尚未找到保留局部调光的正常关闭和恢复入口。

[iBoot 第 7 号资源的回执与 BCAL 读回](evidence/local/2026-12-23-bcal/iboot-adcl-ack.md) · 第 7 号资源映射失败也可走第 31 号请求的成功返回。本次启动仍缺资源交付记录。启动服务的两个读块请求都走能力检查，第 47 号只有接收登记，未找到实机 13860／20646 读数或保留局部调光的 BCAL 停用入口。

[开机后匹配内屏的 ADCL 验证成功](evidence/local/2026-12-23-bcal/boot-adcl-verified.md) · 启动约 15 秒后首次取得加载器对本机内屏 ADCL 的验证回执。未观察到 BCAL 块提交或背光默认态读回。iBoot 的两个无 ADCL 模板按硬件条件加入显示配置，未找到针对本屏的可逆选择入口。

## 2026-12-22 · J604 · macOS 27.4（26D5036g）

[整块 BCAL 默认路径、原厂 UserCal 和同屏 PSF](evidence/local/2026-12-22-bcal/bcal-default-psf.md) · 原厂 UserCal 进入路径会覆盖整套显示属性，未找到可选默认背光且读回恢复的实机入口。解出 PSFA 的三张平面及 PSFM 的两张共享表和逐区块。三张 PSFA 系数表在 72 对镜像区的平均左右差均小于 0.33%，同位置白场实拍为左高 8.94%。系数的驱动基准未确定。

[边缘均匀度开关的实机停用与恢复](evidence/local/2026-12-22-bcal/wpc-switch.md) · 内屏的 uniformity2D 读回为 1 → 0 → 1，独立进程确认已恢复。该结果只记录布尔设置，边缘开关对照归档。重新读取的 LAC 表 2016 项全零，逐屏 BCAL 缓存与面板几何再次匹配。

## 2026-12-21 · J604 · macOS 27.4（26D5036g）

### 独立关闭电流表还有哪些已排查的入口

[属性 99 与常规诊断的记录来源](evidence/local/2026-12-21-bcal/pza-trace-registration.md) · 三个构造器的 195 处直接注册调用均未登记 `registerTraceEnable`，同名的帧信息开关有独立回调。普通诊断的交换记录字段只提供一个数值。原厂的像素背光调制选择已跟到 2DLTM 的标量写入，未找到独立电流表选择。

[电流表和四个控制位的定义检索](evidence/local/2026-12-21-bcal/pza-lec-register-definitions.md) · 核对两地址的流偏移、M3 地址和物理地址字面量，唯一命中由 LCD M3 取第 20 位。`registerTraceEnable` 已追到通用属性分派，未找到 LEC 取表或锁存记录。

[重装后至首个 LEC 作业的配置](evidence/local/2026-12-21-bcal/pza-lec-preflight.md) · 追到 `0x6b42a4` 行组倒数的原厂参数来源。邮箱启用会放行通知处理，未等待逐表采用。M3 快速恢复的邻近写入与相位中断一起执行，仍缺独立电流表旁路。

[重装时电流组补零条件](evidence/local/2026-12-21-bcal/pza-reload-condition.md) · 启动 ADCL 和厂商资产的回调都转交第 47 号块的同一个样本缓冲区。两条重装路径都读原电流轴点数。把双轴点数乘积提高到 6 会改变双轴写出和统计输入。M3 放行后的活动字节不含 LEC 采用回执。

[零偏移输出与板级 BLTS](evidence/local/2026-12-21-bcal/pza-zero-output-contract.md) · 核对了电流字高位的来源，确认填充写出完整零字。板级 J604 BLTS 有独立统计输入，和内建值不同。常规块接收锁只覆盖一次交付，恢复 BCAL 也不会清除 BLTS 覆盖。

[背光统计确认与 J737 正式发行 DCP 对照](evidence/local/2026-12-21-bcal/pza-report-and-writer.md) · 本机的共享确认字归属于背光统计报文。J737 的正常 DCP 使用相同的电流表起点及四个共用有效位。BCAL 解码只交一份连续样本，未找到附件或硬件条件能只关闭电流组。

[唤醒时的 VFTG 写零与 Mapper 作业输入](evidence/local/2026-12-21-bcal/pza-parallel-checkpoint.md) · 并行核对将唤醒后的一笔写零定位到 VFTG 0x194000，并确认正常 Mapper 作业的两个邻近字段来源。补零仍依赖原对象点数。未找到可操作的 S3～S6 独立开关。

[首个 Mapper 相位与空电流轴的来源](evidence/local/2026-12-21-bcal/pza-first-mapper-gate.md) · 追到解除复位后的相位事件和软件状态机。核对三套通用索引及一份逐屏缓存。空电流轴来自 v1 的离线对照，本机未发现可选的原厂空表，硬件取表时点仍未知。

[重装完成到 M3 解除复位的邮箱配置](evidence/local/2026-12-21-bcal/pza-prelaunch-mailbox.md) · 分区表附近的 0x6b7fcc、0x6b7fec 是邮箱中断掩码，M3 的初始化通知异步入队。若 LEC 在解除复位或首次作业采用电流表，要在进入模式 2 前应用独立选择。尚未确认硬件取表信号。

[J604 背光作业的停用与唤醒时机](evidence/local/2026-12-21-bcal/pza-lec-switch-timing.md) · 设备树的 PCCU 通往整屏亮度换算。LEC 与 SPI 各有软件忙状态，DCP 的停用握手可以超时，唤醒可在主机通知前重装并启用 M3。记录了三种可能取表方式各自的切换时机，未找到实机旁路位。

[LEC 提交与帧时序通知](evidence/local/2026-12-21-bcal/pza-lec-frame-event.md) · 补齐 LEC 完成中断的使能路径。M3 帧通知经 DCP 更新 VFTG，未提供 PZA 取表状态。电流打包与统计解码使用同一组低 13 位，输入高三位无法独立保留原统计偏移。

[同版 J604 普通与恢复固件](evidence/local/2026-12-21-bcal/pza-lec-firmware-compare.md) · 26D5036g 两种 DCP 的背光 M3 装载内容与 BCAL 的关键控制、打包片段相同。三个 T8132 背光程序都用 0x6b4060 的低两位选择 LTS 统计缓存，未找到 PZA 独立取表条件。

[LEC 完成中断和 PCC 稳定阈值](evidence/local/2026-12-21-bcal/pza-lec-completion.md) · Mapper 与 LTS 共用作业完成通知，各自读不同的输出缓冲区。两个 PCC 稳定阈值写到同一个独立流偏移。三者均未提供电流表采用状态或独立选表入口。

[Mapper 出图作业的行串扰反馈](evidence/local/2026-12-21-bcal/pza-mapper-row-feedback.md) · 正常出图前的可选分支逐行写独立的反馈区域，关闭分支仍提交同一个 LEC 作业。同为 T8132 的 iPad 对照中该函数直接返回。未找到 PZA 电流组的独立选择。

[LEC 的两位作业参数](evidence/local/2026-12-21-bcal/pza-lec-job-field.md) · 四份不同的背光程序中，Mapper 正常出图和 LTS 统计写 0，AH 统计写 1。已知的非零输入属于独立统计作业，未找到能让正常出图单独跳过 S3～S6 的分支。

[运行模式与寄存器流的队列](evidence/local/2026-12-21-bcal/pza-register-stream-mode.md) · 三处队列安装都通往显示管线的运行模式转换。PZA 电流字直接写入映射窗口，和共用标量使用同一个流偏移。优先查 LEC 取表条件。

[DCP 的时序选择与间接写入](evidence/local/2026-12-21-bcal/pza-timing-override.md) · 两套 J604 初始化配置均写入 15 个背光字。时序覆盖分支写其中 9 个，分组可从 20＋16 行切到 24＋12 行。另核对 44 处批量传输调用，第 96 号块的独立缩放值用于行串扰轴。未找到只关闭 S3～S6 的入口。

[主机端的 ADCL 送入路径](evidence/local/2026-12-21-bcal/pza-host-publisher.md) · AP 与 DCP 的 Expert 端点由电源和遥测请求对应。BrightnessControl 的内联属性设置最多 490 字节。iBoot 向 disp0-service 另送整包，加载器通过帧缓冲接口提交第 47 号块。没找到运行时只归零电流组的正常入口。

[启动阶段的 ADCL Provider](evidence/local/2026-12-21-bcal/pza-provider-route.md) · 显示服务从 DCP 内部的 dcpexpert-service 读取 ADCL。dcpexpert-epic 的常规属性通道能写入同一个字典，显示端有整包重读分支。待定位主机上实际发布 ADCL 的组件。

[本机诊断与亮度修正](evidence/local/2026-12-21-bcal/pza-host-observation.md) · 三项追踪入口直接返回不支持。寄存器打印经 A505 转发，匹配的 DCP 方法直接返回。亮度修正向属性 19 传四字节标量，未提供电流组偏移。

[启动参数与厂商分段](evidence/local/2026-12-21-bcal/pza-boot-inputs.md) · 304 个直接启动参数调用或跳转中，271 处可识别固定键。2DIRA 走另一显示模块，LACS 测试针对第 60 号块，厂商分段仍交付整份 BCAL。未找到 S3 至 S6 的独立零偏移输入。

[2020 Pro Display XDR 旁路对照](evidence/local/2026-12-21-bcal/pza-legacy-xdr.md) · 旧外屏的两个分支只改变第 5 位，用于区分是否旁路 3×3。独立背光程序另有分开的控制字节。两项均未能对应到 J604 的第 2 至 5 位。

[内屏统计通道的可见范围](evidence/local/2026-12-21-bcal/pza-readout-scope.md) · 可见背光和睡醒计数，未找到可按名称或编号识别的分区电流或 LEC 采用状态。既有亮块统计和历史相机白场不能为四个位定性。

### 首个 LEC 出图请求与待机保存

[首个 Mapper 作业](evidence/local/2026-12-21-bcal/pza-first-lec.md) · 36 次离线对照均在同一个地址启动作业，均保留预置的 PZA 四位，未读写两组表。待机快照保存行分组和两个缩放量。仍未看到电路首次取用电流表的条件，实机未切换。

[M3 装载、门控和初始化通知](evidence/local/2026-12-21-bcal/pza-power-tail.md) · 两段程序装载与两组表分开。启动字 0x6b4030 第 12 位在等待中断前后切换，初始化完成事件没有表号。

[DP855 短请求与逐帧数据](evidence/local/2026-12-21-bcal/pza-dp855-dispatch.md) · X3090、X3091 的两条大长度候选均从串行存储反向读回。已解出的短请求分派器未提供对应电流表的独立使能。

### 二维温度表、相邻背光数据与跨代控制字

[二维温度表的重装](evidence/local/2026-12-21-bcal/pza-temperature-route.md) · 本机报告二维温度补偿开启。模拟中的属性变化写入独立 18×18 网格及其附属数据，共 344 个字，保留 PZA 重装位和两组表。实机未切换。

[相邻第 54、55、57 号块](evidence/local/2026-12-21-bcal/pza-indirect-inputs.md) · 第 54、55 号块使用独立 LUS 行缓冲，第 57 号块的复制范围止于 PZA 样本之前。这些接收路径未提供 S3 至 S6 的独立补零入口。

[M5 控制字与外接 T8150](evidence/local/2026-12-21-bcal/pza-split-bits.md) · 两份 M5 固件仍用同一个有效值生成第 2 至 5 位。两段 M3 共 22 处直接写入保留这四位。外接 T8150 的 BCAL、BLAH 调用号均比 Mac 少 1，对应描述符的长度分别相同。

### 启动参数与唤醒重装

[启动、唤醒和 SPI 完成通知](evidence/local/2026-12-21-bcal/pza-boot-switch.md) · 通用启动属性晚于首次上电配置。核对 324 个常规属性和较早的背光专用参数，未发现只选择 S3 至 S6 的项。冷启动清固件对象，唤醒仍可重装其缓存中的原表。SPI 两路中断与发送和接收完成定义一致。实机未切换。

### 电流表重装、传输失败和出图前的独立控制

[从寄存器流到 LEC 和 SPI 的处理路径](evidence/local/2026-12-21-bcal/pza-reload.md) · 本机分区表经设备映射逐字写出。13 份 DCP 在重装后都直接清待处理位。11 段背光程序共识别 114 处主控制字读取。本机第 20 位控制 Sloper 相关等待和附加行组选择，未见第 2 至 5 位有同类的独立判断。WDMA 的两处提交用于统计写回。未找到只关闭 S3 至 S6 的实机入口，未调整显示设置。

### 内屏主控制字和外接 XDR 的独立开关

[第 2 至 5 位的来源与 DP865 的分表控制](evidence/local/2026-12-21-bcal/pza-external.md) · 13 份 DCP 中有 4 份逐位生成控制字，4 次移位都用同一个有效标志。其余 9 份用乘加。15 对 PZA 诊断各自汇入同一错误出口。11 段不同背光程序的 86 处主控制字修改都保留这四位。外接 Studio Display XDR 有独立的 PWM 增益和偏移控制，本机系统库与外接固件的 0x220 表号及数组布局一致。J604 匹配 DP855，未找到可保留 20646 和局部调光的电流表开关。内屏未切换。

### 逐区补零的输入和打包后的控制位

[本机补零分支、配置流回调和中断向量](evidence/local/2026-12-21-bcal/pza-switch-paths.md) · 电流组跳过有效字时直接读取第 47 号块里的点数，另一个清零位置会使整个打包器跳过。实机读取了脉宽和 VLED 选项。本机背光 M3 的 11 处主控制字写入均保留第 2 至 5 位。相邻三个地址的 63 处单比特写入对应中断处理。仍未找到仅关闭 S3 至 S6 的可逆入口。没有运行模拟或改变显示设置。

### 单独撤去 2016 区的电流偏移

[逐区补零、唤醒重配与恢复](evidence/local/2026-12-21-bcal/pza-output-filter.md) · 模拟时只让 S3 至 S6 走补零分支，4032 个有效字归零。S1、S2、20646、轴计数和 35 个统计字不变。恢复须真正重写原表。8 份固件的 11 个入口都从同一字段取得全局和逐区点数，未发现独立选择入口。实机未切换。

[待机通知、第 48 号块和主机亮度控制](evidence/local/2026-12-21-bcal/pza-standby.md) · 模拟待机后第 47 号块仍会遭拒。第 48 号块的一组编号用于按行求和，主机的 CompensationTweak 调整整屏倍率。只把 20646 换为 13860 会改变 21 个共用配置字，保留原分区表。

### 内屏自定义预置和局部调暗

[LX-06 的实机能力查询和编辑器代码](evidence/local/2026-12-21-bcal/pza-presets.md) · 本机 CustomPresetGlobalBacklight 为假，两份编辑器代码都跳过局部调暗控件。11 个有效预置均未请求全局背光。窗口读取失败，未直接观察添加表单，未保存或切换预置。

### 打包零偏移后恢复原样本

[同一背光对象连续接收两份 BCAL](evidence/local/2026-12-21-bcal/pza-staging.md) · 在模拟器里先打包零偏移，再在启用前放回原样本，两组表全零，20646、35 个统计字和启用时的 842 次写入保持原值。下一次正常静态配置会恢复原表。没有实机切换。

[两套参数消息和加载时机](evidence/local/2026-12-21-bcal/pza-dispatch.md) · AP 的 A491 和 UPPipe2 的 A119 汇入同一设置函数。第 47 号登记对象只支持整块设置。固件能在上电配置后自行启用背光，尚未找到可安排上述顺序的正常接口。

## 2026-12-20 · J604 · macOS 27.4（26D5036g）

### ModeBlm 会影响哪一路亮度数据

[第 4 路输出与两个校准选项](evidence/local/2026-12-20-bcal/pza-channel.md) · ModeBlm 改变 LED 输出许可和后续一次触发。两种模式都从第 5 路取数据。另两个选项分别影响 97 点曲线和颜色查找表。均未在实机切换。

### 背光参数能否撤销

[中止接口、第 57 号块和六种背光作业](evidence/local/2026-12-20-bcal/pza-jobs.md) · 第 47 号在内的 17 个背光块均未登记中止回调。第 57 号实机读回的 2211 个有效字节与模拟默认值相同。六种作业会选择不同的完成通知，均保留控制字位 2 至 5。没有发出中止请求。

### 启动时谁把 ADCL 交给显示固件

[iBoot 的第 7 号资源](evidence/local/2026-12-20-bcal/pza-boot-resource.md) · J604 的 iBoot 按显示配置选取整包 ADCL，用第 31 号请求送出。模拟中，整包成功后第二次提交会在解析前退出。未找到只替换 BCAL 分区偏移的启动选项，未在实机发送。

### 一份临时样本消除表里的左右差异

[镜像方案和全零方案](evidence/local/2026-12-20-bcal/pza-mirror.md) · 本机固件模拟中，S3 用 1088 个 1 和 928 个 0，其他五项清零。两组表各 1008 对全部左右一致，20646 和三项统计整数保留。全零加第 70 号统计块也能恢复统计输出，但重载原 BCAL 后仍留下额外标志。无实机写入。

### 内屏二维网格的独立开关

[实机的 64×64 网格与第 43 号属性](evidence/local/2026-12-20-bcal/pza-uniformity.md) · 第 20 号块的读取诊断证实 WPC 网格有效，当前对象边长为 64。离线关闭 uniformity2D 会清除 0x900004 的第 5 位，背光 PZA 使用另一个控制字。未在实机切换。

### BLM 诊断和主机配置

[七类诊断消息和六份公开恢复内核](evidence/local/2026-12-20-bcal/pza-mailbox.md) · 诊断请求通向 BCon、Lume 和唤醒应答。三份 mac16g 的 J604 背光初始化写入逐项相同，未命中分区控制或两组表。未向实机发送请求。

### 背光发送前的控制

[第 44、45 号块和发送状态](evidence/local/2026-12-20-bcal/pza-link.md) · 背光基类另有两个块，分别影响传输和同步。模拟中跳过两种统计仍会启动 LEC，未找到选择未经 PZA 修正数据的入口。

### LED 二维增益与 BLM 分区偏移

[2016 个相同增益和两路复制单元](evidence/local/2026-12-20-bcal/pza-led-gain.md) · J604 两套 LED 初始化都向 0x479b00 写 2016 个相同值和 784 个零。模拟里 PCC2DLedAccelOut 改变附加输出，BLM 和 BRC 的上游仍相同。第 24 号块能改裁剪参数，没有改这张表。实机未切换。

### 用户校准工具的两条数据路径

[第 22 号块和 ADCL 加载](evidence/local/2026-12-20-bcal/pza-led-route.md) · 模拟 PCC 模式 3 时，只有旁路正常 LED 处理才写入 2800 个字，目标区与 PZA 分开。加载 ADCL 的短分支仍经第 47 号块，且涉及供电请求。没有在实机调用。

### BCAL 的接收入口与分区数据的发送

[第 47 号块、背光 M3 与 SPI](evidence/local/2026-12-20-bcal/pza-inputs.md) · 15 个背光块中 10 个登记了设置函数。第 47 号接收整份 BCAL，活动检查前先清有效标志。模拟中单相选项改变分包，两种方式的有效数据都是 4032 字节。尚无实机单项开关，未试写。

[统计参数的目标编号更正](evidence/local/2026-12-20-bcal/pza-telemetry.md) · 名称下标 4 对应固件目标编号 5。已改用编号 5 重算单字和整帧对照，未读取运行时系数。

### PZA 实机对照中的遮罩干扰

[固定亮块位置并改变测试窗层级](evidence/local/2026-12-20-bcal/pza-order.md) · 测试窗在遮罩前面时，刘海下方左亮相对右亮的电流统计差为 +0.3797 mA，下部外侧为 −0.0477 mA。在遮罩后面时两处均为正值。原厂配置未切换。

### 关电前的重载标志与 PZA 原表恢复

[重新上电、供应商校准重跑与 ModeBlm](evidence/local/2026-12-20-bcal/pza-power.md) · 关电前的 BLM 分支会请求重新打包。模拟中暂时跳过静态配置会保留该请求，另一路完整配置不依赖请求位。没有在实机关闭背光或 PZA。

### PZA 打包输入和分区电流统计

[分开读取原样本和零表](evidence/local/2026-12-20-bcal/pza-generations.md) · 模拟中两组分区输出全部归零，其余 8696 次写入不变，原样本重打包后恢复。八份固件的 11 处入口均未展示四位独立选择。实机仍缺可逆入口。

[BCAL 对背光统计的影响](evidence/local/2026-12-20-bcal/pza-telemetry.md) · 共享样本提前清零会改变两个系数。固定输入后，144 组整帧对照区分了统计变化和控制位变化。实机汇总读数不能单独验证空间补偿是否停用。

### 背光启动选项与 PZA 独立开关

[启动控制位、亮度补偿与加载器](evidence/local/2026-12-20-bcal/pza-controls.md) · 模拟中 DisableBConBoot 同时改变两段外设初始化。11 项回调的 28 组输入均保留两组 PZA 输出。实机未切换，仍缺只停用分区偏移的可逆入口。

### 背光电流诊断与刘海下方的镜像亮块

[分区读取为何被拒、系统汇总电流与相机对照](evidence/local/2026-12-20-bcal/blm-zone.md) · 本机 BLMAHMode 为 2，模拟复现块 64 的拒绝码。普通权限下通过 IOMFBDiagnose 读取电流汇总和 54 项功率，刘海下方亮块换边的六次配对均为左高 0.498 至 0.507 mA。没有取得 2016 个分区的独立电流，尚不能归因于 BCAL 过补偿。

### 实机 LAC、LAH 与 PZA 控制位

[内屏读回、相机对照与背光微控制器](evidence/local/2026-12-20-bcal/lac-pza.md) · LAC 两次读回共 2016 区全零。LAH 计数随测试窗左右反转，和实拍的空间相似度低于 BCAL 第 3 项。两组 PZA 样本分别移除时位 2 至 5 仍一起置位。内嵌 M3 的 18432 次模拟控制字写回均保留这四位。未找到可逆单项旁路，分区电流读取被系统拒绝。

### PZA 打包后的控制字和分区重载

[分区表写出与旁路对照](evidence/local/2026-12-20-bcal/postpack.md) · 本机报告 enableLAC 和 enableBLMSloper 均开启。模拟中两者分别改位 6 和 20，保留 BCAL 关联的位 2 至 5。LAC 另有一张 2016 项的表。64 组延后配置对照确认跳过更新会保留旧表。未找到可在实机独立关闭并恢复 PZA 的入口。

### 保留整屏参数的分区归零对照

[BCAL 模拟接收与分区打包](evidence/local/2026-12-20-bcal/isolation.md) · 在内存模拟中只让打包函数看到全零偏移，2016 区各改变 3 个字，其余 166 次输出相同，保留 20646 和电流拐点。模拟活动状态下重交整表遭拒，旧样本仍在，有效标志被清零。没有实机试写。

### BCAL 的有效标志与默认配置

[有效字节、配置特征和启动条件](evidence/local/2026-12-20-bcal/status.md) · DispTarget604 两套参数均为 36 × 56。默认与逐屏路径可用同一位置的 13860、20646 和控制字四个位区分。公开属性未见对应快照。整包后的共同条件同时涉及 BRC 和 BLM，未找到只停用 BCAL 的可恢复入口。

### BCAL 的作用方向与开关

[电流工作点、应用状态和可逆配置](evidence/local/2026-12-20-bcal/direction.md) · 三项均优先。S1、S2 走双轴表，S3 至 S6 走四点电流表。S6 的简化加法模型在刘海下方给出左高 8.95%，50 mm 白场实拍为 9.00%。负值解码存在差异，DCP 的汇总计算和硬件打包要分开看。未取得应用回执，未找到可单独关闭并恢复 BCAL 的正常入口。

### 本机逐屏原厂表

[BCAL 和两组相机实测](evidence/local/2026-12-20-bcal/README.md) · 系统 FactoryData 中与内屏匹配的 ADCL 含 56 × 36 区、每区 6 个样本。白场左右差与其中第 3 项在刘海下方 80 对区域的相关为 0.892 和 0.878。去除行列趋势后降至 0.331 和 0.433。当前缺实际应用回执。读取与已存 72 对区域复算用 `python3 -B experiments/factory_bcal.py`。

### 软件补偿

**自建进程可以用普通窗口对另一个自建进程的 SDR 色块施加二维 RGB 衰减。** 在刘海下方的 560 × 336 点测试窗里也跑通了实拍数据生成的弱衰减图。最有用的实现是一个透明窗、三个背景层和三张按叠放顺序修正的蒙版。该实现用到了未公开的 QuartzCore 图层和滤镜，验证范围限于系统合成取样。还没有原生 ABG 自定义入口或新原型的光学复拍。

| 实验 | 观察 | 复现 |
|---|---|---|
| [内屏能力与离屏对照](evidence/local/2026-12-20/README.md#内屏能力与离屏对照) | 内屏清醒时依然报告支持。普通 Gain Map 位图仍表现为叠色 | `experiments/run-local.sh --preflight`、`--offscreen` |
| [LX-01 跨窗背景](evidence/local/2026-12-20/README.md#跨窗背景和锐度) | 排除材质叠色并改用原分辨率后，恒等、单侧和恢复对照通过 | `--own-pair`、`--split` |
| [连续 RGB 图](evidence/local/2026-12-20/README.md#三张蒙版的叠放顺序) | 同一窗口直接叠放、修正权重、分窗三种做法的 P3 平均绝对误差分别为 3.413、0.195、0.186 个码值 | `--rgb`、`--weighted`、`--panels` |
| [C106 历史实拍](evidence/local/2026-12-20/README.md#刘海下方的历史实拍) | 白场与 50% 灰的左右差有稳定偏移。72 对区域，40 帧，附脱敏比值 | `--check` |
| [实拍图小窗和开销](evidence/local/2026-12-20/README.md#实拍图在刘海下方的小窗测试) | 对同一 RGB 目标，黑色遮罩误差 0.300，单窗 RGB 最好为 0.247。仍需验证肉眼收益和系统开销 | `--map`、`--bench` |

从库根目录执行 `experiments/run-local.sh` 只复算已有数值。可见模式的取样范围和先决条件见[复现实验](evidence/local/2026-12-20/README.md#复现实验)。当前优先验证真实光学收益、低灰重复性、跨窗口动态内容开销。LX-02 的邻域反转还需新拍，LX-03 本次启动已分析，未重扫。
