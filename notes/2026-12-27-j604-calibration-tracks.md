# J604 的两条实验路线与 Linux 校准副本

2026 年 12 月 27 日，Mac16,1，T8132。可从[上次客体与原生亮度记录](2026-12-27-j604-aura-esp.md)和 [Linux V3 实测](2026-12-27-j604-bcal-received.md)接续。仓库公开，仅保留汇总和可重复检查的代码。

后续结果见[完整校准的记录与块号](2026-12-27-j604-full-calibration.md)、[Aura 的显示记录能证明什么](2026-12-27-j604-aura-display-evidence.md)和 [Linux 睡眠、重启与持久化](2026-12-27-j604-linux-persistence.md)。

## macOS 27.4 有两款已签名的校准程序

在 26D5036l 上执行 `python3 scripts/j604-calibration-scope.py`。验证两个已知组件的苹果签名，读取同一项授权，未运行校准。IOMFB_FDR_Loader 和 Pro Display Calibrator（214.3.5）主程序的 `com.apple.private.iomfb.set-block` 均为真。后者的应用清单未声明可打开的文档类型。这个检查不覆盖应用内部的文件选择或具体显示块权限。

[苹果完整校准说明](https://support.apple.com/en-sg/guide/mac-help/mchl628f5edf/27/mac/27)明确包含 14 英寸 M4 MacBook Pro 所属的产品范围。它从测量仪取得读数。[校准验证流程](https://support.apple.com/en-us/105101)在屏幕中心测量。没有找到让用户导入分区 BCAL 的公开选项。管理员身份也不会把苹果程序的签名授权授予普通应用。[上次实测](2026-12-27-j604-macos-live.md)中普通程序的 Expert 连接被拒，与本次检查的显示块写入属于两种接口。

优先查系统支持的校准流程有没有明确的分区输入和可验证的返回结果。仅有签名项无法确认校准器会写块 47，且[恢复出厂涉及持久化数据](../evidence/local/2026-12-26-bcal/bcal-user-exit.md)，不适宜用作临时对照。

## Aura 的 J604 实测还差哪个版本

- [J604 运行 macOS 26B123](https://github.com/aurora-silicon/aura/pull/269#issuecomment-7052267237)的记录属于开发版本。后续 [#447](https://github.com/aurora-silicon/aura/pull/447)处理了与显示协处理器日志缓冲区重叠导致的启动失败。已确认本次上游 f4270ab6 包含合并提交 376a1935。该改动涉及启动内存布局，不能据此判断屏幕校准是否保留。[#569](https://github.com/aurora-silicon/aura/issues/569)的合并后特定布局实机复测仍未关闭。
- [开发者安装器 #246](https://github.com/aurora-silicon/aura/pull/246)已关闭且未合并。说明明确区分测试环境的安装演练和无需外部主机的实际启动。[M5 Pro 记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/docs/m5-macos-esp.md#L53-L69)仍靠外部主机发起。
- [#228](https://github.com/aurora-silicon/aura/pull/228)在 K114c 的 macOS 27.3 客体中记录了显示调用。公开结果没有给出 J604 的 BCAL 接收与保留证据。没有在本机启动客体。

下一次核对时，分别记录机型、系统构建、是否有控制机、是否有内屏桌面、是否发生过睡眠恢复。上游的客体运行时长与背光功能需要单独验收。

## Linux 下的校准副本和本机启动数据

本机 Linux V3 试验完成并返回 macOS 后，经授权，从 Aurora 安装资料 AuraPayloads/vendorfw/firmware.tar 中只读取唯一的 apple/display/adcl.bin，在内存中与当前面板匹配的 macOS 工厂记录中解出的 ADCL 比较。没有将原始包、逐屏摘要或设备标识存进仓库。

| 对照 | 结果 |
| --- | --- |
| 安装包内 ADCL 与 macOS 工厂缓存的 ADCL 载荷 | 两者均为 1,528,040 字节，逐字节完全相同。1 条 BCAL、72 条 PRC、1 条 PSFM、1 条 PSFA 分别核对一致 |
| 安装包内 BCAL 正文与本机保存的 A 和 B | 24,424 字节，完全匹配原样 A，与清零 B 不同。从当前工厂缓存重建 A 和 B 后，分别与之前保存的两份文件逐字节一致 |
| 原表 S3、S4、S5、S6 的非零样本 | 2,003、2,012、2,009、2,014，共 8,038 个。2,016 区每区至少一项非零 |
| A 与 B 的 BCAL 正文 | B 的 8,064 个偏移样本全部为零。两表相差 12,656 个字节。S1、S2、前缀和末尾填充相同 |

这里读到的是安装时的副本，尚未核对当前 Linux 根文件系统或启动镜像实际交给驱动的文件。[安装器 #547](https://github.com/aurora-silicon/aurora-installer/pull/547)把逐屏记录解包后收进 Linux 固件。核对的 [Linux 驱动](https://github.com/aurora-silicon/linux/blob/10c4709bac87ee03eb3a0b6c68012b95ae95fb08/drivers/gpu/drm/apple/iomfb.c#L6247-L6286)读取该文件并交给 [PRC 解析器](https://github.com/aurora-silicon/linux/blob/10c4709bac87ee03eb3a0b6c68012b95ae95fb08/drivers/gpu/drm/apple/dcp-prc-cal.c#L332-L378)。单独更改磁盘文件无法让这段 PRC 代码发送 BCAL。[#7536](https://github.com/aurora-silicon/linux/pull/7536)讨论唤醒重传 PRC，不能作为 BCAL 已重传的证据。V3 发送的是包含全部分区的单条 BCAL，24,448 字节的最小 ADCL 缺少其他 74 条记录，不适合覆盖完整文件。

本次原生启动的早期状态数组中，ADCL 位于槽 0，dCfg 位于槽 5，状态均为 4。另一组来源数组中，两者分别位于槽 0 和 3，值为 6 和 3。每组独立按标签配对。按[本机构建的已有分析](../evidence/local/2026-12-26-bcal/bcal-iboot-adcl.md)，状态 4 支持当时有可用记录，无法证明 DCP 已经接收哪一份样本。回退许可和使用记录各只导出 5 字节，前者可见 ADCL，后者未见，后者不能排除回退。

### 复查两边的文件

[检查工具](../experiments/j604_adcl_audit.py)只输出计数、长度和比较结果。文件模式使用 Python 标准库，接受一份或两份未压缩、去掉外层封装的 J604 ADCL。不会操作显示器。macOS 模式使用项目虚拟环境里的已有解析器。

```sh
.venv/bin/python -B experiments/j604_adcl_audit.py --mac
```

下次在 Aurora Linux 上，如果下列文件存在，可直接检查该磁盘副本。文件缺失时先核对固件来源与压缩格式。文件检查无法代替 DCP 回执。

```sh
python3 -B experiments/j604_adcl_audit.py /usr/lib/firmware/apple/display/adcl.bin
```

后续分别检验 Linux 每次启动是否能自动应用、整机睡眠后是否需要重送、原生 macOS 独立启动是否仍保留效果。优先保留原厂数据与默认启动项。任何一项成功都不能替代另外两项的实测。
