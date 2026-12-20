"""Read-only, build-specific LACS queries. Never print the panel ID or raw arrays."""

import ctypes as c
import hashlib
import struct
import subprocess

import numpy as np
from bcal_direction import dcp_file
from factory_bcal import check, local_record, registry

P, I = c.c_void_p, c.c_uint32
API = [P, I, P, I, P, I]
COUNT = 2016


def validate():
    check(
        subprocess.check_output(["sw_vers", "-buildVersion"]).strip() == b"26D5036g"
        and subprocess.check_output(["sysctl", "-n", "hw.model"]).strip() == b"Mac16,1",
        "unsupported model or build",
    )
    d = dcp_file("*/boot/*/usr/standalone/firmware/FUD/DCP.img4")
    check(
        hashlib.sha256(d).hexdigest()
        == "2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8",
        "unsupported DCP",
    )
    return d


class Reader:
    """Use one short-lived process per acquisition. No update, set or reset interfaces."""

    def __init__(self):
        validate()
        _, flags = local_record(extra_flags=("enableLAC",))
        check(flags["enableLAC"] and flags["IOMFBSupports2DBL"], "panel flags")
        (prod,) = registry("-p", "IODeviceTree", "-r", "-d", "1", "-n", "product")
        self._ident = prod["coverglass-serial-number"]
        check(len(self._ident) == 18, "unexpected panel id size")
        im = c.CDLL(
            "/System/Library/PrivateFrameworks/IOMobileFramebuffer.framework/IOMobileFramebuffer"
        )
        cf = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        cf.CFStringCreateWithCString.argtypes = [P, c.c_char_p, I]
        cf.CFStringCreateWithCString.restype = P
        cf.CFRelease.argtypes = [P]
        cf.CFRelease.restype = None
        name = cf.CFStringCreateWithCString(None, b"primary", 0x600)
        check(name, "name")
        self._fb = P()
        op = im.IOMobileFramebufferOpenByName
        op.argtypes = [P, c.POINTER(P)]
        op.restype = I
        status = op(name, c.byref(self._fb))
        cf.CFRelease(name)
        check(not status and self._fb, "primary open failed")
        self._get = im.IOMobileFramebufferGetBlock
        self._buf = im.IOMobileFramebufferGetBufBlock
        for f in (self._get, self._buf):
            f.argtypes = API
            f.restype = I
        self.ready()

    def _fixed(self, k):
        n = {63: 214, 61: 92}[k]
        data = c.create_string_buffer(n)
        err = self._get(self._fb, k, data, n, None, 0)
        check(not err, f"get {k} status {err:#x}")
        return data.raw

    def ready(self):
        info = self._fixed(63)
        check(
            struct.unpack_from("<BIII", info) == (1, 1, 1, 18) and info[13:31] == self._ident,
            "LAC missing, unready, nonstandard mode or panel mismatch",
        )

    def params(self):
        a = self._fixed(61)
        check(struct.unpack_from("<I", a) == (1,), "unknown parameter layout")
        parts = [
            struct.unpack_from("<" + fmt, a, pos)[0]
            for pos, fmt in [(20, "f"), (28, "d"), (72, "f"), (76, "f"), (84, "f"), (88, "f")]
        ]
        check(np.isfinite(parts).all() and min(parts[:4]) > 0, "invalid model values")
        return dict(
            zip(("power", "divisor", "ceiling", "factor", "max_stored", "common_stored"), parts)
        )

    def read(self, k, fill=0xA5):
        size, width = {59: (32768, 8), 60: (16384, 2)}[k]
        backing = c.create_string_buffer(size + 16384)
        addr = (c.addressof(backing) + 16383) & ~16383
        c.memset(addr, fill, size)
        # Same fixed-size, read-direction descriptor as the OS history reader.
        arg = c.create_string_buffer(struct.pack("<IB3xIQ", 1, 1, size, addr), 20)
        status = self._buf(self._fb, k, arg, 20, None, 0)
        check(not status, f"get buffer {k} status {status:#x}")
        data = c.string_at(addr, size)
        check(
            struct.unpack_from("<IHHI", data) == (1, width, COUNT, 18)
            and data[14:32] == self._ident
            and not any(data[32 + COUNT * width :]),
            "header/panel/padding",
        )
        check(data[12:14] == (bytes((12, 1)) if k == 60 else bytes(2)), "unexpected precision")
        return np.frombuffer(data, "<u" + str(width), count=COUNT, offset=32).reshape(36, 56).copy()
