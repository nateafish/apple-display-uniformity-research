"""J604 read-only probe. No loader, writes, serial output, or external input blobs."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import plistlib
import struct
import subprocess
import numpy as np

CACHE = Path('/System/Library/Caches/com.apple.factorydata')
ROWS, COLS = 36, 56
FLAGS = ('uniformity2D', 'IOMFBSupports2DBL', 'PCC2DEnable', 'BypassPCC2DLed',
         'DisablePCC2DBrc', 'ADCLLoadAll', 'IOMFBLaunchFDRUserCal')


def check(ok, message):
    if not ok:
        raise ValueError(message)


def registry(*args):
    return plistlib.loads(subprocess.check_output(['/usr/sbin/ioreg', '-al', *args]))


def local_record(*, extra_flags=()):
    dev, = registry('-r', '-d', '1', '-p', 'IODeviceTree', '-n', 'product')
    ident = dev['coverglass-serial-number']
    check(isinstance(ident, bytes) and 8 <= len(ident) <= 64 and ident.isalnum()
          and ident in dev['raw-panel-serial-number'], 'product association failed')
    fb, = [s for s in registry('-r', '-d', '1', '-c', 'IOMobileFramebuffer')
           if s.get('IOMFBSupports2DBL') is True and ident.decode() in s.get('Panel_ID', '')]
    flags = {k: fb[k] if isinstance(fb.get(k), bool) else None for k in FLAGS + extra_flags}
    try:
        with (CACHE / ('ADCL-' + ident.decode())).open('rb') as stream:
            record = stream.read(8 * 1024**2)
    except OSError:
        raise ValueError('no readable panel-matched ADCL') from None
    check(len(record) < 8 * 1024**2, 'record over limit')
    return record, flags


def children(buf):
    """Bounded TLV walk at one level only. No validation of the trailing envelope."""
    i, out = 0, []
    while i < len(buf):
        check(i + 2 <= len(buf) and len(out) < 8, 'invalid TLV header')
        tag, size = buf[i:i+2]
        i += 2
        if size >= 128:
            k = size - 128
            check(0 < k <= 4 and i+k <= len(buf) and buf[i] != 0, 'invalid length')
            size = int.from_bytes(buf[i:i+k], 'big')
            check(size >= 128, 'nonminimal length')
            i += k
        check(i+size <= len(buf), 'truncated TLV')
        out.append((tag, buf[i:i+size]))
        i += size
    return out


def payload(record):
    top = children(record)
    check([t for t, _ in top] == [0x30], 'unexpected wrapper')
    outer = children(top[0][1])
    check([t for t, _ in outer] == [0x16, 0x30, 0xa0], 'unexpected outer fields')
    inner = children(outer[1][1])
    check([t for t, _ in inner] == [0x16]*3+[4] and inner[1][1] == b'ADCL',
          'unexpected class or payload')
    return inner[-1][1]


def split_adcl(buf):
    def block(i):
        check(i+12 <= len(buf), 'short block')
        tag, version, words = struct.unpack_from('<4sII', buf, i)
        check(words >= 3 and i+words*4 <= len(buf), 'invalid word count')
        return tag[::-1], version, i+words*4
    check(block(0) == (b'ADCL', 3 << 16, len(buf)), 'unexpected ADCL')
    expected = {b'BCAL': 1, b' PRC': 2, b'PSFM': 2, b'PSFA': 4}
    parts = {k: [] for k in expected}
    i = 12
    while i < len(buf):
        tag, version, end = block(i)
        check(tag in expected and version == expected[tag] << 16, 'unexpected ADCL child')
        parts[tag].append(buf[i+12:end])
        i = end
    check([len(v) for v in parts.values()] == [1, 72, 1, 1], 'unexpected directory')
    return parts


def bcal(body):
    # v1 scalar prefix + five fixed arrays. Then three counts and their axes.
    pos = 12 + 2*(12+12+5+12+60)
    check(len(body) >= pos+3, 'short BCAL')
    a, b, c = body[pos:pos+3]
    check(0 < a <= 6 and 0 < b <= 5 and 0 < c <= 6, 'invalid axis counts')
    pos += 3
    for n in (a, b, c):
        check(pos+2*n <= len(body), 'short axis')
        taps = struct.unpack_from('<%dH' % n, body, pos)
        check(all(i < j for i, j in zip(taps, taps[1:])), 'unordered axis')
        pos += 2*n
    width = a + b*c
    zones, pad = divmod(len(body)-pos, 2*width)
    check((a,b,c) == (4,1,2) and zones == ROWS*COLS and pad == 1 and body[-1] == 0,
          'unexpected J604 BCAL geometry or padding')
    data = np.frombuffer(body, '<i2', zones*width, pos).reshape(ROWS, COLS, width)
    return data.astype(float), pos


def inflate(buf, prefix, size):
    check(buf.startswith(bytes(prefix)) and len(buf) >= len(prefix)+4, 'unexpected PSF header')
    n, = struct.unpack_from('<I', buf, len(prefix))
    start = len(prefix)+4
    check(0 < n <= len(buf)-start and buf[start:start+4] == b'bvx2', 'bad packed length or type')
    decode = ct.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_int]
    out = ct.create_string_buffer(size+1)
    check(decode(out, size+1, buf[start:start+n], n, None, 0x801) == size,
          'unexpected LZFSE output')
    return out.raw[:size]


def geometry(parts, grid):
    inflate(parts[b'PSFM'][0], [27,27,2,2,COLS,ROWS,4], 2638980)
    n = ROWS*COLS*9
    data = inflate(parts[b'PSFA'][0], [COLS,ROWS,2,2], n*10+6)
    # Empirical partition for testing zero locations only, no physical PSFA units.
    planes = list(
        np.frombuffer(data, '<u4', 2*n).reshape(2, 3*ROWS, 3*COLS))
    planes.append(np.frombuffer(data, '<u2', n, 8*n).reshape(3*ROWS, 3*COLS))
    hole = np.zeros((ROWS,COLS), bool)
    hole[0,25:31] = True
    expanded = hole.repeat(3, axis=0).repeat(3, axis=1)
    return dict(psfa_zero_masks_equal_notch=[np.array_equal(p == 0, expanded) for p in planes],
                bcal_repeated_vector_exact_notch=np.array_equal((grid == grid[0,25]).all(2), hole),
                unique_vectors_per_row=[len(np.unique(r, axis=0)) for r in grid])


def snapshot_matches(adcl, samples):
    # Only compare bytes in memory. Neither keys nor bytes are returned.
    def blobs(node):
        if isinstance(node, bytes) and len(node) >= 128:
            yield node
        elif isinstance(node, (list,dict)):
            for v in node.values() if isinstance(node, dict) else node:
                yield from blobs(v)
    tests = (adcl[:128], samples[:128], samples[8769:8897], samples[-128:])
    result = {}
    for plane in ('IODeviceTree', 'IOService'):
        values = list(blobs(registry('-p', plane)))
        result[plane] = [sum(t in v for v in values) for t in tests]
    return result


def probe():
    record, flags = local_record()
    buf = payload(record)
    parts = split_adcl(buf)
    body = parts[b'BCAL'][0]
    grid, start = bcal(body)
    result = dict(panel_match=True, framebuffer=flags, record_bytes=len(record),
                  adcl_bytes=len(buf), child_counts={k.decode():len(v) for k,v in parts.items()},
                  bcal_body_bytes=len(body), sample_offset=start, shape=list(grid.shape),
                  geometry=geometry(parts, grid),
                  registry_byte_matches=snapshot_matches(buf, body[start:-1]))
    return grid, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--camera-root', type=Path, help='local parent of re105 and re106')
    cli.add_argument('--fig-dir', type=Path, help='private output outside repo, needs camera root')
    args = cli.parse_args()
    if args.fig_dir and (not args.camera_root or Path(__file__).resolve().parents[1] in
                         [args.fig_dir.resolve(), *args.fig_dir.resolve().parents]):
        cli.error('use private figure directory outside repository and provide camera root')
    from bcal_camera import compare
    grid, result = probe()
    result.update(compare(grid, args.camera_root, args.fig_dir))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
