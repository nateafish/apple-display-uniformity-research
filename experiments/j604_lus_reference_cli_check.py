"""Offline J604 LUS CLI regression with synthetic rows. Standard library only."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from struct import pack
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import j604_lus_reference as ref


def synthetic_board():
    header = ref.pair.HEADER.pack(1, *range(10), *range(9), 0, 1, 2, 10, 9, 2, 4)
    blocks = []
    for group in ref.pair.GROUPS:
        blocks.append(ref.block(55, (group,), header))
        for key in ref.pair.keys(header, group):
            blocks.append(ref.block(54, key, pack("<II", 1, 10) + bytes(key) + bytes(26)))
    return dict(blocks=blocks)


class OptionalAfter(unittest.TestCase):
    def test_after_argument(self):
        board = synthetic_board()
        # Replace only public board decoding. Parse real arguments and local JSON files.
        with tempfile.TemporaryDirectory() as root, patch.object(ref, "reference", return_value=board):
            vendor, before, after = (Path(root) / name for name in ("board", "before", "after"))
            vendor.write_bytes(b"synthetic")
            with self.assertRaisesRegex(ref.Invalid, "null_after"):
                ref.evaluate(b"synthetic", board, None)
            for mode in ("by_key", "group_crc32"):
                opts = []
                data = board
                if mode == "group_crc32":
                    opts = ["--order", "zxy", "--seed", "ones", "--final-xor", "ones"]
                    data = ref.grouped(board, "zxy", "ones", "ones")
                before.write_text(json.dumps(data))

                def invoke(code, *args):
                    argv = ["reference", str(vendor), str(before), *args, *opts]
                    with patch.object(sys, "argv", argv), redirect_stdout(StringIO()) as out:
                        self.assertEqual(ref.main(), code, (mode, args))
                    return json.loads(out.getvalue())

                single = invoke(0)
                self.assertEqual(set(single), {"scope", "before", "all_match"})
                self.assertTrue(single["all_match"])
                self.assertEqual(invoke(2, ""), {"invalid": "empty_after_path"})
                self.assertEqual(invoke(2, str(before)), {"invalid": "same_file"})
                for value, error in (("null", "null_after"), ("", "input_file")):
                    after.write_text(value)
                    self.assertEqual(invoke(2, str(after)), {"invalid": error})

                after.write_text(before.read_text())
                both = invoke(0, str(after))
                self.assertEqual(set(both), set(single) | {"after", "between"})
                self.assertTrue(both["all_match"])
                changed = json.loads(before.read_text())
                if mode == "by_key":
                    changed["blocks"][-1]["data"] = changed["blocks"][-1]["data"][:-2] + "01"
                else:
                    group = changed["groups"][-1]
                    group["crc32"] = f"{int(group['crc32'], 16) ^ 1:08x}"
                after.write_text(json.dumps(changed))
                different = invoke(1, str(after))
                self.assertTrue(different["before"]["equal"])
                self.assertFalse(different["after"]["equal"])
                self.assertFalse(different["between"]["equal"])
                self.assertFalse(different["all_match"])


if __name__ == "__main__":
    unittest.main()
