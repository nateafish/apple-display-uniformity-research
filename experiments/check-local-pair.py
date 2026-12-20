"""Recompute all scores from numeric swatches, without running AppKit."""
import csv
import sys
from pathlib import Path
import numpy as np

root = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('evidence/local/2026-12-20')
seq = [0,1,2,3,4,5,6,7,6,4,0]
tri = [0,10,11,12,13,14,15,16,17,18,19,10,0]
weighted = [0,10,23,20,21,22,10,0]
sites = [(h,j,k) for h in range(2) for j in range(8) for k in range(3 if j < 6 else 1)]
h, j, k = np.array(sites).T
u = (560*h+80+200*k)/1120
v = (616-112*j)/672
flat = j < 6
gray = (j >= 1) & (j <= 3)
target = np.column_stack([.20*u,.15*(1-u),.25*(u*v+(1-u)*(1-v))])


def read(name, steps):
    paths = ['pair', 'rect'] if steps == seq else ['rect']
    data = {p:np.full((len(steps),len(sites),6),np.nan) for p in paths}
    with (root / (name + '.csv')).open() as f:
        for row in csv.DictReader(f):
            step, mode, half, patch, col = (int(row[x]) for x in ('step','mode','half','patch','col'))
            vals = data[row['path']][step,sites.index((half,patch,col))]
            if step < 0 or mode != steps[step] or np.isfinite(vals).any() or float(row['a']) != 255:
                raise ValueError('invalid sample')
            vals[:] = [float(row[x]) for x in ('r','g','b','p3r','p3g','p3b')]
    for a in data.values():
        if not np.isfinite(a).all() or a.min() < 0 or a.max() > 255:
            raise ValueError('missing or invalid samples')
        if np.max(np.abs(a[0,gray,:3] - np.array([.25,.55,.80])[j[gray]-1,None]*255))>2:
            raise ValueError('incorrect baseline')
    return data


def peak(a):
    return float(np.max(np.abs(a)))


def score(a):
    return 'MAE %.3f max %.3f' % (np.abs(a).mean(), peak(a))


def linear_model(x, gain):
    e = x / 255
    l = np.where(e <= .04045,e/12.92,((e+.055)/1.055)**2.4) * gain
    return 255 * np.where(l <= .0031308,12.92*l,1.055*l**(1/2.4)-.055)


same = read('same',seq)
split = read('split',seq)
print('between processes max',peak(same['rect']-split['rect']))
for name,data in [('same',same),('split',split)]:
    a = data['rect']
    print(name,'pair identity range',data['pair'][4,:,:3].min(),data['pair'][4,:,:3].max())
    print('material, intact identity, cleaned default identity, full-res identity max deltas',
          [peak(a[i]-a[0]) for i in range(1,5)])
    print('stripe contrasts R G B, baseline/default/full')
    for i in [0,3,4]:
        print((a[i,j==7,:3]-a[i,j==6,:3]).round(3))
    print('left only: right delta', peak(a[5,h==1]-a[0,h==1]),
          'black',peak(a[6,j==0]-a[0,j==0]),'repeat/restore',
          [peak(a[r]-a[s]) for r,s in [(8,6),(9,4),(10,0)]])
    gain = np.where(h[:,None]==0,[.9,1,.8],[.8,1,.9])
    for basis, sl in [('sRGB',slice(3)),('P3',slice(3,6))]:
        x,y = a[0,:,sl],a[6,:,sl]
        print(basis,'flat code',score((y-x*gain)[flat]),
              'linear light',score((y-linear_model(x,gain))[flat]))
    print('step mask vs endpoint interpolation P3',
          score((a[7]-a[0]-(a[6]-a[0])*k[:,None]/2)[flat,3:]))

rgb = read('rgb',tri)['rect'][:,:,3:]
panels = read('panels',tri)['rect'][:,:,3:]
w = read('weighted',weighted)['rect'][:,:,3:]
for name,a in [('one',rgb),('three',panels)]:
    print(name,'constant stack vs B alone',peak(a[5]-a[4]),'vs single matrix',score(a[5]-w[2]))
    print(name,'reversal',score((a[9]-a[10])[flat]))
print('weighted reversal',score((w[4]-w[5])[flat]))
for label,a,i in [('same window',rgb,9),('reverse',rgb,10),('three windows',panels,9),
                  ('three reverse',panels,10),('unadjusted weights',w,3),('corrected',w,4),('corrected reverse',w,5)]:
    x=a[0,flat]
    y=a[i,flat]
    gain=1-target[flat]
    print(label,'P3 code',score(y-x*gain),'linear light',score(y-linear_model(x,gain)),
          'black delta',peak(a[i,j==0]-a[0,j==0]),'final delta',peak(a[-1]-a[0]))
print('corrected vs three',score((w[4]-panels[9])[flat]))
