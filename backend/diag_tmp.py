from app.api.data import generate_data, _data_store
import app.api.data as D
from app.domain.solver import prepare_solver_input, solve_weekly_plan

generate_data()
store = D._data_store
si = prepare_solver_input(store)

print("=== TASKS ===")
print("open tasks:", len(si.tasks))
durs = [t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes for t in si.tasks]
durs.sort()
print("task total-duration min/med/max:", durs[0], durs[len(durs)//2], durs[-1])
print("priority min/med/max:", round(min(t.priority_score for t in si.tasks),1),
      round(sorted(t.priority_score for t in si.tasks)[len(si.tasks)//2],1),
      round(max(t.priority_score for t in si.tasks),1))

print("\n=== WINDOWS ===")
allw=[w for c in si.windows.values() for d in c.values() for w in d]
print("total windows:", len(allw))
nat=[w for w in allw if "-S" not in w.window_id]
shad=[w for w in allw if "-S" in w.window_id]
print("natural gaps:", len(nat), " shadow slots:", len(shad))
for label, group in (("natural", nat), ("shadow", shad)):
    if not group: continue
    ds=sorted(w.duration_minutes for w in group)
    cs=sorted(w.train_conflict_cost for w in group)
    print(f"  {label}: dur min/med/max = {ds[0]}/{ds[len(ds)//2]}/{ds[-1]}"
          f" | conflict_cost min/med/max = {cs[0]:.0f}/{cs[len(cs)//2]:.0f}/{cs[-1]:.0f}")

print("\n=== ECONOMICS (SCALE=100) ===")
print("median task reward  :", int((sorted(t.priority_score for t in si.tasks)[len(si.tasks)//2]*10)*100))
print("median window penalty:", int(sorted(w.train_conflict_cost for w in allw)[len(allw)//2]*100))

print("\n=== FEASIBLE PAIRS ===")
fp=0; tasks_with=0
for t in si.tasks:
    tot=t.estimated_work_minutes+t.setup_minutes+t.clearance_minutes
    n=sum(1 for w in allw if w.corridor_id==t.corridor_id and tot<=w.duration_minutes)
    fp+=n
    if n: tasks_with+=1
print("tasks with >=1 feasible window:", tasks_with, "/", len(si.tasks))
print("total feasible pairs:", fp)

print("\n=== SOLVE ===")
r=solve_weekly_plan(si, 30)
print("status:", r.status, "| blocks:", len(r.planned_blocks),
      "| scheduled:", sum(len(b.task_ids) for b in r.planned_blocks),
      "| deferred:", len(r.unscheduled_tasks))
print("objective:", round(r.objective_value,1))
