# J604 启动交接，Linux 接管内屏时 DCP 已经运行

2026-12-28 · J604 / T8132 · 本机 Aurora Linux 7.4.0-aurora22 · 配套固件 27.2.0 / 26B123

**本机有两次不同的校准机会。** iBoot 有能力在 Linux 之前把逐屏 ADCL 和板级校准交给 DCP。当前 Linux 接管的是已运行的内屏 DCP。之后 [V3 在一次关屏再开时触发新的 ADCL 解析](2026-12-28-j604-linux-upstream.md)。这也解释了为什么不能靠替换 Linux 的 PRC 输入文件实现同样的覆盖。

## 从实际启动镜像到 Linux 的证据

1. 历史 14 次 Linux 启动的系统日志均报告 Aura 1.0.0b23.2 与 U-Boot，其中 8 次为 7.4，6 次为 7.3。当前设备树的 Aura 第一阶段版本为 1.0.0b23，第二阶段版本为 1.0.0b23.2。两项旧名称的值与对应的新名称相同。[兼容代码](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/kboot_legacy.c#L70-L81)会把两项版本导出为 m1n1 名称。启动文件所在目录或这些名称不能用来推断执行了另一套引导器的复位分支。
2. 当前启动交接记录中只有一个 next-stage 测量项。核对它与本地留存的第二阶段镜像，摘要一致。再核对其中的 Aura、随附设备树和解压后的 U-Boot，均与对应文件一致。此处是内容比对，未对固件进行改动。
3. 通过同一内屏 DCP 别名比较。镜像中随附的设备树没有 `apple,t8132-dcp-firmware-ready` 和 `apple,clock-ids`。运行中 Linux 收到的设备树内前者为 1，后者非空。在对应 Aura 源码中，[交接先清旧标记](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/kboot.c#L10583-L10597)，[固件 27 的内屏路径](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/kboot.c#L10667-L10698)要成功处理继承的映射并在这次发布时钟，才会[设置就绪标记](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/kboot.c#L10533-L10561)。这说明标记来自启动交接过程。它描述设备交接，未包含 BCAL 有效位或样本。
4. 当前内屏匹配 T8132 DCP 和 v27 驱动。7.4 [为这项组合选择接管已有会话](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L11537-L11546)。[绑定时检查协处理器 RUN 位](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L10243-L10271)，未运行会在读取刘海信息前退出。当前与上次 V3 均有通过检查之后的刘海记录和后续 PRC 上传。此处根据实际通过的驱动分支判断，没有另行探读寄存器。

[Aura 的 T8132 初始化分支](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/display.c#L1352-L1381)保留继承显示。[交接时](https://github.com/aurora-silicon/aura/blob/v1.0.0b23.2/src/display.c#L1601-L1613)也为这类芯片保留已有会话。结合当前实测，最符合证据的解释是内屏会话由 iBoot 经 Aura 延续。Linux 之前缺少连续的事件记录，无法排除更早时刻曾经复位再启动。

## iBoot 资源投递顺序和 DCP 解析顺序

以下为同一版 iBoot2 与 DCP 的静态核对。文件版本与设备树指示一致。DCP 偏移从去掉 4 KiB 头后起算。

- iBoot 资源模板 `0x2ee028` 中的一组普通资源依次为 6、12、10、13，13 对应 dven 等厂商资源。已核对的 J604 厂商文件包含 260 个 BLSP、一个 BLAH、一个 BLTS，不含 BCAL。逐屏 ADCL 属于资源 7。
- `0x1978a0–0x197900` 按序追加就绪的普通资源，随后在 `0x1979d8–0x197adc` 单独处理 7。两者都进入同一批请求 31 时，13 排在 7 前。DCP 收包转换后仍按原下标遍历。不能据此假定每次启动两项都存在并成功映射。
- 13 可在 `0x2fad30` 先缓存。后续需要解析器和颜色准确度索引可用。iBoot 在请求 31 返回后才于 `0x19846c` 尝试发布 `color-accuracy-index`。索引变更可经 `0x2f8324–0x2f8344` 重新进入厂商路径。7 可经 `0x2fb4cc` 进入逐屏 ADCL 解析，另有跳过已处理数据的条件。
- 如果索引已有，13 可以先解析。如果索引稍后才可读，板级包可以先缓存，等逐屏解析后再完成 LUS。[本次实机读回 260 行且匹配原厂](2026-12-28-j604-lus-readback.md)锁定了接管后软件表的内容，无法区分这两种顺序。V3 在运行中通过属性重读，走的是另一个入口。

## 给 macOS 接续的判断

优先区分引导阶段已有的状态、系统接管后的普通 PRC 写入、显式属性重读和单独交付 BCAL。macOS 的 [26D5036l 接管记录](2026-12-27-j604-display-handoff.md)能提供对照，方法号和偏移仍需按对应构建重核。判断 macOS 是否覆盖过已有表，最有用的是同一次启动中带来源的设置事件和实际回执。Linux 的接管证据不能替代那项记录。
