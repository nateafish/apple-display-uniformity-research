# Amlogic TCON 对照：校正表选择可随显示状态变化

2026-12-20 17:10 北京时间。只读源码，未访问设备。证据到达「在公开驱动确认正常选择机制」，没有目标 M4 接口或面板生效证据。

1. [旧 Android TV 启动加载器](https://android.googlesource.com/platform/external/u-boot/+/refs/heads/android-tv-s-beta3/common/ini/model.c#1730)有 `handle_tcon_demura_set` 和 `handle_tcon_demura_lut` 两条路径，从当前型号配置指定的两个不同文件读取。每项有分开的长度及缓冲封装。这里只确认**厂商正常文件→载荷**，没看到逐台工厂生成流程、RGB 顺序或内部 x/y 编码。
2. [公开发行内核固定版本 16508865](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#1344)的旧格式 TL1/TM2 分支中，设置或表未成功读取时走停用 Demura 分支，ACC 另载。它不是看到文件或通过统一初始化就等价于校正启用。该内核公开版本与前述启动加载器分支分别佐证，不能拼成同一设备的启动实测。
3. [同一内核的类型与条件](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/include/linux/amlogic/media/vout/lcd/lcd_tcon_data.h#21)将 `DEMURA_SET`、`DEMURA_LUT`、ACC 等拆为不同类型。对启用多表的新版格式，[正常选择器](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#815)按刷新率区间、背光档位或 PWM 占空比区间匹配；[纵向刷新中断](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#922)可挑选另一块，调用正常解析后成功才记录选中的 ID。这是**整个已配置数据块的条件选择**，不是按像素灰阶对 LUT 插值。没有找到某出货面板在此分支实际提供多套 Demura 数据的证据；不能把通用匹配器说成 TL1/M4 正在切换校准表。
4. 对 Mac 的价值：采集默认应固定刷新/参考模式与面板亮度，灰阶曲线比较才有可解释性；不应把跨模式幅度差自动归给灰阶轴、BCAL 或 DUCl。若未来量产证据出现，区分「坐标相同、整表换了」与「一张表含灰阶轴」；后者不是观察到靠近某个亮度阈值就能证明。已有 LX-01/LX-02 无需加新权限或重复实机任务。

下一轮离开 Amlogic 比较，优先找 M4 读侧的**正常显示模式变更后是否重新选择均匀度对象**；若没有新证据，转回 WindowServer 可调用的目标背景处理。

## 17:20｜Mac 正常显示配置变化能观测到哪一层

- [Quartz 重配置回调](https://developer.apple.com/documentation/coregraphics/cgdisplayreconfigurationcallback)的开始通知会向每个在线屏发送，不能用它确定是哪块屏或哪项配置变了；结束通知才带具体变化类别，此时查询到的报告状态已更新。应以目标内屏的完成状态为软件时间基准，不用任何开始通知倒推 DCP 装载。
- [CGDisplayMode](https://developer.apple.com/documentation/coregraphics/cgdisplaymode?language=o_8)的尺寸、像素尺寸、刷新率与模式 ID 是不同字段；[Quartz 屏幕信息](https://developer.apple.com/library/archive/documentation/GraphicsImaging/Conceptual/QuartzDisplayServicesConceptual/Articles/DisplayInfo.html)还区分可绘制像素与物理毫米尺寸。[AppKit safeAreaInsets](https://developer.apple.com/documentation/appkit/nsscreen/safeareainsets?changes=__10_1&language=objc)描述内容不会被遮住的范围，不是 DUCl 节点坐标。比较已有日志时不能用其中一种替代全部。
- [CADisplayLink](https://developer.apple.com/documentation/quartzcore/cadisplaylink)的 `targetTimestamp-timestamp` 给调度帧时间，但应用可以请求低于最高刷新率的更新；16.67 ms 不能单独区分面板 60 Hz 与应用在 120 Hz 条件下每两周期更新。历史 [CVDisplayLink 的实际输出周期](https://developer.apple.com/documentation/corevideo/cvdisplaylinkgetactualoutputvideorefreshperiod%28_%3A%29)是独立定义，但已弃用，零值是不可用结果；即使可测也不会报告哪张空间表生效。
- 私库现有 DUCl 静态证据仍只连接两处正常重载与共同几何对象。没有一个能被命名为“完成一次刷新率变化后更换校正表”的调用。可用公开主机信息为既有对照标注时间与模式，不能拿它填补固件因果链；不为此扩大 LX-01/02，不主动切换设备模式。下一轮换回应用正常可配置的背景处理，优先找真实可调用的新证据。
