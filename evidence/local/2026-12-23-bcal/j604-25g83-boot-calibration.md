# 25G83 iBoot 的 ADCL 选择与 J604 原厂板级包

目标是确认资源 7 和资源 13 能否独立省略 BCAL。用 [Apple 26.6.2／25G83 发布包](https://updates.cdn-apple.com/2026SummerFCS/fullrestores/140-75212/A2A24B94-1FC1-45A3-93F7-C51B02AF1F4D/UniversalMac_26.6.2_25G83_Restore.ipsw) 的清单按范围读取 `j604ap` 两个成员。安装和升级身份都将 iBoot 指向 `Firmware/all_flash/iBoot.j604.RELEASE.im4p`，将 `Ap,DisplayVendorCalibration` 指向 `Firmware/displaycalibration/J604-dven.im4p`。iBoot 解包后 SHA-256 为 `4d4551a5d2401503fb5b43f764d905d9ec1e6b90a0b01c178e963ee3570a0d4b`。以下 iBoot 地址按解包文件起点计，DCP 地址沿用 [25G83 DCP 记录](j604-25g83-bcal.md) 的代码段基址。

## 资源 7 由 iBoot 查询逐屏 ADCL

iBoot 在 `0xc90b0–0xc9164` 按平台判断复制三份候选配置，步长 `0x538`。三份原始记录的首地址依次为 `0x2db6f8`、`0x2dbc30`、`0x2dc168`，保存 ADCL 查询条件的 `+0x529` 依次为 1、0、0。选择函数 `0xffa14–0xffa64` 根据传入显示索引取一份。两份无查询的记录以 `NULL` 校准项开头，第一份以 `primary-calibration-matrix` 开头。

正常逐屏路径在 `0xc8920` 为 ADCL 发出查询，输入描述符 `0x2dc758` 的名称指针是 `coverglass-serial-number`。同一函数还为 `dCfg` 发出查询。生成资源时 `0xfff8c–0xfff9c` 读取同一配置标志，再在 `0xfffc0–0xfffd4` 查询 ADCL 的长度，在 `0x100044–0x100064` 按相同类型读取整份数据并核对长度。成功才在 `0x10008c–0x100090` 组装资源 7。这里没有按 ADCL 内的 BCAL 块选择。平台跳过 ADCL 查询也会一起省略其中的其他逐屏校准。

## 原厂板级包及资源 13 的选择

25G83 的公开 `J604-dven.im4p` 长 13,983 字节，SHA-384 与上述两项清单的 Digest 一致。IM4P 内 13,960 字节的 ADCL 容器按段长完整解析，含 1 个 BLAH、260 个 BLSP、1 个 BLTS，没有 VEND 或 BCAL。它可以作为原厂板级输入无 BCAL 的对照，其中也没有逐屏包中的 PSFA、PSFM 等记录。清单将它列为独立组件，`IsLoadedByiBoot` 与 `IsLoadedByiBootStage1` 均为假。iBoot 有按输入描述符转交资源的循环 `0xffe58–0xffea8`，DCP 能消费资源 13。本轮没有将这份具体 dven 的启动时内存交付和某次 J604 接管闭合。

iBoot 可在 `0x100a14–0x100a60` 通过平台查询取得非零值并发布 `color-accuracy-index`。DCP 在厂商解析器 `0x2cddbc` 经 `0x272904 → 0x30088c` 查询同名属性，缺值时保留初值 `0x108`。它在 `0x2ce0b8–0x2ce0c4` 把该索引和 VEND 段头 `+0xc` 比较。索引选择整个 VEND 段，全局块照常分派。全局块与入选段内的 BCAL 都经 `0x1aad2c` 交给同一解码器。已核对的原厂板级包全为全局块，此索引对它没有可选择的段。未读运行中的面板标识或索引值。

## 属性重读仍可恢复逐屏输入

资源 7 接收入口 `0x2ce444` 在 `0x2ce464–0x2ce46c` 检查整包已设标志。单独的 `display-data-adcl` 重读 `0x2e4fd8` 在取得非空地址和长度后，于 `0x2e5100` 直接调用共用整包解析器，不经这个重复提交检查。若属性仍指向原逐屏包，重读可再次把 BCAL 交给块 46。接收器要求背光对象非活动、数据通过校验；成功才设置有效位与重装位，后续配置可以重写原表。若活动检查失败，不能把失败当成已改动硬件配置的回执。本轮没有发起重读。

同版公开档案有原厂无 BCAL 的板级校准包，也有独立的逐屏 ADCL 交付和重读路径。已定位的选择仅决定整包或厂商段，仍未见一个正常选项能从逐屏输入中只跳过块 46，并让其余逐屏校准和动态局部调光继续工作。此次只查公开静态代码、资产和现有记录，未运行模拟或修改任何原厂数据。
