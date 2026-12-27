"""Trace ordinary and mixed byte counts up to the offline parser boundary.

J604 26D5036l. Only arithmetic and register flow in local emulation. The
opaque input and its byte count are symbolic. No calibration data, record
allocation, command delivery, user client, storage service or system change.
"""
import json
import sys

from j604_calibrator_toolbox import B, BUF, CF, Fragment, Images, OB, SAVE, SP, TMP
from j604_ean_producer import application_images, producer
from j604_ucal_v5 import MIXED, SIZE

CA = 0x18E3B8000


def forward(v, n):
    m = Fragment(v, CA, B+0xB000, B+0xC000, B+0xD000, 0x1B6CD7000)
    # Treat the opaque data object and its byte count as two inputs. All
    # service calls stop at their call sites. No argument buffer is read.
    m.put(OB+0x64F8, OB)
    m.run(CA+0xCF4, CA+0xD04, x0=OB, x1=SAVE, x2=TMP, x3=0)
    m.run(CA+0xD14, CA+0xD24)
    assert m.x(0) == TMP
    m.run(CA+0xD28, CA+0xD30, x0=BUF)
    assert m.x(0) == TMP
    m.run(CA+0xD34, CA+0xD4C, x0=n)
    assert m.x(0) == SAVE and m.x(1) == SP+0x20
    m.run(B+0xCEE4, B+0xD050)
    assert m.x(0) == 0 and m.get(SP+0x20) == 0
    m.run(CA+0xD50, CA+0xE80)
    assert [m.x(i) for i in range(6)] == [OB, SAVE, BUF, n, 0, 0]
    m.run(B+0xBF24, B+0xBF38)
    assert m.x(24) == n and m.x(23) == BUF
    m.run(B+0xBFF0, B+0xC7CC)
    assert [m.x(i) for i in range(4)] == [OB, BUF, n, 1]
    # The independent parser tests cover actual contents. Only model its
    # ordinary success return here and observe the forwarded length.
    m.run(B+0xC7D0, B+0xC7DC, x0=0)
    assert m.x(0) == BUF and m.x(1) == n
    m.run(B+0xCD84, B+0xCD8C)
    # Stop before allocation. The intervening service is not present.
    m.run(B+0xCE08, B+0xCE10)
    assert m.x(20) == n and m.x(22) == (n+4095) & ~4095
    return m.x(22)


def audit():
    app = {arch: producer(arch, code, owners) for arch, code, owners in application_images()}
    assert len(app) == 2 and all(it['capacity'] == SIZE and it['version'] == 5 for it in app.values())
    v = Images()
    v.label(CF, v.stub(0x1900F0180), '_CFDataGetBytePtr')
    v.label(CF, v.stub(0x1900F01A0), '_CFDataGetLength')
    assert v.stub(0x190115BE0) == B+0xCEE0 and v.stub(0x190115C30) == B+0xBEE0
    v.check({CA+0xD24: 'bl #0x1900f0180', CA+0xD30: 'bl #0x1900f01a0',
             CA+0xD4C: 'bl #0x190115be0', CA+0xE80: 'bl #0x190115c30',
             B+0xC7CC: 'bl #0x1b6cccb9c', B+0xC7DC: 'bl #0x1b6cccd68'})
    observed = [forward(v, n) for n in (SIZE, MIXED)]
    assert observed == [114688, 139264]
    return dict(verified_app_slices=len(app), stock_buffer=SIZE, shortfall=MIXED-SIZE,
                parser_input_sizes=[SIZE, MIXED], simulated_if_parsed=observed,
                fits_stock_buffer=[True, False], live_command=False, storage_result=None)


if __name__ == '__main__':
    if not __debug__ or len(sys.argv) != 1:
        raise SystemExit('Run with assertions enabled and no arguments')
    print(json.dumps(audit(), indent=2))
