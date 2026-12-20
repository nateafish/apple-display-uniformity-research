"""Make/load a 560x336 RGB test map. No calibration writes. Input ratios are
camera responses to individual primary stimuli, not calibrated primaries."""
import argparse
import csv
from pathlib import Path
import numpy as np


def build(path):
    field = np.full((8, 9, 3, 2), np.nan)
    with path.open() as f:
        for row in csv.DictReader(f):
            if row['state'] != 'ctrl' or row['tone'] not in ('red','green','blue'):
                continue
            i = (int(row['y_start_px']) - 96) // 60
            j = int(row['dx_start_px']) // 60
            c = ('red','green','blue').index(row['tone'])
            field[i,j,c,'AB'.index(row['frame'])] = float(row['q'])
    if not np.isfinite(field).all():
        raise ValueError('incomplete grid')
    q = field.mean(axis=-1)
    # Left-minus-right log difference. Attenuate only the brighter member.
    loss = 1-np.exp(-np.maximum(0, np.concatenate([q[:,::-1], -q], axis=1))/220)
    # Relative to top of window (80 panel pixels); zero-padded outer knots.
    x = [0, *range(50, 1100, 60), 1120]
    y = [0, *range(46, 496, 60), 526, 672]
    knots = np.pad(loss, ((1,2),(1,1),(0,0)))
    rows = np.apply_along_axis(lambda a: np.interp(np.arange(1,1120,2),x,a),1,knots)
    return np.apply_along_axis(lambda a: np.interp(np.arange(1,672,2),y,a),0,rows).astype('<f4')


def evaluate(path, loss):
    with path.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 6*40:
        raise ValueError('incomplete run')
    a = np.array([[r[c] for c in ('p3r','p3g','p3b')] for r in rows],float).reshape(6,40,3)
    sites = [(h,j,k) for h in range(2) for j in range(8) for k in range(3 if j<6 else 1)]
    if any((int(r['step']),int(r['mode']),int(r['half']),int(r['patch']),int(r['col'])) !=
           (i//40,[0,10,30,31,32,0][i//40],*sites[i%40]) or float(r['a']) != 255
           for i,r in enumerate(rows)):
        raise ValueError('invalid sequence')
    print('identity / restore max', *(np.abs(a[i]-a[0]).max() for i in (1,5)))
    if np.abs(a[0]-a[1]).max()>1 or np.abs(a[0]-a[5]).max()>1:
        raise ValueError('unstable baseline')
    for i in [2,3,4]:
        for half in [0,1]:
            err, effect, common = [], [], []
            for n,(h,j,k) in enumerate(sites):
                if h!=half or j==0 or j>=6:
                    continue
                x,y=280*h+40+100*k,308-56*j
                d=loss[y-1:y+1,x-1:x+1].mean((0,1))
                common.extend(a[i,n]-a[0,n]*(1-d))
                if i==2:
                    d=d[1]  # single black mask based on green stimulus
                effect.extend(a[i,n]-a[0,n])
                err.extend(a[i,n]-a[0,n]*(1-d))
            print('mode',i+28,'half',half, 'own MAE %.3f max %.3f mean change %.3f RGB-target MAE %.3f max %.3f' %
                  (np.abs(err).mean(),np.abs(err).max(),np.mean(effect),np.abs(common).mean(),np.abs(common).max()))
    print('map depth %.4f, max sum %.4f' % (loss.max(),loss.sum(2).max()))


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tiles',type=Path)
    parser.add_argument('--write',type=Path)
    parser.add_argument('--check',type=Path)
    args=parser.parse_args()
    grid=build(args.tiles)
    if args.write:
        with args.write.open('xb') as out:
            grid.tofile(out)
    if args.check:
        evaluate(args.check,grid)
