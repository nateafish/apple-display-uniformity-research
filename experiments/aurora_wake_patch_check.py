"""Check Aurora's diagnostic patch in a copy. The C test is not a kernel build."""

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path("drivers/gpu/drm/apple")
DIGESTS = {
    "dcp-internal.h": "0e9a8c157d8217dd0897da8cb12205b160cde93e7c2c55a8510865930f697465",
    "dcp.c": "d217fc0292f7b99767b006702095ed4c3ad65411ad0d541dc69db382d75f0cd1",
    "iomfb.c": "f265fe1476b066a1532b383b33ba41b25a0309d0329394ecac8a0ae755f4b764",
    "iomfb_template.c": "1dd02b9b803babfba45ec2a7c3fc39b6758cd82b44f64e67a08b03d3240996dc",
}
PREAMBLE = r"""
typedef unsigned int u32;
typedef unsigned char u8;
typedef int atomic_t;
#define ATOMIC_INIT(x) (x)
#define atomic_inc_return(x) (++(*x))
#define DCP_IOMFB_BLOCK_PRC_CONFIG 5
struct dcp_iomfb_set_block_req { u8 bytes[4204]; };
struct apple_dcp { void *dev; int external; void *v27_methods; };
static int good_model=1, v27, bad, count, values[16];
static const char *events[16];
#define memcmp __builtin_memcmp
#define of_machine_is_compatible(model) (good_model && !__builtin_strcmp(model,"apple,j604"))
#define iomfb_v27_methods(name) (&v27)
static void capture(int n, const char *what, int val) {
    if (count >= 16 || n != count+1) {bad=1;return;}
    events[count]=what; values[count++]=val;
}
#define dev_info(dev,fmt,seq,event,val) capture(seq,event,val)
static u32 get_unaligned_le32(const void *p) {
    u32 x; __builtin_memcpy(&x,p,4);return x;
}
static unsigned long long get_unaligned_le64(const void *p) {
    unsigned long long x; __builtin_memcpy(&x,p,8);return x;
}
"""
MAIN = r"""
int main(void) {
    struct apple_dcp d = {&v27,0,&v27};
    u8 data[4204]={0};
    good_model=0; j604_note_command(&d,"A451",0,0);
    good_model=1; d.external=1; j604_note_command(&d,"A451",0,0);
    d.external=0; d.v27_methods=&bad; j604_note_command(&d,"A451",0,0);
    d.v27_methods=&v27; j604_note_command(&d,"A484",data,16);
    j604_note_command(&d,"A534",0,16);
    j604_note_command(&d,"A534",data,15);
    data[8]=5; j604_note_command(&d,"A119",data,4203);
    data[8]=47; j604_note_command(&d,"A119",data,4204);
    data[8]=3;
    for(int i=0;i<72;i++)j604_note_command(&d,"A119",data,4204);
    if(count || bad)return 1;
    j604_note_command(&d,"A451",0,0);
    j604_note_command(&d,"A534",data,16);
    j604_note_command(&d,"A550",data,4);
    data[8]=5; j604_note_command(&d,"A119",data,4204);
    data[0]=1; j604_note_command(&d,"A534",data,16);
    if(count!=5 || bad)return 2;
    const char *want[]={"tx-A451","tx-A534","tx-A550","tx-A119-config","tx-A534"};
    int vals[]={0,0,0,5,1};
    for(int i=0;i<count;i++)
        if(__builtin_strcmp(events[i],want[i])||values[i]!=vals[i])return 3;
    return 0;
}
"""


def test(source):
    patch = Path(__file__).with_name("aurora-j604-wake-observe.patch").resolve()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)

        def run(*args):
            subprocess.run(args, cwd=root, check=True)

        dest = root / ROOT
        dest.mkdir(parents=True)
        for name, digest in DIGESTS.items():
            data = (source / ROOT / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Check 10c4709 source for {name}")
            (dest / name).write_bytes(data)
        run("git", "apply", "--check", str(patch))
        run("git", "apply", str(patch))
        code = PREAMBLE
        for filename, func in (
            ("dcp.c", "void dcp_j604_wake_note("),
            ("iomfb.c", "static void j604_note_command("),
        ):
            text = (dest / filename).read_text()
            start = text.index(func)
            code += text[start : text.index("\n}", start) + 2] + "\n"
        (root / "test.c").write_text(code + MAIN)
        opts = ["clang", "-std=c11", "-Wall", "-Wextra", "-Werror"]
        run(*opts, "--target=aarch64-linux-gnu", "-ffreestanding", "-c", "test.c", "-o", "arm.o")
        run(*opts, "test.c", "-o", "mock")
        run(str(root / "mock"))
        run("git", "apply", "--reverse", str(patch))
        for name, digest in DIGESTS.items():
            if hashlib.sha256((dest / name).read_bytes()).hexdigest() != digest:
                raise ValueError("reverse apply differs")
        print("PASS: patch and reverse, AArch64 mock compile, native event filter tests")


if __name__ == "__main__":
    test(Path(sys.argv[1]))
