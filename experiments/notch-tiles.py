"""C106 paired exposures. Export only paired log ratios, never paths or images."""
import argparse
import csv
import json
from pathlib import Path
import numpy as np

tones = 'white gray75 gray50 gray25 red green blue red50 green50 blue50'.split()
states = ['ctrl', 'cal']


def extract(root, out):
    y, x = np.mgrid[:520, :800]
    y = (y + .5) * 1964 / 520
    d = 1512 - (x + .5) * 3024 / 800
    valid = np.ones(d.shape, bool)
    fields = {}
    seen = set()
    for state in states:
        meta = json.loads((root / state / 'meta.json').read_text())
        hashes = {a['name']: a['sha'] for a in meta}
        for tone in tones:
            p = root / state / 'full' / tone
            q = json.loads((p / 'quality.json').read_text())
            if q['blocks'] or len(q['frames']) != 2 or {f['side'] for f in q['frames']} != {'A','B'}:
                raise ValueError('missing A/B or blocking QC flag')
            if q['warnings']:
                print('QC warnings:', state, tone, len(q['warnings']))
            for f in q['frames']:
                if (f['sha256'] != hashes[f['name']] or f['sha256'] in seen or f['clip'] or
                    (f['model'], f['focal'], f['aperture'], f['iso'], f['shutter']) !=
                        ('Canon EOS 90D', 50, 5, 320, .008)):
                    raise ValueError('unexpected capture metadata')
                seen.add(f['sha256'])
                key = state, tone, f['side']
                with np.load(p / ('single' + f['side'] + '.npz'), allow_pickle=False) as z:
                    g = z['g']
                    fields[key] = g
                    valid &= z['m'] & np.isfinite(g) & (g > 0)
    valid = valid & valid[:, ::-1]
    with out.open('w', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(['dx_start_px','y_start_px','pairs','state','tone','frame','q'])
        for dx in range(0, 540, 60):
            for top in range(96, 576, 60):
                inside = (d >= dx) & (d < dx+60) & (y >= top) & (y < top+60)
                mask = inside & valid
                if mask.sum() < .7 * inside.sum():
                    continue
                ij = np.nonzero(mask)
                for key, g in fields.items():
                    q = 100 * np.median(np.log(g[ij] / g[:, ::-1][ij]))
                    writer.writerow([dx, top, mask.sum(), *key, f'{q:.6f}'])


def report(path):
    tiles = {}
    with path.open() as stream:
        for row in csv.DictReader(stream):
            coord = int(row['dx_start_px']), int(row['y_start_px'])
            key = row['state'], row['tone'], row['frame']
            tile = tiles.setdefault(coord, {})
            if key in tile:
                raise ValueError('duplicate')
            tile[key] = float(row['q'])
    print('paired tiles', len(tiles))
    for state in states:
        def ab(t):
            return np.array([[tile[state,t,s] for tile in tiles.values()] for s in 'AB'])
        def summary(a):
            return ' '.join(f'{v:.3f}' for v in [a.mean(),np.abs(a).mean(),np.percentile(np.abs(a),95)])
        print(state, 'tone: mean, MAE, P95(abs), mean abs(A-B)')
        for tone in tones:
            a, b = ab(tone)
            print(tone, summary((a+b)/2), f'{np.abs(a-b).mean():.3f}')
        print('same-position differences: mean, MAE, P95(abs), MAE per A/B')
        for t,u in [('white','gray75'),('white','gray50'),('white','gray25'),
                    ('red','green'),('blue','green'),('blue','red'),('blue50','red50')]:
            a,b = ab(t)-ab(u)
            print(t,u,summary((a+b)/2),f'{np.abs(a).mean():.3f} {np.abs(b).mean():.3f}')
        # Hold out all half-code primary images. Compare the same per-tile
        # subtraction budget, fitted on full-code images only.
        train = np.stack([ab(t).mean(0) for t in tones[4:7]])
        test = np.stack([ab(t).mean(0) for t in tones[7:]])
        for name, pred in [('none',0),('white',ab('white').mean(0)),('common',np.median(train,0)),('individual',train)]:
            print('half-code held out',name,'MAE R G B',np.abs(test-pred).mean(1).round(3))
        for name, fit in [('white',ab('white')),('gray75',ab('gray75'))]:
            print(name,'-> gray50, opposite frame MAE',round(np.abs(ab('gray50')-fit[::-1]).mean(),3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv', type=Path)
    parser.add_argument('--extract', type=Path, help='re106 folder with ctrl and cal')
    args = parser.parse_args()
    if args.extract:
        extract(args.extract, args.csv)
    report(args.csv)
