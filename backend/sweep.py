from app.api.data import generate_data
import app.api.data as D
from app.domain.solver import SolverInput, solve_weekly_plan, prepare_solver_input
from app.schemas.enums import CandidateStatus

generate_data()
base_si = prepare_solver_input(D._data_store)

# Show cost distribution by corridor and how many tasks are schedulable
from collections import defaultdict
valid=[w for c in base_si.windows.values() for d in c.values() for w in d
       if w.candidate_status==CandidateStatus.VALID]
bycor=defaultdict(list)
for w in valid:
    bycor[w.corridor_id].append(w.train_conflict_cost)
print("=== VALID window median conflict cost by corridor ===")
for c,cs in sorted(bycor.items(), key=lambda kv: sorted(kv[1])[len(kv[1])//2]):
    cs=sorted(cs)
    print(f"  {c:14s} med={cs[len(cs)//2]:7.0f}  n={len(cs):3d}")

print("\n=== tasks per corridor: median priority ===")
tc=defaultdict(list)
for t in base_si.tasks:
    tc[t.corridor_id].append(t.priority_score)
for c,ps in sorted(tc.items(), key=lambda kv: -len(kv[1])):
    ps=sorted(ps)
    print(f"  {c:14s} tasks={len(ps):2d} med_prio={ps[len(ps)//2]:5.1f}")
