# Apple Silicon 内屏二维均匀度研究

目标：在不改写出厂校准的前提下，查明 M4 MacBook Pro 的内屏空间补偿是否存在可调用路径。区分实机观察、已读源码、其他产品类比与未验证假设。

先看 [当前接口索引](INTERFACES.md)；可复算的证据随 [研究日志](RESEARCH_STATE.md) 更新。**确认存在三系数增益图编码，并在目标内屏读到支持标记；尚未验证普通应用可在内屏写入自定义系数。**

- **原生 RGB 路线**：`ABG` 与宿主非合成增益图，先核对[目标内屏能力](experiments/display-gainmap-capability.c)，再找正常系统内容的生产路径。不能把 `CAGainMapLayer.contents` 当数据上传；[离屏阴性对照](experiments/carenderer-gainmap-layer.m)显示普通位图仍是叠色。
- **原生背光路线**：[J604 本机逐屏原厂记录](evidence/local/2026-12-20-bcal/README.md)含 56 × 36 区的 `BCAL`，已与两组白场照片对照，尚未确认当前应用状态。分区表有真实接收器，但在背光微控制器开启时被拒绝，不是日常实时 setter。与面板的 `DUCl` 位置网格分开记录。
- **逐屏二维网格**：`DUCl` 从显示服务初始化时建立的产品属性提供器读取数据，再核对面板身份。身份不符会拒绝；尚未定位加密签名核验或用户写入路径。[调用链](https://github.com/nateafish/apple-display-uniformity-research/blob/a104da9bef62b0dad750f06f236395f7f35e38e8/INTERFACES.md)
- **内容相关的像素补偿**：`PCC/BRC` 重建背光后校正像素，与背光分区偏移和固定均匀度网格不同。两份 M4 镜像嵌入同样的 PSF 数据，固件也有独立校准输入处理；尚未确认内屏实际使用的供数支路。[静态证据](https://github.com/nateafish/apple-display-uniformity-research/blob/835777275e11f1ec4a16af9d0a78c0e75bf63ebf/INTERFACES.md)
- **可先验证的替代路线**：Core Animation 背景颜色矩阵已验证自有图层的 [二维 RGB 位图](experiments/carenderer-rgb-zones.m)、[P3 换基](experiments/carenderer-color-basis.m) 和浮点高光。[本机独立窗口实验](LOCAL_RESULTS.md)已在 26D5036g 上验证跨进程 SDR 空间衰减的合成读数，单窗要修正三张蒙版的叠放权重。尚待相机复拍与动态开销验证。

## 首个实机线索：`uniformity2D`

在 Mac16,1、macOS 27.3（26C60）运行只读 IORegistry 查询，三个 `IOMobileFramebufferShim` 中，一个报告 `uniformity2D = true`、`calibrationType = 1`、`IOMFBBrightnessCompensationEnable = true`；另两个分别为 false、0、false。前者也呈现 `ColorElements`，其条目含 Colorimetry、EOTF、DynamicRange、PixelEncoding 等字段。暂不把这组色彩格式信息认作空间补偿数据。

`uniformity2D` 是布尔属性，不是增益表。它可能是能力描述、模式开关的镜像，或屏幕配置标记；目前未确认是哪个组件生产它、是否对应当前生效状态、以及处理在 DCP 还是面板侧。下一步先用内屏对应的显示服务连接关系核实该 shim 的归属，再查该属性的创建者与消费者，不尝试设置同名属性。见 [本机复核与成像实验](validation.md)。

## 目前可描出的管线

- **macOS 全屏亮度**：应用 → `DisplayServicesSetBrightness(displayID, float)`，已看到 [brightness 源码](https://github.com/nriley/brightness/blob/bbbe5a26cf8fc0496801c1af84cee9ba53f27a51/brightness.c) 的声明和使用。实参是整屏数值。未证明该符号到具体 DCP RPC 的一一映射。
- **Asahi 亮度**：Linux backlight → [dcp_set_brightness](https://github.com/AsahiLinux/linux/blob/201be96df5654336bdcbe1da2103f193d7a0b940/drivers/gpu/drm/apple/dcp_backlight.c#L202) → `calculate_dac` → 写入驱动的软件状态 → `dcp_backlight_update` → DRM atomic commit。所查函数输入是一个亮度值，无坐标。该源码支持标量通路，不能外推到这台 M4 可运行 Asahi。
- **DCP 接口迹象**：[m1n1 的协议定义](https://github.com/AsahiLinux/m1n1/blob/1c6e5d8914628250709350418546f6bdc426f8cd/proxyclient/m1n1/fw/dcp/ipc.py) 显示 `setBrightnessCorrection` 在两段版本分支都只有一个无符号整数；`set_matrix` 接收 3×3 矩阵；gamma 是定长缓冲区，不是已识别的二维接口。`set_block_dcp` 和 `get_block_dcp` 带有变长数据字段，但未知块职责；不能因为其能携带数据就认作校准入口。RPC 标签随固件变化。
- **面板端类比**：[Pro Display XDR](https://www.apple.com/pro-display-xdr/pdf/Pro_Display_White_Paper_Feb_2020.pdf#page=9) 和 [Studio Display XDR](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8) 的白皮书明确把逐 LED/分区校准数据与显示器 TCON 联系起来。两款外接产品不能证明 MacBook 内屏沿用实现。Apple 的 [PROLED XDR 技术资料](https://images.apple.com/macbook-pro/proled-xdr-display/pdf/PROLED_XDR_Display_Technical_Paper.pdf#page=7) 讨论的是 OLED，也不能当作 M4 Mini-LED 证据。
- **用户校准与维修**：[Apple 校准文档](https://support.apple.com/en-us/105101) 说明每屏出厂色彩校准、参考模式及色度亮度测量，没有给出用户上传位置相关增益图的接口。维修配对、屏幕识别、重用校准资产和用户可写空间表是四件不同的事。

## 现有遮罩基线（项目提供）

| 指标 | 原屏 | C106 补偿实测 | C107 补偿预测 |
|---|---:|---:|---:|
| 主体亮度变异系数 | 6.28% | 2.35% | 0.91% |
| 左右平均绝对差异 | 7.56% | 2.98% | 0.90% |
| 左右差异 P95 | 14.07% | 8.45% | 2.86% |

C107 未经相机复测便不作为实测。普通窗口遮罩、虚拟屏幕镜像和只重绘本应用的 Metal shader 都不等同于系统级末端滤镜。未验证的候选应分别检验 HDR、ProMotion、局部调光、实际捕获路径和性能；没有证据表明校准只覆盖角落，也没有证据将刘海附近差异定位为装配应力。
