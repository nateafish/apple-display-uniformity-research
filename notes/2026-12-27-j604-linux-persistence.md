# J604 在 Linux 下保存和重用 S3～S6 清零设置

2026 年 12 月 27 日 · 14 英寸 M4 MacBook Pro（J604 / T8132）· Aurora Arch Linux 7.4.0-aurora22 · 内屏 DCP 27.2（26B123）

**只改 Linux 的 `adcl.bin`，原版驱动不会把清零后的 BCAL 送给显示协处理器。** Linux 可以单独保存实验设置。要让设置在下一次 Linux 启动时生效，还需要有程序在合适的屏幕电源状态下重新交付。现有 [V3 实测](2026-12-27-j604-bcal-received.md)只确认一次关屏后、开屏前的 BCAL 接收。初次亮屏、整机睡眠和独立启动 macOS 都要另行判断。

## 原版驱动从完整校准文件中取出什么

[Arch 打包记录](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/linux-aurora/PKGBUILD#L8-L18)把这个发行版固定到 Linux [de3d42b](https://github.com/aurora-silicon/linux/commit/de3d42b76e4f3aaf6b47159955504a79853859b9)，[打包时检查提交和版本](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/linux-aurora/PKGBUILD#L72-L77)。这定位了原版源码。V3 用了本地改过的驱动。与[前次研究](2026-12-27-j604-calibration-tracks.md)引用的 `10c4709` 逐文件比较，PRC 解析器的 C 文件和头文件相同，`dcp.c`、`iomfb.c` 及其模板有差异。以下行号均按发行版源码。

| 时间 | 原版内屏驱动的行为 |
| --- | --- |
| [绑定内屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L10306-L10313) | 在支持 PRC 的 v27 路径上，向内核请求 [`apple/display/adcl.bin`](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6205-L6272)。解析后释放文件引用，在驱动内存中保留刷新补偿 PRC。已有解析结果时直接返回。 |
| 启动时文件还没出现 | 系统进入 `SYSTEM_RUNNING` 后，[画面提交](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L9767-L9778)可以触发[后台读取](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6274-L6313)。若一直找不到文件，首次后台尝试后最多再等 1、2、4、8、16、32、64 秒各试一次。127 秒是排定的额外等待总和，起点取决于画面提交。解析报错会标记已检查，不能指望随后替换文件自动纠正。 |
| 交付 PRC | 解析器[扫描各节](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-prc-cal.c#L253-L306)，只用 ` PRC` 生成[配置和查找表请求](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-prc-cal.c#L398-L423)。[块号为 5 和 3](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-prc-cal.h#L7-L8)。[启动链](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6320-L6383)与[后续补传](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6333-L6396)都调用这组函数，没有从文件发出 BCAL 块 47。 |

完整文件里只改 BCAL 不会改变这组 PRC 请求。反过来，用 V3 的 24,448 字节小包覆盖原件会丢掉另 74 条记录。没有 PRC 时，解析器返回 `-ENOENT`，驱动可能停用刷新补偿。两种替换都不适合作为持久化方案。

[安装归档的逐字节比较](2026-12-27-j604-calibration-tracks.md)已经确认，V3 后归档和 macOS 工厂缓存里仍是原表。该结果描述两个存储副本。显示控制器正在使用的样本、下一次启动读取的文件和实际出光要分别核对。
