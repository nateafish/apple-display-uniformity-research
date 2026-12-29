# J604 内屏 · 回到 Aurora Linux 要做的检查

**进桌面先保持内屏点亮。** 若已经在实验内核上，不要先锁屏、合盖、熄屏、挂起或重启。驱动在首次关屏确认时就可能把周期从 0 改为 1。即使块 47 还没发，之后补读也不能充当前读。已经关过屏或无法确认时，继续做资料核对，标为“本轮无有效前读”。

目标是只清 2,016 个分区的 S3～S6 电流偏移，保留 S1/S2 增益、工作点、满量程码、其他校准、原背光统计和动态局部调光。A 指原样表，B 指只清四列的副本。块 47 交付背光校准表 BCAL。块 55 和 54 分别读背光查找表 LUS 的配置和行。PRC 是另一套刷新补偿，上传 72 张表不能证明交过 47。

**只做资料核查时，完成第 1～3 节和第 7 节即可。若手边已有两份读数，再做第 5 节。** 只有本机已有匹配的实验版本、能核实读取方法且已单独确认实机操作，才考虑第 4 节。第 5 节只比较已有文件。第 6 节列出哪些问题必须分开启动。本文的命令不会让屏幕熄灭、发起读块或提交校准。下载和留档只写本地资料。不要更改启动项、模块、固件、权限或分区。

## 1. 在 Linux 单独取得这份清单和工具

适用环境为内屏 J604 / T8132、Aurora Arch Linux `7.4.0-aurora22`、DCP 27.2.0 / 26B123。用普通桌面账户和 Bash，需要 Git、tar、Python 3 标准库与 systemd 的 `journalctl`。只有可选的源码布局检查需要 Clang。可在一轮普通 Linux 启动时先取齐，留给以后离线使用。若还没进 Linux，只在能认清既有原版入口时把它当资料核查环境。上次记录里的默认项曾是 V3，一次性入口也可能已经消耗，不能凭名称判断本次版本。

[公开清单](https://github.com/nateafish/apple-display-uniformity-research/blob/main/LINUX_TODO.md)位于仓库根目录。在已有 Linux 仓库内执行以下命令即可单独查看最新版。仓库放在别处时改第一行。没有仓库时，可先在主目录用 `git clone --depth=1 --branch main https://github.com/nateafish/apple-display-uniformity-research.git` 新建一份。不要覆盖原目录。

```bash
cd "$HOME/apple-display-uniformity-research" &&
git fetch --no-tags https://github.com/nateafish/apple-display-uniformity-research.git refs/heads/main &&
git show FETCH_HEAD:LINUX_TODO.md
```

在同一仓库内紧接着运行以下命令。若 Git 分页显示清单，可按 `q` 返回终端。下面的命令把同一提交里的清单、四个工具和两项可选检查保存在主目录，不切分支、不合并、不覆盖本地修改。若上一步失败，先停下，不要使用旧的 `FETCH_HEAD`。

```bash
bash <<'BASH'
set -euo pipefail
rev=$(git rev-parse --verify 'FETCH_HEAD^{commit}')
dest="$HOME/j604-linux-handoff/$rev"
files=(LINUX_TODO.md scripts/j604_lus_{host,session,compare,reference}.py
       experiments/j604_{adcl_audit,lus_layout_check}.py)
if [[ ! -e "$dest" ]]; then
    mkdir -p "$HOME/j604-linux-handoff"
    mkdir "$dest"
    git archive "$rev" -- "${files[@]}" | tar -x -C "$dest"
fi
for f in "${files[@]}"; do
    [[ -f "$dest/$f" && ! -L "$dest/$f" ]]
    test "$(git hash-object --no-filters "$dest/$f")" = "$(git rev-parse "$rev:$f")"
done
printf '核对通过，后续工作目录为 %s\n' "$dest"
BASH
```

看到“核对通过”后，进入刚打印的目录。下面各节都从这个目录运行。换终端或另一次开机后，直接进入原目录即可，不需要联网。若已有同名目录但核对不通过，保留现场，先停用这份工具。下面这条 `cd` 只在刚才的仓库中运行，且两步间不能再做其他 `fetch`。

```bash
cd "$HOME/j604-linux-handoff/$(git rev-parse --verify 'FETCH_HEAD^{commit}')"
```

## 2. 先查当前启动是否还能留住前读

- [ ] 只观察内屏，记下有无外接屏、桌面、亮度、自动亮度、夜灯、HDR、刷新率和颜色配置。保持现状。不需要拍照。
- [ ] 运行下面的检查。日志仅在本机看，不要复制原文到回传表。若出现权限提示，不提权。无法确认周期 0 时只做资料核对。

```bash
uname -r
python3 -B scripts/j604_lus_host.py --local
cat /sys/power/mem_sleep
journalctl -k -b 0 --no-hostname --no-pager -o short-monotonic |
  grep -Ei 'j604|apple[-_ ]?dcp|iomfb|bcal|adcl|lus|prc|warm-|suspend|resume|A119|A120|A451|A534|D572'
```

这份筛选只帮忙定位。`journalctl` 给出的是本机日志，日志本身可能含标识，勿转发。没有匹配、日志从中途开始或驱动没打印相应事件时，不能据此填写“未关屏”或“未发送”。必要时在本机用 `journalctl -k -b 0 --no-hostname -o short-monotonic` 查看上下文。方括号中的 `[deep]` 表示当前选项，是否真的深睡要看该轮入口和退出。没有此文件或选中 `[s2idle]` 时如实记录，不切换模式。

- [ ] `profile=J604_26B123` 表示设备树匹配。核对 `running_id_available`、`local.copies_matching_running_build`、`v5_lus_sources`、`v5_lus_with_crc_hints`、`verified_board_files` 和 `skipped_files`。首次 `--local` 通常显示 `version_label=unconfirmed`。即使有多个构建副本匹配，也要找打包记录确定版本。脚本只查 `~/aurora-j604-local` 和 `~/src` 下前十层的候选，不解压模块，零个匹配只说明本次范围内没找到。
- [ ] 若可能是 Wake 或 Resume 且仍在周期 0，优先核对下节的运行模块、首次跳过、附件、完整读取入口和参考保存条件。已经具备全部条件时，先安排第 4 节的前读，历史资料可留到后读完成后再查。没有核准入口或授权就停在只读检查。

## 3. 同一次启动可做完的资料核对

### 运行模块、V5 源码和已有记录

先在本机查候选文件。目录缺失时跳过，不要把输出的完整路径带回。

```bash
for root in "$HOME/aurora-j604-local" "$HOME/src"; do
    if [ -d "$root" ]; then
        find "$root" -maxdepth 11 -type f \( -name 'j604-v5.inc' -o -iname 'appledrm*.ko' \
          -o -iname 'J604-dven.im4p' -o -iname '26B123.dven' -o -name 'kernel.log' \) -print
    fi
done
```

- [ ] 从构建或打包记录找到本次候选的源码和**已解包**的 `appledrm.ko`。只在知道对应版本时填写。下方提示输入绝对路径，不加引号，不用 `~`。源码可填内核树根目录或 `drivers/gpu/drm/apple`。可用标签为 `Stock`、`Readback`、`Wake`、`Resume`、`Auto`、`V3`、`V4`。`Stock` 指原版，`Readback` 指只读 LUS 的版本，`Wake` 指单次版。旧 Auto 和修订版 Resume 的内核名与启动参数可以相同。

```bash
read -r -p '本地源码目录：' src
read -r -p '构建记录中确认的标签：' profile
read -r -p '已解包的模块文件：' ko
python3 -B scripts/j604_lus_host.py --local --source "$src" --candidate "$profile" "$ko"
```

若暂时只有已知构建的模块文件，可略去 `--source "$src"`，先比构建。只有 `matched_candidate` 和已知构建相符且无 `unresolved` 才算匹配。可在同一命令重复添加 `--candidate 标签 文件` 比对多个版本。标签来自本人核实的记录，脚本只比构建标识。若 `no_build_match`、`ambiguous_labels`、`file_unavailable`、版本不符或模块已换，停止当前轮实机计划。仍可继续核对旧资料。

- [ ] 按 `source_hints` 给的行号在本地看 `j604-v5.inc`、`dcp.c`、`iomfb.c`、`iomfb_template.c`。记录构建准备的是 A 还是 B，周期 0 是否跳过，何时计算关屏次数、消耗尝试、失败锁定、成功后是否重发。确认全读与抽查如何区分、每次启动允许几遍、两组是否都读、何时保存首次参考、返回的是分组 CRC32 还是完整行。只看源码，不访问诊断节点。下列命令列出候选行，并保留行号，适合回到相应文件核对上下文。若选错了目录就停下重新核对，不能从一条匹配直接判定功能存在。

```bash
(
    test -n "$src" && cd "$src" || exit 1
    if [ -d drivers/gpu/drm/apple ]; then cd drivers/gpu/drm/apple || exit 1; fi
    for f in j604-v5.inc dcp.c iomfb.c iomfb_template.c; do
        if [ -f "$f" ]; then
            printf '\n%s\n' "$f"
            grep -niE 'j604|bcal|_lus|lus_|crc32|v5_|a120' "$f"
        fi
    done
)
```
- [ ] 有 Clang 时，可运行 `python3 -B experiments/j604_lus_layout_check.py "$src"`。该项只检查 A120 的参数、请求和回复结构，预期为 84、92、4,100 字节。通过不代表有读取权限或已经读表。
- [ ] 查看本机已有的 `kernel.log`，若有持久化日志可用 `journalctl --list-boots --no-pager` 在本地选轮次。比如核对上一次启动时用 `journalctl -k -b -1 --no-hostname -o short-monotonic`，先确认该轮存在。按启动、内屏、模块加载和关屏周期各自分组，不能把几个累计日志首尾相接。查下面四类已知记录，优先找此前尚未确认的 Resume 启动。旧资料足够时不重做。

| 版本 | 已有证据与本次要找的差异 |
| --- | --- |
| Stock / Readback | 原版主要取 PRC。单独读回版曾在首次关屏前读到组 0、组 2 各 130 行，分组校验都与板级表相符。该轮没有独立交付 |
| V3 / V4 | 四次整包重读每次都出现两次配置和 260 条写行失败，V4 还动过增益。仅核对旧记录，不用它们做单块对照 |
| V5 Wake | 一次启动中 5 次深睡恢复、6 次普通重亮，仅首次深睡有独立块 47 成功回执。后续只有 PRC 不等于 47 被拒。缺同轮交付前后的全读 |
| 旧 Auto / Auto Resume | 旧 Auto 在周期 0 获状态 2，汇总 −121，随后锁定。Resume 只确认过启动包，需从运行模块、首次接管跳过及每一次重亮的回复辨认。缺跳过提示时先查附件是否准备好 |

### Linux 能看到的校准副本

- [ ] 安装归档中的 ADCL 已与原厂记录逐字节相符，无需重新读取管理员资料。现在只查 Linux 本次启动可读的候选文件及已有构建记录。板级 LUS 参照是 `J604-dven.im4p` 或 `26B123.dven`，与逐屏的 `adcl.bin` 用途不同。

```bash
cat /sys/module/firmware_class/parameters/path
for f in /run/aurora-firmware/vendorfw/apple/display/adcl.bin /usr/lib/firmware/apple/display/adcl.bin; do
    if [ -f "$f" ] && [ -r "$f" ]; then
        printf '%s\n' "$f"
        python3 -B experiments/j604_adcl_audit.py "$f"
    fi
done
```

只对未压缩且无外层封装的已有文件使用。可将两份文件路径同时传给该脚本，核对 `identical_adcl`、`identical_bcal`、`identical_prefix_and_pad`、`identical_s1_s2`。预期原厂完整包为 `full`，含 1 条 BCAL、72 条 PRC、PSFM 和 PSFA 各 1 条，共 2,016 区。若为 `BCAL-only`，它仅含背光项。路径为空、文件缺失、只有压缩副本或无法解析都照实记录。不要替换文件。当前搜索路径和候选内容还须对上同次启动的请求及解析记录，才能判断当时的来源。内屏 DCP 在 Linux 接管前已可运行。若本地有引导交接记录，只记 Aura 版本、是否保留已有内屏会话及证据来源。来宾系统、原生 macOS 和 Linux 各记各的启动。

## 4. 需要单独确认的同一次启动对照

**先停在主动查询之前。** 只有已经确认现有构建、已知可恢复的原版环境、用户明确同意这一轮的主动查询和电源转换，才按下面的顺序安排。旧版全读需要管理员调用，可能占用显示队列。实验内核还可能在普通熄屏恢复时自动交表。仓库没有经本地版本核实的通用全读命令。不要猜节点、补权限或试投块 47。条件不齐时把缺项填在第 7 节，结束实机部分。

### 4.1 首次关屏前的前读

- [ ] 同一内屏、同一启动、同一模块自加载以来未换绑。核准为 Wake 或 Resume，首次接管有跳过依据，附件已就绪，周期为 0。没有早先的关屏确认、独立提交或整包重读。已确认本地接口支持两次完整读和保存首次参考，已区分原样 A 与清列 B。
- [ ] 若本轮使用仓库的检查点工具，按下表在对应时刻分别运行留档命令。每轮取新的本地代号，限 1～40 个英文字母、数字、下划线或连字符。沿用第 3 节刚核对过的 `profile` 和 `ko`。每次只输入当前一步，**不要连续执行各阶段**。

```bash
read -r -p '本轮本地代号：' run
```

| 时刻 | 此时只留一次位置记录 |
| --- | --- |
| 首次关屏前，准备做前读 | `python3 -B scripts/j604_lus_session.py "$run" before-start "$profile" "$ko"` |
| 前读两组已完成，确认周期 0 参考已保存，相关日志已到 | `python3 -B scripts/j604_lus_session.py "$run" before-end "$profile" "$ko"` |
| 一次交付后已稳定亮屏，若有挂起则已退出，准备做后读 | `python3 -B scripts/j604_lus_session.py "$run" after-start "$profile" "$ko"` |
| 后读两组已完成，日志已到，还没第二次关屏 | `python3 -B scripts/j604_lus_session.py "$run" after-end "$profile" "$ko"` |
| 两遍和四个位置均已留存 | `python3 -B scripts/j604_lus_session.py "$run" check "$profile" "$ko"` |

脚本只在 `~/aurora-j604-local/lus-pairs/本轮代号/` 创建四个私有记录，核对本次启动、模块和内核日志位置。正常结果为 `display_requests=0`、`delivery_verified=false`，最终 `checkpoints=4`。它不读取 LUS，也不验证交付。日志不可读、截断、没有新增记录、目录不合要求、已存在同名位置或身份变化时停止，不覆盖、不补造事件，不为凑日志再读一遍。

- [ ] 前读在 `before-start` 与 `before-end` 之间，使用另行确认的本地全读方式。先核对两组块 55 的版本、三轴和维度 10、9、2、4。每组块 54 按原始坐标各取 90 + 40 行，组 0、组 2 都必须是 130/130，无重复、超时或错误。每遍共 262 个请求。抽查一行不算全读。
- [ ] **前读完成后先核对板级参照，确认驱动确实保存周期 0 参考。** 参照不符、无法核实、前读中途换周期或没有保存，保留现状并停止这一轮。第 5 节给出文件比对办法。

### 4.2 一次关屏和恢复

- [ ] 只核对已安排且已获确认的一种恢复。优先核对从亮屏开始的一次深睡恢复。不要为了试验先普通熄屏。记下真实的深睡入口、平台返回、挂起退出，区分仅显示关停（DPMS）、浅睡 `s2idle`、暗唤醒及失败。电源转换须由用户先保存工作并另行确认。
- [ ] 从关屏确认起记录周期 1。若已有 `j604-wake` 记录，先按序号查缺失，再核对停机接受或拒绝、`warm-begin` / `warm-result`、`INITIALIZED`、A451、A534、D572 及开屏检查。缺哪项就记未知，不能用 PRC 补传推定显示协处理器（DCP）重启或保留同一个对象。
- [ ] 同周期应能依次确认 **实际补传 PRC 72 张并成功 → 独立块 47 提交返回 0 → 对应回调有有效的 4 字节状态 0 → 等待方汇总成功且未锁定 → 请求开屏 → 开屏成功**。A119 还可携带 PRC，需从同一笔请求辨认 47。只看到提交返回 0、PRC 函数跳过后返回 0 或管线开启均不够。
- [ ] 如果有明确的内核来源时间 `_SOURCE_MONOTONIC_TIMESTAMP`，可算提交到回复、回复到请求开屏的相对微秒数。若同时有 `_SOURCE_BOOTTIME_TIMESTAMP` 且两者冲突，或仅有 `short-monotonic` 显示时间，不报微秒间隔。不要将用户态留档时间与内核时间相减。
- [ ] 只要出现额外提交、超时、空回复、状态非零、锁定、重绑定、整包重读、LUS 新报错或显示异常，停止进一步操作。分开记“未发”“已发未确认”“拒收”“记录不完整”。迟到回复单记，不补发，不再用一次关屏尝试恢复。

### 4.3 恢复结束后、第二次关屏前的后读

- [ ] 稳定亮屏后再做 `after-start`，不要在预热或恢复途中读表。用与前读相同的方法读两组并留 `after-end` 和 `check`。确认仍是周期 1、参考仍在，两次读取本身均未跨周期。两遍合计 524 个请求。漏一行就标不完整，不能用上次启动或下一轮补齐。
- [ ] 在前后同一轮查**已经存在且能确认来源**的额外记录。分别记实际选用的 LUS 组和页、背光处理器本次采用的 35 项统计（前 2 项和其余 33 项）、2,016 区分区表、S1/S2、轴、满量程码和其他校准。只有确认这轮全部分区有效时，非零偏移计数为 0 才能说明 8,064 项全清。动态局部调光有无独立的运行证据另记，缺失就填未知。
- [ ] A120 的 54/55 只读取 LUS 软件表。块 47、70 在核对版本中只有设置入口，57 是软件副本，71 是 54 项区域汇总，64 会主动触发采样，本轮不调用。即便 35 项统计完全相同，各区也可能不同。不要把背光帧数增加、某轮没报错或未读到数据写成“已保留”。

## 5. 仅比较已有的本地文件

下面的 Python 工具不连显示设备，只接受已保存的本地普通文件。先明确记录来自两次独立读取。若本机只有日志，先在本地核对输出字段和缺行情况。脚本不自动把日志变成 JSON。不要把参照文件复制为前读或后读。

- `groups` 格式是一个仅含 `groups` 的 JSON 对象，数组中两条记录各有整数 `group`（0 或 2）、整数 `rows`（130）和 `crc32`（8 位十六进制字符串）。校验值只在本机填写。
- `blocks` 格式是一个仅含 `blocks` 的 JSON 对象，数组有 262 条。每条仅有整数 `block`、数组 `key`、整数 `ret` 和 `status`、十六进制字符串 `data`。55 的键为组号数组，54 为三轴原值加组号。比配置的前 74 字节、每行前 38 字节。每组 5,014 字节，保留全部坐标，不能按内容去重。

在 Bash 中输入实际文件的绝对路径。逐行数据保持 `opts` 为空。仅有分组 CRC32 时，须先从对应源码确认每组从配置开始、各行覆盖有效字节，三轴从外至内的遍历顺序及 `crc32_le` 初值和末尾异或，不能按校验结果反推。

```bash
read -r -p '公开的 26B123 板级文件：' board
read -r -p '前读 JSON：' before
opts=()
```

仅在分组格式下补充下面的参数。逐行格式跳过此框。

```bash
read -r -p '从外到内的轴顺序（xyz 的实际排列）：' order
read -r -p '初值（zero 或 ones）：' seed
read -r -p '末尾异或（zero 或 ones）：' final
opts=(--order "$order" --seed "$seed" --final-xor "$final")
```

先将前读与板级表单独核对。板级文件应为 26B123 公开版 `J604-dven.im4p` 或同内容的 `26B123.dven`，程序在本地核对版本。换终端后需要重新填写第 5 节的路径和校验参数。

```bash
python3 -B scripts/j604_lus_reference.py "$board" "$before" "${opts[@]}"
```

**有意省略后读参数时只核对前读。** 上一条命令只返回 `before` 这一项比较。此时 `all_match=true` 仅表示前读匹配板级表，不能登记为前后相同。

取得后读后再核对三组关系。若缺板级文件，但两份数据格式和算法相同，只能做第一项前后比较。

```bash
read -r -p '后读 JSON：' after
python3 -B scripts/j604_lus_compare.py "$before" "$after"
python3 -B scripts/j604_lus_reference.py "$board" "$before" "$after" "${opts[@]}"
```

**三项比较必须同时返回 `before`（前读对板级表）、`after`（后读对板级表）和 `between`（前读对后读）。** 只有这三项都在且 `all_match=true` 才能登记为三项一致。传入空路径 `""`、空文件或内容为 JSON `null` 的后读文件，参照工具都应返回 `invalid`，退出码为 2。把本轮标为“后读无效”，停止判读，不得省掉参数重跑后填成通过。

上述两种内容比较命令的退出码 0 表示该项相同，1 表示不同，2 表示不可比较。`group_crc32` 只能报告分组校验是否一致。`by_key` 要逐组确认配置相同、共同键 130、只在一侧的键和变动行均为 0。内容相同仍须另查中间确有一次成功交付。

## 6. 哪些可以合并，哪些必须分次

**一次回到 Linux 可以完成所有资料核查。一次启动只能有一个首次关屏前的基线。** 下表按需使用。没有相应构建或生效读数时，直接标明缺项，不用逐项重启。

| 安排 | 可以合并的项目 | 必须分开的情况 |
| --- | --- | --- |
| 当前任一 Linux 启动 | 运行环境、已有源码和模块、历史日志、磁盘副本、板级参照、旧数据复核、填写回传表 | 原版或只读版的前读不能给另一次 Wake 使用。版本不明时保留核查结果即可 |
| 一次有效的 Wake 启动 | 第一次关屏前读、一次已确认的交付与恢复、后读、同轮统计和分区已有记录。若有后续自然发生的周期，后读完成后另记重发、PRC、重建与实际沿用证据 | Wake 最多尝试一次，失败也可能消耗名额。要比较“首次普通重亮”和“首次深睡”，需各用一次新的有效启动，不能把同一次启动的第二轮作首轮 |
| 原样与清列对照 | 每轮内部均用相同顺序、同一种恢复和相同设置。已有原样 A 的单独重送对照优先，再看 B 和恢复 A | 一次性构建的 A、B、恢复 A 分属不同启动，且每轮都需自己的前读。普通开机未提交不算原样重送。未核实有这些构建时，填待准备，不部署 |
| 修订版 Resume | 先从旧资料查实有没有真正运行。若有，按周期逐一记录首次跳过、普通重亮与深睡各自是否再送。首个前后对照必须在第二次关屏前结束 | 与旧 Auto、Wake 分开。多次重亮只回答是否重发，无法补成多次周期 0 前后对照 |
| 跨启动保留 | 每轮分清磁盘副本仍在、Linux 本次重新交付、DCP 自行重装、背光实际采用 | 新一次 Linux 启动另记。若将来核实能否延续到原生 macOS，暖重启与完全关机后启动另列，前一轮 A/B 各自配对。此项需要用户另外安排，不能用当前回执代替 |

## 7. 现场填写和带回 Mac

每次启动填一张。第 1 节导出目录名的前 7～12 位就是清单公开提交短号。若做了多个周期，复制“后续周期”一行。没有做的填“未做”，查不到填“未知”，遇到限制填具体阶段。**只做完第 1～3 节也请带回这张表。**

可手抄，或在导出目录用以下命令单独生成一份本地空表。只写新文件，不覆盖旧记录。填写时不要把真实文件名、路径或日志粘贴进去。

```bash
python3 -B - <<'PY'
from pathlib import Path
src = Path("LINUX_TODO.md").read_text(encoding="utf-8")
template = src.split("\n```text\n", 1)[1].split("\n```", 1)[0]
with Path.home().joinpath("j604-linux-result.txt").open("x", encoding="utf-8") as f:
    f.write(template + "\n")
PY
```

```text
J604 Linux 现场摘要
本轮代号（自定 A1、B1 等，非设备标识）____  清单公开提交短号____
内核____  J604 / 26B123 匹配____  当前版本标签____  模块与打包记录匹配____
内屏及外接情况____  桌面与显示设置有无变化____  mem_sleep 选项____
匹配模块副本数____  V5 读表源码候选数____  板级文件核验数____  跳过文件数____
固件搜索位置类别（运行时 / 系统 / 其他 / 未知）____  ADCL 完整性及副本是否相同____
已查历史启动类型____  Resume 是否有真实运行证据____  引导交接依据____
全读入口已核准（是 / 否 / 未知）____  可用遍数____  保存周期 0 参考的条件____  输出精度____
首次接管跳过____  附件就绪____  首次关屏前有无交付____  周期 0 可确认____
前读组 0 __/130、组 2 __/130  配置及坐标____  已保存参考____  各组对板级参照____
本轮输入（A 原样 / B 只清四列 / 未知）____  转换（deep / DPMS / 其他）____
关屏确认____  停机及热重启证据____  实际 PRC 补传张数及结果____
独立 47 提交次数及返回____  回复有效性 / 长度 / 状态____  汇总 / 锁定____
回复早于开屏请求____  开屏结果____  挂起退出____  可核实的相对间隔（微秒）____
后读组 0 __/130、组 2 __/130  参考仍在____  各组对板级参照____
同启动、同模块、未跨周期____  检查点数____  前后各组是否一致 / 变动行数____
整包重读次数____  LUS 行错误数____  丢记录、重试、其他异常____
实际生效证据来源____  当前 LUS 组和页____  统计前 2 / 后 33 项与 A 是否一致____
分区覆盖数____/2016  非零偏移总数____/8064  S1/S2、轴、满量程及其他校准是否相同____
动态局部调光状态和依据____  后续周期（方式 / PRC / 47 / 重建或沿用证据）____
停在哪一步____  原因或工具返回的错误类别____  尚需用户确认____
```

核对后只带回填好的纯文字摘要。可把 `~/j604-linux-result.txt` 单独复制到自己已有、两边都能使用的文件传输位置。若没有现成的共享位置，手抄摘要即可。切回 Mac 后先检查这份文字里没有标识，再粘贴摘要或单独提供这个文本文件。若文件已存在，先另存上一轮摘要，再给本轮建新表。无需让 Mac 读取 Linux 分区。不要公开提交现场文件。原始日志、检查点、启动和构建标识、校验值、设备标识、逐行 JSON、校准与固件留在 Linux 本地。

依据都在公开仓库。需要追查细节时可看[同次启动读回方案](https://github.com/nateafish/apple-display-uniformity-research/blob/main/notes/2026-12-29-j604-linux-lus-pair.md)、[Wake 实机与旧 Auto 对照](https://github.com/nateafish/apple-display-uniformity-research/blob/main/notes/2026-12-28-j604-linux-auto-rejected.md)、[Resume 打包核对](https://github.com/nateafish/apple-display-uniformity-research/blob/main/notes/2026-12-28-j604-linux-auto-resume-check.md)、[交付与取样](https://github.com/nateafish/apple-display-uniformity-research/blob/main/notes/2026-12-29-j604-calibration-path.md)和[统计相同而分区不同的例子](https://github.com/nateafish/apple-display-uniformity-research/blob/main/notes/2026-12-29-j604-macos-readback.md)。
