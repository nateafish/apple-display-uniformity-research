"""Summarize one already exported AFKv2 display record. Offline, no device access.

Select the framing explicitly. The endpoint and DCP instance are NOT encoded
here. No address is followed or printed. No raw payload is emitted.
"""
import argparse
import json
from pathlib import Path
import struct

from j604_adcl_audit import inspect_adcl, require

MAX = 1 << 20
HEADER = struct.Struct('<BBHIQBBHI')
COMMAND = struct.Struct('<BBHI')
OOB = struct.Struct('<QQII')
FORMATS = ('frame', 'aura', 'queue')


def read_record(path):
    require(path.is_file(), 'expected a local file')
    with path.open('rb') as f:
        b = f.read(MAX + 41)
    require(len(b) <= MAX + 40, 'oversized record')
    return b


def unwrap(data, framing):
    require(framing in FORMATS, 'unknown framing')
    if framing == 'queue':
        require(len(data) >= 16, 'short queue entry')
        magic, size = struct.unpack_from('<4sI', data)
        require(magic == b'IOP ' and size == len(data)-16, 'invalid queue framing')
        data = data[8:]
    if framing != 'frame':
        require(data[:8] == bytes(8), 'not a v2 queue channel/type')
        data = data[8:]
    require(HEADER.size <= len(data) <= MAX + HEADER.size, 'invalid frame size')
    return data


def describe_body(data):
    # J604 V3 candidate: a padded property name after a 32-bit size,
    # then an isolated ADCL. Never treat a length match as proof of content.
    name = b'display-data-adcl'
    if len(data) >= 24 and data[4:24] == name.ljust(20, b'\0'):
        result = dict(property_candidate='display-data-adcl')
        data = data[24:]
    elif data[:4] == b'LCDA':
        result = {}
    else:
        return {'body': 'unclassified'}
    try:
        _, result['adcl'] = inspect_adcl(data)
    except ValueError:
        result['body'] = 'not a complete supported J604 ADCL'
    return result


def decode(data, framing, *, companion=None):
    data = unwrap(data, framing)
    seq, transport, interface, length, _, kind, category, flags, _ = HEADER.unpack_from(data)
    require(length == len(data)-8 and length >= 16, 'AFKv2 length mismatch')
    require(interface != 0 and category in (0, 1, 2), 'unknown AFKv2 interface or category')
    out = dict(frame_bytes=len(data), sequence=seq, interface=interface, type=hex(kind),
               category=('report', 'command', 'response')[category],
               transport_flags=transport, interface_flags=flags, payload_bytes=length-16)
    payload = data[HEADER.size:]
    if category == 0:
        require(companion is None, 'no command descriptor in report')
        return out
    require(len(payload) >= COMMAND.size, 'short command')
    mode, command_id, reserved, value = COMMAND.unpack_from(payload)
    require(mode in (0, 1) and reserved == 0, 'unsupported command header')
    out.update(command_id=command_id, storage='out-of-band' if mode else 'inline')
    out['response_capacity' if category == 1 else 'return_code'] = value
    rest = payload[COMMAND.size:]
    if mode:
        require(len(rest) >= OOB.size, 'short out-of-band descriptor')
        rx, tx, nr, nt = OOB.unpack_from(rest)
        for addr, size in ((rx, nr), (tx, nt)):
            require(not size or (0 < addr and size <= MAX and addr+size <= 1 << 64),
                    'invalid descriptor size or range')
        out.update(rx_bytes=nr, tx_bytes=nt, inline_tail_bytes=len(rest)-OOB.size,
                   body='not available in descriptor')
        if companion is not None:
            require(category == 1 and nt > 0 and len(companion) == nt, 'expected matching command TX size')
            out['separate_tx_unverified_origin'] = describe_body(companion)
    else:
        require(companion is None, 'inline record does not use a separate TX file')
        out['inline_bytes'] = len(rest)
        if category == 1:
            out.update(describe_body(rest))
    return out


def arguments(parser):
    parser.add_argument('--afkv2', type=Path, help='one exported binary display record')
    parser.add_argument('--framing', choices=FORMATS, help='frame, Aura reader output, or IOP queue entry')
    parser.add_argument('--tx-file', type=Path, help='optional separate command body from the same record')


def display(args, parser):
    if args.afkv2 is None or args.framing is None:
        parser.error('both --afkv2 and --framing are required')
    try:
        result = decode(read_record(args.afkv2), args.framing,
                        companion=read_record(args.tx_file) if args.tx_file else None)
    except OSError:
        parser.error('cannot read input file')
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    arguments(cli)
    display(cli.parse_args(), cli)
