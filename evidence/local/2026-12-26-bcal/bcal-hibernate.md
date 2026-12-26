# 休眠恢复时谁请求原厂校准，哪些请求会重送 BCAL

J604 对内屏有一条明确的休眠恢复路径。显示管线重启时，主机驱动可以置 `IOMFBLaunchFDR=true` 并重新登记显示服务。这个请求能匹配加载器。**加载器要不要提交 BCAL，另看 `ADCLLoadAll`、来源编号和用户校准标志。普通的 `IOMFBLaunchFDR` 请求本身不使三项中任何一项成立。**

本机 26D5036l 的两个加载器切片均给 J604 列出来源 2、3、4。若选用这份预设，`ADCLLoadAll` 读取为假，且没有用户校准请求，主机的 BCAL 处理器会在调用块 47 之前返回成功。这个组合能解释[旧记录中的属性快照](../2026-12-20-bcal/README.md)，也说明缺少主机重复提交不意味着背光已切到 `13860`。[DCP 自己能在设模式前接收资源 7](bcal-boot-order.md)，[上电重装也能沿用已保存的有效位](lec-axis-consumer.md)。单独压掉主机重送对这两条路径都没有撤销作用。

## 休眠恢复和普通唤醒的分界

下文主机驱动地址均省略无滑动虚拟地址的 `0xfffffe0000000000`。本次只解读本机启动目录中的 kernelcache。`UnifiedPipeline2::is_waking_from_hibernate` 在 `0x9b2b25c–0x9b2b264` 用同一个 getter 的返回值与 2 比较。`IOMobileFramebufferAP::get_system_hibernate_state` 在 `0xae63394–434` 取电源管理根服务，按 `gIOHibernateStateKey` 读属性，要求 OSData 长度为 4 后才取其中的 32 位数。这里的 2 是休眠状态值，和调用者传给 `setPowerState` 的目标电源档位分别取得。

| 阶段 | 26D5036l 可核对的条件与动作 |
| --- | --- |
| 电源状态变化 | `UnifiedPipeline2::setPowerState` 在 `0x9b29510` 调 `preSetPowerState`。前置调用返回零、栈上标记的低位为零且基类调用返回零，才在 `0x9b29578` 调 `postSetPowerState`。Shim 在 `0x9b35f18/50/94` 有三条转入该实现的边。 |
| 停止服务 | 后置路径要求 IOService 参数非空且不同于 `this+0x8418` 保存的指针。`0x9b297c8–0x9b29804` 再查休眠状态为 1 才调用 `+0x5f8`。`UnifiedPipeline2::stop` 末端 `0x9b28c4c–c88` 转到 AP 基类。`0xae65310–32c` 调 `removeProperty("IOMFBLaunchFDR")`。这个调用只删除主机属性。 |
| 重新启动 | 前置路径在 `0x9b295b8–0x9b295d4` 对 IOService 参数做同样的检查，`0x9b2960c–648` 要求休眠状态为 2，才调 `+0x5f0`。在 `UnifiedPipeline2::start` 的正常成功路径，`0x9b284a4`、`0x9b28568` 分别进入 DCPPowerManager 和 DCPLink 的启动方法，`0x9b28648` 进入 AP 基类的 `start`。 |
| 再查休眠状态 | `0xae64b98–bc0` 再读一次，仍为 2 才调用虚槽 `+0xde8`。此处取值独立于前一次。AP 基类该方法只返回，UnifiedPipeline2、AppleCLCD2 和 Shim 的同槽均指向 `0x9b289f0`。之后在 `0xae64c04` 调 `IOService::registerService(0)`。 |
| 内外屏判断 | `0x9b28a08–a30` 调 `pipe_is_dispext`。H16GSC 对应的 `0x9b1656c → 0x9b1644c` 在成功取得名称后与 `ext-display-subsystem` 比较。返回真则提前返回。返回假才在 `0x9b28a50–a94` 调 `setProperty("IOMFBLaunchFDR", true)`。 |

在 AppleDCP、AppleMobileDispH16G-DCP、IOMobileGraphicsFamily-DCP 和 IOMobileGraphicsFamily 的 `__TEXT_EXEC` 内，构造该方法标识 `0x5b12` 的高位 MOVK 只有 `0xae64bbc` 一处。到三个具名 `trigger_fdr_loader` 实现没有直接 B/BL。这里限定了已定位的调用形式。若普通睡眠返回时不满足状态 2，这个调用点会跳过。不能由此推断 DCP 的电源状态、原表是否重装或当前屏幕在某次唤醒采用了哪个值。

## 主机有两种启动请求

`/System/Library/LaunchDaemons/com.apple.iomfb_fdr_loader.plist` 同时配置了 `RunAtLoad` 和两个 IOKit 匹配事件。两项分别匹配 `IOMFBLaunchFDR` 与 `IOMFBLaunchFDRUserCal` 为真。它们共用 `--launchd_boot` 参数。

用户校准请求另有来路。D103 在 `0x9b3c134` 直接调用 `trigger_user_cal_loader`。`0x9b28b24–b38` 传的是 `IOMFBLaunchFDRUserCal`，`0x9b28b94` 转到 `registerService`。主机驱动的布尔请求没有附带 BCAL 样本。两键可能同时存在，因而也不能从普通请求推断用户校准键为假。

## J604 默认来源及 BCAL 的实际分支

下表为 `/usr/bin/IOMFB_FDR_Loader` 的 arm64e 映像偏移，地址加 `0x100000000`。脚本独立核对了 arm64e.x1 切片的指令和表。

`0x766c–76e8` 用 `hw.targettype` 查询 52 行、每行 80 字节的目标表。`0x449d0` 的 `J604` 行有三个 16 字节描述符，子键指针均为空。`0x7a04–7a3c` 选择启动预设，置全局标志第 2 位并复制描述符。`0x1c44–1c54` 逐个取出来源编号。两个切片各有四种预设组合，其中 23 行采用和 J604 一样的来源和掩码。全部 52 行都没有来源 1。

| 来源编号与键掩码 | 静态落点 |
| --- | --- |
| 2、`0x01` | `0x3918 → 0x3a4c` 走 FDR。`0x3b90 → 0x3d28` 对键 1 取 `ADCL` 类，`0x3d34/3d6c` 调用 AMFDR 的实例和字典查询。 |
| 3、`0x01` | `0x1ca4–1d4c` 走显示文件路径选择和 glob。实际有无匹配文件取决于系统内容。 |
| 4、`0x20` | `0x3920 → 0x39c0` 要求键 `0x20`，其后匹配 `AppleNVMeEAN`。不能把三条来源理解成三份 ADCL。 |

`0x7e1c–7e58` 的事件处理代码只取事件名并传给日志函数。加载器在主流程 `0x7c58–7c80` 取得主显示后单独调用 `0x1a1c`。两个切片里 `0x450e0` 的 CFString 指向用户校准键，`0x45120` 指向 `ADCLLoadAll`。检查了完整的零结尾字符串，不会把较长的键误算成普通键。

1. 主流程先清工作区，`0x7638–7640` 初始化低四位为 3。启动预设置位的是第 2 位。`0x1b68–1b90` 在该位为真时才读用户校准键，键值为真才另置第 3 位。该流程还会请求显示电源变更，`0x34f0–34f4` 清第 3 位。
2. `0x1da0–1df0` 成功读到 `ADCLLoadAll` 后，用“来源为 1、属性为真、第 3 位为 1”三者的或值填写解析对象 `+0x1c7b`。属性读取失败另走报错路径，不能作假值处理。
3. `0xbd64 → 0xd054` 进入 BCAL。`0xd07c` 在该字节不为 1 时跳到 `0xd4d0`，直接返回 1。在通过此门槛和后续数据检查的路径，`0xd470–d480` 才有块 47、描述符长 `0x120` 的调用。`0x1abc–1ae4` 安装的函数位于 `0x8510`，`0x855c` 转到 `IOMobileFramebufferSetBlock`。x1 对应的跳过点、提交点和 API 调用是 `0xcd18`、`0xd11c`、`0x8418`。

这条主机规则不会替 DCP 筛选 iBoot 交付的记录。[DCP 的 BCAL 分派](../2026-12-23-bcal/bcal-block47-dispatch.md)不沿用这里的跳过条件。即使只要求整块 BCAL 失效，真正需要改变的仍是 DCP 接收原表之前的选择，或接收后独立于局部调光的采用条件。

## 复核

Mac16,1 / J604AP，macOS 27.4（26D5036l）。[主机电源路径](../../../experiments/bcal_hibernate_static.py)固定本机解包内核缓存 SHA-256 `2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc`。[加载器两切片](../../../experiments/bcal_loader_sources_static.py)固定可执行文件 SHA-256 `e27078932f890824cf22b8a3e5a9ccd9ad0e75ff386e11257b81d468021e9ee4`。

```sh
.venv/bin/python -B experiments/bcal_hibernate_static.py
.venv/bin/python -B experiments/bcal_loader_sources_static.py
```

两项检查均通过。仅静态读取启动目录文件、启动配置及可执行文件，未启动加载器、触发休眠、查询运行中属性或提交任何校准数据。复核结果不含固件原件、逐屏数据或启动路径标识。
