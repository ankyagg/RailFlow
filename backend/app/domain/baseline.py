"""
Baseline Scheduler & Comparison Engine — Phase 8.

Implements an uncoordinated, departmental greedy baseline scheduler representing
the traditional manual/isolated block planning workflow on Indian Railways.

In the baseline:
1. Each department (TMS, SMMS, TDMS) schedules its own blocks independently
   without cross-department co-possession/batching.
2. Tasks are selected in FCFS / rough deadline order into the first available window
   without awareness of train disruption costs.
3. No joint track-power-signal utilization occurs (sharing ratio = 0%).

This baseline is used strictly for benchmarking and comparative KPI analysis
against the coordinated Google OR-Tools CP-SAT optimizer.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from app.domain.solver import SolverInput, SolverResult
from app.schemas.block import PlannedBlock
from app.schemas.enums import BlockType, PlannedBlockStatus
from app.schemas.task import MaintenanceTask


class BaselineResult:
    """Output metrics and scheduled blocks from the departmental baseline."""

    def __init__(self):
        self.status: str = "COMPLETED"
        self.planned_blocks: List[PlannedBlock] = []
        self.scheduled_task_ids: List[str] = []
        self.unscheduled_task_ids: List[str] = []
        self.total_possession_minutes: int = 0
        self.total_train_conflict_cost: float = 0.0
        self.total_blocks_count: int = 0
        self.co_possession_ratio: float = 0.0
        self.tasks_scheduled: int = 0
        self.tasks_deferred: int = 0


def run_departmental_baseline(solver_input: SolverInput) -> BaselineResult:
    """
    Executes the greedy uncoordinated baseline scheduler.

    For each department separately:
    - Sort tasks by detected_at / urgency
    - Allocate a separate isolated block for each individual task (1 task per block)
    - Pick the first window on the corridor that fits the duration without checking train conflict
    """
    result = BaselineResult()
    tasks = solver_input.tasks
    if not tasks:
        return result

    # Sort tasks by overdue days / detection time
    sorted_tasks = sorted(tasks, key=lambda t: (t.overdue_days, t.safety_critical), reverse=True)

    # Flatten available candidate windows
    all_windows = []
    for cid, date_map in solver_input.windows.items():
        for d, wins in date_map.items():
            for w in wins:
                all_windows.append(w)

    used_window_slots: Dict[str, int] = {}  # window_id -> remaining capacity minutes
    for w in all_windows:
        used_window_slots[w.window_id] = w.duration_minutes

    scheduled_ids = set()
    block_num = 1

    for task in sorted_tasks:
        total_time_needed = task.estimated_work_minutes + task.setup_minutes + task.clearance_minutes
        
        # Find first matching corridor window with enough isolated space
        assigned = False
        for window in all_windows:
            if window.corridor_id != task.corridor_id:
                continue
            
            # Baseline does NOT batch across departments: each task gets its own discrete block
            rem_cap = used_window_slots.get(window.window_id, 0)
            if rem_cap >= total_time_needed:
                # Assign dedicated block
                used_window_slots[window.window_id] -= total_time_needed
                scheduled_ids.add(task.task_id)
                assigned = True

                # Determine block type
                bt = task.required_block_type

                block = PlannedBlock(
                    block_id=f"BLK-BASE-{block_num:03d}",
                    plan_id="PLAN-BASELINE-UNCOORDINATED",
                    corridor_id=window.corridor_id,
                    date=window.date,
                    start_time=window.start_time,
                    end_time=window.end_time,
                    block_type=bt,
                    task_ids=[task.task_id],
                    department_set=[task.department.value],
                    status=PlannedBlockStatus.PROPOSED,
                    objective_score=round(task.priority_score or 0.0, 2),
                    operational_cost=round(window.train_conflict_cost, 2),
                    utilization=round(min(1.0, total_time_needed / max(1, window.duration_minutes)), 2),
                    explanation={
                        "method": "Uncoordinated Departmental Baseline",
                        "isolated_possession": True,
                        "shared_departments": 1,
                        "train_conflict_cost": window.train_conflict_cost,
                    },
                )
                result.planned_blocks.append(block)
                result.total_possession_minutes += total_time_needed
                result.total_train_conflict_cost += window.train_conflict_cost
                block_num += 1
                break

    result.scheduled_task_ids = list(scheduled_ids)
    result.unscheduled_task_ids = [t.task_id for t in tasks if t.task_id not in scheduled_ids]
    result.tasks_scheduled = len(scheduled_ids)
    result.tasks_deferred = len(result.unscheduled_task_ids)
    result.total_blocks_count = len(result.planned_blocks)
    result.co_possession_ratio = 0.0  # Baseline has 0% multi-department sharing

    return result


def compare_plans(baseline: BaselineResult, cpsat: SolverResult) -> Dict[str, Any]:
    """
    Computes comparative performance KPIs between baseline and CP-SAT plans.
    """
    # CP-SAT Metrics
    cpsat_blocks = len(cpsat.planned_blocks)
    cpsat_tasks_sched = len([t for b in cpsat.planned_blocks for t in b.task_ids])
    cpsat_multi_dept_blocks = sum(1 for b in cpsat.planned_blocks if len(b.department_set) > 1)
    cpsat_sharing_ratio = (
        round((cpsat_multi_dept_blocks / max(1, cpsat_blocks)) * 100, 1)
        if cpsat_blocks > 0
        else 0.0
    )

    cpsat_train_cost = sum(b.operational_cost for b in cpsat.planned_blocks)
    cpsat_avg_utilization = (
        round(sum(b.utilization for b in cpsat.planned_blocks) / max(1, cpsat_blocks) * 100, 1)
        if cpsat_blocks > 0
        else 0.0
    )

    # Baseline Metrics
    base_blocks = baseline.total_blocks_count
    base_tasks_sched = baseline.tasks_scheduled
    base_train_cost = round(baseline.total_train_conflict_cost, 2)
    base_sharing_ratio = 0.0
    base_avg_utilization = (
        round(
            sum(b.utilization for b in baseline.planned_blocks) / max(1, base_blocks) * 100, 1
        )
        if base_blocks > 0
        else 0.0
    )

    # Improvements
    # Block reduction from co-possession batching
    block_reduction_pct = (
        round(((base_blocks - cpsat_blocks) / max(1, base_blocks)) * 100, 1)
        if base_blocks > 0
        else 0.0
    )

    # Disruption cost reduction
    cost_diff = max(0.0, base_train_cost - cpsat_train_cost)
    cost_reduction_pct = (
        round((cost_diff / max(1.0, base_train_cost)) * 100, 1)
        if base_train_cost > 0
        else 0.0
    )

    return {
        "summary": {
            "headline": f"CP-SAT achieved {block_reduction_pct}% fewer line closures and reduced train delay penalties by {cost_reduction_pct}%.",
            "block_reduction_pct": max(0.0, block_reduction_pct),
            "train_disruption_reduction_pct": max(0.0, cost_reduction_pct),
            "co_possession_ratio_pct": cpsat_sharing_ratio,
            "utilization_gain_pct": round(max(0.0, cpsat_avg_utilization - base_avg_utilization), 1),
        },
        "cpsat": {
            "total_blocks": cpsat_blocks,
            "tasks_scheduled": cpsat_tasks_sched,
            "multi_department_blocks": cpsat_multi_dept_blocks,
            "co_possession_ratio_pct": cpsat_sharing_ratio,
            "total_train_conflict_cost": round(cpsat_train_cost, 2),
            "average_window_utilization_pct": cpsat_avg_utilization,
        },
        "baseline": {
            "total_blocks": base_blocks,
            "tasks_scheduled": base_tasks_sched,
            "multi_department_blocks": 0,
            "co_possession_ratio_pct": base_sharing_ratio,
            "total_train_conflict_cost": base_train_cost,
            "average_window_utilization_pct": base_avg_utilization,
        },
    }
