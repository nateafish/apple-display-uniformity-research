"""Offline J604 26D5036l ordinary reader. Never call a live display service.

Connect original framework, kernel and DCP fragments via simulated local
objects. Only two registered LUS read formats. No driver, files containing panel
data, external methods, actual power transitions, device IPC or calibration.
"""
import argparse
from hashlib import sha256, sha384
from pathlib import Path
import struct

import unicorn as uc
import unicorn.arm64_const as arm

from bcal_isolation import X, get, put, run
from j604_calibrator_toolbox import B, BUF, OB, SP, TMP, Fragment
import j604_dual_reload as dual
import j604_lus_compare_check as capture
import j604_lus_reference as reference
import j604_macos_lus_route as route
from j604_lus_isolation import receiver_state

REQ = struct.Struct("<QII8QIQ")
LIMIT = {54: (4, 68), 55: (1, 76)}
USER_END = B+0x9ff0
CLIENT, DISPLAY, CALL, OUTPUT, KSTACK = 0x110000, 0x111000, 0x11a000, 0x11d000, 0x138000
KREPLY, KEND = 0x120000, 0x134000
TASK = 0x11223300  # synthetic opaque value, never dereferenced
A492 = int.from_bytes(b"A492", "big")


class Host(Fragment):
    """Host stages. Only guest memory is copied at the modelled IOKit boundary."""

    def __init__(self, v, k):
        super().__init__(v, B+0x3000, B+0x9000)
        for page in (0x1e023d000, 0x1e2161000):
            self.u.mem_map(page, 4096, uc.UC_PROT_READ)
        self.put(0x1e023dca8, TMP)
        self.put(TMP, 73)
        self.put(OB+0x14, 0, "I")
        self.put(OB+0xf60, 1)
        for page in (0xae98000, 0xae66000, 0xae7c000, 0xaea0000, 0x7b1b000):
            self.u.mem_map(page, 4096, uc.UC_PROT_READ | uc.UC_PROT_EXEC)
            off = page-route.host.BASE
            self.u.mem_write(page, k[off:off+4096])
        self.put(CLIENT+0xd8, DISPLAY)
        self.put(CLIENT+0xe8, TASK)
        self.put(CALL+0x58, OUTPUT)
        self.suspended = None

    def begin(self, block, key, fill):
        n, width = LIMIT[block]
        assert len(key) == n and self.suspended is None
        u = self.u
        u.mem_write(BUF, bytes([fill])*width)
        u.mem_write(TMP+0x100, struct.pack(f"<{n}I", *key))
        # Verify the installed destination statically. Execute only the
        # argument marshalling on the synthetic object, not an indirect call.
        self.run(B+0x3070, B+0x307c, x0=OB, x1=block, x2=BUF, x3=width,
                 x4=TMP+0x100, x5=n, lr=USER_END, sp=SP)
        assert self.x(6) == 1
        self.run(B+0x9648, B+0x96ac)
        self.run(B+0x96b0, B+0x96cc)  # guest stack is already mapped
        assert self.x(1) == 0xaa and self.x(2) == (n+2)*8
        u.mem_write(self.x(0), bytes([0xaa])*self.x(2))
        self.run(B+0x96d0, B+0x9778)
        assert self.x(0) == 0 and self.x(1) == 79 and self.x(3) == n+2
        assert not any(self.x(i) for i in range(4, 8))
        ptr = self.x(2)
        assert get(u, ptr, f"{n+2}Q") == (block, 0, *key)
        dest, available = get(u, u.reg_read(arm.UC_ARM64_REG_SP), "QQ")
        assert dest == BUF and self.get(available) == width
        self.suspended = u.context_save()
        # Model the external argument structure. Dispatch table and start
        # checks are inspected in route.check(), not run against a service.
        self.put(CALL+0x20, ptr)
        self.put(CALL+0x28, n+2, "I")
        self.put(CALL+0x60, width, "I")
        self.run(0xae98af0, 0xae98b38, x0=CLIENT, x2=CALL, sp=KSTACK)
        assert (self.x(9), self.x(1), self.x(8)) == (DISPLAY, TASK, block)
        assert tuple(self.x(i) for i in range(3, 8)) == (0, ptr+16, n, OUTPUT, width)
        self.run(0xae66640, 0xae667cc, x0=DISPLAY, x2=block)
        self.run(0xae667fc, 0xae6681c)
        assert tuple(self.x(i) for i in range(8)) == (
            DISPLAY, TASK, block, 0, ptr+16, n, OUTPUT, width)
        self.run(0xae7c1dc, 0xae7c22c)
        self.run(0xae7c230, 0xae7c314, x0=KREPLY)  # allocation succeeds
        self.run(0xae7c330, 0xae7c34c)
        assert (self.x(1), self.x(3), self.x(4), self.x(5)) == (A492, 92, KREPLY, 4100)
        raw = bytes(u.mem_read(self.x(2), REQ.size))
        fields = REQ.unpack(raw)
        assert fields[:3+n] == (TASK, block, 0, *key)
        assert fields[3+n:-2] == (0xaaaaaaaaaaaaaaaa,)*(8-n)
        assert fields[-2:] == (n, width)
        return raw

    def finish(self, reply):
        assert len(reply) == 4100 and self.suspended is not None
        u = self.u
        width = self.x(20)
        assert width in (68, 76) and self.x(19) == KREPLY and self.x(21) == OUTPUT
        u.mem_write(KREPLY, reply)
        run(u, 0xae7c354, 0xae7c374)
        assert self.x(0) == int.from_bytes(reply[4096:], "little")
        run(u, 0xaea0244, KEND, lr=KEND)
        status = self.x(0)
        result = bytes(u.mem_read(OUTPUT, width))
        assert result == reply[:width]
        u.context_restore(self.suspended)
        self.suspended = None
        if not status:
            u.mem_write(BUF, result)
        self.run(B+0x977c, USER_END, x0=status)
        assert self.x(0) == status and u.reg_read(arm.UC_ARM64_REG_SP) == SP
        return status, bytes(u.mem_read(BUF, width)) if not status else None


# Addresses below are synthetic and only exist inside the separate DCP guest.
REQ_GUEST, RESP, TRANSPORT, SCRATCH, PIPE, MANAGER, HANDLER, GATE, LOOP, LOCK = (
    dual.OBJ+0x80000+i*0x2000 for i in range(10))
PORT = dual.OBJ+0xb0000  # large display object kept separate
STK = dual.STACK+0x4000
METHODS = {54: (0x2cfb58, 0x2d6b98, 0x2d6ef4), 55: (0x2cfc20, 0x2d622c, 0x2d6588)}


def respond(t, raw, buffered):
    """Simulated successful transport, available manager and uncontended gate.

    Run size/count checks, original dispatch argument copies, original getter
    and status conversion. The transport, service lookup, scheduler and locks
    themselves are not measured. The guest never executes host framework code.
    """
    m = t.m
    task, number, index, *fields = REQ.unpack(raw)
    reg, predicate, reader = METHODS[number]
    n, width = fields[-2:]
    assert (task, index) == (TASK, 0) and (n, width) == LIMIT[number]
    m.mem_write(REQ_GUEST, raw)
    m.mem_write(RESP, bytes([0xa5])*4100)
    put(m, TRANSPORT+0x28, "QII", SCRATCH, 92 if buffered else 0, 0)
    put(m, PORT+0x6330, "Q", PIPE)
    put(m, PIPE+0x1e18, "Q", MANAGER)
    put(m, MANAGER+0x11f0, "Q", GATE)
    put(m, GATE+0x10, "QQ", LOOP, PORT)
    put(m, LOOP+0x10, "Q", LOCK)
    run(m, 0x1f1648, 0x1f1b7c, x0=A492)
    assert m.reg_read(X+16) == 0x1f596c
    run(m, 0x1f596c, 0x1f5ab0, sp=STK, x0=PORT, x1=TRANSPORT,
        x2=REQ_GUEST, x3=len(raw), x4=RESP, x5=4100)
    q = m.reg_read(X+21)
    assert q == (SCRATCH if buffered else REQ_GUEST) and m.mem_read(q, 92) == raw
    assert m.reg_read(X+23) == n
    # Use the verified inner display entry. Execute each argument selection.
    run(m, 0x1f5ad0, 0x1f5ae4, x0=PORT)
    run(m, 0x1f5af4, 0x1f5b0c)
    args = (PORT, task, number, 0, q+16, n, RESP, width)
    assert tuple(m.reg_read(X+i) for i in range(8)) == args
    run(m, 0x2971f8, 0x297260)
    run(m, 0x297264, 0x297284)
    assert tuple(m.reg_read(X+i) for i in range(8)) == (PIPE, *args[1:])
    run(m, 0x2753a8, 0x275480)
    assert m.reg_read(X) == MANAGER and m.reg_read(X+1) == number
    assert m.reg_read(X+2) == 0 and m.mem_read(RESP, width) == bytes(width)
    closure = m.reg_read(X+6)
    # Preserve the original descriptor's count bounds, size, flag and getter.
    run(m, reg, reg+0x40, x0=HANDLER, x22=1)
    assert get(m, HANDLER+0x30, "III") == (n, n, width)
    assert get(m, HANDLER+0x18, "B") == (0,)
    assert get(m, HANDLER+0x1c, "I") == (number,)
    callback = dual.GET[number]+dual.sources.D
    put(m, HANDLER+0x40, "Q", callback)
    put(m, HANDLER+0x60, "Q", dual.OBJ)
    run(m, predicate, predicate+12, x0=HANDLER)
    assert m.reg_read(X) == 1
    run(m, 0x1dcdb4, 0x1dcdd0, x0=closure, x1=HANDLER, x2=0, x3=0)
    run(m, 0x1dcde0, 0x1dcdec)
    assert tuple(m.reg_read(X+i) for i in range(6)) == (HANDLER, RESP, width, q+16, n, GATE)
    run(m, reader, reader+0xc0)
    # Resume the argument copy at an assumed acquisition of the display lock.
    run(m, reader+0x100, reader+0x110)
    run(m, reader+0x164, reader+0x17c)
    assert m.reg_read(X+6) == callback
    params = tuple(m.reg_read(X+i) for i in range(4))
    assert params == (dual.OBJ, RESP, q+16, n)
    result = t.call(callback, *params)
    status = t.call(0x1de370, result)
    run(m, 0x1f5b18, 0x1f5b1c, x0=status, x20=RESP)
    return bytes(m.mem_read(RESP, 4100)), result


def sweep(t, client, expected, buffered, holes=frozenset()):
    """Read through the macOS envelope and compare with the board coordinates."""
    put(t.m, dual.ACTIVE, "B", 1)
    before = receiver_state(t)
    rows, missing = [], set()

    def visit(key):
        block = 55 if len(key) == 1 else 54
        req = client.begin(block, key, 0x5a)
        answer, result = respond(t, req, buffered)
        status, body = client.finish(answer)
        link = int.from_bytes(answer[4096:], "little")
        if key in holes:
            assert (result, link, status, body) == (0x80000007, 8, 0xe00002d8, None)
            missing.add(key)
            return
        assert (result, link, status) == (0, 0, 0)
        assert capture.pair.body(block, key, body) == expected[key]
        rows.append(capture.saved(block, key, body))
        return body

    for g in (0, 2):
        config = visit((g,))
        for key in capture.pair.keys(config, g):
            visit(key)
    assert missing == holes and len(rows)+len(missing) == 262
    assert receiver_state(t) == before
    put(t.m, dual.ACTIVE, "B", 0)
    if not missing:
        assert capture.pair.parse(dict(blocks=rows))[1] == expected
    return len(missing)


def replay(v, k, d, primary, vendor, newer):
    assert sha256(primary).hexdigest() == dual.REFERENCE
    assert sha384(vendor).hexdigest() == dual.VENDOR and newer == vendor
    client = Host(v, k)
    parser = dual.Parser(primary[4096:])
    parser.entire_vendor(vendor)
    board = list(parser.requests)
    assert [r[0] for r in board] == [48, 70, 55, 55]+[54]*260
    ref = dual.reference_for(vendor, board)
    _, expected = capture.pair.parse(reference.reference(newer))
    assert expected == capture.pair.parse(capture.board_snapshot(ref))[1]
    mini = dual.balanced()
    a, b = (dual.isolated(primary[4096:], raw) for raw in (mini, dual.subset(mini, 15)))
    assert a[:3] == b[:3] and a[3] != b[3]
    for group in (0, 2):
        t = dual.new_display(d, dual.sources.D, group, board, ref, a)
        initial = get(t.m, dual.STATS, "35I")
        for i, sample in enumerate((None, a, b, a)):
            if sample:
                t.power_off()
                t.set_block(sample)
                t.static()
                t.zone_bytes(sample[3])
                t.prepare()
            current = get(t.m, dual.STATS, "35I")
            assert [j for j in range(35) if current[j] != initial[j]] == (
                [0, 1] if sample is b else [])
            assert sweep(t, client, expected, bool(i % 2)) == 0
    print("PASS. 8 full 26D5036l macOS simulated reads, 2 x 130 original row keys each.")
    print("All effective bytes match the independent reference. Statistics 0/1 still distinguish B.")
    # One hole at the end of the short layer. Construct by omitting the
    # corresponding *input*, never by altering the table after it was loaded.
    t = dual.Display(d, dual.sources.D, 2)
    skipped = 0
    for row in board:
        if row[0] == 54 and tuple(row[1]) == (3, 9, 1, 2):
            skipped += 1
        else:
            t.set_block(row)
    assert skipped == 1
    one = capture.pair.keys(expected[2,], 2)[-1]
    assert sweep(t, client, expected, True, {one}) == 1
    t = dual.Display(d, dual.sources.D, 0)
    for row in board:
        if row[0] == 55:
            t.set_block(row)
    assert sweep(t, client, expected, False, {key for key in expected if len(key) == 4}) == 260
    print("PASS. Both headers succeeded despite 1 or 260 missing rows. Missing rows returned link 8.")


def inputs(folder):
    if folder:
        return tuple((folder/name).read_bytes() for name in (
            "26B123.dcp", "26B123.dven", "26D5036g.dven"))
    from j604_lec_sampling_suite import read_source, TOOLS
    primary, vendor = read_source("26B123", dual.apple)
    newer, _ = read_source("26D5036g", TOOLS["identify"], "26D5036g")
    return primary, vendor, newer


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("enable assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    select = parser.add_mutually_exclusive_group(required=True)
    select.add_argument("--files", type=Path, help="Use saved public inputs")
    select.add_argument("--apple", action="store_true", help="Pinned public archive members in RAM")
    args = parser.parse_args()
    v, k, d = route.Images(), route.host.boot_image(), route.gate.image()
    route.check(v, k, d)
    replay(v, k, d, *inputs(args.files))
