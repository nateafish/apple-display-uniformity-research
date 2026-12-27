# J604 在 Linux 下保存和重用 S3～S6 清零设置

2026 年 12 月 27 日 · 14 英寸 M4 MacBook Pro（J604 / T8132）· Aurora Arch Linux 7.4.0-aurora22 · 内屏 DCP 27.2（26B123）

**只改 Linux 的 `adcl.bin`，原版驱动不会把清零后的 BCAL 送给显示协处理器。** Linux 可以单独保存实验设置。要让设置在下一次 Linux 启动时生效，还需要有程序在合适的屏幕电源状态下重新交付。现有 [V3 实测](2026-12-27-j604-bcal-received.md)只确认一次关屏后、开屏前的 BCAL 接收。

**目前不建议自动重送。** 保留 Linux 本地设置、在下一次合适的开屏前按需重建内存副本，是最接近目标的实验方案。V3 的重读还出现了 260 条 LUS 失败，并改变了统计输入。其他校准是否完整、动态局部调光是否正常，都还没有实测确认。原生 macOS 独立开机有自己的显示初始化过程，不能依靠 Linux 留下的临时状态。Apple 支持持久色彩校准，未找到自定义逐区 BCAL 的官方流程。

[原版文件来源](#启动时实际从哪里取文件) · [睡眠与重启](#关屏睡眠和重启的区别) · [LUS 报错](#260-条-lus-失败与同版板级校准) · [原生 macOS](#独立启动-macos-时谁提供校准) · [可撤销的实验](#保留原厂表的-linux-实验)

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

下次进入原版 Linux 时，可先只读检查 `/sys/module/firmware_class/parameters/path`。若指向上述默认目录且存在未压缩文件，可在仓库根目录运行下列检查。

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

## 260 条 LUS 失败与同版板级校准

**先查原样重送对其他校准的影响。** [V3](2026-12-27-j604-bcal-received.md)在 BCAL 成功之后记录两条 LUS 配置成功和 260 条查找表写入失败。本次在 26B123 找到一组与这两个数字均吻合的公开输入，并确认配置成功的路径会清空接收端对应组的行存储。不能把随后的失败当成无害的重复提示。

### 两组各 130 行，组内没有重号

[同版公开恢复包](https://updates.cdn-apple.com/2026FallFCS/c9671975-52db-4fb5-9af2-00217169ba8d/UniversalMac_27.2_26B123_Restore.ipsw)中，J604 有两份构建清单项引用 `Firmware/displaycalibration/J604-dven.im4p`，两份 SHA-384 均匹配。该板级资产有 1 条 BLAH、260 条 BLSP、1 条 BLTS，无 BCAL。它与本机逐屏 ADCL 是不同输入。逐屏原件和 V3 单条包均不含 BLSP。

[复核程序](../experiments/j604_linux_lus_check.py)依据同版 T8132 DCP 解析器的字段顺序，重建组号和三项索引。在隔离内存中只运行原映像的索引换算函数，给定对应维度和已分配表的假设。组 0 与组 2 各有 90 + 40 条。每组正好覆盖 0 至 129，各一次。用一条已有键替代同组另一条键的离线反例，检查能检出缺号或重号。

这排除了这份公开表在上述条件下自身索引重复的解释。实机没有记录重读时的板级输入身份、分组状态或每个目标槽。不能将日志和公开记录逐行配对。260 是失败消息数，不是 2,016 个物理分区中故障分区的数量。

### 配置成功后，旧行可能已被清空

以下偏移以 26B123 公开 T8132 DCP 去掉 4 KiB 头后为零点。只核对静态分支及上述索引运算，未执行配置、收发或写表函数。

| 位置 | 与实机结果的关系 |
| --- | --- |
| `0x1b5814 → 0x1b826c → 0x1b52e8` | BLSP 登记到解析器 `+0x1768` 的分组链表。插入阶段拒绝重复三元键时会报另一条错误。 |
| `0x1b5e68`、`0x1c63b0–0x1c63c4` | 把键换算成下标。满足发送条件时先遍历非空组给块 55 发配置，再由块 54 逐行发送。行失败后仍可继续下一条。正常收尾 `0x1c52fc–0x1c532c` 释放链表，不能直接认定上次解析留下了 260 行。 |
| 块 55，`0x2cb790 → 0x2d23d0` | 配置通过检查后，`0x2d2578` 在原组已有分配时释放它并重置组状态。`0x2d24d4 → 0x2d25ec` 重新准备行存储，`0x2d24fc–0x2d2514` 清空各行及已填标记。配置回执无法说明新行已齐，也无法证明硬件正在用空表。 |
| 块 54，`0x2cb6c8 → 0x2d2d3c` | `0x2c6050` 计算位置。查找无效、整组完成标志已置位、行存储指针为空、目标行已填，都可到达 `0x2d2de8` 的同一错误分支。正常填行后才更新该行和整组完成标记。仅凭这句话不能区分四种原因。 |

两条成功与 260 条失败的组合值得单独复现。优先确定哪次调用提供了 BLSP、配置与行是否落在同一组和同一实例、报错之后是否有其他成功重载。若无法确认，保留其他校准这一要求就没有通过验证。即使把原样 BCAL 再送回去，也不能据此宣告 LUS 已恢复。

在已配好项目环境的 Mac 上，下面的命令只按范围读取 Apple 公开包的清单和相关成员，在内存中核验。已有同版公开文件时可改用 `--files` 依次指定带头的解压 DCP 与 J604 板级 IM4P，完全离线复核。

```sh
.venv/bin/python -B experiments/j604_linux_lus_check.py --apple
```

## 独立启动 macOS 时谁提供校准

[Apple 启动说明](https://support.apple.com/zh-cn/guide/security/secac71d5623/web)写明，底层引导载入程序会为显示控制器载入与系统配对的固件。本机原生 27.4（26D5036l）的[冷启动路径](../evidence/local/2026-12-26-bcal/bcal-boot-order.md)在新建背光模块时清除 BCAL 有效位，设模式前可通过资源 7 交付本屏原表。没有发现这条路径读取 Aurora 的固件目录或 V3 的内存副本。

[三次原生接管](2026-12-27-j604-native-reload.md)都出现内屏已启用、再次请求启用的 1→1 记录。用户态加载器报告 PRC 成功，没看到 BCAL 结果。此时 macOS 接手的是**本轮 iBoot** 已启动的显示。即使用户态完全跳过了 BCAL，原表也可能早已在本轮启动中交付。[同一对象在熄屏后可以复用已有表](../evidence/local/2026-12-26-bcal/bcal-lifetimes.md)，这解释不了上一轮 Linux 的表如何在新对象中恢复。

**实用判断是按不保留来设计。** 现有证据没有确认 Linux 的 B 能沿用到下一次独立原生启动，也没有逐字读回证明每种重启都已恢复 A。验证时应把暖重启与完全关机后开机分开，分别比较前一轮 Linux 为 A 或 B、后一轮 macOS 都不发送实验表的情况。取样时点至少覆盖原生接管、原厂加载器结束、第一次熄屏恢复。只有有效表读回或可核对的采用记录持续指向 B，才能称为跨系统保留。只有照片差异时，结论限于观测到的亮度分布。

另有一项可能跨系统保留的设置。[Arch 镜像软件清单](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/scripts/build-image#L112-L115)包含 [aurora-panel-nits](https://github.com/aurora-silicon/aurora-bless/blob/d395240bc16a6ca38567036e0f5ad2829763c6e8/aurora-panel-nits/README.md#L1-L26)，它可保存整屏亮度标量。未核实本机服务是否运行。比较时要配平实测亮度，记录自动亮度和色彩预置，再看左右镜像区域的亮度比。

## 官方校准能保存什么

- Apple [明确说明校准数据保存在显示器上](https://support.apple.com/zh-cn/guide/mac-help/mhlp275mr4b19/27/mac/27)。[完全校准](https://support.apple.com/zh-cn/guide/mac-help/mchl628f5edf/27/mac/27)适用于这代 MacBook Pro，测量并调整白点、原色、亮度和伽玛响应。[视觉微调的网格](https://support.apple.com/zh-cn/guide/mac-help/mchl10fa8d02/27/mac/27)供选择白点颜色。
- [自定义参考模式](https://support.apple.com/zh-cn/guide/mac-help/mchl50ecf3c4/27/mac/27)可以设置局部调暗。关闭它会失去本实验要求保留的动态响应。导入参考模式的文件选项没有列出 BCAL 分区样本。
- [维修助理](https://support.apple.com/zh-cn/123128)支持在符合条件的 2024 年 MacBook Pro 显示屏维修后从 Apple 取校准信息。没有用户指定每区四个偏移的步骤。[本机两个已签名程序](2026-12-27-j604-calibration-tracks.md)的权限也无法说明用户能选择块 47 或永久保存自制分区表。

[本机内屏编码器的独立检查](2026-12-27-j604-full-calibration.md)还给出了直接依据。在 26D5036l 的 J604 对应分支中，用户校准容器是 ADCL v5，已识别的记录为 UPCl、PRC 和 AFTG，未见 BCAL。这里的用户校准与 Linux 取用的出厂 ADCL v3 要分开。即使退出校准能触发原厂表重载，也没有提供自定义逐区输入。

## 保留原厂表的 Linux 实验

**保留原版默认启动方式。下一项最值得验证的是原样重送本身会不会改变 LUS 和出光。** 下表是后续获准实机实验的顺序，本轮没有发送任何表。每组都采用相同的关屏、等待和重新点亮过程，匹配驱动、固件、内屏、亮度、画面与曝光。先在独立的同条件初始状态比较 N 与 A，避免前一次重读影响下一次基线。只有原样路径不影响其他校准并能核实恢复，才考虑同一会话内的 A → B → A′。

| 条件 | 应观察到什么 |
| --- | --- |
| N，关屏再开，不重送 | 记录正常 PRC、LUS、开屏时序、白场、中灰场和黑底亮块换边的重复波动。 |
| A，原样重送 | 与 V3 使用相同通道、封装、长度和时机，唯一的 BCAL 保持原值。对比 N。若复现 LUS 失败，说明无需清零也会发生错误。若 A 改变出光，先分离重读的影响。此前属性被拦下的试验没有完成这一步。 |
| B，仅 S3～S6 偏移归零 | 与 A 对照。若仅 B 出错，应另查输入或前序状态的差异。任何新增的 LUS 失败、其他校准缺失或动态调光异常都暂停自动应用。 |
| A′，恢复原样 | 重新核对硬件有效表、PRC、LUS 完成状态、光学结果和调光。既要回到 A，也要与 N 的重复波动相容。停用实验设置只会阻止将来再送，不能撤销已发生的变化。 |

**保留项。** 保持 2,016 区的 S1/S2、全部轴字段和工作点、满量程码 20646、原始 PRC、PSFM、PSFA、板级校准及其他处理不变。只允许 8,064 个 S3～S6 偏移样本归零，对应打包后的 4,032 个有效字。不能用整块失效、回退到 13860、删轴或停用局部调光来代替。[已有两版的离线 A → B → A](2026-12-27-j604-aura-guest.md)验证了打包输出可恢复。直接给 BCAL 换样本还会影响统计换算。若要隔离纯偏移效果，需保留统计输入和固定系数。[只改打包输出](../evidence/local/2026-12-21-bcal/pza-output-filter.md)在另一构建的模拟器中保留了原统计，未找到能在本机原版接口上这样做的选项。

**每次启动和恢复。** 若以后能满足保留项，Linux 只持久保存默认关闭的实验选择和原表匹配条件。原表、版本或面板不符就跳过。每次从匹配的完整原件在内存中生成副本。以显示会话和实际关屏回调为准，等待校准输入、PRC 与接收端就绪，在下一次开屏前最多尝试一次。已点亮、暗唤醒、回执不清、超时或无法确认关屏时不重试。[活动态拒收可能先清有效位](../evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)。先在无重送的对照中核实哪些电源转换会丢失 B。已确认能沿用 B 的路径不再重送，无法区分的路径保持关闭。原表重送同样需要合适的时机。

**验收。** 分开记录不同 Linux 启动、纯 DPMS、`s2idle`、真实深睡和暗唤醒后的首次亮屏。对每类实际支持的路径重复观察，区分无重送仍保持、重送后恢复、恢复到原表和无法判断。要声称自动应用，需确认本次 BCAL 单项回执和目标表在相应可见帧之前生效，之后无覆盖。没有重送但仍保持时，另记沿用。固定相机位置、曝光和白平衡，比较刘海下方和下部对照区的左右亮差。黑底亮块换边时，记录两侧暗区及光晕的跟随变化，不能只看 `blm_en 1`。硬件采用与逐区峰值电流、PWM 沿用[项目实机判据](../evidence/local/2026-12-24-bcal/roundtrip-protocol.md)。这些读数、LUS 完整恢复与唤醒首帧都还缺实测。
