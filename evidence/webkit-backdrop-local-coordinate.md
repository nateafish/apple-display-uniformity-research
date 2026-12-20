# WebKit 的真实 CABackdropLayer 是页面坐标例证，不是桌面后处理

2026-12-20 18:40（北京时间）。只读 WebKit 官方 GitHub `main` 当日源码，未取到固定提交；记录文件、函数和对应代码段。没有运行 Safari 或打开用户设备。

1. [PlatformCALayerCocoa.mm，第 238–290 行](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/graphics/ca/cocoa/PlatformCALayerCocoa.mm#L238-L291)：普通 `LayerTypeBackdropLayer` 使用 `CABackdropLayer`。在 Mac 分支初始化时，WebKit 对该类明确调用 `setWindowServerAware:NO`；若构建有 Core Material，材料层也包括在条件中。它是 WebKit 的主动选择，不是这个类在 AppKit 背景或各进程中的统一策略，也不应倒推把标志反过来就有可用桌面接口。
2. [GraphicsLayerCA.cpp，updateBackdropFiltersRect](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/graphics/ca/GraphicsLayerCA.cpp#L2833-L2855)：从页面的 `m_backdropFiltersRect` 取宽高建局部 bounds，并用该 rect 原点定位。另一个 clipping 策略再处理相对于此层的局部形状。不是按面板 ID 与扫描像素绑定。这个例子证明同名背景类可以用在明确**随内容位置走**的实现中。Chrome 或 Safari 页面有 backdrop-filter 不可作为系统输出校正证据。
3. [GraphicsLayerCA.cpp，updateBackdropFilters](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/graphics/ca/GraphicsLayerCA.cpp#L2752-L2780) 在页面提交时核算当前累计滤镜矩形面积，并可因预算不足移除背景层。常量 [定义在源文件](https://github.com/WebKit/WebKit/blob/main/Source/WebCore/platform/graphics/ca/GraphicsLayerCA.cpp#L106)；这是引擎策略及其坐标域，不能套到 macOS WindowServer 或 DCP 容量。也不存在从此常量算出可校正多少 M4 像素的换算。

对正在做的研究，它是明确的**负对照**，区别于 Zed 原材质能影响另一自建窗的正控。发现新的 CAGainMapLayer 普通使用代码时先看其谁设定位与裁切，作用的画面属于哪个合成域；不能靠 `intersectsContents` 等属性名给面板固定性。当前没有更新 LX-01，也没有测试或切换任何私有标志。下一轮追真实可见的宿主布局信息，若只有页面坐标对照就不再扩展同类实例。
