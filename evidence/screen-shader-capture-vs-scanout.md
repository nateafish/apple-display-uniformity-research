# ScreenShader：Metal 不需要 CPU 拷贝，不等于接入扫描输出

2026-12-20 17:50 北京时间。读取 branpk/ScreenShader 当日可访问 `main` 源码；未取到可核对的固定提交，因此保留路径和函数定位。未安装、未申请权限、未运行代码。

- [screen_capture.swift](https://raw.githubusercontent.com/branpk/ScreenShader/main/ScreenShader/screen_capture.swift)，`startCapture` / `StreamOutput`：正常 ScreenCaptureKit 流从目标显示取样，排除自己回绘的窗口，选择 32BGRA 后递交像素缓冲。项目显式需要录屏授权，没有以内屏硬件接口取得屏幕数据。
- [renderer.swift](https://raw.githubusercontent.com/branpk/ScreenShader/main/ScreenShader/renderer.swift)，`renderContentBuffer`：使用 `CVMetalTextureCacheCreateTextureFromImage` 形成输入纹理，不见应用代码把 CPU 字节数组逐帧复制；但渲染器确实取得另一个 drawable、构建绘制通道再 present。在本方案中 GPU 读取捕获输入并写入新的全屏窗口目标，这与 DCP 在扫描输出做乘法不同，也不等于全系统零拷贝。输入／输出均是 8-bit BGRA，没配置 HDR。Apple 正常 [HDR 抓取本地输出 preset](https://developer.apple.com/videos/play/wwdc2024/10088/?time=139) 可改善输入范围，无法去掉这个捕获和回绘链。
- 下方更直接的限制：默认绘制 scissor 取 `NSScreen.visibleFrame`，不是整个面板；AppKit 前景菜单处不是这个实际例程的校正对象。传给 shader 的 `screenSize` 来自 `NSScreen.frame` 未乘 backing scale，虽然 struct 注释写 pixels；不能将这套着色器坐标直接当 3024×1964 面板物理坐标。
- 粗算满尺寸、120 Hz、逐帧覆盖全幅时，3024×1964×120=712,696,320 活动像素/秒。若每像素一次输入读及输出写，BGRA8 的逻辑数据规模约 5.70 GB/s，RGBA16F 约 11.40 GB/s。不含采集过程或合成；也不是 DRAM 实测带宽，缓存、tile、刷新变化或局部 scissor 都可改变真实成本。只说明共享纹理不等于没了一个全幅阶段。

作为「空间乘法当然能用重画做到，但不是这个项目所需低开销路径」的代码层对照，降低录屏回绘优先级，不提交给 Codex。更值得继续找正常的输出阶段能否直接消费空间系数；可先回到 ABG 形状、位置和真正消费方，或同板型图像管线，而不是改造已知捕获方案。
