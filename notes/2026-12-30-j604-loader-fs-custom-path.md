# J604 原厂 `IOMFB_FDR_Loader` `--fs` / 自定义路径交付块 47（BCAL）只读静态评估

Mac16,1（J604 内屏，M4），macOS 27.4（`26D5036l`）。本文基于本机暂存引导镜像（`kernelcache`、`DCP.img4`、`iBoot.img4`、`devicetree.img4`）与已安装 `/usr/bin/IOMFB_FDR_Loader`（`arm64e` 与 `arm64e.x1` 双切片）的纯只读静态逆向与隔离内存合成回放，评估能否借由苹果原厂已签名的 `/usr/bin/IOMFB_FDR_Loader` 交付自定义 BCAL（块 47），从而免去自定义 kext。

> **核心结论（GO / NO-GO）**
> - **独立实验卷仅设为 Reduced Security（仍保持 SSV 认证根密封）**：**NO-GO（死锁）**。`-i`（来源 1）被 `os_variant_has_internal_content("")` 锁死；`IOMFBCalDataCustomLocation` 被 DCP `0x33b420`（量产熔丝门控）与主机 `setProperties` 锁死；默认 `--fs` 目录 `/System/Library/Display/J604/143-*` 位于只读密封的 SSV。
> - **独立实验卷设为 Permissive Security 且关闭 SSV 认证根（`csrutil disable` + `csrutil authenticated-root disable`）**：**条件可行（GO，可免去自定义 kext）**。原厂加载器自带 `com.apple.private.iomfb.set-block`（profile `iomfb_fdr_loader`），其 `--fs`（来源 3）不受内部版门控且直接 `fopen` **明文 ADCL 容器（无 IMG4/IM4M/AMFDR 签名与 MD5 校验）**；`ADCLLoadAll` 可经标准 `IORegistryEntrySetCFProperties`（无 entitlement 门槛）改写为 `true`；且主机在关屏态下仍可通过 `DCPLink::rpc` 的内核电源断言将块 47 送达 DCP。前提是同时满足 SSV 解封写入、**自定义文件排在 `glob(..., GLOB_NOSORT)` 第 0 项**、以及**外部主动创造 `BLM+0xc0 == 0` 停机窗口**。

下文地址约定：主机内核缓存地址省略未滑动高位 `0xfffffe0000000000`；DCP 偏移相对去掉 4096 字节头后的镜像；`iBoot` 偏移相对解包载荷起点；`/usr/bin/IOMFB_FDR_Loader` 默认列出 `arm64e` 切片相对 `0x100000000` 偏移（并标注 `arm64e.x1` 对应点）。

---

## 1. `ADCLLoadAll` 与 `IOMFBCalDataCustomLocation` 的真实来源与可写性

| 属性名 | 真实来源（镜像与地址） | Boot-args 路径 | 主机 `setProperties` 运行期可写性 | 权限检查点 | 单项判定 |
| --- | --- | --- | --- | --- | --- |
| `ADCLLoadAll`（RTP `#301 = 0x12d`，布尔型） | 设备树 0 命中。由 DCP `0x267050` 以初值 1 注册、`0x324940` 改写为 0，经 `D300` → 主机 `PropRelay::publish`（`0x9b23140`）发布到主屏 `IOMobileFramebufferShim` | 主机 `UnifiedPipeline2` 不调 `parse_RTP_boot_args()`（仅 `Legacy` 在 `0xaea2b58` 调用，且 `iomfb_parse_boot_argn` `0xae9222c` 查 `_PE_i_can_has_debugger`）；DCP `0x282524 → 0x281c48` 查 `iomfb_RuntimeProperty_ADCLLoadAll`，但被 `0x33b420` 门控（量产机恒返回 0） | **可写**：`IOMobileFramebufferShim::setProperties`（`0x9b35f98`）→ `UnifiedPipeline2::setProperties`（`0x9b275c0`）循环 `0..0x14f`（仅跳过 `0x138/0x139/0x13a`，不跳过 `0x12d`）→ `UnifiedPipeline2::applyProperty`（`0x9b12bbc`）发 `A352` → DCP `0x1a03f4 → 0x1a0a3c → 0x2a2084 → 0x289a80 → 0x1dd918 → 0x1a3764` 写 `ITEM+0x40=1` 并发 `D300` 同步回主机 | XNU `is_io_registry_entry_set_properties`（`0xc5979e0`）仅查：① MACF `mac_iokit_check_set_properties`（`0xc63d194`），全内核仅 `com.apple.security.sandbox` 在 `policy_ops+0x9b0` 挂载 `_hook_iokit_check_set_properties`（`0xb7b9628`），未沙盒进程 `_label_get_sandbox`（`0xb7b6058`）为空而放行；② `IORegistryEntryAllowableSetProperties`（本机主屏不存在该属性，跳过）。驱动本体与 DCP `A352` **均无** `clientHasPrivilege`、entitlement 或 `0x33b420` 检查 | **GO（运行期 `setProperties` 可写；boot-arg NO-GO）** |
| `IOMFBCalDataCustomLocation`（非 RTP，布尔型） | 内核缓存 0 命中，设备树 0 命中。全系统唯一写入点在 DCP `0x28f05c–0x28f09c`：经 `0x33b420` 放行后读 boot-arg `iomfb_cal_custom_location`（`0x28f074`），非零时调 `0x29e810` 发 `D104` RPC → 主机 `UnifiedPipeline_RemoteCalls::D104_callback__`（`0x9b3c170`）→ `UnifiedPipeline2::set_boolean_property`（`0x9b26690`） | 被 DCP `0x33b420` 门控锁死（见下） | **不可写**：不在 RTP `0..0x14f` 表内；`UnifiedPipeline2::setProperties` 在 `0x9b277fc–0x9b2781c` 回落到 `IOMobileFramebufferAP::setProperties`（`0xae658c8`），后者只认 8 个硬编码键（`CollectStatistics`、`IOMFBPreserveContents`、`IOMFBSetConsoleMode`、`IOMFBSkipSpinner`、`DCPResetLoopMaxCount`、`DCPResetLoopWindowSec`、`DualPipeFrameInfoMode`、`BICSMigrationLastExpiry`），其余返回 `0xe00002c2` (`kIOReturnBadArgument`)；`IOMobileFramebufferUserClient::setProperties` 继承 `IORegistryEntry::setProperties`（`0xc4f1160`）恒返 `0xe00002c7` | DCP `0x28f05c` 调 `0x33b420`，随后 `0x28f060: cbz w0, #0x28f0a0` 直接跳过 | **NO-GO（量产机无合法途径置 `true`）** |

### 为何 DCP `0x33b420` 在量产机（含 Permissive Security）上无法放行 boot-args

- DCP `0x33b420` 检查 RTKit 启动参数区（`0x9ffc00`）中的两项字段：`pFLG`（`0x9ffcbf`）bit 0（`0x33b43c: tbnz w8, #0`）或 `DEVf`（`0x9ffd94`，`0x33b444–0x33b448`）。
- 原盘 `DCP.img4` 中 `pFLG = 0x2`（bit 0 = 0，bit 1 = 1），`DEVf = 0`。
- `iBoot.img4` 在 `0x1a480c–0x1a4850` 更新 `pFLG` 时仅修改 **bit 1**（`and x9, x9, #~2; orr x5, x9, x8`），从不置位 bit 0；在 `0x1a47b8–0x1a47ec` 经 `security_allow_modes(0x20)`（`0xc5530`）写入 `DEVf`。
- `iBoot.img4` 在 `0xc5154–0xc516c` 仅当 `0x18524c` 返回的量产熔丝 bit 8 为 0（非量产片 / 降级）时才向 `gSecurityModes`（`0x35f5e0`）置入 bit 5（`0x20`）。因此量产 M4 无论处于 Reduced 还是 Permissive Security，`0x33b420` 均返回 0，`iomfb_cal_custom_location` 与 `iomfb_RuntimeProperty_ADCLLoadAll` 两个 DCP boot-arg 均不会生效。

---

## 2. `/usr/bin/IOMFB_FDR_Loader` 的 CLI 分支、来源 1、`--fs` 与 `IOMFBCalDataCustomLocation`

对本机已安装 `/usr/bin/IOMFB_FDR_Loader`（SHA-256 `e27078932f890824cf22b8a3e5a9ccd9ad0e75ff386e11257b81d468021e9ee4`）的 `arm64e` 与 `arm64e.x1` 双切片静态核对，并检查其嵌入式签名权限：
- 已签名权限包含：`com.apple.private.iomfb.set-block = true`、`com.apple.private.iomfb.set-block-client-profile = "iomfb_fdr_loader"`、`com.apple.security.iokit-user-client-class = "IOMobileFramebufferUserClient"`、`platform-application = true`。

### CLI 选项与来源分派核对表

| 参数 / 来源 | `arm64e`（`arm64e.x1`）关键地址 | 内部版门控 | 来源描述与路径拼接 | 签名 / 格式要求 | `+0x1c7b`（BCAL 放行位）置 1 条件 | 能否走到 `0x855c` (`SetBlock(47)`) |
| --- | --- | --- | --- | --- | --- | --- |
| `-i <infile>`（来源 1） | `0x7774–0x7814`（`x1: 0x7694–0x7734`） | **受 `_os_variant_has_internal_content("")` 门控**（`0x7788: cbz w0, 0x7818`）；本机返回 `False`，且 `kern.osvariant_status` 仅允许 PID 1 写一次（`0xc301544–0xc301558`） | 追加 `(1, 1)` 及 `<infile>` 链表节点；全表 52 行目标预设均不含来源 1 | **明文 ADCL**：`0x394c–0x39a4` 直接 `fopen(path, "rb")`（或 `"-"` 读 stdin），直接进入 `0x4620` 容器解析器，**无 IMG4/IM4M/AMFDR/MD5 校验** | `0x1dc0–0x1df0`：`source == 1` 经 `csinc` 无条件置 1（即使 `ADCLLoadAll == false`） | 量产 macOS 不可达（**NO-GO**） |
| `-F`（来源 2） | `0x7828–0x78a0`（`x1: 0x7748–0x77c0`） | 无 | 载入 `d11 = (1, 2)`（`0x36860` / `x1: 0x36110`），拷贝 J604 来源 2 掩码 `0x1`、空子键；不置 bit 2 | **必须带苹果 FDR 签名**：`0x3918 → 0x3a4c → 0x3f2c` 调 `AMFDRSealingMapCopyLocalData` | 仅当 `ADCLLoadAll == true` | 只能交付原厂 FDR 内 BCAL，无法交付自定义 BCAL（**NO-GO**） |
| `--fs`（来源 3） | `0x78b0–0x78c4 → 0x79b8–0x7a00`（`x1: 0x77d8–0x78f0`） | **无内部版门控**（量产 macOS 可直接传入） | 载入 `d9 = (1, 3)`（`0x36868` / `x1: 0x36118`），拷贝 J604 来源 3 掩码 `0x1`；`0x1cb4–0x1d4c` 读 `IOMFBCalDataCustomLocation`（布尔）选前缀，按 `hw.targettype`（`0x85b4`）与 `IOMFBCalIdxOverride`/`color-accuracy-index`（143）拼路径后 `glob(..., GLOB_NOSORT=0x20, ...)` | **明文 ADCL！** `0x3928–0x393c` 仅拒 `keys & 6`（SDCl），随后与来源 1 共用 `0x394c–0x39a4` `fopen(path, "rb")` → `0x4620`，**无任何 IMG4/IM4M/AMFDR 签名或 MD5 校验** | 仅当 **`ADCLLoadAll == true`**，且**仅对 `glob` 返回的第 0 个文件有效**（见下述清零陷阱） | **能走到 `0x855c` (`SetBlock(47)`)！（GO）** |
| `--launchd_boot` | `0x78c8–0x78dc → 0x7a04–0x7a3c` | 无 | J604 预设 `(2,1),(3,1),(4,0x20)`；唯一置位 `0x48074` bit 2（`0x7a14`）的选项 | 来源 2=AMFDR、来源 3=明文文件、来源 4=EAN+MD5 | `ADCLLoadAll == true` 或 `UserCal == true` | 来源 2 先发原厂 47，来源 3 第 0 个文件才可再发自定义 47 |

### `--fs` 路径上必须避开的三个静态陷阱

1. **`IOMFBCalDataCustomLocation` 只是固定二选一布尔开关（`0x1d04–0x1d18`）**：
   - 假或缺失 → `"/System/Library/Display/%s/%d-*"`（J604 对应 `/System/Library/Display/J604/143-*`）
   - 真 → `"/AppleInternal/System/Library/Display/%s/%d-*"`
   - 因该属性在量产机无法置真，自定义明文 ADCL 文件只能放在 `/System/Library/Display/J604/143-*`。
2. **`glob(..., GLOB_NOSORT)` 只有第 0 个文件保留 `+0x1c7b == 1`（`0x33d0 → 0x72a8 → 0xd050` 与 `0x3460–0x3494 → 0x1e20`）**：
   - 第 0 个文件先经 `0x1da8–0x1df0` 读取 `ADCLLoadAll` 并写入 `parser+0x1c7b`。
   - 第 0 个文件解析收尾时，`0x33d0 → 0x72a8 → 0x7460 → 0xca18 → 0xd028–0xd050` 对 `parser[+0x28, +0x1c80)` 执行 `bzero`，**把 `+0x1c7b` 清零**。
   - 当来源 3 还有第 1、2、… 个 `glob` 匹配文件时，`0x3494` 直接跳回 `0x1e20`，**越过了 `0x1da8–0x1df0`**。因此第 1 个及之后文件中的所有 BCAL 都会在 `0xd07c` 被静默跳过！
   - 自定义 BCAL 文件必须保证位于 `glob("/System/Library/Display/J604/143-*", GLOB_NOSORT)` 返回数组的 **第 0 项**（例如以 `143-00-bcal.bin` 居于 APFS 目录序首位，或在验证 `glob(GLOB_NOSORT)` 返回序后仅保留单文件 / 将 BCAL 合并入首文件）。
3. **默认 `NormalModeEnable == true` 时不可直接附加 `-n`（`0x1ba4–0x1bb4 → 0x3794`）**：
   - `-n`（`0x7830–0x784c`）清 `0x48074` bit 0；若此时主屏 `NormalModeEnable` 为 `true`，`0x1bb4: tbz w8, #0, 0x3794` 直接打印 `"Cannot use -n in normal mode, please switch to auto mode"` 并调 `0x0b08` 致命退出。
   - 正确做法：直接运行 `/usr/bin/IOMFB_FDR_Loader --fs`（由加载器在 `0x1bc0 → 0x3804` 暂退 NormalMode 并在 `0x3518` 恢复），或先将 `NormalModeEnable` 设为 `false` 再配合 `-n --fs`。

### 离线 Unicorn 合成回放核对结果（`arm64e` 切片 `0x75a0..0x7df4`）

使用 100% 合成明文 ADCL v3 BCAL（24,448 字节，2,016 区 × 6 通道合成常量样本，不含任何本机逐屏原厂数据），在隔离内存执行加载器真实 `main()` 指令：

| 合成用例 | CLI 参数 | 模拟条件 | `RequestPowerChange` 次数 | `NormalModeEnable` 写入次数 | `0x855c` `SetBlock(47)` 次数 | 结果说明 |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `c1` | `--fs` | `ADCLLoadAll=False`，BCAL 在 `glob[0]` | 0 | 2 | 0 | `0xd07c` 跳过 BCAL |
| `c2` | `--fs` | `ADCLLoadAll=True`，BCAL 在 `glob[0]` | 0 | 2 | **1**（`desc_len=0x120`） | 样本逐字节吻合，验证明文 ADCL 直达 `0x855c` |
| `c3a` | `-n --fs` | `ADCLLoadAll=True`，`NormalModeEnable=True` | 0 | 0 | 0 | 命中 `0x3794 → 0x0b08`（`LR=0x37a0`）致命退出 |
| `c3b` | `-n --fs` | `ADCLLoadAll=True`，`NormalModeEnable=False` | 0 | 0 | **1**（`desc_len=0x120`） | 无 `NormalModeEnable` 切换，直达 `0x855c` |
| `c4` | `--fs` | `ADCLLoadAll=True`，空 ADCL 在 `glob[0]`、BCAL 在 `glob[1]` | 0 | 2 | **0** | 证实 `0x3494 → 0x1e20` 跳过 `+0x1c7b` 重算的陷阱 |
| `c5` | `--fs` | 模拟 `IOMFBCalDataCustomLocation=True` | 0 | 2 | 1 | 证实仅将 `snprintf` 格式切到 `/AppleInternal/System/Library/Display/%s/%d-*` |
| `c6` | `-i /synthetic/bcal.bin` | `os_variant_has_internal_content("")=0` | 0 | 0 | 0 | 直接落入 `usage()`（`0x3148c`），未开屏未读文件 |
| `c7` | `-i /synthetic/bcal.bin` | 模拟 `os_variant_has_internal_content("")=1`，`ADCLLoadAll=False` | 0 | 2 | **1** | 证实来源 1 无视 `ADCLLoadAll` 强制置 `+0x1c7b=1` |

---

## 3. 背光活动位（`BLM+0xc0`）避让问题

1. **`IOMFB_FDR_Loader` 在 `--fs` 与纯 `ADCLLoadAll=true` 路径上绝不主动关屏**：
   - 全二进制仅存在两处 `_IOMobileFramebufferRequestPowerChange` 调用：`0x1be8`（关屏 `0`）与 `0x34e4`（开屏 `1`）（`x1`: `0x1b20`、`0x3410`）。
   - 两处均由 `0x48074` bit 3 门控（`0x1bcc`、`0x34c8`）；bit 3 仅在 `0x1b68–0x1b90` 置位，要求 `0x48074` bit 2 为 1（仅 `--launchd_boot` 置位）**且** `IOMFBLaunchFDRUserCal == true`。
   - 8 组非 `UserCal` 合成回放中，`RequestPowerChange` 调用次数全为 `0`。因此亮屏态直接运行 `--fs`，到达 DCP `0x2d7c5c` 时必见 `BLM+0xc0 == 1`，被拒收（`0x8000000b`）并清除 `+0x1d0` 有效位。
2. **不靠 `UserCal` 的合法背光停机投递机制（静态路径存在，但需外部编排）**：
   - **外部合法关屏（清 `BLM+0xc0`）**：
     - `IOMobileFramebufferUserClient` 方法表 `0x862e6d0` 中 selector 12（`+0x1e0`）即 `s_request_power_change`（`0xae9913c`），其 `checkEntitlement` 字段为 `0`；`newUserClient`（`0xae6a458`）、`UserClient::start`（`0xae961b8`）与 `request_power_change`（`0xae96dc4`）均无私有 entitlement 检查，直接调用 `IOMobileFramebufferShim::setAPIPowerState(0, NULL)`（`0x9b309a8`）→ `IOMobileFramebufferAP::setAPIPowerState`（`0xae6a37c → 0xae6a128`）向 DCP 下发 `A535` 关屏，由 DCP 关屏收尾 `0x2cb328` 将 `BLM+0xc0` 清零（也可由系统 `pmset displaysleepnow` 触发同源关屏流程）。
   - **关屏态下 `SetBlock(47)` 仍可送达 DCP 且不重亮背光**：
     - `IOMobileFramebufferShim::set_block`（`0x9b34e08`）→ `IOMobileFramebufferAP::set_block`（`0xae66404`）仅在 DCP 复位中（`+0x7e88 == 1`，`0xae66470–0xae66498`）返回 `0xe00002d8`，**不拦截显示电源状态 0**。
     - `IOMobileFramebufferAP::set_block_dcp`（`0xae7bfe0`）→ `UnifiedPipeline2::rpc('A491')`（`0x9b27044`，传 `w6 = 0`）→ `DCPLink::rpc`（`0xae8689c`）在 `0xae86924–0xae86960` 自动经回调 `0x9b26fb8` 调用 `DCPPowerManager::set_kernel_power_assert(1/0)`（`0xae87b20`），在投递 `A491` 期间短暂维持 DCP 协处理器链路供电而不发起开屏/点亮背光。
     - DCP `display::set_block`（`0x2972cc`）→ `UP::set_block`（`0x2754b0`）→ 块管理器 `0x2d77f4` → 接收器 `0x2d7c4c` 只要在关屏持锁清位（`0x2cb328`）并释放显示锁 `L` 之后进入，即可在 `BLM+0xc0 == 0` 窗口成功接收块 47（置 `+0x1d0 = 1` 与待重装位 `bit 1`），待后续开屏由 `0x2cf474` 打包写出。
   - **时序与状态风险**：`setAPIPowerState(0)` 经 `0xae6a2d4–0xae6a304` 异步排队，外接屏/合盖分支（`0xae96ef0–0xae970e4`）或 WindowServer 活动可能延迟/阻止关屏或提前唤醒；此外在 `--fs` 结束后应把 `ADCLLoadAll` 恢复为 `false`，避免后续休眠恢复触发普通 `--launchd_boot` 时来源 2 重新提交原厂块 47。

---

## 4. 可执行性与风险总结

### 判定汇总

1. **Reduced Security（默认 SSV 保持密封）**：**NO-GO（死锁）**。
   - 卡死链条：`-i` 卡在 `os_variant_has_internal_content("") == 0`（`0x7774–0x7788`）；`IOMFBCalDataCustomLocation` 卡在 DCP `0x33b420`（量产熔丝 `DEVf=0, pFLG bit0=0`）与主机 `setProperties` 白名单；`--fs` 默认目录 `/System/Library/Display/J604/143-*` 卡在 SSV 只读密封。
2. **Permissive Security + 关闭 SSV 认证根的独立 macOS 实验卷**：**条件可行（GO，免自定义 kext）**。

### 最小前提清单（缺一不可）

1. **独立实验卷解封 SSV**：在 RecoveryOS 将该实验卷设为 Permissive Security，关闭 SIP 与认证根（`csrutil disable` + `csrutil authenticated-root disable`），挂载根卷写入文件后重建快照（`bless --create-snapshot`）。
2. **按 `glob(GLOB_NOSORT)` 首位放入明文 ADCL BCAL**：在 `/System/Library/Display/J604/` 放置符合明文 ADCL v3/v5 结构的自定义 BCAL 文件（前缀匹配 `143-*`），并确保其为 `glob("/System/Library/Display/J604/143-*", GLOB_NOSORT)` 返回的第 0 项。
3. **运行期临时开启 `ADCLLoadAll`**：由未沙盒化进程调用 `IORegistryEntrySetCFProperties(main_fb_service, {"ADCLLoadAll": kCFBooleanTrue})`，确认主屏属性经 `A352 → D300` 变为 `true`（投递后恢复 `false`）。
4. **在外部创造的背光停机窗口运行 `--fs`**：先通过 `pmset displaysleepnow` 或 `IOMobileFramebufferRequestPowerChange(fb, 0)` 关屏并留足余量等待 DCP `0x2cb328` 清零 `BLM+0xc0` 与释放显示锁 `L`，再执行 `/usr/bin/IOMFB_FDR_Loader --fs`（若需 `-n` 则须先将 `NormalModeEnable` 设为 `false`），最后唤醒/开屏触发 `0x2cf474` 打包。

### 尚待实验卷实测确认的残余风险

- 本文为纯静态与合成内存核对，未在本机实跑 `IORegistryEntrySetCFProperties("ADCLLoadAll", true)`、`RequestPowerChange(0)` 或 `/usr/bin/IOMFB_FDR_Loader --fs`。
- 实机 `pmset displaysleepnow` 下若触发系统浅睡/WindowServer 重亮竞争，可能缩短 `BLM+0xc0 == 0` 窗口；实验卷验证时应结合[关屏与背光停机窗口日志](2026-12-27-j604-bcal-gate.md)确认 `0x2cb328` 早于 `SetBlock(47)` 返回 `set BCAL data succeeded`。

---

## 5. 复核方式与脱敏边界

- 固定本机镜像摘要：
  - 解包 `kernelcache` SHA-256：`2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc`
  - `devicetree.img4` SHA-256：`5df3b0591d82642e4425ff9754d2082c241ea930ceaf30ac2a4c2100e7358ada`
  - `/usr/bin/IOMFB_FDR_Loader` SHA-256：`e27078932f890824cf22b8a3e5a9ccd9ad0e75ff386e11257b81d468021e9ee4`
  - `DCP.img4` 与 `iBoot.img4` 沿用 `experiments/bcal_boot_order_static.py` 固定摘要。
- 可复跑只读静态核对脚本（退出码 0）：

```sh
.venv/bin/python -B experiments/j604_loader_fs_custom_static.py
```

- 脱敏核对：脚本与本文未读取或写入任何逐屏原厂数据、序列号、个人目录路径或原始系统日志，未启动 `/usr/bin/IOMFB_FDR_Loader`，未调用显示写入接口或修改任何系统状态。
