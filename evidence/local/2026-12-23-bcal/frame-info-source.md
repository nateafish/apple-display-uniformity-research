# DCP 帧记录从哪些寄存器取数

Apple M4，Mac16,1／J604，macOS 27.4（26D5036g）。此前只跟到了 `frameInfoTraceEnable` 的缓冲管理回调。本轮只读匹配的本机 DCP，继续追每帧的写入端，核对正常帧记录是否直接读取 BCAL 控制字或背光参数。[原有属性追踪](../2026-12-21-bcal/pza-trace-registration.md)

上游在 `0x2aa994` 处理索引小于 32 的显示邮箱记录。它从配置流读取几组寄存器，并把值或转换后的字段写进帧记录。按读地址的立即数、索引和分支构造求界，识别到 `0x81494–0x81d90`、`0x82f90–0x8300c` 和 `0x84434–0x849b0` 三段相对偏移。范围包含未实际读取的间隔。已核对的读址不包含 `0x6b4010`、`0x6b42c4` 或 `0x6b8800`。这些字段上游可能还有其他硬件计算，本轮没有逐项给它们定性。

`0x2aafe0` 把记录作为类型 3 传给 `0x30db90`。接收器在 `0x30dcd0–0x30dd08` 对已有帧缓冲逐条复制 160 字节，没有读取其他寄存器来补充记录。上传端在 `0x1dd120–0x1dd174` 也按 160 字节取数，每批最多 25 条，再经 `0x29ed24` 上报。启用帧记录可以得到上述采集字段，尚无直接读回 BCAL 有效位、13860／20646 或 LEC 选表的依据。

与之相对，背光控制字确实在 LAC 配置更新时从映射流读出。该方法在 `0x2c6f9c` 读取 `0x6b4010`，在 `0x2c6fb4` 只更新第 6 位，并在 `0x2c6fc8` 写回完整控制字。条件成立时，可选的流回调会得到完整保留了第 2 至 5 位的字。已知主显示流创建时回调为空，尚未找到原厂正常流程安装并导出这条记录的证据。继续找实机读回时应核对这个回调的安装者和输出，或寻找真正采集同一地址的诊断。仅扩大帧日志的采样量不会增加该寄存器字段。[配置流与可选回调](../2026-12-21-bcal/pza-register-stream-mode.md)

本轮未启用跟踪、重跑模拟或写入设备。帧记录也未用于推定本机已经处于某个背光配置。

## 复查

在本机构建下运行。匹配至少一份解压后的暂存 DCP 既有摘要，允许暂存目录保有同内容副本。只打印固定位置的反汇编，输出不含设备标识、日志或校准数据。

```sh
PYTHONPATH=experiments .venv/bin/python -B - <<'PY'
import hashlib
from pathlib import Path

from bcal_direction import dcp_file
from pza_switch_paths import op

root = Path("/System/Volumes/Preboot")
for path in root.glob("*/boot/*/usr/standalone/firmware/FUD/DCP.img4"):
    image = dcp_file(str(path.relative_to(root)))
    if hashlib.sha256(image).hexdigest() == "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8":
        break
else:
    raise SystemExit("matching DCP image unavailable")

dcp = image[4096:]
for pc in (
    0x2AA9C4, 0x2AA9D0, 0x2AA9D4, 0x2AAA60, 0x2AAA70,
    0x2AABD0, 0x2AABD8, 0x2AAE08, 0x2AAE78, 0x2AAE7C, 0x2AAF04,
    0x2AAFE0, 0x30DCD0, 0x30DCDC, 0x30DD04, 0x1DD104, 0x1DD120, 0x1DD190,
    0x2C6F9C, 0x2C6FB4, 0x2C6FC8, 0x2C6FCC, 0x2C6FD8,
):
    print(hex(pc), op(dcp, pc))
PY
```
