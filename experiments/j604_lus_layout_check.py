"""Check the three ordinary A120 structures in a local Aurora source tree.

Compile declarations only for AArch64, with no Linux runtime or module build.
"""
import argparse
from pathlib import Path
import re
import subprocess

PREFIX = """
typedef unsigned char u8;
typedef unsigned int __le32;
typedef unsigned long long __le64;
#define __packed __attribute__((packed))
"""
EXPECTED = {
    "dcp_iomfb_block_args": (84, {"task": 0, "block_type": 8, "block_index": 12,
                                  "params": 16, "param_count": 80}),
    "dcp_iomfb_get_block_req": (92, {"args": 0, "data_size": 84}),
    "dcp_iomfb_get_block_resp": (4100, {"data": 0, "status": 4096}),
}


def declarations(internal, source):
    tokens = [PREFIX]
    size = re.findall(r"^#define\s+DCP_IOMFB_BLOCK_MAX_DATA\s+([0-9]+)U?\s*$",
                      internal, re.MULTILINE)
    if size != ["4096"]:
        raise ValueError("unknown response capacity")
    tokens.append("#define DCP_IOMFB_BLOCK_MAX_DATA 4096U")
    for name, (total, fields) in EXPECTED.items():
        blob = internal if name == "dcp_iomfb_block_args" else source
        matches = re.findall(r"^struct\s+"+name+r"\s*\{[^{}#]*\}\s*__packed\s*;",
                             blob, re.MULTILINE)
        if len(matches) != 1:
            raise ValueError("expected one packed declaration for "+name)
        tokens.append(matches[0])
        tokens.append(f'_Static_assert(sizeof(struct {name}) == {total}, "size");')
        for field, offset in fields.items():
            tokens.append(f'_Static_assert(__builtin_offsetof(struct {name}, {field})'
                          f' == {offset}, "{field}");')
    tokens.append('_Static_assert(sizeof(((struct dcp_iomfb_block_args *)0)->params[0])'
                  ' == 8, "parameter width");')
    return "\n".join(tokens)+"\n"


def verify(internal, source):
    units = declarations(internal, source)
    subprocess.run(["clang", "-target", "aarch64-linux-gnu", "-std=c11", "-ffreestanding",
                    "-fsyntax-only", "-nostdinc", "-Wall", "-Werror", "-x", "c", "-"],
                   input=units.encode(), capture_output=True, check=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path, help="Kernel source or drivers/gpu/drm/apple")
    path = cli.parse_args().source
    if (path/"drivers/gpu/drm/apple").is_dir():
        path = path/"drivers/gpu/drm/apple"
    try:
        verify((path/"dcp-internal.h").read_text(), (path/"iomfb.c").read_text())
    except (OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit("Unverified. Check source version, retained declarations and Clang.")
    print("PASS. Inner arguments 84, request 92, reply 4100, including all expected offsets.")
