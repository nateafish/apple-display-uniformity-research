# Amlogic TCON 对照：校正表选择可随显示状态变化

2026-12-20 17:10 北京时间。只读源码，未访问设备。证据到达「在公开驱动确认正常选择机制」，没有目标 M4 接口或面板生效证据。

1. [旧 Android TV 启动加载器](https://android.googlesource.com/platform/external/u-boot/+/refs/heads/android-tv-s-beta3/common/ini/model.c#1730)有 `handle_tcon_demura_set` 和 `handle_tcon_demura_lut` 两条路径，从当前型号配置指定的两个不同文件读取。每项有分开的长度及缓冲封装。这里只确认**厂商正常文件→载荷**，没看到逐台工厂生成流程、RGB 顺序或内部 x/y 编码。
2. [公开发行内核固定版本 16508865](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#1344)的旧格式 TL1/TM2 分支中，设置或表未成功读取时走停用 Demura 分支，ACC 另载。它不是看到文件或通过统一初始化就等价于校正启用。该内核公开版本与前述启动加载器分支分别佐证，不能拼成同一设备的启动实测。
3. [同一内核的类型与条件](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/include/linux/amlogic/media/vout/lcd/lcd_tcon_data.h#21)将 `DEMURA_SET`、`DEMURA_LUT`、ACC 等拆为不同类型。对启用多表的新版格式，[正常选择器](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#815)按刷新率区间、背光档位或 PWM 占空比区间匹配；[纵向刷新中断](https://nest-open-source.googlesource.com/manifest_repos/kernel/+/1650886512330522da41d487bb2ce75fd5da5ec8/drivers/amlogic/media/vout/lcd/lcd_tcon.c#922)可挑选另一块，调用正常解析后成功才记录选中的 ID。这是**整个已配置数据块的条件选择**，不是按像素灰阶对 LUT 插值。没有找到某出货面板在此分支实际提供多套 Demura 数据的证据；不能把通用匹配器说成 TL1/M4 正在切换校准表。
4. 对 Mac 的价值：采集默认应固定刷新/参考模式与面板亮度，灰阶曲线比较才有可解释性；不应把跨模式幅度差自动归给灰阶轴、BCAL 或 DUCl。若未来量产证据出现，区分「坐标相同、整表换了」与「一张表含灰阶轴」；后者不是观察到靠近某个亮度阈值就能证明。已有 LX-01/LX-02 无需加新权限或重复实机任务。

下一轮离开 Amlogic 比较，优先找 M4 读侧的**正常显示模式变更后是否重新选择均匀度对象**；若没有新证据，转回 WindowServer 可调用的目标背景处理。