# Apple Silicon 内屏二维均匀度研究

**[J604 首次查增益时，背光是否已经运行](notes/2026-12-28-j604-first-gain.md)**　三次启动记录都支持 BLM 当时很可能已在运行，日志没有直接给出活动位。系统很可能已尝试回读 UCAL。按原厂代码离线回放，重复开屏不会让已运行的背光停机。在五个时点分别交付原表和 S3～S6 清零表，块 47 全部拒收，还会先清掉旧校准的有效标志。未对实屏写入。

**[J604 的 UCAL 容量与启动时序](notes/2026-12-27-j604-ucal-storage.md)**　137,720 字节的混合用户记录对齐后占 34 页，符合本机的容量配置，实际余量未知。三次原生启动中，原厂加载器在内屏首次报告开启后 12.165～33.747 秒才查询 UCAL。普通启动条件下的离线回放跳过块 47。较早的增益查询不等待背光停机，存在拒收并清除校准有效标志的风险。

**[J604 的 macOS 实机结果](notes/2026-12-27-j604-macos-live.md)**　普通应用可以取得内屏连接。Expert 拒绝缺少签名权限的客户端，块 47 的大小查询返回不支持。已生成本机对照副本，尚未下发。

**[J604 的 ADCL v5 用户记录与末轮 BCAL](notes/2026-12-27-j604-ucal-v5.md)**　离线生成的混合记录通过本机原厂加载器的正文校验，最后一次块 47 交付了 S3～S6 偏移清零版。背光及时停止活动时，后续 73 次 PRC 处理保留了这份表。按本机正常会话属性回放时会跳过 47。混合记录超出原版校准器的普通容量，真实存储、开屏时序和光学结果未验证。

**[原厂加载器最后读到的 EAN 用户记录](notes/2026-12-27-j604-ean.md)**　三次启动均查到 UCAL 长度为零。即使按完整校准的普通布局回放，用户记录产生的 75 次设块也没有块 47。校准日期、正文校验和背光采用哪份表各有独立的判断。

**[完整校准结束时，原厂块 47 何时会覆盖清零表](notes/2026-12-27-j604-loader-cycle.md)**　J604 离线回放区分了保存与退出后的两次开屏。普通保存不发块 47。退出后若加载器读到用户校准请求并取得原厂表，首项就是原厂块 47。清零表作为末次输入只在模拟中成立，原版校准器没有生成这份用户记录。

**2026-12-27 · [J604 内屏 BCAL 实机接收成功](notes/2026-12-27-j604-bcal-received.md)**　Aurora Linux 在关屏后、重新点亮前提交了 S3～S6 偏移归零的临时副本。DCP 明确报告接收成功。主观左右亮差减小，仍有残差。记录同时列出 LUS 报错和待验证的动态调光效果。

**刚进入 Aurora Linux？** 打开 [J604 内屏实验备忘](AURORA.md)。从克隆仓库、记录原版内核和拍摄对照图开始，再核对深睡唤醒时 DCP 的消息顺序。

目标：在不改写出厂校准的前提下，查明 M4 MacBook Pro 的内屏空间补偿是否存在可调用路径。区分实机观察、已读源码、其他产品类比与未验证假设。

先看 [J604 研究总图](RESEARCH_MAP.md) 和 [本机复核入口](validation.md)。硬件、原生 RGB 和软件光学证据的上下游关系在总图维护，原始实验在 [本机结果](LOCAL_RESULTS.md)，新增研究保留在 [研究日志](RESEARCH_STATE.md) 和 [接口记录](INTERFACES.md)。

- **原生 RGB 路线**：`ABG` 与宿主非合成增益图，先核对[目标内屏能力](experiments/display-gainmap-capability.c)，再找正常系统内容的生产路径。不能把 `CAGainMapLayer.contents` 当数据上传；[离屏阴性对照](experiments/carenderer-gainmap-layer.m)显示普通位图仍是叠色。
- **原生背光路线**见 [J604 逐屏原厂记录](evidence/local/2026-12-20-bcal/README.md)与[当前关闭和恢复条件](RESEARCH_STATE.md)。初始化能先写 `13860`，原表随后仍可重装。[块 47](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)在活动时先清软件有效位再拒收。尚未找到保留动态局部调光的可逆开关。
- **逐屏二维网格**：`DUCl` 从显示服务初始化时建立的产品属性提供器读取数据，再核对面板身份。身份不符会拒绝；尚未定位加密签名核验或用户写入路径。[调用链](https://github.com/nateafish/apple-display-uniformity-research/blob/a104da9bef62b0dad750f06f236395f7f35e38e8/INTERFACES.md)
- **内容相关的像素补偿**：`PCC/BRC` 重建背光后校正像素，与背光分区偏移和固定均匀度网格不同。两份 M4 镜像嵌入同样的 PSF 数据，固件也有独立校准输入处理；尚未确认内屏实际使用的供数支路。[静态证据](https://github.com/nateafish/apple-display-uniformity-research/blob/835777275e11f1ec4a16af9d0a78c0e75bf63ebf/INTERFACES.md)
- **可先验证的替代路线**：Core Animation 背景颜色矩阵已验证自有图层的 [二维 RGB 位图](experiments/carenderer-rgb-zones.m)、[P3 换基](experiments/carenderer-color-basis.m) 和浮点高光。[本机独立窗口实验](LOCAL_RESULTS.md)已在 26D5036g 上验证跨进程 SDR 空间衰减的合成读数，单窗要修正三张蒙版的叠放权重。尚待相机复拍与动态开销验证。

## 内屏边缘均匀度开关 `uniformity2D`

Stillcolor 记录的可见作用是轻微压暗屏幕边缘。J604 在 26D5036g 上已验证该布尔属性可以切换和恢复，能操作的参数只有开关。这个结果作为外围处理的接口记录归档，刘海下方左右亮差仍沿背光分区路径追查。[开关实机记录](evidence/local/2026-12-22-bcal/wpc-switch.md) · [Stillcolor 发布说明](https://github.com/aiaf/Stillcolor/releases/tag/v1.1)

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
