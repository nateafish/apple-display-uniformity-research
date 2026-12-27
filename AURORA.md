# Aurora Linux 上的 J604 内屏实验备忘

2026-12-27 · 14 英寸 MacBook Pro M4（Mac16,1 / J604 / T8132）· Arch Linux ARM + GNOME

**[后续实机结果](notes/2026-12-27-j604-bcal-received.md)**　一次性实验驱动已在开屏前取得 BCAL 成功回执。下文保留首次安装与原版采集流程，原版脚本只采集信息。

**安装副本复核**　[Linux ADCL 与 macOS 逐屏数据的比较和接续命令](notes/2026-12-27-j604-calibration-tracks.md)。

**问题**　刘海下方和两侧的固定亮差，有多少来自背光校准表 BCAL 的 S3～S6 分区偏移？最终想在保留动态局部调光的条件下，只消除这四项偏移，再恢复原表验证。**第一次进 Linux，先留原版系统的对照。**

## 从 GNOME 桌面开始

macOS 端已写入约 50 GB 的 Aurora 双系统，安装器最后记录为 `awaiting_recovery`。这是首次采集前的安装状态。装入的是发行版原版内核，未应用本仓库的补丁，也没有改过 BCAL。如果还停在安装器末页，保存工作并按安装器提示关机。长按电源键进入启动选项，选择 **Aurora Arch Linux ARM → Finish Installation**，按屏幕提示完成认证。不要重复分区。

在 GNOME 终端运行。公开仓库克隆无需登录。若提示没有 Git，先执行 `sudo pacman -S --needed git`。若安装软件必须更新内核，先记下 `uname -r`，把更新前后的结果分开。

```bash
cd ~
git clone https://github.com/nateafish/apple-display-uniformity-research.git
cd apple-display-uniformity-research
git rev-parse --short HEAD
cat AURORA.md
bash scripts/aurora-baseline.sh boot
```

以后接着做，进入 `~/apple-display-uniformity-research`，先看 `git status -sb`。工作区干净时可用 `git pull --ff-only` 更新。当前仓库保存研究资料和补丁，**首次采集无需克隆 Linux 内核**。

### 给新会话的接续提示

> 请在当前 Linux 机器上阅读 AURORA.md 和 README.md。先确认机型、运行内核和 DCP 固件依据，再看 ~/aurora-j604-local/ 里同次启动的 boot、display、wake 记录。缺哪组就说明原因并补采，挂起前先提醒我保存工作。先回答是否真的从深睡恢复、是否重走 INITIALIZED、A119 配置和 A451 在开屏前的顺序，以及哪些信息原版日志看不到。把测到的现象和源码推断分开。暂不刷内核、不写校准、不发块 47。保留原版启动项和 macOS。只提交脱敏的结果摘要。

## 第一轮要留的三组记录

只接内屏，保持电源状态、亮度、分辨率、刷新率和缩放不变。记录 GNOME 的自动亮度、夜灯、HDR 和颜色配置。固定相机位置、曝光、白平衡与取景，保留包含刘海和下方对照区的原图。先关掉补偿遮罩。桌面截图无法记录面板实际亮度。

| 阶段 | 操作 | 需要确认的现象 |
| --- | --- | --- |
| `boot` | 原版内核首次登录后运行上面的命令。拍白场、中灰场和黑底亮块左右换边。 | 记下刘海正下方、左右同高位置和下部对照区的亮度差。亮块换边时，观察暗区和光晕是否跟着移动。 |
| `display` | 只让内屏熄灭再点亮，确认没有系统挂起。复拍相同画面，运行 `bash scripts/aurora-baseline.sh display`。 | 区分单纯开关屏与整机睡眠。若系统也挂起，单独标记这次记录。 |
| `wake` | 保存工作。查看 `cat /sys/power/mem_sleep`。若已选 `[deep]`，从亮屏状态用 GNOME 挂起一次，正常唤醒后运行 `bash scripts/aurora-baseline.sh wake`，再复拍。 | 结合内核挂起入口、恢复和退出消息确认实际路径。若为 `[s2idle]`、接口缺失、暗唤醒或挂起失败，照实记录，先不改模式。 |

每张测试图保持相同显示时长和换帧方式。另做一组“只提交一次”和“连续提交同一画面再停止”的对照。画面扫描、主机换帧和局部调光的变化要分开看。记录主观观感时保留实拍。若 Linux 的白场不同，先核对亮度和显示管线，不能据此认定 BCAL 已停用。

[采集脚本](scripts/aurora-baseline.sh)只读系统信息和本次启动的内核日志，结果写到 `~/aurora-j604-local/` 下独立目录。它不会挂起机器或改亮度。看 `system.txt`、`display.log`，核查 `journal-errors.txt`。同一轮的 `boot-id.txt` 应相同。每份 `kernel.log` 都从本次启动开始，按单调时间戳划分阶段，不要把三份直接拼接。若日志权限不足，在同次启动下另存一份：

```bash
umask 077
mkdir -p ~/aurora-j604-local
sudo journalctl -k -b 0 -o short-monotonic --no-hostname --no-pager > ~/aurora-j604-local/kernel-$(date -u +%Y%m%dT%H%M%SZ).log
```

原始日志、照片、启动标识、面板标识和逐屏 ADCL 校准文件留在本地。这个仓库公开可见。

## 第二轮要辨认的 DCP 消息

DCP 是显示协处理器。已有分析依据是 [Aurora Linux 10c4709](https://github.com/aurora-silicon/linux/commit/10c4709bac87ee03eb3a0b6c68012b95ae95fb08) 和 Apple 27.2（26B123）。先核对正在运行的驱动和固件。宿主 macOS 版本、安装器下载的启动资源和 Linux 实际采用的 DCP 方法表要分别记录。版本无法确认时标为未知。

- **首次握手**　查 `INITIALIZED`，看有无 PRC 刷新补偿配置上传（A119，块 5）及后续启动消息 A451。首次握手时内屏可能已经由 iBoot 点亮。
- **睡眠与恢复**　对照关屏请求 A534、D572、释放 A550，再看热重启后是否又收到 `INITIALIZED`。核对补传 PRC、A451、开屏 A534、D572 和背光通知 D598 的相对位置。若只看到 PRC 补传和开屏，优先调查原会话是否沿用。若 A119 确实落在新 A451 之前，继续查下述三个条件。
- **原版日志缺少消息时**　先查现有跟踪点。需要更细的记录时才评估[观测补丁](experiments/aurora-j604-wake-observe.patch)。补丁只给 J604 内屏、27.2 方法表记录 `j604-wake`。按 `seq` 排序并查缺号，结合 `event=resume value=1`、`warm-begin`、`warm-result` 和 `send-error` 判读。`tx-A119-config` 仅记配置发送尝试。原版没有这些自定义日志很正常。

要复核补丁，把匹配的驱动源码树路径传给 [检查脚本](experiments/aurora_wake_patch_check.py)。例如已将对应源码放到 `~/src/aurora-linux` 时，在研究仓库根目录运行 `python3 -B experiments/aurora_wake_patch_check.py ~/src/aurora-linux`。需要 Git、Python 3 和 Clang。脚本检查四个源码文件，在临时副本中正反应用补丁并模拟编译。本次已通过这些检查。完整内核构建、备用启动项和真机日志仍待验证。源码不匹配时先移植，勿强行套用。

## 何时才能判断 S3～S6 的作用

PRC 的 A119 请求使用内联数据。26B123 离线分析中，BCAL 块 47 需要 288 字节描述符及单独的 24,192 字节有效样本。要继续研究 A451 前的时段，必须分别确认**块 47 已登记、样本缓冲区实际映射成功、背光模块还未启用**。D572、D598 和一次 RPC 返回值无法同时回答这三件事。活动时试发有清掉软件有效位的风险。

离线模拟里，直接把样本 S3～S6 清零也改变了统计系数 A、B。若要把光学变化归到分区偏移上，还要控制统计换算，保留 S1/S2、原屏满量程和其他校准项。等到能确认原表可恢复、每次采用哪张表、局部调光仍随亮块变化，再做同一系统内的“原表 → 只停用偏移 → 恢复原表”实拍。后续实验已验证单次接收，原表往返和局部调光仍需实测。

相关资料见[研究总图](RESEARCH_MAP.md)、[启动交接](evidence/local/2026-12-23-bcal/aurora-j604-handoff.md)、[打包输出的离线对照](evidence/local/2026-12-21-bcal/pza-output-filter.md)和[接收条件](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)。旧报告中的构建号和方法号只适用于各自版本。

下一次记录建议写入 `notes/YYYY-MM-DD-j604-aurora.md`。注明内核与固件依据、桌面设置、实际挂起方式、消息顺序、照片对照结果和仍缺的证据。推送前按文件检查改动，避免把原始日志一并提交。
