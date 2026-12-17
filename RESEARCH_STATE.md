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
