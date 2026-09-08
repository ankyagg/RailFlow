"""
Compatibility & Resource Engine — Phase 6.

Validates whether a maintenance task can be assigned to a candidate window
based on:
  1. Block type compatibility (TRACK / SIGNAL / OHE / COMBINED)
  2. Isolation requirements (signal disconnection, power isolation)
  3. Crew skill and availability matching
  4. Equipment availability and type matching
  5. Task dependency ordering

All predicates are pure functions that return (ok: bool, reason: str).
"""

from datetime import datetime
from typing import Dict, List, Optional, Tuple

from app.schemas.block import CandidateWindow
from app.schemas.enums import BlockType
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask


# ---------------------------------------------------------------------------
# 1. Block type compatibility
# ---------------------------------------------------------------------------
# COMBINED blocks can host any task type. TRACK/SIGNAL/OHE blocks only host
# their own department. SIGNAL tasks also fit in TRACK blocks (interlocking
# work often coincides with track possession).
BLOCK_TYPE_MATRIX: Dict[BlockType, List[BlockType]] = {
    BlockType.TRACK: [BlockType.TRACK, BlockType.SIGNAL],  # Track blocks can host signal work too
    BlockType.SIGNAL: [BlockType.SIGNAL],
    BlockType.OHE: [BlockType.OHE],
    BlockType.COMBINED: [BlockType.TRACK, BlockType.SIGNAL, BlockType.OHE, BlockType.COMBINED],
}


def check_block_type(
    task: MaintenanceTask,
    block_type: BlockType,
) -> Tuple[bool, str]:
    """Check if a task's required block type is compatible with the given block type."""
    allowed = BLOCK_TYPE_MATRIX.get(block_type, [])
    if task.required_block_type in allowed or block_type == BlockType.COMBINED:
        return True, "Block type compatible"
    return False, f"Task requires {task.required_block_type.value} block, but window is {block_type.value}"


# ---------------------------------------------------------------------------
# 2. Isolation requirements
# ---------------------------------------------------------------------------
def check_isolation(
    task: MaintenanceTask,
    other_tasks_in_window: List[MaintenanceTask],
) -> Tuple[bool, str]:
    """
    Validate isolation requirements.

    Power isolation and signal disconnection are exclusive — if a task needs
    power isolation, no S&T signalling work can run concurrently (and vice versa).
    """
    if not task.power_isolation_required and not task.signal_disconnection_required:
        return True, "No isolation required"

    for other in other_tasks_in_window:
        if task.task_id == other.task_id:
            continue
        # Power isolation conflicts with signal disconnection
        if task.power_isolation_required and other.signal_disconnection_required:
            return False, (
                f"Task {task.task_id} needs power isolation but "
                f"{other.task_id} needs signal disconnection — incompatible"
            )
        if task.signal_disconnection_required and other.power_isolation_required:
            return False, (
                f"Task {task.task_id} needs signal disconnection but "
                f"{other.task_id} needs power isolation — incompatible"
            )

    return True, "Isolation requirements compatible"


# ---------------------------------------------------------------------------
# 3. Crew matching
# ---------------------------------------------------------------------------
def check_crew_availability(
    task: MaintenanceTask,
    window_start: datetime,
    window_end: datetime,
    crews: List[Crew],
    crew_availability: List[CrewAvailability],
    already_assigned_crew_ids: Optional[List[str]] = None,
) -> Tuple[bool, str, Optional[str]]:
    """
    Check if a suitable crew is available for the task during the window.

    Returns (ok, reason, matched_crew_id).
    """
    assigned = set(already_assigned_crew_ids or [])

    for crew in crews:
        if crew.crew_id in assigned:
            continue

        # Type match: crew_type must match the task's required_crew_type
        if crew.crew_type != task.required_crew_type:
            continue

        # Size check: crew must have enough members
        if crew.crew_size < task.required_crew_count:
            continue

        # Availability check: crew must be available during the window
        for avail in crew_availability:
            if avail.crew_id != crew.crew_id:
                continue
            if avail.status.value != "AVAILABLE":
                continue
            if avail.available_from <= window_start and avail.available_to >= window_end:
                return True, f"Crew {crew.crew_id} ({crew.crew_type}) available", crew.crew_id

    return False, f"No available {task.required_crew_type} crew with {task.required_crew_count}+ members", None


# ---------------------------------------------------------------------------
# 4. Equipment matching
# ---------------------------------------------------------------------------
def check_equipment_availability(
    task: MaintenanceTask,
    window_start: datetime,
    window_end: datetime,
    equipment: List[Equipment],
    equip_availability: List[EquipmentAvailability],
    already_assigned_equip_ids: Optional[List[str]] = None,
) -> Tuple[bool, str, List[str]]:
    """
    Check if required equipment is available during the window.

    Returns (ok, reason, matched_equipment_ids).
    If the task has no required_equipment_ids, return True (no equipment needed).
    """
    if not task.required_equipment_ids:
        # No equipment required — try to find a compatible one anyway for batching
        # but it's not mandatory
        return True, "No specific equipment required", []

    assigned = set(already_assigned_equip_ids or [])
    matched: List[str] = []
    missing: List[str] = []

    for req_id in task.required_equipment_ids:
        found = False
        for eq in equipment:
            if eq.equipment_id != req_id:
                continue
            if eq.equipment_id in assigned:
                missing.append(f"{req_id} (already assigned)")
                continue
            if eq.status != "ACTIVE":
                missing.append(f"{req_id} (not active)")
                continue
            if eq.compatible_task_types and task.defect_type not in eq.compatible_task_types:
                missing.append(f"{req_id} (incompatible with {task.defect_type})")
                continue

            # Check availability window
            for ea in equip_availability:
                if ea.equipment_id != eq.equipment_id:
                    continue
                if ea.status.value != "AVAILABLE":
                    continue
                if ea.available_from <= window_start and ea.available_to >= window_end:
                    matched.append(eq.equipment_id)
                    found = True
                    break

            if found:
                break

        if not found:
            missing.append(req_id)

    if missing:
        return False, f"Equipment unavailable: {', '.join(missing)}", matched

    return True, "All required equipment available", matched


# ---------------------------------------------------------------------------
# 5. Task dependencies
# ---------------------------------------------------------------------------
def check_dependencies(
    task: MaintenanceTask,
    scheduled_task_ids: List[str],
) -> Tuple[bool, str]:
    """
    Check that all dependencies of a task have already been scheduled.

    In the CP-SAT model this becomes a precedence constraint. Here we validate
    at the assignment level.
    """
    if not task.dependency_ids:
        return True, "No dependencies"

    unmet = [dep for dep in task.dependency_ids if dep not in scheduled_task_ids]
    if unmet:
        return False, f"Unmet dependencies: {', '.join(unmet)}"

    return True, "All dependencies satisfied"


# ---------------------------------------------------------------------------
# 6. Duration check
# ---------------------------------------------------------------------------
def check_duration_fit(
    task: MaintenanceTask,
    window_duration_minutes: int,
) -> Tuple[bool, str]:
    """
    Check that the task's total work time fits within the window.

    Total = estimated_work_minutes + setup_minutes + clearance_minutes
    """
    total = task.estimated_work_minutes + task.setup_minutes + task.clearance_minutes
    if total <= window_duration_minutes:
        return True, f"Task needs {total} min, window has {window_duration_minutes} min"
    return False, f"Task needs {total} min but window only has {window_duration_minutes} min"


# ---------------------------------------------------------------------------
# Full compatibility check
# ---------------------------------------------------------------------------
def validate_task_window_compatibility(
    task: MaintenanceTask,
    window: CandidateWindow,
    block_type: BlockType,
    other_tasks: List[MaintenanceTask],
    crews: List[Crew],
    crew_availability: List[CrewAvailability],
    equipment: List[Equipment],
    equip_availability: List[EquipmentAvailability],
    scheduled_task_ids: List[str],
    assigned_crew_ids: Optional[List[str]] = None,
    assigned_equip_ids: Optional[List[str]] = None,
) -> Tuple[bool, dict]:
    """
    Run all compatibility checks for a task–window assignment.

    Returns (feasible: bool, report: dict with check results).
    """
    checks = {}
    feasible = True

    # Block type
    ok, reason = check_block_type(task, block_type)
    checks["block_type"] = {"ok": ok, "reason": reason}
    if not ok:
        feasible = False

    # Isolation
    ok, reason = check_isolation(task, other_tasks)
    checks["isolation"] = {"ok": ok, "reason": reason}
    if not ok:
        feasible = False

    # Duration
    ok, reason = check_duration_fit(task, window.duration_minutes)
    checks["duration"] = {"ok": ok, "reason": reason}
    if not ok:
        feasible = False

    # Crew
    ok, reason, crew_id = check_crew_availability(
        task, window.start_time, window.end_time,
        crews, crew_availability, assigned_crew_ids
    )
    checks["crew"] = {"ok": ok, "reason": reason, "matched_crew_id": crew_id}
    if not ok:
        feasible = False

    # Equipment
    ok, reason, equip_ids = check_equipment_availability(
        task, window.start_time, window.end_time,
        equipment, equip_availability, assigned_equip_ids
    )
    checks["equipment"] = {"ok": ok, "reason": reason, "matched_equipment_ids": equip_ids}
    if not ok:
        feasible = False

    # Dependencies
    ok, reason = check_dependencies(task, scheduled_task_ids)
    checks["dependencies"] = {"ok": ok, "reason": reason}
    if not ok:
        feasible = False

    return feasible, checks
