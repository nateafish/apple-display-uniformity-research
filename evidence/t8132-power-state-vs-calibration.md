# T8132 正常电源状态与 BCAL 重载不是一回事

2026-12-19。范围：Aurora Linux 当前 main 源码，未运行 Linux 或改变目标 Mac 状态。

- [dcp.c，T8132 内屏 27.2 定义](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp.c#L11125-L11148)（blob `7b5d7979ec6df19697b2adf0c339a7632d144621`）区分于早先保留 26.6.2 会话的 M4 后端。27.2 分支仍沿用 iBoot 启动的内屏，但可依据对应电源描述对 DPMS 关屏、深睡执行显示固件停止；分支要求有 `apple,display-power`（同文件 L11471–11477）。注释把静态帧缓存的实测机型指向 J713（M4 Air），不能算 J604（搭载基础款 M4 的 14 英寸 MacBook Pro）已实测。
- [J604 板级描述](https://github.com/aurora-silicon/linux/blob/main/arch/arm64/boot/dts/apple/t8132-j604.dts#L82-L118) 将内屏标为 Mini-LED，并描述 blank 时可按电源域关断；[T8132 共享描述](https://github.com/aurora-silicon/linux/blob/main/arch/arm64/boot/dts/apple/t8132-dcp.dtsi#L84-L105) 联到显示电源。它们证明代码有能力描述不止“把亮度调为 0”的状态，不证明 Nathan 的 macOS 27.3 在某次普通睡眠发生了同样的关断，更不描述此时区表重载。
- 已知 BCAL 接受阶段受背光控制器状态限制。DCP 域关闭、背光关闭、普通显示熄屏、FDR 服务运行是四种观察，不能互相代替。实际若观察到一次自然唤醒后的新运行记录，可用同一只读窄筛选找是否有明确 BCAL 提交；没变化不证实原厂表未加载。无需主动触发睡眠，不对电源状态、校准数据或授权做修改。

结论：Aurora 提供了另一条可观察的正常状态转换对照，但不是自定义 BCAL 写入口。冷启动仍是最清楚的核验窗口。

补查 Linux 两条唤醒函数：[dcp_s2r_display_on](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp.c#L14966-L14987) 和 [dcp_s2r_light_running](https://github.com/aurora-silicon/linux/blob/main/drivers/gpu/drm/apple/dcp.c#L16035-L16049) 都在打开显示前对已缓存而未上载的 **PRC** 调用上传函数。并不是每次恢复都会上传。在已核对的 iomfb_v27.c、dcp.c、iomfb_m4.c 没定位到同样的 BCAL 调用。PRC 的温度、亮度、时序等输入仍不是二维分区；因此“睡眠唤醒有某种校准上传”不能当成 BCAL 阳性。