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

## 启动时实际从哪里取文件

[安装器](https://github.com/aurora-silicon/aurora-installer/blob/70d6a0801fcb763a92a191cf7e7c3cc7543502a0/macOS/Sources/AuroraFirmware/FirmwarePackage.swift#L57-L83)用同一批输入生成 tar、cpio 和清单，[发布到 EFI 系统分区（ESP）](https://github.com/aurora-silicon/aurora-installer/blob/70d6a0801fcb763a92a191cf7e7c3cc7543502a0/macOS/Sources/AuroraAppleInstaller/NativeVendorFirmware.swift#L639-L649)。[恢复资料](https://github.com/aurora-silicon/aurora-installer/blob/70d6a0801fcb763a92a191cf7e7c3cc7543502a0/macOS/Recovery/README.md#L148)再从该分区留存一份。之前核过的是恢复资料里的 tar。它可以说明制作时的内容，无法追踪后来替换的文件。

查阅[发行内核包](https://github.com/aurora-silicon/linux/releases/tag/dist-release-7.4.0-aurora22)时，归档 SHA-256 与[发行清单](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/sources.json#L1-L11)一致，包内的版本与提交也匹配。配置是 `CONFIG_DRM_APPLE=m`、`CONFIG_EXTRA_FIRMWARE=""`、`CONFIG_FW_CACHE=y`。配套脚本按 Arch 仓库快照 `0f71052` 核对，未核对本机已安装的各个用户态包版本。

1. [早期显示服务](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-boot/aurora-early-kms.service#L1-L11)和[固件服务](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-firmware/aurora-vendor-firmware.service#L1-L10)都在设备管理服务启动后运行，两者之间没有固定的先后次序。显示服务[只排队，不等显示驱动完成](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-boot/aurora-early-kms#L1-L14)。这能解释为何在驱动第一次尝试时文件可能还不可用。
2. 默认[加载脚本](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-firmware/load-vendor-firmware#L16-L120)从 ESP 取 `vendorfw/firmware.cpio`，有启动摘要约束时先核对归档。解包后把固件搜索目录设为 `/run/aurora-firmware/vendorfw`。[根文件系统就绪后](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-firmware/aurora-peripherals.service#L1-L12)还会运行同一脚本，有非空清单就复用。改动这个临时目录里的文件不能跨重启保留。
3. 同后缀的磁盘文件中，[自定义目录优先于常规目录](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/base/firmware_loader/main.c#L470-L488)。[无后缀文件查找失败后才尝试压缩格式](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/base/firmware_loader/main.c#L864-L890)。若早期已从另一位置成功解析，后来搜索路径改变也不会自动更新驱动内的 PRC。

下次进入原版 Linux 时，可先只读检查 `/sys/module/firmware_class/parameters/path`。若指向上述默认目录且存在未压缩文件，在仓库根目录执行：

```sh
python3 -B experiments/j604_adcl_audit.py /run/aurora-firmware/vendorfw/apple/display/adcl.bin
```

这只能查到当前候选副本。要确认驱动当时实际采用哪份输入，需在同次启动按时间关联成功请求、解析及比对结果。若有多份完全相同的输入，单凭内容无法分辨来源路径。睡眠准备阶段[内核还可预取](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/base/firmware_loader/main.c#L1608-L1621)[先前登记的固件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/base/firmware_loader/main.c#L1545-L1575)。观察到一次文件读取时，先核对请求来自内核缓存还是显示驱动。

## 关屏、睡眠和重启的区别

J604 的[内屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/arch/arm64/boot/dts/apple/t8132-j604.dts#L85-L99)与[显示供电描述](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/arch/arm64/boot/dts/apple/t8132-dcp.dtsi#L70-L101)对应 T8132。[26B123 路径](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L9289-L9301)接手 iBoot 已点亮的显示会话。[驱动声明支持关停 DCP](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11524-L11546)，实际还要通过[设备树检查](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L630-L652)。另核对同版驱动目录及 `epic/` 下 235 个 C 文件和头文件。`adcl.bin` 只在 `iomfb.c` 命中。可见[未匹配的 Expert 服务名](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/afk.c#L2298-L2313)，未找到 V3 的 BCAL 属性重送实现。

| 事件 | 该版本可能执行的操作 | 对清零表的含义 |
| --- | --- | --- |
| 重新启动 Linux | 新的驱动实例重新请求文件。PRC 早到可在启动链处理，晚到可在运行中补传。[PRC 的条件](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L2625-L2639)包含 Mini-LED 内屏及对应[方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L452-L461)。 | 文件即使还在，也没有自动交付 BCAL 的原版路径。V3 需要关屏后再点亮，不覆盖 iBoot 画面或首次登录前的全部画面。 |
| 普通熄屏再亮、`s2idle` | [允许按显示电源管理（DPMS）关停](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16257-L16276)时，两者都可能停 DCP。[关停被拒或推迟](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16391-L16441)时分支不同。正常[热重启](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15294-L15305)会清 PRC 上传状态，保留已解析的主机副本。 | 黑屏本身不能标记新会话。要区分固件仍在运行和固件重启。PRC 标记不能说明 BCAL 是否还在。 |
| 由固件执行的整机深睡 | [挂起](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L17564-L17585)与[恢复](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15561-L15606)另有入口。从亮屏恢复时，可在[开屏前补传缓存的 PRC](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15362-L15390)。睡前已熄屏时，可能[只预启动固件，也可能提前亮屏](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16569-L16615)。暗唤醒可以保持熄屏。 | 只在登录、唤醒脚本或下一次 DPMS 开屏时处理，可能错过第一帧。若已提前点亮，[后续开屏直接返回](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16490-L16515)。不可把每个唤醒通知都当成发送时机。 |

[上游讨论 #7536](https://github.com/aurora-silicon/linux/pull/7536)报告的是 J616C / T6041 的 PRC。本机 T8132 对应的原版源码已在 `dcp_s2r_display_on` 和 [`dcp_s2r_light_running`](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16444-L16457)检查缓存并按需尝试补传。调用也可能失败。日志里的 72 张 PRC 查找表只描述刷新补偿。现有记录没有把这次 V3 成功扩展到第二次唤醒。

## 原样与清零输入产生了相同的 73 个 PRC 请求

[离线对照](../experiments/j604_linux_prc_check.py)核对发行版三个源文件的 SHA-256 后，编译原版 PRC 解析器、请求组包函数和[请求结构](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp-internal.h#L2598-L2617)。内核内存分配、位图等基础函数由本地测试程序代替。测试程序不加载驱动，不访问设备。

两轮分别使用全合成 BCAL 和本机已有的 A、B 小包。每轮先逐字节检查前缀、轴、S1/S2 和尾部填充一致，确认 A 有非零偏移、B 的 8,064 项偏移全零。再给 A、B 配上完全相同的 72 条合成 PRC 和两个占位节，按 A → B → A 依次送入解析器。这样可固定刷新补偿输入，无需重读任何工厂记录。测试容器只供本次解析，不能作校准文件。

| 检查 | 两轮结果 |
| --- | --- |
| 逐一比较每个 4,204 字节的请求 | 块 5 一次，块 3 共 72 次，三组的 306,892 字节完全相同。没有 BCAL 请求 |
| 仅将第 36 张合成 PRC 表的一个样本翻转一位 | 只有第 36 张表对应请求中的一个字节改变 |
| 分别只给 A 或 B 最小封装 | 均返回 `-ENOENT`，没有生成 PRC 请求 |

复核需要小端 64 位环境、Python 3 和 Clang。已有发行版源码时，将 `drivers/gpu/drm/apple` 目录传给脚本即可。也可只取公开的三个源文件，之后完全离线运行。

```sh
src=$(mktemp -d)
base=https://raw.githubusercontent.com/aurora-silicon/linux/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple
for name in dcp-prc-cal.c dcp-prc-cal.h dcp-internal.h
do
  curl -fsSL "$base/$name" -o "$src/$name"
done
python3 -B experiments/j604_linux_prc_check.py "$src"
```

默认只运行合成对照。在本机已有小包的情况下，可追加 `--pair` 和保存 A、B 的那个私有目录，文件名沿用[原有配对工具](../experiments/j604_bcal_pair.py)。测试只输出检查结果。它比较了原版驱动会构造的 PRC 请求，不测 DCP 的接收、缓存、出光或睡眠恢复。
