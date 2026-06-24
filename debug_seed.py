import pandas as pd
import os

os.chdir('popsim_Interp_2025/data')

# Read seed households
sh = pd.read_csv('seed_households.csv')
sh['hh_id'] = sh['hhnum']
seed_11506 = sh[sh['hh_id'] == 11506]
print('Seed 11506 data:')
print(seed_11506[['hh_id', 'PUMA', 'REGION']])

# Check future controls
fc = pd.read_csv('future_controls.csv')
print(f'\nFuture controls shape: {fc.shape}')
print(f'Future controls has {len(fc)} rows')
print(f'Columns: {fc.columns.tolist()}')

# Check if PUMA is in future_controls
if 'PUMA' in fc.columns:
    puma_vals = fc['PUMA'].unique()
    print(f'PUMA values in future_controls: {puma_vals}')
else:
    print('PUMA column not in future_controls')

# Check geo_cross_walk
gcw = pd.read_csv('geo_cross_walk.csv')
print(f'\nGeo cross-walk shape: {gcw.shape}')
print(f'Geo cross-walk columns: {gcw.columns.tolist()}')
print('First few rows:')
print(gcw.head())
