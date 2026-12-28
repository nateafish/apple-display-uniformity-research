"""J604 26D5036l. Follow D000, D001 and D002 across the two local images.

The indexed, valid H16GSC service is an assumption. Virtual targets come
from the fixed image, not from live registry or process state. No IPC.
"""
import json

import bcal_hibernate_static as kc
from bcal_boot_order_static import DCP_PARTS, MAIN, calls, cfg, mandatory, reachable, slot, verify
from j604_bcal_gate import image
from j604_bcal_off_frame import check_paths


def dcp(d):
    check_paths(d)
    slot(d, MAIN, 0x300, 0x317398, 0x8048)
    slot(d, MAIN, 0x30, 0x332D4C, 0xC1AA)
    slot(d, MAIN, 0x40, 0x31E888, 0x3679)
    targets, tags = calls(d, DCP_PARTS, (0x317398, 0x31E888, 0x332D4C),
                          (0x8048, 0x3679, 0xC1AA))
    assert not any(targets.values())
    assert tags == {0x8048: [0x29A274], 0x3679: [0x290654, 0x295EF4],
                    0xC1AA: [0x28393C, 0x2902F0]}
    verify(d, {
        0x29A268: 'mov x17, #0x300', 0x29A278: 'blraa x8, x16',
        0x317F64: 'mov w0, #0x3030', 0x317F74: 'movk w0, #0x4430, lsl #16',
        0x317F7C: 'mov w19, #0x3030', 0x317F80: 'movk w19, #0x4430, lsl #16',
        0x317F84: 'bl #0x1a2724', 0x317F90: 'orr w0, w19, #1',
        0x317F9C: 'bl #0x1a2724', 0x317FA0: 'ldrb w0, [sp, #0x30]',
        0x31EA78: 'bl #0x30b714', 0x31EAF8: 'tbnz w0, #0, #0x31eb28',
        0x31EB00: 'ldrb w8, [x8, #0x384]', 0x31EB08: 'b.ne #0x31eb28',
        0x31EB0C: 'mov w0, #0x3032', 0x31EB10: 'mov x1, xzr', 0x31EB14: 'mov w2, wzr',
        0x31EB18: 'mov x3, xzr', 0x31EB1C: 'mov w4, wzr',
        0x31EB20: 'movk w0, #0x4430, lsl #16', 0x31EB24: 'bl #0x1a2724',
        0x275D20: 'bl #0x1a2724', 0x2762A4: 'bl #0x1a2724',
    })
    # The second selector is computed from the first, not a D001 literal.
    assert (0x44303030 | 1).to_bytes(4, 'big') == b'D001'
    boot = cfg(d, 0x317398, 0x318180)
    mandatory(boot, 0x317398, 0x317F9C, 0x317F84, 0x317F90)
    off = cfg(d, 0x31E888, 0x31ED78)
    mandatory(off, 0x31E888, 0x31EB24, 0x31EA78, 0x31EAF8, 0x31EB08)
    mandatory(off, 0x31EB24, 0x31ED5C, 0x31EBEC, 0x31EBF0)
    assert reachable(off, 0x31E888, 0x31ED5C, omit=0x31EB24)
    assert not reachable(off, 0x31EBEC, 0x31EB24)


def host(k):
    sym, _ = kc.inspect(k)
    assert sym[0x8279060] == '__ZTVN5IOMFB15UPPipeAP_H16GSCE'
    assert sym[0x827DDF0] == '__ZTVN5IOMFB8UPPipeAPE'
    assert sym[0x8279B70] == '__ZTVN5IOMFB7UPPipe2E'
    cases = (
        ('D000', 0x9AF5DE0, 0x9AF5E14, 0x9B157B0, 'did_boot', 0x38, 0x9B157E0, 0x7BB0),
        ('D001', 0x9AF5E34, 0x9AF5E68, 0x9B157FC, 'did_power_on', 0x30, 0x9B1582C, 0x598C),
        ('D002', 0x9AF5E88, 0x9AF5EA0, 0x9B15848, 'will_power_off', 0x40, 0x9B15878, 0x6DAF),
    )
    for key, entry, call, signal, name, offset, method, tag in cases:
        assert 'H16GSC_RemoteCalls15'+key+'_callback' in sym[entry]
        assert name+'_signal' in sym[signal] and name+'EP' in sym[method]
        kc.pointer(k, 0x8279070+offset, method, tag)
        kc.verify(k, {
            call-4: 'bl #0x9af63d0', call: f'bl #{signal:#x}',
            signal+0x14: f'ldr x8, [x16, #{offset:#x}]!',
            signal+0x20: 'mov x1, #0', signal+0x28: f'movk x17, #{tag:#x}, lsl #48',
            signal+0x2C: 'braa x16, x17',
        })
    kc.pointer(k, 0x827DE30, 0x9B23CDC, 0x598C)
    kc.pointer(k, 0x827DE38, 0x9B3E044, 0x7BB0)
    kc.pointer(k, 0x8279BB8, 0x9B23C1C, 0x7BB0)
    assert 'UPPipe212did_power_on' in sym[0x9B23CDC]
    assert 'UPPipe28did_boot' in sym[0x9B23C1C]
    kc.verify(k, {
        0x9B157E4: 'adrp x2, #0x827d000', 0x9B157E8: 'add x2, x2, #0xdf0',
        0x9B157EC: 'ldr x16, [x2, #0x48]!', 0x9B157F8: 'braa x16, x17',
        0x9B3E048: 'adrp x2, #0x8279000', 0x9B3E04C: 'add x2, x2, #0xb70',
        0x9B3E050: 'ldr x16, [x2, #0x48]!', 0x9B3E05C: 'braa x16, x17',
        0x9B1582C: 'bti c', 0x9B15830: 'adrp x2, #0x827d000',
        0x9B15834: 'add x2, x2, #0xdf0', 0x9B15838: 'ldr x16, [x2, #0x40]!',
        0x9B1583C: 'mov x17, x2', 0x9B15840: 'movk x17, #0x598c, lsl #48',
        0x9B15844: 'braa x16, x17', 0x9B23CDC: 'bti c', 0x9B23CE0: 'mov w0, #1',
        0x9B23CE4: 'ret', 0x9AF5E74: 'strb w8, [x19]',
        0x9B15878: 'bti c', 0x9B1587C: 'ret', 0x9AF5EA4: 'mov w0, #0',
        0x9B23C38: 'bl #0x9b23928', 0x9B23C40: 'bl #0x9b23b70',
        0x9B23C58: 'adrp x0, #0x76a2000', 0x9B23C5C: 'add x0, x0, #0x3b7',
        0x9B23C6C: 'bl #0x9b4026c', 0x9B23C74: 'str x0, [x19, #0x118]',
    })
    assert 'set_ffr_index' in sym[0x9B23928] and 'set_panel_id' in sym[0x9B23B70]
    kc.stub(k, 0x9B4026C, 0xAEA0724)
    assert 'upAsynchronousScheduler' in sym[0xAEA0724]
    assert k.startswith(b'iomfb_backlight\0', 0x76A23B7-kc.BASE)


def audit():
    dcp(image())
    host(kc.boot_image())
    return dict(D000='did_boot, constructs scheduler', D001='did_power_on, true',
                D002='will_power_off, void', observed_calls=None)


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    print(json.dumps(audit(), indent=2))
