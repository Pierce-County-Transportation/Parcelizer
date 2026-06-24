#Copyright [2022] [Puget Sound Regional Council]

#Licensed under the Apache License, Version 2.0 (the "License");
#you may not use this file except in compliance with the License.
#You may obtain a copy of the License at

#    http://www.apache.org/licenses/LICENSE-2.0

#Unless required by applicable law or agreed to in writing, software
#distributed under the License is distributed on an "AS IS" BASIS,
#WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#See the License for the specific language governing permissions and
#limitations under the License.

import os
import shutil
import geopandas as gpd
import pandas as pd
import numpy as np
from shapely import wkt
from shapely.geometry import Point
import sys
import yaml
import subprocess
import h5py
from pathlib import Path


def fail(msg):
    print("ERROR: {}".format(msg))
    sys.exit(1)


def require_path(path_obj, label):
    if not path_obj.exists():
        fail("Missing {} at {}".format(label, path_obj))

# Copy user inputs to and set up populationsim directory
config = yaml.safe_load(open("config.yaml"))
popsim_run_dir_path = Path(config['output_dir'])
print("Starting allocate_hh.py with output_dir={}".format(popsim_run_dir_path))
if not popsim_run_dir_path.exists():
    fail("Configured output_dir does not exist. Run generate_controls.py first. Path: {}".format(popsim_run_dir_path))
require_path(popsim_run_dir_path/'configs', "PopulationSim configs directory")
require_path(popsim_run_dir_path/'data', "PopulationSim data directory")
require_path(popsim_run_dir_path/'output', "PopulationSim output directory")

shutil.copyfile('populationsim_settings.yaml', popsim_run_dir_path/'configs'/'settings.yaml')
#shutil.copyfile('populationsim_settings_mp.yaml', popsim_run_dir_path/'configs'/'settings_mp.yaml')
shutil.copyfile('controls.csv', popsim_run_dir_path/'configs'/'controls.csv')

# Set up other paths
land_use_path = Path(config['input_land_use_path'])
require_path(land_use_path, "input_land_use_path directory")
require_path(land_use_path/'parcels_urbansim.txt', "base parcel file")
require_path(land_use_path/'hh_and_persons.h5', "base synthetic population file")
require_path(popsim_run_dir_path/'data'/'user_allocation.csv', "user_allocation.csv")
df_allocate = pd.read_csv(popsim_run_dir_path/'data'/'user_allocation.csv')

update_persons_flag = config.get('update_persons', config.get('update_person', False))
if 'update_persons' not in config and 'update_person' in config:
    print("WARNING: config uses legacy key 'update_person'. Consider renaming it to 'update_persons'.")

if not config['allocation_only']:
    # Update controls from allocation file before running popsim:
    if config['update_hh'] or update_persons_flag:
        df = pd.read_csv(popsim_run_dir_path/'data'/'future_controls.csv')
        col_list = ['taz_id']
        if config['update_hh']:
            col_list += ['households']
        if update_persons_flag:
            col_list += ['persons']

        df = df_allocate[col_list].merge(df, how='left', on='taz_id')   # Join only zones from user_allocation.csv

        # for zones without existing distributions and user-specified targets, use regional averages
        update_tazs = df['taz_id']
        
        # Use average household size of 2.0 if number of persons not specified in user_allocation.csv
        df.loc[(df['taz_id'].isin(update_tazs)) &((df['persons'].isna()) |(df['persons'] == 0)), 'persons'] = df['households']*config['average_hh_size']

        # regional household totals for control calculations
        tot_hh = df.loc[df['taz_id'].isin(update_tazs), 'hh_taz_weight'].sum()
        tot_person = df.loc[df['taz_id'].isin(update_tazs), 'pers_taz_weight'].sum()

        for col in config['household_cols']:
            print(col, tot_hh, df[col].sum()/tot_hh)
            df.loc[df['taz_id'].isin(update_tazs), col] = (df['households']*(df[col].sum()/tot_hh)).astype('int')
        for col in config['person_cols']:
            print(col)
            df.loc[df['taz_id'].isin(update_tazs), col] = (df['persons']*(df[col].sum()/tot_person)).astype('int')

        if config['update_hh']:
            df['hh_taz_weight'] = df['households'].copy()
            df.drop(['households'], axis=1, inplace=True)
        if update_persons_flag:
            df['pers_taz_weight'] = df['persons'].copy()
            df.drop(['persons'], axis=1, inplace=True)

        ## Enforce integers
        df.fillna(0, inplace = True)
        df = df.astype('int')
        df.to_csv(popsim_run_dir_path/'data'/'future_controls.csv', index=False)

    # Delete pipeline cache so populationsim reads updated inputs fresh
    pipeline_cache = popsim_run_dir_path/'output'/'pipeline.h5'
    if os.path.exists(pipeline_cache):
        os.remove(pipeline_cache)

    # Run populationsim with controls for study area and persist full output to log
    popsim_log_path = popsim_run_dir_path/'output'/'populationsim_run.log'
    with open(popsim_log_path, 'w') as popsim_log:
        returncode = subprocess.call(
            [sys.executable, 'run_populationsim.py', '-w', config['output_dir']],
            stdout=popsim_log,
            stderr=subprocess.STDOUT
        )
    print("PopulationSim log written to {}".format(popsim_log_path))
    if returncode != 0:
        print("PopulationSim run failed with exit code {}. Skipping parcelization outputs in {} (parcels_urbansim.txt and hh_and_persons.h5).".format(returncode, popsim_run_dir_path/'output'))
        try:
            with open(popsim_log_path, 'r') as popsim_log:
                log_lines = popsim_log.readlines()
            print("Last 40 lines of PopulationSim log:")
            for line in log_lines[-40:]:
                print(line.rstrip())
        except Exception:
            pass
        sys.exit(1)

synthetic_hh_path = popsim_run_dir_path/'output'/'synthetic_households.csv'
synthetic_persons_path = popsim_run_dir_path/'output'/'synthetic_persons.csv'
if not synthetic_hh_path.exists() or not synthetic_persons_path.exists():
    print("ERROR: PopulationSim completed but required synthetic outputs were not found.")
    print("Expected: {}".format(synthetic_hh_path))
    print("Expected: {}".format(synthetic_persons_path))
    print("Check PopulationSim log at {}".format(popsim_run_dir_path/'output'/'populationsim_run.log'))
    sys.exit(1)
else:
    print("Found synthetic outputs:")
    print("  - {}".format(synthetic_hh_path))
    print("  - {}".format(synthetic_persons_path))

# Load data
parcels = pd.read_csv(land_use_path/'parcels_urbansim.txt', delim_whitespace=True)
if config['manual_xwalk'] is not None:
    parcel_manual_dict = config['manual_xwalk']
    parcels['updated_taz'] = parcels['parcelid'].map(parcel_manual_dict)
    parcels['taz_p'] = np.where(~parcels.updated_taz.isna(), parcels.updated_taz, parcels.taz_p)
    parcels = parcels.drop('updated_taz',axis = 1)
parcels.columns = [col.lower() for col in parcels.columns]
synth_hhs = pd.read_csv(synthetic_hh_path)
synth_persons = pd.read_csv(synthetic_persons_path)
manual_override = False
use_capacities = config['use_capacities']
if config['allocation_override'] is not None:
    override = pd.read_csv(popsim_run_dir_path/'..'/config['allocation_override'])
    override = override.merge(parcels[['parcelid','taz_p']], how = 'left', on = 'parcelid')
    manual_override = True
if config['parcel_weights'] is not None:
    emp_cols = ['empedu_p', 'empfoo_p', 'empgov_p', 'empind_p', 'empmed_p','empofc_p', 'empoth_p', 'empret_p', 'emprsc_p', 'empsvc_p']

    pcl_wgt = pd.read_csv(popsim_run_dir_path/'..'/config['parcel_weights'])
    pcl_wgt['weight'] = pcl_wgt['weight'] +1
    parcels = parcels.merge(pcl_wgt, how = 'left', on = 'parcelid')
    parcels = parcels.fillna(1)
    parcels['hh_p'] = parcels['hh_p']*(parcels['weight'])
    parcels['hh_p'] = parcels['hh_p'].apply(round)
    parcels[emp_cols] = parcels[emp_cols].multiply(parcels['weight'], axis = 'index')
    parcels[emp_cols] = parcels[emp_cols].apply(round)# Load persons and households table from model run
# This file will be modified/replaced by new results from synthetic households 
myh5 = h5py.File(land_use_path/'hh_and_persons.h5','r')
old_h5_hh = pd.DataFrame()
for col in myh5['Household'].keys():
    old_h5_hh[col] = myh5['Household'][col][:]

old_h5_person = pd.DataFrame()
for col in myh5['Person'].keys():
    old_h5_person[col] = myh5['Person'][col][:]

# Households from the newly generated synthetic household file are allocated to parcels
# based on existing household distributions with TAZs. Parcels with more households are more likely
# to recieve new households (within a TAZ).
df_list = []
if use_capacities and ('hh_u' not in parcels.columns):
   print("No Capacities set, please include the column 'hh_u' in the parcel file to indicate the housing capacity")
   sys.exit()
elif not use_capacities:
    parcels['hh_u'] = 0

# Pre-flight check: verify override totals don't exceed synthesized HH counts per TAZ
if manual_override:
    override_hh_by_taz = override.groupby('taz_p')['hh_p'].sum().reset_index()
    override_hh_by_taz.columns = ['taz_id', 'override_hh_total']
    synth_hh_by_taz = synth_hhs.groupby('taz_id').size().reset_index(name='synthesized_hh')
    check = override_hh_by_taz.merge(synth_hh_by_taz, on='taz_id', how='left')
    check['deficit'] = check['override_hh_total'] - check['synthesized_hh']
    violations = check[check['deficit'] > 0]
    if len(violations) > 0:
        print("\nERROR: Override HH totals exceed synthesized HH counts for {} TAZ(s).".format(len(violations)))
        print("Increase 'households' in user_allocation.csv for these TAZs by at least the deficit shown:")
        print(violations[['taz_id','override_hh_total','synthesized_hh','deficit']].to_string(index=False))
        print("\nThe override values were generated from base parcel data (generate_overrides.py).")
        print("They represent a minimum HH floor - the TAZ must be allocated at least that many households.")
        sys.exit(1)
    print("Pre-flight override check passed: all TAZ override totals are within synthesized HH counts.")

for taz in synth_hhs['taz_id'].unique():
    # Select all of the newly generated synthetic households assigned to a TAZ
    taz_df = synth_hhs[synth_hhs['taz_id']==taz][['taz_id', 'hh_id', 'household_id']]
    taz_parcels = parcels.loc[parcels['taz_p']==taz]
    if use_capacities:
        taz_parcels.loc[(taz_parcels['hh_u'] > 0) & (taz_parcels['hh_p'] == 0), 'hh_p'] = .0001
    if taz_parcels['hh_p'].sum()==0:
        # if no exisiting HHs in TAZ, assign uniform distribution; one hh for each parcel
        taz_parcels['hh_p'] = 1
    if manual_override:
        for parcel in override[override.taz_p == taz].parcelid.unique():
            parcel_override_val = override.loc[override['parcelid'] == parcel].hh_p.item()
            if np.isnan(parcel_override_val):
                continue
            try:
                parcel_override = taz_df.sample(parcel_override_val, random_state = 5)
            except:
                print("Check that manual override in parcel {} does not exceed total households in TAZ {}".format(parcel, taz))
                sys.exit()
            parcel_override['parcelid'] = parcel
            parcel_override['taz_p'] = taz
            df_list.append(parcel_override)
            taz_df = taz_df[~(taz_df.household_id.isin(parcel_override.household_id.unique()))]
            taz_parcels = taz_parcels[~(taz_parcels.parcelid == parcel)]
            
    # Select all parcels in the TAZ with households 
    taz_parcels = taz_parcels[taz_parcels['hh_p']>0][['taz_p', 'hh_p','hh_u', 'parcelid']]
    # Create records for each household as their constraint
    if use_capacities:
        taz_parcels = taz_parcels.loc[taz_parcels.index.repeat(taz_parcels['hh_u'])]
    else:
        taz_parcels = taz_parcels.loc[taz_parcels.index.repeat(taz_parcels['hh_p'])]

    # Return a random sample from the parcels equal to the original number of households in the taz
    try:
        if use_capacities:
            taz_parcels = taz_parcels.sample(len(taz_df), replace = False, weights = taz_parcels['hh_p'], random_state = 5)
        else:
            taz_parcels = taz_parcels.sample(len(taz_df), replace = True, random_state = 5)
    except:
        print("Not enough household units in TAZ {}. Please adjust inputs".format(taz))
        print(taz_parcels[['parcelid','taz_p','hh_p']])
        sys.exit()
    # merge HHs and their new parcels
    taz_parcels.reset_index(inplace=True)
    taz_df.reset_index(inplace=True)
    taz_df = taz_df.merge(taz_parcels, how='left', left_index=True, right_index=True)
    df_list.append(taz_df)

hh_parcels_df = pd.concat(df_list)
updated_taz = hh_parcels_df.taz_id.unique()
new_parcel_hhs_total = hh_parcels_df['parcelid'].value_counts()

#create empty TAZs
empty_hh_taz = df_allocate[df_allocate.households ==0].taz_id.unique()

#############################
# Update Parcel file
#############################
new_parcel_df = parcels.copy()
df = pd.DataFrame(new_parcel_hhs_total)
df.columns = ['new_hh']
df.index.name = 'parcelid'
new_parcel_df = new_parcel_df.merge(df, left_on='parcelid', right_index=True, how='left')
# new_parcel_df['hh_p'] = new_parcel_df['new_hh'].fillna(new_parcel_df['hh_p'])
new_parcel_df.loc[new_parcel_df.taz_p.isin(updated_taz),'hh_p'] = new_parcel_df['new_hh'].fillna(0)
new_parcel_df.loc[~new_parcel_df.taz_p.isin(updated_taz),'hh_p'] = new_parcel_df['new_hh'].fillna(new_parcel_df['hh_p'])
new_parcel_df.drop('new_hh', axis=1, inplace=True)
new_parcel_df.loc[new_parcel_df.taz_p.isin(empty_hh_taz),'hh_p'] = 0

# Update employment
if config['update_jobs']:
    df_allocate = pd.read_csv(popsim_run_dir_path/'data'/'user_allocation.csv')
    empty_employment_taz = df_allocate[df_allocate.employment == 0].taz_id.unique()

    df_allocate = df_allocate[df_allocate['employment'] > 0]
    emp_cols = ['empedu_p', 'empfoo_p', 'empgov_p', 'empind_p', 'empmed_p','empofc_p', 'empoth_p', 'empret_p', 'emprsc_p', 'empsvc_p']
    df_list = []
    for taz in df_allocate['taz_id'].unique():
        # Select all parcels in the zones
        df = new_parcel_df[new_parcel_df['taz_p'] == taz].copy()
        if manual_override:
            for parcel in override[override.taz_p == taz].parcelid.unique():
                parcel_override_val = override.loc[override['parcelid'] == parcel].emptot_p.item()
                if np.isnan(parcel_override_val):
                    continue
                df_override = new_parcel_df[new_parcel_df['parcelid'] == parcel].copy()
                new_total = float(parcel_override_val)
                denom = float(df_override['emptot_p'].sum())

                if np.isfinite(denom) and denom > 0:
                    emp_factor = new_total/denom
                    new_parcel_df.loc[df_override.index, emp_cols] = (df_override[emp_cols]*emp_factor).round()
                else:
                    # No existing jobs on this parcel; seed sector shares from regional totals.
                    regional_sector = new_parcel_df[emp_cols].sum()
                    regional_total = float(regional_sector.sum())
                    if np.isfinite(regional_total) and regional_total > 0:
                        seeded = (regional_sector*(new_total/regional_total)).round()
                    else:
                        seeded = pd.Series(0, index=emp_cols)
                    new_parcel_df.loc[df_override.index, emp_cols] = seeded.values

                df = df[~df.parcelid.isin([parcel])]
                df_allocate.loc[df_allocate['taz_id'] == taz, 'employment'] = df_allocate['employment'] - parcel_override_val
                
        if df['emptot_p'].sum() > 0:
            # For zones with existing distribution, scale jobs based on existing distribution across sectors
            new_total = df_allocate[df_allocate['taz_id'] == taz]['employment']
            emp_factor = (new_total/df['emptot_p'].sum()).values[0]
            new_parcel_df.loc[df.index, emp_cols] = (df[emp_cols]*emp_factor).round()
# Note: due to rounding the exact totals will not perfectly match the emptot_p specified, but will be close
        else:
            # For zones without any distribution scale jobs across sectors using regional distributions
            # Use an even distribution across all parcels
            new_total = df_allocate[df_allocate['taz_id'] == taz]['employment']

            # Iterate through each parcel and sector and assign jobs as uniformly as possible
            emp_factor = (new_total/new_parcel_df['emptot_p'].sum()).values[0]
            # FIXME: iterating is slow, but we should only have to use it sparingly since most controls should already work off existing job distributions
            for col in emp_cols:
                new_parcel_df[col] = new_parcel_df[col].fillna(0)
                # total jobs by sector
                jobs_to_assign = (new_total*(new_parcel_df[col].sum()/new_parcel_df['emptot_p'].sum())).round().astype('int').values[0]
                if len(new_parcel_df.loc[new_parcel_df['taz_p'] == taz]) > 0:
                    while jobs_to_assign > 0:
                        if jobs_to_assign <= len(new_parcel_df.loc[new_parcel_df['taz_p'] == taz]):
                            # Fewer or equal jobs than parcels in zone; assign jobs to the first parcels in the df
                            new_parcel_df.loc[new_parcel_df[new_parcel_df['taz_p'] == taz][0:jobs_to_assign].index, col] = new_parcel_df[col] + 1
                            jobs_to_assign = 0
                        else:
                            # More jobs than parcels; iterate until all sector jobs are placed
                            new_parcel_df.loc[new_parcel_df['taz_p'] == taz, col] = new_parcel_df[col] + 1
                            jobs_to_assign = jobs_to_assign - len(new_parcel_df.loc[new_parcel_df['taz_p'] == taz])
                else:
                    print("No parcels in TAZ {}, please check inputs".format(taz))
                    sys.exit()

# Update parcel columns with these new totals
new_parcel_df['emptot_p'] = new_parcel_df[emp_cols].sum(axis=1)
new_parcel_df[emp_cols] = new_parcel_df[emp_cols].fillna(0)

# Integerize all cols
int_cols = new_parcel_df.columns.drop(['xcoord_p','ycoord_p'])
new_parcel_df[int_cols] = new_parcel_df[int_cols].astype('int')

#empty employment
new_parcel_df.loc[new_parcel_df.taz_p.isin(empty_employment_taz),emp_cols + ['emptot_p']] = 0

if new_parcel_df.hh_u.sum()==0:
    new_parcel_df.hh_u = new_parcel_df.hh_p

parcel_output_path = popsim_run_dir_path/'output'/'parcels_urbansim.txt'
new_parcel_df.to_csv(parcel_output_path, sep=' ', index=False)
print("Wrote parcel output: {}".format(parcel_output_path))

#############################
# Update Household attributes
#############################
# See this link for converting to DaySim foramt http://twiki/Data/ParcelizingHouseholds
# Merge synthetic household data to newly parcelized houeshold data 
# Reformat to add as H5 info for household and persons
df_hh = hh_parcels_df.merge(synth_hhs, on='household_id', how='left')

df_hh = df_hh.rename(columns={'parcelid': 'hhparcel','taz_p': 'hhtaz', 
                        'NP': 'hhsize', 'HINCP': 'hhincome'})

# Set new household ID starting from highest value in existing H5
df_hh['hhno'] = range(old_h5_hh['hhno'].max()+1, old_h5_hh['hhno'].max()+len(df_hh)+1)

# Own/rent assigned based on seed household tenure data
hownrent_map = {
    1: 1,    # owned with mortage -> owned
    2: 1,    # owned free and clear -> owned
    3: 2,    # rented
    4: 3    # occupied without paying rent -> other
    }
df_hh['hownrent'] = df_hh['TEN'].map(hownrent_map)

# Housing type assumed based on share of single-family versus multifamily
# This field is unused in Daysim; this should be improved if this variable is ever used in the models
df_hh = df_hh.merge(parcels[['parcelid','sfunits','mfunits']], left_on='hhparcel', right_on='parcelid')
df_hh['hrestype'] = 1    # Default of single family residence
df_hh.loc[df_hh['mfunits'] > df_hh['sfunits'],'hrestype'] = 3    # condo/apartment

df_hh['hhexpfac'] = 1
df_hh[['hrestype','hownrent']] = -1

########################
# Update person attributes
########################

# Relate PUMS attributes to Daysim variables

# columns required: pagey, pgend, pno, pptyp, pwtyp, pstyp
empty_fields = ['pdairy','ppaidprk','pspcl','pstaz','ptpass','puwarrp',
                'puwdepp','puwmode','pwpcl','pwtaz','prace']
new_person_df = synth_persons.copy()

# Set empty fields to -1 and psexpfac to 1.0
new_person_df[empty_fields] = -1
new_person_df['psexpfac'] = 1.0

# These columns can be directly translated
new_person_df.rename(columns={'AGEP': 'pagey',    # integer age value
                               'SEX': 'pgend',    # gender 1: male, 2: female
                               'per_num': 'pno'    # person number within household
                               }, inplace=True)

# Worker type
# Get worker type based on usual hours worker per week (WKHP from PUMS)
# Assume less than 35 as part-time 
new_person_df.loc[new_person_df['WKHP'] == 0, 'pwtyp'] = 0    # not a worker
new_person_df.loc[new_person_df['WKHP'] >= 35 ,'pwtyp'] = 1    # full-time worker
new_person_df.loc[(new_person_df['WKHP'] < 35) & (new_person_df['WKHP'] > 0) ,'pwtyp'] = 2    # part-time worker

# Student type
new_person_df.loc[new_person_df['SCH'] == 1, 'pstyp'] = 0    # Not a student
new_person_df.loc[((new_person_df['SCH'] > 1) & (new_person_df['pwtyp'].isin([0,2]))), 'pstyp'] = 1    # student & not a full-time worker -> full-time student
new_person_df.loc[((new_person_df['SCH'] > 1) & (new_person_df['pwtyp'] == 1)), 'pstyp'] = 2    # student & full-time job -> part-time student
# If no SCH information, set to 0 (not a student); this occurs for people of pagey 0-2
new_person_df.loc[new_person_df['SCH'] == 0, 'pstyp'] = 0

# Person type, based on employment, age, school status
new_person_df.loc[new_person_df['pwtyp'] == 1, 'pptyp'] = 1    # Full time worker
new_person_df.loc[new_person_df['pwtyp'] == 2, 'pptyp'] = 2    # Part time worker
new_person_df.loc[(new_person_df['pwtyp'] == 0) & (new_person_df['pagey'] >= 65), 'pptyp'] = 3    # Non working adult age 65+
new_person_df.loc[(new_person_df['pwtyp'] == 0) & (new_person_df['pagey'] < 65), 'pptyp'] = 4    # Non working adult age<65
new_person_df.loc[(new_person_df['pstyp'] > 0) & (new_person_df['SCHG'].isin([15,16])), 'pptyp'] = 5    # University student
new_person_df.loc[(new_person_df['pstyp'] > 0) & 
                  (new_person_df['SCHG'].isin([11,12,13,14]) &
                  (new_person_df['pagey'] >= 16)), 'pptyp'] = 6     # High school student age 16+
new_person_df.loc[(new_person_df['pagey'] >= 5) & (new_person_df['pagey'] < 16), 'pptyp'] = 7     # Child age 5-15
new_person_df.loc[(new_person_df['pagey'] < 5) & (new_person_df['pagey'] < 16), 'pptyp'] = 8    # Child age 0-4

# Race
# white_non_hispanic 
new_person_df.loc[(new_person_df.RAC1P == 1) & (new_person_df.HISP<2), 'prace'] = 1
# black_non_hispanic
new_person_df.loc[(new_person_df.RAC1P == 2) & (new_person_df.HISP<2), 'prace'] = 2
# asian_non_hispanic
new_person_df.loc[(new_person_df.RAC1P==6) & (new_person_df.HISP<2), 'prace'] = 3
# other_non_hispanic
new_person_df.loc[(new_person_df.RAC1P != 1) & (new_person_df.RAC1P != 2) & (new_person_df.RAC1P != 6) & (new_person_df.RAC1P != 9) & (new_person_df.HISP<2), 'prace'] = 4
# two_or_more_races_non_hispanic
new_person_df.loc[(new_person_df.RAC1P==9) & (new_person_df.HISP<2), 'prace'] = 5
# white_hispanic
new_person_df.loc[(new_person_df.RAC1P == 1) & (new_person_df.HISP>1), 'prace'] = 6
# non_white_hispanic
new_person_df.loc[(new_person_df.RAC1P != 1) & (new_person_df.HISP>1), 'prace'] = 7

# Get associated household ID
new_person_df = new_person_df.merge(df_hh[['household_id','hhno']], on='household_id', how='left')

####################
# Write results to H5
####################

# When working with a small study area, only household and person records in study area will be updated
# Existing records from hh_persons.h5 from other areas will be unchanged
# In cases where we want to update a full region we can turn this off and export all records as a new h5
if config['update_existing_h5']:    
    export_hh_df = old_h5_hh[~old_h5_hh['hhtaz'].isin(df_hh['hhtaz'])]
    export_hh_df = export_hh_df.append(df_hh[export_hh_df.columns])

    # Select persons from households within the final export list
    export_person_df = old_h5_person[old_h5_person['hhno'].isin(export_hh_df['hhno'])]
    export_person_df = export_person_df.append(new_person_df[old_h5_person.columns])
else:
    export_hh_df = df_hh.copy()
    export_person_df = new_person_df.copy()

#remove households if TAZ is empty
export_hh_df = export_hh_df[~export_hh_df.hhtaz.isin(empty_hh_taz)]
export_person_df = export_person_df[export_person_df.hhno.isin(export_hh_df.hhno.unique())]

# Write to h5 file
# Delete file if exists
if os.path.exists(popsim_run_dir_path/'output'/'hh_and_persons.h5'):
    os.remove(popsim_run_dir_path/'output'/'hh_and_persons.h5')

h5_output_path = popsim_run_dir_path/'output'/'hh_and_persons.h5'
out_h5 = h5py.File(h5_output_path,'w')
for key in ['Person','Household']:
    out_h5.create_group(key)
for col in myh5['Person'].keys():
    out_h5['Person'][col] = export_person_df[col].astype('int').values
for col in myh5['Household'].keys():
    out_h5['Household'][col] = export_hh_df[col].astype('int').values

out_h5.close()
print("Wrote synthetic population output: {}".format(h5_output_path))