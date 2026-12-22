# 第 47 号块提交前的分派条件

Apple M4，Mac16,1／J604，macOS 27.4（26D5036g）。本轮与 Luna 并行核对同构建 DCP。目标是查原厂入口能否在首次配置前只跳过 BCAL，让背光走 13860，同时保留其他校准和局部调光。

## 三处内部分派共用同一个 BCAL 处理器

在本构建的 A64 代码区内，通用分派器 `0x1b675c` 有三处直接调用。整份 ADCL 的循环从 `0x1c4680` 进入，覆盖 iBoot 第 7 号资源和 `display-data-adcl` 属性重读。厂商包的全局块和匹配厂商分段分别从 `0x2ff4c4` 和 `0x2ff5a4` 进入。厂商索引决定是否进入整个分段。全局块以及入选分段里的块仍按各自类型分派。[厂商分段和本机通用包](../2026-12-21-bcal/pza-boot-inputs.md)

分派器先检查缓冲和回调，再读类型。BCAL 匹配时唯一直接分支是 `0x1b69a0 → 0x1b7304`。处理器核对版本、长度和样本后，在 `0x1b7610` 固定交付第 47 号块，描述符长 288 字节，附加索引为空。解析区域内有 25 处直接构造 `ADCLLoadAll` 对应的 `+0x1c7b` 偏移，BCAL 分派和处理这一段均无。作为正对照，其他记录的处理器在 `0x1b7e18–0x1b7e20` 会读该字节并决定是否继续。主机加载器的 `ADCLLoadAll=false` 可以抑制其自身的 BCAL 提交，DCP 收到整包后仍会分派 BCAL。[主机与 DCP 的原有对照](../2026-12-20-bcal/direction.md)

这次纠正了厂商包的一处对象归属。已跟到的厂商包处理器 `0x2ff144` 在 `0x2ff2b0` 取管线 `+0x158`，全局和厂商分段的两次调用均传该对象。它和整包 ADCL 共用 `0x332864` 提交回调。管线上确实另有 `+0x1c0` 对象，并登记 `0x332680` 回调。本轮未在这条厂商包分派中看到它被使用。

## 登记层没有按背光模式省略第 47 号块

Luna 核对到，`0x2cf954` 内处理不同 `ModeBlm` 的分支汇合在 `0x2cfa5c`。其后取通用块管理器，管理器存在时，BLM 固定登记第 47 号设置回调。空管理器分支会一起跳过这一段登记的其他背光块。管理器查找时按块号匹配，再调用第 47 号对象的设置能力函数。该函数 `0x2d7608` 只看 `+0x48` 的回调是否为空。既有中止请求查询的操作 2 也没有在此块登记。[设置与中止的主机路径](../2026-12-21-bcal/pza-dispatch.md)

整包成功字节还有另一个用途。DCP 的 `0x2ffbb8` 在 LAC 数据处理之后读管线 `+0x16fac`，为 1 才继续调用 LAC 控制字的更新方法。该方法只按条件更新第 6 位，保留 BCAL 的第 2 至 5 位。因此若把整包状态压成未加载，还会影响这条 LAC 更新。整包状态与 BCAL 的有效字节需要保持各自的含义。[LAC 更新的原有指令核对](../2026-12-20-bcal/postpack.md)

## 唤醒和恢复

普通唤醒会复用有效字节和样本。如果 BCAL 从未被接收，且期间没有另一来源送入有效的第 47 号块，正常重装会保留默认态。如果只暂停供数时原表已经有效，正常唤醒仍可从缓存把它写回。撤销一项未来可能存在的过滤设置，只会重新允许提交。真正恢复原表还需要在 BLM 活动前接受原样本，并再次配置写出。同一显示对象上若整包已标成功，iBoot 资源入口会短路重复提交。属性重读可重新解析整包，仍受第 47 号接收器的活动状态约束。[有效位与唤醒](bcal-validity-default.md) · [整包回执和重复提交](iboot-adcl-ack.md)

本轮未找到独立跳过 BCAL 的正常入口，未发起重启、模拟或设备写入。

## 复查

从仓库根目录运行。只检查匹配构建的指令、直接分支和方法表。

```sh
PYTHONPATH=experiments .venv/bin/python -B - <<'PY'
import struct

from lac_read import validate
from pza_provider_route import instructions
from pza_switch_paths import TEXT

d = validate()[4096:]
instructions(d, {
    0x1B677C: "ldr w9, [x3]",
    0x1B69A0: "b #0x1b7304",
    0x1B7604: "mov w0, #0x2f",
    0x1B7608: "mov w2, #0x120",
    0x1B7610: "blraaz x8",
    0x1B7E18: "ldrb w8, [x9]",
    0x1B7E20: "b.ne #0x1b840c",
    0x2FF2B0: "ldr x20, [x19, #0x158]",
    0x2FF4B4: "mov x0, x20",
    0x2FF594: "mov x0, x20",
    0x2CFA88: "cbz x0, #0x2d0498",
    0x2CFB28: "bl #0x1dc618",
    0x25D36C: "ldr x0, [x0, #0x1e08]",
    0x2D7608: "ldr x8, [x0, #0x48]",
    0x2FFBB4: "add x8, x8, #0xfac",
    0x2FFBB8: "ldrb w8, [x8]",
    0x2FFBC0: "b.ne #0x2ffc50",
    0x2C6FB4: "bfi w19, w8, #6, #1",
})
calls = {0x1B675C: [], 0x1B7304: []}
load_all_offsets = []
for i, (word,) in enumerate(struct.iter_unpack("<I", d[:TEXT])):
    pc = i * 4
    if word & 0x7C000000 == 0x14000000:
        imm = word & 0x3FFFFFF
        target = pc + 4 * ((imm ^ 0x2000000) - 0x2000000)
        if target in calls:
            calls[target].append(pc)
    if 0x1B5CD4 <= pc < 0x1C6B28 and word & 0x7FFFFFE0 == 0x52800000 | (0x1C7B << 5):
        load_all_offsets.append(pc)
assert calls == {0x1B675C: [0x1C4680, 0x2FF4C4, 0x2FF5A4], 0x1B7304: [0x1B69A0]}
assert len(load_all_offsets) == 25 and min(load_all_offsets) == 0x1B7E08
assert struct.unpack_from("<I", d, 0x87B568)[0] == 0x2C6F6C
print("J604 block 47 dispatch anchors verified")
PY
```
