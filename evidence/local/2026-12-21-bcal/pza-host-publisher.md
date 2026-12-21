# 主机怎样使用 dcpexpert-service

2026-12-21，Mac16,1 / J604，Apple M4，macOS 27.4（26D5036g）。对照本机 arm64e 用户态库、原厂加载器、同版暂存内核及显示固件。未接口试写、启动加载器、变更显示状态或重复检索本次启动日志。

**iBoot 有一条向显示服务传送整包 ADCL 的路径。macOS 上已经找到连接 Expert 服务的正常客户端，但还没有找到向该服务实际发布 ADCL 的组件。** BrightnessControl 明确通过它读取两个亮度控制参数，内联属性设置的上限为 490 字节。BCAL 单块仅分区样本就占 24192 字节。原厂 FDR 加载器则把 BCAL 解成第 47 号块，经帧缓冲接口提交。

## AP 的服务名与 DCP 的端点为何不同

AP 的 AppleDCPExpert 绑定 `dcpexpert-service`。在同版 AppleDCP，`0xfffffe000934a3e4–0xfffffe000934a454` 对这个绑定发送 `0xc1`，载荷为 8 字节。DCP 的 `dcpexpert-epic` 在 `0x17ebb8 → 0x17ec0c` 检查相同长度及电源请求。第二个对照是 `0xc2` 的 344 字节回复，AP 在 `0xfffffe000934bb1c–0xfffffe000934bb44` 检查，DCP 在 `0x17f1e0` 生成。两个独立的消息合同把 AP 名称和固件端点对应起来。

AppleFirmwareKit 的 `AFKEPInterfaceServiceKextV2::handlePublishEvent` 响应远端服务发布，依次检查报告的 `name`、`interface-name` 或报告头内名称。AP 端同名 IORegistry 节点的存在仅能确认服务发现。该内核中跟到的 Expert 发送路径用于电源和遥测。名字相似的 `AFKIOServiceClient::setProperty_rpc` 处理的是 `0x81` 反向消息，写 AP 的 IOService。正常 AFK 用户客户端的队列路径会把调用方给出的选择号转给绑定端点，框架本身未提供 ADCL 值。

## 为什么两个正常客户端都不能直接交付校准表

- **BrightnessControl** 的 `parsePAABFromProvider:andIOMFB:` 在 `0x2391d9f20` 取得 `dcpexpert-service` 常量，随后通过 `CBAPEndpoint` 读取 `vbatt-current`、`luminance-ratio`，两项都要求 4 字节。通用设置方法在 `0x2391ce14c–0x2391ce158` 比较序列化对象长度与剩余容量，超限直接拒绝。成功分支只发一次内联 `0x43`（`0x2391ce1d8`），没有大对象分段支路。DCP 将 `0x43` 分派到 `0x18daa0`，从该次消息取出一个键值，再交给[先前定位的字典设置方法](pza-provider-route.md)。`0x41` 也能设置属性，解析对象的方式另有分支。490 字节上限适用于这里查到的 BrightnessControl 方法。
- **IOMFB_FDR_Loader** 的 BCAL 回调使用 `IOMobileFramebufferSetBlock`（`0x10000855c`），块号 47。另查同一切片中四处 `IORegistryEntrySetCFProperty` 调用，传入的值均为布尔。三处设置 `NormalModeEnable`，余下一处是接受布尔入参的通用小函数。直接通用 IOConnect 方法所在路径的诊断为 EAN 读取。已跟到的传输路线以单块设置为主。此前已确认本次启动曾运行加载器，未看到 BCAL 特有的提交记录。[启动记录](../../m4-fdr-loader-observed.md)

作为旁证，扫描同版 arm64e dyld 缓存中完整的字符串。一个 `dcpexpert-service` 归于 BrightnessControl，一个独立的 `ADCL` 归于 CoreRepairCore。未在扫描范围内见到 `display-data-adcl`。完整名称缺失无法排除动态命名或上游字典透传，CoreRepairCore 的字面量也无法说明日常启动会调用维修流程。

## iBoot 直接送整包，不需要先设置 Expert 属性

iBoot 的命令 31 在 `0x100028 → 0x1013a8` 构造给 `disp0-service` 的请求。服务名从 `0x27d665` 开始。传入的 `x7 = x5 + 14` 是有界字符串视图的排他上界，恰好等于相邻 `dcpexpert-service` 的地址。前次“同时传两个服务名”的解释据此更正。真正的 Expert 路径在 `0x101648–0x101654` 构造另一份 18 字节视图，用于面板配置属性交换。 首份模板的属性子表只列 DPCl、GLCl、DBCl、BLCl、DUCl、DTCl、Vcom。它们经 `0x197b80 → 0x101254` 走 Expert 的 `0x41`，ADCL 另由模板 `+0x540` 决定是否按第 7 号资源发送。

第 7 号资源的地址和长度在 DCP 映射后直接从 `0x2ff98c` 交给整包解析器 `0x1c4484`。运行时重读则从 Expert 字典取缓冲后在 `0x2fcb4c` 调同一个解析器。因此即使某次启动完全没有 Expert 字典的 ADCL 属性，启动资源仍有代码可送入同一校准数据。没有本次启动的接收回执。

## 这条路能否只关 S3 至 S6

即使找到能传完整属性的正常发送方，DCP 仍解析整个 ADCL，再以第 47 号单块设置处理 BCAL。之前的接收实验已确认，在背光对象处于活动状态时，处理器先清有效标志，随后才返回拒绝（`0x2d7c68/0x2d7c6c`）。这使“唤醒后直接重发”既不能作为关表操作，也不能作为恢复办法。原始分区表、局部调光和 20646 的实机状态本轮未切换。

后续优先找能直接选择电流组输入或消费的独立开关。整包路线只有在找到正常发送方、确认可在合适的初始化阶段暂存，并且能保留[共用统计](pza-output-filter.md)时才值得继续。唤醒自动重新停用还需要确定重装由谁触发，以及原表能否通过同一正常路径重写。同型号和同构建应优先于跨代命名。

## 复现

在仓库根目录运行 [pza_host_publisher.py](../../../experiments/pza_host_publisher.py)。依赖本机 `dyld_info`、`otool` 及[之前实验所用的本地固件和 Python 依赖](../2026-12-20-bcal/pza-boot-resource.md)。程序仅读取并核对代码，报告不含原厂记录、设备标识或操作日志。[本轮输出](pza-host-publisher.json)

```sh
python3 -B experiments/pza_host_publisher.py
```
