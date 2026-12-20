"""Read-only J604 comparison. stdout contains aggregates, no panel or firmware bytes."""
import argparse
import ctypes as ct
import json
from pathlib import Path
import struct
import numpy as np
from factory_bcal import local_record, payload, split_adcl, bcal, check, registry
from bcal_camera import camera, mirror, NEAR, CORE

# Anchor locations in the 26D5036g DCP, not live addresses. No code is executed.
ANCHORS = (0x1b69a0,0x1b731c,0x1b7610,0x2fcb4c,0x2ff98c,0x2d7d58,
           0x2d7f70,0x2d8120,0x2c9718,0x2c9868,0x2ccdb4,0x2cce94,0x2cce98,
           0x2cce9c,0x2ccea4,0x2cceb4,0x2cceb8,0x2ccf44,0x2ccf88,0x2cb6d8,
           0x2cb6dc,0x2cb6e0,0x2cb6e4,0x2cb6e8)


def dcp_file(pattern, *, expected_size=12173312, macho=True):
    paths = list(Path('/System/Volumes/Preboot').glob(pattern))
    check(len(paths)==1,'ambiguous or unavailable DCP file')
    try:
        with paths[0].open('rb') as f:
            buf = f.read(16*1024*1024)
    except OSError:
        raise ValueError('cannot read staged firmware') from None
    start = buf.find(b'bvx2')
    end = buf.find(b'bvx$',start)+4
    check(0 < start < 256 and start+4 < end <= len(buf),'DCP framing')
    out = ct.create_string_buffer(expected_size+1)
    decode = ct.CDLL('/usr/lib/libcompression.dylib').compression_decode_buffer
    decode.restype = ct.c_size_t
    decode.argtypes = [ct.c_void_p,ct.c_size_t,ct.c_void_p,ct.c_size_t,ct.c_void_p,ct.c_int]
    n = decode(out,len(out),buf[start:end],end-start,None,0x801)
    check(n == len(out)-1 and (not macho or out.raw[:4] == bytes.fromhex('cffaedfe')),
          'staged image mismatch')
    return out.raw[:n]


def static_check():
    import hashlib
    a = dcp_file('*/restore/Firmware/dcp/t8132dcp.im4p')
    b = dcp_file('*/boot/*/usr/standalone/firmware/FUD/DCP.img4')
    check(a == b, 'boot and restore payloads differ')
    # Check version-specific disassembly landmarks without distributing code bytes.
    digest = hashlib.sha256(b''.join(a[4096+i:4100+i] for i in ANCHORS)).hexdigest()
    check(digest == '036ef2ea6cd60f0378fffc49766ec2c2b524e0557fd5122cd23a9f8da0bbd387','unexpected DCP revision')
    # Verify runtime property indices against the jump destinations and name vector.
    for index,target,name in [(301,0x282524,b'ADCLLoadAll'),(173,0x281e88,b'BypassPCC2DLed'),
                              (43,0x282b78,b'uniformity2D'),(315,0x28235c,b'calibrationType'),
                              (162,0x281f24,b'PCC2DEnable'),(176,0x282860,b'DisablePCC2DBrc'),
                              (196,0x282458,b'ModeBlm'),(291,0x2825a8,b'DisableCalClut')]:
        jump = struct.unpack_from('<i',a,4096+0x282c34+4*index)[0]
        ptr = struct.unpack_from('<I',a,0x871e78+8*(index-301))[0]
        check(0x281bcc+jump == target and a.startswith(name+b'\0',4096+ptr),'property mismatch')
    # Unsigned-offset LDRB / STRB in this module only. Excludes pointers/indirect copies.
    words = np.frombuffer(a,dtype='<u4',offset=4096+0x2c0000,count=0x20000//4)
    hits = [int(np.count_nonzero((words & 0xfffffc00)==(op|(0x1d0<<10))))
            for op in [0x39400000,0x39000000]]
    check(hits == [7,2],'different BLM references')
    return dict(equal_staged_payloads=True,verified_code_sites=len(ANCHORS),runtime_keys_verified=8,
                direct_valid_byte_load_store_counts=hits)


def sign_extend(x, bits):
    sign = 1 << (bits-1)
    return (x.astype(np.int32) & (sign-1)) - (x.astype(np.int32) & sign)


def knee_unpack(x):
    # DCP 2cce8c..2cce9c. Copy bit 12 to bit 14, bits 13:12 zero, signed 15.
    x = x.astype(np.int32)
    return (x & 4095) - ((x & 4096) << 2)


def knee(body, grid, taps):
    hi,mid,cap,stored = [int.from_bytes(body[i:j],'little') for i,j in
                          [(2,5),(5,8),(8,10),(10,12)]]
    calc = int(np.float32(np.float32(mid)/np.float32(hi))*np.float32(cap)+0.5)
    scales = np.frombuffer(body[12:214],'<u2')
    for points in (scales[:12],scales[12:24],scales[24:29]):
        check(np.all(points[1:]>points[:-1]),'nonmonotone NLA')
    gain = np.float32(np.interp(calc,scales[:12],scales[29:41])/4096)
    base = float(np.float32(calc*gain))
    check(taps[0]<=base<taps[1],'knee not in the tested interval')
    def clipped(a):
        value = base+a[:,:,0]+(a[:,:,1]-a[:,:,0])*((base-taps[0])/(taps[1]-taps[0]))
        return np.clip(value,0,cap)
    packed = sign_extend(grid[:,:,2:],13)
    decoded = knee_unpack(grid[:,:,2:])
    k,alternative = clipped(decoded),clipped(packed)
    return dict(scalar_match_fallback=[hi==0x1fffff,mid==0x2999a,cap==0x3fff,calc==0x533],
                calculated_equals_stored=calc==stored, knee_in_first_interval=True,
                fractional_distance_to_second=round((base-taps[0])/(taps[1]-taps[0]),6),
                literal_zero_count=int((k==0).sum()), signed13_zero_count=int((alternative==0).sum()),
                mean_ratio_literal_to_signed13=round(float(k.mean()/alternative.mean()),5))


def source():
    rec, flags = local_record()
    parts = split_adcl(payload(rec))
    body = parts[b'BCAL'][0]
    grid,off = bcal(body)
    taps = np.array(struct.unpack_from('<7H',body,off-14))
    check(np.array_equal(sign_extend(grid[:,:,:2],14),grid[:,:,:2]) and
          np.array_equal(sign_extend(grid[:,:,2:],13),grid[:,:,2:]), 'noncanonical signed data')
    fb, = [v for v in registry('-r','-d','1','-c','IOMobileFramebuffer')
           if v.get('IOMFBSupports2DBL') is True]
    keys = ['IOMFBBrightnessLevelMA','IOMFBBrightnessLevelIDAC','ModeBlm','BypassPCC2DLed',
            'PCC2DEnable','DisablePCC2DBrc','DisableCalClut']
    observed = {k:fb[k] if type(fb.get(k)) in (int,bool) else None for k in keys}
    return grid,taps,dict(registry=observed,adcl_load_all=flags['ADCLLoadAll'],knee=knee(body,grid,taps[:4]),
                          first_child_is_bcal=payload(rec)[12:16]==b'LACB',
                          neg_counts=[int((x<0).sum()) for x in grid.transpose(2,0,1)])


def proxy(grid,taps):
    # Conditional model only. No fitted scale or offset. No screen-gray assignment.
    u = taps[:4]
    total = u + sign_extend(grid[:,:,2:],13)
    check(np.all((total>0)&(total<=16383)),'outside simple non-clipped model')
    return mirror(100*np.log(total/u))


def stats(pred,q,sl):
    a,y = pred[sl],q[sl]
    def fmt(x):
        return np.round(x,4).tolist()
    # Compare ordinary L/R percentage differences. Also keep additive log-ratios.
    p = np.expm1(a/100)*100
    obs = np.expm1(y/100)*100
    err = obs[...,None]-p
    removed = 100*np.expm1((y[...,None]-a)/100)
    opposite = 100*np.expm1((y[...,None]+a)/100)
    return dict(removed_mean_pct=fmt(removed.mean((0,1))),
                removed_abs_mean_pct=fmt(abs(removed).mean((0,1))),
                removed_positive=fmt((removed>0).sum((0,1))),
                opposite_removed_mean_pct=fmt(opposite.mean((0,1))),
                n=y.size,observed_pct=fmt(obs.mean()),proxy_pct=fmt(p.mean((0,1))),
                bias_pp=fmt(err.mean((0,1))),mae_pp=fmt(abs(err).mean((0,1))),
                p95_abs_pp=fmt(np.percentile(abs(err),95,axis=(0,1))),
                mae_opposite_pp=fmt(np.abs(obs[...,None]-100*np.expm1(-a/100)).mean((0,1))),
                mae_log=fmt(np.abs(y[...,None]-a).mean((0,1))),
                mean_log=fmt(y.mean()),proxy_log=fmt(a.mean((0,1))),
                positive_pairs=fmt((a>0).sum((0,1))),observed_positive=int((y>0).sum()))


def fields(root):
    out = {}
    seen = set()
    for r in ['re106','re105']:
        for t in ('white','gray75','gray50','gray25'):
            q,n,_ = camera(root,r,'ctrl',t,seen)
            with np.load(root/r/'ctrl'/'full'/t/'post.npz',allow_pickle=False) as z:
                field,mask = z['field'].astype(float),z['mask']
            iy = np.floor((np.arange(520)+.5)*36/520).astype(int)
            ix = np.floor((np.arange(800)+.5)*56/800).astype(int)
            zones = np.full((36,56),np.nan)
            for j in range(36):
                row,m = field[iy==j], mask[iy==j]
                for i in range(56):
                    vals = row[:,ix==i]
                    valid = m[:,ix==i] & np.isfinite(vals) & (vals>0)
                    if valid.mean()>=.5:
                        zones[j,i] = np.median(vals[valid])
            full = mirror(100*np.log(zones))
            np.testing.assert_allclose(full[CORE],q[CORE])
            out[r+'_'+t] = (zones,full,n)
    return out


def sensitivity(grid,taps,z,y):
    # Synthetic light spread, not derived from PSFA or PSFM. Use reflect boundaries.
    from scipy.ndimage import gaussian_filter
    model = 1+grid[...,5]/taps[3]
    def center(a):
        return 100*(a/np.median(a[2:34,3:53])-1)
    edge = np.ones(z.shape,bool)
    edge[1:-1,1:-1] = False
    edge &= np.isfinite(z)
    out = dict(edge_count=int(edge.sum()),edge_model_median_pct=round(float(np.median(center(model)[edge])),4),
               edge_camera_median_pct=round(float(np.median(center(z)[edge])),4))
    def hp(a):
        return a-gaussian_filter(a,1)
    def shifted(a,b):
        def r(i,j):
            return float(np.corrcoef(np.roll(a,(i,j),axis=(0,1))[3:-3,3:-3].ravel(),
                                     b[3:-3,3:-3].ravel())[0,1])
        return [round(r(0,0),4),round(max(r(i,j) for i in range(-3,4)
                                           for j in range(-3,4) if i or j),4)]
    for sigma in (0,.5,1,1.5,2,3):
        d = mirror(100*np.log(gaussian_filter(model,sigma)))
        delta = 100*np.abs(np.exp(d/100)-np.exp(y/100))
        out[str(sigma)] = dict(near_mae_pp=round(float(delta[NEAR].mean()),4),
                               core_mae_pp=round(float(delta[CORE].mean()),4),
                               local_r_aligned_best_shift=shifted(hp(d[CORE]),hp(y[CORE])))
    return out


def analyze(grid,taps,photos):
    pred = proxy(grid,taps)
    out = {}
    for k,(z,y,w) in photos.items():
        out[k] = dict(warnings=w,near=stats(pred,y,NEAR),core=stats(pred,y,CORE))
        if k.endswith('white'):
            out[k]['spread'] = sensitivity(grid,taps,z,y)
            # Compare the symmetric component that disappears in mirror differences.
            def parts(m):
                a,b = m[2:34,3:28][:,::-1],m[2:34,28:53]
                return (a+b)/2,a-b
            def corr(a,b):
                return [round(float(np.corrcoef(a[...,i].ravel(),b.ravel())[0,1]),4)
                        for i in range(a.shape[-1])]
            s,d = parts(np.log1p(grid[:,:,2:]/taps[:4]))
            cam,odd = parts(np.log(z))
            out[k].update(even_r=corr(s,cam),odd_r=corr(d,odd))
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--camera-root',type=Path)
    parser.add_argument('--verify-staged',action='store_true')
    parser.add_argument('--private-figures',type=Path)
    args = parser.parse_args()
    grid,taps,report = source()
    if args.verify_staged:
        report.update(static_check())
    if args.camera_root:
        photos = fields(args.camera_root)
        report['camera'] = analyze(grid,taps,photos)
    if args.private_figures:
        dest = args.private_figures.resolve()
        check(args.camera_root and Path(__file__).resolve().parents[1] not in [dest,*dest.parents],
              'choose a private folder outside the repository and supply the camera root')
        from bcal_atlas import render
        render(grid,taps,photos,dest)
    print(json.dumps(report,indent=2,allow_nan=False))
