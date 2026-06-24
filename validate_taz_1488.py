import csv

# Check if 1488 is in ALT4 user_allocation
ua_alt4='popsim_output_ALT4/data/user_allocation.csv'
with open(ua_alt4,'r',encoding='utf-8-sig',newline='') as f:
 r=csv.DictReader(f)
 z1488=[row for row in r if int(float(row['taz_id']))==1488]
print('TAZ 1488 in ALT4 user_allocation:', len(z1488)>0)
if z1488:
 print('  households:', z1488[0]['households'], 'persons:', z1488[0]['persons'])

# Check base parcel file for TAZ 1488
base=r'lu_allocation_inputs\land_use\2050\parcels_urbansim.txt'
print('\nBase parcel file - TAZ 1488:')
with open(base,'r',encoding='utf-8',newline='') as f:
 hdr=f.readline().strip().split()
 ip=hdr.index('parcelid'); it=hdr.index('taz_p'); ih=hdr.index('hh_p')
 rows_1488=[]
 for line in f:
  if not line.strip(): continue
  p=line.split()
  if int(float(p[it]))==1488:
   rows_1488.append((int(float(p[ip])), float(p[ih])))
print(f'  parcels with taz_p=1488: {len(rows_1488)}')
print(f'  total hh_p: {sum(r[1] for r in rows_1488):.0f}')
if rows_1488:
 print(f'  sample parcels (first 5): {rows_1488[:5]}')

# Check if parcel 792121 exists anywhere in base
print('\nBase parcel file - parcel 792121 (manual_xwalk -> 1488):')
with open(base,'r',encoding='utf-8',newline='') as f:
 hdr=f.readline().strip().split()
 ip=hdr.index('parcelid'); it=hdr.index('taz_p'); ih=hdr.index('hh_p')
 found=False
 for line in f:
  if not line.strip(): continue
  p=line.split()
  if int(float(p[ip]))==792121:
   print(f'  found: parcelid=792121, taz_p={int(float(p[it]))}, hh_p={float(p[ih]):.0f}')
   found=True
   break
if not found:
 print('  parcel 792121 not found in base')

# Check final output for TAZ 1488
final=r'popsim_output_ALT4\output\parcels_urbansim.txt'
print('\nALT4 final output - TAZ 1488:')
with open(final,'r',encoding='utf-8',newline='') as f:
 hdr=f.readline().strip().split()
 ip=hdr.index('parcelid'); it=hdr.index('taz_p'); ih=hdr.index('hh_p')
 rows_1488=[]
 for line in f:
  if not line.strip(): continue
  p=line.split()
  if int(float(p[it]))==1488:
   rows_1488.append((int(float(p[ip])), float(p[ih])))
print(f'  parcels with taz_p=1488: {len(rows_1488)}')
print(f'  total hh_p: {sum(r[1] for r in rows_1488):.0f}')
if rows_1488:
 print(f'  sample parcels (first 5): {rows_1488[:5]}')

# Also validate mystery TAZ 2707 in base
print('\n--- Validation: Mystery TAZ 2707 ---')
print('Base parcel file - TAZ 2707:')
base_2707_hh=0
with open(base,'r',encoding='utf-8',newline='') as f:
 hdr=f.readline().strip().split()
 ip=hdr.index('parcelid'); it=hdr.index('taz_p'); ih=hdr.index('hh_p')
 count=0
 for line in f:
  if not line.strip(): continue
  p=line.split()
  if int(float(p[it]))==2707 and float(p[ih])>0:
   base_2707_hh += float(p[ih])
   count+=1
   if count<=3:
    print(f'  parcelid={int(float(p[ip]))}, hh_p={float(p[ih]):.0f}')
 if count>3:
  print(f'  ... and {count-3} more')
print(f'  total hh_p for TAZ 2707: {base_2707_hh:.0f}')
