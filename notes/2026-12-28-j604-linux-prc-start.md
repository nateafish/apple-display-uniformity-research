# J604 首次启动时，PRC 有时在 A451 之后才到

2026-12-28 · 单台 J604 · Aurora 7.4.0-aurora22 · 内屏 DCP 27.2 / 26B123

**8 次启动中有 7 次在内屏绑定结束前就读到了刷新补偿表。V2 那次直到 Apple 显示驱动注册后约 400 毫秒才读到。** 结合这版驱动的就绪条件，这 7 次的首次 PRC 上传应在启动信号 A451 之前，V2 则在首次 A451 之后。这个分界只适用于首次注册。此前 [V3 真正交付 BCAL](2026-12-28-j604-linux-upstream.md) 的时点是登录后的关屏再开。

## 实测与计时

逐次对齐本地内核归档与系统日志，同次启动的短记录只作前缀核验。限定内屏，排除外接显示处理器。以 Apple DRM 注册消息为零点。为了和用户空间的挂载记录比较，下表保留日志服务接收时间，单位为毫秒。用[内核来源时间](2026-12-28-j604-linux-log-timing.md)重算 PRC 加载、上传相对 DRM 注册的间隔后，早晚分组不变。[A451 处理途中的标记](2026-12-28-j604-linux-start-marker.md)也能独立对照。加载指驱动解析完成并保存 PRC，上传指内核报告 72 张表已传完。末列取系统开始挂载正式根文件系统的时间减去上传时间。

| 启动条件 | PRC 加载相对注册 | 首次 PRC 上传相对注册 | 上传至开始挂载根文件系统 |
| --- | ---: | ---: | ---: |
| 早期 7.4，未见属性发布 | −68.005 | −54.001 | 320.666 |
| 首版属性传输失败一次 | −92.010 | −69.973 | 667.546 |
| V2 准备失败一次 | +399.005 | +420.004 | 273.578 |
| V3 三次 | −769.888 ～ −70.485 | −757.997 ～ −54.013 | 317.887 ～ 1607.077 |
| V4 Zero 一次 | −757.680 | −738.836 | 1621.039 |
| LUS 读回版一次 | −777.013 | −760.097 | 1080.011 |

- 按内核来源时间，7 次早到的记录中，加载早于内屏组件绑定完成 1.639～3.874 毫秒。绑定完成后 10.585～14.835 毫秒出现首次上传完成。每次都只记录一次初始加载。
- V2 在内屏启动函数中先报告准备失败（−2），随后 Apple DRM 注册。按内核来源时间，PRC 在注册后 399.531 毫秒加载，21.308 毫秒后上传完成。此时系统仍在初始内存文件系统中。V2 没有发布 BCAL 属性。
- 按日志服务接收时间，8 次 PRC 加载都早于厂商固件服务报告完成，差 9.233～869.754 毫秒。本地留存的 V1、V2、V3、V4 和 LUS 读回版五套初始内存文件系统中，负责显示排队、固件提取的两个程序和两个服务定义逐字节一致，解包内容均未发现单独的 `adcl.bin`。当前内核固件搜索路径指向 Aurora 的临时厂商目录。
- 三次 V3 和一次 V4 均在 PRC 加载消息之前记录了从同一份数据备好 BCAL，属性实际发布则均晚于启动环境切换。备好副本和发布是两个时点。

## 怎样从源码限定首次 A451

1. [内屏绑定](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L10306-L10313)时尝试取 PRC，并把固定连接器记为 eDP。[显示主驱动](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/apple_drv.c#L3802-L3808)完成组件绑定后才并行启动显示处理器。V2 本地驱动在启动 IOMFB 前的准备记录只会出现在匹配的 27.2 内屏，说明内屏参加了这轮启动。在 V2 本地驱动的 `j604-bcal.inc` 第 77～110 行，只有另读文件或组包失败才会在进入阶段 1 前报告这类错误。组包函数的失败值只有 −22，结合该次时序，−2 对应当时请求文件未找到。
2. [27.2 方法表](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_v27.c#L196-L268)把启动信号映射到 A451。收到 [INITIALIZED](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L10390-L10417) 后，若已备好 PRC 且上传成功，[启动回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6320-L6386)先通过 A119 交配置块 5 和 72 张块 3 的表，逐项检查状态，记录上传完成后才发启动信号。没有表时可先请求禁用 PRC，再发启动信号。V2 这种后到的文件可在[画面提交](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L9773-L9775)时触发[后台加载](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6274-L6313)，再走[同步上传](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb.c#L6333-L6414)。两处完成消息文本相同。
3. 本机 27.2 走 v27 模板。A451 的[回调](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6266-L6295)继续查询并打开显示客户端，直到 [A462 主显示查询拿到回复并设置 active](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6036-L6080)。[就绪检查](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/dcp.c#L7716-L7740)要求该状态。[启动显示器优先级](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/apple_boot_display.h#L22-L63)把 eDP 放在 HDMI 和 Type-C 之前。有内屏参加时，单靠外屏通过不了[注册前检查](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/apple_drv.c#L3660-L3725)。所以 V2 的首次 A451 回调链在 [DRM 注册](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/apple_drv.c#L3875-L3887)前已经走过，晚到的 PRC 上传不可能是这次启动信号的前置步骤。
4. [Aurora 的固件服务](https://github.com/aurora-silicon/alarm-aurora/blob/0f7105276e0259ab935c8534208be5919b83573c/packages/aurora-firmware/load-vendor-firmware#L97-L126)先解包并公布搜索路径，之后才处理外设。服务结束时间不能当成文件首次可读时间。V3 在 PRC 成功解析时取同一份数据，与 Expert 端点就绪条件汇合，消除了 V2 另读文件的依赖。四次成功发布均来自早到样本，尚缺 V3 遇到同样晚到情形的实机记录。

## 还缺哪些证据

以上顺序由本机日志和驱动控制流共同限定。旧日志没有逐条记录 INITIALIZED、A119 和 A451，缺少 A451 的具体返回值和每次打开文件的最终路径。[启动时请求禁用 PRC](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L6298-L6318) 后，同步上传成功只更新上传标记，重新启用还取决于[电源流程中的属性更新](https://github.com/aurora-silicon/linux/blob/de3d42b76e4f3aaf6b47159955504a79853859b9/drivers/gpu/drm/apple/iomfb_template.c#L3075-L3094)。因此也不能从一次后到的上传确定 PRC 已经启用。这里的 PRC 是 Linux 读取的刷新补偿，无法说明 [Linux 接管之前](2026-12-28-j604-aura-handoff.md) 的逐屏 BCAL 何时首次生效。普通重亮沿用已经注册的 DRM 设备，需要另查热重启、IOMFB 握手和属性投递的顺序。
