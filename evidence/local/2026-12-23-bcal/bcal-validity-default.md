# BCAL 有效位在首次配置和唤醒时的取值

Apple M4，Mac16,1／J604，macOS 27.4（26D5036g）。本轮只检查同构建的启动 DCP 映像。目标是定位能在首次配置选择 13860、保留局部调光并恢复原表的正常入口。Luna 独立核对了有效位的置位和唤醒时序。

## 第 47 号接收器置位，基本配置读取

冷启动的模块初始化在 `0x2d8574` 清空 BLM 对象上的 BCAL 表头，覆盖 `+0x1d0` 有效字节。常规块 47 的接收器在 `0x2d7c68` 先清该字节，再检查活动状态、载荷和表头。成功路径在 `0x2d8104` 把本机非空样本复制到对象 `+0xf9c`，在 `0x2d8118` 设置重装位，随后在 `0x2d8120` 将有效字节置 1。清零后的拒绝分支没有同步撤销已写出的表或恢复回执。[接收器登记与配置边界](../2026-12-20-bcal/status.md)

冷启动代码先调用 `did_boot`，随后在 `0x283940` 进入首次上电配置。正常静态配置在 `0x2cf3b8` 进入基本配置，`0x2c8294` 读取有效字节，为 0 时在 `0x2c8318–0x2c832c` 写 13860。整包资源交付后还可沿另一条配置路径在 `0x2c81e8` 调用同一个基本配置函数。背光启用时还有一次读取，用于选择统计参数，再汇入共同的 M3 放行代码。**因此即使首次写过 13860，也要看稍后有没有接受块 47 并重新配置。** 实机的首笔和最终写出仍未读回。[默认统计与放行路径](../2026-12-22-bcal/bcal-default-psf.md)

## 去掉输入与重置背光对象的区别

| 候选 | 静态追踪结果 |
| --- | --- |
| 让 `display-data-adcl` 不可取 | 属性重读在 `0x2fca5c`、`0x2fca64` 检查对象和长度。任一为空就报告缺数据并返回假，没有经过 `0x2fcb4c` 的解析调用，也没有清除原对象里的 BCAL。 |
| 厂商包重读时传空参数 | 现有刷新路径在 `0x2fc7b4` 传入空参数，随后通过 `0x2fc7d4` 进入厂商包处理器。空参数跳过替换载荷，`0x2ff21c` 仍读取对象 `+0x16f48` 的旧缓存。有缓存时按原内容和匹配厂商分段分派，没有缓存才退出。该刷新路径的主机入口及其是否在本次启动被调用，仍未确定。 |
| 普通重配重建 BLM | 同构建整段 A64 代码中，按方法标签查到两处模块初始化调用。冷启动的 `0x3238d8` 遍历模块，落入 BLM 初始化。另一处 `0x326c20` 初始化一个刚分配的 0x90 字节对象，其方法表指向 `0x23ab18`，与 BLM 分开。管线 `+0x3d98` 的直接指针写入只命中构造处 `0x3210ec`。在已追到的正常重配中，未找到重新初始化同一 BLM 对象的入口。 |

正常唤醒在 `0x2902f4` 调用 `did_power_on`，复用 BLM 对象。`0x2cf3b8` 先读取缓存的有效状态，置有重装位时 `0x2cf474` 再从缓存重打包。此路径本身无需重新查询 ADCL。若有效字节为 0，打包器跳过写表，上层仍清待处理位。唤醒附近可能另收属性更新或资源请求，本轮未取得运行日志来判断是否发生。[电源路径原记录](../2026-12-21-bcal/pza-boot-switch.md)

目前没有可逆的正常入口。可用入口需要在块 47 接收与基本配置之间只选择 BCAL 默认态，让 M3 继续按原流程启动。恢复时还要确认原样本重新装载。关闭数据来源、等普通唤醒或看待处理位清零，都无法独立完成这两步。本轮未执行模拟、写入、重启或扫描同一次开机日志。

## 复查

以下在本机构建下只反汇编静态指令，复用此前的版本校验与冷启动、唤醒锚点。直接分支和方法标签检查不覆盖所有间接计算地址。

```sh
PYTHONPATH=experiments .venv/bin/python -B - <<'PY'
import struct

from lac_read import validate
from pza_boot_lifetime import snapshot
from pza_provider_route import instructions
from pza_switch_paths import TEXT

d = validate()[4096:]
snapshot(d)
instructions(d, {
    0x2FC7B4: "mov x1, xzr",
    0x2FC7D0: "movk x16, #0xb1f3, lsl #48",
    0x2FC7D4: "blraa x8, x16",
    0x2FF1C0: "cbz x20, #0x2ff214",
    0x2FF1F0: "str x20, [x22]",
    0x2FF21C: "ldr x8, [x22]",
    0x2FF220: "cbz x8, #0x2ff400",
    0x2FCA5C: "cbz x20, #0x2fcad0",
    0x2FCA64: "cbz x21, #0x2fcad0",
    0x2FCAF4: "mov w19, wzr",
    0x2FCAF8: "b #0x2fcb54",
    0x2CF3B8: "bl #0x2c8214",
    0x2C8318: "mov w10, #0x3624",
    0x2C832C: "str w10, [x8, w9, uxtw]",
    0x2D811C: "mov w10, #1",
})
assert [struct.unpack_from("<I", d, p)[0] for p in (0x87B418, 0x87EB60, 0x880258)] == [
    0x2D8468, 0x23AB18, 0x2FF144,
]
initializers = []
blm_stores = []
for index, (word,) in enumerate(struct.iter_unpack("<I", d[:TEXT])):
    pc = index * 4
    if word & 0xFFFFFFE0 == 0xF2E00000 | (0x5B9F << 5):
        initializers.append(pc)
    if word & 0xFFFFFC00 == 0xF9000000 | ((0x3D98 // 8) << 10):
        blm_stores.append(pc)
assert initializers == [0x3238D4, 0x326C1C]
assert blm_stores == [0x3210EC]
print("J604 validity and reload anchors verified")
PY
```
