# Panasonic：量产投影设备可直接按区域和输入信号档调整 RGB

2026-12-20 18:30 北京时间。核对原厂 [Visual Software Suite 操作说明，第 60–61 页](https://eu.connect.panasonic.com/sites/default/files/media/document/2025-10/VSS_Inst-and-Ad_OI_DPQP1600WA_E.pdf#page=61)、[PT-RQ35K Flexible Correction 设备说明](https://bizpartner.panasonic.net/public/system/files/files/fields/field_file/psd/2022/07/06/rq35k_manual_en_1657098484.457.pdf#page=160) 和 [Geometry Manager Pro 7.1，第 79 页](https://bizpartner.panasonic.net/public/system/files/files/fields/field_file/psd/2024/09/02/GeometryManagerPro_ver.7.1_cn_1725249758.9899.pdf#page=79)。不把不同机器的功能组合成单台验证。无实机测试。

- LCD 机型适用的 PC Correction 步骤明确先选择输入信号级，可投同级测试图；然后新增数据、在投影区域中选择范围、输入 R/G/B 三个值；可以按信号级重复并保存。这里的输入信号级是被校正内容的条件，不是整机亮度滑杆，局部区域也不同于单一白点。原厂文档未给出相邻信号级如何插值、R/G/B 数字在线性光还是编码域、参数实际写到哪个图像芯片，不能叫它已证位置×灰阶三维 LUT。
- DLP 的 Flexible Correction 是设备的本地均匀度设置。原厂设备说明把几何绑定与非绑定分开：前者让区域随投影几何一起变，后者不随图形变，适合镜头固定的不均。还区分仅色度与亮度/色度。不同机型/工具支持有差别，部分需额外功能升级；这里不验证、不尝试。
- 与 [NEC](nec-spectraview-user-uniformity.md) 构成两类量产对照：NEC 让用户送给设备空间测量值、由机内引擎重算；Panasonic 提供显式区域、输入档和 RGB 的用户控制。不必把所有原生校准都理解为开放工厂表或能任意导入稠密纹理。
- 对 M4 的研究门槛：故障固定在玻璃附近时，校正也应固定于面板坐标。若未来出现窗口/视频帧绑定的正常 Gain Map，需分清其坐标是否跟着窗口移动或改变活动区域；即使能改 RGB，跟着内容走也不能普遍修正屏幕固定斑。现有 ABG 和 DUCl 没有已验证普通应用自定义路径，不凭投影器架构下结论。下一轮应回到 Mac 本身，用已知的正常数据组织证据定位坐标绑定，而不再收集同类商用手册。
