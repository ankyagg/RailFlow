from app.api.data import generate_data
import app.api.data as D
from collections import Counter
generate_data()
s=D._data_store
movs=s["movements"]
cors=[c["corridor_id"] for c in s["corridors"]]
print("corridors:", cors)
print("total movements:", len(movs))
from datetime import date
d0=min(m.service_date for m in movs)
print("\nHourly occupancy for", cors[0], "on", d0)
sub=[m for m in movs if m.corridor_id==cors[0] and m.service_date==d0]
print("movements that day:", len(sub))
hrs=Counter()
for m in sub:
    h=m.entry_time.hour
    hrs[h]+=1
for h in range(24):
    print(f"  {h:02d}:00  {'#'*hrs.get(h,0)}{'' if hrs.get(h,0) else '(free)'}  {hrs.get(h,0)}")
