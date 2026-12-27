"""aurora22 de3d42b, offline, no IPC. Source root is drivers/gpu/drm/apple."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    sys.exit("Supply the pinned drivers/gpu/drm/apple directory")
src = Path(sys.argv[1])
files = sorted(f for d in (src, src/'epic') for f in d.glob('*') if f.suffix in {'.c', '.h', '.inc'})
digest = hashlib.sha256(b''.join(str(p.relative_to(src)).encode() + b'\0' +
                        hashlib.sha256(p.read_bytes()).digest() for p in files)).hexdigest()
if digest != 'e956d993b48a5b59b9fff24d39fedc54b9fc0e7ed7ec1e519fba0d5ebde14a2f':
    sys.exit('source set differs from pinned aurora22')


def lines(name, first, last):
    return '\n'.join((src/name).read_text().splitlines()[first-1:last]) + '\n'


refs = [(p.name, i) for p in files for i, s in enumerate(p.read_text().splitlines(),1)
        if 'dcpep_v27_set_block_a119' in s and '.tag[' not in s and 'IOMFB_METHOD(' not in s and p.suffix=='.c']
if refs != [('iomfb.c',6362), ('iomfb.c',6377), ('iomfb.c',6436),
            ('iomfb_template.c',6336), ('iomfb_template.c',6361)]:
    sys.exit('unexpected direct method references')
if any("a491" in p.read_text().lower() for p in files):
    sys.exit("unexpected A491 name")
# Check the two original upload paths without executing any IPC code.
for name, line, part in (
        ("iomfb_v27.c", 203, 'IOMFB_METHOD("A451", dcpep_start_signal)'),
        ("iomfb_v27.c", 266, 'IOMFB_METHOD("A119", dcpep_v27_set_block_a119)'),
        ("iomfb_template.c", 6378, "if (dcp_start_prc_cal_begin(dcp))"),
        ("iomfb_template.c", 6362, "dcp_start_prc_cal_cb, NULL"),
        ("iomfb_template.c", 6333, "dcp->prc_start_idx < cal->nr_luts"),
        ("iomfb_template.c", 6338, "dcp_start_prc_cal_cb, NULL"),
        ("iomfb_template.c", 6347, "dcp_start_signal(dcp, false, dcp_started, NULL)"),
        ("iomfb_template.c", 3080, "!READ_ONCE(dcp->prc_cal_uploaded)"),
        ("iomfb_template.c", 3081, "dcp_v27_upload_prc_cal(dcp)"),
        ("iomfb.c", 6413, "dcp_v27_upload_prc_cal_locked(dcp, false)"),
        ("iomfb.c", 6365, "if (!ret && status)"),
        ("iomfb.c", 6380, "if (!ret && status)")):
    if part not in lines(name, line, line):
        sys.exit("unexpected startup or synchronous PRC path")
print("27.2 PRC: startup callbacks before A451 on success, separate conditional power-on upload.")
print('v27 A119 direct uses excluding guards, tables and enum:', refs, flush=True)
prefix = r"""
#include <assert.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error little endian required
#endif
typedef uint8_t u8;
typedef uint16_t __le16;
typedef uint32_t u32, __le32;
typedef uint64_t u64, __le64;
#undef static_assert
#define static_assert(x) _Static_assert((x), #x)
#define __packed __attribute__((packed))
#define cpu_to_le32(x) ((uint32_t)(x))
#define cpu_to_le64(x) ((uint64_t)(x))
"""
# Only the two PRC fill functions and the curve argument helper, never a sender.
code = prefix + lines('dcp-internal.h',2598,2617) + lines('dcp-prc-cal.h',7,55)
code += lines('dcp-prc-cal.c',398,423)+lines('iomfb.c',6088,6090)+lines('iomfb.c',6416,6422)
code += r"""
typedef struct dcp_iomfb_set_block_req req;
int main(void) {
    req r;
    assert(sizeof(r)==4204 && sizeof(r.args)==84 && offsetof(req,data)==84);
    assert(sizeof(r.data)==4096 && offsetof(req,data_size)==4180);
    assert(offsetof(req,reserved)==4188 && sizeof(r.reserved)==16);
    struct dcp_prc_cal *c=calloc(1,sizeof(*c)+72*sizeof(c->luts[0]));
    assert(c);
    c->nr_luts=72;
    memset(&c->config,0x55,sizeof(c->config));
    for (unsigned int i=0; i<=72; ++i) {
        memset(&r,0xa5,sizeof(r));
        if (!i) dcp_prc_cal_fill_config_req(c,&r);
        else {
            memset(&c->luts[i-1].wire,(int)i,sizeof(c->luts[0].wire));
            dcp_prc_cal_fill_lut_req(c,i-1,&r);
        }
        assert(r.args.task==0 && r.args.block_index==0);
        assert(r.args.block_type==(i?3:5) && r.data_size==(i?1548:308));
        for(size_t j=0;j<sizeof(r.data);j++)
            assert(r.data[j]==(j<r.data_size?(i?i:0x55):0));
        for(size_t j=0;j<sizeof(r.reserved);j++) assert(!r.reserved[j]);
    }
    memset(&r,0,sizeof r);
    dcp_layer0_curve_args(&r.args,7);
    assert(r.args.block_type==52 && r.args.param_count==4 && DCP_IOMFB_COLOR_CURVE_SIZE==656);
    free(c);
    puts("PASS ABI: 84 + 4096 + 8 + 16 = 4204. PRC 1x5, 72x3: task, padding, tail all zero. Curve: 52.");
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / 'shape'
    subprocess.run(['clang','-Wall','-Werror','-std=gnu11','-x','c','-','-o',str(exe)],input=code.encode(),check=True)
    subprocess.run([str(exe)],check=True)
