# 本机只读复核

先从[研究总图](RESEARCH_MAP.md)定位要核对的结论。这里的复核分为档案检查、按既有数据重算、读暂存二进制做静态检查，以及实际离屏渲染。每项只说明所用材料和通过范围。

## J604 背光的独立复核

在仓库根目录运行以下命令。只需 Python 3 标准库，无需连接 J604。

```sh
python3 -B scripts/reproduce-bcal-static.py
```

[脚本](scripts/reproduce-bcal-static.py)交叉核对公开的历史记录、三组轴、样本大小、两个整屏值和 47 种 ADCL 标签的[主机与 DCP 分派表](evidence/local/2026-12-26-bcal/adcl-dispatch.csv)。历史屏幕摘要来自 26D5036g，未重新采集。默认输出 `staged: null`，表示只检查了公开档案。

在 J604 上复核 26D5036l 的软件路径时，用以下命令。第一条跑全部，第二条只核对接收和重装。

```sh
.venv/bin/python -B scripts/reproduce-bcal-static.py --staged
.venv/bin/python -B scripts/reproduce-bcal-static.py --staged --group receiver --group reload
```

本机模式只运行列出的 26 个静态脚本，按来源 `sources`、接收 `receiver`、配置选择 `selection`、重装 `reload` 分组。需要对应的暂存系统文件、已安装的加载器和显示框架、本项目 Python 环境和系统反汇编工具。旧工具库的导入依赖包括 NumPy、Capstone 和 Unicorn，复核不启动模拟器。不读取逐屏原始缓存或实时显示属性，不执行原厂加载器、诊断请求或校准写入。某个脚本失败时列出名称并返回非零，不自动改用其他构建。

2026-12-26 本机运行的公开档案检查和 26 项静态检查均通过。`hardware_adoption: unmeasured` 指明硬件采用状态未经测量。[研究总图](RESEARCH_MAP.md#j604-默认背光与原表恢复)区分了各项检查能回答的问题。

## 统一入口

```sh
.venv/bin/python -B scripts/reproduce-core.py
.venv/bin/python -B scripts/reproduce-core.py --local --offscreen --public
.venv/bin/python -B scripts/reproduce-core.py --local --camera-root "$CAMERA_ROOT"
```

默认检查 `evidence/` 下的档案，并运行现有解析单元测试、RGB 样点与相机表复算。需要 Python、NumPy、Node。`--local` 另需 macOS 的暂存文件和匹配内屏的 FactoryData、Capstone 和仓库原有的 Python 依赖。`--camera-root` 指向本机历史 re105、re106 的上级目录。`--offscreen` 需要 Xcode 命令行工具，运行三个 CARenderer 对照并核对两套亮块的几何。`--public` 只对 Apple 的固定公开归档成员按 HTTP 范围读取。各组单独报告 PASS 或 FAIL。默认复核和所有选项均不会进入模拟器、重新扫描启动日志、开启窗口拍照或写显示设置。`--local` 和 `--camera-root` 会读匹配的本机缓存，输出仅为汇总。

## 2026-12-24 复核记录

基线为 Mac16,1 / J604、macOS 27.4（26D5036l），Python 3.14.6、NumPy 2.5.2、Capstone 5.0.6、Node 24.18.1。解包的正常启动和恢复 DCP 相同，SHA-256 与旧 26D5036g 记录一致。这支持按同一二进制复核 DCP 静态结论。主机内核、加载器、启动态和其他固件仍各自核对。

| 项目 | 同批复核范围 | 结论的适用边界 |
| --- | --- | --- |
| `archive` | 215 份证据文件。检查 Markdown 的本地文件引用及 JSON、CSV 结构。 | 目录涵盖全量档案。文件检查不报告每个历史实验重新执行。 |
| `archived_numbers` | 9 项解析与数值单元测试。重算窗口 RGB 数字结果、灰阶和 C106 两种布局对照、两批既有电流汇总。 | 窗口取样、统计和电流数值来自既有记录。未制造新的可见窗口或背光采样。 |
| `roundtrip_protocol` | 判定工具的合成自测与空模板的退出码。覆盖零表、旁路、未采用和恢复失败。 | 复核输入与判据。当前没有可供判定的实机逐区峰值电流、PWM 或采用记录。 |
| `local_static` | 核对 iBoot 应答和 DCP 读回边界、块 47、整包解析、双轴和电流表的打包及重装、LEC 完成及两段输出缓冲、PCC 阈值、配对主机加载器的静态锚点。新增 8 处管线模式选择和块接收锚点。实读匹配 BCAL 和 PSF 缓存，复现 36×56×6 和 72 对 PSFA 光学比较。 | 加载、采用和恢复状态仍依赖同次实机回执。历史时间戳日志只查归档。 |
| `archived_camera` | 从旧配准档案重提取 C106 相机表，72 对归档 CSV 逐字节一致。16 个帧记录的 BCAL 两组轴与光学比较重算一致。 | 使用已有相机配准档案，未重新解码 RAW 或复拍。README 的早期整屏指标为另一批项目汇总。 |
| `offscreen` | 重新编译并运行普通 Gain Map 位图、RGB 区域、换色域三个对照，177 行数值与存档一致。编译测试窗并核对两套亮块的几何和灰码。 | 这是当前系统的离屏结果，跨窗样点由 `archived_numbers` 复算。亮块检查仅导出配置。 |
| `public_assets` | 复核公开 26C62 DP855 的两个应用、31 项短请求分派和嵌入式 BLM 包头。复核 J604 板级 `dven` 的 26C60／26D5036g 版间一致性，以及 25G83 五个板型文件的组内一致性。 | 公开资产确认文件与协议边界。J604 SPI 长包的物理接收芯片和本机当前表采用需要额外证据。 |

## J604 的默认背光和 LEC 行组

`.venv/bin/python -B experiments/bcal_stream_phases_static.py` 核对主机 5 个具名方法与 DCP 分派、5 处应用目标模式的请求、唤醒条件和控制字的读写偏移。[记录](evidence/local/2026-12-26-bcal/bcal-stream-phases.md)

`.venv/bin/python -B experiments/bcal_parser_identity_static.py` 核对两组显示和管线接口的对象偏移、四处实参及三段解析代码的全部直接入口。[记录](evidence/local/2026-12-26-bcal/bcal-parser-identity.md)

`.venv/bin/python -B experiments/bcal_indirect_stores_static.py` 核对 310 处间接写入、57 组原子操作及 43 处首参数变址。[记录](evidence/local/2026-12-26-bcal/bcal-indirect-stores.md)

`.venv/bin/python -B experiments/bcal_receipt_conditions_static.py` 核对块 47 的 56 处读取、33 处条件跳转和本屏历史样本长度。[记录](evidence/local/2026-12-26-bcal/bcal-receipt-conditions.md)

`.venv/bin/python -B experiments/bcal_manager_slots_static.py` 核对管理器八项操作、93 张匹配方法表、逐块缓冲区和链表移除的实际范围。[记录](evidence/local/2026-12-26-bcal/bcal-manager-slots.md)

`.venv/bin/python -B experiments/bcal_system_type_static.py` 核对两处类型读取、备用 PCC 模式、LTM 资源分支、块 47 登记和上电写值。[记录](evidence/local/2026-12-26-bcal/bcal-system-type.md)

`.venv/bin/python -B experiments/bcal_boot_keys_static.py` 核对启动参数余下 33 处的来源及 DPTX、通用属性和转发函数的名称集合。[记录](evidence/local/2026-12-26-bcal/bcal-boot-keys.md)

`.venv/bin/python -B experiments/bcal_adcl_result_static.py` 检查整包结果与块 47 的关系、资源 7 和属性重读后的两条配置路径。[记录](evidence/local/2026-12-26-bcal/bcal-adcl-result.md)

`.venv/bin/python -B experiments/bcal_rtk_tunables_static.py` 在暂存 iBoot、DCP、设备树之间核对内屏 39 条掩码写和两组重放条件。[记录](evidence/local/2026-12-26-bcal/bcal-rtk-tunables.md)

`.venv/bin/python -B experiments/bcal_display_roles_static.py` 核对 iBoot 角色描述符、DCP 的 61 项参数节、BLM 构造前的两个条件及后续重装。[记录](evidence/local/2026-12-26-bcal/bcal-display-roles.md)

`.venv/bin/python -B experiments/bcal_user_exit_static.py` 只读核对退出和复位顺序、D106 的属性名及 WPC 备用曲线的四处写入范围。[记录](evidence/local/2026-12-26-bcal/bcal-user-exit.md)

`.venv/bin/python -B experiments/bcal_preset_led_static.py` 核对主机预设块 62、DCP 上电两轮顺序和 LED 小核的两条消费路径。[记录](evidence/local/2026-12-26-bcal/bcal-preset-led.md)

`.venv/bin/python -B experiments/bcal_lifetimes_static.py` 区分显示记录、整包和模块的生命周期，检查 29 处 BLM 获取、跨对象同偏移写入及 VFTG 时序返回。[记录](evidence/local/2026-12-26-bcal/bcal-lifetimes.md)

`.venv/bin/python -B experiments/bcal_psf_fallback_static.py` 检查资源 6 的 BRC 归属、内建复制和提交长度、两种块 53 覆盖范围及内建表的排列。[记录](evidence/local/2026-12-26-bcal/bcal-psf-fallback.md)

`.venv/bin/python -B experiments/bcal_iboot_adcl_static.py` 静态核对 iBoot 的 ADCL 提供者、面板比对、回退分支和 `chosen` 属性字节长度。[记录](evidence/local/2026-12-26-bcal/bcal-iboot-adcl.md)

`.venv/bin/python -B experiments/bcal_adcl_dispatch_static.py` 比对 DCP、两个主机切片的 47 种标签、已归档的四种本屏记录、加载阶段字段和整包迭代分支。[记录](evidence/local/2026-12-26-bcal/bcal-adcl-dispatch.md)

`.venv/bin/python -B experiments/bcal_hibernate_static.py` 与 `.venv/bin/python -B experiments/bcal_loader_sources_static.py` 核对本机静态驱动的休眠分支、显示服务注册、两切片 52 行预设、FDR 和 EAN 共用提示、九份系统文件的目录、设备树的存储声明与 BCAL 提交条件。[记录](evidence/local/2026-12-26-bcal/bcal-hibernate.md)

`.venv/bin/python -B experiments/bcal_validity_writers_static.py` 核对 BLM 表头范围、整段复位、块 47 附件长度和全部一般返回。[记录](evidence/local/2026-12-26-bcal/bcal-validity-writers.md)

`.venv/bin/python -B experiments/bcal_vendor_replay_static.py` 与 `.venv/bin/python -B experiments/bcal_iboot_vendor_static.py` 分别核对两槽处理、Expert 索引重读与厂商刷新，以及内屏描述符、资源回执和索引表。[记录](evidence/local/2026-12-26-bcal/bcal-vendor-replay.md)

`.venv/bin/python -B experiments/bcal_panel_predicate_static.py` 核对 26D5036l 的两套目标表、PCC0DBLC 面板判断和 ADCL 提交后跳过刷新的范围。[记录](evidence/local/2026-12-26-bcal/bcal-panel-predicate.md)

`.venv/bin/python -B experiments/bcal_registration_static.py` 用 26D5036l 暂存 DCP 核对[块 47 登记顺序](evidence/local/2026-12-26-bcal/bcal-registration.md)，追溯 114 处直接登记的分配对象和块号。

`.venv/bin/python -B experiments/bcal_iboot_batch_static.py` 读取暂存 iBoot，核对两张 DCP 装载表、三条准备路径、首屏重试和显示拆除后的整批请求。[记录](evidence/local/2026-12-26-bcal/bcal-boot-order.md#dcp-推迟启动时内屏会不会改用无校准模板)

`.venv/bin/python -B experiments/bcal_boot_order_static.py` 可单独核对[冷启动默认值与资源 7 的交付顺序](evidence/local/2026-12-26-bcal/bcal-boot-order.md)。读取同摘要的本机暂存 iBoot、DCP，核对首屏模板、命令分派、两种电源状态和时序启用条件。没有运行态读取。

`.venv/bin/python -B experiments/lec_axis_consumer_static.py` 可单独核对 26D5036l 的[BCAL 回退和 M3 启用](evidence/local/2026-12-26-bcal/lec-axis-consumer.md)。脚本需同摘要的本机暂存启动 DCP 和仓库已有的 Python 依赖。它解析 13 份内建显示配置，核对有效字节的写入和清零范围，从归档比较结果取得四项相等标志，输出行数、区码长度和推算的五个参数字。它不查询当前显示状态，也不执行固件。此项独立于上面的统一入口。

## 旧结论的输入和重跑条件

| 旧记录 | 复核方式 |
| --- | --- |
| 25G83 的块 46、资源 7/13、主机属性通知和 Aurora 对照 | 按[同版接收登记](evidence/local/2026-12-23-bcal/j604-25g83-bcal-registration.md)和[资源选择](evidence/local/2026-12-23-bcal/j604-25g83-boot-calibration.md)保留引用。重做逐地址检查要使用同版镜像。该构建的[跨板型发行包](evidence/j604-25g83-board-calibration-comparison.md)已独立复跑。 |
| 单组补零、原统计保持、重打包和恢复 | 保留[原来的模拟报告](evidence/local/2026-12-21-bcal/pza-output-filter.md)及输入边界。本轮重读并核对了静态条件与调用者。复跑模拟不在本轮范围。 |
| 实机 LAC、AH 模式下块 64、WPC 切换、预置 UI、跨窗采样及静态开销 | 保留[本机索引](LOCAL_RESULTS.md)中的设备、构建、运行口径。复现当时状态需要对应模式和实机或历史夹具。对当前硬件状态的主张要求同次新观测。 |
| 白场、灰阶与局部光学作用 | 复查这里的历史统计。若要重建旧全屏 C106/C107 整套指标，需要对应批次的归档输入与预测流程。若要验证新原型或 BCAL 因果，要另做同屏同条件的往返拍摄。 |

## 可单独运行的只读属性查询

运行 `python3 scripts/probe_registry.py`。脚本只调用 ioreg，输出固定白名单，不读取或写入固件，不输出序列号、EDID、原始校准字段或共享缓冲区内容。脚本返回的是属性类型与数值，不代表支持配置。某项缺失与该硬件不支持不是一回事。若跨机器对照，记录机型和系统构建号；应先绑定显示服务，再以属性做比较，不依赖枚举顺序。

## 只导出往返对照的固定刺激

以下命令在临时或专用构建目录编译现有的亮块测试窗，再用 `--describe` 输出几何和灰码。在初始化应用前即退出，不会显示窗口或访问显示状态。左右矩形使用从屏幕左上角起算的点坐标，和测试窗正常运行时使用同一份常量。`--offscreen` 会比对该输出与往返协议模板。[历史亮块几何](evidence/local/2026-12-20-bcal/pza-order.md) · [往返协议](evidence/local/2026-12-24-bcal/roundtrip-protocol.md)

```sh
WORK=$(mktemp -d)
xcrun clang -fobjc-arc -Wall -Wextra -Werror \
  -framework AppKit -framework QuartzCore -framework CoreGraphics \
  experiments/pza_order.m -o "$WORK/pza-order"
"$WORK/pza-order" --describe > "$WORK/stimulus.json"
python3 -B experiments/pza-roundtrip.py --template > "$WORK/roundtrip.json"
python3 -B experiments/pza-roundtrip.py --self-test
```

## 不需要硬件写入的光学区分实验

1. 关闭自己的遮罩和动态色温；固定亮度、参考模式、机位、镜头与 RAW 曝光。先以像素配准后的多档整屏灰记录左右成对差异，并以重复照片估计波动。
2. 在两张图中保留目标区域相同灰码和位置，只改变远离 ROI 的对称亮块。两张图控制亮块面积与总亮度，交替采集 A–B–A。若 ROI 的左右残差随亮块位置明显变动，固定二维增益图不足以覆盖全部状态；这还不能区分局部调光与镜头杂散光。另做暗环境与镜头遮光复核。
3. 关/开现有遮罩分别采集 RAW，同时保存同场景截图并比数值。屏幕改变而截图不变只说明该捕获路径没捕到校正，不能单凭这一条断言发生在 DCP。若后续比较虚拟镜像，另测 120 Hz / ProMotion、HDR 激活和输入延迟。
4. 替代路径停止条件：若只能调 RGB 全局曲线或矩阵，且没有屏幕位置输入，它不能直接纠正同灰码在左右不同亮度的现象。若新发现表或纹理，先核对尺寸、坐标、亮度/模式索引和调用者；在没有已知语义与回退之前不写。
