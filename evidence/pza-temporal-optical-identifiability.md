# PZA 与屏幕不均：非接触光学时域测量能否区分成因

2026-12-25，北京时间。Dot 独立研究；不是 J604 实机结果，不使用历史照片拟合、不读取或修改硬件。

## 原始文献

- [Temporal Metrology Challenges in Next-Generation Displays, Information Display (2026), DOI:10.1002/msid.70042](https://sid.onlinelibrary.wiley.com/doi/full/10.1002/msid.70042)，图 4 的 AOC Q27G40XMN 实测指出，分次光电测量会因局部调光行为变化得到不同亮度波形，推荐同步光学采样。该论文显示 PWM、亮度阶梯、荧光粉响应和液晶响应可能同时出现。
- [Notebookcheck 14 英寸 M4 Pro 2024 实测](https://www.notebookcheck.net/Apple-MacBook-Pro-14-2024-review-The-M4-Pro-and-matte-display-are-massive-upgrades.914597.0.html)，报告 14.88 kHz 光输出调制；[基础 M4 评测](https://www.notebookcheck.net/Apple-MacBook-Pro-14-M4-review-The-M4-base-model-with-important-improvements.923443.0.html) 将屏幕详测引用到 Pro 评测，不能据此确认 Nathan 的 J604 频率。
- [ADI mini-LED 驱动原理解说](https://www.analog.com/en/resources/technical-articles/automotive-displays-part-2.html) 区分逐区峰值电流校正与 PWM 亮度控制；这是其他器件的已确认能力，并非 M4 配置接口。

## 独立离线检查

问题：不读 LED 实际电流，改用左右光输出的时间波形，是否能从 9% 平均差中识别电流补偿？9% 只作假定示例，非重算历史照片。

理想单区、矩形发光脉冲、液晶透射恒定。以右侧峰值 1、占空比 0.50 为基线，构造 3 种同为平均亮度 +9% 的左侧：LCD 透射率乘以 1.09、背光发光幅度乘以 1.09、占空比增至 0.545。计算去均值尺度后（波形除自身均值）的相对形状 RMS 差。

| 假设 | 左/右平均亮度 | 占空比 | 归一化波形 RMS 差 |
|---|---:|---:|---:|
| LCD 透射率比例偏差 | 1.09 | 0.50 | < 2e-12 |
| LED 发光幅度比例偏差 | 1.09 | 0.50 | < 2e-12 |
| PWM 占空比偏差 | 1.09 | 0.545 | 0.40637 |

复算公式（相位均匀取 100000 点）：
```js
const N=100000;
const trace=(d,a,t)=>Array.from({length:N},(_,i)=>(i+.5)/N<d?a*t:0);
const mean=x=>x.reduce((s,v)=>s+v,0)/N;
const right=trace(.5,1,1);
for(const [d,a,t] of [[.5,1,1.09],[.5,1.09,1],[.545,1,1]]){
  const left=trace(d,a,t), m=mean(left), b=mean(right);
  console.log(m/b, Math.sqrt(left.reduce((s,v,i)=>s+(v/m-right[i]/b)**2,0)/N));
}
```

14.88 kHz 对应约 67.2 微秒/周期；即便使用 1/8000 秒曝光，仍跨约 1.86 个周期。240 fps 视频的帧间隔跨 62 个周期，不能将帧率本身等同于 PWM 时域分辨率；滚动快门条纹另有采样问题。

## 判断

- 同步左右光电波形可作为区分时序差异与纯比例差异的非接触测量候选；若其波形形状有稳定差异，可排除最简单的静态比例模型，但仍可能来自背光控制、LCD 动态响应、区间光扩散或采样等因素。
- **对 PZA 峰值电流校准与液晶透过率的归因，单靠前表面光波形即便完全测准，也可能严格不可辨识**。峰值光幅度同样受 LED 发光效率影响；该试验不能证明或排除 S3–S6 采用，更不能推出自定义控制能力。
- 不建议为了这个不足以唯一归因的测量购买仪器，也不追加拍摄任务；仅在已有同步光电数据可复用时考虑。优先寻找能独立表征背光或液晶的合法公开测量条件及已有证据。
