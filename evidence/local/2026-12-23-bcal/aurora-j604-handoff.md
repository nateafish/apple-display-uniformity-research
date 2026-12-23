# Aurora 接管 J604 内屏时的 DCP 和背光状态

目标是检查 Aurora 是否让 J604 进入默认背光分支，同时保留局部调光。本轮只读公开源码。版本取自 [J604 贡献者报告](https://github.com/aurora-silicon/linux/issues/1704)，内核提交为 `673f61842546c232b904baca0782ace794ad0838`，配对固件报告为 26.6.2，内屏出图为 3024×1964、120 Hz。报告未固定引导器提交。本机未切换系统。

## 接管已有 DCP，重新建立显示会话

T8132 的内屏匹配项使用 M4 固件路径。内核探测直接调用 `iomfb_m4_init`，绑定时调用 `iomfb_m4_start`。J604 有独立的面板尺寸、时序和交换参数，源码注明固件 ABI 沿用同组机型为实现假设。 [探测](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/dcp.c#L6559-L6580) · [绑定](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/dcp.c#L5698-L5710) · [J604 参数](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/dcp-m4-profile.h#L82-L105)

`dcp_m4_adopt` 要求 DCP 已经处于 RUN 状态。它唤醒现有 RTKit，分配新的主机 RPC 缓冲，启动端点 `0x37`，再发送 INIT 等待 READY。之后 `dcp_m4_startup` 建立显示运行状态，发送 `A401` 并按 J604 参数打开显示会话。这里的 INIT 属于主机端点握手。对这次正常接管而言，DCP 固件在握手之前已经运行。 [接管和握手](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L464-L546) · [会话建立](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2356-L2423) · [启动顺序](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2796-L2841)

随后驱动提交背景、请求显示供电并开始首次扫描输出。主机背光接口的配置由 `iomfb_m4_configure_backlight` 完成，亮度更新可把当前帧和一个 `present.nits` 整屏亮度标量再提交给固件。前一份记录所引 `iomfb_template.c` 的 `bl_value` 交换属于通用驱动。 [供电和首帧](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2854-L2892) · [背光接口](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L5337-L5377) · [亮度提交](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L3295-L3310)

## 13860 和局部调光仍缺固件侧证据

复核时在上述固定提交的 `dcp.c` 选取 M4 探测及调用，在 `iomfb_m4.c` 顺序读接管、开会话、供电和亮度提交。对 `iomfb_m4.c` 搜索 `ADCL|BCAL|13860|20646|0x6b42c4|local dimming` 未见对应状态。上述调用中未看到主机提交或清除逐屏 BCAL 的操作。DCP 继续运行只确定接管方式，无法推定其中的 BCAL 是否已加载、是否仍有效，也无法确定开会话或首次供电时走了哪条固件配置分支。

这份外部出图报告覆盖了面板时序和主机接管。用作 BCAL 默认路径的正对照，还需要同版 DCP 在接管前后的块 47 状态或 `13860`／`20646` 读回，以及独立的局部调光状态证据。与本机 [BCAL 有效位记录](bcal-validity-default.md) 对照时，需保留固件版本差异。此次没有得到可核对唤醒和原表恢复的切换入口。
