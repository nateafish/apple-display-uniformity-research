# 新启动验证了这块内屏的 ADCL，默认背光状态仍未读回

Mac16,1／J604，Apple M4，macOS 27.4（26D5036g）。本次利用 12 月 22 日 22:58 的新启动，检查前 30 分钟的原有日志。未发起重启、启用日志级别、调用校准器或更改显示设置。

> 12 月 26 日补充。后续 26D5036l 的加载器在[逐屏取数和 EAN 取数前使用相同提示](../2026-12-26-bcal/bcal-hibernate.md#两条相同的加载提示可能来自不同数据源)。本次 26D5036g 记录保留原来的次数和顺序，可确认的逐屏验证仍以独立成功消息为准。

## 开机后约 15 秒，加载器验证了与内屏匹配的 ADCL

首轮查询读到 356,020 条 kernel 日志，其中 949 条包含 IOMFB、AppleDCP 或 RTKit，原厂加载器有 57 条。普通查询未观察到 BCAL 提交成功、提交失败或 kernel 提及。新一轮缩小谓词并包含已有调试级记录，追到一条此前未看到的验证成功消息。

| 阶段 | 观测 |
|---|---|
| 主机取数 | 两次原厂 FDR 取数提示。第一次之后出现一次 `AMFDRDataVerifyInternal` 的 ADCL 成功记录，距启动约 15 秒。 |
| 匹配对象 | 只在内存比对。成功记录的实例字段与产品树里的内屏标识完全相同，且该标识包含于 raw-panel 字段。当前按同一标识读取的 FactoryData 实例含一块 BCAL。日志没有载荷摘要，未据此确认两份载荷逐字节相同。 |
| 其他来源 | 同一次启动处理 LCDCA、OD、DBM。两条 FFR 回退落在 OD 段，和随后第二次 FDR 取数提示分开。CoreRepairCore 的五条 ADCL 提及未提供显示固件的接收回执。过滤掉本机查询工具自身包含 `BCAL` 或 `ADCL` 的日志。 |
| 主机提交 BCAL | 专用成功、失败消息各零。服务运行一次并正常退出。结果与主机加载器在未请求全面装载时静默跳过 BCAL 的代码相符，当时的解析器状态没有独立读回。 |
| DCP 采用 | 针对性的查询有 69 条显示驱动来源记录及 10 条 BLM 名称匹配。没有找到 ADCL 解析结果、重复装载提示、映射失败或带有背光上下文的 13860／20646 记录。实机报告 `NormalModeActive=true`、`ADCLLoadAll=false` 和 `PCCEnable=true`，这些是已发布状态，仍缺 BCAL 的内部有效位及硬件采用回执。 |

进展在于从“尝试取数据”推进到“验证通过的 ADCL 对应当前内屏”。整包通过验证后，仍要区分主机有没有提交第 47 号块、iBoot 或 DCP 自己有没有另行供数。此前已定位到 [主机的 BCAL 静默跳过分支](../2026-12-20-bcal/README.md)和 [DCP 独立整包解码](../2026-12-20-bcal/direction.md)。日志中的 FDR 验证成功不提供默认态或逐屏态的确认。

## iBoot 的另两份配置不能当作同一屏幕的 BCAL 开关

只读核对本机暂存启动 iBoot。此前看到三份模板的 `+0x540` 分别为 1、0、0，本轮向上追到筛选模板条件。第 0 份模板在 `0xc6918` 走编号 11 的查询。查询例程从 `0x43b70` 开始，11 不在分派区间，直接返回 1。于是该模板总会先进入候选表。第 1、2 份模板分别走编号 18、19，分派到不同的硬件状态判断。两者都从 `0x44828` 取得设备状态量。这段没有读到用户预置或 ADCL 的块类型。

随后 `0x197c30–0x197c50` 根据显示描述符的类型和索引从该候选表取完整模板。非索引型描述符直接选第 0 项。模板的 `+0x540` 决定是否查找并封装整份 ADCL。其余两份模板还缺第一份模板中的主色矩阵、gamma、背光等一组往 Expert 发送的属性。就已核对的路线而言，切模板会挪动整套显示配置，无法只让匹配内屏的 BCAL 缺席。[整包资源的原有证据](../2026-12-20-bcal/pza-boot-resource.md) · [与 Expert 属性链的区分](../2026-12-21-bcal/pza-host-publisher.md)

本机仍没有已知入口可稳定切到 13860 及四个共用位全清的默认配置，同时读回局部调光和原表恢复。本轮未试写、重交校准块或重启。下一条值得跟的是能确认 iBoot 第 7 号资源是否已交付，或者能直接反映这次基本配置走了哪条分支的只读来源。

## 复查

已归档[脱敏的来源顺序和计数](boot-adcl-verified.json)。新启动才运行日志查询。`PREVIOUS_BOOT_EPOCH` 用上一轮本机记录的启动时间，验证实例仅在内存中与内屏匹配。

```sh
python3 -B scripts/observe-natural-bcal-boot.py --self-test
python3 -B scripts/observe-natural-bcal-boot.py --source-detail --known-boot "$PREVIOUS_BOOT_EPOCH"
```

在同构建可不调用模拟器，直接核对启动 iBoot 的选择条件。

```sh
PYTHONPATH=experiments .venv/bin/python -B - <<'PY'
import hashlib
import struct

from bcal_direction import dcp_file
from pza_provider_route import instructions

a = dcp_file('*/boot/*/usr/standalone/firmware/iBoot.img4',
             expected_size=3108104, macho=False)
assert hashlib.sha256(a).hexdigest() == 'f65c3531c4ebd077727b7fd64da6044c41eff2e55f4b4b69d46d58492dffbeac'
assert [a[0x2EE028 + i * 0x550 + 0x540] for i in range(3)] == [1, 0, 0]
assert [a[0x235D18 + i * 0x890 + 0x6A1] for i in (1, 2)] == [1, 2]
assert [0x43B98 + struct.unpack_from('<i', a, 0x43CD4 + (i - 14) * 4)[0]
        for i in (18, 19)] == [0x43C40, 0x43C80]
instructions(a, {
    0xC6918: 'cbz x22, #0xc6940',
    0xC6930: 'add w0, w8, #0x11',
    0xC6940: 'mov w0, #0xb',
    0xC6944: 'bl #0x43b70',
    0x43B74: 'mov w0, #1',
    0x43B80: 'b.hi #0x43c24',
    0x43C24: 'ret',
    0x43C44: 'bl #0x44828',
    0x43C84: 'bl #0x44828',
    0x197C3C: 'ldr w8, [x19, #8]',
    0x197C44: 'umull x8, w8, w9',
    0x197C4C: 'mov x8, #0',
})
print('profile selection verified')
PY
```
