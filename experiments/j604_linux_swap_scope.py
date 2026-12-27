#!/usr/bin/env python3
"""Offline aurora22 v27 swap tests, without any driver I/O, DCP calls or data files."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

if len(sys.argv) != 2:
    sys.exit("Supply the pinned drivers/gpu/drm/apple directory")
src = Path(sys.argv[1])
files = sorted(p for d in (src, src/'epic') for p in d.glob('*') if p.suffix in {'.c','.h','.inc'})
digest = hashlib.sha256(b''.join(str(p.relative_to(src)).encode()+b'\0'+hashlib.sha256(p.read_bytes()).digest() for p in files)).hexdigest()
if digest != 'e956d993b48a5b59b9fff24d39fedc54b9fc0e7ed7ec1e519fba0d5ebde14a2f':
    sys.exit(f'wrong source tree: {len(files)} {digest}')
print(f'checked {len(files)} files at aurora-silicon/linux de3d42b76e4f3aaf6b47159955504a79853859b9', flush=True)
def lines(name, first, last):
    return f'\n#line {first} "{name}"\n'+'\n'.join((src/name).read_text().splitlines()[first-1:last])+'\n'

if 'IOMFB_METHOD("A458", dcpep_swap_submit)' not in lines('iomfb_v27.c', 205, 205):
    sys.exit("unexpected 27.2 swap method")
c = r'''
#include <assert.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error little endian required
#endif
#include <stdio.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include <stdint.h>
#undef static_assert
#define static_assert(x) _Static_assert((x),#x)
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32;
typedef uint64_t u64,__le64,dma_addr_t; typedef int64_t s64,ktime_t;
#define __packed __attribute__((packed))
#define CONCAT_IMPL(a,b) a##b
#define CONCATENATE(a,b) CONCAT_IMPL(a,b)
#define GENMASK_ULL(h,l) (((~0ULL)>>(63-(h)))&(~0ULL << (l)))
#define BIT(i) (1u<<(i))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define max_t(t,a,b) ((t)(a)>(t)(b)?(t)(a):(t)(b))
#define DIV_ROUND_UP(a,b) (((a)+(b)-1)/(b))
#define U32_MAX UINT32_MAX
#define div_u64(a,b) ((a)/(b))
#define div64_u64(a,b) ((a)/(b))
#define min(a,b) ((a)<(b)?(a):(b))
#define min_t(t,a,b) min((t)(a),(t)(b))
#define clamp(a,b,c) min(max_t(u32,a,b),c)
#define clamp_t(t,a,b,c) min_t(t,max_t(t,a,b),c)
#define mul_u64_u64_shr(a,b,s) ((u64)(((__uint128_t)(a)*(b))>>(s)))
#define VISIBLE_IF_KUNIT static
#define ktime_get() 100000
#define ktime_us_delta(a,b) ((a)-(b))
#define mod_delayed_work(...) assert(0 && "unexpected workqueue")
'''
for spec in [
    ('version_utils.h',10,37), ('iomfb.h',93,93), ('iomfb_plane.h',14,14),
    ('iomfb_plane.h',130,216), ('iomfb_h17p.h',9,10), ('iomfb_template.h',20,221),
    ('iomfb_h17p.h',14,17), ('iomfb_v27.h',11,134), ('iomfb_v27.c',17,50),
    ('dcp_backlight.h',17,17), ('dcp-edr.h',18,160),
]:
    c += lines(*spec)
c += r'''
typedef struct dcp_swap_submit_req_v27 frame;
typedef struct dcp_swap_submit_req_h17p input;
struct iomfb_transaction {int dummy;};
enum { DCP_FIRMWARE_V_27_0 = 27 };
struct apple_dcp {
    bool use_timestamps, vrr_enabled;
    u64 swap_submit_timestamp;
    u32 v27_blm_hz, boot_rate, fw_compat;
    bool main_display, edr_restart, edr_wind_down, edr_ramping, v27_blm_edr;
    bool output_edr, edr_sent, edr_bl_off;
    u32 edr_hm, edr_sdr;
    ktime_t edr_step;
    struct {u32 peak_nits,edr_ceiling; bool has_mini_led;} panel;
    frame present_v27;
};
static u64 iomfb_v27_swap_time(void) {return 1234;}
'''
for spec in [
    ('dcp-internal.h',2659,2665), ('iomfb.c',1627,1660), ('iomfb.c',1675,1680),
    ('iomfb.c',2182,2204), ('iomfb_template.c',519,625),
]:
    c += lines(*spec)
# Extract only the initialisation of the non-A407 request, no send.
c += '''
static void replay(struct apple_dcp *dcp, const struct iomfb_v27_idle_tx *tx, u32 swap_id) {
''' + lines('iomfb.c',2228,2237) + '''
}
static void update(u32 level, u8 *brightness_update, u64 *brightness_nits) {
    struct {u32 nits_q16;} present = {level};
''' + lines('iomfb.c',9011,9012) + '''
}
static void sdr(struct apple_dcp *dcp, input *request, u32 level) {
    u8 brightness_update = 0;
    u64 brightness_nits = 0;
    update(level, &brightness_update, &brightness_nits);
''' + lines('iomfb_template.c',679,681) + r'''
}
#line 1 "local_test"
static u64 bits(double x) {u64 b; memcpy(&b,&x,sizeof b); return b;}
int main(void) {
    struct apple_dcp d = {.use_timestamps=true, .fw_compat=DCP_FIRMWARE_V_27_0,
                          .main_display=true, .panel.has_mini_led=true};
    input a = {0};
    a.swap.src_rect[0]=(struct dcp_rect){1,2,640,360};
    a.swap.dst_rect[0]=(struct dcp_rect){3,4,640,360};
    a.surf[0].base.width=640; a.surf[0].base.height=360;
    a.surf[0].base.stride=2560; a.surf_iova[0]=123456;
    frame ref, out;
    assert(sizeof(out)==4084);
    memset(&ref,0xa5,sizeof ref);
    iomfb_serialize_present_v27(&ref,&a);
    input b=a;
    b.swap.bl_value=123; b.swap.bl_unk=456; b.swap.bl_power=64; b.swap.flags1=1;
    iomfb_serialize_present_v27(&out,&b);
    assert(!memcmp(&ref,&out,sizeof out));
    b=a; b.swap.dst_rect[0].x=99; b.surf[0].base.width=800; b.surf_iova[0]=987654;
    iomfb_serialize_present_v27(&out,&b);
    assert(memcmp(&ref,&out,sizeof out));
    assert(out.swap.dst_rect[0].x==99 && out.surf[0].base.width==800 && out.surf_iova[0]==987654);
    out.swap.dst_rect[0].x=3; out.surf[0].base.width=640; out.surf_iova[0]=123456;
    assert(!memcmp(&ref,&out,sizeof out));
    printf("%zu-byte v27 request: geometry, surface, IOVA pass; legacy backlight fields ignored\n",sizeof out);
    for(u32 n=0;n<=1000;n++){
        sdr(&d,&a,n*DCP_BL_NIT);
        out=ref; out.swap.brightness_update=1; out.swap.brightness_nits=bits((double)n);
        assert(!memcmp(&d.present_v27,&out,sizeof out));
    }
    puts("1001 synthetic SDR field encodings: only update and nits");
    d.output_edr=true; d.panel.peak_nits=1000; d.panel.edr_ceiling=2000;
    d.edr_hm=2000; d.edr_sdr=200*DCP_BL_NIT;
    sdr(&d,&a,d.edr_sdr);
    dcp_edr_prepare_v27(&d,&d.present_v27.swap,true,d.edr_sdr);
    out=ref; out.swap.brightness_update=1; out.swap.brightness_nits=bits(400);
    out.swap.bl_flags[1]=out.swap.bl_flags[2]=out.swap.bl_flags[4]=1;
    out.swap.bl_limit=bits(520); out.swap.edr_scale=bits(0.5); out.swap.edr_headroom=bits(2);
    assert(!memcmp(&d.present_v27,&out,sizeof out)); assert(d.v27_blm_edr);
    puts("synthetic steady EDR case: nits=400, limit=520, scale=0.5, headroom=2 and flags only");
    d.v27_blm_edr=false; d.output_edr=false;
    assert(dcp_v27_blm_settle_supported(&d));
    d.panel.has_mini_led=false; assert(!dcp_v27_blm_settle_supported(&d));
    d.panel.has_mini_led=true; d.main_display=false; assert(!dcp_v27_blm_settle_supported(&d));
    d.main_display=true; d.fw_compat=26; assert(!dcp_v27_blm_settle_supported(&d));
    d.fw_compat=DCP_FIRMWARE_V_27_0;
    assert(iomfb_v27_blm_step_ms(&d)==17);
    d.boot_rate=60; assert(iomfb_v27_blm_step_ms(&d)==17);
    d.v27_blm_hz=120; assert(iomfb_v27_blm_step_ms(&d)==9);
    struct iomfb_v27_idle_tx tx={.blm_settle=true,.surf=a.surf[0].base,
        .src_rect=a.swap.src_rect[0],.dst_rect=a.swap.dst_rect[0],.dma_addr=a.surf_iova[0]};
    out=(frame){0};
    memset(out.surf_null+1,1,sizeof out.surf_null-1);
    out.unknown_pointer_null=out.unknown_output_null=1;
    out.swap.swap_enabled=out.swap.swap_completed=1;
    out.swap.src_rect[0]=tx.src_rect; out.swap.dst_rect[0]=tx.dst_rect;
    out.surf[0].base=tx.surf; out.surf_iova[0]=tx.dma_addr;
    assert(DCP_V27_PCC_STABILITY_THRESHOLD==9);
    for(u32 i=1;i<=DCP_V27_PCC_STABILITY_THRESHOLD;i++){
        replay(&d,&tx,i);
        out.swap.swap_id=i;
        out.swap.timestamp[0]=out.swap.timestamp[1]=out.swap.timestamp[6]=1234;
        assert(!memcmp(&d.present_v27,&out,sizeof out));
    }
    tx.blm_settle=false; replay(&d,&tx,9);
    memset(out.swap.timestamp,0,sizeof out.swap.timestamp);
    out.swap.surf_ids[0]=2; out.swap.swap_intent=8;
    assert(!memcmp(&d.present_v27,&out,sizeof out));
    puts("9 synthetic BLM request IDs: same surface, rectangles and IOVA, no brightness block; idle path selects surface ID 2, intent 8");
}
'''
with tempfile.TemporaryDirectory() as tempdir:
    exe = Path(tempdir) / "swap"
    subprocess.run(['clang','-std=gnu11','-Wall','-Werror','-Wno-unused-function','-x','c','-','-o',str(exe)], input=c, text=True,check=True)
    subprocess.run([str(exe)],check=True)
