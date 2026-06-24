import pandas as pd
import yaml
from pathlib import Path

cfg = yaml.safe_load(open('config.yaml'))
input_path = Path(cfg['input_land_use_path']) / 'parcels_urbansim.txt'
output_path = Path('popsim_Interp_2025') / 'output' / 'parcels_urbansim.txt'

print('INPUT :', input_path)
print('OUTPUT:', output_path)

if not input_path.exists():
    raise FileNotFoundError('Missing input file: {}'.format(input_path))
if not output_path.exists():
    raise FileNotFoundError('Missing output file: {}'.format(output_path))

inp = pd.read_csv(input_path, sep=r'\s+')
out = pd.read_csv(output_path, sep=r'\s+')
inp.columns = [c.lower() for c in inp.columns]
out.columns = [c.lower() for c in out.columns]

if 'parcelid' not in inp.columns or 'parcelid' not in out.columns:
    raise KeyError('parcelid column missing in one of the files')

print('\n=== SHAPE ===')
print('input rows/cols :', inp.shape)
print('output rows/cols:', out.shape)

inp_ids = set(inp['parcelid'])
out_ids = set(out['parcelid'])
print('\n=== PARCEL ID COVERAGE ===')
print('only in input :', len(inp_ids - out_ids))
print('only in output:', len(out_ids - inp_ids))

common_cols = [c for c in inp.columns if c in out.columns]
num_cols = [
    c for c in common_cols
    if c != 'parcelid'
    and pd.api.types.is_numeric_dtype(inp[c])
    and pd.api.types.is_numeric_dtype(out[c])
]

m = inp[common_cols].merge(out[common_cols], on='parcelid', how='inner', suffixes=('_in', '_out'))
print('matched parcels:', len(m))

print('\n=== COLUMN-LEVEL DIFFERENCES (numeric only) ===')
diff_stats = []
for c in num_cols:
    d = m[c + '_out'] - m[c + '_in']
    changed = int((d != 0).sum())
    if changed > 0:
        diff_stats.append((c, changed, float(d.sum()), float(d.min()), float(d.max())))

if not diff_stats:
    print('No numeric column differences found on matched parcels.')
else:
    diff_stats.sort(key=lambda x: x[1], reverse=True)
    for c, changed, s, mn, mx in diff_stats:
        print('{:<12s} changed={:7d}  sum_delta={:12.3f}  min_delta={:10.3f}  max_delta={:10.3f}'.format(c, changed, s, mn, mx))

for key in ['hh_p', 'emptot_p', 'hh_u']:
    if key in num_cols:
        d = m[key + '_out'] - m[key + '_in']
        print('\nTOTAL {} input={:.3f} output={:.3f} delta={:.3f}'.format(
            key, m[key + '_in'].sum(), m[key + '_out'].sum(), d.sum()
        ))

score = pd.Series(0.0, index=m.index)
for key in ['hh_p', 'emptot_p']:
    if key in num_cols:
        score += (m[key + '_out'] - m[key + '_in']).abs()

if float(score.sum()) > 0:
    idx = score.sort_values(ascending=False).head(15).index
    top = m.loc[idx, ['parcelid']].copy()
    for key in ['hh_p', 'emptot_p', 'taz_p']:
        if key in num_cols:
            top[key + '_in'] = m.loc[idx, key + '_in'].values
            top[key + '_out'] = m.loc[idx, key + '_out'].values
            top[key + '_delta'] = top[key + '_out'] - top[key + '_in']
    print('\n=== TOP 15 PARCEL CHANGES (|hh_p|+|emptot_p|) ===')
    print(top.to_string(index=False))
