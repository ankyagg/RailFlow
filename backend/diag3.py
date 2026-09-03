from app.api.data import generate_data
import app.api.data as D
from app.domain.solver import prepare_solver_input
from app.schemas.enums import CandidateStatus
generate_data()
si = prepare_solver_input(D._data_store)
allw=[w for c in si.windows.values() for d in c.values() for w in d]
valid=[w for w in allw if w.candidate_status==CandidateStatus.VALID]
print("windows total:", len(allw), "| VALID after policy prune:", len(valid),
      "| pruned:", len(allw)-len(valid))
cs=sorted(w.train_conflict_cost for w in valid)
print("VALID conflict cost min/med/p90/max: %.0f / %.0f / %.0f / %.0f" % (
    cs[0], cs[len(cs)//2], cs[int(len(cs)*0.9)], cs[-1]))
ds=sorted(w.duration_minutes for w in valid)
print("VALID duration  min/med/max: %d / %d / %d" % (ds[0], ds[len(ds)//2], ds[-1]))
rg=sorted(w.trains_regulated for w in valid)
print("VALID trains regulated med/max:", rg[len(rg)//2], rg[-1])
print()
prio=sorted(t.priority_score for t in si.tasks)
print("task priority med:", prio[len(prio)//2], "-> reward med:", prio[len(prio)//2]*10)
print("median VALID window penalty @weight1.0:", cs[len(cs)//2])
# feasibility
fp=0; tw=0
for t in si.tasks:
    tot=t.estimated_work_minutes+t.setup_minutes+t.clearance_minutes
    n=sum(1 for w in valid if w.corridor_id==t.corridor_id and tot<=w.duration_minutes)
    fp+=n
    if n: tw+=1
print("tasks with >=1 feasible VALID window:", tw, "/", len(si.tasks), "| pairs:", fp)
