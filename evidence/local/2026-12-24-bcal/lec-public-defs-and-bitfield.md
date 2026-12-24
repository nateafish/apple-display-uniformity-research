# 同代 LEC 公开逆向资料与 J604 `0x6b4010` 位域核对

2026-12-24，Mac16,1／J604，macOS 27.4（26D5036l）。本轮检索公开逆向仓库、论坛与苹果专利，并把同代暂存 DCP（含 4096 字节头 SHA-256 `2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8`）的 `0x6b4010` 位域整理成逐位表。未重查诊断读回，未运行实机写入，未改动显示设置或原厂数据。

**结论：公开资料未给出 `0x6b8800` 的取表时点或 `0x6b4010` 的独立 S3～S6 旁路位。本机构建中，`0x6b4010` 的第 2～5 位仍严格绑定同一个 BCAL 有效标志，未发现任何独立旁路位。**

## 1. 公开逆向与苹果专利检索结果

| 来源范围 | 检索关键词与实际命中 | 对两个问题的帮助 |
| --- | --- | --- |
| AsahiLinux / `m1n1` / `aurora-silicon` | 公开仓库无 `0x6b4010`、`0x6b8800`、`0x6c0b40`、`UPBlock_PCC2DBlm_v5`、`mcpu_pcc2d_blm` 的寄存器定义。`aurora-silicon/linux` 内屏背光仍走 DCP RPC（`apple-panel-bl`）与上电恢复时序 | 未提供 LEC 内部取表时点或控制字位义 |
| 通用网页与论坛（`ledstrain.org` / GitHub Gists） | 仅见 `enableBLMSloper`、`enableLAC`、`BLMAHMode`、`iomfb_blm_row_x_talk_enable`、`iomfb_blm_single_phase_mode_disable` 等高层属性名及 RTKit 日志文本（如 `PCC2DBlm`） | 与本机已映射的非 PZA 位名一致，无 `0x6b4010[5:2]` 定义 |
| 苹果公开专利 | [US20190005898A1](https://patents.google.com/patent/US20190005898A1/en)（*Backlights with Dynamic Dimming Ranges*）描述低亮 PWM／高亮模拟电流双模与动态阈值；[US12548528B2](https://patents.google.com/patent/US12548528B2/en)（*Systems and methods for two-dimensional backlight operation*）描述基于目标／当前亮度与局部温度的斜坡过渡（sloping） | 仅提供架构级概念（对应拐点与 Sloper），无寄存器偏移、选表位或硬件取表／锁存时序 |

结合仓库已有跨代核对（[M5 与外接 T8150](../2026-12-21-bcal/pza-split-bits.md)、[13 份 DCP 与 DP865](../2026-12-21-bcal/pza-external.md)、[2020 Pro Display XDR](../2026-12-21-bcal/pza-legacy-xdr.md)）：外部公开固件里唯一确认的独立 PWM 增益／偏移开关位于 Studio Display XDR（DP865）的表号 `0x220`/`0x221` 控制路径，无法移用到 J604。

## 2. J604 `0x6b4010` 逐位核对（`26D5036l`）

DCP A64 代码区构造 `0x6b4010` 仅 5 处：`0x2c6f88`（LAC 读改写）、`0x2c8268` 与 `0x2c8520`（完整配置构造、掩码与写出）、`0x2c8610` 与 `0x2c8698`（同函数内相邻偏址计算基址）。完整 DCP 镜像的小端常量 `0x406b4010` 仅见于 `0x3c749c`（LCD M3 读取，只检查第 20 位）。

`0x2c82b4–0x2c82dc` 构造初始值 `0x11000 | (0x34 * v + (v << 3)) | (sloper << 20)`，随后 `0x2c853c–0x2c854c` 以掩码 `0x1117bc` 相与并插入第 6 位（LAC）后在 `0x2c8560` 写出。

| 位号 | 掩码 | 本机构建中的已知读写 | 与 S3～S6 独立旁路的关系 |
| --- | --- | --- | --- |
| 0～1 | `0x3` | 掩码清零，未见置位 | 未分配 |
| **2～5** | **`0x3c`** | DCP 由 `+0x1d0` 的同一个 BCAL 有效字节 `v` 算 `0x3c * v`；BLM M3 全部写回均保留 | **四位联动，无法单独拆出**；旧代 4 份逐位生成 DCP 同样复用同一次读取的 `v` |
| 6 | `0x40` | `enableLAC`（DCP `0x2c6fb4`、`0x2c854c`） | 无关（LAC） |
| 7 | `0x80` | AH 作业（BLM M3 `0x100c96–0x100c9a`）；掩码 `0x1117bc` 保留 | 跨作业使能位 |
| **8～9** | **`0x300`** | 包含在 DCP 掩码 `0x1117bc` 中，但 `0x2c82b4–0x2c82dc` 初始值与 BLM M3 均**从未置位** | 仅掩码保留位，无已知写入者或消费者 |
| 10 | `0x400` | LAS 作业（BLM M3 `0x100cbe–0x100cc2`）；掩码 `0x1117bc` 保留 | 跨作业使能位 |
| 11 | `0x800` | 掩码清零，未见置位 | 未分配 |
| 12 | `0x1000` | 固定置位（`0x2c82d0`）；BLM M3 挂起／恢复／停用（`0x105700`/`0x105738`/`0x105806`） | 全局 BLM／M3 门控 |
| 13～15 | `0xe000` | 掩码清零，未见置位 | 未分配 |
| 16 | `0x10000` | 固定置位（`0x2c82d4`）；BLM M3 作业启动（`0x100c6e–0x100c72`） | Mapper／LTS 作业使能 |
| 17～19 | `0xe0000` | 掩码清零，未见置位 | 未分配 |
| 20 | `0x100000` | `enableBLMSloper`（DCP `0x2c82b4–0x2c82c8`；LCD M3 `0x3c71b2–0x3c71b6`） | 无关（Sloper） |
| 21 | `0x200000` | `iomfb_blm_row_x_talk_enable`（BLM M3 `0x100ce6–0x100cea`） | 无关（RXTC） |
| 22 | `0x400000` | `iomfb_blm_single_phase_mode_disable`（BLM M3 `0x100e1a`/`0x100e5a`） | 无关（单相模式） |
| 23～31 | `0xff800000` | 掩码清零，未见置位 | 未分配 |

掩码 `0x1117bc` 实际等价于 `0x1117fc & ~0x40`：在完整配置中清掉第 6 位（LAC）以便重插新值，同时让第 8、9 位在正常初始化流程中始终保持为 `0`。

## 3. 对实机可逆关闭 S3～S6 的影响

- **关于 `0x6b8800` 何时取表**：公开逆向资料与专利均未给出 LEC 取表或锁存时序；现有静态证据只闭合到 DCP 逐字写出、M3 启动作业（`0x6b4068 = 1`）。
- **关于 `0x6b4010` 是否存在独立旁路位**：固件侧已知位（6、7、10、12、16、20、21、22）均非 S3～S6 独立旁路，第 2～5 位严格同开同关，第 8、9 位及未分配位没有任何已知软件置位点。因此**不具备直接拨动 `0x6b4010` 某个已知位来只关 S3～S6 的依据**，本轮未做任何实机位翻转试验。

## 复核命令

只读核对本地暂存 DCP 的 `0x6b4010` 构造、掩码、BLM M3 与 LCD M3 访问点：

```sh
PYTHONPATH=experiments .venv/bin/python -B experiments/lec-ctrl-bitfield.py
```

[复核脚本](../../../experiments/lec-ctrl-bitfield.py)
