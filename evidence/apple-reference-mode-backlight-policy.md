# Apple 公开可选的二维背光策略，不是可写分区校准

22:10（北京时间）。对照 Apple [自定义参考模式](https://support.apple.com/en-bw/guide/mac-help/mchl50ecf3c4/mac)、[支持文档中的自定义入口](https://support.apple.com/en-ca/108321)及 [Pro Display XDR 开发者讲解](https://developer.apple.com/videos/play/tech-talks/10023/)。

这份指南列出的参考模式总体可用设备包括 2021 年起的 14/16 英寸 MacBook Pro，但是下面的 **Backlight Optimization** 条目另限定为 **Pro Display XDR** 外屏。Apple 区分默认压低光晕与优先保留暗底小物体颜色。这是官方公开的**空间行为策略选择**：不同的内容位置关系会影响输出政策，但用户并不提供逐区增益坐标或任意矩阵。也不要把同表中只针对 Studio Display XDR 的显示优化（时延/时序）混成同一个控制。

同页有 “Enable Local dimming” 字样，但该行描述只说接收 HDR，与上一行文字重复；不能单凭这份表判断 J604 当前版本是否有逐机可用的关闭按钮，更不能据名字说它只关闭 BCAL。支持文档与开发者讲解支持参考模式影响色域/白点/亮度/传递函数；切换整套模式不是隔离空间补偿的证据。此前 [M4 正常诊断](local/2026-12-20-bcal/pza-order.md)继续以固定模式的窗层级和镜像对照为准。

**判断**：研究上将外屏选项加入“公开的局部调光策略”对照，不再把参考模式当成 M4 自定义分区表候选。若将来能看到 M4 自身的原位正常策略切换，最多可测软件/光学是否依赖该策略，不直接归因 BCAL。未试切模式、不操作设备、无新本机任务。

### 07:10 更正：macOS 27 官方帮助明确把局部调暗与 HDR 分列

此前使用未钉版本的英文链接，看到“Local dimming”行重复 HDR 描述，因而把语义记为待核。现按版本对照：[macOS 26 中文版](https://support.apple.com/zh-cn/guide/mac-help/mchl50ecf3c4/26/mac/26)仍在“启用局部调暗”行重复 HDR 文案；[macOS 27 中文版](https://support.apple.com/zh-cn/guide/mac-help/mchl50ecf3c4/27/mac/27)将“打开局部调暗”说明为调整特定背光区域亮度。[macOS 27 英文版](https://support.apple.com/guide/mac-help/create-custom-reference-modes-mchl50ecf3c4/27/mac/27)也用同一个空间含义，而且 HDR 单列。两种版本语言的差异解释了此前的文档歧义。

这推进到**存在与 HDR 区分的正常系统设置文档**，不是已确认 Nathan 的 Mac16,1 在 27.4 当前预设显示且允许改这个复选框；页面覆盖不同内外屏，未逐机型列出该选项的条件。也不能仅据开关名称判定关闭后仍保留哪些原厂固定补偿。若之后用户主动希望验证，可先只读核对本机预设面板，改变设置仍需另行授权；先不执行、不新建或切换预设，不将整套局部调暗控制叫作 BCAL 独立停用。
