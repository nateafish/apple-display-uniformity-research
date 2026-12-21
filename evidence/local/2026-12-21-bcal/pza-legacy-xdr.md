# 2020 Pro Display XDR 的背光控制与 3×3 旁路

为寻找 J604 主控制字第 2～5 位的对照，本次读取了 2020 年 Pro Display XDR（A1999／J290）的 4.2.37（1D14）公开更新包。苹果资料确认这款外屏的 576 区背光和 LCD 由该产品的 TCON 配合控制。包内有 Cabal、Trinity 和独立背光程序。本机对照的目标仍是 Mac16,1／J604AP，macOS 27.4（26D5036g）。本次仅分析恢复包里的程序和数据，未连接屏幕或运行任何工厂命令。[机型规格](https://support.apple.com/en-ie/111892) · [版本说明](https://support.apple.com/en-ph/119926) · [公开更新包索引](https://theapplewiki.com/wiki/OTA_Updates/Pro_Display_XDR)

## 同样停用 Trinity 时，可以单独选择是否保留 3×3

Cabal 的 Arm Thumb 程序从包内成员偏移 `0xffec` 开始。下文位置从程序起点计。0x4fb8 读取请求字，0x4c88 取低四位，0x4c90 从跳转表选择处理分支。0x4c52 和 0x4c60 先构造输出地址 `0x48000008`。

| 选择号 | 跳转目标 | 日志所指功能 | 实际写入 |
| --- | --- | --- | --- |
| 1 | `0x4ca8` | 停用 Trinity，同时旁路 3×3 | `0x4cce` 写入 `0x34` |
| 2 | `0x4cf8` | 停用 Trinity，保留 3×3 | `0x4d1e` 写入 `0x14` |
| 3 | `0x4d30` | 停用 Cabal | `0x4d5e` 写一个软件状态，另以读改写置位两个控制字 |
| 4 | `0x4d74` | 恢复 Trinity 和 Cabal | `0x4d9c` 写入 `0x04`，并清回上述两位 |

同样停用 Trinity 时，是否旁路 3×3 只使这次输出的第 5 位变化。这里同时看到了分派、区分两个选项的日志和同一硬件地址的两次不同写法。这是旧外屏的显示处理旁路。没有发现它关联独立的空间电流表，也没有发现能把该位对应到 J604 的指令。

## 独立背光程序会分开控制两个工作位置

`BL_DmemImem.bin` 的 8051 程序从成员偏移 `0x1217` 开始，长 65536 字节。含复位向量的整段与 TCON 包偏移 `0x180000`、`0x780000` 两处内容一致。下面位置从该 8051 程序起点计。

- `0x9c6e` 先给 `0xe6ab` 传 0，再传 1。子程序根据参数选择 XDATA 的 `0x251b` 或 `0x253c`，单独置对应字节的第 3 位。
- `0x3c01` 和 `0x410c` 调用 `0xd8a7`。这个子程序按两个参数分别选地址和掩码，将同一对控制字节的第 0 位或第 1 位独立置位。
- `0x742b` 和 `0x743a` 各先清一个控制字节的第 3 位，随后调整其他位。置位和清位均通过 8051 的 XDATA 读改写执行。

两份地址的实际相差 `0x21`，这些代码证明旧外屏可以分开操作两个工作位置及其动作。尚未把这些操作连到逐区电流偏移表或本机 LEC。它们也未给 J604 的四个位提供可移用的定义。

## 复查

[静态分析程序](../../../experiments/pza_legacy_xdr.py)校验 [Apple 1D14 更新包](https://updates.cdn-apple.com/2020/patches/001-88117/BD41C2A1-A926-4656-8249-EA4094214EEB/com_apple_MobileAsset_MobileAccessoryUpdate_A1999-19G_EA/2406745b4affd224462f0a37a37b82edfb060a99.zip)摘要，并记录影响上述判断的指令。沿用[现有 Python 依赖](../2026-12-20-bcal/pza-generations.md)。

```sh
python3 -B experiments/pza_legacy_xdr.py "$PRO_DISPLAY_XDR_1D14_ZIP"
```
