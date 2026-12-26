# 11:15 启动再次验证了匹配内屏的 ADCL

2026-12-23，Apple M4，Mac16,1／J604，macOS 27.4（26D5036g）。本机启动时间为 11:15:37。读取启动后第一分钟的现存日志，只在内存中比对面板标识。

> 12 月 26 日补充。后续 26D5036l 的加载器在[逐屏取数和 EAN 取数前使用相同提示](../2026-12-26-bcal/bcal-hibernate.md#两条相同的加载提示可能来自不同数据源)。本次 26D5036g 记录保留原来的次数和顺序，可确认的逐屏验证仍以独立成功消息为准。

主机加载器出现两次 FDR 取数提示。第一次之后的 ADCL 验证成功消息与当前内屏标识一致，距启动 **20 秒**。加载器随后分别处理 LCDCA、OD 和 DBM。所查第一分钟内，加载器专用的 BCAL 提交成功和失败消息各零。此前 22:58 的启动在约 15 秒后已有同类验证记录。本次结果确认另一轮启动也重复出现了与当前内屏匹配的验证成功。[前一次启动记录](boot-adcl-verified.md)

包含调试级记录的查询超时，缩小至加载器和信息级记录后完成。另一次只查内核数字字样的查询超时前输出了 47 条完整记录，其中 14 条含独立的 13860 或 20646 数字。按显示驱动来源或背光、DCP、BCAL 等上下文筛选，这些记录无一匹配。部分输出不代表完整覆盖，当前仍未取得本次启动的 DCP 交付、BCAL 采用或配置读回。日志验证成功也没有提供载荷摘要。

三路并行检查没有提出可验证的原厂默认背光入口，因而没有安排唤醒或恢复试验。本轮未修改原厂数据、发出设备写请求、运行模拟或重启。

## 复查

在仓库根目录运行。范围锁定在本次启动的第一分钟，使用已有脚本的脱敏分类，只输出计数和距启动时间。

```sh
.venv/bin/python -B - <<'PY'
import json
import runpy
import subprocess

probe = runpy.run_path("scripts/observe-natural-bcal-boot.py")
result = subprocess.run(
    [
        "/usr/bin/log", "show", "--style", "ndjson", "--info",
        "--start", "2026-12-23 11:15:37", "--end", "2026-12-23 11:16:37",
        "--predicate", 'process == "IOMFB_FDR_Loader"',
    ],
    capture_output=True, check=True, text=True, timeout=25,
)
print(json.dumps(probe["detailed_counts"](
    result.stdout.splitlines(), probe["panel_identifier"](), 1797995737,
), indent=2))
PY
```
