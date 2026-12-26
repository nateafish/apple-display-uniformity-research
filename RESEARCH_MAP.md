# J604 显示研究总图

目标是解释并减轻刘海下方稳定的左右亮差。硬件方向先找能保留局部调光、能恢复原表的整组停用入口，再缩小到 S3～S6。优先保留 `20646` 和原统计，整块 BCAL 回退单列比较。软件方向以已经实测有收益的 C106 为基线，检验灰阶和 RGB 细化能否继续改善。本文记录证据已经接到哪一段，[验证入口](validation.md)记录怎么复核，[研究日志](RESEARCH_STATE.md)保留时间顺序，[本机索引](LOCAL_RESULTS.md)链接原始实验记录。

## 从逐屏校准到出光

```mermaid
flowchart TD
    A[逐屏 FactoryData ADCL] --> B[iBoot 资源 7 或主机 Expert 属性重读]
    D[板级 dven 与按厂商索引选择的段] --> C[DCP 的 ADCL 分派]
    B --> C
    C --> E[BCAL 接收和有效标志]
    E --> F[整屏值和统计系数]
    E --> G[S1/S2 双轴寄存器窗]
    E --> H[S3-S6 电流寄存器窗]
    G -. 硬件采用待证 .-> J[LEC 生成逐区驱动]
    H -. 硬件采用待证 .-> J
    P[画面、调光算法和运行模式] --> J
    J --> K[Mapper 出图缓冲及 SPI]
    K -. 物理接收器和解码待证 .-> L[BCON 和 LED 驱动]
    J --> M[独立 LTS 统计作业]
    F --> M
    M --> N[整屏电流报告]
    L --> O[LED 出光]
    Q[应用合成、PCC/BRC、像素空间处理] --> R[LCD 透过率]
    O --> S[相机测得亮度]
    R --> S
```

图中通往 LTS 的连线表示同一个 LEC 执行另一类统计作业。统计结果与 Mapper 帧分别读缓冲。板级 `dven` 与逐屏 ADCL 是不同来源，是否同时使用、在哪个阶段提交要看构建和运行记录。

| 环节 | 已确认的输入和输出 | 缺的证据及下一步 |
| --- | --- | --- |
| **逐屏来源与接收** | 这块屏匹配的逐屏缓存含 `56 × 36 × 6` 的 BCAL，另有 PSFA、PSFM 和 72 个 PRC。两次自然启动有匹配 ADCL 的验证消息。25G83 静态代码把 BCAL 交给块 46，26D5036g/l 的已核对 DCP 是块 47。26D5036l 的 [114 处直接登记](evidence/local/2026-12-26-bcal/bcal-registration.md)中只有 BLM 构造块 47。iBoot 资源 7 可送整包，主机属性重读也可进同一解析器。[面板比对回退](evidence/local/2026-12-26-bcal/bcal-iboot-adcl.md)保留原 ADCL 数据。[两端分派对照](evidence/local/2026-12-26-bcal/bcal-adcl-dispatch.md)显示，关闭全量加载只会让主机跳过 BCAL，DCP 仍可接收。原厂公开 `dven` 是板型共享资产，含 BLAH、BLSP、BLTS。[厂商包 13 先于逐屏包 7](evidence/local/2026-12-26-bcal/bcal-vendor-replay.md)，两槽独立。厂商索引还能触发缓存重配。 | 验证消息只确认加载器检查过记录。[整包成功](evidence/local/2026-12-26-bcal/bcal-adcl-result.md)也不能单独证明块 47 接收成功。还要把同一次启动的提交、接收、有效状态与本屏对应起来。单独改变主机属性无法覆盖 iBoot 来源。[休眠恢复请求](evidence/local/2026-12-26-bcal/bcal-hibernate.md)也不强制主机重送 BCAL。[本机记录](evidence/local/2026-12-20-bcal/README.md) · [自然启动](evidence/local/2026-12-23-bcal/boot-adcl-1115.md) · [25G83 分派与登记](evidence/local/2026-12-23-bcal/j604-25g83-bcal-registration.md) · [板级资产](evidence/j604-25g83-board-calibration-comparison.md) |
| **整块 BCAL 走默认值** | 初始化可先写 `13860`。显示控制器状态初值为 1，同时 BLM 未活动。资源 7 在设模式前仍能交付原表并重配。[面板类型判断](evidence/local/2026-12-26-bcal/bcal-panel-predicate.md)只能跳过这次 BRC、BLM 刷新。默认分支与 J604 的 36 行时序和本屏五个行组参数字相容，统计跳过原样本。[44 行通用时序](evidence/local/2026-12-26-bcal/bcal-display-roles.md)所需的角色位会先绕过 BLM 创建。 | 需找到能在接收时只略过 BCAL，或让其持续无效的正常条件。[整包缺席还会影响 BRC](evidence/local/2026-12-26-bcal/bcal-psf-fallback.md)。[两组留空会被拒绝](evidence/local/2026-12-26-bcal/bcal-validity-writers.md)，已知成功路径都置有效。[接收器的活动判断](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)会先清软件有效位再拒收。必须覆盖唤醒和重配。[时序开关不重建 BLM](evidence/local/2026-12-26-bcal/bcal-lifetimes.md)。仅看到初始默认值不能确认局部调光或表采用状态。[启动顺序](evidence/local/2026-12-26-bcal/bcal-boot-order.md) · [行组和唤醒](evidence/local/2026-12-26-bcal/lec-axis-consumer.md) · [有效标志](evidence/local/2026-12-23-bcal/bcal-validity-default.md) |
| **原表照写，两组空间补偿一起旁路** | `0x6b4010[5:2]` 第一次写入时跟随 BCAL 有效字节，最后一次写回取自中间读到的控制字。[另一份 2016 区数组](evidence/local/2026-12-26-bcal/bcal-indirect-stores.md)存放累加值。`NormalModeEnable` 请求的两种模式在成功转换后设置相同的读偏移。[参考预设](evidence/local/2026-12-26-bcal/bcal-preset-led.md)能跳过 LED 的一项标量修正，后续 BLM 仍可重装。[逐块缓冲接口](evidence/local/2026-12-26-bcal/bcal-manager-slots.md)不支持 47。[类型 2](evidence/local/2026-12-26-bcal/bcal-system-type.md)会改控制器初始化。[启动解析器余下 33 处](evidence/local/2026-12-26-bcal/bcal-boot-keys.md)已对上参数来源。[RTKit 两组启动表](evidence/local/2026-12-26-bcal/bcal-rtk-tunables.md)写到另一个映射窗口。[用户校准备用表](evidence/local/2026-12-26-bcal/bcal-user-exit.md)只切换 WPC 曲线。 | 缺能保留 `20646` 和原统计、只切换空间补偿的原厂条件。四位各自控制什么和何时锁存仍未知。[控制字和配置时序](evidence/local/2026-12-26-bcal/lec-axis-consumer.md) |
| **只让 S3～S6 输出零偏移** | 同一块的 `B × C` 与 `A` 样本分写 `0x6c0b40` 和 `0x6b8800`。正常逐区补零选择在 `0x2c9834`，读取经接收器保存的 `+0x19e` 点数。完整配置和上电静态重装都调用同一打包器。过去的离线对照能只让 4032 个有效字变零，保留原统计输入与其他参数。 | 改全局点数或提前清样本会碰到共用计算。待找的是只作用于逐区输出选择的正常输入，必须同时覆盖完整配置和唤醒重装。撤销后需要重写并确认硬件重新采用原表。[打包对照](evidence/local/2026-12-21-bcal/pza-output-filter.md) · [正常配置与重装](evidence/local/2026-12-21-bcal/pza-reload-condition.md) |
| **LEC、SPI 与 BCON** | `0x6b4010[5:2]` 由 BCAL 有效条件一起写。已追通正常 Mapper 的软件完成、缓冲描述符和 4032 字节总载荷。DCP 配置背光 SPI 片选，主机 ADT 将 DP855 标为 TCON。DP855 的已知 IRQ 处理 22 字节短请求，BCon 侧另有状态、闪烁率和时序阈值寄存器。 | 未取得同板的实体接收芯片、长包解码、实际锁存时点和独立选表位。板级方向需要引脚图、芯片标记与连线或匹配的接收固件。若接收侧只得到处理完成的区码，应追 LEC 上游的独立输出选择。[LEC 边界](evidence/local/2026-12-21-bcal/pza-lec-completion.md) · [SPI 描述符](evidence/local/2026-12-24-bcal/current-report-spi.md) · [DP855 与板级片选](evidence/local/2026-12-24-bcal/bcon-receiver-boundary.md) |
| **背光排线与屏侧 PCB** | 旧款 A2485 的背光排线承载供电、背光 SPI 和同步线，TCON SPI 走 eDP 接头。Apple 的 A3112 原厂图标出对应的背光排线位置。 | 缺 `820-03129` 同版接头网表或同一 A3112 屏侧的连通记录。下一份有效材料须把长包片选和数据线接到屏侧接收器。旧款引脚只用于识别信号类别。[连接器对照与长包辨认](evidence/local/2026-12-24-bcal/j604-board-spi-connector.md) |
| **背光统计、相机和因果** | 同一亮块移到刘海下方左侧，整屏报告六次高 `0.4975–0.5074 mA`，置于软件遮罩前复测高 `0.3798`、`0.3797 mA`。电流报告由 LTS 区码和整屏系数计算。历史白场近区实拍偏左亮，两组 BCAL 原码都有大尺度左右结构。 | 统计有实际运行证据，仍缺逐区峰值电流和 PWM。相机还包括 LCD 透过及光学扩散。验证过补偿需要在同一区域执行原表、单项停用、恢复的往返对照，且动态局部调光独立通过。[左右电流试验](evidence/local/2026-12-20-bcal/blm-zone.md) · [遮罩层级复测](evidence/local/2026-12-20-bcal/pza-order.md) · [两组轴和相机](evidence/local/2026-12-24-bcal/axis-optical.md) |
| **PCC/BRC 的光场重建与像素处理** | PSFA/PSFM 是逐屏 BRC 相关系数。PSFA 三张平面近区左右系数差均小于 `0.33%`，同位置白照约 `+8.94%`。WPC `uniformity2D` 是另一个像素处理开关，此前本机实测可恢复；`DUCl` 有属性供数及空间系数消费证据。 | PSF 系数的测光条件和 BCAL 前光学基准仍缺。边缘处理开关的读回只说明像素处理选项，BCAL 问题继续沿背光链查。[PSF 解码](evidence/local/2026-12-22-bcal/bcal-default-psf.md) · [边缘开关](evidence/local/2026-12-22-bcal/wpc-switch.md) · [DUCl 与 WPC](INTERFACES.md) |
| **原生 RGB 增益图** | 本机报告支持非合成增益图。已有三系数编码线索。公开可构造的普通 `CAGainMapLayer` 位图在渲染对照中更符合前景叠色。 | 需要正常内容生产者写入并被非合成硬件接收的证据。若找到，做恒等、左右和反向对照，再测原本无需补偿的外围。[离屏对照](evidence/local/2026-12-20/README.md#内屏能力与离屏对照) · [量化对照](evidence/abg-gain-quantization-synthetic.md) |
| **应用侧 C106 和 RGB 原型** | 同批相机 72 对区域可重提取。近区白场 `q` 的平均绝对左右差从 `8.558` 降到 `0.963`，50% 灰从 `7.880` 到 `0.476`。独立 SDR 窗口的数字样点证明，修正透明度后三张蒙版可分别控制 RGB。 | 原型需同场相机复拍、低灰和动态内容成本验证。实用优先保留 C106，一起比较中性灰阶修正与 RGB 的实际增益。项目早期整屏 `7.56% → 2.98%` 采用另一口径，缺同版本可核验输入。[C106 与窗口数据](evidence/local/2026-12-20/README.md) · [复核入口](validation.md) |
| **其他平台对照** | Aurora J604 的既有报告可确认某些构建上内屏出图和亮度控制。外接 DP865 提供校准表与开关的明确正对照。公开恢复包可提供同代静态资产。 | 这些资料适合找命名和结构。用于判定本机 BCAL 时，需同板、同构建，并有 BCAL 状态及局部调光的独立观测。[Aurora 接管](evidence/local/2026-12-23-bcal/aurora-j604-handoff.md) · [DP865 对照](evidence/local/2026-12-21-bcal/pza-external.md) |

## 下一次硬件实验如何判断成功

| 并行路线 | 已缩小的范围 | 尚缺的证据 |
| --- | --- | --- |
| **P → J，切换运行模式** | 管线状态转换键、PCC 配置、`ModeBlm` 和待机路径已分开记录。六类可见 LEC 作业的准备代码都保留 `0x6b4010[5:2]`。公开逆向资料与苹果专利均无 `0x6b8800` 取表时点或 `0x6b4010` 独立旁路位定义，J604 `0x6b4010` 逐位表中第 8～9 位仅留在掩码 `0x1117bc` 内且从未置位。 | 无受支持的独立旁路候选。静态准备代码与公开资料均无法判定 LEC 实际何时读取 H。[模式与作业对照](evidence/local/2026-12-24-bcal/run-mode-h-bypass.md) · [公开定义与位域](evidence/local/2026-12-24-bcal/lec-public-defs-and-bitfield.md) |
| **H，单独选择电流组写出** | 本构建的完整配置和唤醒重装都从第 47 号块接收器保存的同一对象读 A。S1/S2、S3～S6 与原统计共用该对象的内联样本区。原 A=4 时，每区两个有效字必须先写，第三字的补零不会覆盖它们。两套几何参数使用相同的行距。 | 在这版打包器内，点数、样本编码和填充位置都不能独立关闭电流组。待查的是能单独改变输出或硬件取用的正常选择。唤醒重装后的 BLM 方法 `+0x80` 直接返回。[样本、轴和逐区写出顺序](evidence/local/2026-12-26-bcal/pza-sample-source.md) · [从目的地址反查写入者](evidence/local/2026-12-26-bcal/pza-write-window.md) · [调用链与恢复边界](evidence/local/2026-12-24-bcal/s3-s6-isolated-entry.md) |
| **原表 → 停用 → 恢复** | 两个区域使用固定的四个镜像亮块。判定工具分别检查有效表或旁路状态、原参数、逐区峰值电流和 PWM。 | 当前缺有证据支持的逐区双量读回与硬件采用记录。可先复核流程和检查逻辑。[往返协议](evidence/local/2026-12-24-bcal/roundtrip-protocol.md) |

三条路线共用的运行时观测缺口是 LEC 的取表或采用状态。26D5036l 的本机对照已确认块 47 无读取登记，块 64 在当前模式下实测被拒，亮块切换时仍能读到更新中的 LTS 统计。Power Trace 的块 134／135 返回 DCP 与 AP 的软件事件，已排除。进一步静态核对 LEC 完成向量 84 及邻近向量、M3 控制窗读取与 IPC、DCP 的 `0x6b8800` 引用和全部 15 项 BLM 块登记，以及主机 `IOMFBDiagnose` 块读取后，均未找到绑定到作业的选表或锁存回执。**现有诊断读回线至此收口**，后续保留现有的静态和统计结论，待硬件级事务记录、同代寄存器规范或实体接收侧证据出现后再推进。[本机读回对照](evidence/local/2026-12-24-bcal/lec-runtime-observation.md) · [Power Trace 记录来源](evidence/local/2026-12-24-bcal/powertrace-records.md) · [LEC 完成状态收口](evidence/local/2026-12-24-bcal/lec-completion-receipts.md)

1. 按停用范围分别判断。整块 BCAL 回退需确认实际采用默认状态，单独记录 `20646 → 13860` 和统计换算变化。两组一起旁路需保留 `20646` 和原统计。只停用 S3～S6 还要保留原 A 和 S1/S2。三种对照均需独立观察同一亮块移动时的动态局部调光。
2. 撤销状态重新写入原样本或恢复硬件对原表的选择，并验证左右出光回到基线。只有普通帧继续播放或待处理位清零时，还需核对采用状态。
3. 唤醒按本机实际重装流程再次应用停用。在知道 LEC 采用时点前，以重装完成并放行出图之前为候选时序，首帧状态由实测确认。只有找到满足前两项的正常入口后，才有可测试的自动重关方案。

项目新记录按表里的具体环节挂证据，注明系统构建、固件摘要、实际操作和输出。静态配置、模拟对照、既有测量、当前重验和硬件采用分别陈述。发布包或器件的对照只能延伸到确有匹配的层级。[证据复核的运行方式](validation.md)
