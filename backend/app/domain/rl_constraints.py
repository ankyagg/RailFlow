"""
Action Masking and Constraint Validation for RL Scheduling.

Reuses the domain logic from app.domain.compatibility to build real-time action masks
for the RL environment. Ensures that MaskablePPO only selects physically, safely,
and operationally feasible (task, window) assignments.
"""

from datetime import datetime
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from app.domain.compatibility import (
    check_block_type,
    check_crew_availability,
    check_dependencies,
    check_duration_fit,
    check_equipment_availability,
    check_isolation,
)
from app.schemas.block import CandidateWindow, PlannedBlock
from app.schemas.enums import BlockType, CandidateStatus
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask


def check_window_capacity_remaining(
    task: MaintenanceTask,
    window: CandidateWindow,
    existing_tasks_in_window: List[MaintenanceTask],
) -> Tuple[bool, str]:
    """
    Validates that adding this task does not exceed the remaining capacity of the window.
    Total occupied minutes = sum(work + setup + clearance) across all tasks in window.
    """
    total_time_used = sum(
        t.estimated_work_minutes + t.setup_minutes + t.clearance_minutes
        for t in existing_tasks_in_window
    )
    needed = task.estimated_work_minutes + task.setup_minutes + task.clearance_minutes
    if total_time_used + needed <= window.duration_minutes:
        return True, f"Fits: used {total_time_used}m + needed {needed}m <= {window.duration_minutes}m"
    return False, f"Exceeds capacity: {total_time_used + needed}m > {window.duration_minutes}m"


def check_locked_block_overlap(
    window: CandidateWindow,
    locked_blocks: List[PlannedBlock],
) -> Tuple[bool, str]:
    """
    Ensures this candidate window does not conflict with an already approved/locked block
    on the same corridor and overlapping time range.
    """
    for lb in locked_blocks:
        if lb.corridor_id != window.corridor_id:
            continue
        # Overlap check
        if max(window.start_time, lb.start_time) < min(window.end_time, lb.end_time):
            return False, f"Conflicts with locked block {lb.block_id}"
    return True, "No locked block overlap"


def check_task_corridor_match(
    task: MaintenanceTask,
    window: CandidateWindow,
) -> Tuple[bool, str]:
    """Ensures task is performed on the corridor it belongs to."""
    if task.corridor_id == window.corridor_id:
        return True, "Corridor matches"
    return False, f"Task requires corridor {task.corridor_id}, window is on {window.corridor_id}"


def is_task_window_feasible(
    task: MaintenanceTask,
    window: CandidateWindow,
    tasks_in_window: List[MaintenanceTask],
    scheduled_task_ids: Set[str],
    crews: List[Crew],
    crew_availability: List[CrewAvailability],
    equipment: List[Equipment],
    equip_availability: List[EquipmentAvailability],
    locked_blocks: List[PlannedBlock],
    assigned_crew_ids: Optional[List[str]] = None,
    assigned_equip_ids: Optional[List[str]] = None,
) -> Tuple[bool, str]:
    """
    Evaluates all hard constraints (BR-01 through BR-07) for placing `task` in `window`.
    Returns (is_feasible, reason).
    """
    # 0. Window validity
    if window.candidate_status != CandidateStatus.VALID:
        return False, f"Window is invalid ({window.rejection_reason or 'unacceptable train conflict'})"

    # 1. Corridor matching
    ok, reason = check_task_corridor_match(task, window)
    if not ok:
        return False, reason

    # 2. Locked block protection (BR-07)
    ok, reason = check_locked_block_overlap(window, locked_blocks)
    if not ok:
        return False, reason

    # 3. Dependencies check (BR-04)
    ok, reason = check_dependencies(task, list(scheduled_task_ids))
    if not ok:
        return False, reason

    # 4. Window capacity check (BR-02)
    ok, reason = check_window_capacity_remaining(task, window, tasks_in_window)
    if not ok:
        return False, reason

    # 5. Isolation check (BR-03)
    ok, reason = check_isolation(task, tasks_in_window)
    if not ok:
        return False, reason

    # 6. Block type compatibility (BR-03)
    # If window already has tasks, block type is COMBINED if multi-department, otherwise task's block type
    window_block_type = BlockType.COMBINED if len(tasks_in_window) > 0 else task.required_block_type
    ok, reason = check_block_type(task, window_block_type)
    if not ok:
        return False, reason

    # 7. Crew availability (BR-06)
    ok, reason, _ = check_crew_availability(
        task,
        window.start_time,
        window.end_time,
        crews,
        crew_availability,
        assigned_crew_ids,
    )
    if not ok:
        return False, reason

    # 8. Equipment availability (BR-05)
    ok, reason, _ = check_equipment_availability(
        task,
        window.start_time,
        window.end_time,
        equipment,
        equip_availability,
        assigned_equip_ids,
    )
    if not ok:
        return False, reason

    return True, "All constraints satisfied"


def compute_action_mask(
    tasks: List[MaintenanceTask],
    windows: List[CandidateWindow],
    scheduled_task_ids: Set[str],
    deferred_task_ids: Set[str],
    window_assignments: Dict[str, List[MaintenanceTask]],
    crews: List[Crew],
    crew_availability: List[CrewAvailability],
    equipment: List[Equipment],
    equip_availability: List[EquipmentAvailability],
    locked_blocks: List[PlannedBlock],
    max_tasks: int,
    max_windows: int,
) -> np.ndarray:
    """
    Generates a 1D boolean action mask for MaskablePPO.

    Action Space Layout:
    Total actions = max_tasks * (max_windows + 1)
    For each task index t in [0, max_tasks - 1]:
      - action `t * (max_windows + 1) + w` (for w in [0, max_windows - 1]) represents assigning task t to window w.
      - action `t * (max_windows + 1) + max_windows` represents deferring task t.

    Guarantees:
    - If task t is already scheduled or deferred, all actions for t are False.
    - If task t does not exist (padding index >= len(tasks)), all actions for t are False.
    - Infeasible (task, window) assignments are False.
    - At least one action is ALWAYS True in the mask to satisfy MaskablePPO requirements.
    """
    total_actions = max_tasks * (max_windows + 1)
    mask = np.zeros(total_actions, dtype=bool)

    num_tasks = min(len(tasks), max_tasks)
    num_windows = min(len(windows), max_windows)

    # Pre-map window assignments
    for t_idx in range(num_tasks):
        task = tasks[t_idx]

        # Skip if task is already processed
        if task.task_id in scheduled_task_ids or task.task_id in deferred_task_ids:
            continue

        base_action_idx = t_idx * (max_windows + 1)

        # 1. Check window assignments
        for w_idx in range(num_windows):
            window = windows[w_idx]
            tasks_in_w = window_assignments.get(window.window_id, [])

            feasible, _ = is_task_window_feasible(
                task=task,
                window=window,
                tasks_in_window=tasks_in_w,
                scheduled_task_ids=scheduled_task_ids,
                crews=crews,
                crew_availability=crew_availability,
                equipment=equipment,
                equip_availability=equip_availability,
                locked_blocks=locked_blocks,
            )
            if feasible:
                mask[base_action_idx + w_idx] = True

        # 2. Allow deferral action for any unscheduled active task
        defer_action_idx = base_action_idx + max_windows
        mask[defer_action_idx] = True

    # Safety check for MaskablePPO: If all actions are False (e.g. all tasks scheduled),
    # ensure at least one valid no-op action exists (defer action of task 0) so PPO step can terminate
    if not np.any(mask):
        mask[max_windows] = True

    return mask
