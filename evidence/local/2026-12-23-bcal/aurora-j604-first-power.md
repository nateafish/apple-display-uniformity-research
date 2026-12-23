# Aurora 的 J604 启动日志与首次供电

本轮检查 J604、DCP 固件 26.6.2 的第三方公开启动记录，沿 [接管流程](aurora-j604-handoff.md) 核对 BCAL 是否可能在 A401、打开显示会话或首次供电时重新选择。源码固定为 #1704 对应的内核提交 `673f61842546c232b904baca0782ace794ad0838`。其他内核版本的日志单独标注。

## 公开日志记录到哪一步

通过 GitHub 的 issue 和 comments 接口核对 #1704 正文及全部六条评论。对应 `673f618` 的 J604 评论给出接管失败时的 DART 提示及成功后的 3024×1964、120 Hz，未贴出接管前后的 DCP 状态日志。该讨论较早的背光提示来自 J713。 [J604 评论](https://github.com/aurora-silicon/linux/issues/1704#issuecomment-6861649040) · [J713 日志](https://github.com/aurora-silicon/linux/issues/1704#issuecomment-6853999878)

沿 #1704 链接的 ALARM #307 找到另一台 J604 的日志。内核 `2129f55102fa` 的报告给出了 DCP 保留启动画面的日志，并列出正常出图和 `apple-panel-bl` 背光接口。对照 `673f618`，保留启动画面的消息出现在会话启动和扫描缓冲准备之后，KMS 首次激活另有一条消息。后续 Linux #2189 在 `3f59f0e1cbd9` 上也报告同机型接管和出图，内核保留 DCP 的 SID23 映射。已读到的记录均未出现第 47 号块提交或读回、`13860`／`20646` 或独立的局部调光状态。 [ALARM #307](https://github.com/aurora-silicon/alarm-aurora/pull/307#issuecomment-6873836060) · [ALARM #310 日志](https://github.com/aurora-silicon/alarm-aurora/pull/310#issuecomment-6873795747) · [Linux #2189 复测](https://github.com/aurora-silicon/linux/pull/2189#issuecomment-7034890816) · [两个日志位置](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2832-L2890)

## 打开会话、请求电源和首帧的边界

| 阶段 | 主机实际发送和观察到的内容 |
| --- | --- |
| A401 → A457 | 两次调用的输入长度均为零。A401 的 32 位应答须为 `1`，A457 是 J604 的打开会话方法。随后驱动处理积压的回调，内屏再从属性读取首选时序。同一对调用也服务于外屏，外屏在内屏时序读取前结束该初始化。 [调用和分支](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2415-L2449) · [J604 方法编号](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/dcp-m4-profile.h#L88-L104) |
| 首次 KMS 激活 | 先提交空白，再请求并检查 PMP 的显示电源域，之后提交首个扫描画面。PMP 请求使用固定的显示电源字。空白和首帧调用均不置亮度变更标志，不写入 nits 字段。 [激活顺序](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2866-L2890) · [PMP 固定请求](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/soc/apple/pmp-display.c#L412-L438) · [初始画面](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L2502-L2517) · [亮度标志](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/dcp-m4-frame.h#L221-L233) |
| 显示已经熄灭后的换帧 | 普通 present 在 `display_off` 为真时调用 A473，输入是显示电源状态。此前的首次 KMS 激活使用 PMP 和初始换帧，没有在这条调用链上发送 A473。 [熄屏后的换帧](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L3338-L3356) · [A473 数据](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L3441-L3463) |

上述主机请求没有显式选择或提交 BCAL。固件可以在响应会话调用或处理电源、画面状态时自行使用缓存，公开代码无法判断发生在哪一步。主机的 DCP 事件日志打印名称、字节数和 CRC32，回调调试行记录协议标签及长度。两者都没有输出这些事件中的背光分支数据。 [事件日志](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L1199-L1205) · [回调日志](https://github.com/aurora-silicon/linux/blob/673f61842546c232b904baca0782ace794ad0838/drivers/gpu/drm/apple/iomfb_m4.c#L1840-L1904)

能改变判断的证据是同一启动中、会话打开后与 PMP 和首帧前后的 BCAL 配置写出时点，再配一条独立的局部调光状态。仅有 `apple-panel-bl` 或 DART 接管日志无法回答这两个状态。未得到可用于追查唤醒和原表恢复的切换入口。本轮只读源码与公开记录，未接触实机配置。
