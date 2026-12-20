# 16:40｜联发科 AAL/CCORR 是真实显示处理，不等于逐区均匀度入口

- 固定 Linux 上游 [`mtk_disp_aal.c`](https://github.com/torvalds/linux/blob/1e61db4fe7c354e8414e0ea90424301678ab0d41/drivers/gpu/drm/mediatek/mtk_disp_aal.c#L67-L135)将画面宽高写入模块配置，与之后的 gamma 控制分开。对有 gamma 能力的芯片，正常 gamma 函数消费 DRM CRTC 的一维 LUT；没有 gamma 能力或未设 LUT 时直接退出。像素内容在模块中处理、配置有宽高，并不表示每个位置各有一份 LUT。
- 同一上游 [`mtk_disp_ccorr.c`](https://github.com/torvalds/linux/blob/1e61db4fe7c354e8414e0ea90424301678ab0d41/drivers/gpu/drm/mediatek/mtk_disp_ccorr.c#L83-L126)使用 CRTC 的九项 CTM 常数再量化，没有平面坐标。这是有实际消费者的全局颜色矩阵，而不是仅有函数名字。
- 历史厂商 [AAL20 驱动的 DRE/CABC 正常参数处理](https://android.googlesource.com/kernel/mediatek/+/android-mtk-3.18/drivers/misc/mediatek/video/common/aal20/ddp_aal.c#325)消费固定 29 项 DRE 滤波增益、CABC 限制和一个全局背光值；尺寸独立配置，不给出每个 (x,y) 的设备校准表。[MediaTek MT8365 技术说明，第 69 页](https://mediatek-marketing.files.svdcdn.com/production/documents/MT8365-AIoT-Application-Processor-Datasheet_v1.0_20210930_2022-04-18-183637_span.pdf#page=69)也明确 AAL 面向环境光和图像亮度自适应，另设全局 gamma。不能将历史分支外推到较新的 DRE3/Dimensity 9400 或 OnePlus 的专用模式，也不足以排除其他模块。

**取舍：** 适合作为防止把“控制区宽高”“名字有 gain”“可写 CTM”和真正二维增益混同的跨平台对照；未找到给 M4 使用的替代方法，不把框架移植或联发科设备操作安排给 Codex。后续优先找那些确有空间数据和输入契约的已用模块，不再从 AAL/CCORR 的渲染尺寸推断。