# 15:50｜一张纹理做逐通道衰减的现成实现：必须乘真实的目标背景

[X Render 原协议](https://keithp.com/~keithp/render/protocol.html)允许一个 mask 的各分量各有自己的遮盖率；[Pixman 固定版本中的 `combine_over_ca`](https://android.googlesource.com/platform/external/pixman/+/1176bdada62cabc6ec4b0308a930e83b679d5d36/pixman/pixman-combine32.c#1667)在 `OVER` 实际逐分量将掩膜取补后乘目标，再加被遮盖的前景。因此选 RGB 全为零、alpha 为 1 的黑源，RGB 掩膜 m 即让不透明目标的结果成为 `D*(1−m)`，黑位不抬起。它与 Steam Deck 用 α=0 加性的原语不同，也不是能拿普通透明窗口去改其余桌面。

算术独立复核：对 8 位 RGB 目标 (128,128,128)，遮盖码 (26,13,0) 得 (115,121,128)，反向遮盖码 (0,13,26) 得 (128,121,115)，黑为 (0,0,0)。五种掩膜码与所有 256 个输入码、三通道合计 3840 个单项计算，与同码定义的理想乘法相差不超过 0.4981 个输出码。这是算术模型，不是跑 Pixman 或 Metal 的实机结果，也不能从编码值误差推出线性光和色度误差。

**可迁移能力。** [Apple Metal color attachment](https://developer.apple.com/documentation/metal/mtlrenderpipelinecolorattachmentdescriptor)在应用自己拥有、已经画好内容的 render target 中允许用源 RGB 写入增益 g：Add 的源 RGB 系数设 Zero、目标 RGB 系数设 [SourceColor](https://developer.apple.com/documentation/metal/mtlblendfactor/sourcecolor)，alpha 使用源 Zero、目标 One。由此一次绘制可乘当前目标，不要求额外抓取桌面。该途径要看 attachment 格式和混合色域；普通 CAMetalLayer 的目标仍是自己那张表面，**Metal 支持不等于 WindowServer 提供真实窗后目标**。[W3C 的隔离组模型](https://www.w3.org/TR/compositing-1/#isolatedgroups)直观说明这点：若真实背景在自己的混合组外，乘到的是组内初始透明黑，不会得到跨窗乘法。这是抽象对照，不把 W3C 规范当成 WindowServer 实现。

若 LX-01 证明常量矩阵真能跨窗，优先找现有路径能否同时提供“真实窗后目标”和“三通道混合系数”，再考虑三图层串联；若正常交接只有标量 alpha，则仅换纹理或颜色格式无意义。未增加给本地 Codex 的实验，也没操作设备。