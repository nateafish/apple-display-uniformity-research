"""On 26D5036l, what does the ID comparison before preset update decide?

The receiver here is a synthetic display. Store calls, referenced methods and
callbacks are never invoked. No state from WindowServer memory is accessed.
"""
from itertools import product
import json

from j604_calibrator_toolbox import BUF, OB, TMP, Fragment
from j604_preset_restore import Images, PD, SKY


def check(v):
    foundation = '/System/Library/Frameworks/Foundation.framework/Versions/C/Foundation'
    swift = '/usr/lib/swift/libswiftCore.dylib'
    v.label(SKY, 0x182908578, 'set_active_preset')
    for stub, name in [(0x188078C10, 'PresetV4info'), (0x188078BB0, 'PresetV4InfoV2id'),
                       (0x188078300, '18updateActivePreset')]:
        v.label(PD, v.stub(stub), name)
    assert v.stub(0x188078300) == 0x1DE52C568
    v.label(PD, 0x1DE52B608, '14activePresetID')
    v.label(PD, 0x1DE5BBA78, 'DataVMa')
    v.label(swift, v.stub(0x1E0186F00), '_swift_willThrow')
    v.label(foundation, v.stub(0x1E0188290), 'UUIDV2ee')
    v.check({
        # Select by index and pass the preset ID to the Swift update.
        0x182BD4A9C: 'mov x22, x0', 0x182BD4B3C: 'cmp x22, x25',
        0x182BD4B40: 'b.ge #0x182bd4c80', 0x182BD4C28: 'mov x0, x22',
        0x182BD4C2C: 'bl #0x182bd3850', 0x182BD39AC: 'cmp x25, x9',
        0x182BD3B7C: 'bl #0x188078c10', 0x182BD3BA8: 'bl #0x188078bb0',
        0x182BD4C50: 'cmp w0, #1', 0x182BD4C54: 'b.ne #0x182bd4ca4',
        0x182BD4CE0: 'cbz w0, #0x182bd4d1c', 0x182BD4D20: 'mov x21, #0',
        0x182BD4D24: 'bl #0x188078300', 0x182BD4D28: 'cbz x21, #0x182bd4ce4',
        0x182BD4E50: 'b #0x182bd4c80', 0x182BD4C80: 'mov w0, #0',
        # Getter: first field of ProDisplay, then first field of ProData.
        0x1DE52B620: 'bl #0x1de535614', 0x1DE52B624: 'ldrsw x8, [x0, #0x14]',
        0x1DE52B628: 'add x20, x20, x8', 0x1DE52B630: 'bl #0x1de5bba78',
        0x1DE52B634: 'ldrsw x8, [x0, #0x14]', 0x1DE52B648: 'add x0, x20, x8',
        0x1DE52B650: 'bl #0x1de53f268',
        # Update reads a separate collection (field offset from +0x1c),
        # tests its count and passes the requested ID to a dictionary lookup.
        0x1DE52C594: 'mov x19, x0', 0x1DE52C59C: 'bl #0x1de535614',
        0x1DE52C5A4: 'ldrsw x8, [x0, #0x14]', 0x1DE52C5A8: 'add x27, x20, x8',
        0x1DE52C5B0: 'bl #0x1de5bba78', 0x1DE52C5B4: 'mov x23, x0',
        0x1DE52C5B8: 'ldrsw x8, [x0, #0x1c]', 0x1DE52C5BC: 'add x8, x27, x8',
        0x1DE52C5C0: 'ldr x26, [x8]', 0x1DE52C5C4: 'cbz x26, #0x1de52c5d0',
        0x1DE52C5C8: 'mov x20, x26', 0x1DE52C5E8: 'ldr x21, [x20, #0x10]',
        0x1DE52C5F4: 'cbz x21, #0x1de52c778', 0x1DE52C608: 'mov x0, x19',
        0x1DE52C60C: 'bl #0x1de5357f4', 0x1DE53581C: 'mov x23, x0',
        0x1DE53586C: 'mov x0, x23', 0x1DE53587C: 'bl #0x1de535ae8',
        0x1DE535BAC: 'tbz w10, #0, #0x1de535c18', 0x1DE535BB8: 'ldr x8, [x20, #0x30]',
        0x1DE535BBC: 'mul x9, x28, x23', 0x1DE535BC0: 'add x0, x8, x9',
        0x1DE535BD0: 'bl #0x1de53f268', 0x1DE535BDC: 'bl #0x1e0188290',
        0x1DE535BE0: 'mov x25, x0', 0x1DE535BF4: 'tbnz w25, #0, #0x1de535c1c',
        0x1DE535C10: 'tbnz w8, #0, #0x1de535bb8', 0x1DE535C18: 'mov w25, #0',
        0x1DE535C1C: 'and w1, w25, #1', 0x1DE535880: 'and w1, w1, #1',
        0x1DE52C610: 'mov x26, x1', 0x1DE52C61C: 'tbz w26, #0, #0x1de52c780',
        0x1DE52C690: 'blraa x9, x17', 0x1DE52C694: 'mov x22, x21',
        0x1DE52C698: 'cbnz x21, #0x1de52c7dc', 0x1DE52C69C: 'ldrsw x8, [x23, #0x14]',
        0x1DE52C6A0: 'add x1, x27, x8', 0x1DE52C6A4: 'mov x0, x19',
        0x1DE52C6A8: 'bl #0x1de53e5e8', 0x1DE52C6C8: 'adrp x8, #0x1de664000',
        0x1DE52C6CC: 'add x8, x8, #0x300', 0x1DE52C7D8: 'bl #0x1e0186f00',
        0x1DE52C7DC: 'mov x21, x22', 0x1829085DC: 'blraa x8, x16',
    })
    assert v.read(0x1DE664300, 26) == b'active preset updated to \0'
    # All normal successes reach the data-store call, active ID assignment
    # and log helper. Exclude lookup failure and propagated Swift error.
    def successes(avoid=()):
        return v.returns(0x1DE52C568, 0x1DE52C800, avoid=(*avoid, 0x1DE52C780),
                         fallthrough=(0x1DE52C698,))
    assert successes() == {0x1DE52C7FC}
    for site in (0x1DE52C60C, 0x1DE52C690, 0x1DE52C6A8, 0x1DE52C768):
        assert not successes((site,))
    assert v.returns(0x1DE52C568, 0x1DE52C800, avoid=(0x1DE52C690,)) == {0x1DE52C7FC}


def simulate(v, old, requested, found, backend_ok):
    """Real comparisons surrounding a model lookup and a returning store."""
    m = Fragment(v, 0x182908000, 0x182BD4000, 0x1DE52C000, 0x1DE535000)
    m.put(OB+0xC0, BUF)
    m.put(OB+0x98, TMP)
    m.put(BUF, BUF+0x100)
    m.put(BUF+0x118, 0x80, 'I')
    m.put(BUF+0x80, old)
    m.put(BUF+0x88, 0, 'B')
    m.run(0x1829085A0, 0x1829085B4, x0=4, x19=OB, x21=requested)
    assert m.x(0) == requested
    m.run(0x182BD4B3C, 0x182BD4B44, x22=requested, x25=4)
    # Assume a valid optional and a successful conversion to an identifier.
    m.run(0x182BD4CE0, 0x182BD4D1C, x0=0)
    # Input to the lookup is a match or an unoccupied dictionary bucket.
    m.run(0x1DE535BF4 if found else 0x1DE535C18, 0x1DE535C20, x25=1)
    m.run(0x1DE52C610, 0x1DE52C614)
    m.run(0x1DE52C61C, 0x1DE52C620 if found else 0x1DE52C780)
    if found:
        m.run(0x1DE52C694, 0x1DE52C69C if backend_ok else 0x1DE52C7DC,
              x21=0 if backend_ok else 1)
    ok = found and backend_ok
    m.run(0x182BD4D28, 0x182BD4CE4 if ok else 0x182BD4D2C, x21=0 if ok else 1)
    if ok:
        m.run(0x182BD4CFC, 0x182BD4D10, x20=BUF, x23=BUF+0x100, x22=requested)
        assert m.get(BUF+0x80) == requested
    else:
        m.run(0x182BD4C80, 0x182BD4C84)
        assert m.get(BUF+0x80) == old
    m.run(0x1829085B8, 0x1829085C4 if ok else 0x1829085E8, x19=OB)
    if ok:
        assert m.x(0) == TMP
    return ok


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('Assertions required')
    v = Images()
    check(v)
    rows = [(a == b, simulate(v, a, b, hit, success))
            for a, b in product((0, 3), repeat=2)
            for hit, success in [(True, True), (False, False), (True, False)]]
    assert rows.count((True, True)) == rows.count((False, True)) == 2
    print(json.dumps(dict(combinations=len(rows), same_index_callback_branch=2,
                          different_index_callback_branch=2, rejected_controls=8,
                          store_and_lookup_results='modeled', real_preset_changes=0)))
