# Chromium 有正常源码的背景矩阵，但限定在浏览器图层树

2026-12-20 22:40（北京时间）。独立回读 Chromium 的[矩阵构造](https://github.com/chromium/chromium/blob/main/components/viz/service/display/ca_layer_overlay.cc#L160-L260)、[消费](https://github.com/chromium/chromium/blob/main/ui/accelerated_widget_mac/ca_renderer_layer_tree.mm#L1475)、[背景 helper](https://github.com/chromium/chromium/blob/main/ui/base/cocoa/ca_backdrop_filter_api.mm#L78-L133)。研究快照 blob 分别 `a45777dfa96ce3543b03c0c9fb885b4600d7f3e3`、`baeed604d8ca8a305801657f1cfe1132781ce8ec`、`1063fd9ee047afdcd80a0f4f9184dd5e9727f3a1`。

CSS 背景亮度、饱和度和对比度等可被翻译为 20 项矩阵并交给 CA 背景层。源码明确限制从当前树采样，不读窗口服务器里其他窗口，且该分支在快照中的默认特性关闭。没有验证安装浏览器，也不把私有 CA 部分称为公开合成 API 或跨窗实现。它补足 [WebKit 的同树参照](webkit-backdrop-local-coordinate.md)：这里可追到矩阵构造和消费。

该分支特意对某些前景滤镜、资源/渐变掩膜和非单位透明度退回 Skia，因为直接迁移会改变前景与背景一起接受处理的语义。它不是 C106 或加权三层的性能证据，只说明**矩形常量效果的开销不能替代实际渐变补偿图的动态测量**。沿用已有 LX-04 测试边界；不建议改私有标志或增加本机任务。
