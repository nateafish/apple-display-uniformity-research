# J604 的两条实验路线与 Linux 校准副本

2026 年 12 月 27 日，Mac16,1，T8132。可从[上次客体与原生亮度记录](2026-12-27-j604-aura-esp.md)和 [Linux V3 实测](2026-12-27-j604-bcal-received.md)接续。仓库公开，仅保留汇总和可重复检查的代码。

## macOS 27.4 有两款已签名的校准程序

在 26D5036l 上执行 `python3 scripts/j604-calibration-scope.py`。验证两个已知组件的苹果签名，读取同一项授权，未运行校准。IOMFB_FDR_Loader 和 Pro Display Calibrator（214.3.5）主程序的 `com.apple.private.iomfb.set-block` 均为真。后者的应用清单未声明可打开的文档类型。这个检查不覆盖应用内部的文件选择或具体显示块权限。

[苹果完整校准说明](https://support.apple.com/en-sg/guide/mac-help/mchl628f5edf/27/mac/27)明确包含 14 英寸 M4 MacBook Pro 所属的产品范围。它从测量仪取得读数。[校准验证流程](https://support.apple.com/en-us/105101)在屏幕中心测量。没有找到让用户导入分区 BCAL 的公开选项。管理员身份也不会把苹果程序的签名授权授予普通应用。[上次实测](2026-12-27-j604-macos-live.md)中普通程序的 Expert 连接被拒，与本次检查的显示块写入属于两种接口。

优先查系统支持的校准流程有没有明确的分区输入和可验证的返回结果。仅有签名项无法确认校准器会写块 47，且[恢复出厂涉及持久化数据](../evidence/local/2026-12-26-bcal/bcal-user-exit.md)，不适宜用作临时对照。

## Aura 的 J604 实测还差哪个版本

- [J604 运行 macOS 26B123](https://github.com/aurora-silicon/aura/pull/269#issuecomment-7052267237)的记录属于开发版本。后续 [#447](https://github.com/aurora-silicon/aura/pull/447)处理了与显示协处理器日志缓冲区重叠导致的启动失败。已确认本次上游 f4270ab6 包含合并提交 376a1935。该改动涉及启动内存布局，不能据此判断屏幕校准是否保留。[#569](https://github.com/aurora-silicon/aura/issues/569)的合并后特定布局实机复测仍未关闭。
- [开发者安装器 #246](https://github.com/aurora-silicon/aura/pull/246)已关闭且未合并。说明明确区分测试环境的安装演练和无需外部主机的实际启动。[M5 Pro 记录](https://github.com/aurora-silicon/aura/blob/f4270ab6c6fe3cc8b9eeab2d8e31e7556ecdb4c2/docs/m5-macos-esp.md#L53-L69)仍靠外部主机发起。
- [#228](https://github.com/aurora-silicon/aura/pull/228)在 K114c 的 macOS 27.3 客体中记录了显示调用。公开结果没有给出 J604 的 BCAL 接收与保留证据。没有在本机启动客体。

下一次核对时，分别记录机型、系统构建、是否有控制机、是否有内屏桌面、是否发生过睡眠恢复。上游的客体运行时长与背光功能需要单独验收。
