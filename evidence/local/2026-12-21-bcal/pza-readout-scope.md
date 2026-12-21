# 背光统计能否区分四个控制位

2026-12-21 · Mac16,1 / J604，macOS 27.4（26D5036g）。上次只在 [DCP 和背光两个组](../2026-12-20-bcal/status.md)查找校准名称。这次扩至 IOService 中公开 IOReportLegend 的服务，查找与分区表、LEC 出图及电流偏移有关的通道。只读通道说明，未订阅计数器，未读取会推进诊断游标的 powerlog，也未改变显示设置。

## 唤醒和背光更新有计数器，电流表的采用时刻仍未知

本次读到 302 个服务、10161 行通道记录。9748 行有名称，10032 行首项为可按无符号 64 位数读取的编号，两者有重合。对组名、子组名和通道名应用下方匹配条件，命中 0 行。将数字编号按两种字节序解释为短字串，也没有命中。此检查会漏掉没有可读名称的记录、其他缩写和只在运行时出现的通道。

DCP 的 181 行具名记录中，Sleep count、Wake count、bl_frame_count、bl_update_count 和 azl_accum 各见一次。backlight report 的 7 行具名记录中有一项 MicroAmps value。前两项是以后划分睡眠和唤醒时段的候选。采样时刻、更新条件和 MicroAmps value 的来源均未核实。没有依据用这些通道回读第 2～5 位或确认某一帧采用了 S3～S6。

## 哪些旧测量可以用作对照

- [作业记录](../2026-12-20-bcal/pza-jobs.md)显示 Mapper 出图和 LTS 统计都用第 16 位和同一完成回调槽。两者来自不同的作业请求。[LEC 启动前读到的 36 个数](pza-first-lec.md)是启用 PL 条件下的按行数据。以上观察无法定位电路首次取用电流表的时刻。
- [电流换算](../2026-12-20-bcal/pza-telemetry.md)中，即使分区输入不动，更改整屏统计系数也会改变结果。LTS 和 powerlog 共用统计来源，后者的汇总电流丢失了分区位置。
- [交换相同亮块](../2026-12-20-bcal/blm-zone.md)时，刘海近区与同高度外区的左减右汇总电流均差约为 +0.503 和 +0.319 mA。50 mm 历史白场在两区分别左高 10.29% 和 12.52%，27 mm 的排序也相反。局部刺激与历史白场分属不同场次，且[窗口层级](../2026-12-20-bcal/pza-order.md)能改变部分区域差值的符号。两区适合保留作同场对照，不能凭现有数据判定左侧过补偿。

能改变判断的证据包括可归属到某个分区表的独立选择与生效状态，或能在保持其余设置不变时单独撤销电流组的正常接口。单独增加相同设置下的亮块交换次数仍无法区分四位。

## 通道图例复查

以下代码只打印计数。排除 ADCLK 时钟名称，避免与 ADCL 混淆。服务数量可随外设和系统状态改变。

```python
import plistlib, re
from collections import Counter
from subprocess import check_output

services = plistlib.loads(check_output([
    '/usr/sbin/ioreg', '-a', '-l', '-d', '1', '-r', '-k', 'IOReportLegend',
    '-p', 'IOService']))
terms = re.compile(
    r'PZA|BCAL|ADCL(?!K)|BLM|SLOPER|PCC2D|'
    r'(?<![a-z])(?:LEC|LTS|LAC|LED|mapper)(?![a-z])|'
    r'zone[_ -]*(?:current|bias)|current[_ -]*(?:offset|zone)|led[_ -]*cur',
    re.I)
c = Counter()
for service in services:
    for entry in service.get('IOReportLegend', []):
        if not isinstance(entry, dict):
            continue
        group = entry.get('IOReportGroupName', '')
        subgroup = entry.get('IOReportSubGroupName', '')
        for row in entry.get('IOReportChannels', []):
            if not isinstance(row, list) or not row:
                continue
            c['rows'] += 1
            n = row[-1] if isinstance(row[-1], str) else ''
            c['named'] += bool(n)
            if group in ('DCP', 'backlight report'):
                c[group] += bool(n)
            c['term_matches'] += bool(terms.search(' '.join((group, subgroup, n))))
            if isinstance(row[0], int) and 0 <= row[0] < 2**64:
                c['numeric_ids'] += 1
                b = row[0].to_bytes(8, 'big')
                c['id_matches'] += any(terms.search(x.decode('latin1')) for x in (b, b[::-1]))
            if group == 'DCP' and n in ('Sleep count', 'Wake count', 'azl_accum',
                                       'bl_frame_count', 'bl_update_count'):
                c[n] += 1
            if group == 'backlight report' and n == 'MicroAmps value':
                c[n] += 1
print(len(services), dict(c))
```
