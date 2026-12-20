# Steam Deck 的量产对照：硬件显示平面承载二维 Mura 校正

北京时间 2026-12-20。Valve [SteamOS 3.6.19 发布说明](https://store.steampowered.com/news/app/1675200/view/4676514574283544994)确认量产功能；以下是独立核对的 Gamescope 上游提交 `f4e3e13c24109a44177348c9c5db33ab89535168`，不把它当作 3.6.19 的精确二进制版本。对照目标是判断空间补偿是否必须走全帧 shader，而不是找 Mac 可以调用的 Valve 接口。

- **输入和参数有正常公开路径。** [命令入口](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/main.cpp#L153-L160) 声明 `--mura-map`，[调用端](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/steamcompmgr.cpp#L11060-L11064) 把文件前缀交给加载器。[加载和矩阵实现](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/steamcompmgr.cpp#L774-L864) 读取同尺寸 R/G 单通道图，以 127 为中性码，蓝色不补，纹理以零 alpha 进入加性补偿路径。每个位置/通道的码值偏移形式是 `(byte-127)/255 * g_flMuraScale/16`。因此上游默认倍率 1 时，整个码值范围只对应约 −0.03113 到 +0.03137 的编码值偏置；这是代码量纲推导，不是物理亮度变化，也不表示量产系统一直用默认倍率。[动态配置处理](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/steamcompmgr.cpp#L8446-L8470) 可以替换空间图或改变公共缩放；不要把缩放当逐像素、逐灰阶 LUT。
- **执行在合成器与硬件平面之间，不是随便挂一层纹理。** [呈现阶段](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/steamcompmgr.cpp#L3789-L3828) 仅在还有平面预算时添加独立一层，绑定最近邻纹理及颜色矩阵，并为 Gamma 2.2 混合关闭该帧的输出色彩管理路径。[DRM 后端](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/Backends/DRMBackend.cpp#L4044-L4055) 在支持的配置把每层矩阵交给显示引擎颜色操作。通用 [ReShade 路径](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/Backends/DRMBackend.cpp#L5165-L5176) 则需要完整合成。这是走硬件平面的真实先例，不是无开销或 HDR 一定无损的测量。
- **可见和可截图是两件事。** [指定离屏截图分支](https://github.com/ValveSoftware/gamescope/blob/f4e3e13c24109a44177348c9c5db33ab89535168/src/steamcompmgr.cpp#L3898-L3934) 明确移除 Mura 层并恢复该阶段的输出混合色彩管理。不能外推到所有捕获方式或任何 macOS 行为。
- **加性 RG 不等于乘性 RGB。** 理想编码值下，固定偏置 −0.05 和乘 0.90 在灰 0.50 都得到 0.45；灰 0.25 分别是 0.200、0.225，灰 0.75 则是 0.700、0.675。黑和两档灰不能删。这项合成例子是判读思路，不是 Deck 输出，也不是在默认倍率下拟出的数值。

**结论：** 它推进到其他平台上「正常自定义配置＋量产」层级。对 M4 的启发是先找合成器到硬件之间支持独立平面的正常通路，再验证量化格式、颜色域、平面预算和截图位置；不直接移植 Valve 的 RG 偏置模型，也不给本地 Codex 新增任务。已有 LX-01 能分辨加性和乘法。没有设备或显示参数变动。

方便复核：`steamcompmgr.cpp` blob `cfa5ec59e60ab0f3ae2af2bce204c6692b3668ed`；`DRMBackend.cpp` blob `e88a4aa08c5afdbe4495a5623ac9956235df4796`。

## 13:40 补充｜为何普通硬件平面叠多少张也不等价于 RGB 乘法

[DRM KMS 的标准像素混合定义](https://docs.kernel.org/6.15/gpu/drm-kms.html)与 [AMD Display Manager 的硬件混合说明](https://docs.kernel.org/gpu/amdgpu/display/display-manager.html)区分无逐像素 alpha、预乘和 coverage。对固定的顶层图和固定的平面参数，这三类都是 `Y = aX + b`：背景三个通道共用同一个标量斜率 a，b 可以按颜色变化。多层级联后背景斜率是各层 a 的乘积，仍为标量。独立的颜色矩阵若只作用于补偿纹理，也只改变 b，不能让背景三个通道各得一个斜率；Valve 的零 alpha 加法是 a=1 的实例。这个约束适用于所列普通混合机制，不否定专门的通道乘法模块、把矩阵用在实际被校正内容上，或窗口背景滤镜确实读取并修改 X 的情况。

因此「能直接用硬件平面」只解决不用应用复绘背景的架构问题；若候选说明只能提供 alpha + 前景 CTM，即使找到了 macOS 对应的普通平面也不值得为 RGB 多层叠加投入。后续仅追真正读背景三通道、或在合成后作用的空间增益，灰阶校正仍可另作目标。
