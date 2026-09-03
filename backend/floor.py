import app.domain.solver as S
from app.api.data import generate_data
import app.api.data as D
from app.schemas.enums import CandidateStatus
generate_data()
si = S.prepare_solver_input(D._data_store)

valid=[w for c in si.windows.values() for d in c.values() for w in d
       if w.candidate_status==CandidateStatus.VALID]

# Feasibility floor: for each task, is there ANY valid window on its corridor
# that fits its duration? (ignoring train cost entirely)
print("=== Task feasibility by duration (no economic gate) ===")
infeas=0; feas=0
for t in si.tasks:
    tot=t.estimated_work_minutes+t.setup_minutes+t.clearance_minutes
    has=any(w.corridor_id==t.corridor_id and tot<=w.duration_minutes for w in valid)
    if has: feas+=1
    else:
        infeas+=1
        print(f"  INFEASIBLE {t.task_id} corridor={t.corridor_id} dur={tot}m "
              f"best_window={max([w.duration_minutes for w in valid if w.corridor_id==t.corridor_id] or [0])}m")
print(f"\nfeasible by duration: {feas}  infeasible-by-duration: {infeas}")

# Also: what's the max valid window duration per corridor
from collections import defaultdict
best=defaultdict(int)
for w in valid:
    best[w.corridor_id]=max(best[w.corridor_id], w.duration_minutes)
print("\nmax valid window duration by corridor (min):")
for c,mx in sorted(best.items()):
    print(f"  {c:14s} {mx:4d}")
