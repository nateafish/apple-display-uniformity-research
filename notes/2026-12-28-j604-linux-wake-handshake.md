# V5 Wake 的首次握手、深睡预热与开屏分别完成了什么

2026-12-28 · J604 内屏 · Aurora 7.4 · DCP 27.2 / 26B123

**V5 Wake 在首次接管时完成启动专用 PRC 回调。真正交付独立 BCAL 的是深睡恢复中的预热任务。** 这次独立块不依赖第二次完成启动握手。恢复后桌面请求亮屏时，预热任务已走完开屏流程。

## 实测

首次接管时，Wake 先记录启动专用回调完成且块 47 未执行，2 微秒后主机报告 72 张 PRC 表上传完成。以这次 72 张表完成为零点，第 13947 行在 10.789 毫秒，第 3293 行在 29.194 毫秒。恢复中只有第二组 PRC 上传完成，没有第二组启动专用回调或这两条固件提示。

对照相邻的 R2-single 和 Wake。每次均记录到内屏连续 12 个有序的驱动事件，另有单独的块调用结果。下表按同一启动的[内核来源时间](2026-12-28-j604-linux-log-timing.md)取两个标记的间隔，单位为毫秒。各行独立计时，不跨越休眠计算时长。

| 起点至终点 | R2-single | V5 Wake |
| --- | ---: | ---: |
| 驱动确认关屏至内核深睡入口 | 155.196 | 132.566 |
| 固件停止调用返回至内核深睡入口 | 143.376 | 120.084 |
| 热重启调用返回至 PRC 补传完成 | 5.659 | 6.046 |
| PRC 补传完成至管线开 5294 | 0.354 | 0.480 |
| 管线开至主机电源调用返回 | 63.129 | 63.115 |
| 管线开至驱动完成显示数据流检查 | 63.131 | 63.122 |
| 内核挂起退出至 DPMS 确认已亮 | 106.421 | 60.014 |

两次都在系统进入深睡前完成内屏关停，均有平台返回、挂起退出及首个新画面标记。固件停止返回时主机仍持有 PRC 且已标记上传。热重启返回时主机仍持有 PRC，已上传标志为零。补传完成后标志再次为一。

两次预热时系统运行标志都为真，挂起目标都仍为内存挂起。R2-single 在主机返回忙，未见独立提交。Wake 取得[独立块成功回执](2026-12-28-j604-linux-block47-zero-status.md)。两版电源流程均记录成功。**两次从 PRC 完成到管线开的间隔都落在此前未见属性发布的 [0.237～0.793 毫秒](2026-12-28-j604-linux-prc-receipts.md)范围内。** 用这个间隔猜测是否发送会漏掉 Wake。

## 源码推断

1. **首次握手。** [接收 INITIALIZED](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10397-L10417) 后，27 系列内屏进入[启动流程](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6368-L6386)。Wake 的启动标记只在[异步 PRC 完成回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6320-L6363)末段新增，随后才请求 A451。结合 [13947](2026-12-28-j604-linux-start-marker.md) 和 [3293](2026-12-28-j604-linux-start-reply.md)，首次接管可定位到 A451 内的 D120 返回之后。
2. **恢复补传。** [预热任务](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L15549-L15603)对应固件深睡返回、非暗唤醒和内屏先前已由 DPMS 关闭。热重启开始时[清除主机缓存标记](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6320-L6324)。Wake 版 `dcp.c` 第 15428–15451 行排除了锁内发现已上传而直接返回的情况。此次同步补传的配置和 72 张表都经 A119，随后才检查是否另用 A119 提交块 47。热重启返回时仍显示固件已停，是因为[主机下一步才清除此位](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L16577-L16615)。
3. **开屏请求。** 主机的开屏请求标记位于[电源调用序列](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3174-L3252)之前。按 [27.2 方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L268)，还会经过多条预备调用和可选的 PRC 属性更新，最后才调 A534。因此独立回复早于主机标记的 20 微秒无法直接换算为距 A534 的精确时间。
4. **返回值。** [开屏回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L2908-L2922)在满足特定回复条件时记录管线启用，但等待方只按[是否等到完成](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3294-L3330)返回。接着驱动还要通过 [D572 对应的完成和显示数据流检查](2026-12-28-j604-linux-dart-order.md)。两个成功标记均未打印 A534 的原始状态，D572 方向也未单独打印。独立块的四字节状态由另一条回调取得。

## 仍待确认

未逐条捕获 INITIALIZED、A451、A534 或 D572。可以区分本次实际完成的两条 PRC 路径，无法排除有未走完的初始化通知。V5 Wake 首次接管的结论只适用于该版本。判断后续自动应用版的开机效果，应单独核实首次 PRC 后是否出现独立提交和有效回复，并与 A451 阶段记录对齐。不要用预热成功代替首次开机的结果。
