# J604 校准研究的中断记录与后续结果

2026 年 12 月 29 日，核对 Linux 校准研究和 macOS 原厂退出校准两条对话。两条对话共有三轮因“可能涉及网络安全风险”的提示中断。下表按研究问题列出中断前的提交和恢复后补充的结果。相关文件都在公开仓库的 `main` 分支。三次提示均只标明对话轮次，无法据此定位到具体命令或代码行。

| 当时在查的问题 | 中断前已保存 | 恢复后的进展 |
| --- | --- | --- |
| Linux 收到开屏回执时，背光统计是否已经取样 | [9ae0a51](https://github.com/nateafish/apple-display-uniformity-research/commit/9ae0a51d73b906e519907a3c80f9ebc3bdfb1fd3) 核对两版程序分区打包、统计取样和重装的顺序 | [5373d30](https://github.com/nateafish/apple-display-uniformity-research/commit/5373d309de5f30d67f2e76e0aa645293e890107a) 已补。块 47 回执早于分区打包，正常开屏回执晚于统计取样。两次回执都错过了要区分两份输入的时刻 |
| macOS 通知主机重载后，预设切换会不会先让出显示锁 | [0014054](https://github.com/nateafish/apple-display-uniformity-research/commit/0014054c9c31bc9518bb397ea734272e530c78ad) 区分原线程回调和独立加载器请求 | [b362b90](https://github.com/nateafish/apple-display-uniformity-research/commit/b362b904fec89a9eb3fe02712e834202178438eb) 和 [7402298](https://github.com/nateafish/apple-display-uniformity-research/commit/7402298d97837e646866eefb45bb5b6e20fb405a) 已补。正常内部关屏清掉退出前的旧帧，办完的内部请求也不会留下未完成的电源序号。新帧或另一项未完成的请求会改变等待条件 |
| macOS 加载器的关屏请求和首个块 47 都已送到，哪一项先影响背光 | [3c6f96f](https://github.com/nateafish/apple-display-uniformity-research/commit/3c6f96f3b3e0b95be0b19af7b75b68b0cd94f34e) 核对同批接收时工作线程的就绪顺序 | [2821e47](https://github.com/nateafish/apple-display-uniformity-research/commit/2821e478492ea6bb3083181bc72e0fac3b0b61b5) 已补到接收器。关屏先持锁的六种安排中，给定放锁前背光已停，六次接收成功。保持相同顺序但跳过停机，六次均拒收并清除有效位 |

## 哪些结果可以复跑

三处中断之后都有了公开的离线对照。第三处的结论要以背光接收器检查时的状态为准。主机先把关屏工作排队、显示协处理器先选中某条线程，都无法单独确定这次接收结果。上述六种安排由测试指定，不能拿来估计实机成功率。

从提交 `b277226` 单独取出已提交的实验和辅助脚本，原有 12 个退出时序脚本和 9 个 macOS 读回、选帧及通道脚本均通过。再用 `2821e47` 复跑扩充后的 13 个退出时序脚本，含加载器到接收器的联动对照，全部通过。两次复跑使用匹配的系统文件、公开板级输入或合成对象，没有加载其他工作区的未提交改动。在 [12d5187](https://github.com/nateafish/apple-display-uniformity-research/commit/12d51875ef4da4a2f82d346bffe9d7ab87c46622) 的独立副本里，13 个退出时序脚本和 11 个读回、选帧、通道及统计脚本均通过。

## 实机已确认的结果与仍待核对的问题

[Linux 的独立块 47 回执](2026-12-29-j604-calibration-path.md)来自实机。表中三项时序判断来自离线回放。macOS 使用 J604 配套的 26D5036l 系统文件。[退出校准时的原厂流程](2026-12-29-j604-macos-exit-window.md)和[通知主机时的取锁结果](2026-12-29-j604-macos-swap-queue.md)分别给出了适用条件。

| 研究问题 | 已核实的范围 | 还有哪一步要用实机区分 |
| --- | --- | --- |
| Linux 交付前后，260 行 LUS 还在吗 | [独立块 47 成功](2026-12-28-j604-v5-early-receipt.md)与[两组行读全](2026-12-28-j604-lus-readback.md)发生在不同启动中 | [同一次启动的两遍读数](2026-12-29-j604-linux-lus-pair.md)各自与板级参照比，再互相比。只看 260 条报错有没有消失会漏掉行内容变化 |
| macOS 退出时，原厂表会覆盖旧表吗 | 普通记录的加载器在确实执行内屏重载时首项交原厂 47。接收取决于检查时背光是否已停 | 在同一次完整退出中，先确认是否发出、是否到达接收器，再分清停机与接收的顺序。不同轮次的关屏与加载记录无法给出这个先后 |
| 能否只凭统计判断 S3～S6 全部清零 | [逐列回放](2026-12-29-j604-macos-readback.md#35-项统计和-260-行都相同四列能差多少)中可相差 6,048 个偏移字段。[相邻分区贡献抵消](2026-12-29-j604-macos-readback.md#8064-个偏移全部非零统计也能和全清时相同吗)时，合成表 8,064 项全非零也可与四列全清得到相同的统计和 LUS | 要分别核对当轮采用的分区表、统计和动态局部调光。只读到软件副本时，保留这一层的结果 |

对话中断、系统接口拒绝访问、背光活动时拒收 47、260 行 LUS 写入失败各有不同来源。上述三次安全提示只记在对话研究进度中。
