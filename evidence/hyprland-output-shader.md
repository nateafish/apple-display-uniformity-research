# Hyprland：真正拿到桌面像素的输出 shader，也不是普通显示平面

2026-12-20 13:50（北京）。固定上游提交 `4e734b41349341dd8453834a1dcd5ce7406e2129`，只读源码。与 [Valve 的硬件平面](gamescope-mura-hardware-plane.md) 是两个不同的已实现方向。

- [OpenGL 渲染入口](https://github.com/hyprwm/Hyprland/blob/4e734b41349341dd8453834a1dcd5ce7406e2129/src/render/OpenGL.cpp#L818-L837)读取常规配置 `decoration:screen_shader`，获取工作 framebuffer；[合成末尾](https://github.com/hyprwm/Hyprland/blob/4e734b41349341dd8453834a1dcd5ce7406e2129/src/render/OpenGL.cpp#L893-L968)从当前合成 framebuffer 取纹理，在需要时先把它转换到显示器颜色描述，再在临时 framebuffer 上运行最终 shader，随后绑定输出 framebuffer。该路径修改的是真实合成结果，可以表达位置与像素值同时决定的 RGB 变换；不像普通遮罩只合成固定前景。它至少占用一个 shader 阶段的工作缓冲，可能还有单独的颜色转换缓冲，不是逐区驱动接口或“零额外拷贝”证明。
- [显示渲染调度](https://github.com/hyprwm/Hyprland/blob/4e734b41349341dd8453834a1dcd5ce7406e2129/src/render/Renderer.cpp#L2313-L2328)成功走 direct scanout 时先返回，不执行上述最终 shader。只说明该代码路径存在，不能外推到默认设置是否会为已加载的 shader 自动拒绝直出，也不能判断对刷新或功耗的影响。若将来比较一个 macOS 等效方案，要把普通桌面、可能走直出的全屏、截图和输出色彩行为分开，不以桌面测试代替全部。
- [shader 加载实现](https://github.com/hyprwm/Hyprland/blob/4e734b41349341dd8453834a1dcd5ce7406e2129/src/render/OpenGL.cpp#L1116-L1148)对依赖时间、指针等会自行变化的 uniform 要求关闭 damage tracking。固定空间补偿本身没有时间和指针依赖，应保持可利用局部画面更新的设计；这不保证 GPU 时长或实测功耗，仅给出一个有源码依据的开销边界。

**对 M4 的决定：** 现有公开 [Quartz Display Services](https://developer.apple.com/documentation/CoreGraphics/quartz-display-services) 描述显示控制和观测，不给出同类最终 shader 注册接口。Hyprland 证明这是可以由合成器提供的产品能力，不证明可以从普通 macOS App 带一段 shader 到 WindowServer。硬件专用 ABG 与自有窗口背景矩阵继续；不安排替换系统合成器或捕获转流实验。
