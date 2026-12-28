"""LAS addition, LAC per-zone gain codes and their shared scale in RAM.

The call order and the incoming history are synthetic. No external history
import, property change, display access, DMA or hardware response.
"""
from struct import pack

from bcal_isolation import DATA, META, N, OBJ, OUTPUT, STACK, STREAM, X, get, put, run
from j604_lec_las_luts import Luts, single
from j604_lec_writeback_rows import main

HIS, MAP, LAS = OBJ+0xb0000, OBJ+0xb5000, OBJ+0xb7000
GAIN, SCALE = 0x6e1840, 0x6b5660


def buffers(m, obj, n):
    # Preallocated in private RAM. Only the history-derived branch is used.
    put(m, obj, "Q", HIS)
    put(m, obj+0x10, "QQ", HIS, n)
    put(m, obj+0x28, "III", n, 36, 56)
    put(m, obj+0x5b8, "Q", MAP)
    put(m, obj+0x5c8, "QQ", MAP, n)


def compute(m, obj, shift, values):
    n = len(values)
    assert 1 <= n <= N
    assert get(m, OBJ+0xa8, "Q") == (obj,)
    assert get(m, obj+0x10, "QQ") == (HIS, n)
    assert get(m, obj+0x5c8, "QQ") == (MAP, n)
    f = 0x37f4 if shift else 0
    assert get(m, HIS, f"{n}Q") == tuple(values)
    # Internal history caller sets all four trailing parameters to zero.
    # Bracket a trace call. Stop at the callback boundary after the update.
    run(m, 0x2c7c38-shift, 0x2b1404-f, x0=OBJ, sp=STACK)
    assert not any(m.reg_read(X+i) for i in (20, 21, 22, 23))
    run(m, 0x2b1408-f, 0x2b15cc-f)
    assert get(m, obj+0x5e0, "B") == (7,)
    return get(m, MAP, f"{n}H")


class Feedback(Luts):
    def __init__(self, raw):
        super().__init__(raw)
        m = self.m
        self.f = 0x37f4 if self.shift else 0
        self.part(0x2d090c, 0x2d0990, x19=OBJ, x0=5, sp=STACK)
        assert get(m, META+0x5e0, "B") == (3,)
        assert get(m, META+0x5d8, "II") == (1, 12)
        assert get(m, META+0x394, "fII") == (0.25, 1, 12)
        assert get(m, META+0x370, "7f") == (1.0,)+(0.0,)*6
        buffers(m, META, N)
        put(m, DATA, "Q", LAS)
        self.part(0x2c7ecc, 0x2c7ee0, x8=36, x9=56, x20=DATA+24)
        assert get(m, DATA+24, "II") == (4608, 128)

    def update(self, values, delta=None):
        m = self.m
        assert len(values) == N
        put(m, HIS, f"{N}Q", *values)
        if delta is not None:
            assert len(delta) == N
            m.mem_write(LAS, b"".join(pack("<56H", *delta[j:j+56])+bytes([0xa5])*16
                                      for j in range(0, N, 56)))
            prior = bytes(m.mem_read(MAP, 2*N))
            self.part(0x2ce90c, 0x2ce9a8, x21=META, x23=DATA)
            assert m.mem_read(MAP, 2*N) == prior
            values = tuple(a+b for a, b in zip(values, delta, strict=True))
            assert get(m, HIS, f"{N}Q") == values
        result = compute(m, META, self.shift, values)
        peak, = get(m, META+0x5e8, "f")
        assert max(result) == int(8192*peak+0.5) <= 2048
        self.writes.clear()
        self.part(0x2c6a98, 0x2c6ca8, x0=OBJ, x1=STREAM, x2=META+0x5b8, sp=STACK)
        assert self.writes[:N//2] == [(GAIN+2*i, 4, result[i] | result[i+1] << 16)
                                      for i in range(0, N, 2)]
        assert [p for p, _, _ in self.writes[N//2:]] == [0x6b5654, 0x6b5534, 0x6b5548]
        assert self.writes[N//2][2] & 255 == 0x1c
        # The built-in polynomial is exactly one at these settings.
        for prior in (1, 786432, 2097151):
            run(m, 0x2b1798-self.f, 0x2b1834-self.f, x0=META, x1=prior)
            scale = int(single(1/(1+peak))*(1 << 24)+0.5)
            assert m.reg_read(X) == scale
        self.part(0x2c6d78, 0x2c6e34, x0=STREAM, x1=scale, sp=STACK)
        assert self.writes[-2] == (SCALE, 4, scale)
        assert self.writes[-1][0] == 0x6b5548
        return result, scale

    def boundaries(self):
        # Locate the adjacent histories for the first code change and for
        # the first shared-scale change. Check both sides with real calls.
        lo, hi = [0, 0], [1 << 36]*2
        while any(y-x > 1 for x, y in zip(lo, hi)):
            mid = [(x+y)//2 for x, y in zip(lo, hi)]
            codes, _ = self.update((mid[0],)+(0,)*(N-1))
            (hi if codes[0] else lo)[0] = mid[0]
            # A larger first cell would affect the shared peak; isolate it.
            _, scale = self.update((mid[1],)+(0,)*(N-1))
            (hi if scale != 1 << 24 else lo)[1] = mid[1]
        return tuple(hi)


def audit(raw):
    c = Feedback(raw)
    code, scalar = c.boundaries()
    zeros = (0,)*N
    assert (code, scalar) == (31598918656, 13369094)
    print("First transitions on synthetic history axis. Zone:", code, "scale:", scalar)
    for i in (0, 55, 56, 2015):
        for threshold in (scalar, code):
            base = list(zeros)
            base[i] = threshold-1
            step = list(zeros)
            step[i] = 1
            a, before = c.update(base)
            b, after = c.update(base, step)
            assert a == zeros and sum(b) == b[i] == int(threshold == code)
            if threshold == scalar:
                assert before == 1 << 24 and after == 16777214
    a = tuple((i*73 % N) << 37 for i in range(N))
    full, scale = c.update(a)
    mirrored, other = c.update(a[::-1])
    assert mirrored == full[::-1] and other == scale
    assert full != mirrored and max(full) > 0
    print("Reversed labels, differing gain cells:", sum(x != y for x, y in zip(full, mirrored)))
    saturated, bottom = c.update((1 << 49,)*N)
    assert saturated == (2048,)*N and bottom == 13421773
    print("1,008 packed words per run. Single-unit crossings, mirror and saturation passed.")


if __name__ == "__main__":
    main(audit)
