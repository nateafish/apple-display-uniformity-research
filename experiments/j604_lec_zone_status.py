"""Do ordinary Mapper / LTS tasks or the AH pages supply a zone snapshot?

Use only synthetic records in the two private, disjoint CPU address spaces.
Includes the DCP acknowledgment arithmetic. No request, mode change or I/O.
"""
from itertools import product
from struct import pack, unpack_from

from j604_lec_ah_records import (
    BLM, CTRL, LEC, POINTS, PORT, RAM, READ, RECORDS, SITES, TH, Lane,
    consumer, formats, get, programs, run, uc,
)
from j604_lec_packet_lanes import N, WRITE

# Compact Thumb positions, with the vector padding removed.
WRITER = {32818: (0x715A, 0x7348), 32822: (0x71B2, 0x73BC), 30830: (0x6F2E, 0x713C)}


def references(b, n, flag):
    targets = (flag, flag+4, flag+4100)
    assert all(pack("<I", RAM+k) not in b for k in targets)
    sites = []
    for i in range(n, len(b)-3, 2):
        a, d = unpack_from("<HH", b, i)
        if a & 0xFBF0 not in (0xF240, 0xF2C0) or d & 0x8000:
            continue
        immediate = ((a & 15) << 12) | ((a & 1024) << 1) | ((d & 0x7000) >> 4) | (d & 255)
        if immediate in targets:
            sites.append((i, immediate-flag))
    start, end = WRITER[len(b)]
    assert [x for _, x in sites] == ([0, 4100, 4, 0] if len(b) == 32818 else [0, 4100, 4, 4, 0])
    assert all(start <= p < end for p, _ in sites)
    rows = list(TH.disasm_lite(b[n:], n))
    assert [(p, int(r.split("#")[1], 0)-flag) for p, _, op, r in rows
            if op.startswith("movw") and int(r.split("#")[1], 0) in targets] == sites
    call, = [p for p, _, op, r in rows if op == "bl" and r == f"#{start:#x}"]
    worker = POINTS[len(b)][2]
    assert worker < call < worker+0xB0
    return len(sites)


def write_page(o, addr, worker, fields, serial, page, events, ready):
    m, w = o.cpu, o.put
    events.clear()
    before, = get(m, addr, "I")
    payload, decoded = bytearray(), bytearray()
    for i in range(RECORDS):
        low = (i+23*serial) & 255
        mid = (5*i+serial) & 255
        high = (7*i+31) & 255
        ticks = (4 << 32)+9000+serial*25000+i*64
        w(fields+0x3F8, i*3)
        w(fields+0x414, mid, high, low)
        w(PORT+0x3C44, ticks & 0xFFFFFFFF, ticks >> 32)
        o.go(worker)
        payload.extend(pack("<Q4B", ticks >> 6, low, (3*i+16) >> 5, mid, high))
        decoded.extend(pack("<QIII", ticks >> 6, low, mid, high))
        if i in (335, RECORDS-2):
            assert get(m, addr, "I") == (before,)
    base = 4+4096*page
    assert m.mem_read(addr+base, 4096) == payload+bytes(4)
    assert all(n == 4 for _, _, n, _ in events)
    assert [(k, off) for k, off, _, _ in events if off] == [
        (WRITE, base+4*i) for i in range(3*RECORDS)]
    statuses = [(k, v if k == WRITE else None) for k, off, _, v in events if not off]
    expected = [(READ, None)]*(RECORDS+1)
    value = before
    if ready:
        select = (before & ~2) | (page << 1)
        mark = select | (4 << page)
        value = (RECORDS << 8) | 0x30 | (mark & 15)
        for v in (select, mark, value):
            expected.extend(((READ, None), (WRITE, v)))
    assert statuses == expected
    assert get(m, addr, "I") == (value,) and value & 1
    return bytes(decoded)


def audit(items):
    count = sites = 0
    for item in items:
        name, ctrl, raw = item
        if ctrl != LEC:
            continue
        (n, b), = [(n, b) for _, _, sp, n, _, b in programs(*item) if sp == BLM]
        flag, text = formats(name, b, raw)
        sites += references(b, n, flag)
        recent = len(b) == 32818
        p = SITES[name][0]
        text = raw[p:p+len(text)+(12 if recent else 20)]
        _, init, worker, fields, _ = POINTS[len(b)]
        o = Lane(raw, b)
        addr = RAM+flag
        events = []
        o.cpu.hook_add(uc.UC_HOOK_MEM_READ | uc.UC_HOOK_MEM_WRITE,
                       lambda m, k, a, n, v, _: events.append((k, a-addr, n, v)),
                       begin=addr, end=addr+8195)
        for bits, late in product(range(16), (False, True)):
            events.clear()
            o.prepare(bits, 1, 20)
            o.submit(bits, 1, 20, 1, 1, 1, bytes([bits])*(2*N))
            o.rows(tuple(range(N)))
            o.go(init, r0=3)
            assert not events
            o.put(addr, 1)
            records = {}
            for serial, page in enumerate((0, 1, 0)):
                ready = not (late and serial == 1)
                records[page] = write_page(o, addr, worker, RAM+fields, serial, page, events, ready)
                active = page if ready else 0
                snapshot = bytes(o.cpu.mem_read(addr, 8196))
                assert unpack_from("<I", snapshot) == ((0x15535, 0x1553B)[active],)
                if late and serial == 0:
                    continue
                # Forward only the calculated AH acknowledgment to the M3 model.
                value = consumer(text, flag, snapshot, records[active], recent, page=active)
                assert value == (0x15531, 0x15533)[active]
                o.put(addr, value)
            assert get(o.cpu, CTRL, "I")[0] & 60 == bits << 2
        count += 1
    assert (count, sites) == {1: (1, 4), 21: (6, 27), 22: (7, 31)}[len(items)]
    print(count, "BLM images,", sites, "immediate references within the AH writer.")
    print(count*32, "Mapper and LTS trials,", count*96*RECORDS, "AH records,",
          count*80, "DCP acknowledgments. No zero status in these exchanges.")


if __name__ == "__main__":
    run(audit, __doc__)
