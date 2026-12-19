# 跨平台对照：分区能力、逐帧命令、持久校准是不同证据

2026-12-19。下列材料是对照，不是 J604 支持这些接口的证据。

1. [Linux i915 eDP 源码](https://github.com/torvalds/linux/blob/master/drivers/gpu/drm/i915/display/intel_dp_aux_backlight.c)：能读取 TCON 分区能力，但已查 HDR 亮度回调只传一个整屏 level。读取能力位不等于能配置分区表。
2. [ATI US20250308471A1](https://patents.google.com/patent/US20250308471A1/en)：提议按帧发送分区亮度；表 17 给出示例。专利另说峰值、扩散数据及亮度映射可以作为只读补充参数。数据形式相近不等于写入权限和持续时间一致。
3. [Lattice CertusPro-NX 实板指南](https://www.latticesemi.com/-/media/LatticeSemi/Documents/UserManuals/1D3/FPGA-UG-02189-1-0-DisplayPort_Scaler_and_Local_Dimming_Demo.ashx?document_id=53940#page=7)图 2.1：eDP 传视频，独立 FALD 路径驱动 1296 个背光区，下一帧生效。它表明 eDP 面板能版本匹配、点亮或调亮，不足以表明分区命令也在 eDP，或可改出厂表。M4 已知内部 BCAL 仍应从自己的加载链验证。
4. [SIM2 实测附录 §4](https://backend.orbit.dtu.dk/ws/portalfiles/portal/57194821/thesisMain_final.pdf#page=114)：实验者在 LCD 透光时独立点亮一颗 LED，测光扩散；这与在 M4 屏幕上画一个亮点不同，后者会同时经过分区算法和 LCD 像素处理。现有相机图只能测试整条显示管线的可见响应，不能直接产出物理区号、单区 PSF 或 BCAL 偏移。

下一步不根据其他屏幕的旁路盲试 M4。保持 C106；本机等待下一次自然启动出现可用的原厂 BCAL 日志。