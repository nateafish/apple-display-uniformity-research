"""Read two public Apple restore ZIP members and compare J604 vendor calibration.

Standard-library only. No full IPSW downloads or local device access. Reject
non-range responses and bound memory/network consumption. No files are written.
"""
import collections
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import plistlib
import struct
import urllib.request
import zipfile

BUILDS = {
    "26C60": ("2026FallFCS/1952b6a6-a97f-474e-882d-26dd7e2b32a8/UniversalMac_27.3_26C60_Restore.ipsw", 25970289534),
    "26D5036g": ("2026WinterSeed/06090ef8-24f2-4eb8-8120-a45843c0d857/UniversalMac_27.4_26D5036g_Restore.ipsw", 27115472819),
}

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

def identify(build):
    member = "Firmware/displaycalibration/J604-dven.im4p"
    key = "Ap,DisplayVendorCalibration"
    with zipfile.ZipFile(PublicZip(*BUILDS[build])) as archive:
        manifest = plistlib.loads(archive.read("BuildManifest.plist"))
        if manifest["ProductBuildVersion"] != build:
            raise ValueError("Build mismatch")
        identities = manifest["BuildIdentities"]
        entries = [i["Manifest"][key] for i in identities if
                   i["Info"]["DeviceClass"].lower() == "j604ap" and key in i["Manifest"]]
        if not entries or any(e["Info"]["Path"] != member for e in entries):
            raise ValueError("J604 asset path mismatch")
        data = archive.read(member)
        digest = hashlib.sha384(data).digest()
        if any(e["Digest"] != digest for e in entries):
            raise ValueError("Public manifest and asset hash differ")
        if data[19:21] != b"\x04\x82" or int.from_bytes(data[21:23],"big") != len(data)-23:
            raise ValueError("Unexpected IM4P payload layout")
        payload = data[23:]
        def header(i):
            tag, _, words = struct.unpack_from("<4sII", payload, i)
            n = words*4
            if n < 12 or i+n > len(payload):
                raise ValueError("Invalid ADCL block length")
            return tag[::-1].decode(), n
        if header(0) != ("ADCL", len(payload)):
            raise ValueError("Unexpected ADCL layout")
        counts = collections.Counter()
        i = 12
        while i < len(payload):
            tag, n = header(i)
            counts[(tag,n)] += 1
            i += n
        same_boards = sorted({i["Info"]["DeviceClass"] for i in identities
                               if i["Manifest"].get(key,{}).get("Digest") == digest})
        return data, (build, len(payload), dict(counts), same_boards)

if __name__ == "__main__":
    with ThreadPoolExecutor(max_workers=2) as pool:
        (old, a), (new, b) = pool.map(identify, BUILDS)
    print(a)
    print(b)
    print("byte_identical", old == new)
