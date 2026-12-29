# J604 背光 LAC（块 60）/ LAH（块 59）与 `IOMFB_bics_daemon` 路径静态核对

2026-12-30 · `Mac16,1`（J604 内屏，M4，macOS 27.4 / `26D5036l`）· 纯只读静态逆向与 Unicorn 离线回放

接续 [实机 LAC 补偿为零](../evidence/local/2026-12-20-bcal/lac-pza.md)、[J604 的 LEC 寄存器与实际分区输出](2026-12-27-j604-lec-registers-output.md) 及 [资源 9 与 iLAC 交付顺序](2026-12-28-j604-linux-ilac-after-adcl.md)。本文评估能否绕开原厂 BCAL（块 47），转而利用背光老化补偿表 `LAC`（块 60）或历史表 `LAH`（块 59）抹平刘海附近约 `8%～9%` 的左右亮差，同时保留原厂 BCAL 的 `20646`、S1/S2、35 项统计与动态局部调光。

全部核对仅读取磁盘上的系统二进制、plist 及 Preboot 暂存固件/内核映像，并在私有 Unicorn 内存中离线回放，不接触运行中守护进程、显示块或任何硬件持久文件，不包含逐屏原始数据或序列号。可复跑验证脚本见 [j604_lac_bics_static.py](../experiments/j604_lac_bics_static.py)。

## 总结判定（GO / NO-GO）

| 运行环境 | 判定 | 决定性依据 |
| --- | --- | --- |
| **原生 macOS**（SIP 与 AMFI 开启、零售熔丝 `Mac16,1`） | **NO-GO（四层死锁）** | 1) 内核 `s_set_block` 将块 59/60 锁死给 `iomfb_bics_daemon` 私有 entitlement；2) 持久化介质（`/System/Volumes/Hardware/` 与 NVMe EAN `'iLAC'`/`'rLAS'`）分别受 `iSCHardware` SIP 卷和 `AppleNVMeEAN.allow` 保护，且守护进程 XPC 无写入入口；3) 开机后 DCP 内 `LACS+0x5e0` 位 2 与 `LACS+0x20` 均已置 1，零售机 `LACS+0x6c8`（`iomfb_lacs_test`）被熔丝门控 `0x33b420` 锁为 0，运行期重写块 60 直接报 `0x80000100`，重并块 59 被忽略；4) 即使开机前改了 `LAC`，`IOMFB_bics_daemon` 每 48 h 周期任务仍会用 `LAH` 重算覆盖 `LAC`。 |
| **独立实验卷（macOS SIP/AMFI 关闭）或 Linux** | **有条件 GO（仅限纯 RAM 的块 59 + `update_lac` 路径）** | 协议与固件**无加密签名、无 HMAC、无单调递增校验**（仅有 32 位 `ror15-xor` 校验和）；硬件确有独立的 36×56 12 位正向增益表（`0x6e1840..0x6e27fc`），不碰原厂 BCAL 且支持亮屏热更新。最干净且不污染主系统的落点是**完全不碰 EAN 和 `/System/Volumes/Hardware`**，趁 `LACS+0x20 == 0`（iBoot 不会合并 `rLAS` 到 DCP；Linux 无 `IOMFB_bics_daemon`，实验 macOS 卷需阻止该守护进程先合并）一次性写入逆幂律合成 `LAH`（块 59）再触发 `SetParameter(0xc)`（`update_lac`），重启即彻底复原。 |

---

## 1. `IOMFB_bics_daemon` 的权限、存储位置与校验机制

### 1.1 签名、Entitlements 与 LaunchDaemon 配置

- **二进制**：`/usr/libexec/IOMFB_bics_daemon`（Universal `arm64e` + `arm64e.x1`，Apple 平台签名 `platform-application = true`，`Identifier = com.apple.IOMFB_bics_daemon`）。
- **关键 Entitlements**：
  - `com.apple.private.iomfb.set-block = true`
  - `com.apple.private.iomfb.set-block-client-profile = "iomfb_bics_daemon"`
  - `com.apple.AppleNVMeEAN.allow = true`
  - `com.apple.rootless.volume.iSCHardware = true`
  - `com.apple.security.iokit-user-client-class = "IOMobileFramebufferUserClient"`
  - `seatbelt-profiles = ["iomfb_bics"]`
- **Plist（`/System/Library/LaunchDaemons/com.apple.iomfb_bics_daemon.plist`）**：
  - `RunAtLoad = true`，开机即运行 `LACSDaemon::startup()`（`0x10001849c`）。
  - 周期 XPC Activity `com.apple.iomfb_bics_daemon`：`Interval = 172800`（48 小时）、`GracePeriod = 43200`、`Repeating = true`、`AllowBattery = false`、`RequireScreenSleep = false`。
  - 暴露两个 MachService：`com.apple.iomfb_bics_daemon.migration`（`0x1000484c0` 表含 5 条：`StartMigration`、`FinishMigration`、`GetMigrationState`、`TakeDCPPowerAssertion`、`ReleaseDCPPowerAssertion`）与 `com.apple.iomfb_bics_daemon.control`（`0x1000484e0` 表仅 1 条：`FactoryClearAllBICS`，非内部构建在 `xpc_factory_clear_bics` 直接拒绝）。**无任何 XPC 命令可用于注入 `LAH` 或 `LAC`。**

### 1.2 持久化位置与启动/周期流程（`arm64e` 切片）

- **工作目录**：入口 `0x1000014d0` 先尝试 `chdir` 到 `0x100048468`（`/System/Volumes/Hardware/`，本机挂载于 APFS 硬件卷 `/dev/disk1s3`）；失败时才回退创建/切换至 `0x100048460`（`/private/var/iomfb_bics_daemon`）。
- **文件名表（`0x100044760` → 对象 `+0x178`）**：`history`、`.history`、`lac`、`.lac`、`test_lac`、`.test_lac`。
- **NVMe EAN 备份**：`0x100018478 → 0x10000ee80` 查询 `IODeviceTree:/defaults` 的 `ean-storage-present`（本机 J604 存在该属性），通过 `AppleNVMeEAN` 读写两个 FourCC 键：
  - `LAH` 备份键：**`'rLAS'`**（`0x724c4153`，见 `0x100018d9c`、`0x100019614`）
  - `LAC` 备份键：**`'iLAC'`**（`0x694c4143`，见 `0x100018f7c`、`0x100018acc`）
- **启动上传顺序（`LACSDaemon::startup`, `0x10001849c`）**：
  1. `0x1000184c8`：读块 63 状态（214 字节写入对象 `+0x1a8`）。
  2. `upload_lah`（`0x100018548`）：若块 63 偏移 `0xd5`（`+0x27d`）位 0 为 1（已合并）则跳过；否则**先读文件 `history`**（`0x100018b24`），损坏（返回 `0xe0000001`）则改名为 `history_%R_%F` 并回退读 **EAN `'rLAS'`**（`0x100018d48`），通过后调用 `IOMobileFramebufferSetBlock(fb, 59, ...)`（`0x1000186f8 → 0x100013fa8`）。
  3. `upload_lac`（`0x1000187ac`）：
     - 若块 63 首字节（`+0x1a8`）**位 1** 为 1（仅测试模式），优先读文件 `test_lac` 并无视位 0 直接写块 60。
     - 否则若块 63 首字节**位 0** 为 1（例如 iBoot 已通过资源 9 `iLAC` 部署就绪），直接返回 0 跳过上传。
     - 否则**优先读 EAN `'iLAC'`**（`0x100018f28`），失败再回退读**文件 `lac`**（`0x100018b24`），通过后调用 `IOMobileFramebufferSetBlock(fb, 60, ...)`（`0x100018994`）。
     - 若上述均无有效数据返回 `0xe0000001`，`startup()` 在 `0x100018524..0x100018534` 调用 `update_lac()`（`IOMobileFramebufferSetParameter(fb, 0xc, 0, 0)`，`0x100018a44`）并保存 `lac` 文件（`backup = 0`）。
- **周期覆写行为（`vtable[5]`, `0x100019680`）**：每 48 小时任务触发后按顺序执行：`save_lah(backup=1)`（同时写 `history` 文件与 EAN `'rLAS'`）→ **`update_lac()`（`SetParameter 0xc`，命令 DCP 按当前 LAH 重算 LAC）** → `save_lac(backup=1)`（同时覆写 `lac` 文件与 EAN `'iLAC'`）。这意味着**只篡改 `lac` / `'iLAC'` 而保留原 `LAH`，会在下次周期任务中被自动冲回原值**。

### 1.3 校验机制（无加密签名/HMAC/单调校验）

在 `0x100018b24`（文件加载）、`0x100018d48`（EAN `'rLAS'`）与 `0x100018f28`（EAN `'iLAC'`）中，完整核对流程仅有 4 项：
1. **版本检查**（`0x100002f20`）：仅接受 `version == 1`（14 字节头），EAN 路径额外要求 `version <= status_supported_version`。
2. **长度检查**（`0x100002f34`）：总长必须满足 `align4(14 + panel_id_len + elem_width * count) + 4`（36×56 `LAC` 为 `align4(14 + 18 + 4032) + 4 = 4068` 字节；`LAH` 为 `align4(14 + 18 + 16128) + 4 = 16164` 字节）。
3. **面板标识比对**（`0x100002fa4`）：仅做 `strncmp`，与块 63 返回的 18 字节面板 ID 一致即可。
4. **32 位非加密校验和**（`0x100002fe4`）：按小端 32 位字遍历尾 4 字节前全部数据，每字执行单条指令 `eor w8, w9, w8, ror #15`（即 `acc = ror32(acc, 15) ^ word`）；而且在 `0x100018c58`/`0x10001907c` 若块 63 首字节位 1 为 1 还会跳过该校验。**全程不存在签名、HMAC、SEP 参与或 LAH 单调递增检查。**

---

## 2. 内核权限检查与 DCP 块 59 / 60 写入路径

### 2.1 内核 `IOMobileFramebufferUserClient` 门控（`26D5036l` kernelcache）

| 内核地址（去 `KC` 基址） | 符号 / 数据 | 核实行为 |
| --- | --- | --- |
| `0xae989f8` | `IOMobileFramebufferUserClient::s_set_block` | 调用 `isSetBlockEnumAllowed(task, block, client_type, profile_idx)`（`0xae98a50`），失败返回 `0xe00002c1` (`kIOReturnNotPrivileged`)。 |
| `0xae95d70` | `detectSetBlockClientType` | 读取 `com.apple.private.iomfb.set-block-client-profile`，与 `0x862e648` 的 5 个常规 profile 比对：`["backboardd", "windowserver", "iomfb_fdr_loader", "iomfb_bics_daemon", "thermal_monitor"]`。另有 `0x862e670` 的 2 个调试 profile（`iomfb_internal_tool`、`factory_toolbox`），受 `_kern_config_is_development`（`0xae95e04`）门控。 |
| `0xae965ec` | `isSetBlockEnumAllowed` | 除 `_PE_i_can_has_debugger` 门控的 `iomfb_set_block_debug=1`（`0xae96064 → 0xae92204`）外，对 `client_type == 1` 查 `0x862e680` 白名单表，命中后再调用 `_IOTaskHasEntitlement(..., "com.apple.private.iomfb.set-block")`（`0xae966b4`）。 |
| `0x7b1baec` | `profile[3]` (`iomfb_bics_daemon`) 白名单 | 11 个块：`[13, 14, 136, 137, 59, 60, 167, 175, 177, 179, 187]`。**块 59 与 60 仅归属此 profile；块 61 与 63 不在任何常规 profile 中。** |
| `0xae98f98` | `s_set_parameter` | 仅对参数 `0x11`（`gain-map-access`）、`1`（`dfr.brightness-access`）与 `0xb` 做特殊处理；参数 `0xc`（`request_lac_update`）与 `0xd`（`request_lah_reset`）直接转发 DCP，但二者不能注入外部数据。 |

### 2.2 DCP 块 59 / 60 / `deploy_lac` 回调与 `BLM+0xc0` 约束（`26D5036l` DCP，去头 4096 字节偏移）

块登记位于 `0x2cff10`（块 59：`get=0x2d44a4`、`set=0x2d4220`）与 `0x2cff78`（块 60：`get=0x2d3fb0`、`set=0x2d3e10`）。

| DCP 入口 | 路径 | 是否因 `BLM+0xc0 == 1` 拒绝？ | 是否接受外部 2,016×u16 增益码？ | 决定性状态锁 |
| --- | --- | --- | --- | --- |
| `0x2d3e10` | 块 60 (`LAC`) SET | **否**（`0x2c69a4` 反而在 `BLM+0xc0 == 1` 时立刻热写硬件 MMIO） | **是**（`0x2d3f64 → 0x2b138c` 走 `0x2b14e0..0x2b14f8` 外部增益分支） | **一次性锁**：若 `LACS+0x6c8 == 0` 且 `LACS+0x5e0` 位 2 == 1，在 `0x2d3ec0 → 0x2d3f24` 拒绝并返回 `0x80000100`（`setting gain map not allowed`）。 |
| `0x2c7c5c` | `deploy_lac`（iBoot 资源 9 `iLAC`） | **否**（同样经 `0x2c7dd4 → 0x2b138c → 0x2c69a4`） | **是**（直接读 v1 载荷并做 `ror15-xor` 校验 `0x2c7d2c`） | 若 `LACS+0x5e0` 位 2 已为 1，在 `0x2c7cbc` 直接跳过。 |
| `0x2d4220` | 块 59 (`LAH`) SET | **否**（只累加内存中的 2,016×u64 历史数组） | 写入 LAH 计数，配合 `0x2c7c38` 经幂指数公式生成 LAC | **一次合并锁**：`0x2d42b4` 检查 `LACS+0x20 == 1` 则报 `history only allowed to be merged once` 并忽略。**关键事实**：全模块仅 `0x2d43e8`（块 59 SET）会将 `LACS+0x20` 置 1，iBoot 不会合并 `'rLAS'` 到 DCP。 |
| `0x2c7c38` | `update_lac`（`SetParameter 0xc`） | **否**（`0x31b564 → 0x3034d8` 仅要求显示管线未休眠；亮屏 `BLM+0xc0 == 1` 时立刻热写 MMIO） | 否（以 `x1=0` 调 `0x2b138c`，按 `LAH` 重算全部 2,016 项） | **不受 `LACS+0x5e0` 位 2 与 `LACS+0x6c8` 限制**，可在亮屏及 LAC 已就绪后实时覆盖硬件 LAC 表。 |
| `0x2c7bbc` | `reset_lah`（`SetParameter 0xd`） | **否**（清零全部 LAH 后立即调 `0x2b138c` 将硬件 LAC 归零） | 归零 | 清零计数与 LAC，但**不清零 `LACS+0x20`**（不能据此二次调用块 59 SET）。 |

**关于 `LACS+0x6c8`（测试模式）与 `LACS+0x5e0` 位 2**：
- `LACS+0x6c8` 仅在初始化 `0x2d06f4..0x2d0720` 读取 `iomfb_lacs_test` 启动参数，且先经 `0x33b420` 熔丝/开发态检查；零售熔丝机上恒为 `0`，因此块 60 重复写与块 61 参数写（`0x2d3bb8`）在零售机均不可用。
- `LACS+0x5e0` 位 2 仅在初始化 `0x2d87b4` 清零，一旦被 `deploy_lac`（iBoot 资源 9 `'iLAC'`）或首次块 60 SET / `update_lac` 在 `0x2b15c8` 置 1 后，DCP 运行期**没有任何代码将其清零**。
- `0x2b138c`（`0x2b14e0..0x2b156c`）确认外部增益码转换逻辑：读入每区 16 位码 `c`，按输入头部的 `b1_in` (`+0xd`)、`b2_in` (`+0xc`) 计算 `g = min(0.25, c / 2^(b1_in + b2_in))`，再量化为 `floor(g * 2^(b1_cfg + b2_cfg) + 0.5)`（J604 配置为 `b1=1, b2=12`，即 `8192`）写入 `LACS+0x5c8`，并记录峰值 `g_max` 到 `LACS+0x5e8`。随后在 `0x2b15e4` 调用代理回调 `0x2c699c → 0x2c69a4`：若 `BLM+0xc0 == 1` 则**立刻热更新硬件寄存器**；若 `BLM+0xc0 == 0` 则留待下次上电 `write_lac_cfgs`（`0x2c7014`）统一写入。

---

## 3. 硬件消费与补偿能力边界

### 3.1 DCP 打包与内嵌 M3 消费链

Unicorn 离线回放完整验证了 DCP 与 M3 的寄存器写入序列：

| 阶段与位置 | 目标 MMIO 偏移 | 写入内容（J604 实测参数） | 说明 |
| --- | --- | --- | --- |
| `0x2c7014` (`write_lac_cfgs`，上电/部署配置) | `0x6b4730`, `0x6b4734`, `0x6b567c` | `0x1800000` (`1.5×2^24`), `0x7ffff`, `0x1fffff` | LAC 标量上限与归一化常量 |
| `0x2c7140..0x2c719c` (`0x2b1648` 预生成) | `0x6b4738..0x6b4938`（129 字） | 129 项**全部恒为 `0x40000`** (`1.0×2^18`) | 因 J604 常量块 `0x3e0308`/`0x3e03b8` 的多项式系数为 `[1, 0, 0, 0, 0, 0, 0]`，亮度调制曲线是**与亮度无关的平坦常数 1.0** |
| `0x2c6a98` (`write_lac_lut`，热更新与上电共用) | `0x6e1840..0x6e27fc`（1,008 字） | 每字打包相邻两区 12 位码：`lo12 \| (hi12 << 16)` | **完全独立于 BCAL**（`0x6b8800`、`0x6c0b40`）的 2,016 区硬件正向增益 LUT |
| `0x2c6b80..0x2c6c50` | `0x6b5654`, `0x6b5534`, `0x6b5548` | 低字节 `0x1c` (`(1<<4)\|12`), `1`, RMW `\|= 1` | 写入定点数格式 `b1=1, b2=12` 及使能/更新位 |
| `0x2b1798 → 0x2c6d78` | `0x6b5660`, `0x6b5548` | `round(2^24 / (1 + g_max))`, RMW `\|= 0x11110000` | 全局抗削波 headroom 标量（`U1.24`）；因 J604 多项式恒为 1.0，该标量同样与亮度无关 |
| `0x2c6a4c` / `0x2c7240` | `0x6b5de4` | 热更新写 `1`；完整 `write_lac_cfgs` 写 `0x111` | 双缓冲提交触发字 |
| `0x2c6f6c` / `0x2c8534` | `0x6b4010` | 仅 RMW **位 6**（来自 `BLM+0xa0` 位 4 即 `enableLAC`） | **原样保留位 2～5 (`0x3c`) 及其他所有位** |
| M3 `0x103158..0x1031a4` | `0x406b554c`/`0x406b5550`；`0x406b4724`/`0x406b472c` | 写 `0x11111111` 提交双缓冲；当 `0x406b4010` 位 6 == 1 时，分别从 `0x406b565c`（低字节 `0x1c`）与 `0x406b5668`（`headroom_scale`）拷入 `0x406b4724` 与 `0x406b472c` | 当位 6 == 0 时跳过这两个拷入；不读写 `0x6b8800`/`0x6c0b40` |

### 3.2 幅度、精度与副作用评估

1. **幅度与精度完全足够**：
   - 范围：`0% ～ +25.0%`（固件上限 `0.25`，码 `0..2048`；硬件 12 位位宽上限 4095）。
   - 步进：`1 / 8192 ≈ 0.012207%` / LSB。
   - 仅提亮较暗一侧以覆盖刘海附近 `8%～9%` 亮差，对应码值 **`655 ～ 737`**（仅占 `+25%` 上限的约 `36%`，量化误差 `< 0.013%`）。
   - 若经 LAH 逆幂律编码 `+8.9966%`（目标码 `737`），需合成历史计数 `H = 107,255,696,177,845`（`≈ 1.073 × 10^14`，远低于 `uint64` 上限）；本机实测日常累积仅约 `10^5` 量级，叠加数年运行带来的漂移低于 `10^-9`，Unicorn 回放证实 `update_lac` 精确复现左半 `0`、右半 `737`。
2. **对原厂 BCAL 的保护**：
   - 离线回放证实，整个 LAC 热更新与上电配置路径**零写入** `0x6b8800..0x6be680`（S3～S6）、`0x6c0b40..0x6d4640`（S1/S2）、满量程 `20646`、35 项统计系数、260 行 LUS 与 `0x6b4010` 位 2～5。
3. **两个必须注意的边界与副作用**：
   - **全局 headroom 标量 `1 / (1 + g_max)`**：Unicorn 回放实测 `g_max = 0` 时 `0x6b5660 -> 0x6b472c = 0x1000000`（`1.000000`）；`g_max = 737/8192 ≈ +9.0%` 时降至 **`0xeadea8`**（`0.917460`，即最大满屏背光裕量统一缩减约 `8.25%`）；`g_max = +25%` 时降至 `0xcccccd`（`0.800000`）。这是防止提亮区超驱动电流的硬件防削波设计——全屏整体上限略降，而暗区/亮区的相对比值仍准确保持 `1.09×`。
   - **ASIC 内部乘法阶段无法仅靠静态分析闭环**：静态逆向证明了 2,016 区独立 LUT (`0x6e1840`)、平坦 129 点亮度 LUT (`0x40000`)、格式 `0x1c` 与 headroom 标量全部直达硬件寄存器，但逐区乘法在 LEC/BLM ASIC 电路内完成，对动态局部调光光晕、HDR 峰值切换和功率限制是否存在次级光学交互，仍需在受控实验环境下用相机实拍确认。

---

## 4. 可执行性与风险总结

1. **原生 macOS（日常系统，SIP/AMFI 开启）：明确 NO-GO**
   - 四重硬锁叠合（内核 `s_set_block` 私有 entitlement、`/System/Volumes/Hardware` 与 `AppleNVMeEAN` 权限、DCP `LACS+0x5e0` 位 2 与 `LACS+0x20` 一次性锁、48 h 周期重算覆盖），在原生安全策略下无合法/干净通道可写块 59/60 或持久文件。
2. **独立实验卷 / Linux：有条件 GO，但有严格隔离前提**
   - **严禁写入 `/System/Volumes/Hardware/{lac,history}` 或 NVMe EAN (`'iLAC'`/`'rLAS'`)**：`/System/Volumes/Hardware`（`/dev/disk1s3`）与 NVMe EAN 均为**全机共享、跨 macOS 卷持久化**的存储；即便在独立实验卷上写入，也会污染主 macOS 卷的 iBoot 资源 9 及真实 LED 老化计数。
   - **块 60 SET 在开机后依然卡死**：只要 EAN 中已有 `'iLAC'`，iBoot 在进入 OS 前就通过资源 9 → `deploy_lac` 将 `LACS+0x5e0` 位 2 置为 1；零售熔丝机无法开启 `iomfb_lacs_test`，因此即便关闭 SIP/AMFI 或切到 Linux，**运行期直接写块 60 仍会被 DCP 以 `0x80000100` 拒绝**。
   - **最干净的实验落点（纯 RAM、零持久化、不碰 BCAL、重启即复原）**：利用 **`LACS+0x20` 仅由块 59 SET 置位（iBoot 不合并 `rLAS`）** 这一架构特性：
     - **前提**：在 Linux（无 `IOMFB_bics_daemon`）或独立实验 macOS 卷（SIP/AMFI 关闭、实验工具签本地测试 entitlement，且在该实验卷阻止 `IOMFB_bics_daemon` 抢先合并块 59）下启动，此时 DCP 中 `LACS+0x20 == 0`。
     - **操作链**：亮屏状态下一次性调用 `SetBlock(59)` 合并逆幂律合成的 2,016 项 `LAH` → 立即调用 `SetParameter(0xc)`（`update_lac`）触发 `0x2c69a4` 热更新硬件 `0x6e1840` 与 `0x6b5660`；如需同次启动内做 ON/OFF 光学对照，再调用 `SetParameter(0xd)`（`reset_lah`）实时归零。全程不写盘、不写 EAN、不改原厂 BCAL，重启后 100% 恢复原厂状态。

---

## 复现

在仓库根目录执行（纯只读静态解析 + Unicorn 离线回放，退出码 0）：

```sh
.venv/bin/python3 -B experiments/j604_lac_bics_static.py
```
