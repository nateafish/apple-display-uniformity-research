# RESEARCH_STATE
目标是提交自定义二维增益图。尚未找到该接口，也未在 M4 试写。

## EVIDENCE
- [Stillcolor v1.1 源码 L64–96](https://github.com/aiaf/Stillcolor/blob/d50a59f/Stillcolor/Stillcolor.swift#L64-L96) 选择 IOMobileFramebufferAP 内屏服务，经 IORegistryEntrySetCFProperty 提交 uniformity2D 的 CFBoolean。[发布说明](https://github.com/aiaf/Stillcolor/releases/tag/v1.1)报告开关影响边缘亮度。源码证实用户态有写布尔开关的调用，并非只读；发布说明不等于所用 Mac16,1 / macOS 27.3 已复现。
- [Apple Repair Assistant](https://support.apple.com/en-gb/123128)支持 2024 MacBook Pro 显示模组；[零件与维修历史](https://support.apple.com/en-gb/123123)确认制造时保存逐件校准数据、维修时取回。文档没有说明取回的数据含二维表，也没有说明最终写入位置。
- [Apple US11348554B1](https://patents.google.com/patent/US11348554B1/en)讨论 SoC 或显示驱动两种外围亮度补偿路径，不是 M4 量产证据。

## INTERFACES / DEAD_ENDS
uniformity2D：实机能读布尔值；现有工具的布尔写入链有源码，目标机执行效果和权限未测，下游未定。布尔开关、全屏亮度和全局 3×3 矩阵都不能表达用户的二维增益。

## HYPOTHESES
边缘补偿和逐屏缺陷补偿可能是不同处理；维修数据可能是补偿内容，也可能用于绑定或加载屏端已有数据，需分别验证。

## LOCAL_EXPERIMENTS
先用 scripts/probe_registry.py 只读复核；扩展时只输出内外屏标记、服务类及白名单类型。相机 A/B 属于设置修改，未授权不做；不能用开关成功推断可写整张图。

## NEXT_STEPS
定位布尔键接收后的消费路径；找校准资产加载调用的输入类型、尺寸与执行组件；并行追查原生末端处理、Mini-LED 分区增益与等效途径。源证据必须标版本、权限、执行边界。

## 00:10 更新：WindowServer 背景处理是另一条路
- 标准 source-over 的仿射式为 Y=(1−alpha)X+P；RGB 的输入斜率相同，即使叠多次也不能等价于独立通道增益。[Asahi 对应版本只公布无混合及预乘 alpha](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/plane.c#L607-L618)。不外推到未知 DCP 模式。
- [Zed 在 27.0 的合并修复](https://github.com/zed-industries/zed/pull/65361)实际证明 NSVisualEffectView 的 underWindowBackground 材料能读到别的窗体作为背景，不必把桌面捕获到应用再重画。在 27.0，旧 selection 材料不再生成 CABackdropLayer，说明此层版本敏感。同一团队的[图层记录](https://github.com/zed-industries/zed/issues/64284)显示有 sdrNormalize；不能认为 HDR 像素原样通过。不绕过系统内容保护。
- [Apple Core Image](https://developer.apple.com/documentation/coreimage/ciblendkernel/componentmultiply)有独立通道乘法，但 CALayer 文档与 Zed 证据都没证明 WindowServer 会把此运算、按位置变化的参数和外部窗口背景组合起来。两者相邻不等于连通。
- 最小后续实验：经用户安排，在独立退出即恢复的测试窗口做两档灰、两块不同 RGB 增益、同窗口与不同普通应用窗口两类源；先看黑点无偏移及跨应用各通道斜率，再看边角覆盖、窗口层级和 EDR。背景材质没有乘法、只对本窗生效或带 SDR 转换，都不是原生方案。当前未在 Mac 上运行这个实验。

## 00:20 更新：J604 的 dven 是系统更新清单中的板型校准组件
- 本机运行 26C60；读取的是系统已缓存、目标版本为 26D5036g 的 MacSoftwareUpdate OTA 的 BuildManifest.plist，不是本机运行态。清单原键 `Ap,DisplayVendorCalibration`，覆盖 21 个板型身份；`j604ap` 指向 `Firmware/displaycalibration/J604-dven.im4p`。条目带 Digest、Trusted（这里仅确认字段存在）；Info 中 Personalize 为 true、IsLoadedByiBoot 与 IsLoadedByiBootStage1 都为 false。另读该资产确认外层 IM4P/dven，内容 13,960 字节，LCDA 与 HALB 标记各一次。未上传内容字节或设备标识。
- 这把它从「名称像校准」提升为「清单明示的更新包显示供应商校准组件」。现有证据只支持更新包以板型选择文件；Personalize 对应部署流程，不能等同于按每块屏生成补偿表。两个 false 也不能据此确定由 macOS、DCP 还是屏端消费，更不能断言开机未加载。没有确认二维坐标、RGB 增益、灰阶轴或运行时调用。
- 下一步：只读比较同一 J604 更早与更晚系统更新的此组件的版本和结构，再区分与 DisplayVendorCalibration 相关的官方更新阶段和运行时校准工具。并行保留 WindowServer 分支。不要改写 Image4 或试送未知参数。
