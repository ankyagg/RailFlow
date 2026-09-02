import app.domain.solver as S
from app.api.data import generate_data
import app.api.data as D
from app.schemas.enums import CandidateStatus, PlannedBlockStatus
generate_data()
si = S.prepare_solver_input(D._data_store)

# Monkeypatch the weight to sweep values without editing the file
ORIG = S.CONFLICT_COST_WEIGHT
for w in [1.0, 0.5, 0.2, 0.1, 0.05, 0.02]:
    S.CONFLICT_COST_WEIGHT = w
    r = S.solve_weekly_plan(si, 15)
    sched = sum(len(b.task_ids) for b in r.planned_blocks)
    total_cost = sum(b.operational_cost for b in r.planned_blocks)
    print(f"w={w:5.2f} -> status={r.status:8s} blocks={len(r.planned_blocks):2d} "
          f"sched={sched:2d} deferred={len(r.unscheduled_tasks):2d} obj={r.objective_value:8.1f} "
          f"cost_incurred={total_cost:8.1f}")
S.CONFLICT_COST_WEIGHT = ORIG
