# 连续 RGB 增益图：区分乘法纹理与两区矩阵

结论：合成器如果能在正确色彩空间将一张 RGB 纹理与**真实窗后画面**逐通道相乘，单张纹理即可表达连续空间增益，无需给每个区域建立单独 CAFilter。现有证据没有证明 Core Animation 的任意混合层能跨越窗口隔离，更没有证明这发生在硬件扫描输出。优先验证现有两区矩阵；本文为之后增加的鉴别对照，不是独立可用方案。

## 为什么不是彩色透明遮罩

依据 [W3C Compositing §10.1.1–2](https://www.w3.org/TR/compositing-1/#blendingmultiply)，对不透明背景 (X_c)，固定 RGB 前景 (M_c) 与前景 alpha (a)，正常混合输出 ((1-a)X_c+aM_c)，而 multiply 输出 ((1-a+aM_c)X_c)。因此后者可独立改变通道斜率且保持黑点。令 (a=1) 时，(M_c(x,y)) 就是增益图。在普通色域内这种方法只能衰减，但可把较亮一侧及过强色通道拉到较暗参考；常数纹理不支持随灰阶变化的增益。公式是规范参考，不是 macOS 跨窗口运行证据。

## 在自己的两窗口测试中排除三种误判

固定参考像素 0、0.25、0.75，以下为**同一混合色彩空间**、不透明背景、前景 RGB=(0.90, 1.00, 0.80)、alpha=1 的预期：

| 输入灰值 | 正确的乘法 RGB | 若滤镜实际是 darken RGB | 若混合组隔离而显示不透明前景 |
|---:|---|---|---|
| 0.00 | 0, 0, 0 | 0, 0, 0 | 0.90, 1, 0.80 |
| 0.25 | 0.225, 0.25, 0.20 | 0.25, 0.25, 0.25 | 0.90, 1, 0.80 |
| 0.75 | 0.675, 0.75, 0.60 | 0.75, 0.75, 0.75 | 0.90, 1, 0.80 |
| 1.00 | 0.90, 1, 0.80 | 0.90, 1, 0.80 | 0.90, 1, 0.80 |

只看白色会把这三种机制混为一谈。先在同一个测试窗口验证，才加窗后目标；用中灰下的斜率、黑点和白色增益对照，不能只截图，也不能直接拿线性预测去对编码值。若做相机读出，先减黑电平，用单帧成对 ROI 并保持参考模式不变，避免把面板固定偏差混入滤镜结果。两窗失败只否决该构造，不否决 app 自己内容的滤镜能力。现有矩阵测试源 `experiments/own-window-rgb-probe.m` 尚未运行可见模式，不需要为本文件扩大权限。

## 证据边界

- [Apple CALayer compositingFilter](https://developer.apple.com/documentation/quartzcore/calayer/compositingfilter) 明确有合成滤镜，但公开说明没有保证目标是其他应用窗口。[backgroundFilters](https://developer.apple.com/documentation/quartzcore/calayer/backgroundfilters) 也明确通常针对同一图层树的父级内容，不能直接等同合成后桌面。
- [Zed AppKit 27.0 自带材料图层树](https://github.com/zed-industries/zed/issues/64284) 的同一窗口树出现 CABackdropLayer、sdrNormalize 及独立 darkenBlendMode 子层。它证明了系统材料有混合组，**没有**证明用户设置 multiply 拿到同一个跨窗口采样目标。darken 也不是 multiply。
- [BackdropView 原作者的实现](https://gist.github.com/avaidyam/d3c76df710651edbf4da56bad3fea9d2) 将同窗 blend group、后台采样和窗口图层树展开分开处理；这是历史实现，现代 AppKit 不必沿用其私有设置。不复用旧的窗口标签、CGS 或全局组设置。
- 原生 DCP/TCON 路线状态不变：无定制增益图 setter；不改显示设置、不调用写入。
