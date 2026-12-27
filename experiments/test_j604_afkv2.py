"""Offline fixtures only. No guest or panel access."""
import json
import struct
import unittest

from j604_afkv2 import decode, describe_body


def frame(body, category=1, seq=2, kind=0x41):
    return struct.pack('<BBHIQBBHI', seq, 0, 3, 16 + len(body), 0, kind, category, 0, 0) + body


def descriptor(size=24472, addr=0x10000):
    return struct.pack('<BBHIQQII', 1, 9, 0, 0, 0, addr, 0, size)


def sample(offset):
    # Synthetic J604 shape, unrelated to any actual panel.
    prefix = bytes(214) + struct.pack('<3B7H', 4, 1, 2, 1, 2, 3, 4, 1, 1, 2)
    row = struct.pack('<6h', 1, 2, offset, 0, 0, 0)
    header = struct.pack('<4sII4sII', b'LCDA', 3 << 16, 6112, b'LACB', 1 << 16, 6109)
    return header + prefix + row * 2016 + bytes(1)


def prop(offset):
    return struct.pack('<I20s', 20, b'display-data-adcl') + sample(offset)


class TestV2(unittest.TestCase):
    def test_framings(self):
        for seq in range(256):
            raw = frame(descriptor(), seq=seq)
            reader = bytes(8) + raw
            qe = struct.pack('<4sI', b'IOP ', len(raw)) + reader
            x = decode(raw, 'frame')
            self.assertEqual(x['sequence'], seq)
            self.assertEqual(x['tx_bytes'], 24472)
            self.assertEqual(x, decode(qe, 'queue'))
            self.assertEqual(x, decode(reader, 'aura'))
            self.assertNotIn('adcl', x)
            self.assertNotIn('65536', json.dumps(x))
            self.assertNotIn('address', json.dumps(x))

    def test_separate_body(self):
        for offset in (0, -1):
            x = decode(frame(descriptor()), 'frame', companion=prop(offset))
            body = x['separate_tx_unverified_origin']
            self.assertEqual(body['adcl']['all_offsets_zero'], offset == 0)
            self.assertEqual(body['adcl']['zones'], 2016)
            self.assertEqual(body['adcl']['zones_with_offsets'], 2016 if offset else 0)
        other = decode(frame(descriptor()), 'frame', companion=bytes(24472))
        self.assertNotIn('adcl', other['separate_tx_unverified_origin'])
        self.assertNotIn('adcl', describe_body(prop(1)[:-1]))

    def test_inline(self):
        record = frame(struct.pack('<BBHI', 0, 9, 0, 64) + prop(0))
        x = decode(record, 'frame')
        self.assertEqual(x['inline_bytes'], 24472)
        self.assertTrue(x['adcl']['all_offsets_zero'])
        self.assertEqual(x['response_capacity'], 64)
        with self.assertRaises(ValueError):
            decode(record, 'frame', companion=prop(1))

    def test_report_and_response(self):
        self.assertEqual(decode(frame(b'', 0, kind=0x12), 'frame')['category'], 'report')
        reply = frame(struct.pack('<BBHI', 0, 9, 0, 1), 2)
        self.assertEqual(decode(reply, 'frame')['return_code'], 1)
        self.assertNotIn('adcl', decode(reply, 'frame'))

    def test_fail_closed(self):
        raw = frame(descriptor())
        for n in range(len(raw)):
            with self.assertRaises(ValueError):
                decode(raw[:n], 'frame')
        for data in (raw + bytes(1), frame(b''), frame(descriptor()[:-1]), frame(bytes(8), 3),
                     frame(descriptor(addr=0)), frame(descriptor(addr=(1<<64)-8)),
                     frame(descriptor(size=(1<<20)+1)), frame(bytes([3])+bytes(7))):
            with self.assertRaises(ValueError):
                decode(data, 'frame')
        with self.assertRaises(ValueError):
            decode(raw, 'frame', companion=prop(0)[:-1])
        for f in ('aura', 'queue'):
            with self.assertRaises(ValueError):
                decode(raw, f)


if __name__ == '__main__':
    unittest.main()
