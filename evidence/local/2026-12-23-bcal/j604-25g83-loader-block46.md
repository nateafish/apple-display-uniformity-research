# 25G83 用户态加载器来源与两路共用的块 46 设置

目标是定位 25G83 的 `IOMFB_FDR_Loader` 和实际发布者，同时从共用提交回调核对是否有只跳过 BCAL 的选项。DCP 使用 [已锁定的 J604 25G83 正常成员](j604-25g83-bcal.md)，以下 DCP 地址仍以解包后代码基址计。

## 同版安装器的可读范围

Luna 找到 Apple 的 25G83 `InstallAssistant.pkg`，按字节范围读取 XAR 文件目录。系统内容位于约 18.37 GB 的 `SharedSupport.dmg`，另有约 17.9 MB 的安装应用 Payload。本轮另从 XAR 读取 `Bom`，用 `lsbom -s` 检查 950 条文件记录，未出现 `IOMFB_FDR_Loader`。公开 IPSW 的 25G83 J604 清单内，`OS` 指向 `094-96884-092.dmg.aea`，`Cryptex1,SystemOS` 指向 `094-97105-093.dmg.aea`。已读取的目录未提供独立的同版加载器成员。本轮未读取完整系统映像或取得用户态加载器。 [Apple 安装器](https://swcdn.apple.com/content/downloads/37/33/140-93587-A_GRFFH93NOL/f944yaqo1cjhh2m0kxrl0zhcpg9yb9qphv/InstallAssistant.pkg) · [构建索引](https://ipswbeta.dev/macos/pkg/26.x/)

因此，`IOMFBLaunchFDR` 能确认到 [同版 AP 显示驱动的启动标志](j604-25g83-adcl-host.md)，尚不能把它与 Expert 整包属性发布或唤醒后重发相连。项目中的旧版加载器反汇编和启动日志只能作为独立对照。

## 两路合并后的块 46 门

资源 7 和 `display-data-adcl` 重读都读取管线 `+0x160` 的解析对象。25G83 构造器在 `0x2ebc88–0x2ebc98` 安装该对象及共用回调 `0x2f882c`。BCAL 解码在 `0x1ab9d8–0x1ab9e4` 将块号 46、288 字节描述符和空的附加索引交给这一回调。

回调在 `0x2f88a0–0x2f88d4` 将块号与设置请求交给管线虚表 `+0x840`。同版表项 `0x839310` 指向 `0x23f90c`，后者在 `0x23f9a8–0x23f9c0` 以操作 1 进入块管理器。查找器 `0x1c940c–0x1c9470` 比较登记块号，再调设置能力槽 `+0x70`。块 46 的该槽 `0x835618 → 0x2a52ac` 只看设置回调 `+0x48` 是否非空。构造器在 `0x29e678–0x29e684` 已给它登记 `0x2a57c0`。普通设置方法 `0x2a5494` 继续检查输入尺寸和回调，再进入接收器。已解析的交付链中未见按来源或 BCAL 开关筛选的分支。

名字相近的 `enableCalibrationCapture` 在 `0x261aa0` 用于另一条调用。该调用经管线虚槽 `+0x928` 进入 `0x2d52a0`，组装 `CalibrationCapData` 和 `CalCapBlockOrder` 采集字典。未看到这些属性参与上述块 46 的登记、设置能力检查或接收。前轮已确认 `ADCLLoadAll` 也不控制 BCAL 解码。 [同版解析对照](j604-25g83-first-swap.md)

目前可定位的是设块与缓存重装的边界。资源 7 可独立提交逐屏表，等待或压住 Expert 属性发布无法覆盖这路输入。两路汇合后仍未找到只选择 13860、保留其他逐屏校准和局部调光的原厂入口。本轮只查静态代码、公开文件目录和现有记录，未运行模拟、安装系统或修改原厂数据。
