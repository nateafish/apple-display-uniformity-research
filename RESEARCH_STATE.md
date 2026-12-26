# RESEARCH_STATE

## 12 月 26 日 23:49（北京时间）｜J604 原厂背光的选择与恢复

**J604 可以在初始化时写入默认值 `13860`，后续仍能装回本屏的 `20646` 和分区表。当前没有已证实的日用开关。** 目标是保留动态局部调光，优先找到可恢复的关闭入口。整块回退可以作为第一步，精细目标仍是只停用 S3～S6，保留原 A、`20646`、S1/S2 和原统计。以下静态核对以 26D5036l 为准，对应块 47。25G83 的同类接收器登记为块 46。

| 环节 | 原厂代码的动作 | 对实机关闭的影响 |
| --- | --- | --- |
| 启动和逐屏包 | [默认背光可先于资源 7](evidence/local/2026-12-26-bcal/bcal-boot-order.md)配置。厂商[资源 13](evidence/local/2026-12-26-bcal/bcal-vendor-replay.md)与资源 7 分槽保存。主机关闭全量加载时，[DCP 仍可处理 BCAL](evidence/local/2026-12-26-bcal/bcal-adcl-dispatch.md)。 | 主机跳过 BCAL 不能覆盖 iBoot 交付。整包缺失还会影响[原屏 PSF 数据](evidence/local/2026-12-26-bcal/bcal-psf-fallback.md)。 |
| 块 47 和有效位 | [登记和分派](evidence/local/2026-12-26-bcal/bcal-manager-slots.md)中的直接路径和加锁路径都能送到同一接收器。[56 处读取和 33 处条件跳转](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)表明，固定合法原包和屏幕行列后，活动标志决定能否接收。 | 成功会置有效。活动时先清软件有效位再拒收，硬件还可能保留旧表。[整包解析成功](evidence/local/2026-12-26-bcal/bcal-adcl-result.md)也无法确认块 47 成功。 |
| 两组空间补偿 | [本屏记录](evidence/local/2026-12-26-bcal/pza-sample-source.md)的两组和统计共用内联样本。`0x6b4010[5:2]` 初次配置跟随同一有效字节，未能独立命名四位。 | 现有证据没有把某一位或四位全清与“只跳过空间补偿”对应起来。`13860` 分支会一并更换整屏值和统计输入。 |
| 重装与恢复 | [断电和重启时序](evidence/local/2026-12-26-bcal/bcal-lifetimes.md)保留软件有效位。完整重配、部分厂商刷新和[唤醒静态重装](evidence/local/2026-12-26-bcal/lec-axis-consumer.md)都可能再用缓存。 | 只在开机切换一次可能被后续重配覆盖。停用须覆盖重装到首个作业之前的路径，恢复须确认原表重新提交并被采用。 |

**唤醒时不能依赖目标模式切换。** [三张方法表](evidence/local/2026-12-26-bcal/bcal-stream-phases.md)的同一项都返回零，排除了 `0x290fa4` 先切模式再开时序的分支。另外两处请求在背光启用调用返回后才执行，M3 此时可能已放行。[主机 `A018`](evidence/local/2026-12-26-bcal/bcal-stream-phases.md#主机能否单独要求-dcp-不用电流表)没有输入载荷，只要求 DCP 应用已有目标。`A017` 的本版方法直接返回。冷启动交付逐屏包时和唤醒重装时，控制字的读偏移可能不同，硬件是否保留两份状态仍未知。

[两个 ADCL 解析对象](evidence/local/2026-12-26-bcal/bcal-parser-identity.md)中，已知四个调用点都取主管线 `+0x158`。没有找到切到 `+0x1c0` 就能用空表的条件。[间接写入核对](evidence/local/2026-12-26-bcal/bcal-indirect-stores.md)还区分出另一份 2016 区累加数组，它每区 8 字节。原厂六样本数组每区 12 字节。清空累加数组不会改动原表。

本屏两条配置路径能产生相同的五个 Mapper 行组参数字，保留 36 行时序有静态依据。仍缺少在默认状态下实际出图、动态局部调光和恢复原表的实机证据。照片与校准表的空间相似性无法确认哪侧实收峰值电流更大。此次只检查静态代码和存档，没有执行停用或恢复操作。

[研究总图](RESEARCH_MAP.md) · [本机记录与逐项证据](LOCAL_RESULTS.md) · [BCAL 独立复核](validation.md#j604-背光的独立复核)

## 12 月 26 日 10:00（北京时间）｜副线证据校正

依据 12 月 25 日 21:56 的优先级调整，此项目只做每日低成本核查，不占用微博智搜主线。未见新增本机 Codex 结果或可改变既有结论的原生接口。复核 [Peeknext Keypress 原始实现](https://github.com/peeknext/keypress/blob/main/keypress.c#L186-L236) 和 [计时循环](https://github.com/peeknext/keypress/blob/main/keypress.c#L332-L409)，先前 20.5/37.7 ms 的 P95 测的是合成键入到截屏像素变化，不是面板出光。已在 [LX-08](https://github.com/nateafish/apple-display-uniformity-research/blob/73fea84a25442c16cb994fcccf7b900f5fb55275/LOCAL_EXPERIMENTS.md#lx-08当前最高优先遮罩延迟究竟来自直送丢失还是合成负担) 修正描述，并保留必要时才采用的独立光学测量参考；不追加本机实验或采购。下一次仍以正常可用的原生空间处理或新实机证据为优先，无新线索不重复旧实验。

## 当前结论与恢复点（12 月 25 日 21:40，北京时间）

**最新一轮：** 21:40 找到真实 macOS 桌面应用改善延迟的近期 A/B，但与现有遮罩须严格区分。zgx 项目固定 [09144063fa55 的验证文档](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/docs/validation.md#macos-scrolling-on-screen-against-appkit)（M5/macOS 26，120 Hz，12/11，3轮交错）：同一 UI 使用 CAMetalLayer drawables 的稳定滚动 p50 25.8 ms，静态瓦片更新路径 13.5 ms，AppKit 13.9 ms；drawables 掉帧反而更少。公开呈现日志解释为应用快速完成绘制但有两帧排在前方；第二组同应用提前交付的时点由 2 ms 改 5 ms 后，四轮中稳定滚动 p50 18.1→12.8 ms，遗漏刷新数中位112→7.5；安静机器上的额外扫参也支持更早交付，但仍是特定应用和显示设备。其 [Python runner](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/scripts/macos_scroll_probe.py) 使用相同滚动轨迹、交错各路径；核对 [Swift 实现 L95–100、144–159](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/scripts/macos_scroll_probe.swift#L95-L159)，实际使用 ScreenCaptureKit 窗口独立捕获，取 displayTime 和内容编码，不是无捕获的实际出光时间；验证文档甚至将前台出现其他叠层的运行重试。因此不能套用这些数值当 C109 的普通桌面额外延迟，也不能建议遮罩用 5 ms 定时器（静态遮罩没有不断提交的新帧，控制的是前台应用的交付时序）。作者的 [独立捕获扰动测试](https://github.com/zeronsh/zgx/blob/09144063fa556483ee681b65a718fa723e00abaa/docs/benchmarking.md#frame-pacing-a-capture-changes-it) 此前已记录，说明不应直接照搬该测量。实际价值是证实更流畅的帧间距可与更慢的响应并存，且将延迟优化限定为排队和前台渲染调度；保留 C109 一次性缓存策略、不要为寻求低延迟改成每帧 Metal。现有 LX08 的不录屏、同进程配对测量已覆盖这一点，不新增重复实验。本轮查 macOS 普通独立硬件叠层正常分配未找到新入口；本机结果未改变，无设备操作。下一轮回到空间原生补偿或其他有新证据的 macOS 输出机制，而不是继续逐项比较应用滚动框架。

- 21:10 追完上一轮同款 J604 双层混合的通用叠层分支，取得比光标更直接的代码证据。Aurora Linux 当前固定提交 [da3988eecfd9](https://github.com/aurora-silicon/linux/commit/da3988eecfd94561e935e3a6ab8c935708efec08) 中，[apple_drv.c 2916–2933、3018–3050](https://github.com/aurora-silicon/linux/blob/da3988eecfd94561e935e3a6ab8c935708efec08/drivers/gpu/drm/apple/apple_drv.c#L2916-L3050) 明确：若不暴露硬件光标，第二个用户表面仍按普通 DRM overlay 平面登记，而非整个双层能力被取消。`iomfb_is_m4` 在 [dcp-internal.h 2351–2355](https://github.com/aurora-silicon/linux/blob/da3988eecfd94561e935e3a6ab8c935708efec08/drivers/gpu/drm/apple/dcp-internal.h#L2351-L2355) 指专门的固件兼容分支，并非所有 M4 芯片；27.2 与旧固件的单表面限制不能混为一谈。[plane.c 2602–2612、2771–2802](https://github.com/aurora-silicon/linux/blob/da3988eecfd94561e935e3a6ab8c935708efec08/drivers/gpu/drm/apple/plane.c#L2602-L2612) 的通用 overlay 格式表含 ABGR16161616F，另有覆盖式与预乘 alpha 混合支持；[dcp.c 2995–3006](https://github.com/aurora-silicon/linux/blob/da3988eecfd94561e935e3a6ab8c935708efec08/drivers/gpu/drm/apple/dcp.c#L2995-L3006) 对有已知故障的 8 位无 alpha 主图和叠层组合拒绝，合成器回退。这比只证明光标有价值：开放驱动已经明确表达适合高精度遮罩的普通叠层路径，然而仅是驱动登记和格式列表，尚无 J604 原生全屏 16F 混合、真实延迟或 HDR 光学验证，不能作为 Mac 系统实际能力已确认。另一分支已排除：[plane.c 2373–2386、2820–2825](https://github.com/aurora-silicon/linux/blob/da3988eecfd94561e935e3a6ab8c935708efec08/drivers/gpu/drm/apple/plane.c#L2373-L2386) 及 [#5668](https://github.com/aurora-silicon/linux/pull/5668) 限制光标源图最多 256×256、无缩放、仅 8 位或 10:10:10:2 alpha 格式，不适用于 C109 全屏精度，不能把光标包装为替代方案。未找到同型号全屏 16F 的公开测试，未安装 Linux、未提交固件或变更设备。该路线下一步不再追光标，而找 macOS WindowServer 如何选择普通独立叠层的正常机制，以及是否有实测可证明与前台渲染同步且不额外排队。无新本机提交。

- 20:40 从同型号 J604（M4 14 英寸）获得实际两层显示的第三方正控，而不是继续用 M1 或其他厂商推测。Aurora Linux [#7089](https://github.com/aurora-silicon/linux/issues/7089) 12 月 20 日报告在 firmware 27.2、内屏 3024×1964@120、kernel 7.3.0-76 (`cd1edf5a5154`) 的硬件光标/主画面两层扫描输出：8 位 XRGB8888 组合时低红分量的蓝绿像素发黑，同一启动下关闭硬件光标即恢复；10 位 XRGB2101010 主画面则未出现该现象。旧版 `eaa4888ea110` 无光标平面且正常。开发者将其归因于额外表面进入 DCP 混合后主画面的未使用字节被解释为 alpha；[12/21 合并修复 #7339](https://github.com/aurora-silicon/linux/pull/7339/files) 在 `apple_drv.c` 的 `apple_dcp_cursor_plane()` 及对应 `iomfb_v27_test.c` 以主图格式和已验证固件能力决定是否暴露独立光标，而不是仅因硬件存在就暴露。T8132 仍属于未验证组合；[12/24 #8075](https://github.com/aurora-silicon/linux/pull/8075) 的新验证仅 T8122 M3 Air J615，单层/双层 CRC 匹配、光标统计恢复，不包含 T8132。由此得到两项实质约束：（1）J604 确实具有至少同时主画面与光标的硬件混合能力；（2）能混合不代表任意像素格式、全屏高精度透明第二层也可用，更不表示 macOS 公共 API 可以分配它。将实际多层色彩正确性列为既有 LX08 的前置验收条件：若以后有正常可用的独立叠层，必须保留蓝绿基色色阶与现有 16F 遮罩精度，不能只凭帧计数判通过。不建议改变光标、系统或 Linux 固件，不把光标当遮罩。另确认 [#6580](https://github.com/aurora-silicon/linux/pull/6580) 12/17 合并的静帧缓存与 PRC 出厂刷新补偿：J716c M5 Max 27.2 导入 72 个 PRC LUT（8 温度×1 背光×9 时长×1 极性）后可进入静帧重放，未验证 J604，对 PZA/二维增益、动态画面的端到端延迟均无直接证明。该信息只用于区分静态功耗和实际动态图像延迟，不再追逐 PRC 表。上游 [Asahi M4 支持表](https://asahilinux.org/docs/platform/feature-support/m4/) 仍仅列启动帧缓冲、完整 DCP TBA，不能与 Aurora 混用。本机 Codex 记录未改变，设备未动，无新的 macOS 可写接口。下一轮寻找支持任意全屏透明层的正常输出分配及客观延迟证据；若仍无接口则优先寻找有明确实测的现有方案优化。

- 20:10 探索完全绕开每帧合成的等效路线，而不再反复比较普通窗口：物理空间透过率校正。已有原始技术 [US9070316B2](https://patents.google.com/patent/US9070316B2/en) FIG.2/3 描述位于 LCD 光调制层之后的校正滤光片（FIG.3 无电子预补偿），并区分可用光学层处理大片低空间频率亮度不均与电子处理细部误差；其示例校正幅度约20%–30%峰峰值。商业能力也真实存在：[Jenoptik 定制二维中性密度滤光片](https://www.jenoptik.com/products/optical-systems/optical-precision-components/gratings/neutral-density-filter) 通过玻璃上的吸收微结构控制位置相关透过率，用于投影/光学系统，并非 MacBook 成品贴膜。用现有 C109 范围仅做规格换算（不是重算相机数据）：把透过率视为线性光学增益 T=0.785689~0.999296，OD=-log10(T) 得 0.000306~0.104749；若希望光学乘法误差小于约1%，相对 OD 误差需约0.0044以内。实际候选尚无 14英寸整屏自定义超薄、低反射、宽可见光谱中性、这一精度及贴合质量的成品证明；普通打印微结构可能导致纹理、散射和摩尔纹，外置光学件可能增加反射。更根本的是固定透过率对任何灰阶都乘同一系数，无法解决现有白场和中灰左右偏差可能反转的情况，不能替代随灰阶的空间 LUT。Apple [102051](https://support.apple.com/en-il/102051) 提醒闭盖间隙极小，显示面等留置材料可能损伤设备；不建议购买、贴膜、拆屏、合盖或进行本机物理实验。此路径在理想光学下不会产生额外帧缓存，但对 Nathan 的移动 Mac 与反光/灰阶要求实际优先度低，保留为已知物理等效路线而不继续优化。另查几个任意 shader 的开源 Mac 项目，ScreenShader/StarShade 走录屏合成，而 MacShader 的无录屏程序化模式仍是普通透明窗口且每帧绘制，均无 C109 延迟优化依据。无新 Codex 提交，未改变设备；下一轮继续寻找真正可运行的正常系统级空间配置，避免把其他普通遮罩或非目标显示芯片当作突破。

- 19:40 回到苹果自身像素空间补偿的一条新证据：2026-12-01 新授权 [US12818817B2](https://patents.google.com/patent/US12818817B2/en)（申请 US20250209954A1）FIG.9/12–14 明确把低空间频率的静态不均匀网格与高空间频率 sandy mura 残差拆开：前者依据图像和全局亮度 DBV 输出校正数据，后者由小像素组位置索引、误差模式表及亮度相关系数表得到校正，最后在像素管线内相加。高频示例 2×2/4×4/8×8 像素组，属于微观颗粒残差，不是我们要求的刘海附近宽尺度补偿；本机已有64×64 WPC 有效网格更接近低频类别的候选，但不能由相似架构确定功能、网格格式或写入方式。注意 US12614491B2 是先前已细查的 US20240404445A1 同族授权，并非新发现；不重复跟踪。新增成熟 LCD 对照：[Barco US20190027082A1](https://patents.google.com/patent/US20190027082A1/en) 的 non-uniformity compensation 小节先描述按RGB三张二维表进行扫描内乘法，再描述按 0/3.125/6.25/12.5/25/50/75/100% 灰阶锚点插值，为每个子像素分配独立响应；紧接的 LCD Cross-Talk 小节明确相邻子像素电场干扰会使单独测量的红绿发光之和不同于同时驱动的黄，说明即使实现三通道增益也不是完整色度校准的充分条件。[Barco 现售体系的产品手册](https://assets.barco.com/m/4687c0d0a1cc70e3/original/Coronis-Fusion-4MP-MDCC-4230-en-Spec-sheet.pdf#page=3) 具体 MDCC-4230 LED LCD 列出 color PPU（厂商功能确认，但不证明此专利全部细节投入该机型），是扫描内原生空间校准可信工程对照，而非 Mac API。另查 [US20250037648A1](https://patents.google.com/patent/US20250037648A1/en) 的更细呈现时间量子依赖面板驱动子帧及时序，示例 240Hz，非普通 macOS 应用可把120Hz刷新周期缩短的方式，暂排除。没有新的 Mac 正常写入通道；本轮只读，不重复采样、旧照复算或建议降低精度。后续优先沿现有正常应用层空间色彩变换路径与显示管线边界找新的实物/代码证据，未找到前保留现有 C109。无新 Codex 提交。

- 19:10 转向真实的现代显示协处理器对照：Qualcomm 工程师昨天（12/24）提交 [Hawi DCP Linux DRM/KMS v4（25 补丁）](https://lore.jethome.com/lkml/20261224-jshekhar-dcp-v4-v4-22-cc623f1deaa0@oss.qualcomm.com/T/)。开头架构与实测说明：显示寄存器由 DCP 固件拥有，host Linux 通过 VirtIO/HFI 实现正常 DRM/KMS 原子事务，Hawi MTP DSI 屏在 modetest 跑到120fps；当前为投稿补丁、非已合并实现，暂不支持 split-pipe、multirect、cursor-pipe、partial-update、DP、writeback。第6补丁 [HFI display definitions](https://lore-kernel.gnuweeb.org/all/20261224-jshekhar-dcp-v4-v4-6-cc623f1deaa0@oss.qualcomm.com/) 将 DEMURA_CFG、DEMURA_TABLE、DEMURA_BACKLIGHT 与常规 3D_LUT 分列，明确是不同的功能接口名；此版本未发现对应 DRM 色彩管理属性登记/实际 Demura 提交和效果验证，不把宏名当作已可调用功能。第13补丁 `dcp_plane.c` 的实际 `dcp_plane_init` 登记 zpos、整体 alpha 和不透明/预乘/coverage 混合模式；公开 `dcp_plane_formats` 表含 ARGB8888/ARGB2101010 等但未列16位浮点 RGBA，`dcp_plane_assign_pipe` 针对缩放和 YUV 选择 VIG；`dcp_plane_calc_bw` 按可见表面的像素格式、源宽、高度比例、显示刷新率及预取需求计算带宽预算，而非应用重新绘制次数。这是另家 DCP 实际主机驱动证据：静态遮罩不需 GPU 生成新纹理，但独立走硬件层仍需满足扫描读取/带宽和格式，固件存在功能定义也不等于操作系统让普通应用配置。不同于 M4，不能将该协议、参数或权限映射到 Apple；不建议降低 C109 精度或增加刷新频率。现有苹果 Asahi 旧代 plane.c 反而列有16F，仍缺目标机正常独立分层准入证据。另查 [Synaptics US11189222B2](https://patents.justia.com/patent/11189222) FIG.1–4、7–9、claim1–12：空间基底表和灰阶/刷新率系数表分开保存、按当前灰阶和刷新率插值，用于 driver 内部而不增加完整空间表数量；说明灰阶/刷新率自适应校正可在驱动中表达，不必每种频率各存整张图。专利设计，不证明 M4 有该能力；不据此追加旧照片复算。没有发现 Mac 正常新接口，无新 Codex 提交。后续回到 macOS 正常应用接口、独立层或最终显示级处理，而不是继续扩展 Qualcomm 调试；保留这一作为原生功能架构对照。

- 18:40 回应 Nathan 指出 C109 本来也不录屏：BetterDisplay 的 RGB 滤镜只作为位置分区色彩变换的正控，不再把不录屏当低延迟优势。继续查苹果自己的呈现调度证据：[US10510317B2](https://patents.google.com/patent/US10510317B2/en)（2016 优先权、2019 授权）FIG.5 的描述明确区分 GPU 已完成合成输入表面但显示引擎合成未赶上请求时刻，以及 GPU 自己晚交；FIG.11、claim 1 将请求呈现时刻扣除显示引擎编程时间形成目标时刻，并可按负载/目标动态调整刷新。是苹果公开架构设计，不是 J604/macOS27 运行证明；这一证据支持 LX-08 不把 GPU 完成后整帧延迟一概归于遮罩纹理运算。若存在固定额外一帧的队列深度与临界截止时间漏帧两种机制，其时间分布应不同（前者大部分帧等量迁移，后者更可能是尾部与迟到比例变化，若调度器主动改变 E−C 则还可能出现固定迁移）。没有单凭分布识别因果的保证；沿用已有 raw 同帧 C/E/S/G/P，不增加实验。查到 Apple 自己公开 [Game Porting Toolkit 的呈现指南](https://github.com/apple/game-porting-toolkit/blob/main/game-porting-skills/skills/presenting-metal-drawables/SKILL.md)（blob 744819c8870fba5d0209f01815ac75edf9d6c3a4）：每个被测 app 的 drawable 池深度两三帧、获取/提交机制、HDR 格式在某些配置可能需要开启 VSync 才符合直送条件；不是系统调度接口，不提出改 C109。苹果[监测指南](https://developer.apple.com/documentation/xcode/monitoring-your-metal-apps-graphics-performance/)要求显示 HUD 加日志才有逐帧统计。第三方 [ossover benchmark.md](https://github.com/hemkum/ossover/blob/main/docs/benchmark.md)声称隐藏 HUD 后能保留 interval/GPU time 日志，但结果表全 pending，且不含输入到光子或直接呈现状态，不能当作已验证的无干扰诊断；不新增 HUD 实验。另查 Apple [US8767005B2](https://patents.google.com/patent/US8767005B2/en) FIG.3/4/6/8 旧显示硬件混合示例是 10 位 RGB 与 8 位像素 alpha（另有全局 alpha），通过推迟除法减小算术误差，说明高 RGB 色深不保证 alpha 精度；不推断 M4 当前位宽，也不把此作为降低遮罩位深的理由。此轮没有确认新的正常空间写入或延迟优化接口；无新 Codex 提交，不改本机。下一轮不再增加测量指标，转向有真实实现/可见行为的新型 macOS 全屏显示效果或有独立空间增益能力的芯片路线；仅存在原生调度概念不算突破。

- 18:10 Nathan 追问 BetterDisplay 源码，已核对[官方源码 FAQ](https://betterdisplay.pro/guide/faq/general/source-code/)与[作者 #4836](https://github.com/waydabber/BetterDisplay/issues/4836)：当前应用闭源，只有旧 BetterDummy 1.0.x [opensource 分支](https://github.com/waydabber/BetterDisplay/tree/opensource)及 CLI/翻译公开；新版 compositor filter 不能当作已知源码。另从真实独立硬件层实现查到一个重要区别：KWin 固定 commit 04a2ee8545bf1b09ca369ad3b398a965e3b47590 的 [workspacescene.cpp L264–287](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/src/scene/workspacescene.cpp#L264-L287) `isCandidate` 原则上要求 GPU dmabuf 和更新时间短于50ms，例外为覆盖全屏、不透明且每像素≤32位；C109 式静态半透明16位通道层即使硬件格式支持，也不符合这个候选政策。[L309–371](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/src/scene/workspacescene.cpp#L309-L371) 效果覆盖、全局 opacity、层数量都会改变选择，但可把活跃的不透明内容放到 underlay，合成上层透明区域。[compositor.cpp L627–636](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/src/compositor.cpp#L627-L636) 为 underlay 上的桌面合成要求至少8位 alpha；[L916–969](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/src/compositor.cpp#L916-L969) 不满足层分配或配置验证时逐步回退至合成主层+光标或主层。[drm_pipeline.cpp L227–242, L290–320](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/src/backends/drm/drm_pipeline.cpp#L227-L242) 实际将混合后的颜色管线与每层颜色管线匹配到驱动提供的操作；[支持清单](https://github.com/KDE/kwin/blob/04a2ee8545bf1b09ca369ad3b398a965e3b47590/doc/color-management.md#L22-L37) 无 XY map。作者[实测](https://zamundaaa.github.io/wayland/2025/10/23/more-kms-offloading.html) Framework 13 视频播放整机功耗在 4K SDR 13.3→11.5W、1080p SDR 11→9.6W、4K HDR 13.4→12.4W（15分钟均值），非输入延迟实测、非 Mac、非 C109。[Microsoft MPO 规范](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/multiplane-overlay-hardware-requirements) 明确重叠层逐像素预乘 alpha 且可分别于 VSync 更新；[DXGI flip 文档](https://learn.microsoft.com/en-us/windows/win32/direct3ddxgi/for-best-performance--use-dxgi-flip-model) 确认覆盖内容不一定破坏独立 flip。推断：M4 既有硬件多层能力与 WindowServer 是否给高精度静态遮罩独立分层是两个问题；C108 实机覆盖退出前台独立提交不能证明硬件缺能力，更不应以每帧重绘静态纹理去诱导分层；KWin 具体政策不能外推 macOS。优先保留 LX-08 已计划的前台直送/普通合成对照，按实际 buffer/呈现链判断，不增设重复实验。下一轮继续寻找正常的 macOS 输出层级空间处理/实际低延迟成熟实现；不重做旧照或纹理压缩。无新 Codex 提交，未操作本机。

- 17:40 对照「改用 Metal 画全屏纹理」是否真的能降低 C109 延迟，并继续查区域更新入口。实际源码是另一个全屏程序化纹理项目 Paper Overlay 固定 commit 0097ac65158c57ebfb2043233b69b003abf801f3：[GrainRenderer.swift L128–159](https://github.com/raduvlad92/paper-overlay/blob/0097ac65158c57ebfb2043233b69b003abf801f3/Sources/PaperOverlay/Rendering/GrainRenderer.swift#L128-L159) 用 BGRA8、MTKView 请求式静态绘制（参数变化才 needsDisplay，isPaused=true），[L165–199](https://github.com/raduvlad92/paper-overlay/blob/0097ac65158c57ebfb2043233b69b003abf801f3/Sources/PaperOverlay/Rendering/GrainRenderer.swift#L165-L199) 仅受请求时提交 Metal 三角形和 drawable；[OverlayManager.swift L96–106](https://github.com/raduvlad92/paper-overlay/blob/0097ac65158c57ebfb2043233b69b003abf801f3/Sources/PaperOverlay/Overlay/OverlayManager.swift#L96-L106) 仍把 MTKView 放进每屏全屏普通透明窗口。其空闲开销为作者说明，无 WindowServer/输入延迟实测。C109 已缓存 16 位静态图层，无自身逐帧绘制；改成这一类 Metal overlay 仍在窗口路径，不能保证消掉合成缓冲，甚至该项目 BGRA8 格式不满足当前精度要求。不复用受限许可源码、不安装。另核查 Apple [CATiledLayer](https://developer.apple.com/documentation/quartzcore/catiledlayer) 的区域更新实际是应用自身异步图层内容绘制，并不控制最终桌面脏区域，更新甚至可能晚于下一帧；[CGDisplayStream dirtyRects](https://developer.apple.com/documentation/coregraphics/cgdisplaystreamupdaterecttype/dirtyrects) 是捕获结果的已移动/重绘区域元信息，非最终合成的 setter；没有找到 BetterDisplay #6161 的公开实现或可迁移正常控制。17:38 已用七点固定增益和两个移动标记验证旧位置已校正像素被直接复用的逻辑错误（0.9/1.0 与1.0/0.9 倒置），详见 LX-08 新增条件性正确性验收；不是 M4 实测，也不归因 BetterDisplay 故障。区域刷新优化在正确处理目标物理坐标后才有评价时延的资格；目前 C109 不改。无新 Codex 提交。下一轮优先转向不同的真实显示级低延迟实现和更新的系统能力；不重复已排除的静态渲染/捕获/常驻刷新路线。

- 17:10 找到和我们自己的全屏补偿更直接对应的成熟产品：BetterDisplay 5 的 compositor filter 并非旧版自流式捕获。开发者 [#4284](https://github.com/waydabber/BetterDisplay/issues/4284) 2026年7月22日展示一张自定义 RGB 3D LUT 可用于屏幕局部，多个不同滤镜窗口可并行；9月9日标为稳定版发布。[5.0.5 发布日志](https://betterdisplay.pro/releases/feed/v5.0.5/) 与[视频滤镜窗文档](https://betterdisplay.pro/guide/interface-reference/app-menu/tools/video-filter-window/) 确认 LUT 可用且 compositor 模式不经屏幕录制捕获。[全屏图像调整文档](https://betterdisplay.pro/guide/interface-reference/app-menu/device-menu/image-adjustments/) 确认全屏也可通过该图层使用自定义 LUT。意义是可以建立非捕获的两区独立颜色变换正控，增强 LX-01，而不是在未知 API 上反复猜。3D LUT 依赖 RGB 输入，不是 XY gain map；多窗可做离散区域，不代表连续二维修正或独立显示硬件平面。开发者声称无额外延迟，但无可复现数字。进一步，[#5994](https://github.com/waydabber/BetterDisplay/issues/5994) 开发者称 macOS27 区域脏标记优化可能导致应用饱和度等滤镜时的部分视频漏更新，采用 workaround；[12月4日 #6161](https://github.com/waydabber/BetterDisplay/issues/6161) 又提供按屏幕开关以选择只刷新变化区域，5.4.0/5.4.1 发布记录确认存在，默认关以避免部分游戏/视频冻结。[当前指南](https://betterdisplay.pro/guide/interface-reference/settings/displays/display/image-adjustments/) 明确只适用于全屏 compositor filter，不适用自流和滤镜小窗。这证明成熟第三方实用软件也会在系统区域刷新省 GPU 和画面正确性间取舍；并未公开底层参数或证实是 C109 静态 alpha 的优化。另 [#6046](https://github.com/waydabber/BetterDisplay/discussions/6046) 有 M4 Max 外屏 Safari 视频卡顿的用户报告，开发者仅称5.3.x已修复、无机制说明；不把它当作独立延迟验证。新产品正控写入 LX-01，不建议购买、安装或新增重复本机实验；现有程序和用户设备未操作。下一轮重点探索实际公开 CALayer 或正常应用可用的区域刷新控制、与现有静态 alpha 的差异；找不到直接实现则不猜私有调用。

- 16:40 追踪实际修过 WindowServer 调度/直送问题的两个项目，证据比仅查 SDK 更具体。① [Telegram macOS #539](https://github.com/TelegramMessenger/telegram-macos/issues/539)：Mac16,7、27.2.1 在惯性滑动 120.6fps，但频繁触控板双指接触时报告 P99 帧间隔 100ms。原报告展示两帧中 WindowServer 自身工作约5.5–7.6ms、推迟约91–92ms；降低透明效果仍有长间隔，Safari 同条件无事。维护者 12/7 回应说，手指接触触控板中止持有80–120Hz请求的惯性动画后，剩余 display link 请求不足以维持高刷新；下一版修复拟在触控板手势期间持续申请刷新率。未获得修复后复测，不能将其当 C109 观察，更不建议全局不停重绘或强制刷新。② [Mozilla #1941693，comments 30–36](https://bugzilla.mozilla.org/show_bug.cgi?id=1941693#c33) 开发者在 27.3 M1 Max 上，对30fps全屏视频停止闲置 AVSampleBufferDisplayLayer 时基、清理第一帧残留的静态 contents、提前按时间戳排队视频帧（三个 patch D346020/21/22），WindowServer CPU 从播放44%/暂停32%降至约7%/3%；M5 Max 从20%/17%降至10%/3.5%。其中残留静态 contents 与失去 detached 模式同现，三项修改后 developer trace 见 detach_layer 及无 window composite；无 HDR/DRM、A/V 时延等完整验证，patch 页面当前不能读取，也未确认发布合并。这是开发者的测量和补丁描述，不是本机独立复现；100ms视频预排队不能用于低延迟交互。C109 没有视频时基/逐帧 enqueue，保留全屏遮罩也不能清空内容来恢复直送。另 [Mozilla #1491456](https://bugzilla.mozilla.org/show_bug.cgi?id=1491456) 历史 macOS 路线明确从一个频繁修改的大 CALayer 改为局部更新 tile；这只针对被修改的 layer，当前静态 C109 没有该更新行为，不能推出再切更多遮罩可以降低延迟，不增加这项实验。实际优化目标是保持正确的系统调度与直送，而不是盲目缩小纹理或提高常驻活跃度。现仍未见本地 Codex 新提交；LX-08 待实机，下一步考察正常 Core Animation 提交和非录屏呈现反馈的历史/现行公开接口，有助区分已合成窗口实际增量。

- 16:10 追查普通桌面本身的延迟，找到比全屏 Metal 基准更贴近 Nathan 日常办公的实际外部证据。[Peeknext 原开发者报告](https://peeknext.com/research/investigating-macos-latency/) 对同一 Qt 窗口比较普通系统启动 vs Terminal 直接执行：60Hz P95 37.742 vs 20.500ms，100Hz 31.182 vs 20.623ms。M4 Air macOS 26.6.1 的 BBEdit（38.176 vs 22.685ms）/Xcode（40.122 vs 27.233ms）等也有差异。报告说使用外部 Keypress.sh 每轮200输入，应用 paint 通常低于1ms；本轮无法访问独立工具站核实其实现，无原始样本复算。该作者也观察到 M2 Pro 100Hz 鼠标活动/静止的 P95 18.030/36.406ms，原因未确定。这使启动环境、输入/空闲状态成为普通窗口延迟对照必须固定的因素，而非新优化 API；不推断 M4 C109 增量或因果机制。另 [zgx 框架作者的 2026-10-27 试验](https://github.com/zeronsh/zgx/blob/main/docs/benchmarking.md#frame-pacing-a-capture-changes-it) 用自身呈现回调计数：M5 120Hz CAMetalLayer 有/无 ScreenCaptureKit 捕获分别跳帧6.18%/0.08%（各3次启动），M1 Max tiles 12.19%/0.16%（各6次）；不能把录屏时的结果当未录屏桌面。报告中无捕获时两台的 presented interval P99 均8.33ms，说明 120Hz 已合成动画可以稳定刷新，却不证明输入延迟或 C109 无额外一帧。与已有 LX-08 配合，保持同进程交替开关遮罩、固定启动上下文和输入状态、记录空闲首帧与连续交互；不新增全套重复试验，详见 [LX-08 交接](LOCAL_EXPERIMENTS.md#lx-08当前最高优先遮罩延迟究竟来自直送丢失还是合成负担)。未见本地 Codex 新提交。没有找到 C109 可正常调用的全局低延迟开关；若普通桌面同状态配对无稳定增量，保留现有方案。下一轮优先查实际桌面 AppKit 提交/呈现反馈及可用系统优化，不再搜已经证实只适用于自有 Metal 应用的 swap-chain 参数。

- 16:11 补充硬件延迟路径：此前已有 SPUC/PCC 功能原理，这次发现新证据是**它们可以怎样在显示扫描的内存带宽预算内工作**。[Apple US10713748B2](https://patents.google.com/patent/US10713748B2/en) 图2、9、10，权利要求8/11/14：显示管线 DMA 在同一周期分别读取画面与处理数据；SPUC 读取低采样空间偏移图，BIC 读取低采样增益图，带宽预算取决于地图规模、XY 采样比例和行扫描时间。后续引用它的 [US11875427B2](https://patents.google.com/patent/US11875427B2/en) 图7–9 描述 BIC 使用每颜色分量二维 LUT，实时内存通道保障处理需求。与软件遮罩不同，设计上可以在输出处理阶段直接消费独立参数图，而非必经一次额外 GPU 全屏合成；不能由此证实没有额外固有处理延迟或 M4 使用这些模块。BIC 在专利中为老化补偿，SPUC 电压偏移也不同于任意用户 RGB 增益。尚无正常用户配置入口。下一步只追 M4/其他实际实现中的正常已公开参数装载或显示能力，不靠专利名称推断可写、也不做受保护路径逆向。

- 15:40 继续查现代系统实际交付的 HDR 合成优化，找到 Chromium 可查的真实迁移，而非仅专利。[Chromium b2dfc190](https://github.com/chromium/chromium/commit/b2dfc1900d044d6f9036d4a99eaad957aeb05106) 为 macOS 26+ 加入 CALayer.contentsHeadroom / preferredDynamicRange，初始 feature 默认关闭；[现 main 固定版本 84109739 L57–66](https://github.com/chromium/chromium/blob/84109739e2ff52d2a9d83fe913d3455ee830408b/ui/accelerated_widget_mac/ca_renderer_layer_tree.mm#L57-L66) 已默认开启，[L939–944](https://github.com/chromium/chromium/blob/84109739e2ff52d2a9d83fe913d3455ee830408b/ui/accelerated_widget_mac/ca_renderer_layer_tree.mm#L939-L944) 跳过过去的 HDRCopierLayer 路线，[L1400–1465](https://github.com/chromium/chromium/blob/84109739e2ff52d2a9d83fe913d3455ee830408b/ui/accelerated_widget_mac/ca_renderer_layer_tree.mm#L1400-L1465) 普通 IOSurface 直交 CALayer.contents 并为 HDR/SDR 设各自内容 headroom。旧 [HDRCopierLayer L418–519](https://github.com/chromium/chromium/blob/84109739e2ff52d2a9d83fe913d3455ee830408b/components/metal_util/hdr_copier_layer.mm#L418-L519) 明确需要 nextDrawable、独立 Metal render pass、提交后 waitUntilScheduled 再 present。故 macOS 26+ 已允许浏览器避免自身额外的一次调色复制任务，这是实际源码路径改变，但不表示 WindowServer 停止合成、没有其他 GPU pass，也不测出减少几帧。C109 本来是持续缓存的黑 Alpha layer，没有 Chromium 这种逐帧自己的 HDR copy，不能靠照抄属性来解决遮罩延迟。[Apple 新 HDR 渲染指南](https://developer.apple.com/documentation/coregraphics/adopting-advancements-in-hdr-image-rendering) 的 headroom/dynamicRange/元数据均作用于给定内容、图层或绘制上下文，不接受任意位置的系统输出增益图。追溯 [Apple US10403214B2](https://patents.google.com/patent/US10403214B2/en) 及 [US10963998B1](https://patents.google.com/patent/US10963998B1/en) 的早期 SDR/HDR 参数路径，主要独立调整黑/参考白/高光等级，而不是用户 XY 表；[US20230196524A1](https://patents.google.com/patent/US20230196524A1/en) 是 Google 的混合动态范围分类 LUT，仅作不同厂商对照，不能归为 Apple 技术。结合 15:37 已完善的 LX-08，当前不为办公遮罩重构，先辨别日常增量；没有发现同一层支持第三方任意空间增益的正常入口。保留现代 tone mapping 的空间设计证据，暂时收束仅靠 headroom API 找全局空间入口的方向。后续优先从其他正常原生合成/显示硬件路径找改变现有结论的实现。

- 15:41 同一问题的真实办公软件反例：[Zed 2024 技术复盘](https://zed.dev/blog/120fps#triple-buffering) 在 M2 的直送模式出现滚动掉帧，M1 改全屏才能复现；开发者定位到 `presentsWithTransaction` 配合 `waitUntilCompleted` 造成主线程等待显著加长。先改等 scheduled 并维护多实例缓冲后，仍受 ProMotion 刷新率调度影响；最终 [#7583](https://github.com/zed-industries/zed/pull/7583) 在普通帧改用 `command_buffer.present_drawable`/commit、避免主动阻塞，启动或调整尺寸才恢复事务同步，开发者报告恢复 120fps。2026 年 [#46728](https://github.com/zed-industries/zed/issues/46728) 又有 M1 macOS26.2 的个案（全屏 60fps、窗口 120fps），未有充分独立复现，不据此归因系统。意义：对事件驱动的办公应用，是否更顺畅会受应用自身提交模式、VRR 及 CPU 等待影响，并不由是否直送单独决定。现 C109 的静态黑 Alpha 无每帧主动提交，不能照抄 Zed 的源代码修改；LX-08 的自有探针需保持 presentsWithTransaction、wait 策略、回调驱动、帧率及负载一致，不能把测量工具自身的行为差当遮罩普遍代价。暂无新的正常全局输出接口，不需要另做 Zed 跑分。

- 15:10 找到直接与日常窗口延迟相关的可复查外部实测，而非仅官方说明。[rrva/metal-display-link-pacing 固定版本 51c1c0e](https://github.com/rrva/metal-display-link-pacing/blob/51c1c0ee03f005923825562a54bfed85a4baa644/README.md#results) 在 M2 Max、macOS 27 beta，外接 60 Hz LG 上，以 CAMetalDisplayLink 的回调到 drawable presentedTime 衡量：普通窗口 66.5 ms，原生全屏 49.8 ms（差 16.7 ms）；同一台机器内屏 120 Hz 上，普通窗口与全屏的中位数均为 41.5 ms（普通 113.3–114.4 fps、全屏 118.8 fps）。内屏 producer/thread/sRGB/large 普通窗口与 fullscreen producer/thread/sRGB 并非完全同参数（large flag 不同），故不是严格配对实验。源码 [记录器和呈现回调](https://github.com/rrva/metal-display-link-pacing/blob/51c1c0ee03f005923825562a54bfed85a4baa644/Sources/PacingRepro/main.swift#L177-L188)、[汇总 L446–488](https://github.com/rrva/metal-display-link-pacing/blob/51c1c0ee03f005923825562a54bfed85a4baa644/Sources/PacingRepro/main.swift#L446-L488) 确认测的是应用 drawable 时间戳，未用高速度相机；41.5 ms 包含系统提前约五帧调度，不是鼠标到光子。代码用最大刷新率估计丢帧，ProMotion 下并非真实逐帧刷新；文档只有报告汇总、未独立复跑，不证明硬件直送或 M4 行为。更重要的是，内外屏的窗口与全屏差值并不一致，不能预设普通桌面固定多一帧。另一个原生 AppKit 对照来自 [OmacVM 实测](https://github.com/gillesgoetsch/OmacVM/blob/f8ecce65f6990cbe9f5a1f531b17061cf65a8f6f/docs/architecture/graphics.md#L1352-L1367)：M4 mini 60 Hz 虚拟显示，按键事件到独立窗口捕获的首次变化中位数 16–19 ms；[inputlat.swift](https://github.com/gillesgoetsch/OmacVM/blob/f8ecce65f6990cbe9f5a1f531b17061cf65a8f6f/tests/graphics/pacing/inputlat.swift#L51-L56) 用 ScreenCaptureKit 的 displayTime，[独立窗口过滤](https://github.com/gillesgoetsch/OmacVM/blob/f8ecce65f6990cbe9f5a1f531b17061cf65a8f6f/tests/graphics/pacing/inputlat.swift#L101-L107) 不含其他应用遮罩，不能拿它验证 C109。两例说明呈现回调、显示服务与实际输入到光子不能混用。当前判断：保留现用全屏高精度 C109，不因为历史 C103 全屏 8.3 ms 就重写办公遮罩；LX-08 仍是直接验证当前 M4 日常增量的既有任务。无本机调用，无新正常写入或全局叠层接口；继续查原生显示级处理与普通桌面合成性能的实际实现。

- 15:37 [LX-08](LOCAL_EXPERIMENTS.md#lx-08当前最高优先遮罩延迟究竟来自直送丢失还是合成负担) 补充同一探针内的时间分解：记录系统预计呈现相对回调的提前量、drawable 实际相对预计时间的差、应用 GPU 结束到呈现的时间、内容年龄及掉帧，不能仅以回调到呈现多一帧断言真实输入延迟增加。已有 C103 摘要没有确认原始逐帧字段，优先复用原始记录，缺字段再等原计划实验，不增加一次重复跑分。软件时间戳不替代光学测量。继续找正常全屏输出增益，而非仅完善测量。

- 15:12 进一步找到近年的系统级空间增益设计：[Apple US12567364B1（2026-03-03，图2–4，权利要求2–9、16–17）](https://patents.google.com/patent/US12567364B1/en) 和 [2026 续申请 US20260171011A1](https://patents.google.com/patent/US20260171011A1/en)。它并非 HDR 照片 gain map，而是同屏 SDR/HDR 时在 HDR 高光附近生成位置相关增益，乘 SDR 内容，保留黑位，并可对增益图做时间滤波；说明还考虑活动窗口、应用类型、全屏与分屏。与目标最相关的是系统混合不同动态范围时可以考虑空间增益，不是局限于单一应用的色彩变换。与目标不同的是此图按 HDR 高光生成、目的为提亮邻近 SDR，并不提供任意静态校准图，也没有量产或第三方接口证据。后续沿专利的混合动态范围 remapping/tone mapping 路径寻找正常可配置的空间参数或已有实现，若仍只有内容衍生图或全局标量则收口。不再重复已研究的 ABG（2026 授权版 US12706011B2 对应已读 US20240078949A1）；另一篇 US11936844B1 的二维预处理实为多视区柱镜显示，不作为本机候选。

- 15:11 继续寻找全屏遮罩之外的正式架构，发现 Apple 早在 2004 年的 [US20050285866A1，图 7A/7B 与说明](https://patents.google.com/patent/US20050285866A1/en) 就明确将 LCD 全屏亮度不均作为系统级 GPU 校正的用例：普通窗口先合成到 assembly buffer 235，最后一道系统输出传输到 frame buffer 245 时进行空间滤波（700/705/710），与窗口级 below/on/above-effect 有明确区别；提出滤波速度至少须跟上输出扫描。原申请状态 abandoned，但同家族 [US8144159B2](https://patents.google.com/patent/US8144159B2) 同样记载此架构。其后 [Apple US10636392B2（2018，图 6、10、11，权利要求 1–5）](https://patents.google.com/patent/US10636392B2/en) 将改变区与坐标变换、空间处理所需输入范围联动：在适用条件下只取/处理需要更新的图像区域；这至少表明设计上静态空间滤波与部分更新并不矛盾。对当前方案，固定局部乘法 g(x,y) 理论上不扩大改变区（输出逐像素只依赖对应输入及静态 g）；因此下一项有效证据是现代显示输出路径是否有可正常配置的最后一级空间处理，而非让 C109 不断重画或将透明遮罩切成更小片。两份专利均不证明 M4 或 macOS 已实现该用例，更不是一个调用接口；尚未发现可正常调用的自定义全屏 GPU 滤波 API。公开 Quartz Display Services 列出的 gamma、fade 等不能替代空间增益。无本机操作。

- 14:40 继续跟踪日常桌面与全屏视频的呈现差异，发现成熟应用有两层不同的合成优化，不能都叫硬件直送。Chromium [2023 具体 commit f593ba5](https://github.com/chromium/chromium/commit/f593ba5d9c1bb9186b26ef345f800dd78d420c6c) 因为 AVSampleBufferDisplayLayer 与 IOSurface CALayer 切换引发闪烁，默认关闭其 FullscreenLowPowerBackdropMac 优化；[140.0.7278.1 固定版本](https://chromium.googlesource.com/chromium/src/+/refs/tags/140.0.7278.1/ui/accelerated_widget_mac/ca_renderer_layer_tree.mm#43) 及本轮读取 main（blob baeed604d8ca8a305801657f1cfe1132781ce8ec）依然默认关闭。`WantsFullscreenLowPowerBackdrop` 另外要求视频以上没有别的图层、视频不透明；不满足则可降级的 AV 层改回普通 CALayer。与此同时 [Chromium CoreAnimationRenderer 实现](https://chromium.googlesource.com/chromium/src/+/1b7db44a3aff574ddd8fe264f5a689864b66c8f4/components/viz/service/display/ca_layer_overlay.cc#304) 默认启用，能把合适的浏览器绘制元素交给系统 CALayer；[具体成功分支](https://chromium.googlesource.com/chromium/src/+/78c5271178ef3a69bf12d5995ae89141310945fa/components/viz/service/display/overlay_processor_mac.cc#76) 省掉浏览器自己的根 RenderPass，不是跨应用硬件平面，系统仍决定最终合成。意义：连全屏网页视频也可能本来就没走特定的低功耗 detached 路径；不能把 C103 的全屏 Metal 一帧差应用到普通浏览器。这个结论来自源码默认值，不是对 Nathan 当前 Chromium、Safari 或 M4 的实际扫描模式判定（系统仍可能采用其他优化，运行配置也可能有变化）。另核对 e-dream 客户端公开性能 issue，其 GPU 驻留差只能作功耗线索，关于必须 BGRA8/native size 的推断与 Apple 官方支持 RGB/硬件缩放说明冲突，未当成可靠接口证据。未找出全桌面硬件平面分配入口，未进行本机实验。保留 LX-08，优先用当前正常已合成办公窗口的增量定是否有必要付出更大工程成本；同时继续寻找原厂/正常显示级补偿途径。

- 14:41 进一步查视频平面能否承载高精度透明遮罩：[Chromium io_surface.cc](https://github.com/chromium/chromium/blob/main/ui/gfx/mac/io_surface.cc#L135-L268)（核对 blob `67f4734cc3fa5adc0fced675fe0c6207eb26c815`）的 AVSampleBuffer 候选格式仅标记普通 8/10-bit 双平面 YUV；当前 C109 相近的 64RGBAHalf 不标记，带 8-bit 单独 alpha 的 NV12A 三平面也不标记。对照 [Apple HEVC Alpha 标准](https://developer.apple.com/av-foundation/HEVC-Video-with-Alpha-Interoperability-Profile.pdf#page=5) 透明度编码至 255，和 [Apple WWDC HEVC Alpha](https://developer.apple.com/videos/play/wwdc2019/506/?time=358) 的透明视频正常参与图层合成，未给出独立显示平面的承诺。故把 C109 转成透明视频并不是有证据的直送方案，且可能损失精度。Chromium 只说明自身候选选择，不是 AVFoundation 的完整支持矩阵；没有设备实验，不声称所有透明 AV 图层都不可用。继续优先找直接输出通道，不重复 PiP/透明窗口已排除的试法。

- 14:12 Nathan 明确先解决全屏遮罩延迟，硬件 PZA 转为次要候选。继续查到 [Apple Metal 工具团队官方说明](https://developer.apple.com/videos/play/tech-talks/110339/)：重叠 UI 或额外图层导致的 composited path 可能增加呈现缓冲，直送减少缓冲；说明 C103 一帧差更像合成路径而非纹理计算的假设有独立依据。新 [macOS 27 metalperftrace](https://developer.apple.com/videos/play/wwdc2026/388/?time=189) 支持事后采集、按应用筛选并输出 JSON，可避免依赖额外 HUD 改变被测合成状态；官方 overview 示例有 GPU 时长与 nextDrawable 等待，不保证有 present-delay 或直送指标；[Apple HUD metrics](https://developer.apple.com/documentation/xcode/understanding-metal-performance-hud-metrics) 明确区分帧间隔与呈现延迟。新增 [LX-08](LOCAL_EXPERIMENTS.md#lx-08当前最高优先遮罩延迟究竟来自直送丢失还是合成负担)，复用已有探针，比较直送全屏和已合成普通窗口的遮罩开关增量。若只有前者多一帧，直接排除缩纹理或重绘优化为核心任务；否则再追共同排队/合成成本。另查 [CAMetalDisplayLink.preferredFrameLatency](https://developer.apple.com/documentation/quartzcore/cametaldisplaylink/preferredframelatency)，1/2 帧只针对本应用的渲染，且系统可额外延迟，不能作为全部桌面的降延迟入口。没有安排实机操作。下一轮重点寻找能正常应用到独立显示平面或整屏输出级的 API 与真实示例，不再重复自有应用局部或 GPU 精度比较。

- 14:19 Nathan 明确：如果普通桌面本身延迟变化不可预料，则不必为微小差异重构；关键是 C109 是否使普通已合成桌面持续多一帧。[Apple Understanding hitches](https://developer.apple.com/documentation/xcode/understanding-hitches-in-your-app) 明确通用 UI 管线可在双/三缓冲之间切换，三缓冲也可为低功耗 GPU 模式留更多时间；不同刷新率以及低延迟模式亦影响渲染时序。此为通用设计说明而非所用 M4/WindowServer 的实测。LX-08 的判定应比较同模式配对分布、实际帧间隔、是否持续增加完整一帧，不能把非固定桌面基线或历史 C103 的全屏差值当成日常使用的增量。若已合成场景只多极小混合成本、无稳定额外帧，则保留 C109，不为普通办公做没有收益的重构；继续研究真正可行的正常直送叠层路径。

- 14:19 新增针对延迟的硬件格式依据：旧代公开 [Asahi plane.c L537–555、L628–660](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/plane.c#L537-L555) 在支持相应固件格式时将 ABGR16161616F 列为真正的 overlay 格式（非仅主平面），并允许预乘 alpha；[L210–227](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/plane.c#L210-L227) 将其映射为浮点 DCP surface 格式。旧版 12.x 的公开列表没有该格式，不能外推代际；且不是 J604/macOS 已验证调用接口。意义：没有理由先降为 8-bit 或 ARGB2101010 来争取直送，后者 alpha 只有 2 位，按目前最大 alpha 0.104 甚至无法表示非零有效遮罩，8-bit alpha 首级对应现 gamma 模型约 0.86 个百分点亮度衰减。若找到正常平面提交能力，应优先保留 FP16 增益纹理和全屏；目前仍缺 macOS 正常第三方平面分配，不把公开 Asahi DRM 支持当成可调用 macOS API。

- 14:10 针对 Nathan 的全屏优化问题核对到新的公开依据与实际应用代码：[Apple Metal 全屏窗口指南](https://developer.apple.com/documentation/metal/managing-your-game-window-for-metal-in-macos) 明确 Apple Silicon 多数情况下允许全屏、不透明 RGB CAMetalLayer 直送显示硬件（支持 RGB 格式，硬件缩放），不是任意透明跨应用层。这和此前 C108 的透明叠层导致原应用 IOSurface 不再直接提交的实测一致。新候选是**在已有应用最后一次渲染里直接乘空间增益**，而不是单独再开一个 Metal 遮罩窗口。核对 [Moonlight-Qt 9cbba10 的 VTMetalRenderer](https://github.com/moonlight-stream/moonlight-qt/blob/9cbba106ad817f895b2337f81017451a178c425d/app/streaming/video/ffmpeg-renderers/vt_metal.mm#L477-L569)：VideoToolbox 解码平面经 CVMetalTextureCache 导入，现有 fragment pipeline 完成颜色转换，写入同一 drawable 后提交；SDR 与 PQ 的颜色编码及输出格式在 [L236–257](https://github.com/moonlight-stream/moonlight-qt/blob/9cbba106ad817f895b2337f81017451a178c425d/app/streaming/video/ffmpeg-renderers/vt_metal.mm#L236-L257) 区分。若确实需要全屏远程桌面，可把物理位置相关增益合并进现有绘制（按颜色传递函数处理，不能直接把 PQ 码值乘增益），理论不必增加整屏中间帧或遮罩窗口；不证明该客户端当前直送或实际额外延迟为零。它是远程客户端/自有全屏应用的可行设计，不是所有 macOS 应用、菜单栏和 Spaces 的系统通用补偿，不能替代 C109 全屏覆盖需求。Apple [Quartz 独占显示文档](https://developer.apple.com/documentation/coregraphics/cgdisplaycapture(_:)) 同时排除了把 exclusive display capture 当普通全桌面输出滤镜的解释。仍未识别正常可用的全系统后处理接口；私有窗口 API 的存在不等于能配置显示硬件空间增益。下一轮返回 PZA，优先实际面板校准或可正常用的背光证据，不因局部软件优化转移主线。

- 13:40 回到软件画质候选，新增更明确的原厂依据：[Apple Tech Talk 10023](https://developer.apple.com/videos/play/tech-talks/10023/?time=663) 明确 Pro Display XDR 的 HDR 路径将 UI 和视频解码为线性光，在 EDR 空间合成后映射到显示器 PQ 输出；SDR 参考模式只说明映射到共同的合成表示。现用 C109 的 alpha=1−g^(1/2.2)，最大 g=衰减 21.43% 对应 Alpha=10.384%。以已核对的现行配置统计推算，如果走理想线性光混合，平均/最大衰减是 4.874%/10.384%；如果走 gamma 2.2 编码域模型，分别为 10.313%/21.431%。差别为约 5.44/11.05 个百分点，不是旧照片重拟合或当前面板实测。它比 16 位纹理的量化更值得确认；不能从 Apple 外屏的架构说明直接断言 M4 独立窗口相同混合方式。结合 [Apple 现行校准测试图](https://support.apple.com/en-au/105101) 和公开 [EDR headroom](https://developer.apple.com/documentation/metal/determining-support-for-edr-values)，添加 [LX-07](LOCAL_EXPERIMENTS.md#lx-07软件画质优先c109-的-sdredr-衰减一致性)：后续若本地有兴趣，在固定条件自有 SDR/EDR 场景同位置比较普通遮罩开关的光学比值与高光/色阶保持；不由 screenshot 或 NSScreen headroom 推出物理位深，未安排任何本机操作。当前未发现新写入口；保留 PZA 主线，继续找真正改变合成路径的正常接口，而非重复降纹理大小。

- 13:37 Nathan 临时授权连接在线 Mac 只读核对当前软件；现为 NotchBalance 1.5.5（build 12）、C109 超高档、100% 强度。见[新证据：C109 软件精度和合成审查](evidence/c109-software-precision-and-composition.md)。实际是 Float32 源网格（800×520，36% 衰减范围的 10 位编码，608 个值）、16 位 Alpha 黑色纹理、RGBA16Float 图层提示；旧 8 位蒙版量化试验不代表现行版本。原有 C103 性能日志确有六对软件呈现时间多 8.3 ms，而非 C109 端到端延迟。实际 C109 全屏所有节点均衰减，保持全屏是用户硬性要求；固定抖动可能大于本身量化误差，最终显示精度未证实，不擅自移除。对当前图独立离屏比较 800×520 直接放大与全分辨率无抖动纹理，16 位 Alpha 读回平均相差 2.145 码，最大 58 码；源纹理由 45.31 MiB 降 3.17 MiB，但静态缓存本来不重算、并未解决合成延迟，用户明确不是主要优化。持续并行探索正常可调用的独立硬件叠层／输出空间增益，以及软件画质、HDR、显示坐标与真正功耗改善，保留 PZA 主线。未修改本机软件、配置或硬件，不上传原始增益数据。后续无授权不另行操作本机。

- 13:10 本机无新增记录。继续寻找 PZA 出厂测量究竟是电学还是光学标定，找到一个比一般 LED 驱动资料更近的供应链先例：瑞仪光电（Radiant Opto-Electronics）在 Apple 的[2015 Supplier List 第 13 页](https://www.apple.com/anzsea/supplier-responsibility/pdf/Apple_Supplier_List_2015.pdf#page=13) 中有明载，其[2022 永续报告第 57 印刷页](https://esg.radiant.com.tw/downloadDataS?file=2022+%E7%91%9E%E5%84%80%E5%85%89%E9%9B%BB%E6%B0%B8%E7%BA%8C%E5%A0%B1%E5%91%8A%E6%9B%B8_%E8%8B%B1%E6%96%87%E7%89%88_%E9%9B%BB%E5%AD%90%E7%89%88.pdf#page=59) 确认 2021 年开始量产 Mini-LED 背光；[2024 企业网站转载报道](https://esg.radiant.com.tw/story_detail?id=163) 将其称为 Apple 主要背光供应商。其两件同期优先权专利分别给出了不同校准对象：(1) [US11804189B2](https://patents.google.com/patent/US11804189B2/en)，2021-11-18，图 3、5 与权利要求 4、6–7，据电流表或功率表测得的实际电学量做训练，随后从单次电流测量预测多档电流偏移，TCON 求局部调光目标，MCU 保持偏移表；这个方法的训练目标是电流而非逐区光学均匀度。(2) [US12033591B2](https://patents.google.com/patent/US12033591B2/en)，2021-11-16，图 3–8、表 1，单元出光亮度测量、高端参数校正和分段 PWM 曲线分别建表，可共享候选转折点但仍进行其他单元的测量，再通过 MCU 在正常局部调光下插值。两个方案来自同一厂商且发明人重叠，不能把电学电流补偿表视作光学反向亮度图。它与 SID 2022 提到 Apple 的机器学习逐屏校准有技术上具体的相邻线索，但没有来源证明两项专利在 J604 使用、二者串联、S3–S6 的训练目标或数据实际来源。现阶段新结论是厂商确有分离的电学电流误差与光学亮度响应校准候选；不据此把 S6 数值等同为光强或软件过补偿，不提供未知硬件写入方案。下一步优先查找明确涉及该代面板标定数据来源的公开厂商披露，若无则回到正常接口的可行性，不重复拟合旧图。

- 12:40 本机无新增记录。查到与刘海直接相关的原厂直下式背光设计，而非一般屏幕边缘专利：[Apple US20240126120A1](https://patents.google.com/patent/US20240126120A1/en)（优先权 2021-09-23；同族 [US20230091389A1](https://patents.google.com/patent/US20230091389A1/en)）。图 6–8 明确讨论缺失 LED 后刘海周边亮度下降，并在刘海左右设置光回收反射片或连续/分段反射壁。图 9A–C 描述左右膜层定位与粘接、支架及泡棉，图 10 区分背光膜边缘反射与斜视蓝边。更关键的是图 28：允许最上排分区匹配刘海高度、刘海下方第二排缩小分区高度，左右外侧分区宽度也可缩小；LED 间距可保持一致，亦可在边缘减小。它表明分区逻辑矩阵并不自动意味着等物理面积、等光扩散或相同 LED 布局。这与 PZA 日后解读直接相关：不能仅据 56×36 索引把刘海附近的驱动补偿一对一投射到面板亮度。原厂 [2021 MacBook Pro Recycler Guide 第 22 页](https://images.apple.com/ca/recycling/recycler-guides/pdf/products/laptops/MacBook_Pro_14-inch_16-inch_2021_Recycler_Guide_English.pdf#page=22) 确认真实早代 LED 阵列本身有刘海缺口，但公开资料仍不足以确认 J604 的分区物理尺寸、反射片实装、反射率或左右差来源。此轮新增了具体光学与分区几何候选，不是证明 M4 原厂 PZA 过补偿，更未发现自定义写入接口。下一步转向真实面板几何资料与公开正常使用接口，仅在新证据能缩小问题时继续；不拆机或重新做旧照片拟合。

- 12:40 汇报后继续检查物理证据：[Device Repair Guy 2024-07-15 A2442 维修记录](https://devicerepairguy.co.nz/macbook-pro-a2442-display-backlight-repair/) 是真实早代 14 英寸模块的作者现场观察，报告约 36×56 个四 LED 单元；[原始全景](https://devicerepairguy.co.nz/wp-content/uploads/2024/07/Backlight-With-Mac.jpg) 确认背光板刘海缺口，[原始近景](https://devicerepairguy.co.nz/wp-content/uploads/2024/07/Backlight-Detail.jpg) 看见隔开的四 LED 光学单元。但全景透视明显，刘海近区不足以测量节距，近景不在刘海附近；不能用它确认图 28 的非等距布局，亦不能外推 A3112。核对 [A3112 商家扩散膜页面](https://placedumac.com/fr/ecran/3904-diffuseur-retroeclairage-mini-led-pour-macbook-pro-14-a3112-a3401-a3185-a3434-2025.html) 的图像仅为普通笔记本示意图，无实物几何，暂不重复追零售页面。

- 12:10 本机无新增记录。沿刘海附近与边缘光学结构查到较直接的原厂技术先例：[Apple US20220334432A1](https://patents.google.com/patent/US20220334432A1/en)（2021-04-16 优先权；图 18、20–23、26）描述在增亮膜边缘以逐渐减少的黄色油墨密度吸收额外蓝光，也可配合透明油墨控制摩擦。它是物理、位置相关的颜色校正，并非电流表或软件遮罩；文中两列边缘单元仅为示例，未写明刘海或 J604 采用该膜。[Apple US11294236B2](https://patents.google.com/patent/US11294236B2/en) 图 11–15 另描述光学间距因制造、热形变而改变时通过传感与像素增益调整亮斑，不是直接控制 LED 电流，亦无 M4 实装证据。行业实际材料：[SID Information Display 2022 获奖技术说明](https://doi.org/10.1002/msid.1303) 对第一代 Liquid Retina XDR 确认有定制匀光结构／膜材、M1 联合处理背光与 LCD、逐屏工厂校准借助机器学习提高精度与生产节拍；不提供训练数据、目标测量或 J604 的具体算法。[BrightView 2022 技术白皮书](https://cn.brightviewtechnologies.com/pdf/BrightView_Technologies-Mini_LED_Whitepaper.pdf) Color Edge Mura 小节也列出渐变光学膜和荧光涂层作为周边色差修正方法，独立支持这种制造技术存在（并非 Apple 供应商证明）。[iFixit 2021 X 光拆解](https://www.ifixit.com/News/54122/macbook-pro-2021-teardown) 只确认该代真实刘海附近组件和阵列，未能识别渐变膜或传感器。由此，不能将边缘色差都归入 PZA；光学补偿和数字校准需要独立理解。下一步只在获得原厂实际测量方法或公开正常调节依据时推进该分支；不施压、不拆机、不复算旧图、不因专利推断 M4 已具备写入口。

- 11:40 本机无新增记录。本轮把「用户开关」与「用户现场重测并写入校准」区分开，找到了量产 Mini-LED 的后者：[ASUS PA32UCXR 官方规格](https://www.asus.com/us/displays-desktops/monitors/proart/proart-display-pa32ucxr/) 确认 2304 区 Mini-LED、内部 scaler 保存校准配置；[macOS 版 ProArt Calibration 官方流程](https://www.asus.com/ph/support/faq/1049154/) 步骤 4、7、8 确认支持 3×3／5×5 多点均匀度校准，实际移动色度计测量，再保存至用户或指定预设模式。这比既有 OSD 均匀度开关证据多了一层正常用户重测、保存链；但 HDR 校准跳过空间步，且该机手册已有 Dynamic Dimming 与 Uniformity 的互斥条件，不能满足本项目完整目标。另有 [ViewSonic Colorbration+ March 2026 Rev 1d](https://manuals.viewsonic.com/index.php?title=Colorbration%2B&oldid=63278) 的 3×3／5×5／7×3 与 CAL1–3 显示器校准槽，配套 [VP2786a-4K OSD](https://manuals.viewsonic.com/VP2786a-4K_On-Screen_Display_Menu_Tree) 用户模式确有 Uniformity 开关；未确认其 Mini-LED／HDR 下的兼容性或内部空间表格式。两者证明厂商可通过受支持的软件提供用户空间校准与选择，不证明能任意输入系数或调整分区电流。这些稀疏测量网格也不能直接视为 2304/2016 个分区逐个标定。M4 仍缺同类用户空间校准能力；不建议把其他屏的工具用于内屏。下一轮只追确有新增价值的目标机正常接口或实际效果证据，不重复比较已排除的通用调光开关。

- 11:10 本机无新增记录。重新追查是否存在独立实际电流观测：Apple [US20260253561A1](https://patents.google.com/patent/US20260253561A1/en) 图 17–20／相应说明把 LED 老化补偿所需电流与温度的来源分别写成传感器测量或根据驱动量估计；18×18 温度图与电流统计因此不能自动视为传感器实测。另一 Apple [US12073782B2](https://patents.google.com/patent/US12073782B2/en) 图 9–10、权利要求 14 描述以已知电流下的正向压降测温，但没有 J604 实装证据，也不是正常运行电流读数。外部热像的研究 [Glavaš 等（2020）](https://doi.org/10.1002/jsid.951) 在 LED LCD 电视确实可定位故障热点；厂商 [Nichia 热测指南第 9 页](https://www.nichia.co.jp/led-ld/api/data/spec/tech/SP-QR-C2-230307-1-E_Thermal%20Design%20Considerations%20for%20the%20Nichia%20NVSW719AC%20LEDs.pdf#page=9) 明确覆盖光学件时不能直接测 LED 表面温度。因此外部热像可作为故障线索，但不具备直接归因 PZA 的条件，暂不采购设备或提出新补采。未发现目标机独立电流传感器读数或用户调节功能；下一轮优先拓展有实际正常配置能力的二维补偿方案，不重复追同一统计量。

- 10:40 本机无新增记录。对照 [J604](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j604.md)、[J713 M4 Air](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j713.md)、[J413 M2 Air](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j413.md)、[J700 Neo](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j700.md) 的 Aurora 零件表，四者固件均标示 DP855（非实物确认）；普通 LED 背光机型也有该标示。供货商 [Parade 2024 投资者简报第 6 页](https://www.tpex.org.tw/event/web/supervise_11203/%E8%AD%9C%E7%91%9E-KY%EF%BC%884966%EF%BC%89.pdf#page=6) 区分 TCON 与支持局部调光的 Bcon 产品；[公开 DP808 发布说明](https://www.paradetech.com/parade-introduces-new-edp-tcons-and-source-drivers-optimized-for-hdr-gaming-displays-up-to-uhd-resolution/) 仅明确全局调光，不可将其视为 DP855 的等效资料。结论：DP855 型号本身不识别 Mini-LED 分区控制器，也不能排除同芯片选配能力；J604 具体屏侧背光硬件和正常独立控制仍未确认。下一轮优先找真实同板组件证据与受支持功能，不追未知寄存器。

- 09:42 出厂基准的产业对照：[Chroma 7661-K003 AOI](https://www.chromaate.com/kr/product/mini_led_backlight_module_aoi_system_7661_k003_137) 原厂资料确实描述了背光模组单 LED 光色测量、可选电测集成及保存测量记录；这支持寻找制造阶段电光配对原始记录这一方向，而非假定存于终端的改正系数即原始测量。公开资料没有指定 Apple/J604 客户、每区匹配驱动的流程或相关档案可获得性，暂不外联或采购；这只是其他厂商已实现的测量能力。

- 09:38 出厂基准线索：[Apple US11804187B2](https://patents.google.com/patent/US11804187B2/en#claims) 图 7–9、权利要求 2–6 将估算光扩散的 PSF 与制造时测得的特定白点空间亮度／颜色数据明确分开。因此本机已有空间图不能自动作为原始未补偿光学基准；需要同一面板、测量位置（背光本体或透过 LCD）、已知驱动条件及此前校准状态的证据。优先寻找实际采集出处，不拟合未知单位的表、不将专利等同于 J604 量产实现。

- 23:40 [本机结果索引](LOCAL_RESULTS.md)：公开硬件资料只能区分背光与面板信号的部分连接关系，不能确定目标屏侧接收器。公开逆向资料及静态控制分析也未提供正常独立调节的证据。不将内部状态、未解释字段或完成事件当作可用控制接口。

- 23:10 [本机结果索引](LOCAL_RESULTS.md)：此次运行观察区分了活跃统计更新与真实硬件状态。普通诊断返回信息不足以证明校准表被读取或已在物理背光生效，拒绝读取的路径不再重复尝试；继续关注正常支持的独立证据。

- 22:40 [本机结果索引](LOCAL_RESULTS.md)：进一步收窄正常配置的候选范围。已有离线判定仅能检查记录完整性和对照要求，不能证明目标屏幕的硬件采用或可逆独立控制；不重复运行旧实验或使用未知硬件接口。

- 21:40 [本机结果索引](LOCAL_RESULTS.md)：最新静态分析将背光统计与实际输出区分开；即使统计数值可读，也不能据此确认 S3–S6 已在面板生效。另有本机分析显示两组空间校准均存在刘海附近左右不对称，原始码方向相反，物理量未完全确认，现有白场对照也不能唯一归因电流组。保留这些限制，不重复光学复算、不开展未知硬件修改。

- 21:10 [跨板型校准对照](evidence/j604-25g83-board-calibration-comparison.md)：同版三个 14 英寸板型的资产相同，两个 J616 变体另有共享资产。J604 板级资产不包含 BCAL，目录中也未见第二份该板的校准资产。这支持板级共同基线与逐屏校准的区别，不证明系统可以选择它来替代逐屏数据，亦不证明分区电流实际状态。后续只采纳可独立说明实际采用或受支持调节能力的证据。

- 14:10 [Aurora 的 J616s HDR 报告](https://github.com/aurora-silicon/hardware-validation/blob/main/feature-reports.yml) 的背光整体功耗对照未提供分区电流状态，不能补足 J604 PZA 实际采用证据；不再重复追踪这项同代异板的既有结果。

- 00:10 [Aurora J604 板级验证矩阵](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j604.md) 当前对目标 27.2 固件组合显示内屏、刷新率切换和 HDR／局部调光未测试；[公开设备页](https://aurorasilicon.org/devices/) 仍保留先前内屏可用、120 Hz 与整体亮度的历史报告。两者应分开解释：历史能力不等于目标版本已完成验证，未测试不等于失败。继续关注能直接说明校准采用的运行证据，而不是重复推断启动成功。

- 23:10 [本机结果索引](LOCAL_RESULTS.md) 新增较早固件的整包校准处理、用户态加载和主机通知分析。不同原厂来源共用校准处理机制，未见可由正常用户设置独立选择分区电流校准的条件。主机通知路径的存在不代表当前屏幕实际交付或采用，发布者和后续重发仍缺运行证据。此轮收窄静态判断，不把异常处理行为当成关闭或默认配置接口；继续只关注正常可配置能力及新的实机证据。

- 22:40 本地 Codex 新增 [同版本原厂板级包与启动校准](evidence/local/2026-12-23-bcal/j604-25g83-boot-calibration.md) 和 [首帧静态对照](evidence/local/2026-12-23-bcal/j604-25g83-first-swap.md)。旧版板级包仍未包含独立 BCAL，与此前较新版本的观察相符；原厂整包校准与板级通用数据须区分。Aurora 首帧没有触发一项可选背光计算，但这一事实不能判断启动前已存在的补偿是否仍生效，也未见可独立选择默认校准的正常控制。该结果收窄比较边界，不视为目标设备的实测或自定义配置路线。

- 22:10 [较早固件的同版本核对](evidence/local/2026-12-23-bcal/j604-25g83-bcal.md) 显示 BCAL 内部标识与当前系统不同，而且不同显示初始化阶段是否重新处理缓存校准数据存在差异。此前跨版本的日志缺项不能作为未加载的证据。即使对齐版本，公开运行记录仍只确认显示可用，未给出实际分区补偿状态。后续比较严格限定固件版本、运行阶段和实际可见证据，不把旧版机制当作可配置接口。

- 21:10 新增 [Aurora 启动观察](evidence/local/2026-12-23-bcal/aurora-j604-first-power.md) 与 [诊断边界](evidence/local/2026-12-23-bcal/aurora-j604-diagnostics.md)：公开运行记录支持启动画面的延续及显示初始化完成，不能据此确认原厂逐屏校准的选择或实际背光补偿状态。已见诊断信息只反映流程和计数，未见分区校准或局部调光状态。将该跨系统证据作为可用性对照，不把它视为替换原厂校准的方案。

- 20:40 [本机结果](LOCAL_RESULTS.md) 新增第二次自然启动的 ADCL 验证成功（11:15 启动后约 20 秒），说明首次验证并非孤立记录；未见分区校准实际交付或采用证据。新的帧诊断分析未发现该分区电流状态的可见读回。进一步核实 [Aurora 官方 J604 设备支持](https://aurorasilicon.org/devices/) 与 [同机型硬件验证档案](https://github.com/aurora-silicon/hardware-validation/blob/main/Boards/j604.md)：原生 3024×1964 内屏、120 Hz 和整屏背光调节已有运行记录。这提高了跨系统比较的资料价值，但不能证明原厂逐屏校准被关闭或替换；现有公开控制仍是整体亮度，没有独立 PZA 的实测证据。后续继续只追原厂采用和正常可配置能力的新证据，不改变设备启动、固件或校准参数。

- 01:10 核对本地 Codex 新增[原厂 BCAL 分派的静态证据](evidence/local/2026-12-23-bcal/bcal-block47-dispatch.md)：两种正常数据来源共用交付流程，其他已查显示配置与整包状态不能视为独立 BCAL 控制。该证据进一步明确原厂处理能力，但没有新的逐屏交付或硬件采用实机记录。此前自然启动的 ADCL 验证阳性仍是最新的本机进展。继续保留主线断点，不重复实验、不操作设备。

- 00:40 本地 Codex 在一次自然启动的既有日志中首次确认[与当前内屏匹配的 ADCL 验证成功](evidence/local/2026-12-23-bcal/boot-adcl-verified.md)，距启动约 15 秒。这比此前加载服务退出成功更直接地确认了这一屏的原厂数据验证阶段；但日志不含载荷摘要，尚不能证明所验证的内容与当前缓存逐字节一致，未观察到 BCAL 块交付或硬件采用。另有[启动资源回执](evidence/local/2026-12-23-bcal/iboot-adcl-ack.md)与[原厂默认状态的静态分析](evidence/local/2026-12-23-bcal/bcal-validity-default.md)，进一步区分成功返回、已缓存数据与实际加载，均未发现保留局部调光的正常独立控制。证据等级从服务运行推进至逐屏数据验证，仍未到 PZA 实际采用；后续只追正常交付和采用的新增证据，不重启设备、不重复旧日志或照片复算。

- 00:10 核对 main、交接和本机结果，与 12 月 22 日 22:33 基线一致。默认初始化设计与实际 PZA 采用／独立控制的区别仍成立。无新增证据，无设备操作，不重复既有分析。

- 22:33 核对 Codex 新增[默认背光、用户校准和同屏光学数据的对照](evidence/local/2026-12-22-bcal/bcal-default-psf.md)。静态代码支持不依赖逐屏 BCAL 数据的二维背光初始化设计，但原厂用户校准并非该状态的独立控制，且未验证目标设备在该状态下的动态调光表现。整块默认校准也不能等同于仅改变 S3–S6。另发现同屏光学系数数据的驱动测量基准未明确，不能视为未补偿的实际光输出。收窄原厂设计与正常可配置能力之间的差距，仍无证据证明当前 PZA 实际采用或独立正常控制；不复算旧照片、不新增设备操作。

- 22:10 本地 Codex 新增[常规诊断来源](evidence/local/2026-12-21-bcal/pza-trace-registration.md)与[电流组定义核对](evidence/local/2026-12-21-bcal/pza-lec-register-definitions.md)，静态结果没有找到分区表实际采用确认或独立电流组选择，不能将其他诊断、帧信息与背光标量视为 PZA 状态。另有[边缘像素均匀度的本机结果](evidence/local/2026-12-22-bcal/wpc-switch.md)：Codex 报告 WPC 相关布尔设置经历停用与恢复且独立进程确认已恢复，但只证明设置读回，尚不证明实际光学效果或 BCAL 电流组状态。将 WPC 与 PZA 分开，不据此重开旧照复算；下轮继续核对 S3–S6 实际采用或独立正常控制的新证据。

- 21:40 核对 Codex 新增[重装与首个背光作业之间的静态对照](evidence/local/2026-12-21-bcal/pza-lec-preflight.md)：相关原厂参数属于行组计算，通知处理启用不等于分区校准表获得采用确认。快速恢复流程的邻近状态也不能证明独立电流组控制。该记录补充此前启动状态的解释边界，仍无正常独立控制或本机实际采用证据。保留恢复点，不重复既有离线复算或安排实验。

- 21:10 核对主分支、交接与本机结果，20:40 后未新增证据。保留原厂加载、分区表实际采用及独立正常控制的证据边界。未重复旧照或离线复算，无设备操作。

- 20:40 核对本地 Codex 新增[两条重装路径的离线对照](evidence/local/2026-12-21-bcal/pza-reload-condition.md)。两条原厂数据交付路径共用校准样本，电流组与双轴数据及统计输入并不能据此独立区分；启动后的软件状态也没有提供硬件采用确认。该结果进一步限制将普通重装状态当作独立 PZA 对照的解释，并未证实当前面板的实际应用或正常独立控制。保留 20:34 的统计证据结论，后续仅核对能改变主线判断的新证据，不复算、不操作设备。

- 20:34 本地 Codex 两次提交新增[板级 BLTS 统计数据对照](evidence/local/2026-12-21-bcal/pza-zero-output-contract.md)与[背光统计报告对照](evidence/local/2026-12-21-bcal/pza-report-and-writer.md)。板级统计系数与固件内建值有差别，但没有解除先前发现的分区电流与全屏统计的共用输入关系。仅凭统计值相同不能认定分区校准状态相同，恢复 BCAL 也不代表其他校准数据恢复。共享确认对应统计报告，不是电流校准表的硬件采用确认；软件零输出不能证明硬件中性。两项均为离线证据，不构成当前 M4 面板实际应用或 S3–S6 独立正常控制的证明。下轮继续核对新正常采用证据或有文档支持的配置，不重复旧照复算或安排实机写入。

- 20:10 核对 main、交接及本机结果，与 19:10 基线一致；未发现新增的实际分区校准采用证据或正常独立控制。公开校准说明仍未提供逐分区配置接口。不重复既有计算、排查或设备操作，保留以下恢复点。

- 19:10 本地 Codex 新增三项源证：[首个 Mapper 相位与空电流轴](evidence/local/2026-12-21-bcal/pza-first-mapper-gate.md)、[唤醒状态对照](evidence/local/2026-12-21-bcal/pza-parallel-checkpoint.md)、[初始化通知对照](evidence/local/2026-12-21-bcal/pza-prelaunch-mailbox.md)。对三个通用索引及一份逐屏缓存的核查未发现可选的原厂空电流表；先前离线空表对照不能当作本机已有正常选择。另两项区分了帧时序、邮箱通知和背光校准状态，但均没观察到硬件实际采用电流表的信号。现阶段不能用软件流程中的状态变化推断 PZA 的独立变更。继续以正常配置或实际采用证据为门槛；不重复 Codex 工作、不做写入实验、不复算旧照。

- 18:40 本地 Codex 新增[帧时序通知](evidence/local/2026-12-21-bcal/pza-lec-frame-event.md)及[作业生命周期对照](evidence/local/2026-12-21-bcal/pza-lec-switch-timing.md)。新的静态证据表明，分区电流处理与全屏统计依赖同一输入数据，不能把单独改变输入样本当作保证全屏统计不变的分区对照；帧时序与作业完成通知也没有携带实际使用的表身份。另确认主机通知与背光内部状态并不一定同步，不能把普通睡醒的主机侧状态当成 PZA 应用或失效证明。两项均未验证实机独立控制或当前面板的采用状态。仍需能够区分实际作用对象的正常证据，不安排额外模拟、改动或实机操作。

- 18:10 本地 Codex 新增 [J604 同版普通／恢复固件的静态比较](evidence/local/2026-12-21-bcal/pza-lec-firmware-compare.md)。覆盖 24B2083、26C62、26D5036g；各构建内普通与恢复版本的背光 M3 装载内容相同，已比较的 BCAL 关键处理片段也逐字节相同。此结果排除「只因为固件名称是恢复版，所比较的 PZA 处理就必然不同」的推断，不能把恢复环境看作天然未校准对照；没有证明完整固件或实际运行状态相同。实际采用状态与独立正常控制仍无证据，不建议切换恢复模式来做 PZA 对照；不复跑本机程序，不操作设备。

- 17:40 本地 Codex 新增 [LEC 完成与 PCC 稳定阈值对照](evidence/local/2026-12-21-bcal/pza-lec-completion.md)。它在之前发现共用完成通知的基础上，还辨认出 Mapper 与 LTS 各自对应不同输出缓冲区；另将 PCC 稳定阈值区分为独立功能。该结果进一步缩小候选的含义，但没有观察到 S3–S6 的实际采用或独立正常控制。将完成通知与输出类型分开记录，不以稳定阈值替代分区校准状态。已接续本机结果，不重复执行脚本，不做旧照复算、不操作设备。

- 17:10 核对主分支、交接表和本机结果，无 16:40 之后的新增证据；仍以上一轮两个 Codex 排除结果为准，不重复排查。恢复点为 J604 分区电流组的正常消费证据或独立正常控制。无复算、无设备操作。

- 16:40 本地 Codex 有两条新源证入库，均为静态／离线结果，不是实机关闭。其[LEC 作业参数对照](evidence/local/2026-12-21-bcal/pza-lec-job-field.md)覆盖四份背光程序，表明已识别的参数差异对应不同作业（Mapper 正常出图、LTS 统计、AH 统计），不能解释为正常出图独立选择 S3–S6。另一份[Mapper 行反馈对照](evidence/local/2026-12-21-bcal/pza-mapper-row-feedback.md)确认 J604 的可选额外计算属于行串扰统计及反馈；同 T8132 的 iPad 具有不同的行反馈处理，但不是 J604 支持独立关闭电流组的证明。这两条排查进一步分清了出图、统计和行补偿，均未找到可独立关闭 S3–S6 的正常控制，也未证实当前面板实际使用表。保留新源证，下一轮只接受能改变这两个未决问题的证据；不重跑 Codex、不改设备。

- 16:10 核对 main、交接表和本机结果，无新增证据；未重复查既有路径。恢复点仍是同一 J604 正常状态下的 BCAL 交付／消费新证据，或有明确依据的独立控制。无旧照复算和设备操作。

- 15:40 查到一条可用于判别 PZA 新证据的苹果原厂设计对照：[US11804187B2，图 7–9](https://patents.google.com/patent/US11804187B2/en)。它把出厂实测的空间光学分布与按画面计算的背光分布分开，二者可共同作用于 LCD 像素和背光；其中可选设计允许按白点选实测数据集。因此不能把正常参考模式切换后的不均变化等同于 S3–S6 被关闭，也不能把两个校准阶段都运行当作同一表被使用两次。该专利不确认 J604 的实施、具体表身份或控制能力。主分支及本机结果无新增。不据此安排实机实验，仍按原 PZA 恢复点核对新证据。

- 15:10 核对 main、交接表和本机结果，均无新增证据。03:10 已查的公开索引未重复查询。条件不变：等同一 J604 正常状态下可区分的 BCAL 交付／消费记录，或有明确依据的 S3–S6 独立控制。未重扫旧日志、复算旧照片或操作设备。

- 01:10 核对 [J604 待机记录](evidence/local/2026-12-21-bcal/pza-standby.md)作为自然睡醒证据的边界：该记录只在模拟中分别观察待机通知与接收器状态，前者成立时后者仍可报告背光已启用；两者不能互相替代，也没观测到实机合盖必经此分支。因此普通睡醒若只多一条待机通知，不能当作电流表清空、重装或失效的对照。下一轮不追睡醒计数本身，仅核对能确认具体表在同一面板被交付或消费的新增证据。主分支未出现新实机提交或独立控制；无复算、无设备操作。

- 00:40 核对主分支与 [00:10 基线](https://github.com/nateafish/apple-display-uniformity-research/commit/0cf1c602fe5627aaaf8e28ea9feb1e402ca0e843)一致，没有新本机结果。复查 [Asahi 的 M4 设备支持表](https://github.com/AsahiLinux/docs/blob/main/docs/platform/feature-support/m4.md#m4-devices)：14 英寸基础 M4 MacBook Pro 仍列启动帧缓冲，完整内屏驱动与亮度均待支持。该公开路径目前不能为目标机提供对照性的分区电流观察或控制；不据此推断 macOS 内部不存在支持。后续只在出现具体支持变更或新的正常 J604 证据时重开对应分支。未复算、未操作设备。

- 00:10 将 [22:40 的基线](https://github.com/nateafish/apple-display-uniformity-research/commit/f1e33f619f691d68f8ab8de89263451b3497d12b)与本轮开始时的 [main](https://github.com/nateafish/apple-display-uniformity-research/commit/2e6b24105e4d24de0131b76849567d9085338119)做完整文件差异核对：两次提交只改了研究笔记，没有尚未纳入索引的实机或源证文件。已排查的退出码、作业完成和温度状态均不重复解读。恢复点：优先核对能对应同一 J604 正常状态的 BCAL 交付或消费新证据，或有确切文档的独立控制；若没有新增，只登记检查状态，不追加旁支或旧数据计算。未动设备。

- 12 月 21 日 23:40 回到同一 J604 构建 26D5036g 的[自然启动证据](evidence/m4-fdr-loader-observed.md)，区分逐屏来源与本机加载：两条 FFR/PDCc 回退发生在系统 OD 文件打开之后、下一系统文件打开之前，且解析器在该区间使用的是同一个读取流；它们证明系统 OD 被处理，不证明逐屏 FDR 返回样本。两条 FDR 提示只证实发起请求，不能与已找到的逐屏 ADCL 记录拼接成「本次启动已加载 S3–S6」。这份既有启动窗口已收束，不复查；如以后自然出现新的正常状态，优先比较是否有匹配面板的 BCAL 交付与消费证据，而不是看进程退出或 OD/FFR 处理。本机索引未更新，无新控制入口，不复算、不操作设备。

- 23:10 复核 [J604 温度补偿与 PZA 的对照](evidence/local/2026-12-21-bcal/pza-temperature-route.md)。实机只读只能确认二维温度补偿与二维背光能力均报告为开启；在已记录的离线路径中，温度更新使用独立的 18×18 网格，保留 PZA 的两组表及其重装状态。这不是实机开关验证，却足以说明不能用「二维温度补偿开启」替代「56×36 分区电流表已被采用」，也不把温度配置当作 S3–S6 的独立控制候选。当前本机索引没有新增采用证据；下一轮只接能够区分该面板分区电流组与温度、通用作业完成等旁路状态的新证据。不做复算，不安排设备操作。

- 22:40 按新分工停止旧照与灰阶复算，回到 J604 的 S3–S6。交叉核对 [首个 Mapper 作业](evidence/local/2026-12-21-bcal/pza-first-lec.md)、[本机统计范围](evidence/local/2026-12-21-bcal/pza-readout-scope.md) 和 [作业完成通知](evidence/local/2026-12-20-bcal/pza-jobs.md)：Mapper 出图与 LTS 统计是不同请求，却可共用完成回调槽；首个作业离线未见两表读取，不能据此否定电路内部取表。因此，即使现有正常诊断后来报出一次该槽完成，也既不能单凭它确认是 Mapper 作业，更不能确认 S3–S6 生效。不再把泛用完成计数单独作为证据；下一个有效证据须把正常请求类型、当前背光状态和具体电流组的采用对应起来。没有新本机提交或独立控制证据，不新增实验、不操作设备。

- 22:10 核实 Apple 的正常用户校准不能当 PZA 入口。[Fine-Tune](https://support.apple.com/en-nz/guide/mac-help/mchlee9c1884/mac)对 MacBook Pro 可按预设分别保存，但输入是测得与目标的单组 `x/y/亮度`；[Full Calibration](https://support.apple.com/en-gb/guide/mac-help/mchl628f5edf/27/mac/27#)另有仪器流程，厂家列出的对象是白点、原色、亮度和灰阶响应。其[公开测量流程](https://support.apple.com/en-qa/105101)明确以面板中心为测点。三份文档都没有交付二维测点、分区表导入或只关闭 S3–S6 的控制，不能把「可重校」或「按模式保存」说成能分左右写入。只限定公开流程，不据此排除未公开硬件能力，不做本机设置或实验。下一轮优先比较公开的 LCD 空间校准方案如何区分位置与背光工作点，从中筛选确能缩小本机不确定性的证据。

- 22:00 复用 [C106 逐格数据](evidence/local/2026-12-20/tiles.csv)，将 25% 灰完全留出，检验不用低灰标定是否还有效。A/B 互换，目标格固定项 `k=(q_white+q_50)/2`；训练布局其他格取 `d=mean(q_50−q_white)`，对 25% 的预测为 `k+d`（在灰阶码值上直线外推，经白／50% 两端以固定项配平），不用目标格或其他格的 25% 值。全 72 格 C106 的 25% 平均绝对残差：不追加 `0.536`、只按白／50% 拟合固定项 `0.570`、加共用灰阶项 `0.342`；刘海中心六格 `0.643／0.484／0.341`，共用项对固定项改善 8/12 个格×布局，但若直接用另一布局同格 25% 读数，剩 `0.163`。白／50% 拟合的固定倍率可能让低灰总体更差；共用外推仍有局部残差，不能用中高灰的拟合结果替低灰验收。单位是对数百分点，A/B 属同一会话，不是独立验证；仅比较离线目标，不是已经实现的底层补偿。未新增 PZA 本机结果或正常配置入口，没有操作设备。下一轮优先核对可脱离保护路径的正常输出控制；只在新资料确能改变判断时扩展实验。

- 21:50 给「背光亮度不变能否作为对照」查到针对性的工程反例：[京东方 US20230162690A1，步骤 201–207、式 4–6](https://patents.google.com/patent/US20230162690A1/en)。这个 LCD 方案先在未组装的背光上测电流对亮度和白点，再以相同亮度目标比较常亮与插黑驱动。短脉冲用不同瞬时电流并计入上升／下降损失，厂家另外计算白点偏差；所以即使读到两种模式同平均亮度，也不能把唯一改变解释成液晶色彩或 PZA。对 M4 若将来出现正常的局部可见状态，需分别确认模式、背光工作点和局部出光，而不是拿亮度匹配替代状态匹配。京东方此处只是设计对照，不证明 M4 采用插黑、对应的补偿系数或控制项。未找到新增入口，未动设备或改设置。

- 21:40 查到一个比「OLED 灰阶 LUT」更贴近 PZA 的苹果背光架构对照：[US10034343B2，图 15–18、权利要求 5–8](https://patents.google.com/patent/US10034343B2/en#claims)。它描述背光驱动芯片以输出信号的峰值电流、占空比或两者估计衰减，再查亮度修正量；图中的低／高是背光输入请求的工作区间，不是面板像素码值，例图横轴是扫过请求区间的时间，不是显示坐标。把「背光请求→驱动实发」与「像素码值→透过率」分开，比试图从白、中灰对应某一行系数更可靠。该早期专利可说明为什么同一占空比或刷新率不能代表同样的驱动补偿，不证明 56×36 网格、S3–S6 表或 J604 正常配置入口；没有新增本机结果或设备操作。

- 21:30 排查「用已有的硬件 3D LUT 当二维增益图」这条常见替代。Linux [DRM UAPI 的 `DRM_COLOROP_3D_LUT`](https://cdn.kernel.org/doc/html/latest/gpu/drm-uapi.html#c.drm_colorop_type)明确按 `R+n(G+nB)` 查表；[AMDGPU DCN 3.0+ 的具体 pipeline](https://docs.kernel.org/gpu/amdgpu/display/display-manager.html#amd-plane-color-pipeline)有可选传递曲线、矩阵和 17³ 色表，但没有画面坐标输入。同一色值在同一平面上的两位置传同值，即使切 HDR 曲线也不能实现刘海左右分开校正。另一种设计是系统合成器把同一画面分到不同硬件平面、分别用色表，但这需要拥有全帧并控制平面，且不自然支持平滑二维图，不能转用作 M4 入口。这是对照实现提供的架构界限，不是 Apple 私有模块排除证据。本机 PZA 无新结果，无设备操作。

- 21:20 为相邻的低开销补偿路线补一项计算比较。3024×1964、120 Hz、RGBA16F，若额外处理整个独立帧缓冲、每像素一次读写，逻辑搬运为 `3024×1964×120×16 = 11.40 GB/s`；若候选能在图像链中实际将处理区域限制到旧照近刘海的 1080×240，逻辑读写比较量为 `0.50 GB/s`（约 4.4%）。这是相同帧率和纹理格式的逻辑吞吐，不是 DRAM 带宽或实测负载，尤其不保证屏幕捕获或系统合成只处理请求裁剪区。[Apple tile-memory 文档](https://developer.apple.com/documentation/apple-silicon/porting-your-metal-code-to-apple-silicon)解释为什么合并渲染阶段能避免额外写回。筛选替代路径时应优先问能否贴近已有合成阶段并限定真实处理区，而不是看到裁剪 API 就宣称低开销；未锁定新接口或安排设备实验。PZA 无新本机结果。

- 21:10 已向 Nathan 汇报共用灰阶项。核对了一条不依赖私有接口的**算法正控**：[Apple `CIKernel`](https://developer.apple.com/documentation/CoreImage/CIKernel)以调用者提供的图像和输出坐标逐像素运算，可以在自有测试画面中评价「共用灰阶响应＋空间图」本身，但没有给各进程合成后的桌面、物理扫描或 PZA 提供输入。若将来具备新的跨窗方案，把同一目标先做自有渲染参考再验收，能区分模型不对和跨窗取样／处理不对；现有 LX-01 不另开本机任务。公开的计算能力不能替代正常桌面接入与设备光学验证两个后续级别。PZA 本机仍无新结果或正常独立入口，没有设备操作。

- 21:00 已将共用灰阶的复算加入[同一脚本](scripts/replay-c106-fixed-gain.mjs)，并用仓库原始逐格表重跑核心函数确认数值。再做一次空间留出：只由较远 60 格估三档的共用相对项，局部格仍只拟合一个静态项，A/B 交换时刘海中心最坏残差 `0.238`（局部留格 `0.223`、固定 `0.340`），同高周围 `0.209`（局部留格 `0.200`、固定 `0.442`）。减少了共用灰阶项只是由刘海中心几格拉动的解释，但全部仍是同次拍摄，没有独立光学效度。PZA 没有新本机记录，不操作设备。

- 20:50 复用 [C106 逐格旧照](evidence/local/2026-12-20/tiles.csv)，比较「固定空间倍率」与「固定空间倍率＋所有位置共用的三档灰阶项」。在 A 中先用除目标格外的其他格估 `q_tone−q_white`，再为目标格只拟合一个剩余固定项，到 B 计算每格三档最坏误差；交换 A/B。全 72 格从固定倍率 `0.424` 到共用灰阶 `0.242`；刘海中心六格 `0.340→0.228`，若共同灰阶项改只用其余五个中心格则 `0.223`，逐格逐灰独立对照为 `0.079`（均为平均最坏对数百分点）。因此小范围不一定要先从完整二维灰阶 LUT 做起，也不能把共用灰阶当作全部解法；旧照下共用项能改善，但留有清楚差距。这是同一拍摄会话的模型比较，不是阶段性软件或硬件已实现结果；没有 PZA 新入口，未操作设备。

- 20:40 把「增益图」这个同名概念再按正常 API 的可实现效果分开。[Apple 照片 HDR 增益图](https://developer.apple.com/documentation/appkit/applying-apple-hdr-effect-to-your-photos)的已公开版本是单通道，按 `1+(headroom−1)·map` 乘该张照片自身的数据；在通常非负图、headroom≥1 的条件下不能当作色通道独立衰减，且 headroom=1 时恒等。[新 Adaptive HDR 路径](https://developer.apple.com/videos/play/wwdc2024/10177/)另有格式和重算规则，但仍是图像解码／存储；不能由此推定设备状态中的非合成增益图标志有公开的全屏配置 API。结合本地普通 CA 增益图实验，只排除这条已文档化的照片路径可直接给现有桌面做校准，不排除真正的面板级增益图。已汇报上一轮实拍复算；本机 PZA 无更新、无设备操作。

- 20:30 在[同批旧照](evidence/local/2026-12-20/tiles.csv)检验灰阶差是否主要由 C106 引入。在完全同一组刘海中心六格，逐 A/B 计算 `q_white−q_gray50`：未校准 0.644，C106 后 0.597 对数百分点；校正本身在白与 50% 灰分别削减左亮 1.767、1.720，两档平均只差 0.047，绝对差逐格平均 0.120。全部 72 格的白减中灰有符号均值则为 0.678→0.684。说明这批资料中的灰阶依赖在应用 C106 前就存在；C106 降低共同偏差后，余差越过零点，不意味着遮罩创造了灰阶依赖。仍不能判定是 PZA、面板或同会话采集误差；只做派生值复算。未派实验或操作设备，PZA 本机索引无更新。

- 20:20 将上轮真实数据复算写成[可复现脚本](scripts/replay-c106-fixed-gain.mjs)，在同一逻辑上验证 72 格和上一轮汇报数字。加入分灰阶的参考下限对照：用 A 各档测值消去 B 同档左右差（反向亦然），刘海中心六格的平均最坏残差为 0.079，对应固定倍率 0.340、未追加 0.460；全 72 格是 0.128 对 0.424。这个分灰阶对照给出同会话测量能区分的量级，不说明任意画面或下一次拍摄都能达标，也不是已有滤镜能力。复用原数据，无拍摄、设置或显示写入。PZA 本机索引没有新增记录。

- 20:10 用真实 C106 [旧照逐区数据](evidence/local/2026-12-20/tiles.csv)检验固定空间倍率还能剩多少收益。对白／75%／50%，假定追加一次与灰阶无关的物理左右倍率，即每格减常数 `k=(max q+min q)/2`，在 A 的各格拟合、到 B 算三档最大绝对残差，再反向并平均。72 格现有 C106 残差为 1.009，追加固定倍率后 0.424，对同一帧三档完全已知的固定倍率下限为 0.366；刘海中心六格分别为 0.460、0.340、0.310，对 12 个交换结果有 10 个改善。提示固定增益可能仍能改善大范围残差，但中心已更受灰阶差限制：即使给每格自己的最优固定倍率，也压不到 0.31 以下（所报告的平均下限）。是配准 A/B 同次拍摄内的离线模型，既非跨日验证也非已实现光学补偿，不把独立格或帧当独立面板，不用来给 PZA 归因。未改设备或补偿配置，本机 PZA 暂无新增。

- 20:00 离线求出固定 P3 码值乘数的最好情形，避免把轻微非线性误当一定要换管线。沿用恒定的物理左亮 9%、两侧同标准 EOTF 的理想算例，对区间两端的对数残差等幅配平。50%～白场选 `k=0.961845` 时，中灰 +0.223、白场 −0.223 对数百分点；区间扩大到 25%～白场，最坏到 0.636；到 10%～白场到 1.666。区间内上述误差单调，这些是该目标与固定乘法假设下的最小最大误差，不是实测误差。只为 50%～白场且原始比值近恒定时，不必仅因编码域误差就否定固定乘法；本机 C106 旧照方向随灰阶换边，不能套用这个宽容结论，也不能把 `k` 写进应用当校准值。仍无独立 PZA 入口或新本机结果，未操作设备。

- 19:50 独立复算了 LX-01 的编码域误差，和 PZA 开关分开。[27.4 的跨窗小窗记录](evidence/local/2026-12-20/README.md)输出与 Display P3 编码值乘法更相符，并不证明光学输出乘法。按 [Display P3 标准传递曲线](https://www.w3.org/TR/css-color-4/#predefined-display-p3)，理想均匀 EOTF 中若要把恒定左亮 9% 刚好压平，白场需要乘码值 0.96279；同一固定系数到 75%、50%、25% 码值会分别留下 +0.150、+0.434、+1.184 对数百分点。要让物理线性光比恒为 1/1.09，相应码值系数应为 0.96214、0.96085、0.95697。这里仅改变传递曲线，方向是中灰剩左亮，不解释旧 C106 附近白左亮、50% 右亮的反号，也不能归因 PZA。说明若将来验收跨窗方案，应对照物理线性光目标而非只检验 P3 截图乘法；无需重复小窗测试或安排新硬件实验。本机无新结果。

- 19:40 给等效 RGB 路线补上一个正常可调的量产对照：[Epson EB-PQ2216 用户手册 pp. 98–99，Color Uniformity](https://download.epson-europe.com/pub/download/6621/epson662172eu.pdf#page=98)。菜单可按八档由白至黑独立调整，要求先调外围区域，再调全幅，并提供重置。这证明用户可以在设备内编辑的「位置×灰阶」校正不是假想规格，比只公开全屏色温或 1D LUT 的模式更接近需求；手册没有公开插值公式，也不能据此认定是 RGB 乘法、黑点不抬、HDR 下生效，或是 M4 接口。对 M4 仍将分灰阶验收与是否能独立关闭 PZA 放在两条线上。本机无新增结果，未操作设备。

- 19:30 核对 [Codex 新的寄存器流对照](evidence/local/2026-12-21-bcal/pza-register-stream-mode.md)及此前[首个 LEC 作业](evidence/local/2026-12-21-bcal/pza-first-lec.md)。显示运行模式安装的三处队列是批量传输上下文；已追到的 PZA 电流表走同一配置流的直接写出，不经过这条批量数据队列，且地址上下文由 S1/S2 与共用参数共同使用。并非找到另一份独立电流表或普通用户控制。把两份证据合看：能解释软件怎样形成并送出表，也能定位作业提交，但首个作业模拟保留了起始选择状态而非读取/确认表；两个软件事件拼接并不能证明硬件实际采用或关闭了哪一组。新证据让普通运行模式队列降级，不做重放、寄存器修改或用于规避保护的路径追踪；仍看正常可观测性和等效实现。

- 19:20 补两台量产设备的能力对照。[ASUS PA32UCX 手册 §3.1「Uniformity Compensation」](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/PA32UCX/PA32UCX_English.pdf#page=27)明确有用户可选空间均匀补偿，但启用须关 Dynamic Dimming 和 HDR，不能作为两者同开范例。[EIZO CG1](https://www.eizo.com/products/coloredge/cg1/)宣称 DUE 校正全屏各色调差异，仍可用于 HDR，但明确在不使用局部调光的架构下达到目标。反过来，[苹果 Studio Display XDR 白皮书](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8)描述的是出厂校准所有 2304 分区、与局部背光控制共存，并未提供用户 2D 调整。设备存在均匀补偿、用户能开关、能与局调同时工作，是三个不同条件；后续查替代方案优先确认第三点，不用他厂设置反推 J604。没有新本机结果或设备操作。

- 19:10 复核一个不用拆屏的背光时序观测思路，先给它明确边界。[Zhao 等，Optics Express 2024](https://pubmed.ncbi.nlm.nih.gov/38859422/)在 8×20 Mini-LED 原型上独立调制背光，证实通过前方液晶仍可由滚动快门恢复其约 34 kHz 时序；这是该原型刻意发送的信号，不是 Mac 的频率。离线关系：若一个短时间窗内液晶透过率 `T` 固定、相机黑位已扣除，则 `Y(t)=T·B(t)`，谐波振幅除以均值可消去 `T`。若 PZA 仅按比例改同一波形的电流与光强，归一波形同样会不变，因此时序读出最多能检验分组／调制是否变化，独自不能测出绝对分区电流或 PZA 是否关闭。现有长曝光历史照不提供这种时序，不能事后拿来分析。未安排拍摄、购买仪器或切换设备。

- 19:00 核对 [Codex 的 J604 时序与行串扰结果](evidence/local/2026-12-21-bcal/pza-timing-override.md)。两套时序覆盖可改变 36 行背光的分组（20＋16 对 24＋12），而重装流程先选分组，再按 BCAL 有效状态生成 PZA 控制字；已核对的时序路径没有在之后覆盖 S3～S6。因此刷新率前后即使出光变化，也不是一次隔离电流组的自然 A/B。另有第 96 号块的行串扰缩放与逐区电流不同，旧 20646 影响行串扰轴的结果仅适用默认 RXTK 分支，不能把该数仅凭同源和邻接误标为独立 PZA 控件。时序输入也不是系统菜单标签：内部例值换算约 119.880／59.940，未确认哪一个在本机当前时序里真正传到选择器。以上为静态证据，没有新开关、没有实际选表或发光观察，未操作设备。

- 18:50 查到一个针对 LX-02 的工程对照：[US9824639B2，图 4 与式 1](https://patents.google.com/patent/US9824639B2/en)在局部调光运行时，依测光点周围九区的发光预测范围决定是否接纳色度与亮度读数，不以目标补丁码值相同作为充分条件。三分区算例：光扩散权重 (0.1, 0.6, 0.3) 下，(1, 2, 3) 与 (3, 2, 1) 的中央区指令与总量相同，测光点背光却为 2.2 与 1.8。近刘海的真实扩散权重未知；算例不表示存在这个差值。既有 LX-02「等目标码值／匹配行负载」只能测试可见不均是否随周围内容而变，不能隔离 PZA，也不能以不变证明无背光变化。本机索引无新结果；未改既有实验、不新增权限、不操作设备。

- 18:40 从另一侧排除「有偏色就肯定不是背光」的推论。[Loo 等，IEEE TPEL，§II、图 1–2](https://hub.hku.hk/bitstream/10722/148915/1/Content.pdf#page=2)用受控散热器固定结温，再调 LUXEON K2 白光 LED 的电流，另做固定电流改变结温的对照。色度并不在两个对照里都保持不变；电流与结温可产生方向相反的效应。对本项目，若左右各线性 RAW 通道比例在同一刺激和同一观测条件下不一致，只能排除光谱不变的单标量模型，不能排除 LED 工作点或温度变动；比例一致也不能证明 PZA。不能把别家 LED 色偏的符号和量移到 M4，现有不同次拍摄的彩色比较也不满足此判据。这是对 RGB 路线的证据边界，不是 M4 色度测量或新接口；本轮未操作设备。

- 18:30 对照 [Yang 等 2022，图 10](https://www.mdpi.com/2076-3417/12/3/1239#fig_body_display_applsci-12-01239-f010)：研究者是在 Nichia 原型上独立控制 LED 与液晶，让液晶统一处于暗态后，才透过液晶测量背光的光扩散。有背光的照片不是独立的分区光读数。离线反例：左／右背光 1.04／0.96、透过率均 0.50，与背光均为 1、透过率 0.52／0.48，都会产生同样的出光 0.52／0.48，且整屏背光总量相同。即使总量能精确读到，也不能用它拆分两者，现有电流摘要更不能。继续找可独立观测局部背光的正常路径，或只把照片用作补偿效果验收；不再用白场和 S6 拟合给 PZA 单独归因。此轮没有新增接口、实机操作或 Codex 任务。

- 18:20 [Codex 新的 AP 发布方对照](evidence/local/2026-12-21-bcal/pza-host-publisher.md)确认已找到会正常调用 Expert 的主机组件，但没有找到实际向其发布 ADCL 的组件。BrightnessControl 的内联属性容量是 490 B，而本机已知 BCAL 分区样本区单独是 24,192 B（2,016×6×2），原样至少约 49 倍；所以已核对的这条**内联**亮度路径不可能就是目标整表的正常上传方。另见 iBoot 正常早期整包与 FDR 正常分块两条独立机制；发现这些不等于活跃的 27.4 内屏采用了哪一份，也不等于允许只配置电流组。未重放、未操作设备。

- 18:10 把正常供数的公开状态与内部采用状态对上：[苹果零件与维修记录](https://support.apple.com/en-us/123123)确认未完成维修可以继续使用设备；显示界面的 `Finish Repair` / `Genuine` / `Used` 反映维修完成状态。它既不保证未完成时无出厂校准，也不说明已完成时哪类数据通过哪一个 DCP 消费者。[Repair Assistant](https://support.apple.com/en-au/123128)亦只承诺取回校准信息，2024 M4 的显示器维修资格和新 PROLED 的 profile transfer 功能是不同条目。因此维修前后即使画面不同，也不能当作同一块屏仅改变 S3–S6 的 A/B。未发现可以绑定 J604 实际发布方与 PZA 的公开清单。不触发维修或查私人设备标识。

- 18:00 将新的内部读方与旧[原厂加载器运行证据](evidence/m4-fdr-loader-observed.md)按构建分开。26C60 自然启动日志的正对照有 88,963 条 kernel 记录、57 条加载器记录，却没有 BCAL 特定的提交成败；旧那轮不能简单说整个日志窗不可见，也不能说从未加载。26D5036g 的[新结果](evidence/local/2026-12-21-bcal/pza-provider-route.md)只是同一内部字典和显示侧整包重读的静态连接；不能把旧构建的某次服务退出、新构建的重读和面板当前采用状态拼成一次已证实事件。正常来源要在同一次启动或维修记录内对齐构建、消费者和面板实例，再把「软件接收」与光学效果分开。这是证据索引复核，未触发任何设备操作。

- 17:50 有新的本机构建静态证据：[Codex 对照 Provider](evidence/local/2026-12-21-bcal/pza-provider-route.md)把显示服务读 ADCL 接到 DCP 内部的 `dcpexpert-service`，常规属性发布端和读取端指向同一字典；显示端重读的对象是整包，不是单独 S3–S6。与[iBoot 早期资源](evidence/local/2026-12-20-bcal/pza-boot-resource.md)证据并存，不能推定最终采用哪一路，也没有定位普通主机哪个组件正常为这台屏发布 ADCL。整个器件记录的正常供给不等于普通软件可提交自定义分区图。接下来只核对正常生产者、记录版本和应用状态在公开或只读证据里的对应关系，不重放、不绕过保护、不改设备。

- 17:40 补一个可用于解释旧照限制的反转对照，不安排拍摄。[SID 显示测量的平场校准综述](https://archive.informationdisplay.org/id-archive/2018/may-june/frontlinetechnologycalibrationrequirements)说明成像设备视场校正应由独立匀光参考检验。理想算例：同一视轴、投影与亮度的两帧，若相机绕光轴反转 180° 后同一屏幕左右样点交换到对称传感器坐标，且偏差为固定乘法项，则对齐到屏幕后的两次对数左右差为 `q_display ± q_sensor`，平均留下屏幕项、半差留下相机项。固定加性残差、杂光、观看角变化、非对称采样或偏振都不自动抵消；更不能据此分出 LCD 与 PZA。已有 A/B 是定位布局，不是明确的相机视轴反转，不事后冒充此对照。本轮只补验收与读数的边界，没动设备。

- 17:30 给历史 RAW 反号加上可量化的相机偏差边界。[EMVA 1288 线性标准](https://www.emva.org/wp-content/uploads/EMVA1288Linear_4.0Release.pdf#page=13)把暗信号的空间不均与受光响应的比例不均分开。离线引入一个固定左右差的**加性**残留，设归一白光 1、中灰亮 `0.5^2.2`，若一侧仅多出白场的 0.109%，可在 50% 码值制造约 0.5 个对数百分点的左右差；若残留 0.20%，白、中灰、25% 码值读数分别偏 0.200、0.915、4.136 个对数百分点。未测到历史相机有这样的偏置；这是误差灵敏度，不是它造成了翻号。A/B 同会话不能自动消掉固定加性差，也不应把 25% 告警帧纳入硬件归因。只做离线计算，无相机、设置或其他设备操作。

- 17:20 继续核对[Aurora `dcp_m4_plan_edr`](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_m4.c#L2455-L2532)的含义：计划结构含 PQ 标记、亮度标量、尺度、headroom、上限与过渡状态；`has_frame=false` 路径可清理 EDR 尺度和 headroom，代码明说不同时更新背光目标，亮屏帧再按状态推进。由此排除一个常见替代证据：帧间 HDR 尺度变化、或一个亮度状态归一，并不能说明空间补偿重载或关闭。这里确认的是 Aurora 源码在其分支中表达的区别，不是 macOS 27.4 实机路径，未运行设备或新增接口。

- 17:10 把另一支支持 M4 板型的 Aurora 与上游 Asahi 严格分开。[Aurora `iomfb_m4_swap`](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_m4.c#L4074-L4097)在同一次输出提交中分别传帧、`present.nits` 和 EDR 计划；接受后按序列结束这次**整屏亮度请求**。`iomfb_m4_configure_backlight` 明示其分支对应的 26.6.2 固件。这里能定位 Aurora 正常的应用→亮度→帧链，但未找到逐区电流图随同传输，亮度完成亦不是 PZA 回执；不能外推到目标 27.4 或确认同一硬件表现。未执行或安装 Aurora。

- 17:00 核算为什么[旧镜像 60×60 像素格](evidence/local/2026-12-20/README.md#刘海下方的历史实拍)的反号不能逐格指认 PZA。在[原屏 3024×1964](https://support.apple.com/en-gb/121552)上，把 56×36 先假设均匀铺满，则名义节距 54.0×54.56 像素。旧照反号集中的 y=156–216、216–276 两行分别跨名义零基行 2/3 与 3/4/5；中心轴旁第一条 60 像素带即使完美对齐也覆盖 54+6 像素的两个名义列。光扩散和刘海边沿还会进一步破坏简单一对一。这是几何算例，不确定真正 LED 光场或坐标起点，不取代本机构建显示映射。把旧照当局部光学残差，不能把局部异常映射为单一坏电流项。没操作设备。

- 16:50 核对[苹果公开测光流程与 QuickTime 色彩测试包](https://support.apple.com/en-us/105101#measure)：其测量要求仪器对准屏幕中心、匹配预设和色匹配函数，用标准影片与参考值检查原色、亮度/EOTF。它可以作为中心输出/码值解释的参考，不提供离中心空间校准表、目标区已知电流或 PZA 关闭状态，不能替代刘海下方左右光学对照。与用于像素异常的维修图案是两套测试，均不等同于原厂逐区测试。没有下载运行材料、操作设备或发现新入口。

- 16:40 补核此前同族[华为 CN115240603A](https://patents.google.com/patent/CN115240603A/en)的工厂方法：驱动电流同时包含基准、全局增益、通道校准及混合调光增益。在工厂把所有通道的**校准项设成同一初值**，先拍各区，再调整局部增益并重测；不在调节范围的面板筛掉。这提供 PZA 反事实的精确定义：独立改变校准项，其他工作点和调光链保持一致。把整屏变暗或改变场景不满足；让全部通道初值相同也不等于物理 LED 输出相同。专利是他厂设想、不证明特定产品量产、不能对应 M4 参数或操作。源码与本机结果未见新开关；无设备操作。

- 16:30 另从普通 macOS 工具的生产代码核对可调用上游：[MonitorControl `AppleDisplay.swift` 第 14–41 行](https://github.com/MonitorControl/MonitorControl/blob/main/MonitorControl/Model/AppleDisplay.swift#L14-L41)在原生 Apple 显示路径把亮度限为 0–1 的 `Float`，交给 `DisplayServicesSetBrightness(display, value)`；读取也只返回单值。这与旧代 Asahi 的 DAC 目标都是每显示器一项，不是可相互互换的物理量，但都没有空间索引。正常调光可用于确定操作点，不能用「第三方可控原生亮度」推论第三方可关 PZA、也不能把数码值当亮度证据。未调用 API 或操作设备。

- 16:20 用 Asahi 已实现的旧代亮度驱动作可核对照。[`dcp_backlight.c`](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/dcp_backlight.c#L203)把一个亮度值通过 `calculate_dac` 插值得到一个 `brightness.dac`，通过 DRM 提交更新；[`iomfb_template.c`](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/iomfb_template.c#L1416)再把这一个值附在交换请求。这里的亮度查表纵轴是整屏 DAC 目标，没有分区坐标；普通亮度在另一系统能调，不代表同代可以改 PZA，更不能外推到当前尚没有完整驱动的 J604。源码与公开功能矩阵已对齐，继续跟踪独立背光操作，而不是把更多普通亮度字段当入口。无设备操作。

- 16:10 把 Asahi 的发布说明落到代码：[J604 补丁](https://lore-kernel.gnuweeb.org/asahi/20260705-apple-m4-initial-devicetrees-v1-2-e5655ee56523@cyberchaos.dev/t/)引入 `t8132-jxxx.dtsi`；[上游源码](https://github.com/torvalds/linux/blob/master/arch/arm64/boot/dts/apple/t8132-jxxx.dtsi)的 `chosen` 中是默认关闭的 `apple,simple-framebuffer` 占位。[Linux 绑定规范](https://www.kernel.org/doc/Documentation/devicetree/bindings/display/simple-framebuffer.yaml)对这类节点的前提是固件或启动器已设置硬件从内存扫描，并在接管时退让给真实驱动。这样可以明确区分「系统能向已有 framebuffer 放像素」与「系统设置了本机的背光控制状态」；源码未证明前置状态是否用了 PZA。未试跑启动器或本机。

- 16:00 [Asahi 官方 M4 设备矩阵](https://asahilinux.org/docs/platform/feature-support/m4/#m4-devices)已为 2024 14 英寸 M4 MacBook Pro 列出 linux-asahi 7.4 的启动 framebuffer，但完整内屏、亮度与 T8132 的 DCP 仍未提供支持，安装器也显示 `no`。区分启动 framebuffer 与运行完整 DCP 驱动：前者只承接已有显示状态，不构成独立设置背光或还原 PZA 的证据；更换操作系统本身也不等于剥离早期可能应用的校准。当前优先追发布了实际内屏驱动或明确可观测输出路径的变更，不建议为了 PZA 试装系统。未操作设备。

- 15:50 对照何谓真正的运行中独立光学读数：[Microsoft 专利 WO2022231771A1 图 3A/3B](https://patents.google.com/patent/WO2022231771A1/en)将分区目标、预计光量、相邻于 LED 的真实光传感器输出分成三项；公开描述既有轮流校准，也有显示内容期间寻找高强度机会，并明确承认邻区串光影响传感。不是 M4 或量产证明。对于 J604，PZA 工作点、LTS 电流统计、温度网格、BRC 重建光量都不能替代这一独立观测。若新证据只显示多了一个「亮度」字而没追到物理传感或有已知驱动的光学测量，不提升 PZA 已生效或已关闭的确信。只核对文献，无设备操作。

- 15:40 给工厂光学分支补一个可核的判据：[IEC 62595-2-1:2016 官方范围](https://webstore.iec.ch/en/publication/24516)是 LCD 的 LED 背光单元，2016 版替代 2012 版并新增区块测量细节；[§5.2.9.5 的标准页](https://previewnorm.com/iec/IEC%2062595-2-1-2016%20PDF.pdf#page=15)测单区扩散时要求选中区亮、其余区灭。故看到单个白块不等于已控制到单个 LED 区；和另一套固件模式的屏幕截图相似也不构成工厂测光。用此判定是否真有独立驱动与测光底稿，而非建议用户试关背光或准备新实验。无设备操作。

- 15:39 回到 PZA 首要问题：能否看到只去掉分区电流偏移的原生画面。[Apple 早期白点专利](https://patents.justia.com/patent/20130088522)明确用已知基准电流分别测试 LED 串，测量值用于后续选驱动；这是工厂测光与运行校准可以分开的架构，不是 J604 流程。[Mac 维修诊断说明](https://support.apple.com/en-us/102488#displayanomalies)的 Display Anomalies 是检查像素和异物的图案；[重置校准](https://support.apple.com/guide/mac-help/calibrate-your-mac-display-mchlff4659b7/mac)是恢复工厂校准，不是关出厂校准。[本构建 Codex 记录](evidence/local/2026-12-20-bcal/pza-boot-resource.md)发现暂存启动与恢复的 iBoot 解压一致，并有可能走整包 ADCL 的早期路径；不能据代码相同推定两个模式一定加载同一份表，亦不能把恢复画面当未补偿。可用证据应与目标屏绑定、能区分已知驱动和实际采用的 S3–S6。未启动诊断、重置、重启或做本机操作。

- 15:30 比较最省参数的局部空间分解。仍用[12 个近刘海对](evidence/local/2026-12-20/tiles.csv)和 A/B 互换，用每一区的「纵向行均值＋横向镜像距离列均值－近区总均值」预测另帧；4 行×3 列从逐格 12 个降到 6 个独立值。C106 后白–50% 的平均绝对误差为 0.112/0.087 对数百分点，比同帧独立逐格 0.130/0.130 还低；只保留纵向或横向任一方向各会稍差，说明二者不是同一件事。原屏白–50% 则是分解 0.114/0.117，略差于逐格 0.092/0.092；同高度外区也不沿用这个优势。此结果只表示旧标定残差有可压缩结构，不是硬件参数或新布局。保留最小模型作未来比较，不派实机实验。

- 15:20 用[旧照全部按位置配对记录](evidence/local/2026-12-20/tiles.csv)实算「随灰阶还需要多细的空间图」。同一条件用 A 的左右灰阶差预测 B，再互换；只比较全 72 对共用一个灰阶差、刘海近 12 对共用一个、逐区各用一个。C106 后 **75%–50%** 的近区 MAE（对数百分点）全屏参数 0.187/0.155、近区参数 0.110/0.095、逐区 0.099/0.099：这段一条近区曲线已大致追平逐格。对于 **白–50%**，近区共用参数 0.357/0.265，逐区 0.130/0.130，两者差距明显。故近区低复杂度值得保留，但不能把中灰的简化推广到包含白场的全段。A/B 同会话，分区用既有边界，模型尚未跨日验证。只复算保存的数据，未操作设备或找到 PZA 入口。

- 15:10 重读[Apple 白点校正专利 US10134348 图 3–5](https://patents.justia.com/patent/10134348)与[本机 64×64 WPC 只读记录](evidence/local/2026-12-20-bcal/pza-uniformity.md)，明确了灰阶依赖的证据门槛。专利允许把一张固定的空间通道因子和一个随亮度变化的白点因子相乘，但「两个模块都存在」不等于 WPC 表有第三轴。最简可分模型 `G(position,channel) × H(input,channel)` 下，两个镜像位置输入同一码时，H 在线性阶段的左右比里抵消，G 只提供固定修正，不能单独产生/消除白到中灰的符号反转；后续非线性、局部背光或位置相关的索引另当别论。故继续分开找位置-灰阶交互，不能用 UFTG 的整屏亮度列给 64×64 自动补一个灰阶轴。保留本机 PZA 优先级，不执行 LX-05 或改变设备。

- 15:00 找到苹果自己明确把保黑与随灰阶校正分开的设计：[US20240404479A1 图 8–16](https://patents.google.com/patent/US20240404479A1)的 micro‑OLED 子像素方案把输入灰阶映射到驱动电压域，补偿后回到数字码；非零区采用分段范围，零发光范围跳过补偿。这是 Apple 专利中的架构，不是已确认装在 Vision Pro、PROLED 或 M4 的实现。对 M4 的价值是分辨「按位置乘同一个系数」与「按区域按灰阶或负载加不同校正」，并将保黑与暗场漏光分别验收；不能移植 OLED 电压表，更不是 Mini‑LED PZA 的路径。没有新正常输入，未操作设备。

- 14:50 找到 LCD（非 OLED）的空间 × 灰阶原生对照：[Xiao 等，SID 2025 P-40，图 5–7](https://sid.org/Portals/sid/Files/SID-Digest/docs/P-40.pdf#page=3)的 VA-LCD 产线方法先从多档实拍拟合每个位置的亮度响应，再只保留三个灰阶锚、以 8×8 块降采样，最后由面板 TCON 启动时读出补偿。论文的一张图方案靠同类面板和传统七档标签做训练，不能推广成拿本机一张白照就够。工程量级：假设 64×64、3 灰阶、RGB、16 位，未压缩图只有 72 KiB；实际内屏的 64×64 对象未证实有三灰或用户写入能力，容量也不是接口证据。将该论文留作底层结构正例，不照搬写入、更不改硬件。暂无新 M4 PZA 入口。

- 14:40 [BOE SID 2025 P-63 §4、图 9](https://sid.org/Portals/sid/Files/SID-Digest/docs/P-63.pdf#page=4)给出多灰阶像素校准的实机对照：在一个示例 OLED 模组，用固定 gamma 把测得的亮度误差换算成数字灰阶时，蓝色左侧严重过补偿；改做局部一段或两段关系更好，两段比一段只略优，后者在边缘仍可过补。它支持先确定施加在码值域还是光亮域、再验证灰阶和位置的关系，不支持把离线 `g^2.2` 当本机测量。基于这条和旧照反号，新入口即使支持 RGB 固定贴图也仅通过硬件能力层；要在本机保黑保调光还须验证实际处理域与足够灰阶的位置信息。论文是 OLED 像素路径，不解释 M4 的 Mini‑LED 电流表。未调设备。

- 14:39 用[旧照派生表](evidence/local/2026-12-20/tiles.csv)独立复算一种不改输入零、不提亮的灰阶参考模型：先在同位置插值**带符号**的对数左右差 `q`，再只压预测更亮的一侧。反过来先拆两侧增益再插值时，预测左右比一样，但反号处同时压两边。近刘海 12 对 × A/B，17/24 观察跨零；先拆两侧在 75% 额外掉亮均值 0.096%、最大 0.294%，两锚间最坏 0.315%（84.55% 输入码附近）。注意这个 0.315% 是相对均衡模型的亮度代价，与上一轮单侧仿射抬黑的约 0.315% 数值只是巧合。结果是离线条件算例，无相机复拍、无 PZA 写入或可用空间 LUT；不以小收益推动重写现有遮罩。

- 14:30 评估上一轮找到的扫描前方案是否能直接解决刘海下方两档反号：固定位置仿射 `y=a(x,y)·v+b(x,y)` 若要求输入黑仍为黑，必须 `b=0`，便只能让两档左右比共同乘一个常数，无法同时归零。若放开 `b`，可以让两档碰齐，却改黑位。取[旧照强反号 5 区平均](evidence/local/2026-12-20/tiles.csv)白 +0.622、50% 灰 −0.519 对数百分点，并假定对侧半码的归一光亮为 `0.5^2.2`、黑为零；单侧两点拟合得 `a≈0.99067、b≈0.00315`，会把零抬到假设白的约 0.315%。这是说明代价的离线算例，不是 M4 实测黑位、也不是 NVIDIA 特定处理顺序的预测。若要保黑且两档均匀，要么按灰阶/工作点换增益，要么接受固定增益的折中；这让「找到一张可写二维增益图」与「满足本机需求」明确分层。未操作设备。

- 14:20 找到比 Gamescope 加法平面更贴目标的正式对照：[NVIDIA Warp and Blend](https://developer.nvidia.com/warp-and-blend)对受支持设备公开逐输出、扫描前的强度调整。[Windows NVAPI](https://docs.nvidia.com/nvapi/group__gpu.html)有 `NvAPI_GPU_SetScanoutIntensity`，[厂商资料](https://developer.download.nvidia.com/GTC/PDF/GTC2012/PresentationPDF/S0322-GTC2012-Warping-Blending-Systems.pdf#page=25)明确增益纹理为浮点 RGB；[Linux 示例头文件](https://github.com/NVIDIA/nvidia-settings/blob/main/samples/nv-control-warpblend.h)另支持单独偏移纹理和显示坐标顺序，偏移为零可作单纯乘法。这是有正式配置入口的硬件输出路径对照，非窗口遮罩或抓屏回绘；未证实由固定功能电路而非内部着色器完成，也不是随灰阶变化的空间 LUT、M4 接口或 PZA 证明。下一步用它界定替代路线的必要证据：可配置的坐标增益、作用于最终显示、正常还原；不安装或运行任何软件。

- 14:10 复核四条最新 Codex 记录：[旧款 Pro Display XDR](evidence/local/2026-12-21-bcal/pza-legacy-xdr.md)确有一组分支把 3×3 处理的旁路从另一项选择拆开；单独控制是同厂正例，无法对应到 J604 的 S3–S6。[内屏可见统计](evidence/local/2026-12-21-bcal/pza-readout-scope.md)可查亮度与睡醒行为，未见可识别的逐区采用状态；[主机亮度路径](evidence/local/2026-12-21-bcal/pza-host-observation.md)仍只证实全局标量。[启动控制和厂商数据](evidence/local/2026-12-21-bcal/pza-boot-inputs.md)未发现单独电流输入，厂商数据仍整份交付。此前的假成功证据（函数返回、统计正常、开关同名）均不能升级。阶段决定：非实机探索优先追有已知正常可调用上游的空间图像路径，不再按相邻字段重复试探。无设备操作。

- 14:00 核对 RGB 合成旁路的公开契约：[AppKit `behindWindow`](https://developer.apple.com/documentation/appkit/nsvisualeffectview/blendingmode-swift.enum/behindwindow)确实跨窗口混合/模糊，但相叠的同类视图由层级更低者胜出；这不承诺三个独立公共视图串联读取上一步结果。[Core Animation `backgroundFilters`](https://developer.apple.com/documentation/quartzcore/calayer/backgroundfilters)提供背景滤镜，但描述的通常是父图层内容，并不承诺把背景矩阵应用到其他进程窗口。不能简单拼两个 API 文档就把已有 LX-01 的私有合成验证宣称成公共跨窗口 RGB，也不能用此说明本机正常接口没有任何办法。仍以已通过的双窗口 SDR 样机作为合成对照（不是扫描输出），不改实机配置、不把此旁路取代 PZA 研究。

- 13:50 补查贴近刘海形状的像素路径。[Apple US10283062《Display with pixel dimming for curved edges》](https://patents.justia.com/patent/10283062)描述显示硬件把像素亮度与按样条边界计算的空间因子相乘，用来平滑弧形边缘。该因子按几何位置而非逐屏相机测量，无当前灰阶选择的证据；即使量产存在同类模块，也不能把几何边缘抗锯齿直接当成刘海下方亮斑校正、用户可写地图或 BCAL/PZA。从图形边缘过渡走向面板内部补偿，至少须有正常的独立任意区域配置或从实测得到的增益图证据。本轮将该专利保留为像素乘法的结构对照，不升格为 M4 候选入口。未操作设备。

- 13:40 [Apple micro‑LED 专利 US12236850B2](https://patents.google.com/patent/US12236850B2/en)给出独立的二维温度处理实例：稀疏传感估计经时间滤波和二维插值，按全屏平均值改模拟供给，再按局部温度分布改像素亮度。这是 micro‑LED 举例，不是 J604 参数或控制。结合已验证的内屏 18×18 模拟支路，温度／历史可以改变空间结果而不重写 PZA；因此即使同图案在热机、冷机下左右差不同，也不能把变化自动归给原厂分区偏移，且「静态」表会因电流工作点变化而产生动态输出。区分两者需要温度、图案历史和工作点的同次观测；旧白场帧不能承担此归因。只做来源核对，无设备操作或新配置入口。

- 13:30 把参考模式分成两个不同控制对象。[Studio Display XDR 白皮书 12–13 页](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=12)称普通高质量参考模式为同步 LCD 和背光可增加少量帧延迟；特定 DICOM 预置则明确关闭局部调光，同时换灰阶传递曲线并抬高黑位。于是即使某一预置观察到亮斑/延迟变化，也不能当作只关闭出厂分区补偿的对照。[Codex 的跨代对照](evidence/local/2026-12-21-bcal/pza-split-bits.md)另外在两份 M5 固件里仍看到相关选择共用有效标志，此证据不是跨代独立开关；不能由另一机型的预置推断 J604 正常可用。无设备操作。接续研究以减少像素路线与背光路线的误归因为主，不反复计算旧照片的同一结果。

- 13:20 给 RGB 旁路补足验收边界。[Ohno 与 Brown 的 NIST 色度计研究](https://www.nist.gov/publications/four-color-matrix-method-correction-tristimulus-colorimeters-part-2-0)以实测响应和光谱模拟不同屏种，发现为一种屏拟合的四色校正矩阵不能有效矫正另一种。[Apple 测量说明](https://support.apple.com/en-qa/105101)也明确要求仪器的色匹配函数与预置一致，Studio Display XDR/PROLED 的 Apple CMF 2026 不能默认套到 M4 旧照。已有 RAW 若日后能取同一白/灰帧的多个响应通道，先看 `ln(R_L/R_R)−ln(G_L/G_R)` 与蓝绿同类指标；在已去黑电平、无饱和的线性响应、乘数对各波段相同时，公共明暗倍率抵消。非零只能说明不符合这一简单模型，可能来自屏、光路或相机，不能直接当色差值、也不能归因 PZA。只比较新增验收条件，未要求设备操作。

- 13:10 用同一[既有 72 对数据](evidence/local/2026-12-20/tiles.csv)补蓝与绿刺激的可迁移性，避开曝光告警较多的 50% 红。每区分别求蓝全码−蓝半码、绿全码−绿半码的左右差变化，再作蓝−绿差。原屏全区两帧均值 −0.062/+0.061 对数百分点，方向不一致；C106 后 −0.745/−0.667，且 64/72 和 69/72 区为负。近刘海从 −0.016/+0.103 到 −0.497/−0.732，同高外侧也出现 −0.623/−0.676。因此白灰的区域规律不能自动迁移到所有原色，尤其不能用一组白灰验证就声称提升色彩均匀度。蓝绿是分开拍的不同刺激、读取相机主响应，不是同帧色度对照，且不同刺激可触发不同背光；不排除曝光、响应曲线、合成或会话漂移，不把差异认作 C106 或 PZA 因果。只作离线复算、未动设备。

- 13:00 对同一[旧照摘要](evidence/local/2026-12-20/tiles.csv)留出第三个灰阶：只用一帧白与 50% 两档估另一帧实际 75%，再交叉反转。固定权重以输入码 `g^2.2` 转换（75% 在两端间权重约 0.401，不是 M4 实测 EOTF、也不是电流档位）。C106 后近刘海 12 对的 MAE 降到 0.080/0.077 对数百分点（等权 0.125/0.123；只用白 0.457/0.455）；同高外侧 24 对却是 0.157/0.232，比直接用 50% 的 0.154/0.142 更差。原屏近区该权重只赢一个方向。故不存在证据指向一个固定、通用于全屏且等于 PZA 电流分段的曲线；近刘海中高灰过渡可以在今后独立实拍中作为待复验目标。纯离线、不新增实机任务。

- 12:50 不按反号选区，直接用[旧照全 72 对](evidence/local/2026-12-20/tiles.csv)，以原屏 A 的「白减 50% 左右差」预测 C106 B，再反换且不拟合系数：r=0.923/0.895，去行列均值仍 0.860/0.861；但刘海近 12 对去行列均值后仅 0.675/0.248，细部不能直接做新图。更有区分度的是 75% 减 50%：近区无补偿旧图预测 MAE 0.132/0.188 对数百分点，优于零差 0.274/0.251；同高外侧 24 对却是 0.181/0.194，均劣于零差 0.147（即使原相关约 0.7）。因此旧照片可作为近区的中灰基线，不宜推广外侧；两帧是同会话，无补偿是无 C106 而不是关闭原厂 PZA。另[新 Codex 温度支路记录](evidence/local/2026-12-21-bcal/pza-temperature-route.md)指出 18×18 网格在模拟中独立更新，两组 PZA 表不重写；[Apple 公开实例](https://patents.google.com/patent/US20240339086A1/en)允许网格来自传感或估算，格数不等于传感器数。未操作设备。

- 12:40 重算[既有 S3–S6 代理与相机摘要](evidence/local/2026-12-20-bcal/direction.json)的目标敏感性，等权 2 个焦距 × 白/75%/50% 三档，排除 25% 告警数据。更广核心区按 MAE，S6 在 6/6 条件最佳；刘海近区平均 MAE 却为 S5 1.6683、S6 1.6687 百分点，差别几乎没有。近区各条件 P95 看最明显的残差，S3 赢 5/6，平均 P95 为 3.619，而 S6 为 3.983；如果目标改成六个条件里最坏的 P95，S4 最低（4.089）。这不是挑可写新档位，只是说明现有 S6 的白场平均匹配会因关注区域、尾部差异和验收目标而翻转；不能把它当刘海斑块的解释或直接反向补偿。无设备操作。

- 12:30 用[逐区实拍摘要](evidence/local/2026-12-20/tiles.csv)把反号区按第三档 75% 灰与同坐标原屏回看。20 个 C106 后反号区，18 个在 A/B 两帧均由白→75%→50% 同向递减；其原屏 20/20 也同向，三个均值原为 +6.210/+5.629/+5.216 对数百分点，C106 后为 +0.589/−0.072/−0.305。三档最强的 5 区也都按此顺序。一阶分解：20 区白减 50% 的原有差 0.994，C106 后 0.894；并非校正从零创造这项灰阶依赖，更符合把原有随灰阶变化的左右差移到零点附近、才显出翻号。比较是同一历史拍照会话且按校正后结果选区，不识别校正的因果效应，也不区分光学与背光。对 PZA 的下一步判断：应寻找随工作点变化的空间校正证据，不再把只对一档亮度吻合的分区表视为通用解释。无设备操作。

- 12:20 把[既有 72 区的反号](evidence/local/2026-12-20/tiles.csv)作逐行复算。C106 后 20 个稳定反号区**全是白场左高、50% 灰右高**，没有反方向；其中 12 个集中在起点距屏顶 156、216 像素的两行（该两行一共 18 对）。再要求两档平均残差绝对值中较小的一档也超过本区同档 A/B 最大差，仍保留 18/20，其中 11 个在这两行。这个筛法只作重复性描述，不是噪声置信区间；若用更严格的 ±0.30 对数百分点门槛则只剩 5 个，均在两行。故不要把全屏稀释掉的差值解释成全面 PZA 问题，也不要把同一处理会话的 A/B 当作跨日复现。未动设备。

- 12:10 用[既有逐区实拍摘要](evidence/local/2026-12-20/tiles.csv)（blob `6d9ca730ac754d0f6cd8808e369a241d7180640b`）独立复算。取 72 个镜像区、白/50% 灰及 A/B 两帧，仅把两帧同向且两档相反算作翻号：原屏 0/72，C106 后 20/72。用 A 选每区固定对数修正，B 验证，再反换（同会话、不是独立复拍）；目标为每区白/50% 两档绝对误差的较大值。平均最差误差（对数百分点）：原屏无修正 8.564，白场修正 0.690，取两档中心 0.405；C106 后不再加修正 1.006，仅按白场加强 0.703，两档中心 0.416。后 20 个区域不存在既能把白场更平、又不恶化中灰的非零固定修正。这里是逐区理想对数移位的离线检验，不是新遮罩、不测色、不估计全屏 HDR，也不定位 PZA；实际硬件若只支持固定二维改动，至少应以白/中灰双档验证，而不能仅凭白场改善。未动设备。

- 12:00 给刘海附近的装配应力假设补了可区分的量。[Corning SID 2025 P-180](https://sid.org/Portals/sid/Files/SID-Digest/docs/P-180.pdf)对 IPS/VA 样品分别测面形与暗态光场，并用偏振测量确认应力形变能改变 IPS 样品的出射偏振；VA 样品正视不明显、斜视才显著。[Corning 的边缘漏光实测](https://www.corning.com/media/worldwide/cdt/documents/1_WP45.pdf)也用黑场照片与独立的延迟量测联系热应力，而不是从白场亮斑反推。这些是不同 LCD 实验，不能认定 M4 有装配应力，更不能照搬施力实验。判读：亮暗斑随拍摄角变化仍不足以归因，普通 IPS 光学与相机也会变；但同场景同位置的偏振**比例**变化（而非单一 RAW 通道变亮）可反对「只是标量背光增益」的最简解释，仍不能单独证明应力。现有旧照没有偏振记录，不强行分辨。无新实机任务、无设备操作。

- 11:50 复核 [Codex 最新重装链审阅](evidence/local/2026-12-21-bcal/pza-reload.md)：13 份 DCP 的待处理位在软件重装路径后清掉，不构成硬件独立回执；11 段背光程序的静态读点未支持 S3–S6 的独立选择。已见能单独等待的一项是 Sloper 相关行组，不是该电流表；读取的写回属于统计。结论只覆盖这些记录，不证明硬件绝无能力。把「重装、传输、光学」分开之后，再看重复的待处理标志或整屏统计已不会提高结论；不建议重跑待机或未确认的路径。下一轮回到正常接口和已有 LCD 色差路线，保留 PZA 跟踪。未操作设备。

- 11:40 [VESA DisplayHDR CTS 1.2](https://displayhdr.org/Performance-criteria/)独立列出暗棋盘的黑位、同画面静态对比度、字幕切换时固定灰块的亮度波动，分别对应调暗能力、明暗共存和可见副作用；不是把一张白场测三次。对既有 LX-02 的解释：暗部响应变化是局部处理的线索；固定灰块被字幕拉亮/拉暗是副作用，不是调光强弱指标。只见后者为零，不能称关闭或保留；两项均要和同刺激的基线比较。这里借用衡量对象，不把 VESA 认证门槛外推或将相机 RAW 当绝对 cd/m²。无设备操作；仍无内屏独立 PZA 开关。

- 11:33 补核三项边界。[LTT Labs 的同厂外接屏实测](https://www.lttlabs.com/articles/2026/04/11/apple-studio-display-xdr-display-testing-results)在所测 SDR 中白窗面积变化不改亮度，同时报告小亮物周边有光晕；另有 HDR Video 约 1000 nits 平坦。峰值曲线不能判断局部调光是否保留。遇到已有 LX-02 匹配材料，分报静态均匀度、白场/高亮、以及移动同样亮块时保持码值不变的近邻与远处暗背景响应；暗背景有变化只证明场景依赖，不足以定位 PZA。[Apple PROLED XDR 技术纸](https://images.apple.com/macbook-pro/proled-xdr-display/pdf/PROLED_XDR_Display_Technical_Paper.pdf#page=7)确认支持维修 profile transfer 的新分支是无背光的自发光 tandem OLED，可作逐像素路线对照，不是 M4 PZA 入口；维修 profile 内容未公开。另复核[外接记录](evidence/local/2026-12-21-bcal/pza-external.md)的主机 PWM gain 数组仅 192 个项；不能等同于为 2,304 区各传一个独立系数，也不排除另一路或在屏内展开。无设备操作或新任务。

- 11:30 把原生路径的验收指标拆成均匀度与高亮保留。[EIZO CG276 手册 §3-9](https://www.eizo.com/support/db/files/manuals/ColorEdge/CG276/Manual-EN.pdf#page=34)展示真实的两种 DUE 模式：Brightness 为保峰值与对比度不修高灰阶亮度，Uniformity 连高灰阶也修；更换模式后要求重新校准。[ColorEdge 原厂报告说明](https://www.eizo.com/library/management/coloredge-factory-report/)区分多灰阶二维调整与事后换独立传感器做 25 点亮度/色差质检。对 M4 的意义：不能只看白场更平就认为方案胜过 C106；刘海区左右差、同条件下高亮与局部对比度损失须独立报告，验收不要仅重用拟合帧。此处只比较验收与取舍，没有新接口，不触发校准或实机实验。

- 11:20 核对同厂两条公开再校准路径。[Apple Pro Display Calibrator](https://support.apple.com/en-euro/guide/mac-help/mchlff4659b7/mac)面向部分 MacBook Pro 及外接屏，Full Calibration 公布范围是白点、原色、亮度与伽马；[Studio Display XDR 白皮书 Custom Calibration](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=24)说明外接屏的三种校准均保存在屏内，却与单列的出厂像素／LED 区校准不同。[Apple 向 FDA 提交的 K253582 第 5–6 节](https://www.accessdata.fda.gov/cdrh_docs/pdf25/K253582.pdf#page=6)则把医学 DICOM 校准列为指定桌面屏软件，明确排除笔记本内屏；公开说明未把二维增益导入列作功能。故「校准能写到屏里」不足以支持经同一入口写自定义 PZA。这一轮把公开校准工具从候选入口降为光学基准，未更改任何设置。

- 11:10 同厂硬件对照强于 SB7900：[Apple Studio Display XDR 白皮书第 8–10 页](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8)明确区分 TCON 同步驱动的 LCD 与 LED、保存并应用像素校准及 2304 区光特性数据，并保留局部调光。[Codex 的 DP865/DP855 对照](evidence/local/2026-12-21-bcal/pza-external.md)在外接屏固件识别到 PWM 增益与偏移的独立处理；本机 J604 只读匹配 DP855，未见对应的可逆独立入口。外接产品的原厂应用是已确认事实，独立控制是代码证据，不是用户权限或本机实测；不能移用命令、也不把外接屏的刷新率相关调光节拍等同于 M4 的载波。未操作设备。后续优先比对已公开的同厂空间校准用法，并保留 WPC、RGB 合成与显示光学路径。

- 11:00 交叉核对 SB7900：[原厂产品说明](https://www.synaptics.com/company/news/synaptics-launches-smartbridge-sb7900-local-dimming-ic-enable-larger-higher-contrast-higher-resolution-automotive-touch-displays)确认芯片同时驱动背光与 LCD，并使图像参数与背光计算同步，但未说明逐区修正后的值是否反馈至 LCD 亮度重建。标准 eDP 输入和 AUX 支持本身不是逐区写入协议。[同组作者专利 US12592205B2](https://patentsgazette.uspto.gov/week13/OG/html/1544-5/US12592205-20260331.html)用同一位置四灯／两灯／一灯的相对实测拟合扩散滤波器；这与论文用于拼装逐灯响应的四组测试图不是一回事。前者标定光扩散，后者与其结合算逐 LED 修正；两者不是同一张表，也不能据此给 M4 的 PSFA/PZA 推定字段。结论维持：同管线两类功能可设计共存，写入与重建反馈均无可迁移的公开证据。未操作设备。

- 10:50 找到实际硬件正例：[Synaptics SB7900，SID 2025 P-56，图 1、6、7 与表 1](https://sid.org/Portals/sid/Files/SID-Digest/docs/P-56.pdf)。车载 LCD 芯片先算随画面改变的分区目标，再在背光输出路径按 LED 做静态均匀度修正；LCD 图像处理走并行路径。作者还用实测全亮图检查四组分区图重建，不能匹配则弃用。实测 600 nit 的不均匀度 `1−Lmin/Lmax` 从未校正 40.89%、传统校正 14.14% 到该方法 5.66%；100/1000 nit 亦有类似结果。它推翻「局部调光与分区均匀度必须二选一」的通用推论，但论文的动态局部调光证据是结构图，不是复杂混合画面跨帧实测；无终端用户 API 或 M4 同构证据。优先追该结构的亮度修正位于重建使用的背光估计之前还是之后，并保留实拍全亮作模型检验而非反推 PZA。未操作设备。

- 10:40 找到一个已经量产、但不满足本项目约束的对照。[ASUS PA32UCXR 原厂手册 §3.1.2 Image / Settings](https://dlcdnets.asus.com/pub/ASUS/LCD%20Monitors/PA32UCXR/PA32UCXR_UG_English.pdf?model=PA32UCXR#page=43)有公开的 `Uniformity Compensation` 显示器菜单，但明确要求关掉它才能启用 `Dynamic Dimming`。这个对照确认厂商可以提供正常的均匀度开关，却不证明能边做局部调光边启用此均匀度模式，也不证明开关对应分区电流偏移或允许导入自定义图。该方法不作为 M4 PZA 目标的等效解；后续优先找两种功能能独立共存且有实测的对照。未操作设备。

- 10:36 改用旧 EOS 90D 的 **1/125 秒**计算：若两侧恰有异机实测的稳定 14,880 Hz 且等长曝光，各覆盖 119 个整周期。非负周期信号的任意余段最多含一整周期能量，故左右比相对真实周期均值之比只可能落在 `119/120` 至 `120/119`（−0.833% 至 +0.840%），不需方波或同相；这不能把实际相同的均值拍成约 9% 左高，但不约束较慢包络、真实光量差或相机误差。另独立重读[模拟结果 JSON](https://github.com/nateafish/apple-display-uniformity-research/blob/7bd1dd10ee10f03c5875115fa28167e8e26884fe/evidence/local/2026-12-21-bcal/pza-current-only.json)：4032、1088、0 个非零分区值可以共享相同 A/B/C 和启用写入表现；两个 `pending=2` 情形也分别保留 4032 与 0 个值。反向观察到 A/B 变化但旧分区表未变。故统计字、启用写入与 pending 均不能单独作分区生效回执；这仍只核对模拟输出，不是实机表测量。无设备操作或新接口。

- 10:30 [Codex 新记录](evidence/local/2026-12-21-bcal/pza-switch-paths.md)未找到可逆、只关闭 S3–S6 的正常入口。另用 [Notebookcheck 同年 14 英寸 M4 Pro 样机的 14,880 Hz 光学测量](https://www.notebookcheck.net/Apple-MacBook-Pro-14-2024-review-The-M4-Pro-and-matte-display-are-massive-upgrades.914597.0.html)做量级对照：若目标机也有相同稳定载波、脉冲重复且矩形，1/60 秒覆盖约 248 个周期，单点曝光相位误差相对周期平均值小于 0.41%；该条件未在目标机验证。这只约束稳定高频 PWM 的相位别名，不约束逐帧调暗、热漂移、区域不同占空或相机其他误差。已有 RAW 若显示数个百分点差异，不应未经验证就归咎于这种高频载波；也不能据此确认 PZA。未动设备，继续看独立硬件路径。

- 10:20 [TI 驱动说明](https://www.ti.com/lit/ab/sboa189/sboa189.pdf#page=2)区分调峰值电流与调 PWM 占空比；[Lumileds 数据表图 8](https://lumileds.com/DS206-LUXEON-3535-HV-Datasheet#page=11)给出另一种 LED 的非线性电流—光输出曲线，不能代作 M4 器件规格。独立离线反例：归一化连续电流 0.5 与峰值 1、50% 占空两者均值一样；假设光通量正比于 `I^0.95`，光均值分别为 0.51763 与 0.50000（后者低 3.41%）；线性时才相等。指数是假设，不是 M4 拟合值，且 M4 摘要甚至还未证实是实测平均电流。由此不把 +0.5 mA 或某个电流档位直接换算为亮度百分比；保留单独的光学指标。无设备操作，无新正常入口。

- 10:10 [非拆机光学测量对照](evidence/backlight-psf-vs-system-response.md#12-月-21-日-1010非拆机不等于只靠桌面图案可读出单区扩散)：Nichia 在不拆屏的条件下获得背光光分布，但依赖独立控制 LCD 驱动与背光；普通 M4 屏幕图案不具备这个条件。实测文献还有中心眩光和顺序测色造成亮度倒置的反例。已有 RAW 可优先比较同帧左右，不把普通亮晕当成 BCAL 或单区背光证据。未操作设备；没有新 PZA 配置入口。

- 10:00 [Apple 零件记录](https://support.apple.com/en-gb/123123)明确说逐件原厂校准数据在制造时上传、维修时取回。[11 月版 Repair Assistant](https://support.apple.com/en-au/123128#qualifying-parts)新增的 `display profile transfer` 则明确限列出的 2026 PROLED XDR 机型，2024 M4 仅列显示器为可完成校准的维修件。不能把后者外推为 M4 的自定义二维图导入，也未公开说明服务数据究竟包含哪些 PZA 记录。将正常维修取回原厂校准和正常用户编辑分开；无设备操作或维修触发。

- 09:50 独立复核 Codex 新提交的[分组隔离](evidence/local/2026-12-21-bcal/pza-output-filter.md)与[待机/标量对照](evidence/local/2026-12-21-bcal/pza-standby.md)：25 个模拟步骤与 8 份固件 11 个入口支持 S3–S6 分区输出可在模型中单独归零，双轴组、35 个统计字与上界不变；这是人为提供的模拟条件，不存在已确认的正常开关。待机前后四组状态检查都仍视为启用，回退整屏上界造成 21 处其他变化且两组分区字不变。只降低整屏倍率或再尝试待机都不能验证或关闭这一项。未复跑固件、未操作实机；保持 Codex 原记录。

- 09:40 [下部暗场反转敏感性](evidence/local-results-independent-review-1910.md#0933-下部翻号对暗场漂移敏感不当作零效应对照)补做阈值计算：第二对原 +0.04250 mA，观测暗场偏移 −0.12775 mA；若仅约三分之一（33.27%）偏移也进入两个亮块的观测，符号即归零，再多就反向。假定偏移影响从零到全量时，第二对为 +0.04250 至 −0.08525 mA，并非置信区间。两类系统诊断各自查询并耗时；现有摘要不能单帧对齐，不必拿该低位对照否定或确认 PZA。设备未动。

- 09:33 [核对下部对照的暗场漂移](evidence/local-results-independent-review-1910.md#0933-下部翻号对暗场漂移敏感不当作零效应对照)：未经校正两对为 −0.08580、+0.04250 mA，同码暗场敏感性处理后第二对 −0.08525。近刘海仍约 +0.50 mA。只一条低码暗场及右刺激，诊断分别查询，不当同帧、独立仪表或 PZA 证明。保留小反向差候选而不称作已知零效应。未新增实机任务。

- 09:30 排除另一种容易误判的对照：Linux AMD [ABM 接口说明](https://kernel.org/doc/html/next/gpu/amdgpu/display/display-manager.html#display-properties)支持正常设置省电等级，[DMUB 分派](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/amd/display/dc/dce/dmub_abm.c)也列 Mini‑LED；但 [CACP 实际设置](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/amd/display/dc/dce/dmub_abm_cacp.c)传的是整屏背光量、渐变时间、屏实例，以及 SDR/HDR 各四个强度级，`panel_mask` 选择整块 eDP 屏，不是分区。不能因为有正常 setter、Mini‑LED 路径和数组就当作 PZA 类接口。未找到 M4 新路径，未操作设备。

- 09:20 [只用共用暗背景的同批近区和外区](evidence/local-results-independent-review-1910.md#0920-同一采集批次的近外差主要来自左侧不是背景变了)：近区相对外区，左侧亮块的整体报告多 0.21805 mA，右侧多 0.03615 mA；两种刺激顺序得到近外双差 +0.18280、+0.18100 mA。差异主要来自左侧位置响应而非暗基线；仍未与同批实拍对应，不归因 PZA 或 LED 电流。没有新增本机任务。

- 09:10 [复算同高度外区与刘海近区](evidence/local-results-independent-review-1910.md#0910-刘海近区与同高度外区能推翻共同倍率的解释)：两地 S3 左右码差只差约 2.2%，换边时的整屏电流报告差却差约 57.5%，两焦距历史白场的强弱排序还相反。三者不能按同一倍率互换，不否定 PZA 参与。保留同高度外区作为下一次同场光学/电流对照的必要位置，未新增实机任务。

- 09:00 [复数跨代打包及传输样本](evidence/local-results-independent-review-1910.md#0900-跨代配置记录没有给出中间状态传输变种也没有另一份区数据)：8 份固件的 11 个入口在最终都把四个校正位同时置位或全不置；其中三条的表后 OR 是时序差异，不是独立配置。四组传输用例净负载同为 4,032 字节，未见另选后端数据。不是实测电流，也不能排除未观察的路径。未动设备。

- 08:50 排除一个具体误线索：Asahi [J604 初始设备树补丁 v3](https://lore-kernel.gnuweeb.org/linux-gpio/20260811-apple-m4-initial-devicetrees-v3-9-6bf32d45ad0b@cyberchaos.dev/T/) 中出现的 `pwm-leds`/`fpwm1` 明确标为 `kbd_backlight`，不是屏幕 LED。iFixit [2021](https://www.ifixit.com/Teardown/MacBook%2BPro%2B14-Inch%2B2021%2BChip%2BID/145718) 与 [2023 M3 Pro](https://www.ifixit.com/Teardown/MacBook%2BPro%2B14-Inch%2BLate%2B2023%2BM3%2BPro%2BChip%2BID/167049) 标出的 TI 器件也不是 J604 实证；现查到的 [J604 官方手册](https://support.apple.com/en-ca/120922) 不提供区驱动型号。保留实际区驱动身份为未知，不从键盘、相邻机型或 UI 字段推断。下一轮以仓库两版 DCP 已有数据对照为入口，未操作设备。

- 08:40 [核对 TI/ADI 量产芯片逐通道校正](evidence/local-results-independent-review-1910.md#0840-量产驱动有独立逐通道校正不必替换局部调光算法)。物理上可把峰值电流修正和逐帧 PWM 分开，目标比 SIM2 的整套渲染替换更贴切；不为 M4 提供芯片型号或可写入口。下一步针对 J604 正常配置的分离性和确认回读，不重复同样的预置与统计检查。未改设备。

- 08:36 [核对异机实际可控双层显示与 PSFM 尺寸](evidence/local-results-independent-review-1910.md#0836-实测异机正对照与-psfm-容量下界)。SIM2 有正常路径可分别指定光源和像素、且实拍亮度计证据支持，但替换了原自动算法，不是 PZA 单项关闭。J604 的 PSFM 体积排除逐区一张 16 位 27×27 密集裸核（以已核对的 2,010 个非刘海区为下界），只缩小格式假设，不排除共享或稀疏模型。未动设备。

- 08:30 查到[真正能复测逐区的同类设计](evidence/local-results-independent-review-1910.md#0830-正对照有逐区光反馈的设计会明确分出测量和正常显示)：ST 区分测光并更新偏移与正常逐帧查表，ATI 则区分屏端回报能力表与逐帧亮度命令。J604 目前没有「传感来源、分区、对应帧」三者相连的证据，不把汇总计数当光反馈，不重复搜同一诊断。下一轮回到正常可调用等效路径。

- 08:20 [分开光形与总亮度](evidence/local-results-independent-review-1910.md#0820-区分光场幅度与光形不能只看-psf-平面相关)：固定增益改变总光量但不改变归一化的单区扩散，另一种光形可保持同总量。Apple 专利中的多组横纵权重可以服务同一空间重建，不能仅由数组数认定有电流轴。当前无可复查的 PSFM 全消费代码，下一轮查公开运行时反馈参照，不动设备。

- 08:10 [复算已归档 PSFM/PSFA 结构](evidence/local-results-independent-review-1910.md#0810-psfa-体积与空间平面吻合未见独立工作点轴)。目标 PSFA v4 解压长度与三张对齐刘海的光学平面吻合，排除每个 S3–S6 工作点各存同格式整图的布局；不排除在别处做随电流变化的计算。PSFM 暂只证实头部和大小，优先查正常消费侧如何索引。未读取原始校准或动设备。

- 08:00 [核对厂商原始测量流程](evidence/local-results-independent-review-1910.md#0800-测光前后的区别在原厂流程中真实存在但-j604-顺序未知)：公开实例能区分同一背光的原始亮度、逐区校正电流和校正后亮度；Apple 的 BRC 专利分开描述光学权重与内容估算，却没说明 J604 光学权重在哪种驱动下测得。后续优先确认 PSF 是否具有独立工作点维度，不把专利当量产旁证。没有设备操作。

- 07:50 独立对照 [BRC 正常光学模型与 LED 数字路径](evidence/local-results-independent-review-1910.md#0750-brc-即便用-pza-前的-led-数据也可能预先计入固定偏差)：固定逐区增益可以被模型中的逐 LED 光学权重吸收，取样点在 PZA 前并不足以排除这层影响。实机存在分开的 PSFM/PSFA 载入链与相同刘海几何，不证明权重包含 PZA。下一轮追工厂测光参考驱动及模型有无工作点维度，未动设备。

- 07:40 按 Nathan 的优先级独立接手 PZA（消息中写 PZT）。[离线光学反例](evidence/local-results-independent-review-1910.md#0740-同一个-pza-背光差可呈现三种灰阶结果)说明同方向背光差在像素补偿与透过率上限下，可在白场显现而在中灰消失或反号；实拍匹配不能当作 S6 启用回执。下一步核对 BRC 是否消费 PZA 后的实际光场估计，不重复人工编排加载时序，不动本机。

- 07:35 复核 [Codex 的只读结果](https://github.com/nateafish/apple-display-uniformity-research/blob/7946fa5b74917b19cd6cd14e2eb372adf39c9872/evidence/local/2026-12-21-bcal/pza-presets.md)：J604、27.4（26D5036g）的 `CustomPresetGlobalBacklight=false`，同版本两份编辑器切片都据此跳过 Local Dimming 控件。11 个有效预置无一请求全局背光，另 40 个槽无效，0 个读取失败。未直接读到添加表单、未新建或切换预置。已结项 LX-06，不用再找按钮，不推断实际背光状态或 BCAL 生效；本构建不再沿正常预置入口重复尝试。其他硬件及光学路线保留。

- 07:30 对照 [VESA 固定灰块随邻区改变的测量](evidence/apple-reference-mode-backlight-policy.md#0730-vesa-对照有无场景耦合与固定左右亮差分开)。左右比相同并不能排除两侧共同调暗；独立保留各侧同一位置的场景响应与左右差。只是方法借鉴，不新增实机任务，不当作 BCAL 停用证据。

- 07:20 整理[官方「打开局部调暗」的本机只读交接](LOCAL_EXPERIMENTS.md#lx-06先只读内屏自定义预设是否显示打开局部调暗)，只验证 J604 表单有没有、可不可编辑，与 HDR 是否并列；不保存预设、不改开关、不把它叫作独立停用 BCAL。未排期或执行。

- 07:10 [更正局部调暗文档版本](evidence/apple-reference-mode-backlight-policy.md#0710-更正macos-27-官方帮助明确把局部调暗与-hdr-分列)。macOS 27 官方中英文帮助明确把按区域调亮度与 HDR 分列；26 中文仍重复 HDR 文案。存在正常系统设置文档，不等同于这台 M4 的预设可改或能独立关闭 BCAL。未查看或修改本机设置。

- 07:00 对照私库与本机交接整理早间恢复点：本机结果未更新；原厂 BCAL 继续只追正常的应用回执，WPC 像素网格仅保留为独立待授权验证，主动开发的可用对照仍是中心中灰与周围白场两区。复算脚本、原始证据和无效路径均保留。未动设备。

### 早间恢复点

- **硬件分区路线：** [BCAL 本机实例](evidence/local/2026-12-20-bcal/README.md) 已找到，但接收、控制器应用、以及是否加重特定灰差不能互相代替。新的进展至少应是一条正常系统生成、与同次刷新或启动匹配的应用证据，或能保持其他处理不变的正常设置契约；退出码、模式名、正常出图不再当代理。
- **像素层路线：** [实机 WPC 对象](evidence/local/2026-12-20-bcal/pza-uniformity.md) 与 BCAL 分开，并非同一开关。若以后另行授权、且正常回退可验证，再做[既有 LX-05](LOCAL_EXPERIMENTS.md#lx-05未获执行许可独立验证像素均匀度层对刘海亮差的贡献)；没有授权就继续其他正常路径。
- **相机与 RGB 方案：** [中央与周围复算脚本](scripts/compare-notch-center-gray.mjs)和[低复杂度灰阶对照](evidence/gray-curve-codebook-baseline.md#0530-同一形状只随灰阶调强度够不够)保留了明确的结果和边界。在 50% 灰观测中心，另把白场观察周围，按同场物理位置核对；两端点图是验收基线，不是底层实现或新实拍。普通整屏 gamma、照片 Gain Map 和几何边缘 Gain Map 已分开。

### 续查记录

- 06:50 [读康宁非接触形变测量与黑态漏光对照](evidence/local-results-independent-review-1910.md#0650-康宁实验中的形变是独立测量不是从亮斑猜出)。它需要独立的几何观察；该电视实验不能证明 M4 的灰斑由应力导致。短期不增本机任务，未动设备。

- 06:40 更新尚未获执行许可的 [WPC 对照 LX-05](LOCAL_EXPERIMENTS.md#lx-05未获执行许可独立验证像素均匀度层对刘海亮差的贡献)：左右差不变只说明两个变化相同，不说明像素层对出光没作用；应同时保留左右各自响应、参考区与原状恢复。没有新增操作或实验结果。

- 06:30 复核近期公开 CAGainMapLayer 与跨窗滤镜线索。没有找到新的 macOS/J604 正常写入证据；回到既有 [INTERFACES](INTERFACES.md) 的判断：自有图层构建、物理显示生成三个值、普通桌面 App 可控整区 RGB，是三个独立阶段。暂不重复搜同组名字；下轮优先检查已有效 WPC 网格与已有相机证据能否切开背光/像素两种解释。本机结果索引无新增，未操作设备。

- 06:20 [对旧灰阶资料尝试固定漏光模型](evidence/gray-curve-codebook-baseline.md#0620-固定漏光项不是旧照片的较好插值模型)：用两端点预测第三档，假设固定漏光的误差在各分组不低于已有插值，C106 周围最明显。只淘汰这个简化预测，不排除物理漏光或应力。未操作实机。

- 06:10 [用 sRGB/P3 转换实算 RGB 保存位置的重要性](evidence/local-results-independent-review-1910.md#0610-即使在线性光中-改变-rgb-的位置也会改变结果)：即使都在线性域，逐通道增益与跨色域转换先后仍不等价；纯绿示例最终红分量相差 .01243。只建立实现验收基准，未操作设备。

- 06:00 [用厂商实测示例约束单分区校正的直觉](evidence/local-results-independent-review-1910.md#0600-用实测过的背光扩散说明单区增益的限度)。若约 30% 出光来自中心灯，单灯 ±10% 只改当地约 ±3%；不要把相机像素亮差直接换算为分区增益。是独立装置示例，未操作设备或发现新写入口。

- 05:50 [把几何边缘三通道和任意 RGB 网格区分为可检验现象](evidence/local-results-independent-review-1910.md#0550-边缘生成的三通道不等于任意-rgb-图)。同一标量场若只做子像素位移，平坦内区不会因此分色；只看到轮廓颜色变不算全区逐色乘法。未操作设备。

- 05:40 [用曝光积分检验旧相机快门的解释边界](evidence/local-results-independent-review-1910.md#0540-旧照片的快门不能单凭标称刷新率排除时相误差)。如果两侧时间调制相同，左右比会消去；局部相位或曝光窗口不同则未必。模型不测 M4 PWM，不更改设置或分派新任务。

- 05:30 [检验同一形状随灰阶调强度的上限](evidence/gray-curve-codebook-baseline.md#0530-同一形状只随灰阶调强度够不够)。中心一张图调强度减到 .137，已有两端点按位置插值 .104；一张图不是全无作用，但保留两张位置锚点更贴近旧照片。仅离线，不代表存在 M4 写入口。

- 05:20 [检查旧照片的半灰残差是否连片](evidence/rgb-half-code-near-vs-full.md#0520-半灰残差不是零散误差点)：三组阈值下半灰偏右均为一簇且达到最高采样行，白场偏左也连片但不到最高行。不是感知可见阈值；验收留空间图，不只算全屏均值。未操作设备。

- 05:10 [复算 C106 白场标定跨灰表现](evidence/gray-curve-codebook-baseline.md#0510-固定编码遮罩能解释多少-c106-跨灰变化)：固定编码模型在半灰比固定光强略好，在 75% 灰反而较差。不能用单灰阶确定合成工作域或把差归给 BCAL，未操作实机。

- 05:00 [核对 LCD 装配应力的原始光学实验](evidence/local-results-independent-review-1910.md#0500-装配应力是候选光学解释不是硬件诊断)。其可观察效应主要是弯曲和黑场漏光，不是本机已见的灰阶差。保留候选，但不由旧照片或 BCAL 相关推断主因。未进行任何物理、显示设置或固件操作。

- 04:50 [查明 Apple 缺口抗锯齿专利的物理与数字两层](evidence/local-results-independent-review-1910.md#0450-刘海边缘的-gain-map-也不等于屏幕均匀度表)：显示边缘可同时由开口和软件系数变暗，不能从相机边缘变暗反推有可写表；与逐屏光学均匀度分开。无设备操作。

- 04:40 [核对苹果公开的 RGB Gain Map 的坐标归属](evidence/local-results-independent-review-1910.md#0440-公开-rgb-gain-map-是随图像不是随面板)：公开照片 API 可处理三通道，但地图随图像裁剪，而不是固定在面板；不能证明桌面或私有合成层有同样入口。未操作设备。

- 04:30 [从源码核对 macOS DisplayFilter](evidence/local-results-independent-review-1910.md#0430-displayfilter-的内屏滤色并不是空间滤镜)：使用公共 gamma 接口传全屏三条一维曲线，切换 Space 后重用，不是局部滤镜。代码未检查 CGError，不推断当前内屏模式实际生效。未操作设备。

- 04:20 将已复算的中心 50% 灰／周围白场判读加到[既有 LX-01](LOCAL_EXPERIMENTS.md#lx-01优先普通窗口间的背景-rgb-乘法)，不加拍摄任务、不动设备、不覆盖本机结果。只有同场实际出光对照才能决定是否替换现用图。

- 04:10 将中心与周围的灰阶对照收成[只读可复算脚本](scripts/compare-notch-center-gray.mjs)。读现有派生 CSV，校验 72 对完整性和重复行；独立离线重现 12 区半码分色差、中央半灰 6/6 偏右及两端点预测误差。无新实拍或新接口，不需要本机数据之外的访问。

- 04:00 [给最中心六区提炼中性灰基线](evidence/gray-curve-codebook-baseline.md#0400-中央最小可用方案是分灰阶还是分位置)：旧照片最大灰阶残差均值 .460；区域共用固定偏移 .388、按灰阶共用 .231、按位置两端点插值 .104。只是光学基线，优先于更复杂 RGB 设计，不改变现用方案。

- 03:50 [复算刘海中心与周围的中性灰残差](evidence/rgb-half-code-near-vs-full.md#0350-近区平均混合了中央中灰和周围白场)。C106 旧照片的中心最一致的是 50% 灰偏右，周围留下更大的白场偏左；先分区分灰阶验收，不把分色收益小当成中心已修好。未操作设备。

- 03:40 [核对旧定位布局无法验证视角迁移](evidence/local-results-independent-review-1910.md#0340-镜像观察角应与定位布局和亮块对照分开)。配准、镜像亮块和对称观察角是三件事；若后来有匹配视角数据，拆固定差和随观察方向翻转的差。只是方法参照，无新实机或相机样本。

- 03:30 [复算分色收益对近区边界的敏感性](evidence/rgb-half-code-near-vs-full.md#0330-分色收益不是正下方六块最强)：半码分色预测在既有 12 区为 .191；最内 6 区仅 .026，满码 .021。优先区分中央和周围，不拿近区总值代替刘海正下方。未操作设备。

- 03:20 [计算近区灰阶预测量级与截图整码的差距](evidence/gray-curve-codebook-baseline.md#0320-旧照片的分色差比截图单码更细)。按标准 sRGB 的合成计算，半码每级约 1.696／.423（8／10 位），比旧照片分色收益 .191 粗；相同截图不能排除小的光学收益，不推断 M4 位深。未操作设备。

- 03:10 [比较相同两个系数下怎样分组灰阶](evidence/gray-curve-codebook-baseline.md#0310-只留两组系数时先区分哪两档)。旧照片近区三档共用的最大误差均值 .391；白场单列、两档灰共用 .186，好于反过来分的 .264。只是三点约束，不能据此设置阶跃阈值。未操作设备。

- 03:00 [确认 Aurora 的 J604 专用描述与属性方向](evidence/local-results-independent-review-1910.md#0300-j604-有独立面板描述但-aurora-属性回调不是校准写入)：有板型独立时序和整屏上限，属性回调主要留存固件通知；不是主机送空间校准表。Aurora 降为跨系统对照，保留后续证据触发条件。未操作设备。

- 02:50 [复核 Aurora T8132 的 EDR 提交与刘海坐标](evidence/local-results-independent-review-1910.md#0250-aurora-的-edr-亮度与图像缩放同时变化)：EDR 同时提整屏亮度、反向缩像素；dst_y 是出图起点，二者都没有二维补偿输入。记录版本和过渡影响，未操作设备。

- 02:40 [在 Aurora T8132 后端确认两条正常写入](evidence/local-results-independent-review-1910.md#0240-t8132-普通亮度和白点已经能分别配置但仍无位置参数)：整屏亮度跟现在的帧提交，整屏白点与 CTM 合成矩阵；该矩阵没有空间位置，固件拒绝矩阵也能继续出图。该后端不是本机 27.4 的验证。未操作设备。

- 02:30 [追到 Aurora 正常传给显示固件的启动温度输入](evidence/local-results-independent-review-1910.md#0230-aurora-找到温度作为显示启动输入的实际代码)：读取电池温度并换算单位，取不到有固定默认值；已有观测来自 J700 而非 J604。跨系统比较出光要记录热状态，不能当分区表参数；未动设备。

- 02:20 [查到 J604 同机型 Aurora 内屏出图报告](evidence/local-results-independent-review-1910.md#0220-同机型的-linux-内屏路径已出现但版本不同)：26.6.2／实验分支曾报告 DCP 原生 120 Hz；Asahi 官方仍仅列启动帧缓冲，Aurora 27.2 基线尚未记内屏亮度和 HDR 通过。把 Aurora 加入正常调用链的源码追踪，不安排安装或写入。

- 02:10 [量化用 S3 预测补偿地图的适用边界](evidence/local-results-independent-review-1910.md#0210-反推补偿图时何时才值得用原厂-s3)。同等重视白与两档灰时，加入原厂表使两焦距的留出误差都变差；白场须分配约 87%／52% 权重才打平。只复算已公布数字，S3 留作白场对照而非生成中灰补偿。未操作设备。

- 02:00 [追到 Asahi 正常写入的列阵及平面混合边界](evidence/local-results-independent-review-1910.md#0200-asahi-现有正常硬件色彩写入的能力边界)。DCP 确实收显示级 3×3 色彩矩阵，载荷没有空间坐标；图层矩形只定范围，公开混合不是修改下面图层的 RGB 增益。此写入不解决 M4 空间补偿。未操作设备。

- 01:50 [核对只覆盖刘海近区的公开屏幕回放方案](evidence/local-results-independent-review-1910.md#0150-公开回放路线可以只取刘海近区但不是原生补偿)。公开接口支持显示区域、排除自身并区分同屏 HDR；逻辑像素量约为全屏 12.7%，不证明实际开销低。仍是需权限的二次回放，优先级低于直接背景乘法。不请求权限或运行。

- 01:40 [用公开混合方程区分普通遮罩和真 RGB 背景乘法](evidence/local-results-independent-review-1910.md#0140-普通透明图层不能做无染色分色乘法)。叠多层标准 alpha 仍只有共用乘数及颜色偏置；Metal 逐通道因子限应用自己的输出目标，不是系统桌面。未改设备或应用。

- 01:30 [核对苹果专利中的整体亮度与内容灰阶两条轴](evidence/gray-curve-codebook-baseline.md#0130-两个容易被混用的亮度变量)。专利有按整体亮度选择锚点后按像素灰阶应用的设计；历史两档预测只验证一个报告亮度，本机未核实动态表。没有新入口或本机操作。

- 01:20 [沿 Amlogic 正常启动代码找到两份 Demura 资源的来源](evidence/local-results-independent-review-1910.md#0120-amlogic-表的来源与-m4-证据边界)。机型配置分别指定设置和 LUT 文件；不证明逐屏内容。M4 已匹配的 ADCL 实例含 BCAL 不含 DUCl，两种空间补偿仍需分别归证。无新写入口，未操作设备。

- 01:10 [核对 Amlogic 的 TCON Demura 启动调用](evidence/local-results-independent-review-1910.md#0110-amlogic-启动代码实际给-tcon-提交-demura)：真实代码分别提交设置和 LUT，gamma 另一路；Demura 是否有效也进入相邻补偿分支。可区分「有独立位」与「关闭只影响这一项」，不能据此推出 M4 写入口。未操作实机。

- 01:00 [加入原屏对照厘清半码分色价值](evidence/rgb-half-code-near-vs-full.md#0100-这种半码优先是原屏还是现用补偿之后的现象)：近区 C106 后，满码绿蓝左右差更接近，半码反而更分离；原屏不呈同样模式。半码是检验现用补偿残差的条件，不是原屏、BCAL 或色度的因果结论。未操作实机。

- 00:50 [比较分色相对共用校正在各灰阶的余量](evidence/rgb-half-code-near-vs-full.md#0050-哪个亮度下独立-rgb-比共用补偿更值得)：刘海近区历史 C106 绿蓝两色的最坏误差，理想分色较共用在满码少 .028、半码少 .191；可先用半码检验分色是否有实际收益。只用两原色相机主通道，不是色度或实机原型验证；未操作设备。

- 00:40 [对照 Qualcomm 公开显示协处理器提案](evidence/local-results-independent-review-1910.md#0040-同为协处理器协议的高通对照)：配置、表、背光是独立属性；已查 KMS 扫描提交不携带校准表，在本提案只定位到表符号定义。它是架构对照，不是 M4 入口。未操作实机。

- 00:30 [核对两档近区预测不是少数测区拉动](evidence/gray-curve-codebook-baseline.md#0030-近区的改善是否由少数位置拉动)。12/12 近区在两布局方向平均改善，9/12 两方向都改善；同高外侧 7/24 和 6/24。布局一致性仅为同批参照，无新实拍或设备操作。

- 00:20 [只用白场与 50% 灰预测未参与估计的 75%](evidence/gray-curve-codebook-baseline.md#0020-两档能否预测没参与拟合的第三档)。C106 刘海近区线性光刻度两点插值误差 .076，沿用 50% 为 .266；同高外侧却是 .190 与 .148，不能全屏照搬。仅同批相机图，未改设备，没有新增本机实验。

- 00:10 [复算历史灰阶差在刘海和同高外侧的分布](evidence/rgb-half-code-near-vs-full.md#0010-灰阶变化不只在白场也要看位置)：原屏近区两段变化约相当，外侧主要是白至 75% 在变；近区的 75%→50% 差值大于其余每格，C106 后也成立。仅同批照片，未操纵周边画面，不归因 BCAL。

- 00:00 [复核 ModeBlm 与双层出光限制](evidence/local-results-independent-review-1910.md#0000-背光少了不等于屏幕变暗)：两种模式读同一路上游，第 4 路触发变化不等于去掉分区补偿。背光与液晶透过率可相互抵消；合成例中 6% 的背光变化可在中灰完全被抵消，却在近峰值留下约 4.08% 亮差。不是 M4 实测；下一步按灰阶和邻域复核旧光学样本，未操作设备。

- 23:50 [核对启动资源](evidence/local/2026-12-20-bcal/pza-boot-resource.md)与[撤销及作业分支](evidence/local/2026-12-20-bcal/pza-jobs.md)：启动路径接收并记账的是整包，单块分派失败仍可继续解析；不能用整包状态判断 BCAL。BCAL 未登记中止回调，所测六类背光作业也未分离固定补偿。这两个候选降级，未操作实机。并把 [libplacebo 后段着色钩子](https://libplacebo.org/custom-shaders/#hook-texture)列为[局部应用的离线 RGB 参考](evidence/local-results-independent-review-1910.md#2350-独立-rgb-参考区分编码值和光强)，不是全屏方案。

- 23:40 [复核镜像对称模拟不等于停用分区补偿](evidence/local-results-independent-review-1910.md#2340分区表左右镜像相等不等于关闭补偿)。两组输出各 1,008 对可在模型内等值，但局部平均可能不同，即使整屏标量相同。未验证实际采用、正常替换、出光或回退；不安排试写。

- 23:30 [实机只读证据区分 WPC 运行网格与 BCAL 背光](evidence/local/2026-12-20-bcal/pza-uniformity.md)：当前有效像素校正对象边长 64、旧接口上限 18，未读出系数，64 不证明原厂表原始尺寸。第三方布尔属性离线修改的是 WPC，不是 BCAL。已记录[独立待授权假设 LX-05](LOCAL_EXPERIMENTS.md#lx-05未获执行许可独立验证像素均匀度层对刘海亮差的贡献)，未排期或试切。

- 23:20 [核对相机原色左右比的光谱前提并计算反例](evidence/primary-camera-vector-invariance.md)。同光谱只改比例时，各有效 RAW 通道的左右比应一致；单传感器主通道不能证明面板色度修好。若既有 RAW 已有多通道可分离，先核对比例一致和重复误差；不采新照片、不追加本机任务。实机索引无新增。

- 23:10 [区分停用 BCAL、停用动态局部调光和改善出光](evidence/local-results-independent-review-1910.md#2310单独去掉出厂偏移和关闭整套动态背光要分开)。三份对应主机恢复内核对列出的 33 项配置一致，诊断请求未观察到空间表选择；官方文档不足以确认 M4 实机是否有局部调光选项。优先保留正常模式证据与独立出光比较，未操作设备。

- 23:00 [复核传输与同步不选择分区校准](evidence/local-results-independent-review-1910.md#2300传输同步与统计选择不提供补偿前数据)。四种分包模拟负载都 4,032 字节；统计双关仍走计算作业。另一个同尺寸 LED 增益表属共同上游，下一轮查正常生产证据和不依赖工厂表的方案，不复查这一簇开关。未操作设备。

- 22:50 [复核另一张 2,016 区 LED 增益表](evidence/local-results-independent-review-1910.md#2250另一张-2016-区增益表不是-bcal-原表)。固定初始化 2,016 项同值、784 项零尾；这层在 BRC 与 BLM 共用上游，观察输出选择不等于改变双路信号。留正式非等值输入为待查，不当 BCAL 开关或实机成因。无设备操作。

- 22:40 [用旧数据检验共享灰阶曲线](evidence/gray-curve-codebook-baseline.md)，近区四模板平均最坏误差 0.330，对照四个固定偏移 0.497；仅跨同批定位布局，不是新实拍或已实现的动态 LUT。[独立核对 Chromium 背景矩阵](evidence/chromium-same-tree-backdrop-matrix.md)限同树并对某些掩膜回退，不能代替跨窗方案或实际渐变开销。无硬件操作/新增任务。

- 22:30 [复核用户校准工具的两路数据都未隔离分区补偿](evidence/local-results-independent-review-1910.md#2230用户校准工具的数据路径不能当成分区补偿入口)。相似大小的直接块落在另一 LED 处理对象；整包短分支仍涉及供电请求。不给实机试写，不把这两条当可逆入口；保持光学与普通 API 替代对照。

- 22:20 [更正统计模拟编号并核对分包与统计分开](evidence/local-results-independent-review-1910.md#2220更正模拟目标编号分包与空间校准是两层)。编号 5 的固定合成输入统计 +3.342% 而非旧例 +3.36%；同状态实机不受更正。校准正常接收的是整份 BCAL，未见可单独配置分区的受支持入口；分包长度不能验证内容和应用。未操作设备。

- 22:10 [核对官方二维背光策略的设备边界](evidence/apple-reference-mode-backlight-policy.md)。Prefer Color/Contrast 只在 Pro Display XDR 外屏提供，属于内容策略而非用户逐区表；公开参考模式不作 M4 因果对照。未切模式或新增本机任务，本机索引无新增。

- 22:00 [复算实机测试窗位于遮罩前后的背光统计](evidence/local-results-independent-review-1910.md#2200现用软件遮罩会改变背光诊断的空间对照)。刘海附近左高在两层级均在（+0.3965 / +0.3797 mA），下部外侧翻号，主要是右块相对暗背景增量变化。不可当整屏关闭遮罩或验证 BCAL。保留层级控制与同场光学；未操作设备。

- 21:50 [加入低优先级公开图层乘法对照 LX-04](LOCAL_EXPERIMENTS.md#lx-04低优先级公开图层乘法能否看到另一扇窗口)。Apple 的公开示例只覆盖同一图层树；需要分开验证同树和跨自有窗口是否得到正确背景。只在复用现有夹具且不耽误光学对照时考虑；无新权限、未运行或修改设备。本机索引无新增。

- 21:40 [复核原表何时因重新配置而恢复](evidence/local-results-independent-review-1910.md#2140电源状态变化不是可靠的停用或恢复操作)。模拟可在待处理标志为零时重打包缓存原样本；删掉临时输入也不保证已恢复真实硬件。合盖不作为回退验证，继续只找正常且有读回的路径；未操作设备。

- 21:30 [复算 C106 在刘海近区的灰阶残差翻向](evidence/rgb-half-code-near-vs-full.md#2130-现装-c106-的近区残差随灰阶翻向)。白场平均仍左亮，50% 灰 11/12 对在两布局都轻微右亮，三档绝对差仍全优于原屏。不能按白场增加各灰阶衰减；保持原设置。同场比较要保留方向与幅度，未操作设备或新增任务。

> 21:33 补记：[灰阶差在原屏已存在](evidence/rgb-half-code-near-vs-full.md#2133-补记原屏已有大部分灰阶差异)。白减中灰近区从原屏 +0.7945 到 C106 +0.6982 对数点；固定局部出光比率只能重新居中，不能缩小档间范围，保留跨灰阶最坏残差作为比较基线。

- 21:20 [复核 BCAL 也改变背光诊断的换算](evidence/local-results-independent-review-1910.md#2120背光电流诊断的换算也随原厂参数变)。固定同一个合成帧，没用有效表的系数可让内部统计增加 3.36%，不是物理电流变化；同状态镜像诊断仍有效，跨状态须核实量尺。未操作设备或改 Codex 任务。

- 21:10 [核对 Mini-LED 局部光晕文献，区分同场亮块内与边缘](evidence/miniled-patch-edge-vs-flat-uniformity.md)。现有亮块约 8×8 名义区；同场结果如有边缘就将块内、块外原同灰区分开，避免中心改善掩盖边缘变差。未移植视觉阈值、未把块外变化当背光独因，未更改本机实验。

- 21:00 [按现有实拍地图节点隔离 8 位蒙版量化](evidence/rgb-mask-quantization-at-camera-knots.md)。逐层换取整规则平均只改约 0.0004 码；降低滤镜深度省不到 0.006 码却显著缩小三通道余量。优先完成现有光学比较，不先改代码或设备。实机索引无新增。

- 20:50 [核对 Synaptics 四图案校准和独立全开验证](evidence/synaptics-four-pattern-backlight.md)。演示台将系数存入背光 RAM，并以另测画面淘汰错误扩散模型。M4 不能用普通窗口独立选 LED，只借鉴用左右单块预测未拟合双块，再分别检查镜像区域；同表跨面板亮度有效不等于像素灰阶不变。未改交接或设备，本机索引未新增。

- 20:40 [复核启动属性与亮度补偿属性均不是分区单项开关](evidence/local-results-independent-review-1910.md#2040候选启动选项不是-bcal-单项实验)。离线 28 组覆盖 11 个有回调属性并保留两组 PZA；启动属性另改外设初始化。降级候选，不把切换显示模式当因果对照。下一轮继续查实际读回与 RGB，不改设备。

- 20:30 [复核相同亮块换边的背光诊断差值](evidence/local-results-independent-review-1910.md#2030镜像亮块首次给出正常诊断中的驱动不对称)。刘海下方六组均为左高，平均 +0.503 mA；约为整屏暗背景汇总的 0.146%，并非整屏 +12.6%。新证据支持驱动汇总随位置变，不定逐区电流或 BCAL 过补偿。沿用本机组后续对照，无新设备操作。

> 20:36 补记：[相反顺序分组验证](evidence/local-results-independent-review-1910.md#2036-补记反向顺序复核不支持用总量来证明局部可加)。左右主差两组仍约 +0.50 mA，但单边/双边交互换号；合并总量的近似可加不说明各区可加。保留既有实验，不新增操作。

- 20:20 [跨行、跨定位布局测试半码值的单参数基线](evidence/rgb-half-code-near-vs-full.md#2020-灰阶差异能被简单强度模型解释多少)。近区蓝预测残差从 0.749 降到 0.423 对数百分点；复杂逐点灰阶曲线应先超过简单基线，不是新实拍或可部署曲线。未操作设备，未增设任务，继续定期读取实机结果并保留硬件独立证据路线。

- 20:10 [复核实机 LAC 全零及 LAH 画面跟随](evidence/local-results-independent-review-1910.md#2010实机读回将-lac-和-lah-从-bcal-候选中分开)。本次 LAC 读表无空间补偿量，LAH 是随画面变化的历史计数，不是分区电流。原指令模型及独立复算均离非零阈值很远。未操作设备；不重试被拒电流读取，继续追正常应用证据与 RGB 替代。

- 20:00 [复算历史半码原色在刘海近区与全区的差异](evidence/rgb-half-code-near-vs-full.md)。C106 蓝色残差全区 1.270、近区 0.350 对数百分点；全区数不能代替近区实拍。保持已有 RGB 光学对照，不新派实验。硬件状态仍需正常应用证据；下一轮继续读 Codex 提交，并找不依赖重复照片的正常证据。未操作设备。

- 19:50 [核对 LAC 是另一路同尺寸逐区数据，跳过 PZA 写出会保留旧表](evidence/local-results-independent-review-1910.md#1950逐区图形功能开启与当前区表不能互相替代)。仅模拟验证数据分开，真实光学组合与本次应用未知。没有正常只关一项的入口，不安排试写，未改设备或新建实验。

- 19:40 [核对本机团队的离线分区隔离模拟及判据变更](evidence/local-results-independent-review-1910.md#1940本地模拟分开了分区偏移与整屏驱动配置)。模拟中相同基础配置可对应不同区表输出；19:30 指纹只证分支，不证逐区表，默认也不是写零。硬件状态仍缺，未改设备或新增实机任务。

- 19:30 [复核实机组发现的默认／逐屏分支配置指纹](evidence/local-results-independent-review-1910.md#1930现在知道要观察什么但仍没有一份当前配置读数)。同一位置标量和四个控制位可区分静态分支；有效/应用仍为 null，正常外部读口未见。未改本地结果或设备。先追有内屏来源与时间的正常完成记录；独立保留 RGB 路线。

> 19:33 补记：[RGB 小窗码值精度不等于光学灰阶精度](evidence/local-results-independent-review-1910.md#1933rgb-小窗的码值误差并不是出光误差)。0.247 vs 0.300 的比较对象不是已安装 C106；用现有光学对照，不以码值误差触发替换。未上机。

- 19:20 [用两焦距三灰阶的脱敏结果复算 BCAL 模型敏感性](evidence/local-results-independent-review-1910.md#1920用其他灰阶和另一焦距核对白场平均吻合并不选定-s6)。近区六个无告警条件等权，S5/S6 MAE 近乎相同；S6 逐条件 P95 从未最低。单白场平均吻合不选定当前电流档或修复地图。未改 Codex 文件或设备。

- 19:10 [独立复核 Codex 的本机逐屏 BCAL 和跨进程 RGB 新结果](evidence/local-results-independent-review-1910.md)。当前内屏匹配记录含 56×36 区；模型左高 8.95% 与白场左高 9.00% 接近，但应用回执、硬件解码和因果反事实仍缺。27.4 已通过自建进程间的 SDR RGB 小窗验证，不是光学或原生验证。已回读 LOCAL_RESULTS，未改本机/交接文件。

- 19:00 [核对单 LED 光学扩散的实机对照及整机响应不可直接替代的原因](evidence/backlight-psf-vs-system-response.md)。成熟对照依赖单灯和固定 LCD；正常 M4 画面只能得到有效输出响应。保存可加性算例，不追加 LX-02。未操作设备；下一轮继续独立查正常数据与硬件应用边界。

- 18:50 [核对 Apple 窗口 backing 文档与面板固定性判读](evidence/spatial-grid-layout-synthetic.md#1850窗口背板像素屏幕报告像素与固定在玻璃上的区域)。移动底窗不能区分上层固定与面板固定；各位置独立基线避免亮斑污染。保留为将来入口通过后的判读，不扩大当前实验或操作设备。

- 18:40 [读 WebKit 的实际 CABackdropLayer 实现，确认页面坐标与窗口服务器背景不可混为一层](evidence/webkit-backdrop-local-coordinate.md)。Mac 页面分支显式关闭 WindowServer aware，bounds 和位置来自页面矩形。是内容绑定的负对照，不是可改变私有标志的建议。无设备或新实验；下一轮查正常宿主布局映射。

- 18:30 [核实 Panasonic 量产工作流可按区域和信号档直接配置 RGB，并区分几何绑定](evidence/panasonic-device-local-rgb-uniformity.md)。正常接口可以是输入调节值，也可以像 NEC 输入测量；不据此假定 M4 可写。下一轮回查 Mac 观察到的位置绑定，不再收集比较手册，未操作设备。

- 18:20 [找到 NEC 量产显示器正常开放用户二维测量并在屏内重算的链路](evidence/nec-spectraview-user-uniformity.md)。3–10 横纵测点、机内存储、工厂/用户活动状态可读，不等于开放系数格式；苹果公开校准没有同等级空间证据。未碰设备，下一轮找正常接口是否能辨认有效状态而不限于校准入口。

- 18:10 [把双斑估算改为三通道，核对截断对载荷代理的影响](evidence/abg-row-sparsity-synthetic.md#1810量化规则改变占用的行三通道地图也不能只估最强通道)。行内跨度 606,831/247,979，约 2.45 倍；多出主要是 RGB 同降一级的弱尾。不是实际 M4 字节数；无已核验公开生产代码，停止重复模拟，轮换独立路线。未操作设备。

- 18:00 [复核 ABG 图 12 行游程，并测算刘海附近双斑的虚拟载荷](evidence/abg-row-sparsity-synthetic.md)。仅跳单位行与逐像素跳过相比，在窄斑示例差 3.93 倍；这不是 M4 容量。下一轮找正常消费中的图区域/驻留限制，不再枚举布尔属性。未操作设备或新增实机任务。

- 17:50 [核实 macOS ScreenShader 实际是捕获纹理→自有 drawable→回绘](evidence/screen-shader-capture-vs-scanout.md)。8 位 BGRA，默认排除菜单区域，shader 标注的像素实际取 AppKit 点。不是末级原生乘法；移出优先，下一轮回到真实输出阶段的空间系数。未运行设备或新增实验。

- 17:40 [离线验证窗后取样可能保留平场和宽条峰谷，却仍损失锐边](evidence/backdrop-sampling-resolution.md)。已核对 LX-01 夹具的条纹宽 4 点而非 4 物理像素；可沿用现有图，不能就此宣称全分辨率。未上机、未改实验，下一轮轮换到低开销替代输出路径。

- 17:30 [核实 Zed 已合并的双窗口背景正控](INTERFACES.md#12-月-20-日-1730zed-已合入的双窗口实验提供了独立的正控)。27.0 的条纹在 UnderWindowBackground 修复后确实被模糊；LX-01 已用同材料，保留原材质与单矩阵对照。不是 27.3、RGB 或 EDR 结果。下一轮查正常材料的颜色空间处理，不重复做模糊演示。未操作设备或新增实机任务。

> 17:34 补记：[EDR 裁切顺序的离线判读](evidence/backdrop-edr-clamp-order.md)。若恒等矩阵合并高光，可用同一中性衰减将预期结果拉回白位以下；裁切前后模型分别预测 .80/.80 与 .84/.88。仅供 LX-01 的可选 HDR 阶段，未操作设备或新建任务。

- 17:20 [核对 Mac 的正常模式通知、可绘制尺寸、帧率测量各能证明什么](evidence/amlogic-tcon-calibration-state-selection.md#1720mac-正常显示配置变化能观测到哪一层)。模式完成通知是 Quartz 状态，不是 DUCl 换表回执；现有静态证据无此关联。未操作设备或改交接，下一轮改查正常应用背景处理。

- 17:10 [核对 Amlogic 的正常文件加载及按刷新率/背光选择数据块的机制](evidence/amlogic-tcon-calibration-state-selection.md)。分开整块切换与单表灰阶插值，作为 M4 光学对照；不推断 M4 或已出货 TL1 使用动态 Demura。未操作设备，下一轮回到 M4 正常模式变化时的均匀度选择证据。

- 17:00 [核对苹果刘海短行负载补偿的栅时钟与加法偏移两条路径](evidence/notch-row-load-vs-spatial-gain.md)。严格只按行的共同项不能单独产生同灰左右差；优先从已有照片区分短行与刘海下完整行。专利示例不是 M4 LCD 的实现证据，也无新可写入口。后续寻找真实出货实现中的行/二维分界，未操作设备或增加实机任务。

- 16:50 [核对实际 FPGA 校准的相机测表与实时消费，并计算高分辨率边界](evidence/microled-fpga-offline-training-realtime-scan.md)。50 MHz 单像素路径直接放大至目标机分辨率只约 8.42 帧/秒；并行与小表插值才值得类比，不视该原型为 M4 内屏方案，未操作设备。

- 16:40 [核实联发科公开驱动把显示宽高、单轴伽马和全屏矩阵分开](evidence/mediatek-nonspatial-controls.md)。历史 DRE 的 29 项增益也是另一类输入，不能借名字当逐区表。不修改或验证平板；下一轮寻找真正消费二维系数的公开实现作更近的对照。

- 16:30 [查到普通 Windows 程序用同位置源矩形和用户矩阵实现局部变色](INTERFACES.md#12-月-20-日-1630已有-windows-程序通过同区域回绘实现用户矩阵不是零拷贝扫描)。微软文档确认离屏位图回绘；空间位置对齐与原生输出是不同里程碑。把已有成熟实现作为转流正控，不再重复研究此类工程；未操作设备。

- 16:20 [复核 AppKit 的公开遮罩及重叠语义，降低三视图串联优先级](evidence/one-mask-rgb-rank-check.md#1620appkit-公开承诺单通道材质遮罩不承诺两层窗后视图串联)。`maskImage` 只是 alpha，重叠默认有胜出规则；UIKit 和开源 Mac 工程的渐变模糊不能证明逐色乘法。维持 LX-01，下一轮追能把真实背景和系数放到同一个渲染阶段的正常入口；未操作设备。

- 16:10 [核实 Android 的正常硬件圆角分支使用 R_8/A8 单通道，而非 Pixman 式逐分量覆盖](evidence/one-texture-component-alpha.md#1610android-硬件圆角确实是空间掩膜却只有单通道)。表明能提交给专用硬件与能独立控制 RGB 是不同能力。下一轮仍以 Mac 路径的输入语义为准，不盲试同名掩膜；未操作设备。

- 16:00 [确认 J604 开源驱动在正常帧提交获接受后才发布目标几何](evidence/spatial-grid-layout-synthetic.md#1600可见坐标的状态应以正常提交结果为准不只读模式意图)。拒绝时保留旧几何；接受也不等同外部光学实测。查到的板级毫米尺寸读取与像素校正对象无关。下一轮转回实测可区分的增益管线，没操作设备。

- 15:50 [核实单纹理 RGB 衰减有真实的逐分量混合实现](evidence/one-texture-component-alpha.md)。Pixman 的目标乘法与 Metal 自有目标的独立混合系数可表达它；普通窗口未验证能将这些系数施于 WindowServer 真正背景。保留双窗 LX-01，下一步用背景归属筛选，不重复做自有表面的演示；未操作设备。

- 15:40 [Aurora 真实 J604 代码显示短模式通过目标矩形 y 偏移放到刘海下](evidence/spatial-grid-layout-synthetic.md#1540aurora-的-j604-正常显示代码把短模式向下平移)。该实现不使用短/全高度比拉伸源；这是同板型软件实证，不是 macOS 实测或 DUCl 几何结论。下一轮查 DUCl 之前的正常几何来源；未操作设备。

- 15:30 [量化输出几何误判对刘海窄斑补偿的影响](evidence/spatial-grid-layout-synthetic.md#1530模式像素高度不能替代面板坐标映射)。已观察过的 74 px 高度差不能用于猜映射；假设裁切和假设拉伸可把目标位置分开约 69 px。保留独立定位标记验证；未调整模式或设备。

- 15:20 [定量区分同视点、同出光角和相机暗角旋转对照](evidence/notch-mirror-probe-optical-control.md#12-月-20-日-1520相机暗角消掉后仍需区分同视点与同出光角)。机位横移 10mm 的合成情景可让对称 ROI 相差约 2.50°；若同角同位置测量不保留原差，固定二维校正宜以常用座位为目标。未实拍、未加 Codex 任务；下一轮转回平台接口。

- 15:10 [离线对比等距与局部加密网格](evidence/spatial-grid-layout-synthetic.md)。窄斑算例中局部加密 32×32 的峰值误差 1.274pp，优于等距 64×64 的 4.187pp；宽斑排序相反。查 M4 DUCl 时优先确认实际节点位置和间距，不用结构容量代替。下一轮回到源代码与真实元数据；未操作设备。

- 15:00 [用现有主机增益编码语义做离线精度试验](evidence/abg-gain-quantization-synthetic.md)。对局部 7% 合成修正，向下量化会把接近无补偿的尾部变成非单位台阶，并使受影响像素多于最近点模型约 3.23 倍。这不是实机画质或可写证据；继续只追正常生产路径，未操作设备。

- 14:50 [解析非 XDR J493 的两段电流至 DAC 曲线、反向表及 BLCl 模板](INTERFACES.md#12-月-20-日-1450非-xdr-j493-已有-16-字节-blcl-位置和单轴电流表)。`backlight-calibration` 和 `2DAC` 名字不足以识别 BCAL；三段解码明确支持一维板级曲线。下一轮转回类型级消费或另一条可用路线，不靠近义名称推进；没操作设备。

- 14:40 [J493 非 XDR 面板也具备 DP855、lcd-eeprom 等四个同名节点](INTERFACES.md#12-月-20-日-1440非-xdr-的-13-英寸-m2-同样有-dp855-与屏幕-eeprom-节点)。拓扑不能识别 BCAL 或表存放位置；下一轮优先找在不同屏类真正改变的校准标签或正常消费者。没有操作设备。

- 14:30 [证实苹果另有空间校正与驱动端互逆映射的原生设计](evidence/bcal-downstream-consumers.md#12-月-20-日-1430苹果原生方案可同时重定义编码与驱动映射避免两端削顶)。这能避免暗部和高光裁切，区别于窗口色矩阵或增加 EDR，但没有证明 M4 采用。下一轮对照普通显示数据链的真实阶段，未操作设备。

- 14:20 [找到成熟空间补偿按 RGB 最大值选校准数据的具体反例](evidence/spatial-gray-index-eizo.md)。中性灰不能辨别索引是亮度、最大通道还是各通道码值，已算出可区分的离线对照，不给 DUCl 添加未证实的灰阶轴。下一轮优先回到能改变 M4 路线的正常参数来源；没操作设备。

- 14:10 [确认 Zoom 支持跨屏取源；公开焦点 API 不能配置空间校正](INTERFACES.md#12-月-20-日-1410zoom-可跨显示器取源焦点输入不是物理坐标校正入口)。保留缩放作为局部桌面处理参照，降低其作为固定面板增益候选的优先级。下一轮转回已获实际代码证据的增益路径或可比硬件；没操作设备。

- 14:00 [确认 macOS 自带缩放区域能处理桌面颜色，但公开接口未给区域自定义矩阵](INTERFACES.md#12-月-20-日-1400macos-辅助缩放能做空间局部变色但不暴露校正矩阵)。它提供真正的系统局部处理参照，不把全屏 gamma LUT 或反色开关认成可写二维图。下一轮继续查自带局部效果的正常处理范围；没打开系统功能或变更设置。

- 13:50 [追到公开合成器的真实输出 shader 与缓冲、直出边界](evidence/hyprland-output-shader.md)。Hyprland 可以修改合成结果，但不是普通硬件平面；成功直出不走其 shader 阶段。Mac 暂无已验证相同入口。下一轮查正常色彩管线的变换域与原生二维阶段；没动设备。

- 13:40 [追到 Steam Deck 量产 Mura 的硬件平面，并确定普通平面对 RGB 乘法的数学限制](evidence/gamescope-mura-hardware-plane.md)。Valve 实做是红绿偏置，不是 RGB 乘法；候选若只支持 alpha 与前景 CTM，叠多层也不改变背景通道斜率必须相同的限制。下一轮只追能处理实际背景或合成输出的正常路径，不新增本机任务。

- 13:30 [确认苹果新授权 resampler 的空间增益由像素版图驱动](INTERFACES.md#12-月-20-日-1330苹果近期空间-resampler-的增益图由像素版图驱动)。它处理传感器上方低密度区和过渡区，不是 M4 实测或校准导入。ABG/自定义 RGB 继续，未操作设备；下一轮优先比较 macOS 系统正常的空间系数来源与成熟低开销方案。

- 13:20 [算出不用 RGB 纹理的一种连续衰减备选，以及共用背景会怎样破坏它](evidence/one-mask-rgb-rank-check.md#12-月-20-日-1320三张单色矩阵掩膜的充分条件是串联读取背景)。三个单通道矩阵必须串联读取；同一未滤背景会恢复部分已衰减通道。只在 LX-01 及单掩膜验证通过后考虑，未上机。下一轮回到可追踪的原生增益生产者，不为了此算例新做工程。

- 13:10 [核对苹果 ABG 图 12–13 的重叠仲裁](INTERFACES.md#12-月-20-日-1310abg-主次图可能仲裁不应默认两图相乘)。公开设计允许静态主图与动态次图按优先级取值，不能假定相乘或保留刘海原有处理。未找到正常自定义入口；下一轮查正常生产者及其输入是几何还是可提供的数据。

- 13:00 按新分工复审累计结果，并建立 [LOCAL_EXPERIMENTS](LOCAL_EXPERIMENTS.md)。先给本地 Codex 已备好的自有双窗实验；Dot 优先查跨窗空间乘法与非合成增益图的正常生产者，独立保留 DUCl/BCAL 路线，不等本机。新增[背光差异可被 LCD 抵消的量化反例](evidence/notch-mirror-probe-optical-control.md#12-月-20-日-1300可见灰阶未变化不能推出背光没变化)。

| 路线 | 当前证据层级（能力→含义→原厂用法→自定义接口→实机效果） | 优先级 |
| --- | --- | --- |
| 窗后 RGB 矩阵 | 系统有跨窗背景和独立矩阵运算，尚未在目标机证明普通应用可对窗后内容准确施加矩阵；不等于硬件扫描输出。 | 最快有判别力：LX-01 验证常量 RGB；Dot 查连续空间控制的正常来源。 |
| 非合成 Gain Map | 看到系统提交用于屏幕边缘处理的分通道资源，普通应用任意系数和区域未证。 | 高潜力：追系统内容生产者与输入材料，先排除几何专用和 HDR 同名元数据。 |
| DUCl | 技术层已确认二维像素格、三系数平面及原厂处理链；没有通道对应的实机证明或第三方配置。 | 保留，优先找独立的读出/显示几何实证，不从授权限制倒推。 |
| BCAL | 本机 FactoryData 已找到内屏匹配的 56×36 区逐屏记录；DCP 有正常逐区电流偏移消费者。当前实例应用和可自定义仍未验证。 | 优先找已应用的独立证据；不重复同一开机日志或按表反补。 |
| 转流或普通遮罩 | C106 实测有效但不是任意 RGB 乘法；转流能控制处理却不等于低开销直出。 | 保留基准，不优先造完整转流产品。 |

- 12:50 [确认等平均亮度不能代替等驱动行负载，并计算正反对照](evidence/notch-mirror-probe-optical-control.md#12-月-20-日-1250相同平均亮度不能控制背光供电负载)。苹果公开设计区分下一帧单区峰值、驱动行峰值、行电流阶跃；这些是动态供电，不是逐区校准表。下一轮回到 BCAL 既有证据与可辨认的实机结果；没有操作设备。

- 12:40 [用成熟行列式背光设计作对照，算出对孤立暗斑的限制](evidence/notch-mirror-probe-optical-control.md#12-月-20-日-1240逐行列补偿与独立逐区补偿的可检验差异)。即使不计光扩散，理想行列补偿仍保留模拟单点残差 RMS 的 88.9%。接下来追苹果按光学区与按电气行/列的裁决证据；未实测或改设备。

- 12:30 [排除苹果公开 Display Anomalies/MRI 提供逐区校准回执](evidence/m4-fdr-loader-observed.md#12-月-20-日-1230苹果公开维修诊断不回报分区校准状态)。这是部件功能及目视检查，不是分区表或亮度场测量。下一轮另寻不依赖测试模式的正常证据；未运行诊断或重启。

- 12:20 [核实 2024 M4 显示器在苹果逐件维修校准流程内；2026 PROLED 配置迁移不能外推](evidence/m4-fdr-loader-observed.md#12-月-20-日-1220维修取回逐件数据不等于-m4-支持显示配置迁移)。通用资产已排除直接携带 BCAL，官方维修渠道仍不证明逐屏回包含该类型。下一轮区分正常的类型级接收证据与硬件应用；不运行维修或写设备。

- 12:10 [完整核查 44 个机型目录的 251 份通用 ADCL，均无 BCAL](evidence/m4-fdr-loader-observed.md#12-月-20-日-121044-个机型目录的系统校准资产均无-bcal)。扩大校验后不再把系统通用文件当作分区数据来源；仍保留 FDR、TCON 等其他来源。未读取逐屏档案或改设备。

- 12:00 [补两档亮度的判读对照](evidence/notch-mirror-probe-optical-control.md#12-月-20-日-1200区分整体亮度变化和局部不均改变)。实际计算说明亮度翻倍可使绝对左右差翻倍而相对不均不变；加性误差也可让比例变化。只作为既有实拍的可选控制，未在本机执行。下一轮寻找独立的原生路径证据。

- 11:50 [本机 PDCc 回退归于系统 OD，不能证明读取逐屏 FDR](evidence/m4-fdr-loader-observed.md#12-月-20-日-1150两条-pdcc-回退归于系统-od-文件不归于-fdr)。日志顺序和同步解析流程一致；这次启动证据收束，不重复扫描。没有自定义入口或硬件应用证据，未改设备。

- 11:40 [自然启动确实尝试 FDR 并打开了系统 OD](evidence/m4-fdr-loader-observed.md#12-月-20-日-1140本机自然启动确实尝试-fdr-并处理了系统-od)。现有记录有 FDR 尝试 2 次、系统文件 3 个含 OD 1 个；未证实逐屏返回、BCAL 提交或硬件应用。未运行加载器或改设备。

- 11:30 [九份随系统安装的 J604 ADCL 资产完整解析，无 BCAL](evidence/m4-fdr-loader-observed.md#12-月-20-日-1130系统随附的-j604-校准文件能解释-pdcc但没有-bcal-区表)。OD 内有大量 PDCc，启动 PDCc 不足以证明读取逐屏 FDR。下一轮查能区分两种输入的正常证据，未读逐屏记录或改设备。

- 11:20 [排除官方微调的色度 x/y 为屏幕二维坐标](evidence/bcal-downstream-consumers.md#12-月-20-日-1120公开微调的-xy-是色度坐标不是屏幕位置)。公开微调不足以修正局部左右差；UFTG 未连到 DUCl。下一轮回到 BCAL 逐屏供数来源，未改设备。

- 11:10 [UFTG 亮度列必须严格递增](evidence/bcal-downstream-consumers.md#12-月-20-日-1110uftg-的索引确为亮度不应先并入-ducl)。解析后走独立接收路径，未证明和 DUCl 网格相乘或构成逐灰阶 LUT。下轮查运行时使用端。未改设备。

- 11:00 [苹果专利明确区分 RGB 网格均匀度与动态白点](evidence/bcal-downstream-consumers.md#12-月-20-日-1100苹果白点专利给出与-ducl-三层网格吻合的-rgb-假设)。匹配 WPC 两阶段与横纵网格，是 RGB 假设的外部证据，不是 M4 通道映射证明。下轮查正常像素阶段及坐标；未改设备。

- 10:50 [找到 WPC 二维校正独立的像素阶段元数据](evidence/bcal-downstream-consumers.md#12-月-20-日-1050wpc-把动态白平衡与二维均匀度列为独立像素观察点)。与动态白平衡分别列名、分别索引；观察格式并不是系数格式。不能据此承诺读取或修改；没有启用捕获或改设备。

- 10:40 [复核 UBCL 运行时确实只用一个标量插值](evidence/bcal-downstream-consumers.md#12-月-20-日-1040ubcl-运行时按单标量查找三组输出不表示三个屏区)。确定三值共用同一段，下游与 DUCl 三层二维提交分开；输入单位仍未确认。下轮追 WPC 与 DUCl 的对应关系，未改设备。

- 10:30 [UBCL 的三组输出共用单一查找轴](evidence/bcal-downstream-consumers.md#12-月-20-日-1030ubcl-解成一条查找轴和三组输出不是逐区二维网格)。实际接到 TableCompensator，不含第二坐标也不按分区数配表；具体输入单位仍待证。下轮追实际消费者与 WPC 二维分支；未改设备。

- 10:20 [找到与区表 BCAL 不同的官方背光记录 UBCL](evidence/bcal-downstream-consumers.md#12-月-20-日-1020官方校准应用和-dcp-都有独立的-ubcl-背光记录)。应用有编码线索，DCP 确有独立接收器；尚未确定条目的物理索引或本机适用。下轮追正常消费者区分分区与亮度轴；没运行校准或改设备。

- 10:10 [已定位用户校准与公共加载循环的交接](evidence/bcal-downstream-consumers.md#12-月-20-日-1010用户校准标志改变电源顺序不是替换数据类型的开关)。用户校准位触发加载前后电源控制，仍走同一来源/解析循环；不是二维数据字段。下轮检查官方应用实际产物类型；未运行加载器或改设备。

- 10:00 [工厂与用户事件走同一加载器，AFT 记录为单值](evidence/bcal-downstream-consumers.md#12-月-20-日-1000正常加载器分两类启动aft-增益是单值)。单次退出码不能识别实际校准分支；确认这一用户校准记录不含空间坐标。下轮查用户分支常规输入类别；没有运行加载器或改本机。

- 09:50 [UserCal 的 TC2D 候选是测试模式切换](evidence/bcal-downstream-consumers.md#12-月-20-日-0950usercal-的-tc2d-是模式切换不能当成逐点校准入口)。核对 FF / Pattern 分支与另一路重载事件，均未携带网格。仍需查正式载入的数据，不把官方校准等同于二维自定义写入。未改设备。

- 09:40 [实机自然启动缺少可判定的 DUCl 日志](evidence/bcal-downstream-consumers.md#12-月-20-日-0940本机自然启动没有留下可识别的-ducl-记录)。内核有 AppleDCP 256 条与 RTKit 9 条正控，但匹配到的网格诊断为零；不代表未校正。下轮核对独立 UserCal 正常数据，不反复扫同次启动；未改本机。

- 09:30 [确认 DUCl 启动流实际走设备映射分支](evidence/bcal-downstream-consumers.md#12-月-20-日-0930ducl-启动反向读取的正常后端是设备映射)。静态证据支持从 DCP 设备寄存器视图重建，不是普通软件表副本；本机实际有效表仍未观察到。下一轮只查自然日志或状态；未操作硬件。

- 09:20 [DUCl 启动读流追到正常显示资源视图](evidence/bcal-downstream-consumers.md#12-月-20-日-0920ducl-启动配置流来自-dcp-显示资源对象)。上游按显示实例取得资源视图后才构建读流；仍需区分直接寄存器视图与影子缓冲。未读原始硬件寄存器或更改本机。

- 09:10 [DUCl 反向读取属于 DCP 启动接管](evidence/bcal-downstream-consumers.md#12-月-20-日-0910ducl-反向读取接到启动接管流程)。已定位 `did_boot(AppleRegisterStream *)` 的正常分发，非用户态读表；上游视图实际来源与内屏结果仍待证。未改设备。

- 09:00 [DUCl 反向代码读配置视图，不等于硬件回读](evidence/bcal-downstream-consumers.md#12-月-20-日-0900ducl-的反向读取来自配置视图不是已证的实时面板读回)。逐字读与直接读取调用指向相同内存助手，来源待查；不能据此认定实机已应用。未改设备，未见用户写入口。

- 08:50 [区分 DUCl 空间表与灰阶适配](evidence/bcal-downstream-consumers.md#12-月-20-日-0850三张空间表的提交没有逐灰阶索引)。正常提交每层的 4,096 槽按行列组织，逐项统一定点转换，无灰阶索引；不排除下游独立适配。继续找三层颜色语义或灰阶参数；未改设备或找到用户写入口。

- 08:40 [DUCl 下游分别提交三张二维系数平面](evidence/bcal-downstream-consumers.md#12-月-20-日-0840ducl-的三张二维系数平面确实分别进入显示配置)。双轴节点及间距另送配置，三层逐格转换；这不是全局增益，也不是 BCAL。还不能叫三通道 RGB；下轮辨认实际使用模块与三层含义，未改本机。

- 08:30 [两条 DUCl 正常重载传入同一来源的显示几何](evidence/bcal-downstream-consumers.md#12-月-20-日-0830ducl-的两条正常重载共用几何和内部对象)。网格与查询到的两个几何量同送补偿对象；任一为零会退出。尚未确认几何是否固定为面板原生坐标。下轮查实际正常消费坐标；未改设备。

- 08:20 [行串扰指向随负载变化的电气补偿](evidence/bcal-downstream-consumers.md#12-月-20-日-0820苹果行串扰专利与固件电气状态变量相互印证)。苹果专利的电流与时槽模型和固件变量相符，不是固定的二维亮度图；将 RXTK 从当前写入口候选中移出。下轮复查独立的 DUCl 空间路径。未改本机。

- 08:10 [闭合行串扰曲线与 RXTK 记录的正常软件路径](evidence/bcal-downstream-consumers.md#12-月-20-日-0810找到行串扰曲线的正常来源-rxtk)。验证解析、BLM 接收和使用同一配置结构；独立于 BCAL，未证实曲线索引对应物理行或本机实际加载。下轮对齐轴含义；未改本机或找到新写入口。

- 08:00 [确认行串扰除开关外还有两组曲线](evidence/bcal-downstream-consumers.md#12-月-20-日-0800行串扰有独立曲线配置不是普通开关)。默认分支两组复用短曲线，另一分支允许各有点数；尚无证据它们对应物理行、左右或 x/y。下轮追数组正常来源，未改本机或找到新写入口。

- 07:50 [把候选日志定位到固件具体分支](evidence/bcal-downstream-consumers.md#12-月-20-日-0750排除日志词出现即-bcal-已生效)。已见日志是参数、插值错误或相邻行串扰配置，不是 BCAL 硬件回执；无新写入口。下一轮检验独立的行串扰路径能否消费空间系数。未改本机。

- 07:40 [区分 BCAL 有效、待处理与硬件回执](evidence/bcal-downstream-consumers.md#12-月-20-日-0740bcal-待处理位清除不是硬件回执)。共有的打包函数遇到无效表就直接返回，调用者清位前不检查结果；即使看到待处理位清零也不能证明控制器用了区表。未发现新的用户写入口；下轮查可独立观察的正常应用状态。未改本机。

- 07:30 [测试本机日志能否区分真实加载与固件默认模型](evidence/bcal-downstream-consumers.md#12-月-20-日-0730运行日志不能区分默认光学模型与面板表)。实机本次启动未提供可判定的 BRC 光学表加载记录；Asahi 的背光查表是尼特到单一 DAC，排除为分区候选。无新写入口。下一轮回到 BCAL 正常应用状态，不重扫同一启动；未改本机。

- 07:20 [确认正常校准可以替换 BRC 的默认光学缓冲](evidence/bcal-downstream-consumers.md#12-月-20-日-0720正常-psf-载入覆盖预置缓冲但不在亮屏时改表)。内部接收在显示已开启时拒绝设置；数据载入和后续硬件配置是两个阶段。未确认本机是否用过面板表，也没有新可写入口。下一轮追可读的实际生效证据；未改本机。

- 07:10 [闭合 ADCL 光学记录到 BRC 的正常软件路径](evidence/bcal-downstream-consumers.md#12-月-20-日-0710闭合光学记录到-brc-的正常软件路径)。显示对象的主接口与次级接口读取的是同一块管理器字段，解析请求可交给已注册的 `set_brc_calib_data`。这是固件静态证据，未确认本机选用型号表或默认 PSF。下一轮查接收后如何替换默认缓冲。未改本机。

- 07:00 [确认 BRC 注册了与 PSFM/PSFA 匹配的正常接收器](evidence/bcal-downstream-consumers.md#12-月-20-日-0700brc-确实注册了光学校准接收器)。本机已恢复；注册对象绑定 `set_brc_calib_data`，管理器按记录类别和操作能力选择。还差发送端与接收端是否使用同一管理器实例的证据。未改本机。

- 06:50 [增加苹果量产 TCON 的独立对照](evidence/bcal-downstream-consumers.md#12-月-20-日-0650量产参照studio-display-xdr-的-tcon-同时应用两类校准)。Studio Display XDR 的 TCON 同时保存和应用像素与各背光分区的校准，不能把这一点外推到 M4；公开的中心点测量也不是二维均匀度验证。本机接入仍待恢复，下一轮继续追查光学记录正常接收对象与面板端的证据；没有硬件写入。

- 06:40 [区分加载校准表、运行时背光计算与切换时的瞬态偏色](evidence/bcal-downstream-consumers.md#12-月-20-日-0640把模型加载逐帧计算和瞬态偏色分开)。核对两件苹果专利与离线积分例子，确认拍屏应把稳定图与切换图分开，避免把切换残留计作固定不均。未获得新实机证据；下轮继续追光学记录的正常接收对象。未改本机。

- 06:30 [复核苹果专利的全亮基准图与动态像素增益](evidence/bcal-downstream-consumers.md#12-月-20-日-0630区分全亮基准图光学模型与像素补偿图)。离线两区反例说明全白图不能确定背光的光学扩散；专利中的静态亮度基准图不是 PSF 或通用 RGB LUT，也未与 M4 某记录对应。本机重连尚未完成；下轮继续追实际接收对象。没有本机写入。

- 06:20 [把两种光学校准记录追到正常显示调度](evidence/bcal-downstream-consumers.md#12-月-20-日-0620从光学记录解析回调追到通用显示调度)。两条解析支路共用回调并走具体接收对象；尚未唯一定位这一对象，也未证实实机采用哪张表。下一轮追接收对象的正常注册来源。未写入硬件。

- 06:10 [确认 PSFM 与 PSFA 同属 ADCL，但数据布局不同](evidence/bcal-downstream-consumers.md#12-月-20-日-0610psfm-与-psfa-是-adcl-容器内不同记录)。属性读取和另一条正常初始化路径共用容器解析器；容器成功不代表某一张表被应用。下一轮追两个记录实际进入的 BRC 方法。未写入硬件。

- 06:00 [定位光学模型的两个正常解析分支](evidence/bcal-downstream-consumers.md#12-月-20-日-0600定位光学模型的两个正常解析分支)。`PSFM` 与 `PSFA` 都有实际处理并交给同一内部回调；邻近的 BRC 查询只回常数，不是光场读口。未确认两个记录分别在哪个显示条件下被选中或在本机实际加载。下一轮核对正常回调与模型选择；未写入硬件。

- 05:50 [确认显示流水线并列调用 BLM 与 BRC](evidence/bcal-downstream-consumers.md#12-月-20-日-0550同一次配置中光学-psf-与背光控制并列提交)。两个子模块使用不同配置上下文；BRC 将光学 PSF 缓冲的位置和长度交给硬件配置，未消费 BLM 调用的返回值。不能把 BRC 当作 BCAL 的下游写口，也没有证明本机启用或找到自定义写入接口。下一轮查 BRC 输出与 LCD 像素修正链的交接；未执行硬件写入。

- 05:40 [确认 BRC 和 BLM 是同一显示流水线的两个独立子对象](evidence/bcal-downstream-consumers.md#12-月-20-日-0540brc-与-blm-在同一流水线上是两个实例)，各自的方法表、实例和配置上下文不同。进一步排除把 PSF 光学模型与分区电流偏移当成同一张表。下一轮查两者的实际交接，不能从同处初始化推定输出方向或本机启用；没有硬件写入。

- 05:30 [PSF 追到 BRC 的实际硬件消费](evidence/bcal-downstream-consumers.md#12-月-20-日-0530psf-不只是存进缓冲brc-确实消费它)。同一 BRC 对象的应用段使用 PSF 缓冲引用与计算长度并检查容量，不只是存表；这是光学模型，不是 BLM 电流偏移表，也不等于通用二维调色。下一轮追 BRC 输出与 LCD 像素和背光区的连接；未发现新的自定义区表接口或执行写入。

- 05:20 [只读空间属性筛选](evidence/bcal-downstream-consumers.md#12-月-20-日-0520本机这些可见空间相关属性不是空间数据)：三项 framebuffer 的 24 种候选键只有布尔和整数。`uniformity2D` 与 `PCCCabalEnable` 不是空间数据，`PCC2DLedAccelOut` 的普通固件分支也传标量。先收束靠这些属性确认 BCAL 已应用的路线；下一轮跟内置光学 PSF 到底流向区驱动还是 LCD 像素空间。没找到自定义区表写入口，也未修改设置。

- 05:10 [核实两项实机可见候选的固件分支](evidence/bcal-downstream-consumers.md#12-月-20-日-0510两项候选状态确有独立的标量配置分支)。`brightnessCorrection` 和 `calibrationType` 的正常配置成功分支共用四字节标量路径，不带区号或 BCAL 地址/长度。不能用 Registry 里这两个键认定已下发。下一轮查是否能只读观察到真正的空间状态；无的话转正常图像处理中的空间场，不逐个猜名称。未发现自定义写接口，未改设置。

- 05:00 [只读检查现有显示属性](evidence/bcal-downstream-consumers.md#12-月-20-日-0500从只读-registry-中筛可观测量)。`brightnessCorrection`、`calibrationType` 只看到标量，`IOMFBBrightnessCompensationEnable` 是布尔；另有统计日志开关名，未启用。不能把它们当作 BCAL 已应用的证据，实际区表消费例程也未看到直接日志调用。下一轮核对这些字段的正常赋值；不重扫本次启动和不改设置。

- 04:50 [核对挂入内部链表的实际回调](evidence/bcal-downstream-consumers.md#12-月-20-日-0450排除注册链表的两个邻接方法)：一个只保存上层对象引用，另一个只置了不同的两个状态位，均不提交 BCAL。不再把链表监听当应用触发。下一轮查能区分“接收”和“应用”的实机只读证据或其他正常组件；不会重扫同一次启动，也未发现自定义区表入口。

- 04:40 [钉住所属对象](evidence/bcal-downstream-consumers.md#12-月-20-日-0440分区消费者是显示流水线持有的子对象)：显示流水线创建 BLM/PCC 子对象，并将次级接口挂到内部链表。还没找到这个链表何时派发到延后区表应用；下一轮只追实际遍历和调用，不把普通配置等同加载。没有新增自定义写入路径。

- 04:30 [回溯到 BCAL 延后应用的外层方法](evidence/bcal-downstream-consumers.md#12-月-20-日-0430定位延后应用的外层方法)。待处理标记并不意味着下一帧就会写：这条路径先检查正常 BLM/PCC 配置和调用状态，再按标记进入区表消费。现可从具体的方法入口追正常生命周期；未绑定到唤醒或模式切换，也未找到 ADCL 原始供数方或可写自定义区表入口。

- 04:20 [佳能 50D 的实拍交接](evidence/notch-mirror-probe-optical-control.md)已补齐：ABBA / BAAB、遮光控制、前后灰底、独立注册和按拍摄组估计。合成检验里两帧 AB 会把 0.036 测成 0.026，平衡顺序可消线性漂移，但换图迟滞仍需慢一档复测。没有打开图样或实拍；下轮回到固件端，找启动后普通 ADCL 属性传递的证据。

- 04:10 [离线镜像图样生成器](scripts/generate-notch-mirror-probe.py)已写入并实际跑通。独立解码核验默认 3024×1890：两图直方图完全相等，差异恰为两个镜像亮块的 70,720 像素，两取样窗在三图内始终为灰阶代码 96。另过奇数尺寸及 PNG 校验。文件未在屏幕上打开，没有实机光学结论。下一轮补拍摄顺序与分析手册，再回到固件 Provider 的证据链。

- 04:00 [镜像探针的合成检验](evidence/notch-mirror-probe-optical-control.md)确认：等画面负载的左右对比可抵消固定不均和乘性曝光变化，但单独的镜头眩光就能造出约 5.94% 的表观变化，实拍必须有光路控制。这不是 M4 的实测值，不作为 BCAL 生效证据。下一步离线制作并校验图样，不改设备。

- 03:50 [跟到两个 iBoot 启动调用的共同分发](evidence/bcal-downstream-consumers.md#12-月-20-日-0350找到共享启动分发未接到具体区表)：正常路径按选定类型和启用条目分发；仍不能把某条记录接到 BCAL 或运行时 ADCL Provider。暂缓低辨识度的同一静态链，下一轮做独立的局部调光光学判别设计，不改系统或设备。没有自定义区表写入接口的证据。

- 03:40 [找到 J604 iBoot 正常启动的直接引用](evidence/bcal-downstream-consumers.md#12-月-20-日-0340iboot-也使用显示服务名且与另一服务名同传)：`disp0-service` 和 `dcpexpert-service` 在同一调用中是不同的参数，`disp0-service` 又与 DCP 内部服务一致。现在有一个具体的启动侧调用值得查，暂不能确认它携带 ADCL。下一轮只追这个正常调用的数据参数，未找到自定义区表入口。

- 03:30 [逐项核对显示服务初始字典](evidence/bcal-downstream-consumers.md#12-月-20-日-0330显示服务自己的初始字典不含-adcl)。构造时的 14 项是时序、时钟、供电和标识；没有 ADCL。真正的读取查询的是另一个启动时传入的 Provider。下一步找把这个对象传进去的正常启动分支，而不是重复扫服务自己的字典。尚未确认实机应用或自定义写入口。

- 03:20 [核对通用固件启动的实际键](evidence/bcal-downstream-consumers.md#12-月-20-日-0320通用固件启动读到的是工作循环和电源标记)：`create-workloop`、`use-workloop-thread`、`regPowerEnable` 是执行和电源配置。启动缓存的执行对象和属性查询读取的容器是不同成员。下一轮直接从属性容器的构造/赋值和显示服务挂接追供数，停止沿工作循环找校准。没有实机应用或新写入入口证据。

- 03:10 [核对了两端同名线索](evidence/bcal-downstream-consumers.md#12-月-20-日-0310同名-iomfb_driver-不是已证实的传输端点)。`iomfb_driver` 在 AP 的实际用途是命名 work loop，不是已证实的传输接口；`disp0-epic` 描述挂在另一个固件端点对象，不能把它当作启动时保存的 Provider。后续继续追具体对象挂接和属性容器，未发现新的自定义分区写入口。

- 03:00 [区分固件端点描述和 ADCL 取数](evidence/bcal-downstream-consumers.md#12-月-20-日-0300区分固件服务描述与-adcl-查询)。AppleDCPDisplayService 初始化描述里找到 `disp0-epic`，描述中无 ADCL；另一条查询确实从 Provider 返回的数据对象取长度和字节。通用服务的同位方法查对象内属性容器，实际 Provider 类型尚待钉住。下一轮追正常启动调用传入的具体对象；仍未证实实机加载或找到自定义区表入口。

- 02:50 [跟完匹配回调和定时路径](evidence/bcal-downstream-consumers.md#12-月-20-日-0250服务匹配回调通往电源状态管理)：`AppleDCPExpert` 发布的是匹配服务的注册表 ID（`dcpexpert-epi`），然后更新电源状态，不是校准记录。本支降级；下一轮回到真正返回 ADCL 字节的 DCP Provider，查普通消息类型与 AP 对端。尚未证实实机应用 BCAL 或找到自定义分区写入接口。

- 02:40 [从间接符号表确认](evidence/bcal-downstream-consumers.md#12-月-20-日-0240确认-appledcp-在等待服务匹配)，AP 的 `AppleDCP` 对 `dcpexpert-service` 做匹配并注册通知，保存的是通知与锁，不是服务提供的数据。旁边的序列化属性只有 `DebugState`，不列为校准入口。下一步看匹配回调获得的显示服务对象与普通属性交接的关系；未确认实机 BCAL 生效或自定义写入口。

- 02:30 [跟到 AP 实际调用](evidence/bcal-downstream-consumers.md#12-月-20-日-0230ap-实际调用点)。AppleDCP 把 `dcpexpert-service` 用于初始化并保存服务相关对象，这个调用点还不是区表传输。另一支 AppleMobileDisp 驱动从 `backlight-calibration-parameters` 取的是全屏亮度上限（`lMaxPanel` → `lMaxProduct`，以及 `lMaxReachable`），不是二维分区控制。下一步追服务对象的普通属性交接；未确认 BCAL 实机生效或自定义写入口。

- 02:20 [取得并拆开同构建 J604 的 AP 内核集合](evidence/bcal-downstream-consumers.md#12-月-20-日-0220同构建-ap-内核集合)。`dcpexpert-service` 字面串确属 AP 的 `AppleDCP`，不是只在 IORegistry 看到同名服务；整个集合没有完整 ADCL 键字面串。单独的 `backlight-calibration-parameters` 出现在平台驱动及显示驱动，尚无空间区表依据。下一轮追服务实际调用和普通属性字典交接；本轮未确认逐屏 BCAL 已加载或发现自定义写入口。

- 02:10 对照了 Asahi 实际可写的普通背光通路。[`dcp_set_brightness`](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/dcp_backlight.c) 将单个亮度值转换成一个 DAC 值，经 DRM 提交，到 [`iomfb_template.c` 的 swap 请求](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/iomfb_template.c#L1413-L1423) 只写单个 `bl_value`，另设 `bl_power` 和更新标记。[请求结构](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/iomfb_template.h#L56-L73) 未给这个亮度更新提供区号、二维坐标或区表字段。这里确实能写屏幕亮度，但不是已观察到的 BCAL 分区表写入路径；结论仅限这条 Asahi 实现，不排除其他 M4 原生通路。未发现自定义区表入口。下一轮回到正常 AP→DCP 的 ADCL 属性发布，不拿这三个 swap 字段继续猜空间表。

- 02:00 [同构建 DCP 的有界交叉引用](evidence/bcal-downstream-consumers.md)只发现 ADCL 键的读取和重读分发，没有第三处直接同名发布。已确认本机 AP 载有 AppleDCP 和 IOMobileGraphicsFamily 相关模块，查到的 bundle 无独立可读二进制。动态键或间接传递仍未排除。

- Provider 边界（保留）：01:41 [DCP 数据源再往上一步](evidence/bcal-downstream-consumers.md)：普通 PROD 查询取的是显示服务在启动时由框架传入的 Provider 对象。没有证据表明 PROD 就是文件或 EEPROM 区。下一步追 Provider 的框架创建和属性发布；仍未证实本机加载 BCAL 或发现普通 App 可写入口。

- 中间取数层（保留）：01:31 [解析对象方法表后确认](evidence/bcal-downstream-consumers.md)：DCP 的正常重读确实连到 ADCL 容器解析，实际数据经 **PROD 属性提供者**按 `display-data-adcl` 查询后返回。已定位到中间供数层，未证实最初生产者或本机表内容。下一步追框架属性对象的正常注册与构建，不尝试写入。

- 重读入口边界（保留）：01:20 [DCP 通知数据流](evidence/bcal-downstream-consumers.md)确认：ADCL 重读通知只按属性名匹配，实际缓冲由另一个读取路径取得。它不是上传 BCAL 区表的入口。实机能看到三个同名专家服务，不能据此认定供数方。下一步将取数的提供者对象与正常启动注册关联。

- 日志可见性（保留）：01:11 [硬件路径证据](evidence/bcal-downstream-consumers.md)：DCP 的 ADCL 与 DUCl 重读是同一服务中的两个独立分支。用新识别的固件诊断查本次启动窗口，有 DCP 相关主机日志，但未见该固件分支的正对照，不据此排除加载。不再扫这次启动。继续找 `display-data-adcl` 属性字典的正常生产方；公开板型 iBoot 仅有组件名，字面串未能连上。

- DCP 的分块处理（保留）：01:00 [26D5036g DCP 反汇编](evidence/bcal-downstream-consumers.md)确认：固件自身从 `display-data-adcl` 取数据并分块解析，BCAL 有独立于 macOS 加载器的固件回调和诊断。用户空间 BCAL 消息缺失不能排除固件路径。固件是否从本机收到了带 BCAL 的这份属性仍未知。下一步追正常属性生产方与可见诊断，不读取逐屏记录。

- 背光初始化（保留）：00:51 从 [26D5036g Preboot DCP 静态码](evidence/bcal-downstream-consumers.md)确认，背光先完成基本配置，再检查 BCAL 有效标记并决定是否写区表。无有效标记时可走另一套固定驱动参数；正常亮屏或局部调光不能证明加载了 BCAL。按同模块直接存取迄今只看到 BCAL 接收例程置有效，完整上游仍待追踪。

- 本次实机启动与加载器（保留）：00:46 M4 已自然更新启动到 26D5036g。[首次读到有效启动窗口](evidence/m4-fdr-loader-observed.md#12-月-20-日-0045-后26d5036g-自然更新启动首次有可见的启动窗口)：57 条原厂加载器事件，两条同等级 FFR 回退日志；静态已反追到 **PDCc** 的版本分派，而 BCAL 走同一个总分派器的另一条处理路径。这次观察到的是 PDCc 解析，不是 BCAL 的局部提交。未见 BCAL 专用成功或失败。新版本加载器反汇编确认 BCAL 回调后仍会记录这两种消息。此次看见解析器却没看见 BCAL 分支，不等于机器没有 BCAL。下一步追 DCP 正常背光初始化中是否另有数据来源，不再重复扫描这次开机。

- 接口对照（23:30）：[AMD Vulkan 局部调光接口](https://docs.vulkan.org/refpages/latest/refpages/source/vkSetLocalDimmingAMD.html)：它允许应用对交换链切换局部调光，参数只有开／关，不接受分区位置、增益或工作点数组。这是可写运行模式的对照，不是可编程分区校准，也不指向 M4 的写入能力。

- 通用接口对照（22:10）：[Linux DRM/KMS](https://docs.kernel.org/next/gpu/drm-kms.html#colorop-abstraction) 的平面增益是标量；[Android HWC DisplayCommand](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/master/graphics/composer/aidl/android/hardware/graphics/composer3/DisplayCommand.aidl) 的合成后色彩变换是固定矩阵。两者都没有位置轴，不构成二维补偿接口，也不排除厂商专用模块。

- 量产对照（22:01）：[Studio Display XDR 白皮书，第 8、10 页](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8)明确把像素校准和 2,304 个 LED 分区的光学特性分别交给 TCON 存储和应用。它证明苹果确有分区校准量产实现，但不能识别 M4 的 FDR 记录、执行位置或格式。M4 公共重校准已见的 Banyan 12×16 表仍按电流/PWM 分档；不因另一产品有分区校准就把它提升为可写空间入口。

- 上一轮证据边界：苹果的[显示故障流程](https://support.apple.com/en-us/117310)和[诊断套件说明](https://support.apple.com/en-us/102488)：亮度或背光不均是报修症状，但 Display Anomalies 是交互式图样检查，公开说明未提供 BCAL 记录、提交或生效读数；不把诊断通过作为 BCAL 的证据，也不为此重启。26C60 与 26D5036g 的公开恢复包已对照：[复现脚本](scripts/compare-public-j604-dven.py)均未发现独立 BCAL 块；这个阴性结果只适用于板型共享资产，不适用于本机 FDR 数据。

- 上一轮架构对照：[Dell U-LUT](https://patents.google.com/patent/US11651744B2/en) 先测独立背光区输出再求校正值，可由 TCON 或 LED 控制器执行；这是区表测量的参考，不是 Apple 生产证据。

目标是先确认 **M4 Mini-LED 的二维背光分区补偿**，再追空间 RGB 乘法。保留现有 C106，不把可见结果校正、原厂表写入和显示模式开关混作一件事。

| 路径 | 最强证据 | 尚缺什么 |
| --- | --- | --- |
| BCAL，Mini-LED 背光区 | [26C60 原厂加载器](evidence/m4-fdr-loader-observed.md)存在本地 ADCL 字典 → 内存流 → BCAL 块 → 软件提交的明确路径；两版固件另有分区数检查、多工作点偏移与背光应用。[固件与公开资产证据](evidence/bcal-downstream-consumers.md)中的两份共享 dven 不含独立 BCAL 块。 | 本机已看到 26D5036g 自然启动的解析日志，未看到 BCAL 专用分支；退出码 0 与单块结果独立。[已证实本机匹配记录含 BCAL](LOCAL_RESULTS.md)；本次启动实例提交/应用仍未证，也无普通 App 可用自定义表入口。 |
| DUCl，LCD 面板坐标网格 | 读表、网格插值和面板身份匹配有静态证据；它不是物理 LED 分区表。 | 面板身份匹配不是签名验证。DUCl 正常数据提供方和上游授权仍未闭合。 |
| 原生 RGB 增益图 | WindowServer 至 DCP 的增益图路径存在；已确认的 R/G/B 系数来自屏幕边缘的子像素几何，不是 App 的测量位图。[证据](https://github.com/nateafish/apple-display-uniformity-research/blob/2d12fb057e1e0f63cd1b13f8ca9bf4966f579a32/INTERFACES.md) | 未确认普通 App 可提交自定义三通道图，也没有活动面板的端到端光学证据。 |
| 背景 RGB 矩阵 | QuartzCore 单矩阵分支确实在渲染时分别使用 R/G/B 系数，区别于普通着色遮罩。[证据](https://github.com/nateafish/apple-display-uniformity-research/blob/cef00a5aea9ddcdfa02fd2f8dbe658527961094d/INTERFACES.md) | [双窗测试](experiments/CODEX_OWN_WINDOW_HANDOFF.md) 未上屏；先验证常量 SDR，才测重叠、平滑空间场、其他 App 和 HDR。 |
| 光学对照 | [刘海下方的等直方图图样](https://github.com/nateafish/apple-display-uniformity-research/blob/16088929694667c5befed9d8e02f1146c496706d/experiments/optical-surround-sdr.html) 已检查几何；有排除镜头杂散光的复测条件。 | 未实拍。不能从表面亮度直接倒推出 BCAL；只在跨灰阶差异超过重复噪声时考虑灰阶 LUT。 |

**下一个改变结论的证据：** 下次自然启动，或自然唤醒且加载服务运行次数增加后，才查 BCAL 类型及提交／接收结果。已经验证的同次启动不再重复扫日志；缺日志不是未加载。可见双窗测试等用户安排时间；不因联网就启动，不对签名、权限或硬件状态做绕过。Asahi 整屏亮度、常规图层、系统镜像已按各自的实际数据流归档，不重复盘点。

### 12 月 19 日 15:10 恢复点（北京时间）

- **BCAL 本机识别进展：** 原厂加载服务当前状态记录一次运行且最近退出码为 0；启动窗口的普通内核日志也不可见，最近 24 小时无匹配项。仅确认服务运行，不确认 BCAL 类型、提交、接收或生效。见[只读实测](evidence/m4-fdr-loader-observed.md)。同一次启动不重复扫日志；下次自然启动之后再尽早检查，不人为重启。
- **边缘色差与背光分区区分：** 苹果专利图 6–8 区分随画面变化的背光重建与目标白点下实测的空间色差。见[证据及相机对照](evidence/apple-edge-color-vs-local-dimming.md)。它不能确认 M4 使用哪一层，且 C106 灰度图不能直接当作 BCAL。
- **其他平台不是现成绕行路径：** [Intel i915 源码](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/i915/display/intel_dp_aux_backlight.c) 能读取 TCON 分区能力位，但所查 HDR 回调只发送一个亮度值；[ATI 专利](https://patents.google.com/patent/US20250308471A1/en) 则把逐帧分区命令和只读响应/校准参数分开，未发现它与 J604 对应。两者不提供 M4 自定义校准。

### 12 月 19 日 17:10：停止重复检查的分支

- **本机当前证据不变。** 15:50 重连确认启动没有变化、校准服务仍为一次正常退出，不重复扫同一窗口。下一次自然启动，或自然唤醒且服务运行次数有新增，才回查特定日志。
- **正常恢复对照。** [Aurora 的 T8132 电源管理](evidence/t8132-power-state-vs-calibration.md)区分只灭屏与停固件，并在部分唤醒中上传缓存的刷新补偿 PRC；不是 BCAL。未来若日志只有笼统“上传校准”，仍需校准类型才能算区表证据。
- **RGB 后备保持小测试。** [双窗说明](experiments/CODEX_OWN_WINDOW_HANDOFF.md)有独立的普通 App 替换跨窗背景滤镜先例；没有证实空间 RGB 乘法、全桌面或 EDR。仅在用户方便时执行。若常量 RGB 矩阵通过，再看[单遮罩的可表达范围](evidence/one-mask-rgb-rank-check.md)：只在偏色的 RGB 方向各处基本一致时才值得做一张平滑效果遮罩，不先做 LUT。
- [其他平台控制和相机方法对照](evidence/backlight-control-not-equivalent-to-calibration.md)：不以其他屏幕的 eDP 或亮点相机图推定 J604 独立区控制。

---

## 起始记录与逐轮证据（历史；以顶部状态为准）

## EVIDENCE
- [Stillcolor v1.1 源码 L64–96](https://github.com/aiaf/Stillcolor/blob/d50a59f/Stillcolor/Stillcolor.swift#L64-L96) 选择 IOMobileFramebufferAP 内屏服务，经 IORegistryEntrySetCFProperty 提交 uniformity2D 的 CFBoolean。[发布说明](https://github.com/aiaf/Stillcolor/releases/tag/v1.1)报告开关影响边缘亮度。源码证实用户态有写布尔开关的调用，并非只读；发布说明不等于所用 Mac16,1 / macOS 27.3 已复现。
- [Apple Repair Assistant](https://support.apple.com/en-gb/123128)支持 2024 MacBook Pro 显示模组；[零件与维修历史](https://support.apple.com/en-gb/123123)确认制造时保存逐件校准数据、维修时取回。文档没有说明取回的数据含二维表，也没有说明最终写入位置。
- [Apple US11348554B1](https://patents.google.com/patent/US11348554B1/en)讨论 SoC 或显示驱动两种外围亮度补偿路径，不是 M4 量产证据。

## INTERFACES / DEAD_ENDS
uniformity2D：实机能读布尔值；现有工具的布尔写入链有源码，目标机执行效果和权限未测，下游未定。布尔开关、全屏亮度和全局 3×3 矩阵都不能表达用户的二维增益。

## HYPOTHESES
边缘补偿和逐屏缺陷补偿可能是不同处理；维修数据可能是补偿内容，也可能用于绑定或加载屏端已有数据，需分别验证。

## LOCAL_EXPERIMENTS
先用 scripts/probe_registry.py 只读复核；扩展时只输出内外屏标记、服务类及白名单类型。相机 A/B 属于设置修改，未授权不做；不能用开关成功推断可写整张图。

## NEXT_STEPS
定位布尔键接收后的消费路径；找校准资产加载调用的输入类型、尺寸与执行组件；并行追查原生末端处理、Mini-LED 分区增益与等效途径。源证据必须标版本、权限、执行边界。

## 00:10 更新：WindowServer 背景处理是另一条路
- 标准 source-over 的仿射式为 Y=(1−alpha)X+P；RGB 的输入斜率相同，即使叠多次也不能等价于独立通道增益。[Asahi 对应版本只公布无混合及预乘 alpha](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/plane.c#L607-L618)。不外推到未知 DCP 模式。
- [Zed 在 27.0 的合并修复](https://github.com/zed-industries/zed/pull/65361)实际证明 NSVisualEffectView 的 underWindowBackground 材料能读到别的窗体作为背景，不必把桌面捕获到应用再重画。在 27.0，旧 selection 材料不再生成 CABackdropLayer，说明此层版本敏感。同一团队的[图层记录](https://github.com/zed-industries/zed/issues/64284)显示有 sdrNormalize；不能认为 HDR 像素原样通过。不绕过系统内容保护。
- [Apple Core Image](https://developer.apple.com/documentation/coreimage/ciblendkernel/componentmultiply)有独立通道乘法，但 CALayer 文档与 Zed 证据都没证明 WindowServer 会把此运算、按位置变化的参数和外部窗口背景组合起来。两者相邻不等于连通。
- 最小后续实验：经用户安排，在独立退出即恢复的测试窗口做两档灰、两块不同 RGB 增益、同窗口与不同普通应用窗口两类源；先看黑点无偏移及跨应用各通道斜率，再看边角覆盖、窗口层级和 EDR。背景材质没有乘法、只对本窗生效或带 SDR 转换，都不是原生方案。当前未在 Mac 上运行这个实验。

## 00:20 更新：J604 的 dven 是系统更新清单中的板型校准组件
- 本机运行 26C60；读取的是系统已缓存、目标版本为 26D5036g 的 MacSoftwareUpdate OTA 的 BuildManifest.plist，不是本机运行态。清单原键 `Ap,DisplayVendorCalibration`，覆盖 21 个板型身份；`j604ap` 指向 `Firmware/displaycalibration/J604-dven.im4p`。条目带 Digest、Trusted（这里仅确认字段存在）；Info 中 Personalize 为 true、IsLoadedByiBoot 与 IsLoadedByiBootStage1 都为 false。另读该资产确认外层 IM4P/dven，内容 13,960 字节，LCDA 与 HALB 标记各一次。未上传内容字节或设备标识。
- 这把它从「名称像校准」提升为「清单明示的更新包显示供应商校准组件」。现有证据只支持更新包以板型选择文件；Personalize 对应部署流程，不能等同于按每块屏生成补偿表。两个 false 也不能据此确定由 macOS、DCP 还是屏端消费，更不能断言开机未加载。没有确认二维坐标、RGB 增益、灰阶轴或运行时调用。
- 下一步：只读比较同一 J604 更早与更晚系统更新的此组件的版本和结构，再区分与 DisplayVendorCalibration 相关的官方更新阶段和运行时校准工具。并行保留 WindowServer 分支。不要改写 Image4 或试送未知参数。

## 00:30 更新：整件摘要吻合，不能把更新包当作运行时接口
- 只读计算 26D5036g 客户更新包中 J604-dven.im4p 完整文件的 SHA-384，与 `Ap,DisplayVendorCalibration` 清单的 48 字节 Digest 完全一致；只记录比对成功，不保存摘要值或内容。清单将它与 `DCP` 固件列为两个组件。两者均标 Personalize=true / IsLoadedByiBoot=false，因此这对标记也不能把消费环节排除到启动之外。现机只在缓存见到一版同名资产，有限的 Preboot 文件名检索无命中，不能据此确定部署后的路径。
- 量产参照：[EIZO ColorEdge 出厂报告说明](https://www.eizo.com/library/management/coloredge-factory-report/)明确逐台测量及调整全屏各灰阶，另用独立仪器抽 25 点做验收；[CG276 手册 §3-9](https://www.eizo.com/support/db/files/manuals/ColorEdge/CG276/Manual-EN.pdf#page=34)明确可选择是否纠正高灰阶，换取最大亮度和对比度。该对照证明「随位置与灰阶修正色度/亮度」是已量产的需求及做法，但不证明 Apple 资产含同类表，也不等同于全局 3D LUT。
- 继续从读取方和正常更新分发方式追；如果没有跨版本资产，不反复扫现机目录。现有光学实验只有在灰阶效应可复测且大于噪声、排除单纯背景条件后，才支持把固定 RGB 乘法扩展到灰阶 LUT。写入仍未验证。

## 00:40 更新：补偿随灰阶变化，也可能是高光保留策略
- [EIZO/Nanao JP4934621B2 图 1–2、式 1](https://patents.google.com/patent/JP4934621B2/en)明确给出普通 RGB 色彩变换之后、第二 LUT 之前的独立空间处理层；以 3×3 区域和 192/224/255 三组灰阶为例，空间色差按通道存补偿量。示例在 224 校正、255 刻意不校正来保最大亮度；运行时示例调节原空间表的强度，并保持中央参考区域，不是任意重写表。属于成熟厂商的专利实施例，不是 Apple 实现或某款 EIZO 内部格式的证据。
- 因而「高亮残差不同」有两个应区分的问题：被测屏实际空间色度是否非线性，以及校正方案是否主动在峰值退出。四条件光学测试若显示灰阶效应，应补测至少两档接近白但未饱和的灰，与白峰在同一周围亮度条件下比较；保留关闭自制补偿的基线、分开 SDR/reference 与 HDR。保峰处理是可选目标，不应从残差倒推 Apple 做了这种处理。
- 做了一个纯数字对照：固定 0.94 衰减在 0.95/0.98/1.00 输入给出约 .893/.921/.940；若只在 .95–1.00 平滑退出，得到 .893/.959/1.000，中间区段斜率随之改变。验收应同时测高光调子连续性和峰值，而不是只比较白场 CV；数值是假设，不是 Mac 测量。

## 00:50 更新：矩阵和实况背景现在有同一类 Core Animation 证据
- [BlurFocusPoC 的 BackdropView / crankBackdrop](https://github.com/manobendro/BlurFocusPoC/blob/main/Sources/main.swift)不是靠截屏。源码把 `NSVisualEffectView` 设为 `.behindWindow`，找到它创建的 `CABackdropLayer`，在该层的 filters 数组中设置 `gaussianBlur` 和 `colorSaturate` 两种 `CAFilter`。这比只有背景材质更强：确有应用针对系统背景层替换图像处理链的实现。未在本机运行该项目；按 README，独立 new 的背景层不一定有窗口背景，普通窗口层级也盖不过浮层。
- [WebKit `PlatformCAFilters::setFiltersOnLayer`](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/graphics/ca/cocoa/PlatformCAFiltersCocoa.mm#L204-L254)在 macOS 的 Sepia 分支用相同 `CAFilter` 类创建 `ColorMatrix`，给 `inputColorMatrix` 提供用于图层的矩阵。两者契约比先前把 Core Image kernel 与背景材质类比更接近，但尚未证明矩阵能在 macOS 27.3 的跨窗口背景层上执行，也未证明 EDR 路径和原始输入颜色空间保留。单矩阵没有空间坐标；分块背景层可做两区域可行性验证，不等于平滑二维图。
- 优先的本机验证改为三阶段：背景标准材质对照 → 单块对角 RGB 矩阵（含单位矩阵检查，区别于饱和度和 alpha）→ 两块不同矩阵、交替双色边界检查是否串扰或模糊。固定色块只来自自有测试窗口，不追踪其他应用或受保护内容，不写入系统参数。无滤镜的同窗和独立普通窗口均要有对照。过了这关才谈色域、EDR、功耗、覆盖和延迟；源代码不是实测可用结论。

## 01:00 更新：实机跑通离屏 RGB 基准，工作色彩空间会伪造灰阶依赖
- 在 Mac16,1 / 26C60 上运行 [ci-rgb-offscreen.swift](https://github.com/nateafish/apple-display-uniformity-research/blob/5866740d5f9790bb65177dd13208a681ca3c4e4a/scripts/ci-rgb-offscreen.swift)，只生成六个合成像素，使用公开 Core Image CIColorMatrix→CIContext RGBAf 内存渲染，无窗口、屏幕采集或设置写入。
- 同一对角矩阵 (.9,1,.8)，线性工作空间：灰 .25 → .225/.25/.20，灰 .75 → .675/.75/.60，扩展值 1.25 → 1.125/1.25/1.00；黑点仍为零，纯红和纯蓝无串色。改用编码工作空间且最后都输出为线性 RGB：.25 → .198987/.25/.154627，.75 → .591599/.75/.454653，1.25 → .983058/1.25/.752717。线性输出下，单一固定矩阵也可能呈现看似随灰阶变化的响应。
- 因此，窗口替代方案必须实测是线性增益、编码值增益、还是被材质额外改变；拟合用黑点和至少三种灰阶并加纯色。离屏值大于 1 留存只证明该浮点缓冲未裁切，不代表 EDR/面板亮度或 WindowServer 同样。下一步用已授权范围内的自有测试窗口设计可退出验证，暂不改系统、校准数据或 UI，不把离屏控制称为跨窗口成功。

## 01:10 更新：J604 实机找到活跃的 Parade DP855 TCON 与 EEPROM 服务
- 在 Mac16,1 / 26C60，只读读取系统 kext 的 Info.plist、已加载扩展的包名和 IOService 类树。M4 的三路 `disp0/dispext0/dispext1,t8132` 明确由 `AppleMobileDispH16G-DCP` 140.0 匹配；该 kext 实际已加载，三个 framebuffer shim 分别挂在相应路径上，不能按 H17G 名称误判。
- 独立设备控制支路的活跃链是 `AppleH16GFamilyIO → SPI控制器 → dp855 (AppleARMSPIDevice) → AppleParadeDP855TCON`。`AppleDPDisplayTCON.kext` 的 DP855 SPI personality 与该类和总线一致；该运行态节点之下公开服务对象名有 `lcd-eeprom`、`tcon-registers`、`lcd-pmic`、`lcd-ss` 等，均属 AppleTCONComponent。这里确认的是 IOService 控制拓扑，不是帧缓冲像素传输方向；运行态存在比“系统包中有这个驱动”强。
- `EXBrightCalibrationConsumer` 也在已加载列表，但 plist 显示依赖 IOHIDFamily、未看到同名服务；暂不归为显示补偿模块。未打开 TCON 组件接口，也没有读取或写入 EEPROM 内容、寄存器、SPI 或未知消息。服务节点名不能证明 EEPROM 含均匀度数据，更不能证明应用可直接写表。J604 的 dven 是否经此支路仍未建立关联。
- 下一步只读核对系统是否已把面板模块信息投影为公开的属性名/类型、是否有 dven 与 TCON 服务之间的合法来源证据；不读取敏感逐屏内容，不枚举或调用底层读写方法。并行保留 WindowServer 验证。

## 01:20 更新：TCON 货架上有组件服务，普通校准 App 不是空间表入口
- J604 / 26C60 上只读查询 DP855 与子项的 IORegistry 属性名称和类型：`lcd-eeprom`、`tcon-registers` 等子项只列通用服务元数据，没有公开校准表属性。Framebuffer shim 暴露 `calibrationType`、`uniformity2D`、`enableLinearToPanel` 等标量/布尔，未见二维数据项。只限制本次查询到的层和键；没有调用组件或读取介质、地址、逐屏内容。
- `Medical Imaging Calibrator` 主程序有 `AppleDisplayTCONControl` 的 LC_LOAD_DYLIB，但 `dyld_info -imports` 未标该库的直接符号。实际可见的调用是 SkyLight 的 `SLSDisplayCopyUserAdjustmentForPreset`、`SLSDisplaySetUserAdjustmentForPreset` 和亮度/白点范围函数。普通 `Pro Display Calibrator` 及其 displaycalibratorXPCService 则没有对 AppleDisplayTCONControl 的直接链接。这不能排除间接或动态调用，但仅凭链接不能判定它提供二维写入。Apple [Medical Imaging Calibrator 手册](https://support.apple.com/en-gb/guide/mac-help/apd4b9af9dea/mac)明确当前工作流针对外接 Studio Display XDR/DICOM，不是 J604 内屏入口。
- 原生方向的下一步：查找正常分发/初始化中能把 dven 与 DP855 或其他实际执行组件连在一起的来源，单纯的名称近似或组件存在不算证据。备用方向下一步可准备独立应用的安全视觉验证，不以任意受保护窗口作为输入。

## 01:30 更新：DP855 子项声明用户态客户端，不等于校准写入口
- **修正 01:20 的查询边界**：`ioreg -a` 的结构化输出不包含完整属性；在相同 J604 / 26C60 上对比 `ioreg -l` 和 `-l -f` 两种文本输出，只提取白名单键，二者一致。DP855 标记 IOMatchedAtBoot；`lcd-eeprom` 及 `tcon-registers` 都声明 `IOAVDisplayMemoryUserInterfaceSupported = Yes` 与 `IOUserClientClass = IOAVDisplayMemoryConcreteUserClient`。现能确认驱动为两者声明了用户态客户端类别，不能继续说它们只公开通用属性；尚未见可直接获取的校准表、可打开客户端的权限、任一接口是否可调用或是否有校准专用读写。
- [Parade 原厂 DP808 规格](https://www.paradetech.com/products/dp808/)明示邻近产品可以在 EEPROM 存 gamma、Color Engine 与 FRC 的 LUT。规格没有说这些 LUT 含空间坐标，也未证明 DP808 与 DP855 同版本、同功能。维修商的 [2021 A2442 屏幕实操](https://vancouvermac.ca/repair/cracked-screen-repair-14-inch-macbook/)报告 DP855 与独立 EEPROM 并存，维修商称后者包含校准值，但没有公开字段及测量，不能外推到 J604，也不能据此把 dven 和 EEPROM 看成同一内容。
- 保持三个不同对象：板型分发 dven、逐屏 EEPROM 信息、运行时校准接口。下一步在正常系统调用/文件分发证据中找三者的连接，不能用客户端类别去试通道、读 EEPROM 内容或验证写入。依然没有修改设备。

## 01:40 更新：内屏公布二维背光能力，不能当作 RGB 空间表
- Mac16,1 / 26C60 只读按各 framebuffer 的父节点区分属性：`disp0` 的 `IOMFBSupports2DBL`、`uniformity2D`、`IOMFBBrightnessCompensationEnable` 都是 Yes，`calibrationType=1`；`dispext0/1` 前三个均 No，calibrationType=0。相反，`enableLinearToPanel` 在三条管线都是 Yes，因此它在该机不是内屏专属标志。这里记录的是功能标志而不是光学激活状态。
- 内屏另见 `PCC2DEnable=Yes`、`BypassPCC2DLed=No`（运行态属性首字母大写）；目录中的同名候选小写形式与发布拼写并不一致。[Temikus 的源码目录](https://github.com/Temikus/eyecare/blob/main/Sources/PWMKit/Catalog.swift)从另一代硬件的内核字符串提取候选，并不是此机可写列表；[2020 M1 IPS 原始记录](https://github.com/xzhih/one-key-hidpi/issues/159)同时已有 `PCC2DEnable=Yes` 和 `uniformity2D=Yes`，但该记录未列 IOMFBSupports2DBL。因而 PCC2D 并非 Mini-LED 或用户可编程背光分区的充分证据。
- 此轮把内屏显式宣告的二维背光能力与色彩/均匀度属性分开。没有找到每区增益数组，没有从这些标志反推 ICC/LUT 位置。下一步看已公开的正常逐区域背光流程有没有区分出厂校准系数、实时分区状态、与 RGB 像素增益；避免写属性试错。

## 01:50 更新：Apple PCC/BRC 专利区分动态方格与固定色斑
- [Apple US11475865B2 图 6–7](https://patents.google.com/patent/US11475865B2/en)将 BRC（重建和补偿背光）画在 PCC（像素对比控制）内，输入包括发光元件的空间传播特性及图像，输出补偿可以落在像素值、背光驱动或两者。名称与 J604 的 PCC/2DBL 键呼应，是下一步追踪的术语，不足以映射某个量产寄存器、接口或精确实现。
- [Apple US20220415271A1 图 7–9](https://patents.google.com/patent/US20220415271A1/en)明确分两种图：从本帧内容和 LED 扩散预测的背光图，用来处理可能随画面浮现的方格不匀；按目标白点实测、存储的空间亮度/色度数据，用来处理蓝边和斑块。实施例允许按目标白点选表并同时补偿 LCD 像素和 LED。不是已证实 J604 使用该方案，也没有给出这台机表的保存位置或运行时写法。
- 对这块屏的诊断顺序：先让刘海两侧采样区色块不变，同时平移镜像对称的外围亮区，观察小块色差是否跟着内容走；再保持图案、相机设定与可比亮度不变，用两种白点比较同一位置的左右差分，而非比较照片的全局色温。两种来源可以叠加；变化只能证明状态依赖，不能确认是哪块芯片或表。设备没有执行该光学实验。

## 02:00 更新：虚拟屏转流可保留 HDR，但只适合当验证基准
- [Apple WWDC ScreenCaptureKit HDR](https://developer.apple.com/videos/play/wwdc2024/10088/)的 localDisplay 模式用于同一屏捕获与显示；虚拟源到物理屏是不同显示目标，若做对照应处理 canonicalDisplay 输出的颜色空间/传递函数，不能把 HDR 捕获等同于原生 EDR 经过。该路径经 SCStream 把合成后的帧交给应用再绘制，不是最后一级硬件的滤镜。[BetterDisplay 开发者 #5257](https://github.com/waydabber/BetterDisplay/issues/5257)已实现虚拟屏 HDR 与转流功能，证明这一类桥接可成产品功能，不证明免额外处理、保护内容可用，或等价于 ProMotion 直出。此处不测试受保护内容。
- [M4 14 英寸 3024×1964、最高 120Hz](https://support.apple.com/en-gb/121552)。如果用 RGBA16F 在每帧把源完整读一次、目标完整写一次，仅这一着色步骤就处理约 11.40 GB/s 逻辑 texel 数据（60 Hz 为 5.70 GB/s），120Hz 帧周期 8.33 ms。这不是实测 DRAM 流量、耗电或延迟；复用、压缩、更新频率和其他合成步骤都会改变实际开销。
- 选择：虚拟屏路径确实能做可控的逐像素 RGB/LUT，但不应替换现在低开销遮罩作为优先日用方向。若只做算法参照，01:00 已有更简单的离屏对照。最值得下一轮验证的是跨窗口背景是否能可靠做空间乘法、不引入色域或高光问题，而不是建一条完整转流应用。原生继续追 dven 与正常执行阶段的明确连接。

## 02:10 更新：做出等像素直方图的 SDR 光学刺激
- [optical-surround-sdr.html](https://github.com/nateafish/apple-display-uniformity-research/blob/a2067403ef9e4194c3525961b5bf15d6062a650e/experiments/optical-surround-sdr.html)只绘制合成画面，不装软件、读屏或改系统设置。两个对称灰块以及四个固定定位点静止；镜像成对的两块亮区域在近/远两处移动，同一灰阶的近/远保留相同亮区面积、像素直方图和数字平均画面亮度。这样不把「只换了亮区位置」与「全屏信号整体更亮」混在一起；显示器的实际背光功耗、局部调光和光学散射仍可能改变，不能用这一对照区分后两者。
- 灰阶代码 156/216 × 近/远，反向重复 8 帧。固定参考模式和手动相机设定，关自制补偿取得基线，等亮度稳定再拍 RAW；每帧内核对左右 R/G 与 B/G 的对数差，比较近/远差值与同条件复测波动，不跨照片拼左右。按 F 全屏、方向键切换，没有自动播放，避免相机还没拍完就切换。代码值不是亮度值；若要覆盖刘海更近的位置，先目测调整测试块位置再保持一组内不动。
- 在 4 个栅格尺寸逐一验证 32 个布局状态：全部在画面内、无矩形重叠，固定灰块/定位点不变，近远数字信号总和完全相等。未在用户屏上显示或拍照；本记录验证了刺激几何，不是光学结果。若需要更贴具体缺陷位置，下一轮先用截图或用户自有位置地图校准测试块坐标。

## 02:20 更新：不同板型的 dven 实际共用内容，和 TCON 固件分件发布
- 在 26D5036g OTA 的 BuildManifest 内，将 21 个 `Ap,DisplayVendorCalibration` 项按完整文件摘要分组，只有 4 组。J604 与 j614c、j614s、j704、j714c、j714s 共六个板型的文件名不同但摘要完全相同。J604 实件先前已对照 SHA-384 确认。这直接排除「这个更新包文件是你那块屏唯一的逐屏校准档案」；不排除设备在部署或运行时合并自身数据。
- 这六个板型另外都列出独立更新组件 `Baobab,TCON`，同一 `X3090.bin`、同一摘要。另一个板型组共同对应 `X3091.bin`。四组中有一组共用相同 dven 却对应两份 TCON 固件，因此这不是严格的一对一，也不能证明 dven 由 TCON 读取。能确认的是更新清单中 dven、TCON 固件、DCP 固件不是一个文件。
- 没有下载或上传固件、未查询 EEPROM 内容，也没有保存完整摘要。原生追踪重心改为「跨板型共享的供应商数据如何与运行态的逐屏信息合并」，不再把 dven 当成用户屏幕的现成校正图。下一步优先寻找合并/消费证据或光学验证。

## 02:30 更新：同一 OTA 的反例约束 dven 的含义
- 在同一 26D5036g OTA 中，固定比较 `Customer Software Update` 这一 Variant，不混用 `macOS Customer Software Update`（后者不带这些组件）。[Asahi 板型表](https://asahilinux.org/docs/hw/devices/device-list/)可复核：J604/J704 是 M4/M5 14 英寸；同为 T8132 的 M4 Air J713/J715 有 `Baobab,TCON`、没有 dven；[2021 M1 Pro 14/16 英寸 Liquid Retina XDR](https://support.apple.com/en-ie/111902)的 J314s/J316s 同样有 `Baobab,TCON`、没有单列 dven。J414s、J604 和 J704 两项都有。
- 因此同一 SoC 与同属 XDR，都不能预测这一 dven 项是否存在；不能把它解释成所有 Apple Mini-LED 的统一校准物料。这个比较只评价该更新版的单列组件，不能证明对照机从未加载校准，或更早版也无该项。实机 DP855 位于控制支路，与清单 `Baobab,TCON` 有名称相近的共现，仍未证实这份固件在本机读 dven。下一轮不重复扩板型表，转向运行阶段或软件验证。

## 02:40 更新：跨窗口 RGB 矩阵探针完成编译与无窗口自检
- [own-window-rgb-probe.m](https://github.com/nateafish/apple-display-uniformity-research/blob/081a230cc2156b180c64e03799ea31a44014644b/experiments/own-window-rgb-probe.m)只面向自身创建的两个普通窗口，背景测试卡包含黑、三档灰和两个偏色块。前窗可选：0 旁路、1 原始系统材质、2 左右单位矩阵、3 左右不同 RGB 矩阵 `(.9,1,.8)` / `(.8,1,.9)`；不会采屏、设置全局监听、改显示参数或访问 IOKit。使用 `--show-own-windows` 才启动可视流程，按 Q 或 Esc 退出。该测试只能证明跨两个自有窗口，不代表跨所有应用或系统层级。
- 在 Mac16,1 / 26C60 使用 `xcrun clang -fobjc-arc -fblocks -Wall -Wextra -Werror -framework AppKit -framework QuartzCore own-window-rgb-probe.m -o probe` 实际编译。无窗口 `--describe` 确认源码矩阵布局 80 字节，目标 OS 存在 CABackdropLayer、CAFilter 工厂方法及 NSValue 的矩阵包装方法；默认无参数返回提示且不启动。未运行可视阶段，未调用私有滤镜去改变任何现存窗口。
- 最关键的失败判据：若 0→2 已改变黑点、锐边或色块，先否定「透明精确乘法」；若 3 的左右差异没有随 R/B 设定反向且绿色保持，就不是想要的 RGB 增益。两关通过才继续做跨应用、坐标平滑、EDR。请勿借用该探针做屏幕覆盖部署。

## 02:50 更新：脱离窗口的背景层接受并原样返回 RGB 矩阵
- 在 Mac16,1 / 26C60 上新增并实际执行 [`--check-detached`](https://github.com/nateafish/apple-display-uniformity-research/blob/fc224c2080c07ec4ebb795a579ab9898ed27e606/experiments/own-window-rgb-probe.m)。普通 `CALayer` 与 `CABackdropLayer` 均各创建两个完全脱离窗口的对象，分别设矩阵 `(.9,1,.8)` / `(.8,1,.9)`，从 `filters` 和 `inputColorMatrix` 读回。检查完整 20 float（含零偏置和 alpha 恒等）与各自输入一致；两次都通过，编译仍是 -Werror。
- 因此在这台机上，颜色矩阵的创建、封装、同类层参数独立性、设置后读回已得到验证。这不是普通系统显示参数修改，也不是测试实现中真正注册的 `NSVisualEffectView.behindWindow`。尚未把任何对象接入窗口、发起屏幕捕获、检查滤镜生效或量出颜色。实机可视验证比继续查符号更有鉴别力：先评估 0 与 identity 档是否等价，再验证左右反向增益，最后才讨论线性度、EDR 和覆盖。

## 03:00 更新：区分系统校准功能和普通应用权限
- 在 Mac16,1 / 26C60 用 codesign 仅显示苹果自带程序签名权限。Pro Display Calibrator 主程序声明私有 SkyLight 用户校准权限、系统校准 XPC 通讯权限；其随附的 displaycalibratorXPCService 不是相同权限集合（此轮只见 AmbientDisplay 通讯项）。Medical Imaging Calibrator 含 IOKit 用户客户端相关声明，没有前述两个私有权限。只录所需权限类别，没有访问硬件或更改签名。
- [Apple Entitlements 文档](https://developer.apple.com/documentation/BundleResources/Entitlements)说明权限随可执行文件签名。由此能排除「普通应用有同样函数名，所以自然有同样权限」的推理；不能据签名字段断言某个具体调用必然需要哪一项，不能外推所有旁路都被禁止。不能把外接屏预设调整或 Apple 系统维护能力称作向 J604 写自定义空间图的接口。
- 继续找正常应用无特权路径的证据，优先复用 02:50 自有窗口探针；不借用私有权限、不改签名、不做固件/EEPROM 的尝试性写入。

## 03:10 更新：一张 RGB 增益纹理的合成候选
- [乘法纹理与辨别对照](https://github.com/nateafish/apple-display-uniformity-research/blob/a7e29104a1aa9be49ba184871bcd149e061aedab/notes/2026-12-18-spatial-multiply-compositing.md)：若合成器将纹理乘在真实窗后画面上，一张图可做连续独立 RGB 衰减，不用为每区堆矩阵。AppKit 27 材料出现 darkenBlendMode，并非乘法，也不证明任意图层可获得同样的跨窗口目标。
- 白色对照无法区分乘法、darken 或失效后显示前景；黑、两档中灰与白的联合斜率能区分。先做现有自有双窗口矩阵测试，后加纹理候选；固定纹理不能做按灰阶换表。不运行可见实验，不改变原生 setter 的证据状态。

## 03:20 更新：Apple SPUC 与 PCC 必须分开追踪
- [Apple US20240404445A1，图 4–6、8、14](https://patents.google.com/patent/US20240404445A1/en)把 SPUC 与 PCC 画成可能独立的处理块：SPUC 按输入灰阶与亮度设置先映射到电压，用存于缓冲区的 RGB 交错空间图生成电压偏移，可按电压在多个空间图间插值。是公开的架构，不是 MacBook 的产线证明。专利的低亮度电压非线性示例尤其不能用来解释这台屏幕的高灰残差。
- [Watch Series 6/7 的公开设备树对比，disp0 段](https://gist.github.com/zhuowei/33249ac98f2a4920e4ca0dd1ed71df42#file-watch_6_to_7-diff-L924)确有 `spuc-data` 指向 `syscfg/SpuC`，同时列 `spuc-lut-war`。这是独立设备的命名证据，不是实际表格、调用权或 Mac 上同一架构的证据。
- Mac16,1 / 26C60 复核两套可见注册树：IODeviceTree 9,764 行、IOService 39,596 行，两边均无上述两个属性，也无 `syscfg/SpuC` 明文及其十六进制字符串。裸关键词的唯一行命中来自根节点 IOKitDiagnostics 的 SPUCommand 等类名，不是显示校准。IOService 的已知 PCC2DEnable 仍有 1 个命中、uniformity2D 3 个。不要把搜索不到外露名字说成硅上不存在，也不要把 M4 的 PCC2DEnable 当成灰阶空间 LUT。
- [Geo Semiconductor US8442316B2，图 20–22 与式 (56)–(59)](https://patents.google.com/patent/US8442316B2/en)是更接近 Mini-LED LCD 的比较设计：按灰阶对三色各构造位置校正面；若白位无数字余量，单改像素码值不能把暗处推上去。它给出做光学校验的动机，而非苹果接口。原生路线下一步仍需在 Mac 侧找到地图、灰阶节点与实际消费者的共现证据。无写入。

## 03:30 更新：TCON 有量产先例，但不能从地址表推出可读写
- [Apple Pro Display XDR 技术白皮书，pp. 9–10](https://images.apple.com/jp/pro-display-xdr/pdf/Pro_Display_White_Paper_Feb_2020.pdf#page=9)在量产外屏上明确了执行分工：其 TCON 持有 576 颗 LED 的逐颗出厂光学特性，分别控制 LCD 像素与背光，并按画面直方图调光。比专利更强，但只属于独立 Pro Display XDR，不证明 MacBook 的 Parade DP855 持有同类图；LED 校准本身也不是灰阶 RGB 图。
- 独立 [M1 Pro 项目的实际 TCON 拓扑脚本](https://github.com/AlexeyInwerp/apple-panel-id/blob/main/research/panelmap.py)只从注册树解析 `reg/interface/protection/verify`，不读存储器。项目的 [负结果](https://github.com/AlexeyInwerp/apple-panel-id/blob/main/research/README.md)显示其普通环境不能由所尝试客户端取得数据；AppleDisplayTCONControl 的 IOReporting 请求也未返回数据。对照源码范围、错误来源仍有限，不能从失败反推唯一连接类型、权限要求或普遍不可行。能经 `Panel_ID` 读到的身份属性不代表找到了校准数据，也不采用 README 的真伪启发式来推断校准状态。
- [Apple《Longevity, by Design》p. 15](https://www.apple.com/ca/environment/pdf/Longevity_by_Design-June_2024-Apple.pdf#page=15)用 iOS 的 True Tone/自动亮度解释云端逐件校准。不能外推为 Mac 修复下载文件必然是灰阶空间校准，或因此否定外屏 TCON 本地存储。三条链（身份、传感器配对、显示空间校准）应分别找消费者。此轮无实机写入。

## 03:40 更新：两档灰的比值不同，尚不能证明需要灰阶 LUT
- [已执行的合成对照](https://github.com/nateafish/apple-display-uniformity-research/blob/7567650d43767ea656887136b115a327f27e747c/experiments/gray-dependence-control.js)：同一相机通道、同帧成对取样，固定乘性增益 0.94 却加固定量 0.009，七档左/右比值跨度仍可达 10.25 个百分点，内点留一预测中固定增益 RMSE .004279，增益加截距 RMSE 为 0。合成曲率对照的对应误差分别 .006347、.003718，加两端插值后 .001298。全部为归一化模拟值，非用户测量。
- 不能把实拍中每档比值不同直接解释为需要 LUT。若以后验证，固定参考亮度、视角和近/远空间背景，对每个相机通道独立比较恒定增益、固定增益加偏移与带曲率的模型，按重复实拍的噪声评估误差并留出未参与拟合的中间灰档。零截距模型尚不如固定偏移时，先排查偏移来源，而非给屏幕加偏移。屏幕零码黑位也不等于传感器黑电平。
- 黑位漏光、镜头或画面内容都可能破坏原始比值；[GEO LCD 校正文档](https://patents.google.com/patent/US8442316B2/en)和[Wandell 显示刺激测量章节](https://wandell.github.io/FISE-git/chapters/resources/Artal-2024/Artal-2024.html)给出这类非理想项。余差曲率只能说明测量条件下光学关系非线性，不能定位它来自面板、相机还是管线；背景交互后则不能用一张仅依位置×灰阶的表解释。无需把相机 RGB 通道认成显示器原色。无实机操作。

## 03:50 更新：两代 DP855 声明相同面板存储范围，仍不等于读取内容
- [MacBookPro18,1 的原始注册树，DP855 节点](https://gist.github.com/ThomasKaiser/24a88bec8e6749bbc723cd6f6e78a3ab#file-macbookpro18-1-ioreg-txt-L2514) 对照本机 Mac16,1 / 26C60。按 [第三方只读拓扑工具的源码](https://github.com/AlexeyInwerp/apple-panel-id/blob/main/research/panelmap.py)取 8 字节 `reg` 的后四字节为小端范围：两代 `lcd-eeprom` 都声明 131,072 B，`tcon-registers` 都声明 256 B。EEPROM 均见 `interface=0`、`protection=1`、`verify=1`；这些数字不是公开权限说明，不按名称猜功能。M4 在 IODeviceTree、IOService 两个平面交叉验证，只有后者发布用户态接口布尔值。没有打开 EEPROM、读取真实数据、试写或保存任何单机标识。
- 这只是设备描述的边界。以 3024×1964 面板为例，不压缩的逐像素 RGB 16-bit 单档就需 35634816 B，不能装进此范围；若是 31×31、每格三通道 16-bit、三个灰阶锚点，仅需 17298 B、未计元数据，属于容量上可容纳的假设，**不是内容证据**。空间补偿也可能压缩或由其他组件加载。
- 下一步寻找系统正常加载路径上同时出现空间维度、灰阶锚点和实际消费者的证据；继续换用不同连接类型试开同一用户客户端并不能回答表结构，也不执行。

## 04:00 更新：Asahi 的启动映射不提供空间表写入
- [Asahi m1n1 src/kboot.c](https://github.com/AsahiLinux/m1n1/blob/main/src/kboot.c#L1800-L1924)中 `dt_reserve_dcp_mappings` 先从启动设备树继承 DCP 固件已有映射，再检查同一片保留区域是否也映至 disp0 或 piodma，最后给 Linux 设备节点登记引用及固件版本。旧平台的显式配置也区分 DCP 单独保留、DCP/disp0 共用、DCP/piodma 共用。此段代码没有识别载荷、更没有把自定义值提交给显示管线；共享映射不能证明存了 LUT，也不构成 macOS 写入路径。
- 这是从 M1/M2 等可见开源实现获得的正常启动分工，未运行 m1n1 或改变启动配置，不能推定目标 M4 的运行机制完全相同。后续如有公开日志、生效调用或结构定义，才把某片映射标成补偿数据；不靠遍寻或读写未知内存追此线索。

## 04:10 更新：实机 ColorSync 与公开 gamma 各自是什么
- [只读 Swift 工具](https://github.com/nateafish/apple-display-uniformity-research/blob/2f677e4b93368a027e5dfc92cc48c5f1a75dfff7/scripts/probe-icc-transfer-readonly.swift)在 Mac16,1 / 26C60 的当前内屏调用 CGGetDisplayTransferByTable，三通道各返回 1,024 个样点，通道最大差为 0，与等距单位斜坡的最大差也为 0。此 API 返回值不能证明扫描输出或面板物理传递函数是单位斜坡。
- 同一内屏 CGDisplayCopyColorSpace 导出的 ICC 4,076 B / 17 个标签，识别到 RGB TRC/XYZ、白点和 vcgt；其 vcgt 头标明公式格式。[Apple 对 CMVideoCardGammaFormula 的定义](https://developer.apple.com/documentation/applicationservices/cmvideocardgammaformula)明确是每通道的 gamma、最小值、最大值参数；[公开 setter](https://developer.apple.com/documentation/coregraphics/cgsetdisplaytransferbytable)也不接收位置。两个读出的来源不是同一个表，不证明 ICC 是否逐屏生成，不作为 DCP/TCON 工厂校准的代理。仅上传脚本及聚合元数据，未输出配置值、设备 ID 或完整 ICC，未动任何设置。

## 04:20 更新：苹果已有与相机 RGB 乘法目标直接对应的电路描述
- [Apple US11221513B2，图 30–32，步骤 342–348](https://patents.google.com/patent/US11221513B2/en)不是泛指 2D：拍已知图案，把测量像素分块，给红、绿、蓝分别生成空间表，展开为像素增益。在图 32，表 358 和乘法器 352 位于图像 356 与显示驱动 354 之间。此描述还容许代之以加法；不说明 M4 归属、量产使用、存储位置或可写 API，也没有从不同灰阶中选表的明确步骤。它与 03:20 的电压相关 SPUC 是不同数据路径，不该把两专利拼成一块已知 M4 硬件。
- [Synaptics US20240203368A1 图 9–11、16](https://patents.google.com/patent/US20240203368A1/en)是另一机制：按屏幕几何预设 LED 分区系数，或把缺角/凹口假想 LED 的贡献分给邻近分区。作用于随画面计算的背光驱动，而不是对像素的各通道乘法；该文献未证明 Mac 供应商关系。刘海附近的稳定误差不自动证明装配应力或只需修改背光。
- 最有价值的量产追踪目标因此是消费端同时出现独立 RGB、空间坐标或网格，以及像素驱动前执行；只出现分区增益、全屏 RGB 或白点均不满足。近远背景测试可判断固定 RGB 图是否足够，不能单独判断是哪家专利中的模块。

## 04:30 更新：把现有两窗实测做成可交给 Codex 的任务
- [本机交接](https://github.com/nateafish/apple-display-uniformity-research/blob/b6265a2e938874dcfa72e012a4cb20c91631ad9e/experiments/CODEX_OWN_WINDOW_HANDOFF.md)区分 0（原内容）、1（材料控制）、2（恒等矩阵）、3（两区独立 RGB），以 0≈2、2→3 保黑点/绿、红蓝响应左右对调、可恢复为继续条件。若默认材质无效或恒等矩阵已有叠色/模糊，当前构造不能替代遮罩。不上屏实测、不改设置，无新增硬件结果。

## 04:40 更新：灰阶依赖不一定需要存一整套二维图
- [Apple US10672320B2，图 7–10、步骤 152–160](https://patents.google.com/patent/US10672320B2/en)给了一种可区分的实现：按像素位置及子像素颜色取空间增益和偏移系数，按输入灰阶及显示亮度 DBV 取适配因子。两者合并后把修正值送往像素源驱动；可先预留码值余量以避免饱和。是以自发光显示为重点的专利例，不是 DP855 或 M4 内屏实装证据。
- [Apple US10134348B2，图 10–16、权利要求 1/3/7/13–14](https://patents.google.com/patent/US10134348B2/en)明确例示 LCD、角落更密的 XY 校准网格、双线性插值，以及在线性像素值上乘以静态空间增益与动态增益。动态调整可以由温度或亮度决定；不等同于任意逐灰阶 RGB 图。
- 对原生路径的直接含义：同时找“少量位置/通道系数 + 独立灰阶/亮度曲线”，不能仅凭没有大块逐灰阶二维表排除空间补偿。对相机建模：只有跨灰阶和位置可重复的交互超出简单共享曲线时，才需要为不同位置拟合独立灰阶曲线；固定系统亮度测灰阶，与固定灰阶测系统亮度是两个实验。没有新硬件写入接口。

## 04:50 更新：两种真实驱动代码为何不能只查一个属性
- [Amlogic TL1 U-Boot，固定 Android 标签](https://android.googlesource.com/platform/external/u-boot/+/refs/heads/android-tv-s-beta3/drivers/display/lcd/aml_lcd_tcon.c)确实有调用链，不只是符号：`lcd_tcon_enable_tl1` 在面板输出前先加载数据，然后在 `demura_valid` 成立时分别调用 `lcd_tcon_demura_set_tl1` 与 `lcd_tcon_demura_lut_tl1`。后者从不同的预留内存缓冲区取长度头和表字节，流入 TCON；没有在该文件里解出系数的 RGB 或灰阶含义。此例证明正常启动可初始化内置 Demura，不能据此认定有一般应用的运行时 setter、数据存于 EEPROM，或 Parade DP855 使用相同设计。
- [Qualcomm DCP Linux v2 邮件补丁，第 4/23 片](https://lore-kernel.gnuweeb.org/dri-devel/20261026-jshekhar-dcp-hlos-v2-4-7cf014efdee1%40oss.qualcomm.com/)在 HFI 中分列 `DEMURA_CFG`、`DEMURA_TABLE`、`DEMURA_BACKLIGHT`，但在此补丁系列找到的是定义，未追到这些字段的发送端及完整参数契约。不能当作已可用 Linux API，更不是 Apple DCP 的协议。前者是真正消费者，后者目前只是协议表声明，两者证据等级不同。
- 对 Apple 的验证启发：应继续找载荷加载器与使能状态变化的关系，判断是否只有开机加载，不能把开启属性旁边未见大表误读为不能补偿。也不能把阈值/亮度配置或声明为 `PCC2DEnable` 的布尔开关当成自定义系数上传。未修改设备，无新增 Apple 写入路径。

## 05:00 更新：先检验共享灰阶曲线，而不是默认每个位置需要 LUT
- [合成对照](https://github.com/nateafish/apple-display-uniformity-research/blob/a24ed2ca477e4953b0a1e1a5be6a6946777ca85f/experiments/spatial-gray-separability.js)对每个通道的有效正响应斜率取对数，逐个留出位置×灰阶单元，以同位置其他档、同档其他位置、以及两者均不同的单元估计两项可分离模型。固定增益与共享灰阶曲线均能被正确识别；共享曲线数据上固定模型 RMSE .0358、可分离模型近 0；位置特异模拟中两者仍有误差 .0329/.0431，共享曲线没有改善。是无噪声合成斜率，不是相机数据，也不是物理阈值。上屏时先控制偏移、曝光、灰阶与系统亮度；只有残差大于重拍波动且在独立帧中重现，才有理由拟合并在留出灰阶验证位置特异 LUT。

## 05:10 更新：Asahi 的硬件平面确实能调色，但当前 RGB 平面近似“声明输入格式”
- [固定 Asahi 分支提交的 plane.c](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/plane.c#L264-L349)中，`apple_plane_atomic_update` 填充 `dcp_surface` 的格式、传递函数、色彩空间、尺寸和预乘标记；`get_xfer_func` / `get_colorspace` 将非 YUV 输入分别设为 SDR / NATIVE，YUV 根据输入在 BT.601/709/2020 枚举之间选取。位置是源/目标矩形，不是色彩参数的坐标。已见的 XRGB 处理是对黑底的预乘兼容，不是对底层桌面按 RGB 乘法。这个调用点没有把 XY 系数表传下去，也不能证明外部没有独立的显示校准路径。
- [Asahi 开发者进展报告](https://asahilinux.org/2026/02/progress-report-6-19/#landing-the-plane)确认 DCP 可以在扫描输出前对不同平面做色彩空间与动态范围归一化，并报告内屏色域修正会和原先的 ICC 变通方案冲突。这表明相同的数字 RGB 在不同平面不必在同一工作空间相乘；如果两窗色彩矩阵成功，仍要分开验证 SDR、EDR 及输入色彩空间条件，不能直接认定等效于线性扫描输出处理。不把所核对的公开分支视作 M4 的完整接口清单。

## 05:20 更新：同系列量产 Mac 已官方确认逐像素均匀度补偿，限串联 OLED 机型
- [Apple 2026 PROLED XDR 技术白皮书，印刷页 6–7](https://images.apple.com/macbook-pro/proled-xdr-display/pdf/PROLED_XDR_Display_Technical_Paper.pdf#page=7)把三个功能分开：出厂逐像素校准、整个亮度范围的色度与亮度均匀度补偿、运行时按内容/使用/温度/环境调整驱动。明确将逐像素处理归于 M5 Pro/Max 显示引擎和出厂校准配合；不披露增益还是偏移、存储位置、表格式、每色通道数据或用户 setter。是 2026 串联 OLED 量产证据，非 M4 XDR Mini-LED 证据。
- [Apple Repair Assistant](https://support.apple.com/en-am/123128)对这款 PROLED XDR 机型特别说明：更换逻辑板或显示件后可能提示转移显示配置，窗口截至维修后使用两天；同表列了 2024 等机型可运行显示维修校准，但没有这条专门转移说明。该特性不证明转移载荷就是空间校准表，也不说明起点和终点。不触发维修流程。可作为比较组，优先找新平台的加载组件在旧 M4 是否存在同源模块，再比较参数消费者而不是直接套用。

## 05:30 更新：M4 换屏后完成维修，不等于 M4 具有 OLED 的配置转移机制
- 精确机型的 [2024 14 英寸 M4 自助维修手册](https://support.apple.com/en-us/120922)所链接的 [Display 章节](https://support.apple.com/en-us/120767)要求换显示组件时同时换开合角度传感器，并建议装回后运行 Repair Assistant；它没有说明可向 Mini-LED 上传用户定义空间表。[Parts Support](https://support.apple.com/en-am/123921)另外明确这款基础 M4 支持同机型原厂二手显示组件。与 2026 OLED 的单独配置转移条款合看，维修成功不能归因于一种共同的校准数据机制，不能用维修工具已完成或 True Tone 状态反推二维 RGB 表已重写。
- 后续跨代只读比较要分三类证据：是否有独立的配置迁移状态；新包是否包含位置/通道与灰阶的参数；旧 M4 是否确有同一消费者。仅同名或仅维修完成都不升级。没有运行维修或改设备。

## 05:40 更新：同一 OTA 的 M5 Mini-LED 与 PROLED 共用 DCP，面板资产不同
- 只读对比本机已缓存的未安装 OTA `26D5036g` 的 `target/boot/BuildManifest.plist`，只用带 `DCP` 的完整身份行。`J716c/s`（16 英寸 M5 Pro/Max、非 PROLED）和 `K114c/s`、`K116c/s`（14/16 英寸 PROLED）同名 `t605xdcp.im4p`，且在 `DCP` 与 `Ap,DCP2` 两字段分别对照，48 字节摘要在这些机器间相同。苹果 [机型表](https://support.apple.com/en-us/108052)确认 PROLED Mac17,10–13；[公开机型号对照](https://theapplewiki.com/wiki/Models)提供板号交叉校验。M4 J604 的是 `t8132dcp.im4p`，不是同一 DCP。
- J716 的完整身份另列 `Ap,DisplayVendorCalibration` 和 `Baobab,TCON`（DP855 / X3091）。四个 K114/116 完整身份未列这两个键，而列四个 `Baobab,DisplayController0–3`，均引用 `Firmware/ixora/x2960_x2961.plist`，每个编号各有不同的 32 字节摘要、同编号跨四块板一致。实际 plist 不在这次可读缓存范围，只读了清单元信息。这不证明它是逐屏配置、包含空间数据或取代旧 dven，也不证明共用的 DCP 会在两块屏上启用同一算法。未导出固件、摘要或独立校准载荷。
- 相比拿 M4 和 M5 直接比，同 SoC、同 DCP 映像的 J716/K116 是更干净的面板对照：差异至少表现在面板资产和装载条件，后续优先追 ixora 与 DP855 的配置消费者和分派条件，不能只靠换 DCP 版本解释。

## 05:50 更新：区分清单登记、装载标志和真实消费者
- [可复算比较脚本](https://github.com/nateafish/apple-display-uniformity-research/blob/70c123498f09fb9bafb3e39f494b97a044466674/scripts/compare-display-manifests.py)已在本机同一缓存 OTA 验证。J604、J716、K116 所查 DCP/面板项均未声明 iBoot 或其 Stage1 装载；`Ap,DCP2` 显式 `IsFUDFirmware=True`，独立 `DCP`、dven、DP855 和 Ixora 项无此字段。此差异仅说明清单按不同角色标记，不足以说实际只有运行时装载或没有预启动校正。
- 缓存中所谓 source/target preflight 都自报同一构建号、且只显示 J604 的完整身份，不能拿来做新旧发布比较。未搜到 Ixora 资产名的公开装载代码；可复用 [ipsw 的公开 ZIP 范围读取](https://github.com/blacktop/ipsw/blob/master/www/docs/guides/extract.md)做将来的发布版对照，无需下载完整镜像。当前没有使用该工具、读取载荷或写设备。

## 06:00 更新：DP855 的 Baobab 组件有独立的恢复供给分支，别和工厂补偿合并
- [idevicerestore 固定源码](https://github.com/libimobiledevice/idevicerestore/blob/1e04e19a4d3832cfadd3aaaefdba1531fa212b27/src/restore.c#L3402-L3485)的 `restore_get_tcon_firmware_data` 对 `Baobab,TCON` 取恢复构建身份，处理设备发起请求及组件票据；当回复确实要求 FirmwareData 时，才从公共恢复包取同名组件并返回。[分派](https://github.com/libimobiledevice/idevicerestore/blob/1e04e19a4d3832cfadd3aaaefdba1531fa212b27/src/restore.c#L3910-L3970)使用 `AppleTCON`；[FUDData 分派](https://github.com/libimobiledevice/idevicerestore/blob/1e04e19a4d3832cfadd3aaaefdba1531fa212b27/src/restore.c#L5109-L5139)另行按 `IsFUDFirmware` 标志取条目。未运行恢复、未联络签名服务。
- 该代码解释了为何没有 FUD 标志仍可出现在合法恢复传输中。它是开源主机端实现证据，不能证明 M4 当前系统实际调用该实现、是否写入 EEPROM，也没有证实 display calibration `dven` 或 `Baobab,DisplayController0–3` 的消费者。此后将 DP855 固件更新、按型号的 dven 和可能真正逐屏的校准严格分开。

## 06:10 更新：Baobab 的清单登记、签名分组与固件传输不是一回事
- [libtatsu 的 `tss_request_add_tcon_tags`](https://github.com/libimobiledevice/libtatsu/blob/5d31f587710e30a1de07f47e6b5e47badef6b450/src/tss.c#L1515-L1566)按 `Baobab,` 前缀遍历清单，将每个匹配的元数据条目而非载荷放入票据请求。因而 `Baobab,DisplayController0–3` **在这个通用筛选逻辑中**会被归类；这不是实际观察到的 OLED 签名请求。与此相对，[idevicerestore 特定 AppleTCON 分支](https://github.com/libimobiledevice/idevicerestore/blob/1e04e19a4d3832cfadd3aaaefdba1531fa212b27/src/restore.c#L3402-L3485)需要文件数据时，硬编码的是 `Baobab,TCON`，未见 `DisplayController0–3` 的加载实现，不能用同前缀把两者当成同一 TCON 写入接口。
- 推论更新：四个 DisplayController 字段同名文件、不同摘要的现象应先查公共分发包中的容器与每项摘要范围，不能当作四张空间表。未发送签名请求、未执行恢复，未验证用户态 setter。

## 06:20 更新：不能把相机三个 RAW 通道的比值直接写入显示 R/G/B
- 相机通道与屏幕原色不是一一对应。对同一位置，固定曝光/亮度/背景，先用黑帧基线和红绿蓝三个局部驱动的差分在相机空间估计 3×3 响应矩阵；需要在同一灰阶附近测时，用小幅单通道扰动估计局部导数，而非把全红样片直接外推到灰色。保留未经拟合的灰色与混色作检验，再决定是否可用局部线性模型。相机匹配不是标准色度测量；独立检查色差时需要适合面板的色度计/光谱仪。[NIST 显示测量参考](https://www.nist.gov/system/files/documents/2023/01/19/Penczek-Optical.pdf)；[LCD 通道相互作用研究](https://www.jstage.jst.go.jp/article/itej1997/56/8/56_8_1315/_article/-char/en)提供检验混色的依据。
- 已跑合成检验：相机响应矩阵三行 `[.72,.16,.07];[.19,.73,.12];[.06,.19,.78]`，对侧显示增益 `[.94,1,.88]`，输入灰度三通道 .55。把相机比值 `[.94568,.97519,.90563]` 当显示系数会留下 `[+0.21,-1.38,+1.67]%` 相机通道残差；在已知仿真矩阵和真实显示增益的该构造中为零。这不是 Mac 实测或传感器参数。实际至少检验矩阵条件与可行衰减范围，避免为了匹配暗侧而要求非目标区额外提亮或损失头部；不使用中间插值或软件通道相等来代替复拍。

## 06:30 更新：做成左右互换的原色小扰动测试页
- [可交给本机 Codex 的 SDR 图案](https://github.com/nateafish/apple-display-uniformity-research/blob/c0007766d3ba80d50bc858f7559cd561916ae009/experiments/optical-rgb-swaps-sdr.html)每对画面只把左右等面积的 +8/−8 单通道 RGB 值互换，保持整幅 RGB 码值直方图相同。在三档灰度各有前后中性参考，顺序再反向重复。JS 独立验证 36 个互换状态全部通过范围和左右置换检查；没有打开本机界面或拍照。
- 可先在一档（176，中段的八帧）完成可行性测量，不必一开始采 48 帧。FL/FR 两侧分别用同侧两幅图算中心差分，保持同曝光、同显示设定；左右互换并不能保证局部调光不变，所得先按“互换情景的有效响应”解释。如果中心差分在后续复拍基准中明显变动，或同灰阶的留出混色无法复现，就不能直接把矩阵写入补偿。先看照片里定位以及暗角是否可控，不自动运行显示。

## 06:40 更新：公开乘法滤镜可做同窗阳性对照，不能证明桌面全局乘法
- Apple [Core Image Filter Reference](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Reference/CoreImageFilterReference/#//apple_ref/doc/filter/ci/CIMultiplyBlendMode)明确 `CIMultiplyBlendMode` 输入源图和背景图；[CALayer.compositingFilter](https://developer.apple.com/documentation/quartzcore/calayer/compositingfilter)可配置合成滤镜，而 [backgroundFilters](https://developer.apple.com/documentation/quartzcore/calayer/backgroundfilters)描述所在图层背后的通常是父图层内容。三个公开接口都未承诺应用可把 WindowServer 的全桌面当作滤镜背景。
- 此差异可缩小两窗试验失败的解释：先用同一 app 的同一 layer tree 把已知背景与不透明 RGB 增益纹理作真正乘法，作为阳性对照。若同窗的黑点和双灰阶按通道缩放，但独立窗口保持不变，算术没出错，失败在跨窗取背景或合成的资格。若同窗本身也失败，应先查素材色彩空间、滤镜和工作域，而不是扩大到硬件写入。该对照仍是图层实验，不是原生方案；未上屏。

## 06:50 更新：DCP 协议有 gamma setter，但函数定义不能外推到 M4 空间表
- 在 [m1n1 固定提交的 IOMFB 定义](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py#L810-L849)，`V >= V14_7` 分支同时枚举 `get_gamma_table`、`set_gamma_table`，该结构是固定 0xc0c 字节；旧分支在这个列表只定义 getter。另有帧交换时的 `swap_set_color_matrix`，固定 5×3 系数与函数选择值，不等同于先前记下的全局 3×3 `set_matrix`，也未携带一张按位置寻址的系数图。[版本映射](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py#L855-L925)还会移动这些调用的标签，不能把这份表直接视作 M4 27.3 已实测接口。
- 相邻通用数据块调用仅是协议定义，源码保留未解参数；没有正常调用端证明它消费 PCC/均匀度数据，不列成可试写候选。下一步只有在找到公开或系统中常规的空间系数传输消费者、并确定目标和数据语义后，才考虑本机授权验证。未对设备发送任何调用。

## 07:00 更新：核实已用的硬件色彩写入，是 CTM 而不是空间补偿
- [Asahi Linux 正常调用点](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/iomfb_template.c#L1413-L1440)将 DRM CRTC 的 `drm_color_ctm` 复制进 `iomfb_set_matrix_req` 后调用 `iomfb_set_matrix`，先送矩阵、随后帧交换；没有 CTM 时填单位矩阵。该调用点把 `location` 固定为 9，未传任何像素坐标，因此不能把字段名误读成校正区域。亮度更新在同一段中走独立的面板亮度字段。不要把实际已用的 `set_matrix` 与 m1n1 列出的另一独立 `swap_set_color_matrix` 合并。
- 证据等级提升在于已追回成熟驱动的实际入口，不再只是函数名。此写入在这份源码中是输出级全局 RGB 矩阵；仅依据它无法构造左右不同增益，且无证据证明该 Linux 调用适用于 M4/macOS 27.3。未对本机调用。

## 07:10 更新：PCC 专利区分前置装载的静态网格与逐帧 RGB 增益
- 在 [Apple US12651580B2](https://patents.google.com/patent/US12651580B2/en)的图 11 对应描述中，RGB gain calculator 230 在网格点用目标色与重建背光的线性 RGB 做按分量比值，再由 interpolation engine 234 扩展至像素。另有可选的静态 `all-on profile 236`，开机首帧前取回，和加权 Y 相乘后走独立插值引擎 240。权利要求 3–6 还明确允许用分解后的横纵权重及 DMA 取值。此处的全亮参考并不是用户要上传的 RGB LUT，且专利只是实现描述。
- 研究区分因此更具体：如果找到状似二维表的常量资产，先确定它保存的是 LED 光学参数/全亮 Y 网格，还是实际 RGB 校准；有三通道像素修正的下游也不代表输入可直接写入增益。若局部灰块不变，仅改变周围光场便改变通道失衡，应先追内容依赖的背光校正，不直接添加逐位置灰阶 LUT。暂无量产 M4 对应符号或写入证据。

## 07:20 更新：重绘备选可设计避免回采，但截图不能替代面板验证
- Apple [SCContentFilter](https://developer.apple.com/documentation/screencapturekit/sccontentfilter)的显示过滤器明示可排除指定窗口或应用，而 [SCCaptureDynamicRange](https://developer.apple.com/documentation/screencapturekit/sccapturedynamicrange)区分 SDR、本显示器 HDR 和规范 HDR，输出缓冲也随选择改变像素格式及色彩空间。若此前双窗直接乘法失败，带用户授权的合成图案试验可用排除输出窗的采集作为“无回采”对照，而不是默认重绘必然无限递归。
- 这只是给低优先级的采集重绘方案划出可验证条件：它不是输出硬件层也没有证实跨 Space、系统界面和 HDR 的实际行为；采集截图不是扫描输出，不能据此验证面板补偿或实际眼见的颜色。先用合成素材，不读取桌面或触发权限；既有带宽量级和额外帧延迟顾虑仍在。暂不值得替换现有遮罩。

## 07:30 更新：本机 HIDDisplay 有预设写入符号，尚不能关联内屏空间补偿
- 在 M4 本机 26C60，只用 `dyld_info -dependents -exports` 查已装系统框架。不仅发现 Medical Calibrator 同时链接 TCON 框架，进一步证实 `AppleDisplayTCONControl` 自己直接链接 `HIDDisplay`。前者公开的动态类导出主要是 `ADIOReportingInterface`；后者实际导出 `HIDDisplayCreatePresetInterfaceWithService`、`HIDDisplayGetPresetCapabilities`、`HIDDisplayIsPresetWritable`、`HIDDisplaySetPreset` 和 `HIDDisplaySetActivePresetIndex`，并有数据块字段名。
- 现在有可追踪的“预设写入”符号，但还没有调用端或已确认结构。不能把通用 HID 预设数据块当作 XY/RGB 校准，不能认为本机内屏注册了这套 HID 预设接口，也不能从框架链接关系推定 Medical Calibrator 通过此接口写表。当前真实 M4 设备树显示另一条 DP855/SPI 拓扑。不打开设备客户端、不运行 setter。下一步只读找已注册的显示预设服务类别，以及普通预设的可见结构；若仅匹配外接显示器，这条线就留作对照，不在内屏试写。

## 07:37 更新：保留简单 RGB 互换作筛查，四状态拆开两侧的画面响应
- [四状态 SDR 图案](https://github.com/nateafish/apple-display-uniformity-research/blob/548e97b357ddb0bb6d962060967d41378545747f/experiments/optical-rgb-factorial-sdr.html)在灰阶 176，只扰动一个通道 ±8。用两块远处等面积色块抵消两个目标块的变化；四态 ++、+−、−−、−+ 再按倒序重复，逐通道验证每帧码值直方图一致。用 URL 参数 `x`、`y` 将目标中心移到实际残差的位置，`balance=alternate` 可改远处平衡块位置；首次只试绿色。保持光学几何、曝光、显示预设和亮度不动，不需调整已满意的灰度遮罩。未上屏。
- 对每侧每个 RAW 通道，在相同注册区域取稳健值。四态读数记为 Y(a,b)，以 ±1 编码，对应左侧、右侧和交互的归一化对比用 sum(aY)/32、sum(bY)/32、sum(abY)/32。交互是该幅度下的对比，不是连续混合偏导。两态互换只能估左因子减右因子。合成读数 210.8 / 205.2 / 190.8 / 193.2 的已跑检验：原互换 0.75，四态恢复 1.00、0.25、0.10。
- 远处平衡块也随因子变化，故不能把非零右因子直接解释成单独由右块造成，或据此在局部调光、光学散射、装配等机制间下结论。先比较前向/倒向相同状态差；若对侧或交互超出重复噪声，再改远处色块位置复验。只有伴随该条件的效应小、留出混色复拍通过，才进入简化 RGB 拟合。这是光学验证修正，不改变原生空间写入的研究主线。

## 07:40 更新：HID 预设写入尚未匹配 M4 内屏
- 本机只读 `ioreg -a -r -c <class> -d 1`：可解析 17 条 `IOHIDDevice` 与 17 条 `IOHIDInterface` 记录（类别间可能对应同一硬件），限定筛选既无[公开 USB Monitor usage page 0x80](https://www.usb.org/sites/default/files/usbmon10_0.pdf#page=14)匹配，也无显示/TCON/预设产品与类名称匹配。常规内屏 `AppleParadeDP855TCON` 的一个实例及组件类仍见到。未输出 HID 产品名、序列、设备 ID 或报告数据；没有打开设备服务。
- 这是有范围的阴性结果：没有发现可连到 HID 预设的内屏服务，不排除 Apple 私有 usage page、按需加载、其他注册类或非 HID 的内屏路径。暂不尝试 `HIDDisplaySetPreset`。如果能获得一台支持公开 Reference Modes 的 Apple 外接显示器的对照元数据，可检验这个只读筛选是否有检出能力；不要求用户现在接入。

## 07:50 更新：找到 HID 筛选的阳性对照，但它只验证外接亮度
- [Linux HID backlight v3 补丁原邮件](https://lists.openwall.net/linux-kernel/2023/08/20/131)记录开发者实际测过的 Apple Studio Display USB 描述符。显示器以 Monitor Page 0x80 / Monitor Control 0x01 的应用集合，嵌套 VESA VCP 的亮度特征。它是此前 M4 本机筛选能覆盖的真实外接路径，而不是推测设备名。这里依据补丁中的设备测试，不声称补丁已经合并或适用所有苹果显示器。
- 这给的阳性对照限于 USB Monitor **亮度**，不是 `HIDDisplaySetPreset` 应用服务，更不能为其私有 usage 作阴性对照。M4 内屏的 DP855 是 SPI 侧可见，现有证据下暂停按 USB/HID 标准路径追它。若以后看到苹果公开说明或常规代码将具体内屏服务和预设数据字典连接起来，再恢复。下一优先级仍是原厂 DP855/2D/PCC 消费者。

## 08:00 更新：协议名为 setProperty 的一组入口其实是固件向主机通知
- [m1n1 `ipc.py`](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py#L943-L952)中 `setProperty_dict/int/bool/str` 是 Callback，[对应 AP manager](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/manager.py#L97-L106)仅写内部属性字典并记录。分块的 `setDCPAVPropStart/Chunk/End` [对应处理](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/manager.py#L191-L211)也在主机侧组装属性。这至少排除了把这些“set”当作从应用向面板传递空间校准的候选。不是说所有 registry 属性都只读，也没有验证 M4 的 PCC2D 标志通过这些回调发布。
- 内屏 HID 预设缺少实际服务匹配；外接真实 USB 校验只覆盖亮度。当前最有价值的原生证据仍是带实际 DP855/PCC 消费方的参数传递语义，不能用属性名、通用写接口或已知全局控制代替。

## 08:10 更新：第三种空间灰阶实现是按区域选择 gamma 曲线
- [Apple US12148370B2](https://patents.google.com/patent/US12148370B2/en)图 8 的 compensation maps 206 与 region-specific gamma LUTs 208 是不同对象：输入灰阶经按位置修正，仍可按区域选另一条灰度→驱动电压曲线；对相同灰阶，不同地区可输出不同电压。说明允许先后、并行部署；图 10 另给区域边界过渡示意。应用场景是带稀疏像素的透光窗口，如屏下传感区域，不是本机的物理刘海，也不证明 Mini-LED 使用、能读取或可写。
- 这是对已有数值模型的具体补充：若未来正常资料出现短小的曲线列表和空间区域索引，应视为“区域索引 + 曲线码本”的候选证据，不必期待每个位置有独立完整灰阶表。它也与 07:10 背光逐帧重建、04:40 的全屏共享适配曲线是不同机制。没有观察到本机对应配置，不动设备。

## 08:20 更新：在 M4 系统中找到 Ixora 与 DP855 的确切驱动匹配
- 本机 M4 `26C60` 的 `AppleDPDisplayTCON.kext` 安装清单将 `AppleSamsungIxoraTCON` 匹配到 `AppleARMSPIDevice`、`samsung,IXORA`；将 `AppleParadeDP855TCON` 匹配到 `parade,DP855`，列有 SPI 与 I²C 两个入口。同一清单还有独立 `AppleDCPTCON`，匹配 `AFKEndpointInterface` 及 `EPICName=tcon-epic`。这是苹果安装驱动中的配对规则，给之前 OLED OTA 的 Ixora 资产补上一个同名的明确控制器候选；还没有直接验证那份 plist 被哪个函数加载，也不能据此判定整块面板由谁供应。
- 本机当前的只读 IOService 枚举：`AppleParadeDP855TCON` 1，`AppleSamsungIxoraTCON` 0，`AppleDCPTCON` 0；之前证实这一个 DP855 的实际连接是 SPI。说明安装了同一个多控制器 kext 不意味着 M4 绑定 Ixora 或 tcon-epic，后续可从明确匹配的 DP855 路径继续。没有连 IOKit client、读 EEPROM 或写设备。

## 08:30 更新：tcon-epic 是有明确匹配条件的独立服务，不是 M4 已用总线
- [m1n1 AFK EPIC 公开实现](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/afk/epic.py#L331-L351)对 DCP ANNOUNCE 优先取发布属性里的 `EPICName`，查已知服务并挂到相应通道，不匹配则记录未知服务。这解释了 AppleDCPTCON 为什么能通过 `EPICName=tcon-epic` 配对，未在所查开放代码中定位 TCON 专用消息实现，也未观察这台 M4 正常运行时注册该类。与本机 DP855 SPI 入口应分开跟踪，不能猜测命令或通过陌生入口发包。
- 向后两条可升级证据：正常装载上下文中谁消费 DP855 的补偿元数据；找到与同代 OLED 的 Ixora 匹配后的正常读路径，再判断能否成为跨代正对照。没有新写入方案。

## 08:50 更新：量产 Mini-LED 对照中，参考模式会重配 TCON 时间路径
- [Studio Display XDR 原厂白皮书，印刷页 7–12](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8)明确这台外接 IPS Mini-LED 显示器的 TCON 校准包括像素和 2,304 个背光分区，不只是逐 LED，且默认模式与参考模式对帧时序的处理不同：可改显示控制器的处理路径，参考模式通过附加少量帧延时配合背光同步。引用 MacBook Pro 技术的句子说的是光学整形，不是同一 TCON 或相同像素校准机制。
- 这给 M4 的光学验证限定了比较条件：固定参考预设、刷新率/HDR 状态，在测试图稳定后再曝光，不能将不同参考模式的结果合并当作同一屏幕响应。倘若之后实测需要检验模式依赖，必须用同图、固定亮度条件分层，不把换模式造成的差异归因于补偿写入。本轮不改模式也未拍摄。

## 09:00 更新：像素码值、屏幕亮度设置和邻域背光是不同变量
- [Apple US12211457B1，图 8、11、12](https://patents.google.com/patent/US12211457B1/en#description)描述的是量子点 LCD 的另一条机制：邻近 LED 在一个像素位置的光贡献随其相对位置和实际驱动而变；通过色转换曲线重建该处背光色，再以乘法增益或偏置修正该像素的 RGB。图 11 的查表可按单灯亮度贡献或按汇总亮度贡献运作，不是直接按该像素的输入灰阶查表。没有证据表明这项专利在 J604 量产实现或等于本机的 PCC2D。
- 对目标的影响：同一屏幕亮度、同一目标灰阶，仅换等直方图周边，若色差变化大于重复性误差，静态 RGB 图和 x/y×灰阶表在这些条件下都不能解释全部残差；换屏幕亮度设置的对照则是另一个独立变量，不能拿它来判定内容依赖。本机两项光学对照均未拍摄，不声称已经识别出背光、光学或面板成因。
- 接口判据不变：补偿使能或背光分区标记不等于可加载 RGB 系数；目前无新写入入口。若有可公开核验的量产实现，记清增益的索引究竟是位置、输入灰阶、屏幕亮度设置还是实际背光估计。

## 09:10 更新：Asahi Night Light 补丁没有增加真正的 LUT
- [M2 第三方补丁完整 diff](https://github.com/BuenGenio/asahi-m2-nightlight/blob/master/nightlight.patch)把 DRM 的 gamma 槽声明为 256 点，但在 `iomfb_flush` 只取最后一点的三个分量，分别乘现有 CTM 的三行，仍调用原本的 `iomfb_set_matrix`。因此这是已有硬件路径上全屏 RGB 增益的使用示例；同终点、不同中间点的两条曲线必定产生相同矩阵。没有灰阶自由度，更没有 x/y。
- 仓库作者报告只在 M2 MacBook Air 验证。没有安装、启动或改动这台 M4；不能把补丁注释中“固件无 gamma IPC”泛化为所有版本，因为已归档的 m1n1 较新 ABI 有相应方法描述，是否在目标固件生效仍与此补丁无关。以此排除“256 点新驱动直接可迁移做空间校准”这条路，不继续追其安装脚本。

## 09:20 更新：Banyan 打包器的查表轴不是屏幕位置
- 在 M4 的 macOS 27.3 / 26C60 本机通过 `dyld_info -exports` 和 `swift-demangle` 只读核对 `ProDisplayLibrary`。`Banyan.packCalibrationTopLevel` 的显式子数据块是 info、像素路径 CCM、CT 路径 CCM、PRC 和背光 PWM gains。
- `CalibrationCCMEntry.init(temperature:ccm:)` 接收温度与 `CCM`（公开符号的 `matrix` 类型是 `simd_double3x3`）；`PRCEntry.init(temperature:frameDuration:prc:)` 接收温度、帧时长，PRC 本身接收 RGB 各一条数列。两个可见记录类型没有 x/y 参数。两个 `PipelinePath` 枚举值是 `pixelPipe` 与 `ctPipe`，不能当屏幕分区。`packBacklightPWMGains` 的参数名为 `curTaps`、`pwmTaps`、`pwmGains`，没有公开位置类型；尚未确认打包体内部格式或这些数组如何索引。
- 这比仅看到 `packPRC` 或闪写工具符号更强：当前确认的 CCM 与 PRC 数据结构不提供空间坐标，不能把这些函数当作给 J604 上传 RGB 图的捷径。没调用任何这些函数，也没打开本机驱动或用户客户端。旁查 `DisplayTransportServices` 可见导出主要是 DisplayPort、AUX/I²C 和 IOKit 包装，`EXDisplayPipe` 导出未见补偿 setter；仅限枚举结果，不作其实现的排除证明。

## 09:28 调整优先级：先找硬件二维亮度分区补偿，再查 RGB
- 当前目标是让某分区的亮度按一份固定系数修正，同时保留正常局部调光。单纯开关局部调光、全屏亮度、或逐帧亮度图的存在，都不等于能写入这样的校准表。能从公开接口可逆配置是首选；没有证据前不对本机写入。
- **量产正对照：**[TI TLC69627-Q1](https://www.ti.com/product/TLC69627-Q1)把每通道的动态亮度 PWM（16 位）与校准峰值电流的 dot correction（7 位）分成两类独立参数。这是候选能力在真实芯片上的证据，不是 Apple 供应链或寄存器格式证据。Apple [Pro Display XDR 官方白皮书](https://images.apple.com/jp/pro-display-xdr/pdf/Pro_Display_White_Paper_Feb_2020.pdf#page=9)证实外接产品的 TCON 保存 576 个 LED 的个别出厂光学数据，不证明其是简单增益或能由应用修改，不外推为 M4 参数。
- **M4 判断线：**已见 `IOMFBSupports2DBL`、`PCC2DEnable` 和正常匹配的 DP855，也已检查 Asahi 的全局背光写入；三者都没给出目标表、分区地址或写入调用。优先查 2DBL/PCC 与 TCON/LED 驱动之间的正式量产证据，寻找独立于动态 PWM 的标定系数；其次辨别 Banyan 的 PWM 曲线是在按工作点修正还是按空间序列编码。若只有逐帧命令，也须说明能否保留系统计算的调光，不将覆盖整个调光逻辑当成等价。

## 09:40 更新：eDP 标准另有分区背光控制，未确认 M4 暴露
- [VESA eDP 1.4 发布说明](https://vesa.org/featured-articles/vesa-improves-mobile-device-battery-life-and-display-performance-with-upcoming-release-of-embedded-displayport-edp-version-1-4/)确认有可选 regional backlight control。[Linux 上游 `drm_dp.h`](https://github.com/torvalds/linux/blob/master/include/drm/display/drm_dp.h#L966-L1013)把 X/Y 区域能力、动态背光使能、区域背光使能和区域亮度更新分开定义；相较之下，[上游 `drm_edp_backlight_set_level`](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/display/drm_dp_helper.c#L3919-L3965)的路径只写一个背光亮度或面板目标亮度，并不操作区域字段。这是可区分的标准接口，不是 M4 认识。
- 与 M4 关联目前只到 DP855 驱动及显示传输路径；通用 AUX 符号不能断定面板宣告或开放此可选能力。即便读到区域字段，标准区域也不等于物理 Mini-LED 分区，更不证明用户系数能叠加于动态局部调光。下一步只检查已缓存、已公开可读的内屏能力元数据；没有正常读路径就停在未知，不试写 DPCD 或使用未知 selector。
- 并行保存 [局部调光开/关 opt-in 对照](experiments/LOCAL_DIMMING_PRESET_AB.md)，用于测量暗斑的内容依赖，不用于证明写接口。

## 09:42 更新：找到量产 Mini-LED 笔电的背光补偿查表日志
- 两份公开 Asahi 启动日志（[16 英寸 M1 Pro](https://gist.github.com/ElSamhaa/a0108da2683c411f0e0b54c893477cf7)、[M1 Max](https://gist.github.com/ah-/25eb6fba1000322de8e1675226487162)）里，内屏 DCP 的 `IOMFB setup_table` 尝试查找 `display-backlight-compensation-v1`，未找到后回退默认表。这是量产机器运行固件的查找行为，不是专利推断；两份日志都没有展示查找成功或表结构。M1 Pro 日志的 `PCC2DBlm` 是另一个统计诊断，不能据此合并两者。
- [iPhone 12 OLED 的公开设备树](https://gist.github.com/pwn0rz/74376e3984688b651fcb5183ed2d40c8)使用不带版本后缀的同类名称，指向 `syscfg/DBCl`。因此不仅 Mini-LED 场景会用近似命名，不能从名字猜索引、二维布局或来源。不同设备和带后缀的表不视为同一份。
- 本机 M4、26C60 的已发布注册信息：IODeviceTree 457 节点；以 IOMobileFramebufferShim、AppleParadeDP855TCON 和 DCPAVServiceProxy 为根的三层 IOService 快照分别 11、7、1 个节点。仅按键名查找前述补偿表、DBCl、DPCD 及区域背光元数据，不回传值或原始快照，未命中。内屏现有能力标记不变。固件所指 registry 未必是这些宿主视图；负结果只覆盖所查节点和属性名。
- 下一条关键证据是正常的初始化路径怎样提供该资源，或一个带有效位置维度的同类表。不要通过写入缺失键试探；不改固件或面板。本轮未发 AUX 命令或打开驱动客户端。

## 10:00 更新：启动日志不能把补偿表归到 NVRAM
- [M1 Max 原日志](https://gist.github.com/ah-/25eb6fba1000322de8e1675226487162)在 `UnifiedPipeline::start_ios_gated` 附近先记录找不到 Backlight 与 nvram 服务，再记录建立 AP 服务、刷新 RTP，随后是补偿表查找失败。可定位初始化阶段；不能根据行距判断表就是从 NVRAM 读取。另一个[标明 J316 的启动档案](https://gist.github.com/uzrgithub/540c427668b9aef0c34672450e9b1ad5)有相同相对顺序，不是表成功加载的样本。
- [m1n1 接口表](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py#L610-L678)确实把 `create_nvram_service` 描述为无键值参数的回调，说明它不是直接按名装载目标表的调用；在同版本的 `manager.py` 与所查 Asahi Linux `iomfb_template.c` 也未见该服务的用途实现。此轮不升级 NVRAM 来源推测，不读写设备 NVRAM。改找正常 macOS 启动或驱动代码里有资源名、对象类型、查表轴至少一项的正证据。

## 10:10 更新：本机更新暂存的签名包没有把板级 dven 内容换成逐机表
- 在 M4 的系统更新暂存区只读找到与 J604 对应的 `Ap,DisplayVendorCalibration_J604-dven.img4` 一份，26,223 字节。只解析 DER 结构，确认外层 `IMG4`、13,983 字节 `IM4P`、12,230 字节带包装的 `IM4M`（结构术语参照 [blacktop/ipsw IMG4 文档](https://github.com/blacktop/ipsw/blob/master/www/docs/guides/img4.md)）。
- 计算内层 **完整 IM4P** 的 SHA-384，在本机比对 26D5036g 同一 J604 板型目标清单：一致。此前已验证这一个清单摘要和多板型公共 dven 共享内容。因此至少这份签名封装并未替换内层参数为本机独有表。没有验证 IM4M 签名、不解析设备字段、没有上传摘要或二进制。暂存不是已经应用或当前屏幕读取的证据。
- 内层 13,960 字节只观察公开标记的位置：`LCDA` 在 0、`HALB` 在 12；没有明文 `DBCl`、`display-backlight-compensation-v1` 或 `PCC2D`。标记缺失不排除二进制里有分区数据或下游别名。下一步区分 dven 的板型通用系数与运行期额外的屏幕个体参数，不把有签名误读成逐屏补偿。

## 10:20 更新：J604 dven 内层有规律，但还不能解作分区表
- 对同一个已和公开 OTA 摘要匹配的 13,960 字节载荷，只读统计：44.51% 字节为零，按字节的经验熵 4.189 bit；以零偏移切 8 字节，1,745 段中 352 种，至少有大量短字重复；切 64 字节的 218 段全不相同。没有长达 64 字节的全零段，最长对齐连续零 16 位字为 4 个。符合“有结构的数值序列”作为候选，不能凭重复率判定记录宽度、压缩与否或数值含义。
- 挑了六组常见矩形作为弱反证测试（16×16、24×32、32×48、64×64、64×40、40×64）：在整体对齐的 16/32 位整数、大小端两种读法中没发现直接相邻维度字段。不以此推断 M4 的物理分区数，也不排除维度来自外部、近似布局或带头部/索引的其他格式。停止按尺寸因数猜网格；只在找到另一个已知板型载荷、实现代码的结构字段或面板控制器文档时升级。没有输出原始字节、设备身份或签名票据。

## 11:00 更新：定位 dven 的正常暂存位置，不把它当当前显示管线输入
- 10:10 那份已签名 J604 dven 位于更新卷的 `SFR/softwareupdate.[stage]/target/boot/Firmware/displaycalibration`，同属 `target/boot` 的 BuildManifest 报 26D5036g（当前本机运行 26C60）。独立子目录里只有一份 dven 的 IMG4，同目录无 DCP 或 TCON 图像。这证明系统更新目标启动包有独立的显示校准资源；不证明 Recovery、iBoot、DCP 或 DP855 中谁读取，更不证明现用屏幕加载了这个版本。不再把暂存期和当前运行期混在一起。
- 本机 26C60 的 `DisplaysExt.EditPresetViewModel` 有 `_enableLocalDimming` 成员，与 [Apple 参考模式界面文档](https://support.apple.com/en-us/guide/mac-help/mchl50ecf3c4/mac)的开关相符。SkyLight 导出有 `SLSDisplaySetPresetData` / `SLSDisplaySetCustomPresetData`，但目前只有符号证据，尚未从这个成员追到 setter 或确定目标 M4 的界面条件。开关不是分区系数。没有启动设置界面、调用接口或修改用户配置。
- 查 `install.log` 和既有 unified log 的四小时范围，只数 kernel、WindowServer、softwareupdated 等指定进程中关于 dven/补偿表/BLM 的精确键命中，未见记录（不包括历史冷启动或固件私有日志）。因此暂不重复扫日志。下一步优先寻找目标包在正常启动时的明确读者；或者取得另一个真实板型的 dven（先比相同面板技术，不拿大块固件无谓下载）。

## 11:10 更新：早于 Mini‑LED 的 iPad 已有同名查表机制
- [公开 A12X/T8027 启动记录，约 465–483 行](https://gist.github.com/networkextension/44d8b9d12b66a18f3f1475a822f12c3d)中，旧 `UPPipe_H11P` 显示管线运行 `IOMFB setup_table`，找不到 **无后缀** `display-backlight-compensation` 时同样回退。与此前 OLED 设备树仅有键名不同，这是旧硬件上可观察到的查找行为。[Apple 原厂对照](https://support.apple.com/en-la/102255)区分旧款 iPad Pro 的侧入光与后来 Liquid Retina XDR 的二维直下式分区。
- 结论限于：`setup_table` 和通用表名不足以把 M1 的 **v1** 定为 Mini-LED 分区表。不同后缀可能对应该代独立格式，既不能排除其存在位置索引，也无证据它等同旧款或 M4 的 dven。继续追 v1 需要一条只在 Mini‑LED 出现且带分区语义的证据，例如真实结构读取或可验证的消费调用；不再按同名搜索大量回退日志。

## 11:20 更新：在 J604 的真实 DCP 固件中找到补偿更新线索
- 从现有更新暂存区和 Preboot 只读检查五份 `t8132dcp`（两种不同压缩载荷）。它们用 [LZFSE 的 bvx2 格式](https://github.com/lzfse/lzfse/blob/master/src/lzfse_internal.h)；在内存中分别还原为 12,173,312 字节的 Mach-O。暂存新版本和其中一份 Preboot 载荷一致；另一份 Preboot 与之不同，还未把后者独立归属到当前运行 build。本轮未装载或执行固件。
- 两个不同载荷均包含精确键 `display-backlight-compensation-v1` 与无后缀键；更重要的是，两者均包含明确的候选成功日志模板：`display-backlight-compensation-v1 was successfully updated in DCPExpert`。无后缀键附近同时有读到长度、未找到、DBV 转 nits 的日志。单凭字符串邻接不能证明从苹果的哪个上游接口更新，也不能证明这个表按位置索引或真的改变驱动。
- 同一固件中还有一组可区分的词：`twod-uc-compensation`、`UPBlock_PCC2DBlm_v5.cpp`、`PCC2DLedAccelOut`、`BypassPCC2DLed`；已在本机注册信息独立看到后一个开关。应分别追通用亮度曲线和二维补偿的消费函数，不把它们凭名字合并；这两个 DCP 内层未见 `LCDA`、`HALB`、`J604-dven` 明文，并不能排除外来二进制资源。下一步沿日志字符串的静态代码引用定位调用方与参数，不执行或尝试未知接口。

### 11:22 继续核对：两个键确实进入了执行代码
- 对两份不同 Preboot 载荷分别核对 `__cstring` 与 `__text`。保守匹配近邻 ARM64 地址生成指令后，两份均有 3 处候选 v1 引用、2 处二维键引用、2 处更新成功日志引用。其中各有一处 v1 与二维键引用后 3 条指令分别调用了同一内部直接目标；两引用间约 63 条指令，同一区段还引用背光参数、KSF 的不同日志。
- 这已不是两段文本碰巧同在二进制：两条键各自有代码引用，且有一处共享调用目标。剥除符号的镜像无可用的函数起点表，仍须核对控制流和参数；共享目标可能只是属性比较/读取或通用分派，不能说它是空间 setter。下一轮只用确定引用分离共同查键与各自的专门处理；不重跑未解压字符串搜索，不调用内部入口。

## 11:30 更新：定位 DCP 二维均匀度数据的实际解析器
- 汇编核对排除了上一轮的共同调用是 setter：它取属性名并执行逐字节字符串相等比较，再由两个分支各自处理。二维分支明确引用 `IOMFB: reloading 2D uniformity calibration`，其独立数据解析实现引用 `UniformityCompensator.cpp`、`reload_2duc_calib` 和 `DUCl Version`。
- 两份 J604 DCP 载荷的读取代码都从 `twod-uc-compensation` 获取数据与长度，检查前三种版本，使用相同的固定长度（4,136 / 4,176 / 49,808 字节）和边长参数（18 / 18 / 64）。读入大端字后，计算 `3×N²` 个 32 位量对应的缓冲，并另分两条 `N−1` 的序列，再按位读入系数。**这是二维网格候选的代码证据**，比按 dven 文件尺寸猜形状强；尚未确认三个平面代表 RGB、每个数的物理意义或实际选中哪个版本，更不能把 18/64 当背光物理分区数。只按这个解析入口核对，13,960 字节的 LCDA 载荷不等于它直接接收的 DUCl。
- 解析器还读取 `coverglass-serial-number`，在有相应字段时逐字节匹配；本机检测到这个属性的类型和长度，未打印、保存或上传序列号。宿主 IORegistry 所查快照不见 `twod-uc-compensation` 或 `DUCl`。这不能确定表来自何处，也不能确定 M4 实际启用了此解析分支；公开 Vision Pro 设备树中也能看到近似键，不能按键判断是背光。
- 下一步是追这三个平面处理后送往的模块，区分 LCD/显示像素处理与 LED 驱动，并核对是否有正常的上游发布路径。没有执行固件、读出原厂数据或写入。

## 11:40 更新：交叉核对确认面板坐标和三个平面的顺序
- 将本机 DCP 的 v2 解析序列与[公开第三方记录（标注 iPhone 11）](https://www.scribd.com/document/789709266)的独立解码结果比对。固件读取头部后按 32 位字取第 38–54 与 55–71（从零计数）两个 17 项序列，再读取尾部 972 项。该记录为 4,176 字节，两序列单调，并各包含 828、1792，各自在端点前一格；这与 [Apple 的 iPhone 11 IPS LCD 分辨率](https://support.apple.com/en-us/111865)一致。第三方记录的器件与出厂来源未另验证；这不是本机数据，更不是本机 18×18 的实装测量。
- 本机较新的镜像可进一步确定排列：解析器进行字节顺序转换后，对系数右移两位并钳位，再通同一配置对象传给下一处理函数；该函数显式按 **平面 → 行** 的次序，从连续缓冲取每行 N 个量，分别维护 N−1 长度的两个坐标序列。公开数据按三个完整平面划分的相邻值较平滑，按三通道交错解读则不符。结合旧 IPS LCD 样本，最有证据的解释是**面板像素坐标网格，不是 Mini-LED 物理分区表**；三个平面的通道身份、校准单位、处理硬件和实际是否启用仍待核对。
- 没有一次硬件调用。继续追系数对象之后进入哪一级像素处理，同时保持 LED 分区校准为独立未解问题。没有复用/保存第三方原表、设备标识或原始固件。

- 同一轮继续追到下一个处理函数：它取得两轴的面板边界，分别检查坐标顺序以及网格覆盖范围，必要时把尾端夹到面板边界，计算每段坐标间距的倒数，再回调内部结果。该代码实际引用 `Uniformity Compensator set(): grid too small for panel`。这独立支持屏幕空间插值解释，不只依赖旧 iPhone 的型号与尺寸匹配。下一层经内部对象的间接调用，尚未定位到明确的寄存器或硬件模块，无可供应用调用的证明。

## 11:44 更新：签名更新包与运行时重载不是同一个入口
- [Apple 平台安全指南](https://support.apple.com/guide/security/boot-process-for-a-mac-with-apple-silicon-secac71d5623/web)明确显示控制器的系统配对固件会在启动阶段做签名核验；本机更新暂存的 dven 也有单独的签名清单封装。该资料不描述 DUCl 的运行时发布策略，不能外推至所有校准数据，更不应尝试修改 IMG4 或改变启动安全设置。
- 在较新 J604 固件静态跟到 `AppleDCPDisplayService.cpp` 的消息分派：它将收到的属性对象的名字与 `twod-uc-compensation` 比较，进入“重新加载二维均匀度校准”分支。**它没有把通知里的任意系数缓冲交给解析器**：分支只从管线取既有对象，交给内部重载包装，二维解析器再按键向属性提供方单独请求指针和长度。另有 ADCl FDR、Gamma 等独立重载分支。不知道这些属性最初由谁发布或在哪层核验，不能称为未签名输入、任意数据注入或可对外调用的 setter。
- 下一条证据应来自正常路径的属性发布者，例如原厂校准或驱动看起来如何获得已批准资产，并确定能否让用户提供自定义数据；已证明“重载通知”等同“上传系数”的假设不成立。未改变安全设置、未写系统或硬件、未发消息给设备。

## 11:50 更新：原厂维修数据有独立的信任流程，但尚未连到 DUCl
- [Apple Parts & Service](https://support.apple.com/en-us/123123)说明合格零件的逐件校准数据在制造时上传，由维修流程取回；[Repair Assistant](https://support.apple.com/en-us/123128)把 2024 款 MacBook Pro 的显示组件列入支持范围。其“显示配置文件转移”的特别说明仅针对 PROLED XDR。不能把旧 M4 的维修支持当作它也有同样的转移机制，或当作可以上传用户系数。
- 只读检查本机 26C60 的 `CoreRepairCore` 导入，确实调用体系上依赖 `libFDR` 的密封数据校验、清单和信任对象读取符号（导入不保证每条分支都经过）。它的常量还含 `ADCL`；但 scoped 常量检查在 CoreRepairCore、MobileSoftwareUpdate、ProDisplayLibrary 与 libFDR 未命中精确 `DUCl` 或 `twod-uc-compensation`，也未把 `ADCL` 与 DCP 的均匀度重载连到同一路径。不能从 FDR 存在推定目标表一定由服务器下发或它的校验位置。
- 确认正常维修路径能处理受信校准，不用程序试调用、不开维修会话；当前没有找到 M4 二维网格的正常发布者。优先从固件的属性提供对象反向追，而不是用密封 API 做写入实验。

## 12:00 更新：DUCl 解析器的两个调用点都从显示管线索取数据提供方
- 在较新的 J604 DCP 镜像中，解析器有两个直接调用点。一个调用点的错误日志引用 `UPPipeDCP_H16GSC.cpp`；另一个重复了同一取数顺序。两者都询问同一个已有显示对象取得两个非零几何参数，再从管线对象的同一个虚方法取得提供对象，把提供对象和几何参数交给解析器。解析器自己调用提供对象读取 `twod-uc-compensation`，不是调用方直接递交一块校准数据。两个调用点都未显示主机接口，也尚无命名符号能辨认该提供方在本机绑定哪种存储实现。
- 因而签名问题现在只剩可以验证的一段：**H16GSC 的提供对象在 Mac 内屏上由谁初始化，属性写入只接受哪些来源。** 有正常路由证据才继续评估可写性；当前不以二进制偏移、消息号或指针认证字段作写入指南，不动启动政策。

## 12:10 更新：区分主机代读属性和 DCP 本地取校准对象
- 在较新的 J604 映像里，用两处调用和文件里的虚函数表对应关系，只读定位到 `UPIOSvcProxy_LocalCalls.cpp` 的 `get_property` 包装。它有一条主机代读分支，以及绕开这个代读调用、直接查询固件内部属性对象的另一条分支。主机代读分支的暂存上限是 3,072 字节；[m1n1 较旧版本描述](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py#L915-L922)也明确有固件→主机的属性读取回调，但旧版的缓冲上限不同，不能当通用 ABI。没有调用此回调。
- 关键不只是长度：`reload_2duc_calib` 对 `twod-uc-compensation` 使用的模式明确走**内部属性对象查询**，不会通过上述主机代读分支取网格；对于较小的盖板信息则使用另一模式，是否代读仍取决于固件状态。内部分支通过名字在既有对象上取得属性，判型后提取数据与长度，并复制到输出。没有在该段看到从用户空间直接提交网格或当场启动签名验证。
- 这排除一个具体捷径：把常规 AP 属性读取回调当成可替换 4–50 KB DUCl 的入口。从当前证据，只能把真实边界推进到**DCP 内部属性对象是由谁填充**； boot 导入、主机正常发布、维修导入仍需分开验证。未接触运行时策略或写入，没有输出设备标识或原始数据。

## 12:20 继续：旧 UserCal 数据入口在 H16GSC 明确返回错误
- 两份 J604 DCP 镜像都含 `UPPipeDCP_H16GSC.cpp` 的旧“Set User Cal Data”分支。静态读代码确认不是陈旧字串：该入口只输出不可用提示，随后返回同一错误状态；未见读取调用方系数或发布 DUCl。因此排除走这个旧入口，不代表所有模式下运行时校准都不可写。
- 另外，两份固件都有 `UPIOSvcProxy.cpp` 的 `set_property_dcp_expert` 代码。它会以名字及经封装的数据对象调用内部属性写逻辑；但它不是旧 UserCal 入口，较新镜像中未找到直接跳转调用，仍不能识别它的正常调用者、权限或可提交的键。只当作有内部写能力的证据，**不能当成普通应用写入、能写 DUCl 或绕过签名的证据**。另有 UserCal 状态退出重载分支，不接替上传。
- 下一步从已存在的系统校准工具正常调用链检验，是否还有独立的空间数据入口；同时追 DCPExpert 在启动和受信发布阶段的两个候选调用方。没有调用上述内部入口。

## 12:30 更新：发现两条真正涉及背光分区数据的代码，尚未连在一起
- **主机侧有确认过的二维图调用，而非又一个符号。** 本机 `Pro Display Calibrator` 的 `setLumaMap:` 先按亮度数值和变体名选择 app 内的文本资源，再逐行拆成数值写进固定长度缓冲。核对 ObjC 方法桩后确认它确实调用 `setCommand:inBuffer:inBufferSize:`；该包装最后把非空缓冲送进 `SLSDisplayCalibrationToolboxCommand`。两个几何是 40×64（2,554 非零项）和 36×56（2,010 非零项），每个常规示例正好有六个空位；1600 亮区图又只点亮一部分。这个结构以及伴随的亮度指令支持它是**校准或验证用背光亮度图**，不是普通的全屏曲线；不能把它当已经能给用户持续施加的固定增益表。没有验证目标机型号在该调用的支持路径，没运行 app 或任何私有消息。
- **固件侧另有真正的背光校准接收器。** J604 DCP 反汇编将 `Unexpected zone offsets size` 锚定到 `UPBlock_PCC2DBlm_v5.cpp` 的 `set_bl_calib_data`。函数检查模式、版本和缓冲长度，验证几组有序参数，并按长度复制单独的 16 位分区偏移数据到 BLM 状态；这比仅看到 `2DBL` 标记或 DUCl 坐标更直接。没有在静态直接调用中找到它的调用方，下一步追正常入口及偏移如何参与动态调光。不能认定主机的 LumaMap 调用就是这个函数，不能认定偏移接收器支持动态重载或接收自定义数据。
- 将 DUCl 保留为面板像素线。当前更值得验证的是主机 LumaMap 在本机接收端的工作模式，以及 BLM 分区偏移的正常提供者。未更改机器、未上传软件原始二进制或真实校准系数。

### 2026-12-18 12:40 CST · 背光校准接收器由注册的固件回调触发

- 在 J604/T8132 DCP 样本（与 26D5036g 暂存包匹配）中，用函数地址反查指令引用，找到 `UPBlock_PCC2DBlm_v5::set_bl_calib_data` 的初始化注册：固件创建配置对象，明确把函数地址存进该对象，再把对象交给配置注册函数。注册位置在出现 `iomfb_blm_mode` 的同一个初始化例程中。这个证据补齐了此前仅查直接调用而漏掉的入口；它既不是应用接口，也没有证明调用方必须传 Apple 签名文件。这里针对函数指针的 arm64e 认证与校准文件签名是不同机制。
- 接收器要求缓冲中声明的分区数恰好等于硬件布局两维乘积，并同时检查 NLA/PZA LUT（含递增约束）及单独的 16 位分区偏移数组。这像背光控制器校准结构，不是只接收任意亮度图；App 自带 LumaMap 用于点亮图形的路径仍未与此回调对通。也未证实这些偏移可单独更新而不改其余 LUT。
- 本机 `codesign -d --entitlements` 确认原装 Pro Display Calibrator 有 `com.apple.private.SkyLight.usercalibration` 和 `com.apple.private.displaycalibratorXPCService.messaging`。这证明 Apple 工具有普通 app 不具备的授权，不代表已找到系统端的检查位置，更不能把它当成 DUCl 数据签名的证据。
- 下一步把配置对象的传入位置和来源分开追：来自设备配置/出厂资产，还是可由正常运行时显示服务供给。如果只在初始化由受信校准数据供给，则不把这条线当作用户可写方案；优先转向有文档或真实调用证据的临时空间处理路径。全程静态只读，未发任何显示配置命令。

### 2026-12-18 13:00 CST · 背光分区表的上游收敛到 BCAL 校准块

- 在暂存 26D5036g 对应的 J604/T8132 DCP 中，把注册函数追到 `IOMFBBlockManager.cpp`：它按块类型注册处理器，拒绝重复注册。通过注册对象的虚方法核对，`set_bl_calib_data` 占的是该对象的设置处理位，不是只读路径，也不是 LumaMap 图案接口。
- `DisplayDataBlockParser.cpp` 的 BCAL 分支读取校准数据、计算并写入单独的分区偏移数组信息，再将同一个块类型与同一个内部头结构大小传给回调；固件注册和消费端相符。这是目前最强的证据，表明接收器面向格式化的背光校准块 BCAL，而不是直接传一张亮度图。它不证明该机器正在使用非零 BCAL 表，也不等于该表能由应用写入。
- 相邻的 `UPPipeDCP_H16GSC.cpp` 代码确实有 VDCL 解析，按设备选择厂商分块，也支持全局块。还不能断定 BCAL 来自 J604 的 dven 文件、另一份配置资产，还是已有运行态生产者；下一步确认 VDCL/ADCL 的数据提供者，及其是否会以分区校准设置回调处理 BCAL。不要从命名或 PAC 推定校准文件签名。整轮只读。

### 2026-12-18 13:10 CST · 实际检查 J604 出厂机型配置：有背光算法参数，未见 BCAL 分区表

- 重新读了暂存 26D5036g 的 J604 `Ap,DisplayVendorCalibration` 资产。对照 DCP 中 `DisplayDataBlockParser` 的字节序及长度运算，原始 `LCDA` / `HALB` 确认为小端 FourCC 的 `ADCL` / `BLAH`。从头到尾按块边界走完 13,960 B，结构是 12 B 外层头 + 1 个 316 B BLAH + 260 个 52 B BLSP + 1 个 112 B BLTS，正好覆盖整份载荷。没有发现独立 BCAL 块。这比扫字符串更强，且 260 是块条数，不是背光分区数。
- 固件的 VDCL 资源消费例程正好接受 ADCL 外层，验证字数，并将 BLAH、BLSP、BLTS 交给各自解析分支。这个机型共享资产可解释为背光基线配置的候选来源，不是已经证实的逐屏分区偏移来源。它无 BCAL 不代表同机没有其他位置供数，也不代表实际运行的 26C60 采用同一包。
- `DCPDisplayInterface.cpp` 对 ADCL 和 VDCL 使用分开的资源映射路径。另一条 `display-data-adcl` 路径明确出现 ADCL FDR 数据重读日志，且会从既有常驻资源重新取数据；它比继续翻共享 dven 更值得追。还未确认该路径是否在这块屏上提供 BCAL，也未找到普通应用写入口。没有读取逐屏原始数据或进行写入。

### 2026-12-18 13:20 CST · ADCL 重载可达 BCAL 解析，但尚未证实运行时更新分区

- 在 J604 DCP 暂存样本里，`display-data-adcl` 加载例程会按名字取局部已驻留数据对象，检查其非空，并把数据和长度交给 `DisplayDataBlockParser`。该解析器检验 ADCL 外层及长度，再进入与 VDCL 共享的块分派器。此前由结构确定的 BCAL 解析就在这个分派器上。因此「ADCL 是潜在的独立供数来源」有了代码支持，不再只是名字相似。尚未读取该机器的逐屏对象，也未确认其中存在 BCAL。
- 区分两个问题：能在运行时重新进通用解析器，不代表背光接收器会在正常显示状态重新应用分区系数。接收器确实在入口检查状态位，同一个位也控制相邻的背光配置处理。找到了清零的位置，但还没确认它在什么情况下置位，不能把它写成已证实的开机限定，也不能把重载直接写成运行时热更新。
- 下一步优先确认背光状态位的设置时机，和 Apple 正常维修流程的 FDR 数据来源；这两条证据分别回答能否当场生效、是否有授权路径。只做静态追踪，不发私有调用。

### 2026-12-18 13:30 CST · 分区偏移接收器受背光微控制器电源状态约束

- 把上轮未解释的状态位追到 `UPBlock_PCC2DBlm_v5::set_mcpu_power(AppleRegisterStream *, bool)`。该函数的错误分支在同一函数体内打印完整的方法名。它保留传入的电源布尔值，并在正常执行路径结束时将它写入与 `set_bl_calib_data` 入口检查相同的状态字段。后者在该位为 1 时走拒绝分支，版本和偏移表的解析不再继续。
- 含义：BCAL 是原生分区校准数据路径，但 **ADCL 运行时重载不等于背光开启时可以刷新 BCAL**。至少这份固件更符合先装入系数、随后启动背光微控制器的生命周期。不能从静态代码推定 macOS 有公开的关闭、重配与恢复顺序，也不建议在本机尝试关停或强制覆盖状态。
- 将「现有 BCAL 接收器可作为普通用户实时 setter」降级。区分出厂数据是否实际含 BCAL 与应用能否控制分区，并转查官方维修/配置流程和无需关闭背光微控制器的其他增益接口。全程只读。

### 2026-12-18 13:40 CST · 第二份 M4 固件复现电源门槛；维修流程不是任意导入

- 对本机两份不同的 T8132 Preboot 固件分别以错误日志定位背光函数，再比对指令链。两份都将背光微控制器电源布尔值写入同一状态字段，并在 BCAL setter 入口读取该字段；前述门槛不是只在一份暂存镜像出现。第二份镜像与运行中的固件的关系未独立确认。
- [Apple Repair Assistant 指南](https://support.apple.com/en-gb/123128) 确认 2024 款 MacBook Pro 显示器属于维修校准支持范围，正常流程检测到更换部件后联网向 Apple 获取校准信息，并重启进入维修。公开文档未提供导入自制网格的步骤；其明确提到的显示配置传输适用于 PROLED XDR，不能外推到此处的 Mini-LED。也不能据此推断维修服务一定下发 BCAL。
- 当前可行性：BCAL 已证实是背光控制器理解的分区数据，但不是开启背光控制器时可写的实时接口；系统能下载原厂校准也不等于我们能提交自制校准。保留它作为原厂加载研究线索，后续把可用方案的重心放到独立于此表的运行时空间处理。未修改机器。

### 2026-12-18 13:50 CST · RGB 叠层路线：真正的逐通道衰减与普通乘法混合不能互换

- 在 M4 的 Core Image 上实际运行 [离屏对照](experiments/rgb-layer-offscreen.swift)，只处理合成的浮点像素。三个空间区分别使用不同 RGB 增益及单位对照；每区包含 0、0.18、0.65、1.40 四档线性亮度，使用扩展线性 sRGB 和 RGBA32f，分别走默认与软件渲染。
- 普通上覆着色在对照中把黑色的蓝通道抬到 0.02；`CIMultiplyBlendMode` 在 SDR 档与目标一致、没有抬黑，却在这套测试中把输入 1.40 的高光三通道都压到 1.0。分区 `CIColorMatrix` 在同一高光保留 [1.26, 1.40, 1.12]，在当前测试用例上与目标一致。这个负例说明只看到「multiply」不能认定 HDR 不受影响。
- 这验证的是应用已持有画面时的数学处理，不代表 WindowServer 的同名操作与之相同，也没有验证跨窗、截图、ProMotion、局部调光或全屏。继续优先现有的自有窗口 A/B：单位矩阵应保持画面不变，分区矩阵应对相同灰阶和高光产生不同 RGB 衰减；若连自有背景都不能无损传递，先不做桌面级覆盖。本轮没有显示窗口、捕获屏幕或改系统设置。

### 2026-12-18 14:00 CST · Core Animation 实测：窗内叠层能补两区，但必须显式裁切

- 在 M4 上用公开 `CARenderer` 渲染一棵自有 layer tree 到 RGBA16Float Metal 纹理，[完整测试源码](experiments/carenderer-rgb-zones.m)。单位矩阵与基线一致，透明 overlay 上的 `backgroundFilters` 确实作用到其下方的自有 layer，而不是给前景加颜色。裁切后的两个区，对 1.4004 高光分别输出 [1.2598, 1.4004, 1.1201]、[1.1201, 1.4004, 1.2598]，绿色保持不变。
- **仅给每片滤镜设 frame 不够。** 一个左侧 filter 在不裁切时连右侧也变；两个逻辑上不重叠的 filter 在整个画布上连乘出约 0.72。只在各片显式启用 `masksToBounds` 后，效应才限在各区。后续窗后原型必须添加单侧滤镜、右侧对照和左右交界线样本，不能只测滤镜参数读回。
- 这次实测进入了 Core Animation 合成，但仍是单一进程自有图层的离屏渲染。没有显示或录制任何窗口，不能外推到 WindowServer 跨应用、全局 EDR 或屏幕截图。下一步最小验证是既有的自有前后窗方案，只有用户允许显示测试窗才运行。独立的原厂背光调查仍保留。

### 2026-12-18 14:10 CST · 把硬分区改成三个平滑增益图，仍能独立衰减 RGB

- 在同一份 [可复现实验](experiments/carenderer-rgb-zones.m) 中重跑透明背景滤镜，用三个重叠的渐变 alpha 蒙版分别调 R、G、B。R 横向递增衰减，G 横向递减，B 纵向变化。深灰和 1.40 高光都跟随预期。32 个测试像素与线性目标的最大绝对值误差约 0.00104；对照保留不变通道，输出保持不透明。
- 这给出一个不依靠密铺小矩形的候选：各通道用一张连续的灰度蒙版控制衰减量。蒙版位于滤镜上，底图的黑点不会因叠色抬高。若目标是增亮而非衰减、或同一区域的校正随灰阶变化，这个固定蒙版不能单独解决。
- 当前是公开的自有图层离屏渲染，未显示、捕获或调整系统窗口。下一步用非可分离二维合成蒙版代替渐变，判断任意相机网格能否以单张纹理表达，再把这个条件写进小窗口验证。仍然没有跨应用或硬件直出结论。

### 2026-12-18 14:20 CST · 任意二维栅格可以喂给自有图层叠层

- 新模式使用三张带 alpha 的普通位图替代渐变层，生成同时依赖 x 和 y 的空间系数，不是把三个一维曲线拼成矩形。[测试源码](experiments/carenderer-rgb-zones.m) 在 M4 用 `-Wall -Wextra -Werror` 编译通过并实跑；16 个抽测像素、各三通道，相对「基线 × (1 − 衰减幅度 × 像素 alpha)」的最大绝对误差为 0.0012580。测试包含约 0.18 灰与约 1.40 高光，阈值 0.002。
- **像素坐标必须核对。** 这个离屏纹理读出的行序与位图写入时的顶行原点相反，按原顺序对齐会把误差抬到约 0.177。真实相机网格接入时应保留非对称定位图案，不能用左右/上下都对称的图做唯一验证。
- 该结果补齐的是「数字增益图能否正确进入自有 Core Animation 背景滤镜」，不是相机反演、整屏叠层或真实面板均匀度实测。独立窗口仍是有价值的最小验证；未显示窗口、未截屏、未改系统。

### 2026-12-18 14:40 CST · 指定 P3 输出，不代表背景滤镜在 P3 里计算

- 用公开 `CARenderer` 真正在 M4 运行 [四色对照](experiments/carenderer-color-basis.m)，分别输出扩展线性 P3 和 sRGB 到浮点纹理。P3 输出的纯绿色基线是 [0, .72021, 0]；直接设置 [.90, 1, .80] 对角增益后是 [.01332, .72070, .01058]。这与「先转线性 sRGB 改通道、再转回 P3」的预测吻合，不是对 P3 原色直接乘系数。另一 P3 色块和 1.4 高光也复现该色域差异。
- 以 [W3C 转换矩阵](https://www.w3.org/TR/css-color-4/#color-conversion-code) 将 P3 目标变换换算到实际滤镜工作基后，绿色恢复 [0, .71973, 0]，另一色块得到 [.71973, .29980, .07996]，高光得到 [1.25977, 1.39941, 1.12012]。这给 P3 增益提供了可复跑的纠正方式；不应仅根据输出色域标签假定滤镜在哪个基工作。
- 该验证仅对应自有 Core Animation 图层的离屏路径。WindowServer 的独立窗口背景滤镜是否使用同样的基、在中间进行裁切、以及实际 EDR 是否保留，仍需双窗对照，未开窗或截屏。

### 2026-12-18 15:20 CST · 换基后，分开的通道蒙版仍可合成正确的 P3 增益

- [在同一 Core Animation 离屏路径](experiments/carenderer-color-basis.m) 比较：一次施加 P3 颜色矩阵，与分别施加红、蓝两片已换基的透明滤镜。分别给两片覆盖 40%／80% alpha 时，应与一次施加 [.96, 1, .84] 等价。四个色块包括高光、灰、P3 饱和绿和混合色，线性 sRGB/P3 两种输出下均符合预期，两种实现的最大采样差不超过 0.00098。
- 这补足「分开位图控制」和「换基保颜色」能否同时成立的问题，不必为每个画面像素实时上传一个完整 3×3 矩阵。它也不是对其他系统合成阶段的验证。离屏分支目前已足以支撑小窗试验，先不追加重复实验；两窗测试等待用户方便时明确同意。没有开窗或改设置。

### 2026-12-18 15:30 CST · 找到独立于 BCAL 和 DUCl 的原生空间增益候选：ABG

- J604/T8132 暂存固件实际执行的 `DisplayDataBlockParser.cpp` 分支解析 `ABGM`：它复制一段增益图数据再交给内部块回调，字段有 `width/height/start_x/start_y`、边缘增益模式、位数、位置数与游程数。固件也保留 `UPBlock_ABG_Base_ABG::program_regs`，以及独立的 `enableABGDynamicMap` / `selectABGDynamicMap` 运行时属性名。图块解析明确存在，动态属性名不证明可上传新图，也尚未证实 J604 面板正在启用这个模块。
- 对照 Apple 自己的 [Dynamic arbitrary border gain 专利](https://patents.google.com/patent/US20240078949A1/en)：ABG 指用于显示边缘抗锯齿的空间增益，描述了可按子像素颜色与位置变化的基础图与动态图。这里是专利给出的用途，与固件名称、边缘与坐标字段吻合；没有证据把它等同于出厂色度校准，也没有证据确认已覆盖刘海下方目标区域或能由第三方写入。
- 相邻的 LACS 路径同样出现 gain map，但属于另一套处理。先不把其测试模式提示当作 ABG 的权限。下一步追 `selectABGDynamicMap` 语义究竟是选已有图、改变动态图位置，还是正常支持加载新图；同时先确认 J604 实例是否真的配置此硬件。只读，不试私有调用。

### 2026-12-18 15:40 CST · ABG 是机型配置相关模块，不能把固件里有代码当成内屏启用

- 追到 `UPBlock_ABG_Base.cpp` 的 `did_boot`：ABG 路径读入底层配置后，有在参数缺失或不匹配时明确禁用自己的分支。另一处 `program_regs` 按实际画面尺寸继续处理，获取不到尺寸则走错误分支。二进制里存在解析器和属性表，本身不回答该机器当前路径是否开启。
- 本机只读遍历三棵 framebuffer 根节点与 IODeviceTree 的属性名，未找到 ABG/边缘增益的可见同名项；没有读取或传出逐屏原始值。这是公开可见范围内未观测到，不是模块不存在。已完整解析的 J604 共享 `dven` 里也无 ABGM 独立块，不能排除它由别的配置供给。
- [Apple 的 ABG 专利](https://patents.google.com/patent/US20240078949A1/en) 举例：静态边缘图与动态增益图在重叠时可以分优先级，不一定相乘。若日后找到受支持的动态入口，确认不破坏原厂刘海与屏幕边缘处理是单独验收项。现阶段继续找正常系统调用证据，不把属性名称当可写接口。

### 2026-12-18 16:00 CST · ABG 的图块会进入显示寄存器流；不等于 macOS 允许外部供数

- 从 `UPBlock_ABG_Base_ABG::program_regs` 向上追，定位到 ABG 对象初始化分配两块内部缓冲；启动代码从已有硬件状态同步其中一块。正常处理有两条从各自缓冲取几何参数和成段数据、再送进显示寄存器流的分支。证据排除了「ABG 只是固件中没有实际消费的名词」这一解释，仍不意味着这块 Mac 当前配置使用它。
- 不能把其中一块缓冲直接叫作用户可写图，也不能把运行时菜单式的选择属性当成数据上载。它们的外部所有者、填充时机和是否保留静态边缘增益都未验证。下一步只追两个缓冲的数据生产者与支持范围，不调用未知接口、不给寄存器写入。

### 2026-12-18 16:10 CST · ABG 的运行时控制线与增益表数据线是两件事

- 继续追 `UPBlock_ABG_Base_ABG` 的注册回调和 `program_regs`。属性变化回调核验消息类型，读取一个小标志，标记硬件需更新并通知显示流程；实际 `program_regs` 再取布尔配置决定走哪一支。这里没有传入增益表字节。不能把这条可变控制路线等同为上传自制空间表。
- 与此同时，`ABGM` 解析器确实接收结构化数据并复制其地图，但还没把这条路径从初始化/资源配置连到任意应用有权发起的运行时加载。下一步应找正常资源生产者或公开可验证调用，而非继续枚举只在固件里出现的旗标。若没有可追的加载契约，保留 ABG 为硬件研究结论，实际产品优先验证已准备好的跨窗 RGB 叠层。

### 2026-12-18 16:20 CST · macOS 主机端发现 gain-map 图层与显示交换链

- 本机 26C60 的 QuartzCore 导出 `CAGainMapLayer` / `CAGainMapExclusionLayer`、区域交叠和收集增益图的渲染更新函数，以及 `GainBorder` / `GainFill` / `GainBorderRenderFill` 模式。它还实际导入 IOMobileFramebuffer 的 `IOMobileFramebufferSwapSetGainMap`；后者另导出 `IOMFBGainMapCapSetBuffer`。SkyLight 则有按显示器查询 *non-compositing gain-map mode* 和按窗口标记支持的导出。这是一条从合成器往显示提交追的真实线索，和原厂静态校准路径不一样。
- 只读 Objective-C 元数据确认两种图层都是真实 `CALayer` 子类。GainMap 层有 `renderMode`、`intersectsContents`、`maskableByExclusionLayers` 等，排除层有 `exclusionMode` 与采样阈值。没有公开的 RGB 系数属性，也未确认是通过父类内容、系统内部缓冲还是其他方式填数据。
- 未证实类、提交函数和 ABG 固件在这台机器上构成一条实际调用链；还不能区分该路径的窗口边缘控制、HDR/内容增益和真正可用于全屏校准的能力。下一步优先查苹果正常客户端如何生成这些 layer 的有效负载及支持范围，只做静态核对。没有创建私有图层、调用显示交换接口或修改机器。

### 2026-12-18 16:30 CST · 有实物用途：iOS 灵动岛的系统遮罩用 GainMap 图层

- 一份 [iOS 16 的第一手调试记录](https://pookjw.github.io/Develop/Aperture_with_Clear_Color/article.html) 展示 SpringBoard 的灵动岛窗层中，遮罩视图的 backing layer 是 `CAGainMapLayer`，实测系统把模式设为 `gainFill`。其意义是同名 host 图层有一个真实的显示边缘/填充用途，不能把它仅解释为 HDR 照片的 gain map。该记录不是 Apple 文档、不是 macOS 正在使用同样路径，也不是普通 app 的授权凭据。不会复现其中的系统干预。
- 本机 26C60 按导入表检查 AppKit、SwiftUI、SwiftUICore、CoreUI、WebKit、VisionKit、CoreMedia、WindowManagement 和七个常见系统界面进程；未发现直接导入此类或窗口增益图标记的匹配项。这不能排除动态类查找、间接路径或未检查组件。UIKitCore / CoreDisplay 对应路径未获得有效导入表，不计入阴性。
- 本机 Objective-C 元数据还确认增益图层和排除层分别实现自己的内部渲染层转换（`_copyRenderLayer:layerFlags:commitFlags:`），专有方法都是模式、相交、排除等设置，未见明确的 RGB 数组 setter。因此最值得追的是转换时是否消费父类 layer 内容，以及普通会话能否进入自己的非合成增益图模式；不建议直接试显示提交函数。全程只读。

### 2026-12-18 16:40 CST · GainMapLayer 并不是把普通内容自动变成 RGB 增益图

- 在 26C60 仅用 [自有离屏 64×32 Metal 纹理](experiments/carenderer-gainmap-layer.m) 对照。给普通层或 GainMap 层设置相同带少量红色的透明背景、或把同样的预乘 RGBA 图像赋给普通 `contents`。比较基线、普通 CALayer 和私有图层的 `none`、`gainFill`、`gainBorder`，以及背景色的 `gainBorderRenderFill`。没有创建窗口或显示连接，也没有调用增益交换接口。
- 实测中，前三种 GainMap 模式在所测灰与高光中心的结果与各自普通 CALayer 对照相同：带红色的覆盖仍是普通 alpha 叠色，例如 0.1801 的灰变成约 [.1851, .1350, .1350]，不是逐通道乘法。背景色的 `gainBorderRenderFill` 则把左侧测量区变为黑，不是目标衰减。右侧参照不受影响。
- 因此不能把自定义 RGB 位图挂到普通 `contents` 就当方案。这个离屏目标可能只走了无显示提交时的回退，不能据此否定真正的非合成路径；若继续，就查显示端是否支持以及增益图有效负载类型，而不是重复换模式名。实用候选仍是已验证数学行为的背景颜色矩阵，尚待独立窗口实验。

### 2026-12-18 16:50 CST · 真正的显示增益图不是 RGBA 位图：主机使用按行、游程编码器

- 核对 26C60 的 QuartzCore 导入项，它实际依赖 `IOMFBGainEncoderCreate`、`StartRow`、`EmitRun`、`FinishEncoding`、`Destroy`，同时依赖 `IOMobileFramebufferSwapSetGainMap`。同一 framebuffer 库的导出还包括查询动态图类型以及重复行、空行、原点与尺寸的处理。这里的证据比单个 Swap 函数名称更具体：系统有可构造的行/游程编码，不是把普通图层 RGBA 原封不动交给显示。
- Apple 的 [ABG 专利图 12](https://patents.google.com/patent/US20240078949A1/en) 描述游程、位置与增益三段，增益可为 RGB 三元组，在部分面板模式也可为双通道。此前 DCP ABGM 解析器恰有位宽、位置数、游程数、起点和大小。两端格式特征吻合，进一步支持背后是边缘增益路径而非仅 HDR 照片；但没有捕获一笔真实提交，不应把专利字段直接当 26C60 实际字节布局或假定 M4 采用三元组。
- 目前分得更清楚：宿主可以构造有结构的数据，固件有对应候选；仍未证明普通窗口能参与非合成增益模式、在 J604 内屏的目标区域生效。只读取导入导出，没有调用编码器、显示客户端或改变系统设置。下一步先找受支持的窗口/显示能力证据，不试注入。

### 2026-12-18 17:00 CST · 主机的增益图编码器确实处理三个独立系数，不是共用 alpha

- 只读解析本机 26C60 导出编码器的实现，没有调用这些函数。在 `IOMFBgainencoder_emit_run` 的普通路径内，先校验游程不超过行宽，然后循环读取三个 32 位浮点系数，各乘 256 并截断成整数，再分别打包。同一路径为三项均为单位增益的组合特殊归类。三项输入、保留独立量化与原厂 ABG 专利的三子像素描述相符，排除了「宿主只能传一份共用透明度」的解释。
- 乘 256 说明这一步的系数间隔约 0.39 个百分点；不能由此推定 M4 实际面板模式可用位深、范围、通道顺序或整屏支持，也不能据此承诺修正目标。后续若确定合法运行时路径，再用不等的三个轻微衰减值区分独立通道与小步进，保留黑位和原厂边缘作为对照。
- 目前没有向任何 API 发送数据；这是本机已有库的内部证据，不是普通应用能提交画面的证明。下一步区分两项：这块内屏有没有对该路径的运行时支持，以及普通窗口能否取得相应提交资源。

### 2026-12-18 17:10 CST · 这台 M4 的内屏被 WindowServer 标为支持非合成增益图

- 先静态检查 `SLSDisplaySupportsNonCompositingGainMapMode`：正常路径从当前显示状态按显示器 ID 找记录，返回一位能力标记。窗口事务函数则只封装事务元数据，功能不同。只运行前一个已确认的[只读能力查询](experiments/display-gainmap-capability.c)，用系统枚举筛内屏，不输出任何 ID。
- 在这台 26C60 M4 两次读取均为支持。第二次的状态是内屏已睡眠、当时不在活动输出、未镜像，且无活动外屏。结论是 **这块内屏的系统显示记录宣告支持**，不是「当前正在用这条链」或「第三方已写入」；也不证明整个内屏任意位置都可用或真能覆盖原厂增益。
- 这比「共享固件中有模块」推进了一步。之后只需在用户交互的正常亮屏会话确认该标记与普通窗口路径，不必为了探测而唤醒或调整显示器。未提交增益图、未改模式、未打开窗口。

### 19:10 · 光学对照：分开屏幕固定色差和相机固定暗角

在保持光轴、相机位置、屏幕和曝光设定不变的条件下，绕光轴翻转相机 180°，重新用定位点注册；只使用在传感器上确实互换位置的屏幕对称区域。每张图先分别求同一 RAW 通道的屏幕左/右比 (A,B)，再取几何均值 √(AB)。若镜头/传感器的乘性场误差随翻转互换，则它在均值中抵消；√(A/B) 估计原朝向的相机场比值。合成对照：屏幕左右比 0.94、相机响应 0.97 对 1.03，普通朝向读 0.88524，翻转读 0.99814，合并恢复 0.94。这没有用一张照片的左边去除另一张的右边。

只应用于镜头与传感器坐标交换已确认的区域，且先减合适的暗场基线。它不自动消除面板视角效应、杂散光或受遮挡变化；另用小幅左右换视点、固定曝光测左右差，对照原症状是否跟随视角。如果在翻转校正后受视角明显影响，按桌前目标姿态校准比追逐统一的逐灰阶图更合适。[Radiant 角度测量参考](https://www.radiantvisionsystems.com/products/lenses/fpd-conoscope-lens)。合成结果不是实拍，没有打开任何窗口或改变设置。

### 19:36 · 固定 RGB 补偿要通过第二个常用视点

首次实拍拟合后，至少留出一个正常阅读时可能采用的稍偏视点。只移动相机视点，图案、曝光、显示状态不动，重新定位同一对左右区域。把它与绕光轴翻转的相机暗角对照、目标灰阶改变、等直方图的邻块移位分开。

若固定的相对增益可以在左/右对数比值上近似加同一常数，已观测条件下最佳最坏残差等于最大与最小原始残差跨度的一半；这是理想下限，不是实际拟合成绩。合成对数百分点 +2.3、+0.8、−1.1：不补最坏 2.3，只压平第一视点反而是 3.4，折中是 1.7。不要将相机色度代理直接当作 RGB 系数；以局部响应和留出混色验证。若改进去不超过复拍误差，或普通第二视点确实变差，就不替换已经满意的灰度方案。没有新增实拍或写入。

### 19:50 · 权衡跨窗口 RGB 滤镜：重叠视图不能直接照搬离屏叠层

[AppKit 对 behindWindow 的说明](https://developer.apple.com/documentation/appkit/nsvisualeffectview/blendingmode-swift.enum/behindwindow)明确重叠视图时层级较低者胜出。它描述的是同一视图层级中的系统材质，不直接说明 private CA 子层或独立窗口的行为。现有跨窗口实验左右不重叠，适合作为第一关；离屏试验中三张单通道遮罩能相乘，不能据此推定三个跨窗口取景视图也能合成。

原因不只是实现细节：若只剩「一张位置相关透明度遮罩 × 一个固定 RGB 矩阵」，即便采用线性光对角衰减，三个通道在每点的衰减向量也只能缩放同一方向。比如左边只降红 5%、右边只降蓝 5%，一张遮罩配一个固定矩阵无法同时复现。若基础跨窗结果通过，第二关用两个有限区域分别降不同通道，再用重叠区对照能否合成；不能合成时先评估不重叠分区与单矩阵变体的误差，不把普通半透明盖层当 RGB 实现。[双窗手册](experiments/CODEX_OWN_WINDOW_HANDOFF.md)。没有打开任何窗口。

### 12 月 19 日 00:00（北京时间）｜原厂网格上游推进到 iBoot

- 两份本机 J604 静态设备树模板都没有 DUCl 属性；当前 macOS 的两个 IORegistry 平面也不公开它。两份同机 iBoot 固件均含 DUCl、独立背光补偿和背光校准描述符。静态代码显示 iBoot 先选描述符组，继而按类型码查尺寸和取数，再把属性名与数据交给使用 DCP 服务标签的下游例程。没有观察到本机逐屏记录，也未确定物理存储、验签或运行时写接口。[逐步证据](https://github.com/nateafish/apple-display-uniformity-research/blob/5965d5bcfd118ad36c169015841638b6dfaa246e/INTERFACES.md)
- 苹果目前的[维修说明](https://support.apple.com/en-ie/123128)明确列出 2024 MacBook Pro 显示模组可用 Repair Assistant 完成校准；另列的显示配置文件转移流程仅明确适用于 PROLED XDR。不能以此证明 M4 会导入 DUCl 网格，或维修助手接受用户自制的二维参数。
- 本轮 Mac 离线。恢复后优先找 iBoot 正常数据提供者的初始化注册，检查 DUCl 与两类背光记录的来源是否相同；并继续独立的 BCAL 路线，区分运行时配置、维修时安装和固件只读加载。不做写入或验签绕过。

### 12 月 19 日 02:20（北京时间）｜分开逐屏网格与背光分区的供数路径

- **DUCl：已定位读表，不等于已定位验签。** iBoot 的类型描述符把 `DUCl` 映射到 `twod-uc-compensation`；DCP 读取后检查类型、长度、版本和面板身份，并按屏幕坐标使用网格。面板身份匹配与数据签名是两件事，尚未在上游记录提供方确认后者。常规重载只重新读取已有属性，不携带自定义表。[接口证据](https://github.com/nateafish/apple-display-uniformity-research/blob/18a7facefb66345dbea9677db78d066bb6296c2e/INTERFACES.md)
- **BCAL：已经确认 DCP 内部有真正接受分区偏移数组的处理，不是亮度布尔开关。** 它检查数组与分区数是否一致，拒绝在背光微控制器已开启时更新。两版 DCP 中 ADCl 与 DUCl 用同类属性读取接口，不能由此推断它们有同一数据提供者。DBCl 的已确认消费路径是白点/KSF 修正，不作为独立分区写入证据。
- **本轮缩小范围：** 两份 J604 iBoot 中都找到 `DUCl`、`DBCl` 和 `LBCl` 描述符作为阳性对照，但没有找到 `display-data-adcl`、`ADCl` 和 `BCAL` 的直接拼写或反序四字码。两处反序 `ADCL` 分别在一串四字码和一条常量记录附近，未与取表回调关联。这只排除了「ADCl/BCAL 在这两版以与 DUCl 相同的明确描述符出现」，不排除动态赋值、另一启动组件或系统服务供数，也不把 `LBCl` 等同于 BCAL。
- **下一项判别：** 优先逆向 `LBCl` 的实际数据接收方，核对是否进入 ADCL/BCAL 或另一个背光校准模块。其次区分启动与维修供数：只有找到在 J604 给指定属性提供实际数据的正常调用，并知道传入状态，才把该调用列为候选入口。仅见布尔开关、相同属性读取入口、可疑字符串或设备身份检查，都不算可写接口。未读出逐屏数据，未修改设备或参数。

### 12 月 19 日 03:30（北京时间）｜分区补偿优先：两条已知入口都停在供数边界

| 路径 | 已确认 | 仍缺什么 |
| --- | --- | --- |
| DUCl 面板坐标网格 | iBoot 描述符、固件读取和面板身份检查；通知只触发重读 | 实际存储与授权层、正常提交者；面板身份匹配不是验签证据 |
| BCAL 背光分区偏移 | DCP 内部校验数组与硬件分区数匹配，背光微控制器开启时拒绝更新 | 哪个启动或维修组件提供包含 BCAL 的正常数据；未见运行时入口 |
| ADCL 解析路径 | 属性读取及另一条缓冲区路径均调用解析器；后者通过固件函数表分派，带已加载状态检查 | 缓冲区的发送方及触发阶段；固件内对象分派不等于宿主 RPC |
| VDCL 供应商包 | 两版 DCP 有独立解析分支，已核对 J604 包的外形与之相符，包中无 BCAL | 正常运行时来源和实际交接仍待证；不能用公共包证明逐屏表 |
| DBCl / LBCl / EEPROM 命名属性 | 分别查到白点修正、亮度—电流换算、DBIN 等独立读数路径 | 不能凭相近命名归并为分区表，也不能由属性名反推物理存储 |

[接口及版本证据](https://github.com/nateafish/apple-display-uniformity-research/blob/845af0717ce5122f03bd5edccd02ea8b012daadf/INTERFACES.md)。优先跟踪顺序：ADCL 缓冲区处理对象的创建与注册 → 正常启动或维修中实际传入数据的上游调用 → 该数据是否确实含 BCAL。只接受明确数据流作为候选入口证据，不以同名符号代替。若本机仍离线，按普通应用合法合成/输出路径继续阅读，不重复猜测验签。没有写入、变更显示状态或采集逐屏数据。

### 12 月 19 日 05:50（北京时间）｜原厂分区写入已定位，运行时 RGB 改走独立路径

1. **BCAL 有厂商写入，不是常驻实时接口。** 系统内核可触发 Apple FDR 加载器；加载器在正常读取路径上查询信任状态，具有私有 framebuffer 提交权限，并对解析出的 BCAL 调用 SetBlock。主机内核接收前检查客户端和块类型，DCP 把匹配类型的块登记给分区校准处理器。处理器检查分区数组行列关系，并拒绝背光微控制器已开启时的更新。主机分块消息的两个接收点均有静态证据，但尚未观察这块内屏实际装载的表、具体提交消息或触发时机。不尝试自制记录、绕过权限或操作背光状态。
2. **DUCl 仍是独立的面板坐标表。** 已知 iBoot 描述符、DCP 数据格式与面板身份配对。由于尚未直接连接该表的上游数据提供方，不得写成「DUCl 的签名校验已证实」。仅在苹果加载器的 FDR 数据流程里观察到了明确的信任查询。
3. **RGB 候选是输出资源，不是原厂表。** 主机 RGB 编码器可接三个独立系数；主机内核的图创建请求发给 DCP 并返回资源 ID，有删除和客户端清理路径。两版固件的 LACS 增益表日志属于别的处理，不证明真实桌面输出。优先追普通提交者的图 ID 如何到 swap，并保留正常合成的跨窗方案。任何现机跨窗窗口实验仍等用户选择执行时间。

[细节和复核点](https://github.com/nateafish/apple-display-uniformity-research/blob/df51ce140c4085258d22c3c18b9916927f302099/INTERFACES.md)。本轮 Mac 离线，未新增设备证据。下一轮只读查系统合成库对增益图的创建与交换调用，若找不到普通应用合法提交链，明确区分「必须由 WindowServer 持有」和「应用图层能否由 WindowServer 代理」两个问题。

### 12 月 19 日 06:00（北京时间）｜RGB 路径须保留原厂边缘增益

[Apple ABG 专利图 8、10、12](https://patents.google.com/patent/US20240078949A1/en)区分静态主图与可随帧变化的次图，两者可分别存储；并非看到动态资源就能推断它替换原厂边缘处理，也不能从专利推断 M4 两图如何处理重叠区。若合法提交路径得到确认，除验证各通道斜率外，要在补偿区域外保留靠近刘海或屏幕边缘的对照，确认新增增益没有破坏原有边缘表现。Mac 本轮离线，无设备实验。

### 12 月 19 日 08:10（北京时间）｜真正 RGB 乘法的可证伪标准

- 已将 M4 的 WindowServer 增益生成追到独立的三通道硬件提交；已核对的分支按子像素与边界的几何关系生成系数，不是由普通 App 写入相机量得的三张增益图。原厂 BCAL 仍是另外一条受客户端授权和背光工作状态限制的写入路径。[接口证据](https://github.com/nateafish/apple-display-uniformity-research/blob/b5065d33a293a009c468168fa7752f910a739415/INTERFACES.md)
- 背景渲染已发现单矩阵路径。验证标准：在同一区域让已知的线性光灰阶跨多个值变化，确认各通道斜率不同而黑位不变；另外保留未应用矩阵的同窗区域及另一个普通窗口作为空间对照。一个中灰看起来颜色对了没有识别力。合成例：目标增益 (0.88, 0.94, 0.98)，真正乘法和一层有色半透明遮罩都可在 0.5 输入得到 (0.44, 0.47, 0.49)，但遮罩会把黑变成 (0.01, 0.04, 0.06)，在 0.8 时给出 (0.698, 0.728, 0.748)，而真正乘法是 (0.704, 0.752, 0.784)。这只是算术负对照，不是实拍或平台表现。实际测量还要扣黑场、避开饱和并尽量控制局部调光。
- 双窗口仍未运行。先验证普通跨窗矩阵和区域边界，再谈平滑空间场、HDR 和窗口层级；不把普通遮罩重命名为硬件补偿。

### 12 月 19 日 09:00（北京时间）｜量产参考：不必直接从亮度网格跳到灰阶 LUT

[EIZO ColorEdge CG221 原厂白皮书，第 7–8 页，图 16、18](https://www.eizo.com.tw/support/wp/pdf/wp_06-003A.pdf#page=7) 给出了已量产的灰阶相关均匀度补偿：一张亮度补偿表与逐通道色度表结合，按水平、垂直与灰阶划分；在全局色域转换之后、面板输出前运行，使用 12-bit LUT 与 16-bit 内部计算。这是另一台 LCD 的架构对照，既不证明 M4 DUCl 具备灰阶轴，也不证明该数据可写。

用于本项目的取舍：先做分区亮度判断；RGB 侧先以固定空间 RGB 增益为最简模型。将至少两个光强不同的非黑灰阶用于拟合，再用独立灰阶与重复曝光检验左右通道比值。须固定 surround、曝光与白平衡，做黑位扣除，并与改变周边布局的独立对照分离，才不会把 Mini-LED 的内容依赖误判为面板灰阶依赖。只有固定系数跨档残差稳定高于重复测量噪声，且随灰阶有可重复的关系，才投入按灰阶分层的空间 LUT。未进行实机光学实验。

### 12 月 19 日 09:10（北京时间）｜在刘海下方增加等直方图对照

原先的亮块对照默认量屏幕主体，不能直接用来回答补偿区是否受邻域亮度影响。已给 [SDR 光学图样](https://github.com/nateafish/apple-display-uniformity-research/blob/16088929694667c5befed9d8e02f1146c496706d/experiments/optical-surround-sdr.html) 加入 `?region=notch`，左右目标固定在 x=0.40/0.60、y=0.115，亮块只在近远两组位置移动。目标落点应在相机画面中复核，勿把浏览器坐标当成面板精确坐标。默认主体图样保持原几何。

用脚本检验 5 种画布尺寸 × 2 档灰 × 2 个区域共 20 对，近/远阶段的对象面积和像素值计数一致，目标坐标保持不变，矩形在范围内且不重叠。真实拍摄要同时看两侧各自的扣黑亮度与左右比：若亮度同向变化而左右比不变，邻域效应存在但不足以解释不对称；若比值稳定随近远布局变化，则固定空间补偿对该条件不够。没有这一现象也不能排除其他布局或局部调光。只验证了图样几何，未启动设备实验。

### 12 月 19 日 09:20（北京时间）｜Asahi 的公开亮度写入不是分区通路

- 官方 [设备列表](https://asahilinux.org/docs/hw/devices/device-list/) 明确 Mac16,1 为 J604AP/T8132，官方 [M4 支持表](https://asahilinux.org/docs/platform/feature-support/m4/) 仍将 DCP 标为 TBA；不能把 M1/M2 可用驱动当作本机支持。
- 查看 `asahi` 分支实际实现：[dcp_backlight.c，112–137、203–218](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/dcp_backlight.c#L203) 将一个亮度标量映射成一个 DAC 数值（blob `8531b51ac550adcb52c764ccd165b3501f959f53`）；[iomfb_template.c，1414–1422](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/iomfb_template.c#L1414) 把它写进每帧交换的单个 `bl_value`（blob `983f16b834b826ed592489ad79ee4ddbfdeaf797`）。这条已知源码链没有二维数组字段。它也解释了为什么看见整屏亮度 setter 或按帧提交，不能将其登记为 BCAL 可替代入口；不等于证明 DCP 整体没有其他本机分区能力。
- Mac 离线；未运行 Linux、未修改亮度或系统设置。

### 12 月 19 日 09:30（北京时间）｜Asahi 图层的颜色字段不是空间乘法

实际 [plane.c，305–355](https://github.com/AsahiLinux/linux/blob/asahi/drivers/gpu/drm/apple/plane.c#L305)（blob `be169045808a0e09414200b5e14540187bd48452`）由每个 framebuffer 构造 surface，设置源/目标矩形、预乘 alpha、格式、传递函数和色域。这里的空间参数只决定 surface 放在哪里；颜色参数解释该 surface 自身的像素。所核对的构造没有接收一张作用于底层画面的 RGB 乘法图。和上一轮的标量背光是两条不同的已排除路径，不能据此否定 Apple 的其他私有输出资源。Mac 仍离线，未改动设备。

### 12 月 19 日 09:40（北京时间）｜光学对照不能把镜头杂散光算作局部调光

[NIST 显示测量报告](https://www.nist.gov/publications/microdisplay-metrology-research-nist) 指出高反差画面会让亮区经测量光路串入暗区。与 09:10 的等直方图互补：即使屏幕刺激的直方图相同，亮块移位仍可改变进镜头的杂散光，特别是左右位置的串扰不对称。固定画面或只扣传感器黑位不能去掉这种随布局变化的加性误差。

算术反例：若真实左／右线性亮度始终为 0.38／0.40，近亮块只给相机读数分别叠加 0.024／0.006，则对称差 (2(L-R)/(L+R)) 可从 −5.128% 变成 −0.494%，硬件输出却没有改变。另一例仅让屏幕左侧真实亮度乘 1.06，无杂散光时则变为 +0.698%。公开记录仅作反例，不是 M4 实测。

可在同一个近／远序列复测两遍：正常取景；以及固定机位下用靠相机的消光遮挡或限视角测光光路挡掉亮块的直射光，保持屏上图样不变、不遮目标、不接触屏幕。另用均匀灰验证遮挡几何没有引入左右暗角。不从遮挡后剩下的差异直接判定 BCAL；它仍可能有面板层内部散射等来源。若比值效应随屏外光路改变而消失，应先排除测量伪影。Mac 本轮离线，未实拍或操作设备。

- 补充拍摄顺序：现有图样已对每档灰用对称次序；156 灰阶近为 1/8、远为 2/7，216 灰阶近为 4/5、远为 3/6。等间距且每帧等待相同时可抵消线性漂移，不消除非线性或场景历史。只有不遮光版的差值明显超出同条件重复波动，才对该灰阶加做遮挡，如近—远—远—近；同一固定遮挡须同时挡住近、远两个候选亮区，不能随图样移动。保留目标与定位标记。参见 [NIST 对显示自身散射与光路杂散光的区分](https://www.nist.gov/publications/character-contrast)。

### 12 月 19 日 09:50（北京时间）｜RGB 衰减约束下先算亮度代价

用合成响应矩阵验证了「能配平」与「实际值得配平」的区别。给定一处参考区域的目标色度，沿该目标的相机响应方向保持色度、仅缩放幅度；在左右局部线性响应中分别求逆。只接受各显示通道增益均在 0–1 的解；任一通道需要负驱动、局部求逆不稳或模型无法预测留出色块，就不拟合。两侧最受限的通道决定同色度匹配可保留的最高亮度。

复用已有合成例，右侧三通道相对响应为 (0.94, 1, 0.88)，同参考色度精确配平须将目标降至 88%；求得左侧三个增益均为 0.88，右侧约为 (0.936, 0.88, 1.00)，数值代回的相机响应残差接近零。这是合成例在该工作点的代价，不是实际屏幕要减 12%；真实拍摄应报告亮度代价及彩色残差，避免为了消除轻微色斑反而破坏已满意的 C106。若近旁实测有黑位偏置，要先校正仿射基线，不能把例中的线性缩放直接套用。未改现行遮罩或参数。

### 12 月 19 日 10:00（北京时间）｜相机面亮度图不能直接换算 BCAL

[可独立控制的背光源校准参考，US8471807B2](https://patents.google.com/patent/US8471807B2/en) 将单个背光源的强度校准定义为对该光源进行相对独立的测量并调整驱动；这不是 M4 量产实现证据。与本项目实际限制对照：全屏灰阶的相机亮度测的是背光经过扩散与面板透光后的结果。扣掉加性杂散光后，单点读数仍可以写成「有效背光 × 透光率」。例如左右读数 0.36／0.40，既可由背光 0.90／1.00、两侧透光均 0.40 得到，也可由背光完全一致、透光 0.36／0.40 得到。两者需要不同类型的校正；测到二维图形不等于读到了分区驱动数据。

因此即使未来找到正常分区提交接口，也不能直接把 C106/C107 的相机面亮度图按物理分区取平均作为输入。在当前授权下，亮块位置对照可检验不对称是否随场景变化，不能把某个变化直接归给 BCAL；如果最终只能接触普通 App 的输出处理，目标应限定为补偿可见输出，而不是复刻原厂背光校准。Mac 离线，本轮无设备实验。

### 12 月 19 日 10:10（北京时间）｜普通镜像不能省掉处理帧的那一段

对照 [Apple Quartz Display Services 的镜像定义](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Conceptual/QuartzDisplayServicesConceptual/Articles/Overview.html)，硬件镜像复用一份 framebuffer，软件镜像把相同内容绘制到各 framebuffer；公开的镜像配置不能指定仅作用于物理接收端的空间 RGB 滤镜。因此单独创建虚拟屏再打开系统镜像，并不等于在虚拟源和物理屏之间插入 LUT。此前验证过文档的另一条路径是 [ScreenCaptureKit 交付帧给 App](https://developer.apple.com/documentation/screencapturekit/capturing-screen-content-in-macos) 再另行绘制：有读取帧和权限边界，不是透明的末级补偿。二者保持分开，不将捕获、处理、再显示的桥接登记为原生写入；未采集屏幕或更改镜像配置。

### 12 月 19 日 10:20（北京时间）｜平滑 RGB 要先通过重叠测试

如果常量背景矩阵的双窗验证通过，下一步不是直接铺网格，而是在同一区域叠两张带覆盖率的单通道矩阵，一层只减 R，另一层只减 G。若后一层对已经处理的背景取样，两层重叠仍同时保留 R/G 的衰减，交换前后次序也不会改变目标结果。若二者取样同一份更早的背景，后一层的重绘会拉回前一层的颜色；单层看起来正常仍不能实现独立的平滑空间场。[公开 CALayer mask 文档](https://developer.apple.com/documentation/quartzcore/calayer/mask)描述的是常规蒙版，不保证该蒙版被传进跨窗背景矩阵的快路径。

已运行线性算术验算：输入 (0.63, 0.51, 0.74)，三个矩阵的目标通道系数 (0.82, 0.86, 0.76)，覆盖率 (0.65, 0.40, 0.82)。逐层取样应输出 (0.55629, 0.48144, 0.59437)；用同一原始背景重复作源得到 (0.62204, 0.50486, 0.59437)，只保住最后的蓝通道。它们是两个待区分的渲染模型，并非 macOS 实测。若重叠测试失败，不继续堆三张透明层；改判独立区域或单次带空间参数执行是否可能。未启动窗口。

### 12 月 19 日 11:00（北京时间）｜原厂诊断可排除桌面 App，不会导出补偿表

J604 的 [Apple 官方维修手册](https://support.apple.com/en-us/120922) 将亮度／颜色不均列入[显示故障排查](https://support.apple.com/en-us/117310)，并指向 [Display Anomalies](https://support.apple.com/en-us/102488)。文档描述的是诊断环境下的色块和图案观察，并非显示分区测量、校准表导出或校准写入。若真实残差在启动或诊断中也出现，可排除它只由常规桌面 App 或所用的补偿窗产生；仍不能区分 LCD、背光、DCP 或预启动阶段已经加载的原厂补偿。若诊断未看见，也不能排除只在特定灰阶、亮度或画面条件下的色斑。该诊断需关机进入，不在未授权时执行；当前优先级仍是保持现有工作状态、先做已准备的光学对照。

### 12 月 19 日 11:40（北京时间）｜Aurora 提供了独立于 Asahi 主线的 J604 对照

- [Aurora issue #1704 的 J604 实机报告](https://github.com/aurora-silicon/linux/issues/1704)记录过 T8132 DCP 驱动 3024×1964@120 内屏。先前 Asahi 支持表的 TBA 只适用于该项目，不能外推为没有 Linux 项目驱动 J604。这是公开贡献者的特定版本报告，不是本机测试，也不建议安装、改启动设置或试写。
- Aurora [dcp-prc-cal.c](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp-prc-cal.c)（blob `6e322a7cebb156801895c8b996eb0446a4a917d0`）确实从 ADCL 取校准块，但检查的是 PRC 标签；查表轴为温度、亮度、帧时长和极性，没有 x/y 或背光分区轴。主驱动 [dcp.c](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp.c)（blob `56429edb40e186d3af9ff77e941efb667356942d`）有正常的 PRC 装载和上传调用。不能把这条 PRC 通路或 ADCL 容器名登记成 BCAL 可写证据，也未确认这条 PRC 上传已在报告的 J604 上触发。
- 下一轮优先追 Aurora 的 J604 面板元数据与实际传给内屏的背光字段，分开普通 nits、PRC 和原厂 BCAL。Mac 仍离线，未运行 Linux、调整启动或写设备。

### 12 月 19 日 11:50（北京时间）｜Aurora 的 M4 内屏写入是 nits 标量和全局矩阵

- [iomfb_m4.c 的内屏交换](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_m4.c#L4073)（blob `deef33eea701cfb214123625391217106a4f3d72`）从 backlight state 取 `present.nits`，传给 `dcp_m4_runtime_swap_brightness`，再进入实际 swap 构造。内屏 EDR 另填亮度、scale、headroom 和 limit，仍无数组或分区 xy 参数。不能把帧亮度和 EDR 能力当成 BCAL 写入。
- 同文件 [色彩矩阵](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_m4.c#L4139) 把 CRTC CTM 和白点适配合成一个 3×3 定点矩阵，通过原有面板配置接口发送；矩阵只有九个系数，没有位置参数。启动注释另点明 J604 一类 Mini-LED 面板会加载面板端固件，该线索不能证明 Linux 修改了其逐屏区表。
- 下一项：只读核对该项目是否在面板元数据/启动过程中明确传递原厂校准块，或者只是沿用已经可用的屏端状态。Mac 仍离线；未运行或安装内核。

### 12 月 19 日 12:00（北京时间）｜Aurora 只用原厂主色矩阵验证面板色域，不在这条路径重送它

- [dcp.c 的 dcp_panel_read_adt](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp.c#L1715)读入启动时已经保留的 ADT 快照，拿到物理尺寸、标识、色域和 EDR 能力。[dcp-panel-adt.c](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp-panel-adt.c#L22)（blob `12a92019549ab38acebe0b9247beddb07765fda9`）对 `primary-calibration-matrix` 验证 40 字节、版本和九个定点值，只用成功与否决定面板色域标签，不保留系数、更不将它当作 DRM CTM 再提交。维护者注释将原始矩阵归于 DCP 消费的另一个位置；当前只核实了 Linux 的消费边界，未在本机独立验证固件实际应用。
- 这把四个对象分开：启动 ADT 中的原厂全局主色矩阵、Linux 运行时另提交的全局白点/CTM、PRC 的工况 LUT、BCAL 的物理分区偏移。此处解析到 `EDRPotentialHeadroom` 和 `LmaxProduct` 也只是上限，不能作为分区坐标或校准系数。未从 Linux 这条元数据流找到用户可写分区表；不排除固件内部独立加载。没有读取用户的逐屏原始 ADT 或标识。

### 12 月 19 日 12:10（北京时间）｜Aurora 的 PRC 上传存在，但有明确的版本与启动时机边界

[Aurora iomfb_template.c 6218–6276](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_template.c#L6218)（blob `5b41f2420880183245ab9c3fe99337da61db33a8`）不仅声明上传函数：它在启动分支先校验 `dcp_v27_prc_cal_needed`、解析结果、工作缓冲与 v27 方法，经现有 PRC 配置发送，再逐表推进完成回调。内核状态注释把它限定在 firmware 27 的部分 mini-LED 面板并在显示上电前加载。此前贡献者确认 J604 内屏输出的记录是 26.6.2；两者不能合并为「J604 已通过 Linux 成功上传 PRC」，更不能外推为 BCAL 已开放。该实现的价值在于提供了相邻类型的正常启动加载正对照，缩小后续只读核查的版本和阶段。未尝试替换块、修改启动或写设备。

### 12 月 19 日 12:20（北京时间）｜启动 PRC 正对照还受 H17 模板编译条件限制

补查 [iomfb_template_start 的调用点](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/iomfb_template.c#L6264)（blob `5b41f2420880183245ab9c3fe99337da61db33a8`）：启动上传分支不仅检查运行态，调用本身还包在 `DCP_FW_H17(DCP_FW_VER) && DCP_FW_VER >= DCP_FW_VERSION(27, 0, 0)` 预处理条件下。这说明它是受编译时模板约束的启动路径，不是将 H16/T8132 的固件版本号换到 27 就能据此认定 PRC 可提交。已确认 J604 的公开回报和 Aurora 的 PRC 实现应作为两份独立证据；追查优先回到 `iomfb_m4.c` 及正常厂商加载日志。未改设备。

### 12 月 19 日 12:30（北京时间）｜正常启动日志只做一次分级判别

Mac 重连后，优先检查本次启动时间到现在是否覆盖最早的显示日志。此前只查过普通运行期的狭窄窗口，不拿它替代正常启动。先只数 `IOMFB_FDR_Loader` 及内核显示日志白名单词；需要人工确认时在本机看必要片段，只记录时间、阶段和结果，不上传原始日志、序列号、路径中的设备标识或块内容。无适当访问权限就记未观察，不提权、不手工启动加载器、不重启、不唤醒内屏换状态。

| 可见记录 | 可下判断 |
| --- | --- |
| launchd 触发或加载器启动 | 系统尝试启动校准流程；不知道是否有分区表。 |
| 加载器明确识别 BCAL 或报告其提交结果 | 能区分解析、提交失败或返回成功；仅提交成功不能证明已经点亮时生效。 |
| DCP 按该类型校验接受或拒绝 | 能证明该类型到达固件；即便接受，也不能证明光学差异由它造成。 |
| 只见 ADCL、PRC、全屏亮度和普通色域，或没有精确命中 | 不能判定 BCAL 已加载或未加载。停止重复扩大泛日志检索。 |

这轮 Mac 离线，尚未取得上述任一级新记录。
