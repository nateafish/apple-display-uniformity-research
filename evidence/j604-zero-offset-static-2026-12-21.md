# J604：保留局部调光时，能否只撤去 S3–S6 电流偏移？

**还没有定位到 J604 可独立选择 S3–S6 的硬件字段，也没有找到正常、可恢复的零偏移入口。** 最具体的独立位置是 DCP 在写出 S3–S6 之前的逐区选择；既有模拟证明它能隔离写入，但现有代码用同一份表头字段控制分区、轴和统计。硬件侧最值得找的是 **LEC/Mapper 首次实际取表**，不是 DCP 已写表、LEC 已受理作业或 SPI 已发完。在外接 DP865 发现的独立 PWM 偏移控制，不能移用到内屏 J604 的 DP855。

本轮只交叉核对私库 `main` 基线 `eb65c58139639dffb91902a0d9b3216eb43ba5db` 的记录、脚本、脱敏结果和公开资料。目标为 Mac16,1 / J604AP、M4、26D5036g。下列模拟和历史读数来自基线；本轮没有运行固件或模拟器、读取实机显示状态、提交校准、访问硬件、修改设置或测量性能。代码偏移、DCP 配置流偏移、M3 压紧文件偏移与 TCON 自身地址不是同一地址空间；以下均为定位证据，不是操作地址。

## 已闭合的软件链与还缺的硬件边界

| 层 | J604 静态定位 | 能确认什么，不能确认什么 |
| --- | --- | --- |
| 接收与共享输入 | BCAL 第 47 块 `0x2d7c4c`；`0x2d7e64` 写背光对象 `+0x19e`（电流点数）；样本起点 `+0xf9c`，有效字节 `+0x1d0`。[登记和点数追踪](local/2026-12-21-bcal/pza-switch-paths.md) | 同一个点数供轴 `0x2c92c0`、步长 `0x2c96b0`、统计 `0x2ccd38` 和逐区补零 `0x2c9828–0x2c9834`。后者为零走 `0x2c991c`，但未见正常入口能只给它另一个值。删电流轴不是隔离。 |
| DCP 写表 | `0x2c81f4`（完整配置）和 `0x2cf474`（静态重装）调用 `0x2c8da0`。S3–S6 的有效字由 `0x2c98b0` 写到流偏移区间 `[0x6b8800, 0x6be680)`，每区两个有效字加一个填充字；S1/S2 另在 `[0x6c0b40, 0x6d4640)`；`0x2c8f20` 向 `0x6b42c4` 写 20646。[写表和映射](local/2026-12-21-bcal/pza-reload.md) | 这是设备窗口写入，不是只写普通队列。流 `+0x18` 回调是在存储之后，返回值不参与选表，不是已识别的替换点。`0x2cf478–0x2cf480` 无条件清重装位；即使打包器没写分区表也会清，不能当回执。 |
| 共用控制字 | DCP `0x2c8294` 读取同一个有效字节，`0x2c82bc–0x2c82cc` 对布尔值产生 `0x3c` 或 0，`0x2c8560` 写流 `0x6b4010`；背光 M3 对应 `0x406b4010`。[四位来源](local/2026-12-21-bcal/pza-external.md) | 位 2–5 在已识别生产者中联动。清整个有效标志会走无效配置，20646 变为 13860，且可能保留旧区表。已识别的 M3 直接读取能分别解释位 6（LAC）、位 20（Sloper）；未找到分别判读位 2–5 或直接读取两个 PZA 表的消费代码。既不是四位的命名，也不排除专用电路直接读位。 |
| 每帧计算与发送 | M3 的 LEC 准备 `+0x1d58`、配置 `+0x217c`、提交 `+0x219a`，最终由 `+0xe3a` 向流偏移 `0x6b4068` 写 1；已有首次作业对照中，两组表均未被 M3 软件读写。LEC 完成后进入 `+0x21aa` 组包，`+0x22c8` 才进入 SPI 发送。[首个作业](local/2026-12-21-bcal/pza-first-lec.md) · [状态机](local/2026-12-21-bcal/pza-reload.md#lec-完成后才允许发送) | 多种作业共用这个启动写入；它证明提交，不证明首次取表、锁存或零码的物理含义。LEC 回调是 SPI 的前置条件，SPI 完成又比 LEC 晚，均没有 PZA 表号。 |

### 把 LED 驱动、DP855 和 DCP 分开

- **DCP 的上游 LED 路径也不是 S3–S6。** `DispTarget604` 的两路复制配置分别进入 BRC 与 BLM（`0x479600`、`0x479800`），正常都取 LED 通道 5。`0x479b00` 的 2016 项等值初始化是另一个增益表；不能把编码当实测单位增益。LED 旁路和 `ModeBlm` 改的是输入、许可或触发，未见切换到未加 PZA 的逐帧输出。[LED 增益与复制](local/2026-12-20-bcal/pza-led-gain.md) · [通道对照](local/2026-12-20-bcal/pza-channel.md)
- **同是 SPI，不等于同一条控制路径。** J604 的 DP855 X3090 与 J716 的 X3091 可定位短请求接收 `0x2450–0x25d6`（22 字节）及应用分派 `0x5310` / `0x52d8`。已解出的长候选在 X3090 的 `0x53ee–0x5426` 从串行存储读回；`0x58a` 的操作码为 `0x0b`，方向不是写。直接读寄存器的对照限于 TCON 自身 `0x40100000–0x4010ffff`，不能当 DCP 的窗口读回。[短请求和逐帧程序](local/2026-12-21-bcal/pza-dp855-dispatch.md) · [固定程序校验](../experiments/pza_dp855_dispatch.py)
- **数据量相同的数字不是数据同源。** DCP 侧的 4032 是 S3–S6 的**有效 32 位字数**，每区装四个 13 位偏移；M3 的另一处 4032 是 LEC 之后每帧两相合计的**载荷字节数**，单相含头是 4035 字节。短请求的 4096 是**串行存储读回上限**。表、运行输出、读回的单位、方向和时序各不相同。[打包对照](local/2026-12-21-bcal/pza-output-filter.md) · [LEC 到 SPI](local/2026-12-20-bcal/pza-inputs.md#送往-spi-的数据与电流统计分开)
- 已归属的 BCon 短命令和逐帧输出共用 M3 一处 SPI 传输实现；BCon 的 LUT 选择依据是 blink rate，失败只记录错误并继续，不能视为电流表的备用银行。[传输与失败分支](local/2026-12-21-bcal/pza-reload.md) · [固定 SPI 驱动定义](https://github.com/torvalds/linux/blob/3974a585be78a1dc90a19d5cf1846a99954e3842/drivers/spi/spi-apple.c#L20-L89)中的 `APPLE_SPI_IE_XFER`、`APPLE_SPI_IF_XFER`（`+0x130`、`+0x134`）及 `RXCOMPLETE` 位 0、`TXCOMPLETE` 位 1，与[本机完成通知](local/2026-12-21-bcal/pza-boot-switch.md#spi-完成通知在-lec-之后)相符。[Apple 2024 款 14 英寸维修资料](https://support.apple.com/en-us/120767)把背光电源排线和 eDP 排线分列，但不是引脚图，不能把这条 SPI 自动接到主机看到的 DP855。**现有证据未识别 J604 下游 LED 驱动器的料号、连线、寄存器及是否另有校准。** 要把替代位置移到 LED 驱动侧，必须证明该字段绕开的是 DCP 写入过的同一 S3–S6 项，而不只是改变输出电流或 PWM。

## 跨代：阳性对照成立，不能外推到 J604

| 对照 | 可定位的独立证据 | 对 J604 的适用边界 |
| --- | --- | --- |
| **A3348 Studio Display XDR，DP865** | Apple [23D8128 更新包](https://updates.cdn-apple.com/2026SpringFCS/patches/696-43289/89370E24-29FD-4E88-BF3B-2883694D01C4/com_apple_MobileAsset_DarwinAccessoryUpdate_A3348/efb7ff0b4b49018d09dd00242f8ee16232bcf208.zip) 的 `DP865/.../banyan.uarp`、`blfw`：`0x2dca` 分派。选择 10 写 `0x444003a0`，增益表号 `0x220` 比较于 `0x6d54`，表头失败写同一目标（`0x6ddc`）。选择 12 写 `0x44400480`，偏移表号 `0x221` 比较于 `0x6f46–0x6f4c`，表头失败在 `0x700e` 清同一目标；载荷长度参数 `0x38400`。选择 9 写 `0x44400360`，`0x63b0` 读回且 `0x6cba` 在增益初始化中检查该字；选择 11 功能仍未定。[源成员与摘要](../experiments/pza_external_sources.json) · [指令记录](local/2026-12-21-bcal/pza-external.json) · [CUR 对照](local/2026-12-21-bcal/pza-hw-control.json) | PWM 增益与 PWM 偏移的独立分派、目的地和错误目标都能追到；不是同一字的四个猜测位。`CUR` 影响至少一个增益初始化分支，不能从名字推成 S3–S6 独立旁路。Apple [技术白皮书第 8 页](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=8)所述为外接屏 2304 区 TCON，不是 J604 的 2016 区。 |
| **J604 DP855，及 M5 恢复包** | [24B2083](https://updates.cdn-apple.com/2024FallFCS/fullrestores/072-12302/3786987A-AD94-4BFB-81B8-56D3841CA81B/UniversalMac_15.1_24B2083_Restore.ipsw)、[26C62](https://updates.cdn-apple.com/2026FallFCS/4686dae0-e307-41d0-91de-505318423d84/UniversalMac_27.3_26C62_Restore.ipsw) 清单所列 J604 `Firmware/DP855/X3090/X3090.bin` 摘要相同；X3091 是另一板型对照。26C62 T605x 的流 `0x798020`、T8142 的流 `0x6b8010`，各有三处已识别 A64 写入；两段 M3 共 22 处直接写入均保留位 2–5。[M5 指令与清单差分](local/2026-12-21-bcal/pza-split-bits.md) · [固定成员](../experiments/pza_sources.json) | M5 仍在已知写入点用同一有效值生成四位。26C62 的 J716 与 K114/K116 可共用 DCP 摘要，却分别列 DP855/X3091 和 Ixora；由此可见芯片、解析器乃至固件映像相同，均不足以证明面板端功能相同。X3090 的已检查代码无 DP865 `0x4440xxxx` 的直接地址构造，只排除原样复用，不能排除重定位或其他消费者。 |
| **外接 T8150，及旧款 A1999** | 23D8128 两外接型号共用 T8150 DCP，但各有 DP865、DP835 的面板成员；T8150 的 BCAL/BLAH 描述符长度与 M5 相同而调用号各少 1。旧款 A1999 Apple [1D14 更新包](https://updates.cdn-apple.com/2020/patches/001-88117/BD41C2A1-A926-4656-8249-EA4094214EEB/com_apple_MobileAsset_MobileAccessoryUpdate_A1999-19G_EA/2406745b4affd224462f0a37a37b82edfb060a99.zip)，Cabal `0x4cce`/`0x4d1e` 写 `0x48000008`，保持同样禁用 Trinity 时只变第 5 位，诊断说的是 3×3 旁路。[编号对照](local/2026-12-21-bcal/pza-split-bits.md) · [旧外屏证据](local/2026-12-21-bcal/pza-legacy-xdr.md) | 解析器编号相邻与描述符等长不连到 DP865 选表。旧款独立背光程序也存在两个可各自切换的工作位置，但未连到逐区电流表；两个对照都不能给 J604 位 2–5 命名。 |

### 专利对照：电流消费者、中性值和旁路是三件事

| 公开设计 | 已公开的生产者、选择或消费者 | 对 J604 的判据 |
| --- | --- | --- |
| Apple [US20220084477A1](https://patents.google.com/patent/US20220084477A1/en#description)，图 7–8、17–20，[0098]–[0111]，对应授权 [US11967290B2](https://patents.google.com/patent/US11967290B2/en) | 背光系统 21、控制器 20、行/列驱动 52/54 给 LED 18 供电。老化逻辑 72 用温度、电流、占空比及历史因子生成 220；**图 20 步骤 264** 明确以 220 作用于实际供应电流，举例为相乘。 | 这是电流消费者的阳性例，不是仅有名为 current 的寄存器。但它是独立生成的老化因子，没有 J604 四点表、选择字段或取表时序。该乘法下中性值是 1，0 是零电流，不是关闭补偿。 |
| Apple [US20220415271A1](https://patents.google.com/patent/US20220415271A1/en#description)，图 5、7–9，[0049]–[0060] | 控制电路 16 由图像算逐 LED 目标及 PSF 数据 80；测量得到 82；可单用 80 或单用 82，仍向 LED 38 送局部背光目标（步骤 96）。按白点选存储的 82 集合也有明确说明。 | 辨认了可分开的校正数据源，不等于已识别运行时可操作的独立开关。省略测量输入或换白点都不证明把电流偏移赋零。 |
| Apple [US20220068238A1](https://patents.google.com/patent/US20220068238A1/en#description)，图 7、10，[0046]–[0052] | BRC 继续使用内容驱动的分区亮度估计 118，可选 XYZ→RGB 3×3（226）或只处理 Y；all-on 236 仅是归一化参考。末端是像素修改器 242。 | 保留局部调光且省略 3×3 在这里说的是像素处理，不是电流表中性编码。由术语相似不能把这条专利接到旧 XDR 的地址或 J604 的第 5 位。 |
| Radiant [EP4379704A1](https://patents.google.com/patent/EP4379704A1/en#description)，图 3、12，[0024]、[0031] | 真正区分按校正因子输出的 S310 与送原驱动电流的 S1204，由测得的均匀度触发，未证明逐帧内容调光。 | 原电流旁路是一个可证伪的对照；不能把该选择条件当 Apple 命令。 |

### 公开驱动对照：区分已实现的选择、只有定义的字段和逐帧载荷

| 对照 | 可定位的行为 | 不能推出什么 |
| --- | --- | --- |
| **TI TLC5940，独立电流数据源** | [TI SLVS515D 表 3、式 (7)、图 14–17](https://www.ti.com/lit/ds/symlink/tlc5940.pdf#page=18)：在同一灰度 PWM 模式，`DCPRG` 低/高分别取 EEPROM / DC 寄存器；`VPRG` 区分 DC 写入和灰度数据，`XLAT` 锁存。DC 每颗 96 位，灰度帧 192 位；DC 数据可锁存而不要求 `BLANK` 为高，灰度数据应在灰度周期末锁存。EEPROM 的出厂 `0x3f` 对共用 `Imax` 为满量程，不代表实际存值；DC 与灰度易失寄存器上电未定，`DCn=0` 是零电流。开源驱动 [`tlc_setDCfromProgmem`](https://github.com/PaulStoffregen/Tlc5940/blob/54c4315c84201e731f6008276858defb560ad61e/tlc_progmem_utils.h#L85-L118) 与 [`Tlc5940::update`](https://github.com/PaulStoffregen/Tlc5940/blob/54c4315c84201e731f6008276858defb560ad61e/Tlc5940.cpp#L233-L264) 分开送两类数据；[`tlc_dcModeStart/Stop`](https://github.com/PaulStoffregen/Tlc5940/blob/54c4315c84201e731f6008276858defb560ad61e/Tlc5940.cpp#L420-L436) 显示切换装载模式会取消等待中的灰度锁存。 | 有明确来源选择和消费时序，是结构正例。该开源驱动没有实现 `DCPRG` 的运行时来源切换，不能保证过渡帧不变。也未连到 J604 或四点偏移。 |
| **ISSI IS31FL3741，独立电流写入** | [ISSI 手册 Rev. 0B，表 7–12、式 (3)](https://media.digikey.com/pdf/Data%20Sheets/ISSI%20PDFs/IS31FL3741.pdf#page=11)：页 0/1 的 PWM 控占空比，页 2/3 的 `SL` 控峰值电流，页 4 的 `GCC` 与 `SSD` 分别改全局电流和输出许可。[Adafruit 的 `setLEDscaling` 与 `setLEDPWM`](https://github.com/adafruit/Adafruit_IS31FL3741/blob/43fbdcf44e754df9ff432bfbbecc2dd65f69c6e2/Adafruit_IS31FL3741.cpp#L254-L296)实际写不同页。 | `SL=0` 是零峰值电流，`0xff` 也只是 `255/256`；把电流表写成常量不是在消费者中独立旁路。总线确认不是整组或逐帧采用的回执。 |
| **TI LP5860 与 iW7027，两个反例** | LP5860 有独立 [DC 寄存器图 §2.12](https://www.ti.com/lit/pdf/SNVU786#page=145)，但所查 Zephyr 文件只[定义 `LP586X_DOT_CC_ADDR`](https://github.com/zephyrproject-rtos/zephyr/blob/6483cce27d47ec98b169e9a7a7705e07a2c749c0/drivers/led/lp586x.c#L69-L77)，[亮度写路径用 `DOT_PWM_ADDR`](https://github.com/zephyrproject-rtos/zephyr/blob/6483cce27d47ec98b169e9a7a7705e07a2c749c0/drivers/led/lp586x.c#L113-L170)。Amlogic 的 iW7027 [回调 `iw7027_smr`](https://github.com/osmc/vero3-linux/blob/bcdf3519c2c676103bc0070dfeb956b2ddc08975/drivers/amlogic/display/backlight/aml_ldim/iw7027_bl.c#L365-L435)向 SPI `0x40` 送 20 字节分区亮度，全黑路径也写同一位置。 | 符号存在不等于驱动有生产者或消费者；逐帧亮度置零也不是归零校准。iW7027 的后续模拟/数字驱动细节不能由包布局推出。 |
| **公开 Apple 驱动，仅排除已查路径** | Asahi [固定版本 J604 DTS](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/arch/arm64/boot/dts/apple/t8132-j604.dts#L12-L41)的 `fpwm1` 是键盘背光，[DCP 匹配表](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/drivers/gpu/drm/apple/dcp.c#L1384-L1407)没有 T8132 专用项。该分支的 [`dcp_set_brightness`](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/drivers/gpu/drm/apple/dcp_backlight.c#L203-L218)只计算一个 DAC 字，[交换消息](https://github.com/AsahiLinux/linux/blob/8488d50bbc52ada419f972adb8625a20d0d096a5/drivers/gpu/drm/apple/iomfb_template.c#L1416-L1425)用 `bl_value`、`bl_power` 携带。 | 设备树或公开驱动的覆盖范围不是硬件缺功能的证明。换亮度或重新上电也不是按区选 S3–S6；以上公开 LED 控制器均未与 J604 绑定。 |

## 两条保留路线和果断排除的假阳性

1. **优先：证明独立消费条件，或找到电流组写出前的正常选择。** [既有补零复核](local/2026-12-21-bcal/pza-output-filter.md)只改变 2016 区的 4032 个有效电流字，与原厂相比 S1/S2、20646、轴和 35 个统计字均保留，位 2–5 没有变化。它证明可把 *写出的偏移* 独立变为零，不证明现有系统能要求这么做，也不证明硬件如何解释这些零。需要定位 J604 的正常生产者到逐区分支，或把有定义的字段连到首次实际取表的选择节点。候选若同时改 S1/S2、全局曲线、轴或统计，或停掉 LEC 或逐帧输出，即被否定。
2. **保留但不推进：整块分阶段交付，仅作软件侧的条件对照。** [只改电流组的模拟](local/2026-12-21-bcal/pza-current-only.json)显示：单次提交同轴零样本，启用时两个统计字变化；先以仅 S3–S6 为零的样本打包、启用前放回原样本，则轴、表外静态输出与启用写入保持原状，并留下重装请求；下一次完整配置重写原表。与之相比，[早先全零分阶段试验](local/2026-12-21-bcal/pza-staging.md)虽保住 35 个统计字，却把 **S1/S2 也清了**；左右镜像的电流样本也不是零偏移。分阶段仍要求有正常入口能在同一对象上保证「接收仅电流组为零的整块 → 静态打包 → 接收原整块 → 启用」，且后两步之间没有意外重装，首次实际取表仍采用目标配置。现在没有这个入口。普通帧更新不处理这个重装请求，不是替代控制；撤销归零还必须真重写并再次采用原表，不能只撤销选择。

第 47 块的已知备选**传输路径不构成备选设置能力**：[AP A491 与 UPPipe2 A119](local/2026-12-21-bcal/pza-dispatch.md)共用 `0x2754b0`，第 47 块只登记整块设置（无中止）；主机缓存分支只对第 2 块，且 `0x290350` 可在上电后由固件自行进入启用。iBoot 向 `disp0-service` 送第 7 号整包资源；Expert 属性 `display-data-adcl` 的重读和启动资源都进入 `0x1c4484`，本机正常 Expert 发布方仍未知。BrightnessControl 的 490 字节是该内联方法的限制，不是整个协议的上限；原厂加载器正常走帧缓冲整块。活动态接收器 `0x2d7c68` 先清有效字节、`0x2d7c6c` 才检查活动；失败可能改变状态，不是无效试探、更不是回退。[Provider](local/2026-12-21-bcal/pza-provider-route.md) · [主机与 iBoot](local/2026-12-21-bcal/pza-host-publisher.md)

另外可用作排除的对照：

- **LAC、Sloper 和温度不是电流表**：位 6、位 20 及独立的 18×18 温度表均有自己的数据入口或消费者。Sloper 独立写零的 `0x6b5644` 是附加行组选择，不是逐区表。邻近的第 54/55 块是 LUS 行缓冲；第 57 块的目标在 PZA 样本前结束。PL/RXTC 可跳过但 LEC 仍启动；WDMA 对照是统计写回，SPI 完成是传输。[温度](local/2026-12-21-bcal/pza-temperature-route.md) · [相邻输入块](local/2026-12-21-bcal/pza-indirect-inputs.md) · [传输与同步](local/2026-12-20-bcal/pza-link.md)
- **无重装不等于零；待机、供电和全屏亮度都不是隔离开关**：无有效表或跳过重装可能留下旧表；完整配置、唤醒静态配置可重写保留在 DCP 对象中的原样本。M3 待机快照保留行组和缩放，未保存 PZA 选择，通用启动完成也没表号。整屏电流、亮度标量、背光帧计数、旧光学照片、甚至 LEC/SPI 成功都不能单独辨别某帧是否使用 S3–S6。另一个公开反例是 Studio Display XDR 的医疗预置，Apple [白皮书第 13 页](https://www.apple.com/studio-display-xdr/pdf/Studio_Display_XDR_Technology_Overview_White_Paper.pdf#page=13)明确说 “local dimming is disabled”，即使画面更均匀也不满足目标。[启动与唤醒](local/2026-12-21-bcal/pza-boot-switch.md) · [M3 初始化](local/2026-12-21-bcal/pza-power-tail.md) · [读数边界](local/2026-12-21-bcal/pza-readout-scope.md)

## 何种新证据才会改变结论

1. **身份和功能**：同一 J604 构建的可信寄存器定义、数据流或硬件说明，指出首次实际取用 `[0x6b8800, 0x6be680)` 的消费者，给出选择字段、取用/锁存时机和表外保持条件。若只指向通用初始化、队列完成、整帧 SPI 或 PWM 增益，就排除该候选；若只知道写表地址，则仍缺消费者。若同构建证实 LEC 在组包前已消费这组偏移、DP855 只收处理后的分区输出，即排除「DP855 选择原 S3–S6 表」的路线。
2. **独立与可恢复**：需要明确正常交付者和范围。原状、仅电流组旁路或零编码、原样恢复三个条件可独立区分，S1/S2、20646、轴计数与轴点、35 个统计字逐项相同，且逐帧 LEC、SPI 和移动亮块的分区响应仍工作。用同一输入的不同电流工作点，防止某一工作点恰好已有零偏移；保留刘海近区和同高外区作为成对对照。一个有效字变化、亮度变化或回执不是应用证明。没有可靠读回时，不能以整屏统计替代同帧空间采用证据。
3. **生命周期**：候选必须区分冷启动、首次 LEC 取表、活动帧更新、唤醒重装和撤销后的首次取表。若任一完整配置绕过该选择、恢复只改标志而未重写，或恢复后首个消费者仍见零表，都不能称为可逆路径。

这三项是未来证据门槛，不是本轮实机步骤。当前应优先查同代 LEC/Mapper 消费或专门的电流组输入；在没有这些证据之前，不把外屏命令、普通亮度、BCon LUT、全局待机或整包装载当 J604 开关。
