"""J604, build 26D5036g. Offline code checks and passive IORegistry matching.
No device opens, requests to the display, logs, system writes, or raw output.
"""
from collections import Counter
import ctypes as ct
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import struct
import subprocess

from bcal_direction import dcp_file
from factory_bcal import bcal, check, local_record, payload, registry, split_adcl


def word(buf, offset):
    return struct.unpack_from('<I', buf, offset)[0]


def mov16(op):
    return (op >> 5) & 65535


def pair(buf, lo, hi):
    return mov16(word(buf, lo)) | (mov16(word(buf, hi)) << 16)


def tree_control():
    # A bare BCAL string in these staged trees is unrelated to the display.
    def walk(buf, pos, found):
        n, children = struct.unpack_from('<II', buf, pos)
        check(n < 10000 and children < 10000, 'tree count')
        pos += 8
        name, hits = None, []
        for _ in range(n):
            k, size = struct.unpack_from('<32sI', buf, pos)
            k = k.split(b'\0')[0]
            size &= 0xffffff
            pos += 36
            check(pos+size <= len(buf), 'tree property')
            value = buf[pos:pos+size]
            if k == b'name':
                name = value.split(b'\0')[0]
            if b'BCAL' in value:
                hits.append(k)
            pos += (size+3) & ~3
        found.extend((name, k) for k in hits)
        for _ in range(children):
            pos = walk(buf, pos, found)
        return pos

    for pattern in ('*/restore/Firmware/all_flash/DeviceTree.j604ap.im4p',
                    '*/boot/*/usr/standalone/firmware/devicetree.img4'):
        buf = dcp_file(pattern, expected_size=395072, macho=False)
        found = []
        check(walk(buf, 0, found) == len(buf) and
              found == [(b'bluetooth', b'bluetooth-taurus-calibration')] and
              buf.count(b'BCAL') == 1 and b'LACB' not in buf and b'DispTarget' not in buf,
              'tree hits differ, review manually')
    return 2


def kernel_methods():
    # Only the local staged restore image. Never write an extracted kernel.
    paths = list(Path('/System/Volumes/Preboot').glob('*/restore/kernelcache.release.mac16g'))
    check(len(paths) == 1, 'ambiguous restore image')
    try:
        data = paths[0].read_bytes()
    except OSError:
        raise ValueError('cannot read staged kernel') from None
    start, end = data.index(b'bvx2'), data.rindex(b'bvx$') + 4
    out = ct.create_string_buffer(127877121)
    decode = ct.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_int]
    n = decode(out, len(out), data[start:end], end-start, None, 0x801)
    image = memoryview(out).cast('B')[:n]
    check(hashlib.sha256(image).hexdigest() ==
          '2ba4969bf5e4f176a2ad6c29c8953466e3356a677ec08cca2dbe28fec2b416fc',
          'unrecognized restore image')

    def commands(base):
        cursor = base + 32
        for _ in range(word(image, base+16)):
            yield word(image, cursor), cursor
            cursor += word(image, cursor+4)

    wanted = {b'__ZN25IOMobileFramebufferLegacy25disable_calibration_gatedEb': 'legacy',
              b'__ZN5IOMFB7UPPipe223disable_wpc_calibrationEb': 'wpc'}
    segments, symbols = [], {}
    for kind, p in commands(0):
        if kind == 0x19:
            segments.append(struct.unpack_from('<4Q', image, p+24))
        if kind != 0x80000035:
            continue
        _, base, k = struct.unpack_from('<QQI', image, p+8)
        name = bytes(image[p+k:p+word(image, p+4)]).split(b'\0')[0]
        if name not in (b'com.apple.iokit.IOMobileGraphicsFamily',
                         b'com.apple.driver.AppleMobileDispH16G-DCP'):
            continue
        for cmd, pos in commands(base):
            if cmd != 2:
                continue
            table, count, strings = struct.unpack_from('<III', image, pos+8)
            for i in range(table, table+16*count, 16):
                j = strings + word(image, i)
                key = bytes(image[j:j+96]).split(b'\0')[0]
                if key in wanted:
                    addr = struct.unpack_from('<Q', image, i+8)[0]
                    symbols[wanted[key]] = addr

    def offset(key):
        addr = symbols[key]
        p, = [off+addr-vm for vm, _, off, size in segments if vm <= addr < vm+size]
        return p

    p, q = offset('legacy'), offset('wpc')
    check(word(image, p) == 0xd503245f and word(image, p+12) == 0xd65f03c0 and
          pair(image, p+4, p+8) == 0xe00002c7, 'legacy stub mismatch')
    return pair(image, q+0x54, q+0x58)


def model_control(d, valid, mode, other, update):
    # Arithmetic at 2c82b4..dc and optional transformation at 2c8538..4c.
    v = valid * (mov16(word(d, 0x2c82b8)) + 8)
    v |= pair(d, 0x2c82d0, 0x2c82d4)
    if other:
        v |= (mode << 15) & (1 << 20)
    if update:
        v &= pair(d, 0x2c853c, 0x2c8540)
        v = (v & ~(1 << 6)) | (((mode >> 4) & 1) << 6)
    return v


def target_checks(d, body):
    # Secondary interface (offset-to-top -16). The two getters use this+16.
    secondary = 0x880540
    check(struct.unpack_from('<q', d, secondary-16)[0] == -16, 'secondary base')
    for slot, function, field, store in [(0x3a0, 0x300ac8, 0x3d20, 0x320b84),
                                         (0x3c0, 0x300ab0, 0x3d80, 0x320ec0)]:
        check(word(d, secondary+slot) == function and
              ((word(d, function) >> 10 & 4095)*8 + 16) == field and
              (word(d, store) >> 10 & 4095)*8 == field, 'object link')
    check(word(d, 0x87d4f0+0x140) == 0x2ea190 and
          word(d, secondary+0x440) == 0x300998 and
          word(d, 0x87f1b0+0x550) == 0x315fe0, 'target getters')
    check((word(d, 0x300a04) >> 10 & 4095)*4+16 ==
          (word(d, 0x316044) >> 10 & 4095)*4 == 0x370, 'target index link')
    candidates = [i for i in range(12) if bytes(d[word(d, 0x87f0c0+8*i):][:14])
                  == b'DispTarget604\0']
    check(candidates == [4], 'target name mismatch')
    i, = candidates
    check(mov16(word(d, 0x2ea204)) >> i & 1, 'excluded target')
    dims = []
    for base in (0x87d920, 0x87d978):
        value = word(d, word(d, base+8*i))
        dims.append([value >> 8 & 127, value & 127])
    grid, pos = bcal(body)
    check(dims == [list(grid.shape[:2])]*2, 'geometry mismatch')
    nbytes = grid.size*2
    # Parser rounds up to whole 16 KiB pages. Test only data-dependent guards.
    rounded = ((nbytes+16383)//16384)*16384
    check(len(body)-pos == nbytes+1 and (len(body)+12)//16 <= 0xcbc and
          nbytes < pair(d, 0x2d7ff8, 0x2d8030) and nbytes <= rounded and
          int.from_bytes(body[2:5], 'little') != 0, 'payload bounds')
    for offset, n in [(12, 12), (36, 12), (60, 5)]:
        seq = struct.unpack_from(f'<{n}H', body, offset)
        check(all(x < y for x, y in zip(seq, seq[1:])), 'unordered input')
    check(body[216] < 6, 'receiver third count limit')
    # Post-ADCL dispatch. Its shared predicate can also take the early exit.
    check(word(d, 0x87f1b0+0xf00) == 0x301a3c and
          word(d, 0x87c2d0+0xf8) == 0x2d9180 and
          (word(d, 0x2ffa00) >> 10 & 4095)*8 == mov16(word(d, 0x3225d4)) == 0x3da8 and
          (word(d, 0x2ffa54) >> 10 & 4095)*8 == 0x3d98, 'post-ADCL dispatch')
    # Distinguish the initial zero-fill section from actual runtime state.
    check(all(0xb07000 <= word(d, base+8*i) < 0xb73740
              for base in (0x8a2008, 0x8a2070)), 'shared gate storage changed')
    count = ((word(d, 0x281ba8) >> 10) & 4095)+1
    keys = []
    for index in range(count):
        ptr = word(d, 0x871e78-4096+8*(index-301))
        keys.append(bytes(d[ptr:ptr+128]).split(b'\0')[0].decode('ascii'))
    check(count == 324 and keys[301] == 'ADCLLoadAll', 'runtime property table')
    return dict(target_if_selected=i+1, geometry_initializers=dims,
                sample_bytes=nbytes, rounded_buffer_bytes=rounded,
                property_slots=count,
                explicit_bcal_names=sum(bool(re.search(r'bcal|bl[_ -]?calib', k, re.I)) for k in keys),
                post_parse_common_gate=['BRC', 'BLM'])


def firmware(body):
    boot = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    check(boot == dcp_file('*/restore/Firmware/dcp/t8132dcp.im4p') and
          hashlib.sha256(boot).hexdigest() ==
          '2b9a8266d6d3865d407020b47f3f878a4b2b000bcef7cef462d625691ad2aff8',
          'DCP revision mismatch')
    d = memoryview(boot)[4096:]
    check([word(d, 0x87b408+s) for s in (16, 56, 64, 288)] ==
          [0x2d8468, 0x2cf954, 0x2cf178, 0x2c81d0], 'BLM table')
    start = word(d, 0x2d856c) >> 10 & 4095
    size = mov16(word(d, 0x2d8570))
    check(start <= 0x1d0 < start+size == 0x1d4, 'initializer')
    # Manager capability order is NOT monotone in vtable offset.
    ops = (0x90, 0x98, 0xa8, 0xa0, 0xb0, 0xc0, 0xb8, 0xc8)
    predicates = [word(d, 0x87b6e0+i) for i in ops]
    check(predicates[4:] == [0x1a3620, 0x1a3610, 0x1a3618, 0x1a3608] and
          all(word(d, p) == 0x2a1f03e0 for p in predicates[4:]), 'other capabilities')
    fields = [(word(d, p) >> 10 & 4095)*8 for p in predicates[:4]]
    check(fields == [64, 72, 88, 80], 'BCAL callback slots')
    # STP XZR,X16 and STP XZR,XZR at registration.
    slots = {}
    for pc in (0x2cfb1c, 0x2cfb20):
        op = word(d, pc)
        off = (op >> 15 & 127)*8
        slots[off], slots[off+8] = op & 31, op >> 10 & 31
    check([slots[k] for k in fields] == [31, 16, 31, 31], 'unexpected extra handler')
    tag = kernel_methods()
    index = (tag + pair(d, 0x19ff04, 0x19ff08)) & 0xffffffff
    check(index == 8 and tag == int.from_bytes(b'A108', 'big'), 'WPC dispatch')
    arm = 0x1a0160 + struct.unpack_from('<i', d, 0x1a0f50+4*index)[0]
    check(arm == 0x1a08a4 and (word(d, arm+4) >> 10 & 4095) == 0xe00, 'WPC arm')
    for slot in (0x876e80, 0x87f590, 0x89c458):
        check(word(d, slot) == 0x263194 and word(d, slot+4) & 65535 == 0xe80d, 'WPC target')
    check(word(d, 0x8808e0) == 0x300ac8 and
          (word(d, 0x300ac8) >> 10 & 4095)*8 == 0x3d10 and
          (word(d, 0x3210ec) >> 10 & 4095)*8 == 0x3d98, 'module association')
    delta = pair(d, 0x2c8f0c, 0x2c8f10) - pair(d, 0x2c8518, 0x2c8520)
    check(delta == (word(d, 0x2c8320) >> 10 & 4095) == 0x2b4, 'different targets')
    fallback = mov16(word(d, 0x2c8318))
    check(fallback == struct.unpack_from('<f', d, 0x39a8ec)[0], 'fallback mismatch')
    controls = [set(), set()]
    for args in product(range(256), range(2), range(2)):
        a, b = (model_control(d, v, *args) for v in range(2))
        check(a ^ b == 60 and a & 60 == 0, 'confounded control')
        controls[0].add(a)
        controls[1].add(b)
    check(controls[0].isdisjoint(controls[1]), 'ambiguous controls')
    return (controls, delta, fallback), target_checks(d, body)


def cursor(buf, first_result):
    """Model only the v3 outer cursor, without dispatching any actual payload."""
    i, seen, failures = 12, [], 0
    while len(buf)-i >= 13:
        tag, _, n = struct.unpack_from('<4sII', buf, i)
        check(n >= 3 and n*4 <= len(buf)-i and any(tag), 'invalid child length')
        ok = first_result if i == 12 else True
        if not ok:
            failures += 1  # error log rejoins the normal cursor advance
        seen.append((i, tag))
        i += 12 + (n-3)*4
    return seen, i, failures


class Match:
    """Search only complete layouts. A matching buffer would still require attribution."""
    def __init__(self, controls, delta, fallback, body):
        self.controls = controls
        self.delta = delta
        self.fallback = fallback
        self.panel = struct.unpack_from('<H', body)[0] & 32767
        check(self.panel != fallback, 'ambiguous scalar for this panel')
        taps = struct.unpack_from('<12H', body, 12)
        self.taps = struct.pack('<12I', *(x & 16383 for x in taps))

    def scan(self, buf):
        found = set()
        if len(buf) < 4:
            return found
        if self.taps in buf:
            found.add('taps_only_or_more')
        for valid, scalar in enumerate((self.fallback, self.panel)):
            i = -1
            key = struct.pack('<I', scalar)
            while (i := buf.find(key, i+1)) >= 0:
                if i < self.delta or word(buf, i-self.delta) not in self.controls[valid]:
                    continue
                if not valid:
                    found.add('fallback_pair')
                elif buf.startswith(self.taps, i+52):
                    found.add('panel_pair_and_taps')
                else:
                    found.add('panel_pair_only')
        return found

    def test(self):
        tests = 0
        for v in (0, 1):
            for ctrl in self.controls[v]:
                buf = bytearray(self.delta+100)
                struct.pack_into('<I', buf, 0, ctrl)
                struct.pack_into('<I', buf, self.delta, self.panel if v else self.fallback)
                if v:
                    buf[-48:] = self.taps
                label = 'panel_pair_and_taps' if v else 'fallback_pair'
                check(label in self.scan(b'abc'+buf), 'missed synthetic layout')
                tests += 1
                buf[0] ^= 4
                check(label not in self.scan(buf), 'accepted broken controls')
                tests += 1
                if v:
                    buf[0] ^= 4
                    buf[-1] ^= 1
                    check(self.scan(buf) == {'panel_pair_only'}, 'accepted altered taps')
                    tests += 1
        return tests


def inspect_plane(plane, match):
    counts, hits, names = Counter(), Counter(), {}
    def visit(v):
        if isinstance(v, bytes):
            if len(v) >= 48:
                counts['data_48_or_larger'] += 1
                hits.update(match.scan(v))
        elif isinstance(v, list):
            for item in v:
                visit(item)
        elif isinstance(v, dict):
            legend = v.get('IOReportLegend')
            for entry in legend if isinstance(legend, list) else ():
                if not isinstance(entry, dict):
                    continue
                group = entry.get('IOReportGroupName')
                if group in ('DCP', 'backlight report'):
                    pool = names.setdefault(group, [])
                    pool.extend(row[-1] for row in entry.get('IOReportChannels', [])
                                if isinstance(row, list) and row and isinstance(row[-1], str))
            for key, data in v.items():
                if re.search(r'(?i)bcal|bl[_ -]?calib', key):
                    counts['candidate_key_names'] += 1
                visit(data)
    visit(registry('-p', plane))
    groups = {k: dict(named=len(pool),
                      named_bcal_adcl=sum(bool(re.search('bcal|adcl', s, re.I)) for s in pool),
                      positive_controls=sorted(set(pool) & {'bl_frame_count', 'bl_update_count',
                                                            'curr_nits', 'MilliNits value'}))
              for k, pool in names.items()}
    return dict(binary_properties_ge48=counts['data_48_or_larger'],
                candidate_key_names=counts['candidate_key_names'],
                matches={k: hits[k] for k in ('fallback_pair', 'panel_pair_only',
                                              'panel_pair_and_taps', 'taps_only_or_more')},
                legends=groups)


def main():
    check(subprocess.check_output(['sw_vers', '-buildVersion']).strip() == b'26D5036g' and
          subprocess.check_output(['sysctl', '-n', 'hw.model']).strip() == b'Mac16,1',
          'unsupported build or model')
    record, flags = local_record()
    raw = payload(record)
    body, = split_adcl(raw)[b'BCAL']
    bcal(body)
    ok, end, a = cursor(raw, True)
    fail, end2, b = cursor(raw, False)
    check(ok == fail and (len(ok), ok[0][1], end, end2, a, b) ==
          (75, b'LACB', len(raw), len(raw), 0, 1), 'cursor mismatch')
    layout, target = firmware(body)
    match = Match(*layout, body)
    result = dict(model='Mac16,1', build='26D5036g', live_properties=flags,
                  offline=dict(target=target, trees_with_bluetooth_only_literal=tree_control(),
                               first_block_results_same_following_blocks=len(ok)-1,
                               control_comparisons=1024, layout_tests=match.test(),
                               control_variants=[len(v) for v in match.controls],
                               default_scalar=match.fallback, panel_scalar=match.panel,
                               legacy_unsupported=True, wpc_separate_object=True,
                               registration_operations=[1]),
                  planes={p: inspect_plane(p, match) for p in ('IOService', 'IODeviceTree')},
                  live_bcal_valid=None, live_zone_application=None)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
