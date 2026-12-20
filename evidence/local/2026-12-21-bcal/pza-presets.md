# 这块内屏的预置没有提供独立的分区补偿选项

2026-12-21 · Mac16,1 / J604 · M4 · macOS 27.4（26D5036g）

接续 [LX-06](../../../LOCAL_EXPERIMENTS.md) 和 [Apple 的预置选项](../../apple-reference-mode-backlight-policy.md)。目的是寻找一个能保留动态局部调光、只停用固定电流偏移的系统入口。[macOS 27 帮助](https://support.apple.com/guide/mac-help/create-custom-reference-modes-mchl50ecf3c4/27/mac/27)分别说明局部调暗和 HDR。实际能否选这个选项还取决于显示器报告的能力。

系统设置显示当前选中的是内建显示器，预置为 Apple XDR Display (P3-1600 nits)。能看到“自定义预置…”入口。选择这个菜单项后，窗口读取服务返回 -3812，未直接读到添加表单，发出退出弹窗操作后也未能重新读取窗口。没有创建、保存或切换预置，没有进入校准或点选局部调暗。下面的界面判断来自程序分支和系统返回值。

## 内屏实际返回的两种值

[只读程序](../../../experiments/pza_presets.m)通过 CGDisplayIsBuiltin 选择唯一内屏。SkyLight 的四个查询给出[当前预置、自定义能力和全部槽位的有限字段](pza-presets.json)。查询前后当前预置字典一致。

| 字段 | 本机值 | 在预置编辑器中的作用 |
|---|---|---|
| CustomPresetGlobalBacklight | false | 设备没有报告可选全局背光，受测编辑器分支会跳过 Local Dimming 控件 |
| PresetEnableGlobalBacklight | false | 当前预置没有要求全局背光，编辑器中对应的局部调暗逻辑值为真 |
| PresetPerceptualOptimization | 1 | 11 个有效预置均相同 |
| PresetSupportsUserCalibration | true | 属于预置的用户校准能力，未见 PZA 单项控制 |

系统返回 51 个槽位。0 至 10 有效，另外 40 个报告无效，未读失败数为零。当前预置与第 0 项完整匹配。11 个有效预置的 HDR 亮度上限从 48 至 1600，PresetEnableGlobalBacklight 均为假。没有观察到通过切换现成预置来选择单独停用 PZA 的依据。预置字段描述期望的显示方式，无法读回背光硬件中的实际校准状态。

## 哪个条件决定显示开关

以 arm64e 为例，位置相对 DisplaysExt 主映像。另一切片的相应位置在[汇总](pza-preset-ui.json)中。两份独立切片给出相同关系。

- 0x38240 调用 SLSDisplayGetCustomPresetInfo，0x387e8 取 CustomPresetGlobalBacklight。0x38ae4 起保留低位，0x38b4c 存入栈上 0x1e0。PresetValidator 从 0x168 起，差值为 0x78。Swift 字段说明包含 supportsGlobalBacklight。
- 0x54cf0 把验证对象放在编辑模型 +0xb8，0xe84b8 也对该位置调用相同的清理函数。0x231b0 读取 +0x130，即 0xb8 加 0x78。若值不为 1，0x231c0 跳至 0x23368，跳过创建控件的分支。分支里的标签函数在 0x28690 直接拼出短字符串 Local Dimming。HDR 的文字另在 0x28570 附近。
- 0xe2358 将预置 +0x99 的最低位取反，所得值与编辑模型 +0x242 对应。0xe5b00 反向转换，结果写入从 +0x10 起的预置对象 +0x99。0x15a338 至 0x15a348 将该字段对应到 PresetEnableGlobalBacklight。

在仓库根目录运行。程序使用本机构建的系统查询，不调用任何预置更改方法。[代码检查](../../../experiments/pza_preset_ui.py)只读系统设置扩展。若未来系统报告新的自定义能力，优先核对新增选项是否直接指定固定校准表。仅切换全局背光会偏离保留局部调光的目标。

```sh
tmpdir=$(mktemp -d)
clang -fobjc-arc -Wall -Wextra -Werror -framework Foundation -framework CoreGraphics experiments/pza_presets.m -o "$tmpdir/preset-query"
"$tmpdir/preset-query"
python3 -B experiments/pza_preset_ui.py
```
