# S3～S6 写表前的回调与配置分派

J604／Mac16,1，26D5036l。只读本机暂存的 DCP，解压镜像 SHA-256 为 `2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8`。下文使用去掉 4096 字节头后的镜像偏移。本轮未运行模拟或实机显示实验。

## S1/S2 写完后的回调怎样经过电流组分支

`0x2c9790` 和 `0x2c9810` 分别跟在 S1/S2 有效字和填充字的存储之后，都在本区读取电流轴点数前。两处从同一主显示配置流的 `+0x18` 取回调对象，只传该对象、已写入的偏移和值。回调之后，`0x2c9820` 从栈中取回原背光对象，`0x2c9828` 从其 `+0x19e` 重新加载原 A。回调返回值没有进入 `0x2c9834`。这两处调用的时序确实早于电流组写出，但它们没有提供一个独立的写出条件。

主显示流由 `0x2833c8` 分配，`0x2833e4` 将回调槽清空，`0x283430` 保存流指针。展开本次调用使用的静态类型和方法后，代码区里 643 处以 `movk …, #0x2017, lsl #48` 装入对象类型标记的指令紧接的均为 `autda`。扫描范围内唯一匹配方法标记 `0xf4c9` 的静态方法表项是 `0x85c9c8 → 0x13034c`，位于另一类对象的方法表 `+0x10`。该方法新建的对象使用 `0x63c9`，与这里的 `0x2017` 和首槽调用不匹配。这个核对涵盖静态表项及该类型标记的立即数形式。运行时合成的指针和间接副作用仍在范围外。

唤醒静态配置另有一处会创建携带主显示流的对象。它在 `0x2cf21c` 把原流存到该对象 `+8`，在 `0x2cf220` 把该对象存到背光时序上下文 `+8`，后者从背光对象 `+0xb8` 取得。该对象首方法 `0x87d3f0 → 0x2ac278` 仍向原流基址写入，再读取原流的 `+0x18`，没有给该槽安装回调。运行模式另行安装的队列位于 `+0x10`。这两处都没有换掉写表所用的流或背光对象。 [上电固定配置](../2026-12-21-bcal/pza-timing-override.md) · [模式转换与队列](../2026-12-21-bcal/pza-register-stream-mode.md)

## 两个正常入口实际调到哪里

| 入口 | 对象与方法分派 | 打包器实参 |
| --- | --- | --- |
| 完整配置 | `0x2ff874` 和 `0x2ffac0` 都调用背光对象方法槽 `+0x120`。`0x304d70` 检查后返回管线 `+0x3d98` 的同一背光对象。该对象在 `0x32102c–0x321048` 绑定的方法表起点为 `0x87b408`，其槽 `0x87b528` 进入 `0x2c81d0`。同标记的另一个表项 `0x87b178` 指到只有一条 `ret` 的 `0x2c582c`。 | `0x2c81ec–0x2c81f4` 取回原背光对象和原配置流。流获取器 `0x28e634` 直接返回管线 `+0x6380`。 |
| 唤醒重装 | `0x2902d8` 读取管线 `+0x6380`。上电回调 `0x332d4c` 把流保存在 `x20`，遍历从显示对象 `+0x3ce8` 起的模块指针。索引 22 对应同一个 `+0x3d98` 背光对象。`0x333268` 调其静态配置槽 `+0x40`，表项 `0x87b448` 进入 `0x2cf178`。 | 有重装请求时，`0x2cf46c–0x2cf474` 把保存的背光对象和流交给同一打包器。模块标志影响是否跳过静态配置，未传给电流组作为选项。 |

两条路径最终都进入 `0x2c8da0`。打包器在 `0x2c9328` 保存背光对象，在电流组决定补零前从同一个栈槽取回。静态可定位的完整配置、唤醒重装及回调都没有为 `0x2c9834` 提供独立来源。只有找到原厂入口能为电流组选择单独的输入，同时保留原 A、原样本、20646、S1/S2、统计与局部调光路径，才有可逆停用的候选。撤销仍需触发原表重写。 [写出条件与恢复](../2026-12-24-bcal/s3-s6-isolated-entry.md)

## 复核

在仓库根目录运行以下只读静态检查。仅输出定位结果，不导出固件。

```sh
PYTHONPATH=experiments .venv/bin/python -B - <<'PY'
import hashlib
import struct

from bcal_direction import dcp_file
from pza_switch_paths import A64, TEXT, op

raw = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
assert hashlib.sha256(raw).hexdigest() == (
    "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8"
)
d = raw[4096:]
for pc, ins in {
    0x2833E4: "str xzr, [x20, #0x18]",
    0x28E634: "ldr x0, [x0, #0x6380]",
    0x2C582C: "ret",
    0x2C9790: "blraa x8, x16",
    0x2C9810: "blraa x8, x16",
    0x2C9820: "ldr x27, [sp, #0x20]",
    0x2C9828: "ldrb w8, [x27, #0x19e]",
    0x2C9834: "cbz w8, #0x2c991c",
    0x2CF21C: "stp x16, x20, [x0]",
    0x2CF220: "str x0, [x22, #8]",
    0x2AC290: "ldr x0, [x8, #0x18]",
    0x2C81F4: "bl #0x2c8da0",
    0x2CF474: "bl #0x2c8da0",
}.items():
    assert op(d, pc) == ins, hex(pc)

def slots(tag):
    matches = []
    for p in range((TEXT + 7) & ~7, len(d) - 7, 8):
        target, high = struct.unpack_from("<II", d, p)
        if target < TEXT and target % 4 == 0 and high & 0xFFFF == tag:
            matches.append((p, target))
    return matches

assert slots(0xF4C9) == [(0x85C9C8, 0x13034C)]
assert slots(0x714C) == [(0x87B178, 0x2C582C), (0x87B528, 0x2C81D0)]
assert (0x87B448, 0x2CF178) in slots(0x4E2C)
assert struct.unpack_from("<I", d, 0x87D3F0)[0] == 0x2AC278
A64.skipdata = True
uses = [
    pc for pc, _, mnemonic, operands in A64.disasm_lite(d[:TEXT], 0)
    if mnemonic == "movk" and operands.endswith("#0x2017, lsl #48")
]
assert len(uses) == 643 and all(op(d, pc + 4).startswith("autda ") for pc in uses)
print("J604 writer dispatch and callback static checks passed")
PY
```
