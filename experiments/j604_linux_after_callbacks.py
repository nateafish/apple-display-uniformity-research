#!/usr/bin/env python3
"""Offline aurora22 callback checks. Synthetic C fixtures only, no device or transport."""
import hashlib
from pathlib import Path
import re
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

def parts(*spans):
    return ''.join(lines(*s) for s in spans)

# The callback table is used only as metadata, no indirect invocation.
handlers = dict(re.findall(r'\[(\d+)\] = (\w+),', lines("iomfb_v27.c",1057,1154)))
c = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#if __BYTE_ORDER__ != __ORDER_LITTLE_ENDIAN__
#error little endian required
#endif
#undef static_assert
#define static_assert(x) _Static_assert((x),#x)
typedef uint8_t u8; typedef uint16_t u16; typedef uint32_t u32,__le32;
typedef uint64_t u64,__le64,dma_addr_t; typedef int64_t s64,ktime_t;
#define __packed __attribute__((packed))
#define __maybe_unused __attribute__((unused))
#define CONCAT_IMPL(a,b) a##b
#define CONCATENATE(a,b) CONCAT_IMPL(a,b)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define cpu_to_le32(x) (x)
static u32 get_unaligned_le32(const void *p) {u32 x; memcpy(&x,p,sizeof x);return x;}
static u64 get_unaligned_le64(const void *p) {u64 x; memcpy(&x,p,sizeof x);return x;}
#define get_unaligned(p) get_unaligned_le32(p)
static void put_unaligned_le32(u32 x,void *p) {memcpy(p,&x,sizeof x);}
#define KTIME_MIN INT64_MIN
#define NSEC_PER_SEC 1000000000ULL
#define ktime_to_ns(x) (x)
#define ktime_sub(a,b) ((a)-(b))
#define ktime_sub_ns(a,b) ((a)-(b))
#define ktime_add_ns(a,b) ((a)+(b))
#define mul_u64_u64_div_u64(a,b,c) ((u64)((__uint128_t)(a)*(b)/(c)))
#define mul_u64_u32_div mul_u64_u64_div_u64
#define spin_lock_irqsave(x,f) ((f)=0)
#define spin_unlock_irqrestore(x,f) ((void)(f))
#define trace_iomfb_callback(...) ((void)0)
#define trace_iomfb_swap_complete_intent_gated(d,id,w,h) do{(d)->width=(w);(d)->height=(h);(d)->intent_id=(id);}while(0)
#define dev_dbg(...) ((void)0)
#define kref_put(...) ((void)0)
struct kref {int unused;};
struct completion {unsigned count;};
static void complete(struct completion *event) {event->count++;}
struct iomfb_transaction {bool completed,shown,backlight_reserved; struct {u64 sequence;} backlight;};
struct dcp_wait_cookie {struct completion done; u32 status;};
enum { DCP_FIRMWARE_V_27_0=27, DCP_IOMFB_METHODS_H17G=1 };
'''
c += parts(('version_utils.h',10,37),('iomfb_v27.c',603,604),
           ('iomfb.h',75,79),('iomfb.h',149,248),('iomfb.h',270,270),
           ('iomfb.h',285,285),('iomfb.h',395,398),('iomfb.h',416,422),
           ('iomfb_v27.c',121,185),('iomfb_v27.c',196,268),('iomfb_v27.c',470,506),
           ('iomfb_v27.h',174,176),('iomfb_template.h',274,299),
           ('iomfb_template.h',330,369),('iomfb_template.c',387,387),
           ('iomfb_template.c',448,448),('iomfb_template.c',845,848),
           ('iomfb_v27.c',105,109),('iomfb_v27.c',112,115),
           ('iomfb_h17p.h',24,162),('dcp-internal.h',887,909),
           ('dcp_backlight.h',37,47),('dcp_backlight.h',143,183),
           ('dcp_backlight.h',523,530),('iomfb.c',1286,1295))
c += 'static const char *cb_handlers[IOMFB_MAX_CB] = {\n' + ''.join(
    f'[{tag}]="{name}",\n' for tag,name in handlers.items()) + '};\n'
c += lines('iomfb_v27.c',1156,1257)
c += r'''
struct resource {u64 start, size;};
struct apple_dcp_hw_data {
    int iomfb_method_profile, firmware_dma_bits, num_dptx_ports, firmware_compat;
    bool adopt_live_session, s2r, s2r_no_secure_port, afk_name_fallback, v27_idle_cache, map_reg_dart;
};
enum {DCP_MAX_MAPPINGS=4};
struct apple_dcp {
    struct apple_dcp_hw_data hw;
    struct resource *disp_registers[2];
    u32 nr_disp_registers;
    u64 disp_firmware_base[2], map_reg_dva[2];
    unsigned memdesc_map;
    struct {void *buf;} memdesc[DCP_MAX_MAPPINGS];
    struct {bool update;} brightness;
    struct {struct dcp_backlight_state state; bool resent; unsigned long resent_at;} backlight;
    u32 fw_compat, a031_step, width, height, intent_id;
    bool pipe_enabled_h17p, main_display, pipe_off;
    bool v27_idle_registered,v27_idle_submitting,v27_idle_closed,v27_idle_dma_pinned;
    u32 v27_idle_fences,v27_idle_release_seq,v27_idle_state,v27_idle_mem_total;
    u8 v27_idle_uses_host; u64 v27_idle_replays;
    bool edr_bl_off, output_edr, edr_restart, edr_ramping;
};
static unsigned long jiffies;
#define HZ 1000
#define time_after(a,b) ((long)((b)-(a))<0)
static unsigned bl_jobs, edr_jobs, retries, dart_calls, dart_on, bl_accepted;
#define dcp_has_panel(d) ((d)->main_display)
#define dcp_backlight_active(d) ((d)->backlight.state.ready)
#define schedule_work(...) (++bl_jobs)
#define mod_delayed_work(...) (++edr_jobs)
#define iomfb_v27_idle_cache_retry(...) (++retries)
#define dcp_s2r_dart_power(d,on) do{dart_calls++;dart_on=(on);}while(0)
#define dcp_backlight_complete(d,s,accepted) (bl_accepted+=(accepted))
'''
c += parts(('iomfb_internal.h',67,100),('iomfb_template.c',1042,1045),('iomfb_template.c',4121,4121),
           ('iomfb_template.c',2908,2922),('iomfb_template.c',3142,3153),
           ('iomfb.c',1310,1326),('iomfb_v27.c',699,708),('iomfb_v27.c',740,749),
           ('iomfb_v27.c',973,1055),('dcp_backlight.c',701,717),
           ('iomfb_template.c',2043,2076),('iomfb_template.c',4182,4183),
           ('iomfb_template.c',2546,2571),('iomfb_template.c',4010,4016),
           ('iomfb_template.c',1199,1255),('iomfb_template.c',457,460))
# Keep the T8132 profile, callback bodies and wire layout from the pinned
# driver. All tokens are made-up integers. No resources or DMA are mapped.
c += parts(('dcp.c',11537,11546),('iomfb_template.h',371,394),('iomfb.h',335,350))
c += r'''
#define dev_warn(...) ((void)0)
#define WARN_ON(x) (x)
#define DMA_MAPPING_ERROR UINT64_MAX
#define resource_size(r) ((r)->size)
#define cpu_to_le64(x) (x)
#define le64_to_cpu(x) (x)
#define le32_to_cpu(x) (x)
#define ALIGN(x,y) (((x)+(y)-1)&~((u64)(y)-1))
#define SZ_16K 16384
#define PAGE_SIZE SZ_16K
#define is_power_of_2(v) ((v)&&!((v)&((v)-1)))
#define test_bit(i,mask) (((mask)>>(i))&1)
static unsigned dart_maps,requests,reads,writes;
#define dma_wmb() (++writes)
#define dma_rmb() (++reads)
static dma_addr_t dcpep_map_reg_dva(struct apple_dcp *d,u32 i,struct resource *r){
    ++dart_maps;
    return 700+i;
}
static struct dcp_allocate_buffer_resp dcpep_cb_allocate_buffer(
        struct apple_dcp *d, struct dcp_allocate_buffer_req *r){
    ++requests;
    return (struct dcp_allocate_buffer_resp){.mem_desc_id=1,.dva=900,.dva_size=r->size};
}
'''
c += parts(('iomfb_template.c',1969,2025),('iomfb_v27.c',797,865))
c += r'''
static void resources(void){
    struct apple_dcp d={.hw=apple_dcp_hw_t8132_v27,.nr_disp_registers=2};
    struct resource tokens[2]={{101,1000},{102,2000}};
    d.fw_compat=d.hw.firmware_compat;
    assert(!d.hw.map_reg_dart && d.fw_compat==DCP_FIRMWARE_V_27_0);
    assert(!strcmp(cb_handlers[411],"trampoline_map_reg"));
    assert(!strcmp(cb_handlers[451],"trampoline_allocate_buffer_v27"));
    assert(!strcmp(cb_handlers[452],"trampoline_buffer_lifecycle_v27"));
    assert(!strcmp(cb_handlers[453],"trampoline_buffer_lifecycle_v27"));
    assert(sizeof(struct dcp_map_reg_req_h17p)==16 && sizeof(struct dcp_map_reg_resp_h17p)==28);
    for(u32 i=0;i<2;i++){
        d.disp_registers[i]=tokens+i;
        for(unsigned alt=0;alt<2;alt++) for(unsigned fill=0;fill<2;fill++){
            u64 base=tokens[i].start+alt*100;
            d.disp_firmware_base[i]=base;
            struct dcp_map_reg_req_h17p q;
            memset(&q,fill?0xff:0,sizeof q);
            q.index=i;
            struct dcp_map_reg_resp_h17p a=dcpep_cb_map_reg(&d,&q);
            assert(!a.ret&&a.addr==base&&a.dva==base&&a.length==tokens[i].size);
        }
    }
    assert(!dart_maps&&!requests&&!writes&&!reads);
    // An alternate profile exercises the mock DART path only as a control.
    struct dcp_map_reg_req_h17p q={0};
    d.hw.map_reg_dart=true;
    for(unsigned n=0;n<2;n++){
        struct dcp_map_reg_resp_h17p a=dcpep_cb_map_reg(&d,&q);
        assert(!a.ret&&a.addr==201&&a.dva==700&&dart_maps==1);
    }
    d.hw=apple_dcp_hw_t8132_v27;
    puts("D411: 8 T8132 replies with address, length, equal DVA and no allocation. Alternate profile cached one mock mapping.");
    u8 sample[32],copy[32];
    memset(sample,0xa5,sizeof sample);
    memcpy(copy,sample,sizeof copy);
    for(unsigned i=0;i<4;i++){
        struct dcp_allocate_buffer_req_v27 req={.size=24192,.alignment=SZ_16K,
            .dva_null=i&1,.capacity_null=(i>>1)&1};
        struct dcp_allocate_buffer_resp_v27 res={0};
        assert(trampoline_allocate_buffer_v27(&d,451,&res,&req));
        assert(res.mem_desc_id==1&&res.dva==(i&1?0:900)&&res.capacity==(i&2?0:32768));
    }
    assert(requests==4);
    d.memdesc_map=1u<<1;
    d.memdesc[1].buf=sample;
    for(unsigned i=0;i<2;i++){
        struct dcp_buffer_lifecycle_req_v27 req={.mem_desc_id=1,.options=i?UINT32_MAX:0};
        u32 out=99;
        assert(trampoline_buffer_lifecycle_v27(&d,452,&out,&req));
        assert(!out&&writes==i+1&&reads==i);
        out=99;
        assert(trampoline_buffer_lifecycle_v27(&d,453,&out,&req));
        assert(!out&&writes==i+1&&reads==i+1);
    }
    assert(!memcmp(copy,sample,sizeof sample));
    puts("D451: 4 synthetic allocation replies. D452/D453: ordering calls only, no payload transfer.");
}
'''
# Stop at the driver's local bookkeeping. No queue or transport.
c += '''
static struct dcp_pipe_cfg_031 clients(struct apple_dcp *dcp,int notify_clients_form) {
''' + lines('iomfb_template.c',6188,6217) + '''
    return cfg;
}
static bool shown_from_completion(struct dc_swap_complete_resp_h17p *resp) {
''' + lines('iomfb_template.c',1349,1353) + '''
    return shown;
}
static void record_completion(struct iomfb_transaction *transaction,bool shown) {
''' + lines('iomfb.c',9144,9150) + r'''
    }
}
#line 1 "synthetic_callbacks"
static void power(void) {
    char tag[4];
    assert(iomfb_v27_tag(dcp_methods_27_2,"A484",tag)==0 && !memcmp(tag,"A534",4));
    assert(!memcmp(dcp_methods_27_2[dcpep_pipe_cfg_031].tag,"A033",4));
    assert(sizeof(struct dcp_set_power_state_req_h17p)==16);
    assert(sizeof(struct dcp_set_power_state_resp)==8);
    for(unsigned first=0;first<2;first++) for(unsigned ret=0;ret<2;ret++){
        struct apple_dcp d={0};
        struct dcp_set_power_state_resp response={.unkint=first,.ret=ret};
        struct dcp_wait_cookie w={0};
        dcp_on_final(&d,&response,&w);
        assert(w.done.count==1 && d.pipe_enabled_h17p==(first==1&&!ret));
        complete_set_powerstate(&d,&response,&w);
        assert(w.done.count==2 && w.status==ret);
        for(unsigned flags=0;flags<2;flags++){
            struct iomfb_v27_sleep_rpc rpc={.power_state=1,.output=8,.flags_form=flags};
            iomfb_v27_sleep_done(&d,&response,&rpc);
            assert(rpc.done.count==1 && rpc.status==(ret?ret:(!flags&&!first?~0U:0)));
        }
    }
    struct apple_dcp d={0};
    for(u32 i=0;i<2;i++){
        struct {struct dcp_packet_header header; u32 value;} pkt={.header.in_len=4,.value=i};
        u32 answer=99;
        assert(trampoline_dart_power_v27(&d,572,&answer,&pkt.value));
        assert(dart_calls==i+1 && dart_on==i && !answer);
    }
    puts("A534: 16/8 bytes, both power reply handlers and conditional status checks pass. D572: 0 and 1 forwarded to recorder, zero reply.");
}
static void notices(void) {
    struct apple_dcp d={0};
    for(unsigned f=0;f<3;f++) for(unsigned n=0;n<(f==2?14:9);n++){
        d.a031_step=n;
        struct dcp_pipe_cfg_031 got=clients(&d,f),expected={0};
        static const u8 order[]={6,7,8,10,11,12,25,26,13,14,15,16,17};
        for(unsigned j=0;j<n;j++) expected.clients[f?order[j]:j]=f?1:order[j];
        assert(!memcmp(&expected,&got,sizeof got));
    }
    struct dcp_set_frame_sync_props_req_h17p in={0};
    struct dcp_set_frame_sync_props_resp_h17p result=dcpep_cb_set_frame_sync_props_h17p(&d,&in);
    memset(&in,0xa5,sizeof in);
    struct dcp_set_frame_sync_props_resp_h17p other=dcpep_cb_set_frame_sync_props_h17p(&d,&in);
    u32 identity[20]={[9]=65536,[10]=65536,[11]=65536};
    assert(!memcmp(&result,&other,sizeof result)&&!memcmp(&result,identity,sizeof result));
    struct dcp_h17p_swap_info_request info={0};
    u8 echo[224]={0}; memset(info.swap_info,0x4b,sizeof echo);
    assert(trampoline_swap_info_h17p(&d,589,echo,&info)&&!memcmp(echo,info.swap_info,sizeof echo));
    struct dcp_swap_complete_intent_gated intent={.swap_id=7,.width=800,.height=600};
    dcpep_cb_swap_complete_intent_gated(&d,&intent);
    assert(d.width==800&&d.height==600&&d.intent_id==7);
    assert(sizeof(intent)==17 && callback_sizes[596].input==20);
    puts("A033: 32 synthetic registration steps. D006: constant three identity values. D589: echo. D596: ID/width/height trace.");
}
static void backlight(void) {
    for(u32 payload=0;payload<256;payload++){
        struct apple_dcp d={.main_display=true,.edr_bl_off=true,.fw_compat=DCP_FIRMWARE_V_27_0};
        d.backlight.state=(struct dcp_backlight_state){.ready=true,.controlled=true,.level_known=true};
        jiffies=bl_jobs=edr_jobs=0;
        assert(trampoline_enable_backlight_message_ap_gated(&d,598,NULL,&payload));
        assert(!d.edr_bl_off && bl_jobs==1 && d.backlight.state.dirty && !edr_jobs);
        d.backlight.state.dirty=false;
        jiffies=HZ;
        trampoline_enable_backlight_message_ap_gated(&d,598,NULL,&payload);
        assert(!d.backlight.state.dirty && bl_jobs==1);
        jiffies=HZ+1;
        d.output_edr=d.edr_restart=true;
        trampoline_enable_backlight_message_ap_gated(&d,598,NULL,&payload);
        assert(bl_jobs==2 && edr_jobs==1 && d.edr_ramping);
    }
    for(unsigned i=0;i<32;i++){
        struct dcp_backlight_state s={.ready=i&1,.controlled=i&2,.level_known=i&4,.dirty=i&8,.in_flight=i&16};
        assert(dcp_bl_resend(&s)==(i==7));
    }
    puts("D598: all 256 low bytes yield same result for identical state. 32 resend states, time gate and EDR wake path pass.");
}
static void fences(void) {
    struct apple_dcp d={0};
    for(unsigned i=0;i<64;i++) {
        d.v27_idle_registered=i&1; d.v27_idle_submitting=i&2; d.v27_idle_closed=i&4;
        d.pipe_off=i&8; d.v27_idle_fences=!!(i&16);
        u32 state=(i&32)?6:0,result=99;
        dcpep_cb_idle_fence_create_v27(&d,579,&result,&state);
        bool expect=(i&3)&&!(i&12)&&(!(i&16)||(i&32));
        assert(result==expect && d.v27_idle_fences==!!(i&16)+expect);
        dcpep_cb_idle_fence_complete_v27(&d,580,NULL,NULL);
        dcpep_cb_idle_fence_complete_v27(&d,580,NULL,NULL);
        assert(!d.v27_idle_fences);
    }
    d.v27_idle_fences=2;
    dcpep_cb_idle_surface_release_v27(&d,581,NULL,NULL);
    assert(d.v27_idle_release_seq==1&&!d.v27_idle_registered&&!d.v27_idle_fences);
    u32 state[3]={4,123,1};
    dcpep_cb_idle_caching_state_v27(&d,116,NULL,state);
    dcpep_cb_idle_caching_state_v27(&d,116,NULL,state);
    assert(d.v27_idle_replays==1&&d.v27_idle_mem_total==123&&d.v27_idle_uses_host==1);
    puts("D579: all 64 synthetic idle fence states. D580 decrements, D581 releases, D116 counts transitions.");
}
static void swap(void) {
    struct dcp_present_state_h17p p={0};
    assert(dcp_present_begin_h17p(&p,7));
    assert(!dcp_present_complete_h17p(&p,7));
    assert(dcp_present_submit_h17p(&p,7,true));
    assert(!dcp_present_complete_h17p(&p,8));
    assert(dcp_present_complete_h17p(&p,7));
    assert(!dcp_present_complete_h17p(&p,7));
    assert(dcp_present_begin_h17p(&p,8));
    assert(dcp_present_submit_h17p(&p,8,true));
    assert(dcp_present_abort_h17p(&p,8));
    assert(!dcp_present_complete_h17p(&p,8) && dcp_present_was_aborted_h17p(&p,8));
    assert(dcp_present_begin_h17p(&p,9));
    assert(dcp_present_abort_h17p(&p,9));
    assert(dcp_present_submit_h17p(&p,9,true) && !p.pending);
    assert(!dcp_present_complete_h17p(&p,9));
    assert(dcp_present_begin_h17p(&p,10));
    assert(dcp_present_submit_h17p(&p,10,false) && !p.pending);
    assert(!dcp_present_complete_h17p(&p,10));
    struct apple_dcp panel={.main_display=true};
    assert(!dcp_external_swap_stamps(&panel));
    struct dcp_flip_clock clk={.mono=1000000000,.ticks=24000000,.id=7};
    typedef struct dc_swap_complete_resp_h17p reply;
    reply a={.swap_id=7,.unkbool=1,.swap_info_count=1};
    u64 stamp=24240000; u32 id=7;
    memcpy(a.swap_info[0]+0x10,&stamp,8);
    memcpy(a.swap_info[0]+0x18,&stamp,8);
    memcpy(a.swap_info[0]+0x38,&id,4);
    const ktime_t now=1020000000;
    const u64 ticks=24480000;
    assert(dcp_presented_v27(&clk,&a,now,ticks)==1010000000);
    unsigned valid=0;
    for(unsigned i=0;i<64;i++){
        reply r=a;
        r.unkbool=!!(i&1); r.swap_data_null=!!(i&2); r.completion_flag=!!(i&4);
        r.swap_info_count=(i&8)?2:1;
        if(i&16) r.swap_info[0][0x38]++;
        if(i&32) r.swap_info[0][0x18]++;
        bool shown=shown_from_completion(&r);
        assert(shown==!!(i&1));
        struct iomfb_transaction tx={.backlight_reserved=true};
        record_completion(&tx,shown);
        assert(tx.completed && tx.shown==shown && !tx.backlight_reserved && bl_accepted==i+1);
        ktime_t t=dcp_presented_v27(&clk,&r,now,ticks);
        assert(t==(i==1?1010000000:KTIME_MIN));
        valid+=t!=KTIME_MIN;
    }
    assert(valid==1);
    a.notify_displayed=1; a.displayed_data=42;
    assert(dcp_presented_v27(&clk,&a,now,ticks)==1010000000);
    puts("D594/D597: accepted, rejected, mismatched, duplicate and abort paths. 64 completion records, 32 shown, 1 scanout time accepted. Reservation release independent of shown.");
}
int main(void) {
    const unsigned events[][3]={{6,84,80},{116,12,0},{411,16,28},{451,20,20},{452,8,4},{453,8,4},{572,4,4},{579,4,4},{580,0,0},
        {581,0,0},{589,228,224},{590,20,0},{594,1840,0},{596,20,0},{597,4,0},{598,4,0}};
    for(unsigned i=0;i<ARRAY_SIZE(events);i++){
        unsigned tag=events[i][0],in=events[i][1],out=events[i][2];
        assert(iomfb_v27_callback_size_valid(tag,in,out));
        assert(callback_sizes[tag].input==in&&callback_sizes[tag].output==out);
    }
    assert(!strcmp(cb_handlers[594],"trampoline_swap_complete"));
    assert(!strcmp(cb_handlers[590],"trampoline_nop"));
    resources(); power(); notices(); backlight(); fences(); swap();
    puts("PASS. This test has no firmware, scheduling, display or panel timing model.");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / 'check_callbacks'
    subprocess.run(['clang','-std=gnu11','-Wall','-Werror','-Wno-unused-function','-x','c','-','-o',str(exe)],input=c,text=True,check=True)
    subprocess.run([str(exe)],check=True)
