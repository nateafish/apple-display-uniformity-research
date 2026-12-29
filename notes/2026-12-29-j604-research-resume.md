# J604 校准研究的中断记录与后续结果

2026 年 12 月 29 日，核对 Linux 校准研究和 macOS 原厂退出校准两条对话。两条对话共有三轮因“可能涉及网络安全风险”的提示中断。下表按研究问题列出当时的进度，链接指向公开仓库中断前已经保存的提交。三次提示均只标明对话轮次，无法据此定位到具体命令或代码行。

| 当时在查的问题 | 中断前已保存 | 恢复后的进展 |
| --- | --- | --- |
| Linux 收到开屏回执时，背光统计是否已经取样 | [9ae0a51](https://github.com/nateafish/apple-display-uniformity-research/commit/9ae0a51d73b906e519907a3c80f9ebc3bdfb1fd3) 核对两版程序分区打包、统计取样和重装的顺序 | [5373d30](https://github.com/nateafish/apple-display-uniformity-research/commit/5373d309de5f30d67f2e76e0aa645293e890107a) 已补。块 47 回执早于分区打包，正常开屏回执晚于统计取样。两次回执都错过了要区分两份输入的时刻 |
| macOS 通知主机重载后，预设切换会不会先让出显示锁 | [0014054](https://github.com/nateafish/apple-display-uniformity-research/commit/0014054c9c31bc9518bb397ea734272e530c78ad) 区分原线程回调和独立加载器请求 | [b362b90](https://github.com/nateafish/apple-display-uniformity-research/commit/b362b904fec89a9eb3fe02712e834202178438eb) 和 [7402298](https://github.com/nateafish/apple-display-uniformity-research/commit/7402298d97837e646866eefb45bb5b6e20fb405a) 已补。正常内部关屏清掉退出前的旧帧，办完的内部请求也不会留下未完成的电源序号。新帧或另一项未完成的请求会改变等待条件 |
| macOS 加载器的关屏请求和首个块 47 都已送到，哪一项先影响背光 | [3c6f96f](https://github.com/nateafish/apple-display-uniformity-research/commit/3c6f96f3b3e0b95be0b19af7b75b68b0cd94f34e) 核对同批接收时工作线程的就绪顺序 | 该提交验证到接收入口。在同优先级、就绪队列原为空且中途不切换的条件下，先到的消息对应的线程先被选中。此处还要区分选中线程、取得显示锁、背光停机和 47 实际返回 |

## 这些记录能回答什么

[Linux 的独立块 47 回执](2026-12-29-j604-calibration-path.md)来自实机。表中三项时序判断来自离线回放。macOS 使用 J604 配套的 26D5036l 系统文件。[退出校准时的原厂流程](2026-12-29-j604-macos-exit-window.md)和[通知主机时的取锁结果](2026-12-29-j604-macos-swap-queue.md)分别给出了适用条件。

对话中断、系统接口拒绝访问、背光活动时拒收 47、260 行 LUS 写入失败各有不同来源。核对 [LUS 读回](2026-12-29-j604-macos-readback.md)时，仍要看同一次启动中两个时点的行内容。不能把研究中断记成一次设备失败。
