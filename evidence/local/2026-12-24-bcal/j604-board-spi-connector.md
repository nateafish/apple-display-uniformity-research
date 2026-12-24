# J604 背光 SPI 的屏侧接收边界

2026-12-24，Mac16,1／J604，A3112，macOS 27.4（26D5036l）。沿既有 Mapper 发送路径查公开板级资料，并只读复核暂存 DCP 中的包头指令。目的在于把正常背光 SPI 接到同板连接器及屏侧接收器。

## 旧款板图把两组 SPI 分到了不同连接器

维修方公开的 A2485（16 英寸，820-02100，图号 051-05641）连接器图和实板记录，可将两组信号在旧板上分开。以图上的引脚号为准。

| A2485 连接器 | 对照结果 |
| --- | --- |
| JP900，BCON | 2／6／8／12 对应背光 SPI 的 CLK／MOSI／MISO／CS。4／14 另外接行／帧同步。供电也经过同一个连接器。 |
| JP600，eDP／TCON | 22／24／26／28 对应 TCON SPI 的 CS／MOSI／MISO／CLK。该连接器同时接 eDP 链路。 |

维修方在 A2485 启动过程中记录了两路时钟活动。图左的 JP900 已把背光 SPI 与供电分开命名，这给 J604 提供了优先查背光排线的正对照。启动活动没有交付逐帧区码。引脚、板号和接收芯片的结论只适用于所示 A2485。另一个 14 英寸 A2442 的实板维修记录独立确认了背光连接器和主板供电变换器的分工，未给出该板长包解码。 [A2485 实板与图纸说明](https://www.it-tech.com.au/a2485-820-02100-internal-display-power-on-sequence-2/) · [JP900](https://www.it-tech.com.au/wp-content/uploads/2026/08/a2485-820-02100-jp900-bcon-connector-schematic.png) · [JP600](https://www.it-tech.com.au/wp-content/uploads/2026/08/a2485-820-02100-jp600-tcon-display-connector-schematic.png) · [A2442 实板对照](https://www.it-tech.com.au/m1-pro-macbook-power-on-sequence/display-backlight-wireless-enables/)

## A3112 目前能定位到排线

A3112 的公开实板号为 `820-03129`。Apple 的同款维修资料把连接器 1、2、3 分别标为背光电源排线、摄像头排线和 eDP 排线。照片能定位主板侧的连接器 1，无法从照片读取引脚网名。零件目录把屏幕列为总成，A3112 对应 `661-41792` 至 `661-41795`。 [A3112 实板](https://www.nodefix.nl/en/post/macbook-pro-14-m4-a3112-with-liquid-damage-repair-and-data-recovery) · [Apple 连接器图与步骤](https://support.apple.com/en-us/120767) · [Apple 同款零件目录](https://support.apple.com/en-us/120927)

配件商将排线 `821-03087-A` 标作 A3112 等机型的背光排线，并有一份以四个 Apple 屏幕总成料号交叉标注的屏侧 PCB 商品照片。原始照片能辨认板形、排线和若干封装，芯片顶标及背光 SPI 的走线无法辨读。维修论坛中对 `820-03129-A` 原理图或 boardview 的请求也没有提供可核对的图。FCC 的 A3112 内部照片附件有公开索引，原始 PDF 这次返回 HTTP 403，没有用于识别芯片。 [排线商品线索](https://www.ebay.com/itm/327208167354) · [屏侧 PCB 商品线索](https://www.avenue-mac.com/en/product-page/carte-pcb-c%C3%A2ble-d-%C3%A9cran-lcd-nappe-macbook-pro-14-m4-a3112-a3185-a3401) · [同板 boardview 请求](https://vinafix.com/threads/820_03129_a.55583/) · [FCC 附件索引](https://fccid.io/BCGA3112/Internal-Photos/Internal-Photos-7731656)

在本机暂存的 J604 恢复设备树和正常启动 DCP 中，按不区分大小写的字节匹配查找 `JP900`、`JP600`、`20875-056E-01`、`SPI_DISP_BKLT`、`DISP_BKLT_LSYNC`、`DISP_2DBL_FSYNC`、`BKLT_BOOST_THROTTLE`、`PPVOUT_LUXE`、`SPI_TCON_CLK` 和 `BCON CONNECTOR`，均未命中。该检查只覆盖照录的旧板名，未取得 J604 的电气连线。结合本机已知的 DCP 片选和 AP `spi4/dp855` 配置，背光排线仍是优先查找位置，物理接收 IC 待同板证据确认。 [J604 片选与 DP855 短请求](bcon-receiver-boundary.md)

## 如何辨认正常出图载荷

本轮对暂存 DCP（SHA-256 `2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8`）调用 `experiments/pza_dp855_dispatch.py` 的 `blm_header`，复核 Mapper 内存包头首字节可为 `0x3c` 或 `0xb4`。已有打包对照的单相发送长度为 **4035 字节**，双相分别为 **2243 + 1795** 或 **2691 + 1347 字节**。每包扣除 3 字节头后，每帧合计 **4032 字节载荷**。这些是软件组包与发送描述符上的合计，尚无线上的采样说明本机采用哪个相位组合。 [发送描述符](current-report-spi.md) · [包长与相位档案](../2026-12-20-bcal/pza-inputs.md)

后续能改变判断的材料是 `820-03129` 匹配版次的连接器连线，或同一 A3112 总成从背光排线到屏侧首颗接收器的连通记录。若取得被动总线记录，需一起核对完整包长、片选边界及亮块变化对应的载荷变化。识别长包可以确认数据到达哪条线，接收端采用时点以及电流、PWM 的位域仍需独立证据。本轮未拆机、未采集总线、未更改显示设置或校准数据。
