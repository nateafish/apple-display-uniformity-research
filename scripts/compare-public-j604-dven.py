"""Read public Apple restore ZIP members and compare J604 vendor calibration.

Standard-library only. No full IPSW downloads or local device access. Reject
non-range responses and bound memory/network consumption. No files are written.
"""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import plistlib
import struct
import urllib.request
import zipfile

BUILDS = {
    "26C60": ("2026FallFCS/1952b6a6-a97f-474e-882d-26dd7e2b32a8/UniversalMac_27.3_26C60_Restore.ipsw", 25970289534),
    "26D5036g": ("2026WinterSeed/06090ef8-24f2-4eb8-8120-a45843c0d857/UniversalMac_27.4_26D5036g_Restore.ipsw", 27115472819),
}
BOARD_BUILD = ("2026SummerFCS/fullrestores/140-75212/A2A24B94-1FC1-45A3-93F7-C51B02AF1F4D/UniversalMac_26.6.2_25G83_Restore.ipsw", 19772231540)
COMPONENT = "Ap,DisplayVendorCalibration"
DIRECTORY = "Firmware/displaycalibration/"

class PublicZip(io.RawIOBase):
    def __init__(self, path, size):
        self.url = "https://updates.cdn-apple.com/" + path
        self.size = size
        self.offset = 0
        self.cache = {}

    def tell(self):
        return self.offset

    def seek(self, amount, whence=0):
        offset = [0, self.offset, self.size][whence] + amount
        if offset < 0:
            raise ValueError("negative offset")
        self.offset = offset
        return offset

    def read(self, n=-1):
        stop = min(self.size, self.offset+n) if n >= 0 else self.size
        if stop-self.offset > 2_000_000:
            raise ValueError("Oversized ZIP read")
        result = bytearray()
        while self.offset < stop:
            lo = self.offset // 262144 * 262144
            hi = min(self.size, lo+262144)-1
            if lo not in self.cache:
                if len(self.cache) > 18:
                    raise ValueError("Download budget exceeded")
                req = urllib.request.Request(self.url, headers={
                    "Range": f"bytes={lo}-{hi}", "Accept-Encoding": "identity"})
                with urllib.request.urlopen(req, timeout=25) as resp:
                    if (resp.status, resp.headers.get("Content-Range")) != (
                            206, f"bytes {lo}-{hi}/{self.size}"):
                        raise ValueError("Not the expected HTTP range")
                    block = resp.read(hi-lo+2)
                    if len(block) != hi-lo+1:
                        raise ValueError("Range length mismatch")
                    self.cache[lo] = block
            end = min(stop, hi+1)
            result.extend(self.cache[lo][self.offset-lo:end-lo])
            self.offset = end
        return bytes(result)

def identities_for(archive, build):
    manifest = plistlib.loads(archive.read("BuildManifest.plist"))
    if manifest["ProductBuildVersion"] != build:
        raise ValueError("Build mismatch")
    return manifest["BuildIdentities"]


def read_member(archive, identities, board):
    member = DIRECTORY + board + "-dven.im4p"
    entries = [identity["Manifest"][COMPONENT] for identity in identities
               if identity["Info"]["DeviceClass"].lower() == board.lower() + "ap"
               and COMPONENT in identity["Manifest"]]
    if not entries or any(entry["Info"]["Path"] != member for entry in entries):
        raise ValueError(f"{board} asset path mismatch")
    data = archive.read(member)
    digest = hashlib.sha384(data).digest()
    if any(entry["Digest"] != digest for entry in entries):
        raise ValueError(f"{board} public manifest and asset hash differ")
    return data, digest


def blocks(data):
    if data[19:21] != b"\x04\x82" or int.from_bytes(data[21:23], "big") != len(data) - 23:
        raise ValueError("Unexpected IM4P payload layout")
    payload = data[23:]

    def header(i):
        tag, _, words = struct.unpack_from("<4sII", payload, i)
        size = words * 4
        if size < 12 or i + size > len(payload):
            raise ValueError("Invalid ADCL block length")
        return tag[::-1].decode(), size

    if header(0) != ("ADCL", len(payload)):
        raise ValueError("Unexpected ADCL layout")
    counts = collections.Counter()
    i = 12
    while i < len(payload):
        tag, size = header(i)
        counts[(tag, size)] += 1
        i += size
    return len(payload), counts


def identify(build):
    with zipfile.ZipFile(PublicZip(*BUILDS[build])) as archive:
        identities = identities_for(archive, build)
        data, digest = read_member(archive, identities, "J604")
        length, counts = blocks(data)
        same_boards = sorted({i["Info"]["DeviceClass"] for i in identities
                              if i["Manifest"].get(COMPONENT, {}).get("Digest") == digest})
        return data, (build, length, dict(counts), same_boards)


def board_variants():
    with zipfile.ZipFile(PublicZip(*BOARD_BUILD)) as archive:
        identities = identities_for(archive, "25G83")
        declared = {i["Info"]["DeviceClass"].lower() for i in identities if COMPONENT in i["Manifest"]}
        members = sorted(name for name in archive.namelist()
                         if name.startswith(DIRECTORY) and "j604" in name.lower())
        by_board = {}
        for board in ("J604", "J614s", "J614c", "J616s", "J616c"):
            data, _ = read_member(archive, identities, board)
            if blocks(data) != (13960, {("BLAH", 316): 1, ("BLSP", 52): 260, ("BLTS", 112): 1}):
                raise ValueError(f"Unexpected calibration blocks for {board}")
            by_board[board] = data
        same_j604 = by_board["J604"] == by_board["J614s"] == by_board["J614c"]
        same_j616 = by_board["J616s"] == by_board["J616c"] != by_board["J604"]
        if not (same_j604 and same_j616 and members == [DIRECTORY + "J604-dven.im4p"]):
            raise ValueError("Board variant comparison differs")
        return {
            "J604_group": ["J604", "J614s", "J614c"],
            "J616_group": ["J616s", "J616c"],
            "declaring_board_classes": len(declared),
        }

if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--board-variants", action="store_true", help="compare boards in 25G83")
    if cli.parse_args().board_variants:
        print(json.dumps(board_variants()))
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            (old, a), (new, b) = pool.map(identify, BUILDS)
        print(a)
        print(b)
        print("byte_identical", old == new)
