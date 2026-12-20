"""Mirror-pair comparisons. All six columns kept in stored order, units unknown."""
import csv
import json
from pathlib import Path
import numpy as np

TILES = Path(__file__).resolve().parents[1] / 'evidence/local/2026-12-20/tiles.csv'
NEAR = np.s_[2:10, :10]
CORE = np.s_[2:34, :25]


def mirror(g):
    return g[:,27::-1] - g[:,28:]


def residual(z):
    return z-z.mean(0, keepdims=True)-z.mean(1, keepdims=True)+z.mean((0,1), keepdims=True)


def correlation(x, y):
    if x.shape != y.shape+(6,) or not (np.isfinite(x).all() and np.isfinite(y).all()):
        raise ValueError('incomplete pair rectangle')
    a = x.reshape(-1,6) - x.mean((0,1))
    b = y.ravel() - y.mean()
    return ((a.T @ b)/(np.linalg.norm(a,axis=0)*np.linalg.norm(b))).round(4).tolist()


def compare_field(x, y):
    return dict(pairs=y.size, mean_q=round(float(y.mean()),4),
                r=correlation(x,y), r_without_row_column=correlation(residual(x),residual(y)))


def weights(starts, count, span):
    edges = np.linspace(0, span, count+1)
    lo = np.maximum(starts[:,None],edges[:-1])
    hi = np.minimum(starts[:,None]+60,edges[1:])
    return np.maximum(0,hi-lo)/60


def tiles(d):
    w = weights(np.arange(0,540,60),28,1512)
    h = weights(np.arange(96,576,60),36,1964)
    x = np.einsum('iy,yxs,jx->ijs',h,d,w)
    q = np.full((2,8,9),np.nan)
    with TILES.open() as stream:
        for a in csv.DictReader(stream):
            if (a['state'],a['tone']) == ('ctrl','white'):
                idx = 'AB'.index(a['frame']), (int(a['y_start_px'])-96)//60, int(a['dx_start_px'])//60
                if np.isfinite(q[idx]):
                    raise ValueError('duplicate tile')
                q[idx] = float(a['q'])
    return {k:compare_field(x,v) for k,v in zip(('A','B','AB_mean'),[*q,q.mean(0)])}


def camera(root, series, mode, tone, seen):
    folder = root/series/mode
    hashes = {v['name']:v['sha'] for v in json.loads((folder/'meta.json').read_text())}
    p = folder/'full'/tone
    qc = json.loads((p/'quality.json').read_text())
    if qc['blocks'] or len(qc['frames']) != 2 or {f['side'] for f in qc['frames']} != {'A','B'}:
        raise ValueError('failed QC or missing frame')
    focal = 50 if series == 're106' else 27
    for f in qc['frames']:
        if (f['sha256'] != hashes[f['name']] or f['sha256'] in seen or f['clip'] or
            (f['model'],f['focal'],f['aperture'],f['iso'],f['shutter']) !=
                ('Canon EOS 90D',focal,5,320,.008)):
            raise ValueError('unexpected camera metadata')
        seen.add(f['sha256'])
    with np.load(p/'post.npz',allow_pickle=False) as z:
        field, mask = z['field'].astype(float), z['mask'].astype(bool)
        rgb = z['rgb']
    with np.load(p/'measurement.npz',allow_pickle=False) as z:
        if (int(z['idx']) != 1 or not np.array_equal(z['rgb'],rgb,equal_nan=True)
                or not np.array_equal(mask,z['valid'] & z['valid'][:,::-1])):
            raise ValueError('inconsistent measurement and post files')
    return pairs(field,mask),len(qc['warnings']),pairs(rgb[:,:,1].astype(float),mask)


def pairs(field,mask):
    if mask.shape != (520,800) or field.shape != mask.shape:
        raise ValueError('unexpected field shape')
    valid = mask & np.isfinite(field) & (field>0)
    # Rectified pixel centres, equal pitch. Enforce complete mirror support in core.
    iy = ((np.arange(520)+.5)*36/520).astype(int)
    ix = ((np.arange(800)+.5)*56/800).astype(int)
    zone = np.full((36,56),np.nan)
    for j in range(2,34):
        row, ok = field[iy==j], valid[iy==j]
        for i in range(3,53):
            if not ok[:,ix==i].all():
                raise ValueError('incomplete zone')
            zone[j,i] = np.median(row[:,ix==i])
    return mirror(100*np.log(zone))


def differences(d, q, roi):
    x, y = d[roi], q[roi]
    def mixed(z):
        return np.diff(np.diff(z,axis=0),axis=1)
    return dict(vertical=correlation(np.diff(x,axis=0),np.diff(y,axis=0)),
                horizontal=correlation(np.diff(x,axis=1),np.diff(y,axis=1)),
                mixed=correlation(mixed(x),mixed(y)))


def controls(d, q, roi):
    # Shift mirror differences by one row or one distance bin.
    # The ROI never touches wraparound cells.
    y = q[roi]
    def test(x):
        return correlation(residual(x[roi]),residual(y))
    return dict(flip_y=test(d[::-1]), flip_x=test(-d),
                alternating_rows=test(d*np.where(np.arange(36)[:,None,None]%2,-1,1)),
                row_minus_one=test(np.roll(d,1,axis=0)),
                row_plus_one=test(np.roll(d,-1,axis=0)),
                distance_plus_one=test(np.roll(d,-1,axis=1)))


def holdout(d, q):
    """Fit outside the 8x10 target extent plus a gap, predict 8x10 mirrored pairs."""
    train = np.zeros(q.shape,bool)
    train[CORE] = True
    train[:12,:12] = False  # rows 2..11 and distances 0..11 removed
    ii,jj = np.indices(q.shape)
    # One omitted level per factor plus intercept, no extrapolation to unseen levels.
    pos = np.concatenate([np.eye(36)[ii][:,:,2:33],np.eye(28)[jj][:,:,:24]],axis=2)
    def error(*fields):
        a = np.concatenate([np.ones((*q.shape,1)), *fields],axis=2)
        fit, _, rank, _ = np.linalg.lstsq(a[train], q[train], rcond=None)
        if rank != a.shape[-1]:
            raise ValueError('rank deficient predictor')
        return round(float(np.mean(np.abs(q[NEAR]-a[NEAR]@fit))),4)
    third = d[:,:,2:3]
    return dict(train=int(train.sum()), test=q[NEAR].size, constant=error(),
                s3=error(third), all_six=error(d), position=error(pos),
                position_s3=error(pos,third), position_all_six=error(pos,d))


def compare(grid, root, fig_dir):
    d = mirror(grid)
    result = {'white_tiles':tiles(d)}
    if root is None:
        return result
    seen = set()
    for series,mode in [('re106','ctrl'), ('re105','ctrl'), ('re106','cal')]:
        for tone in ['white','gray75','gray50','gray25']:
            q,n,pre = camera(root, series, mode, tone, seen)
            key = '_'.join((series,mode,tone))
            result[key] = dict(warnings=n, near=compare_field(d[NEAR],q[NEAR]),
                               core=compare_field(d[CORE],q[CORE]))
            if mode == 'ctrl':
                result[key]['holdout_mae_q'] = holdout(d,q)
            if tone == 'white' and mode == 'ctrl':
                result[key]['near_before_smoothing'] = compare_field(d[NEAR],pre[NEAR])
                result[key]['core_before_smoothing'] = compare_field(d[CORE],pre[CORE])
                result[key]['core_controls_residual_r'] = controls(d,q,CORE)
                result[key]['near_controls_residual_r'] = controls(d,q,NEAR)
                result[key]['core_differences_r'] = differences(d,q,CORE)
                result[key]['near_differences_r'] = differences(d,q,NEAR)
                if fig_dir and series == 're106':
                    from bcal_plot import plot
                    plot(d[CORE][...,2], q[CORE], fig_dir)
    result['distinct_frame_metadata'] = len(seen)
    return result
