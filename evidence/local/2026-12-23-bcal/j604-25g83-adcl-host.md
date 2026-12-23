# 25G83 主机端的 Expert 绑定和 FDR 通知

目标是确认谁从 AP 发布 `display-data-adcl`，以及首次供数和唤醒重发是否使用同一选项。按范围读取 [Apple 25G83 发布包](https://updates.cdn-apple.com/2026SummerFCS/fullrestores/140-75212/A2A24B94-1FC1-45A3-93F7-C51B02AF1F4D/UniversalMac_26.6.2_25G83_Restore.ipsw) 的 `kernelcache.release.mac16g`。J604 的三种身份均把 `KernelCache` 指向该文件。成员 SHA-256 为 `d3539ca9402caad227bb1624b6f531c1db1baf8c590099c8768dd61e0928de39`，LZFSE 解包后 SHA-256 为 `f42ad6f51d130141095a94b4749d128d648f2be2ac0c291bf492ac1c64e5875d`。下文主机地址是该文件内的无滑动虚拟地址。

## AppleDCP 的 Expert 绑定与显示驱动的 FDR 标志

主机 `AppleDCP` 在 `0xfffffe00090ad3f8–0xfffffe00090ad41c` 查找并绑定 `dcpexpert-service`，前段处理的是 `dcp-remote-power-state`。在 `0xfffffe00090b048c–0xfffffe00090b04a0` 发编号 `0xc1` 的 8 字节请求，载荷为两个状态字。在 `0xfffffe00090b1f80` 发 `0xc2` 请求，回复处理在 `0xfffffe00090b0954` 核对相同编号。这些调用确认同版的普通 AP 连接，所检查的消息未携带逐屏 ADCL 的属性键和值。

`AppleMobileDispH16G-DCP` 在 `0xfffffe0009772ba4–0xfffffe0009772bd0` 把键 `IOMFBLaunchFDR` 与布尔值 1 交给属性方法。邻近的用户校准分支另写 `IOMFBLaunchFDRUserCal`。`IOMobileGraphicsFamily-DCP` 在 `0xfffffe000a95c63c–0xfffffe000a95c64c` 也使用 `IOMFBLaunchFDR`。这是主机侧启动加载器的状态线索，未看到整包属性由这几处交付。对完整解包 kernelcache 搜索 `display-data-adcl` 无命中，作为正对照找到了 `dcpexpert-service`、`IOMFBLaunchFDR` 和 `ADCLLoadAll`。字面搜索无法排除动态键、外部对象透传或用户态发布。同版 `IOMFB_FDR_Loader` 可执行文件不在此次内核缓存内。

Luna 对 Aurora 固定提交的 `drivers/gpu/drm/apple` C/H 文件核对了同一键，未发现字面引用；`dcpexpert` 的字面命中是 trace 的端点名。此结果无法判定 Linux 是否经过更上层的通用输入路径，也无法为 macOS 的开机或唤醒行为提供证据。 [Aurora 代码目录](https://github.com/aurora-silicon/linux/tree/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple) · [端点定义](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/trace.h#L22)

## 仅针对属性发布者的选择覆盖不了资源 7

同版 iBoot 直接把资源 7 交给 `disp0-service`，DCP 将整个 ADCL 交给共用解析器。Expert 属性在通知触发时重新读当前属性，再把整包交给同一解析器。仅在主机属性发布前筛选不会改变 iBoot 已送入的块 46，已有有效表也可能在上电时从缓存重装。25G83 尚无实际发布该键的进程及对应日志，不能确定它在开机、唤醒或两者都会发布。已核对的原厂入口没有提供仅跳过块 46 的选择。 [同版资源 7](j604-25g83-boot-calibration.md) · [重读时机](j604-25g83-adcl-notification.md) · [缓存重装](j604-25g83-bcal.md)

本轮仅检查公开发布包解出的主机静态代码、固定提交源码及现有记录。未保留或上传任何运行中的设备数据，未运行模拟或修改校准。
