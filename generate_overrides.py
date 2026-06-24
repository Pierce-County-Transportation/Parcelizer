# -*- coding: utf-8 -*-
"""
Created on Fri Aug 18 16:26:00 2023

@author: hannah.carson
"""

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

#os.chdir(r'C:\Users\hannah.carson\OneDrive - Resource Systems Group, Inc\PierceCounty\psrc_landuse_allocator\Task_landuse_allocator')
# Copy user inputs to and set up populationsim directory
wd = os.getcwd()
# capacity = pd.read_csv(r"C:\Users\hannah.carson\OneDrive - Resource Systems Group, Inc\PierceCounty\psrc_landuse_allocator\Task_landuse_allocator\lu_allocation_inputs\land_use\2044\pierce_parcel_capacity.csv")
# luvit = pd.read_csv(r"C:\Users\hannah.carson\OneDrive - Resource Systems Group, Inc\PierceCounty\psrc_landuse_allocator\Task_landuse_allocator\lu_allocation_inputs\land_use\2044\LUV-IT\LUV-it_TAZ_Summaries_2023.csv")
parcelFUT = pd.read_csv(r"lu_allocation_inputs\land_use\2050\parcels_urbansim.txt",delim_whitespace=True)
parcelBASE = pd.read_csv(r"lu_allocation_inputs\land_use\base\parcels_urbansim.txt",delim_whitespace=True)
# berk_hu_gdb = pd.read_csv(r"C:\Users\hannah.carson\OneDrive - Resource Systems Group, Inc\PierceCounty\psrc_landuse_allocator\Task_landuse_allocator\lu_allocation_inputs\land_use\2044\TAZ_Allocation_Alt1_20230821.csv")
berk_hu = pd.read_csv(r"lu_allocation_inputs\land_use\2050\Berk\TAZ Allocation Default_2026.csv")   ###########CHECK THIS  CHECK THIS  CHECK THIS  CHECK THIS ########################
#----------------parcelTAG_orig = pd.read_csv(r'lu_allocation_inputs\land_use\2044\Parcels_2044_TAGs.txt')
parcelTAG = pd.read_csv(r'lu_allocation_inputs\land_use\2050\parcels_urbansim_HCT_2050.csv')
# capacityTAZ = capacity.merge(parcelBASE[['PARCELID','TAZ_P','HH_P']], how = 'left', left_on = 'parcel_id', right_on = 'PARCELID').merge(parcelFUT[['parcelid','taz_p','hh_p']], left_on = 'PARCELID', right_on = 'parcelid')
# parcelTAZ = parcelFUT.groupby('taz_p',as_index = False).sum()

if 'parcel_id' in parcelTAG.columns:
	tag_parcel_id = 'parcel_id'
elif 'parcelid' in parcelTAG.columns:
	tag_parcel_id = 'parcelid'
else:
	raise KeyError("Expected parcel ID column ('parcel_id' or 'parcelid') in parcels_urbansim_HCT_2050.csv")

# berk_hu_check = berk_hu.merge(parcelTAZ[['taz_p','sfunits','mfunits','hh_p']],how = 'inner', left_on = 'Pierce TAZ', right_on = 'taz_p')
# berk_hu_check['Total HU Net Growth'] = berk_hu_check['Total HU Net Growth'].map(lambda n: int(n.replace(',','')))


override = parcelFUT.merge(parcelTAG[[tag_parcel_id,'RGS_Geo']], how = 'inner', left_on = 'parcelid', right_on = tag_parcel_id) #removed 'hhs_all' between parcel_id and RGS_Geo
city_only_taz = override.copy()
city_only_taz['city'] = 0
city_only_taz.loc[city_only_taz.RGS_Geo.isin(['Cities', 'City HCT']),'city'] = 1
city_only_taz = city_only_taz.groupby(['taz_p','city'],as_index = False)[['parcelid']].count()
city_only_taz_list = city_only_taz[(~city_only_taz.taz_p.duplicated()) & (city_only_taz.city == 1)].taz_p.unique()
override = override[(override.RGS_Geo.isin(['Cities', 'City HCT'])) & (~override.taz_p.isin(city_only_taz_list))]
override[['parcelid','hh_p','emptot_p']].to_csv(os.path.join(wd,'allocation_override.csv'), index = False)

future_city = parcelFUT.merge(parcelTAG[[tag_parcel_id,'RGS_Geo']], how = 'inner', left_on = 'parcelid', right_on = tag_parcel_id)  #removed 'hhs_all' between parcel_id and RGS_Geo
future_city = future_city[future_city.RGS_Geo.isin(['Cities', 'City HCT'])]
future_city = future_city.groupby('taz_p',as_index = False)[['hh_p','emptot_p']].sum()

base_rural = parcelBASE.merge(parcelTAG[[tag_parcel_id,'RGS_Geo']], how = 'inner', left_on = 'parcelid', right_on = tag_parcel_id)
base_rural = base_rural[~base_rural.RGS_Geo.isin(['Cities', 'City HCT'])]
base_rural = base_rural.groupby('taz_p',as_index = False)[['hh_p','emptot_p']].sum()

berk_hu = berk_hu[~berk_hu['Pierce TAZ'].isin(city_only_taz_list)]
berk_hu = berk_hu.merge(base_rural, how = 'left', left_on = 'Pierce TAZ', right_on = 'taz_p').merge(future_city, how = 'left', left_on = 'Pierce TAZ', right_on = 'taz_p')
berk_hu['appliedGrowth'] = berk_hu[['hh_p_x','hh_p_y','Total HU Net Growth']].sum(axis =1)
berk_hu['appliedGrowthemp'] = berk_hu[['emptot_p_x','emptot_p_y','Total Emp Net Growth']].sum(axis =1)
berk_hu[['Pierce TAZ','appliedGrowth','appliedGrowthemp']].to_csv(os.path.join(wd,'berk_taz_growth.csv'),index = False)
