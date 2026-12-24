# 25G83 的 J604 与 J614 共用板级显示校准

此前已确认，J604 的公开 `dven` 包没有 BCAL。本轮核对它是否是该发布包中一份专为 J604 准备的替代校准，以及接近的板型是否另有样本结构可供对照。取数范围为 Apple 公开 UniversalMac 25G83 恢复包的 ZIP 目录、`BuildManifest.plist` 和指定成员。[Apple 发行包](https://updates.cdn-apple.com/2026SummerFCS/fullrestores/140-75212/A2A24B94-1FC1-45A3-93F7-C51B02AF1F4D/UniversalMac_26.6.2_25G83_Restore.ipsw) · [原有 J604 启动资源记录](local/2026-12-23-bcal/j604-25g83-boot-calibration.md)

| `DeviceClass` | `Ap,DisplayVendorCalibration` 指向的文件 | 比较结果 |
| --- | --- | --- |
| `j604ap`、`j614sap`、`j614cap` | `J604-dven.im4p`、`J614s-dven.im4p`、`J614c-dven.im4p` | 三份文件逐字节相同 |
| `j616sap`、`j616cap` | `J616s-dven.im4p`、`J616c-dven.im4p` | 两份文件逐字节相同，内容与 J604 组不同 |
| `j713ap`、`j715ap` | 清单中没有该组件键 | 仅记录此发布包的组件声明 |

清单中有 21 种 `DeviceClass` 声明该组件。上表五份 IM4P 均为 13,983 字节，各自的 SHA-384 与清单相符。内含 13,960 字节的平坦 ADCL，各有 1 个 BLAH、260 个 BLSP、1 个 BLTS，均无 BCAL、VEND、PSFA、PSFM。J604 组的 SHA-256 为 `93c2610c450c8c2aa5470d0af24f56c75e629c8ec37167442358587ceaae51e7`。J616 组为 `ccc4043a025728ed817328e765d45f6e343feb02079ebe49230c51222845f9a4`。在 `Firmware/displaycalibration/` 中，J604 只找到 `J604-dven.im4p` 这个成员。

有了跨板型的字节对照，可以把这份无 BCAL 的文件定位为 J604 和两个 J614 变体共享的板级输入。既有同版分析显示，iBoot 资源 7 使用面板标识选择整包 ADCL，`display-data-adcl` 的属性变化也能触发整包重读。若要把公开板级包作为原厂可选路径，仍需证实某个正常选项在保留逐屏其他数据的同时，能让这两路都避开 BCAL，或在汇合后为 BCAL 单独选择默认值。在实机上还需读回 `13860`、独立验证局部调光，并核对撤销后和唤醒后的表。板级包比较没有采集这些状态。[同版属性重读](local/2026-12-23-bcal/j604-25g83-adcl-notification.md) · [同版 BCAL 登记](local/2026-12-23-bcal/j604-25g83-bcal-registration.md)

## 复现

复用 `scripts/compare-public-j604-dven.py` 的 `PublicZip` 类。其构造参数是 Apple CDN 根目录下的相对路径及包大小，后者从 `Range: bytes=0-0` 返回的 `Content-Range` 取得。用 `zipfile.ZipFile` 打开，读取 `BuildManifest.plist` 并核对 `ProductBuildVersion == "25G83"`。对上表板型的每条 `BuildIdentities`，从 `Info.DeviceClass` 和 `Manifest["Ap,DisplayVendorCalibration"]` 取组件路径、读取对应成员并核对 `Digest`。对照原始成员的 `bytes` 和 SHA-256，再按脚本 `identify()` 中的 IM4P 长度与 ADCL 块计数方法比较内容。整个过程只按范围读取发行包，无需连接实机或保存原厂文件。
