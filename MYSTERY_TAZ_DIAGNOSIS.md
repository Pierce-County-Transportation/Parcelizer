# Mystery TAZ Diagnosis: Missing Zones with Households in Final Parcels Output

## Finding
The `popsim_output_ALT4` scenario contains **2,498 TAZs with households** that are **NOT present in its user_allocation.csv** file (which only specifies 949 zones).

17 of these missing TAZs are represented by a **single parcel each with 100+ households**:

| TAZ ID | Parcels | Households | Parcel ID |
|--------|---------|------------|-----------|
| 2707   | 1       | 787        | 124044    |
| 2555   | 1       | 591        | 579964    |
| 357    | 1       | 399        | 816426    |
| 3195   | 1       | 325        | 433349    |
| 2235   | 1       | 305        | 498623    |
| 2128   | 1       | 299        | 63163     |
| 2060   | 1       | 267        | 579513    |
| (and 10 more with 100-210 households) | | |

## Root Cause
The allocation scripts preserve households for zones **not listed in user_allocation.csv**:

### Code Flow (allocate_hh.py):

1. **Line 37**: Load `user_allocation.csv` 
   ```python
   df_allocate = pd.read_csv(popsim_run_dir_path/'data'/'user_allocation.csv')
   ```

2. **Line 49**: Merge only updates zones in `user_allocation.csv`
   ```python
   df = df_allocate[col_list].merge(df, how='left', on='taz_id')
   # This left-merge keeps only rows where taz_id exists in user_allocation.csv
   ```

3. **Line 152**: Household allocation loops only over synthesized zones (which come from PopulationSim, which itself only runs for zones in the controls derived from user_allocation.csv)

4. **Line 217–218**: Parcel HH values updated only for zones that were in the synthetic output:
   ```python
   new_parcel_df.loc[new_parcel_df.taz_p.isin(updated_taz),'hh_p'] = ...
   new_parcel_df.loc[~new_parcel_df.taz_p.isin(updated_taz),'hh_p'] = ... # RETAINS BASE
   ```

5. **Result**: Zones not in `user_allocation.csv` keep their **base parcel file household values** unchanged

## Why This Happens

The input parcel file (`lu_allocation_inputs\land_use\2050\parcels_urbansim.txt`) contains households for **all 3000+ TAZs** in the region. When you specify only 949 zones in `user_allocation.csv` for ALT4:

- ✅ Those 949 zones get re-synthesized and re-allocated based on PopulationSim
- ❌ The remaining ~2,500+ zones are **never reprocessed**
- ✅ Their base parcel `hh_p` values are copied as-is to the final output

## How to Verify
Check the base parcel file for these mystery TAZs:

```powershell
$base = Import-Csv 'lu_allocation_inputs\land_use\2050\parcels_urbansim.txt' -Delimiter ' '
$base | Where-Object { $_.taz_p -in @(2707, 2555, 357) } | Select-Object parcelid, taz_p, hh_p
```

You'll find these exact parcel/TAZ/HH_P combinations in the base parcel file.

## Solutions

1. **To clear unmodified zones**: Include all TAZs (even at zero households) in `user_allocation.csv`
   
2. **To selectively zero**: Add missing zones to `user_allocation.csv` with `households=0` and `persons=0`
   
3. **To validate**: After `generate_controls.py`, audit `popsim_output_ALT4/data/user_allocation.csv` to ensure it includes all TAZs you want to control

## Related Config Settings
- `allocation_only`: When `FALSE` (as configured), PopulationSim is re-run, affecting only listed zones
- `update_existing_h5`: `TRUE` means only study-area zones replace old H5 records; others persist unchanged
- `manual_xwalk`: Your config includes 3 parcel→TAZ remaps (792121→1488, 791910→1000, 938155→996) — verify these don't collide with unmodified zones
