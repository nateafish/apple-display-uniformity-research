# 23:30：校准可以保存在屏幕侧，但公开工具不接收二维图

- [Apple macOS 27 官方工作流程](https://support.apple.com/guide/mac-help/set-display-a-specific-workflow-mac-mhlp275mr4b19/mac#)称 Pro Display Calibrator 产生的校准数据保存在显示器，不随 Mac 走。同页对 Full Calibration 所列的是白点、RGB 原色、亮度和 gamma；Fine-Tune 是白点与亮度。别把“保存在显示器”写成“已定位 M4 TCON 某块 EEPROM”。
- [Apple 105101](https://support.apple.com/en-us/105101) 的验证流程明确在屏幕中心放测量仪。该验收不覆盖刘海附近的局部差异。没有证据显示 Pro Display Calibrator 接受多点坐标或用户二维增益图，不能用中心点数据验证这类矫正。
- [Apple 123128](https://support.apple.com/en-us/123128) 把维修后显示配置文件转移单独写在 PROLED XDR OLED 型号下；2024 M4 Mini-LED 虽支持显示模组维修校准，却未有相同转移说明。不能用新机型的 profile transfer 推断 M4 数据位置。
- 至少区分三类东西：可分享的参考模式预设、保存到显示器的色彩重校准、维修取回的逐件校准信息。三者尚没有证据共用同一容器；均不能证明存在自定义二维输入。
- 下一步：并行审查 Pro Display Calibrator 普通应用框架依赖（本机仅列文件/符号，不发起校准），以及直接查显示输出的合法公开实现，避免反复把维修页面当成数据格式证据。
