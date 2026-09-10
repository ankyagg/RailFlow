"""
Unit Tests for Action Masking and Constraint Validation (app.domain.rl_constraints).
"""

from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.domain.rl_constraints import (
    check_locked_block_overlap,
    check_task_corridor_match,
    check_window_capacity_remaining,
    compute_action_mask,
    is_task_window_feasible,
)
from app.schemas.block import CandidateWindow, PlannedBlock
from app.schemas.enums import BlockType, CandidateStatus, Department, PlannedBlockStatus, Severity, SourceSystem
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask


def _make_task(
    task_id: str = "T1",
    corridor_id: str = "WR-BDTS-BVI",
    work_min: int = 60,
    setup_min: int = 15,
    clearance_min: int = 15,
    power: bool = False,
    signal: bool = False,
    deps: list = None,
) -> MaintenanceTask:
    return MaintenanceTask(
        task_id=task_id,
        source_system=SourceSystem.TMS,
        source_record_id=f"REC-{task_id}",
        department=Department.ENGINEERING,
        asset_id="AST-001",
        corridor_id=corridor_id,
        defect_type="Rail Fracture",
        severity=Severity.HIGH,
        detected_at=datetime(2026, 9, 1),
        estimated_work_minutes=work_min,
        setup_minutes=setup_min,
        clearance_minutes=clearance_min,
        required_block_type=BlockType.TRACK,
        power_isolation_required=power,
        signal_disconnection_required=signal,
        required_crew_type="P.Way Gang",
        required_crew_count=2,
        dependency_ids=deps or [],
    )


def _make_window(
    window_id: str = "W1",
    corridor_id: str = "WR-BDTS-BVI",
    duration: int = 120,
    start: datetime = None,
    end: datetime = None,
) -> CandidateWindow:
    s = start or datetime(2026, 9, 8, 2, 0)
    e = end or (s + timedelta(minutes=duration))
    return CandidateWindow(
        window_id=window_id,
        corridor_id=corridor_id,
        date=s.date(),
        start_time=s,
        end_time=e,
        duration_minutes=duration,
        candidate_status=CandidateStatus.VALID,
    )


def test_window_capacity_remaining():
    w = _make_window(duration=120)
    t1 = _make_task("T1", work_min=60, setup_min=15, clearance_min=15) # 90 min
    t2 = _make_task("T2", work_min=30, setup_min=15, clearance_min=15) # 60 min

    # Empty window -> t1 fits (90 <= 120)
    ok, _ = check_window_capacity_remaining(t1, w, [])
    assert ok is True

    # Window with t1 -> t2 exceeds (90 + 60 = 150 > 120)
    ok, reason = check_window_capacity_remaining(t2, w, [t1])
    assert ok is False
    assert "Exceeds capacity" in reason


def test_corridor_match():
    w = _make_window(corridor_id="WR-BDTS-BVI")
    t_match = _make_task(corridor_id="WR-BDTS-BVI")
    t_diff = _make_task(corridor_id="CR-PNVL-ROHA")

    ok1, _ = check_task_corridor_match(t_match, w)
    assert ok1 is True

    ok2, reason2 = check_task_corridor_match(t_diff, w)
    assert ok2 is False
    assert "CR-PNVL-ROHA" in reason2


def test_locked_block_overlap():
    w = _make_window(start=datetime(2026, 9, 8, 2, 0), end=datetime(2026, 9, 8, 4, 0))
    locked = PlannedBlock(
        block_id="BLK-LOCKED-001",
        plan_id="PLAN-PRIOR",
        corridor_id="WR-BDTS-BVI",
        date=date(2026, 9, 8),
        start_time=datetime(2026, 9, 8, 3, 0),
        end_time=datetime(2026, 9, 8, 5, 0),
        block_type=BlockType.TRACK,
        locked=True,
    )

    ok, reason = check_locked_block_overlap(w, [locked])
    assert ok is False
    assert "BLK-LOCKED-001" in reason

    # Different corridor -> no conflict
    locked_diff_cor = locked.model_copy(update={"corridor_id": "CR-PNVL-ROHA"})
    ok_diff, _ = check_locked_block_overlap(w, [locked_diff_cor])
    assert ok_diff is True


def test_compute_action_mask_structure():
    tasks = [_make_task("T1"), _make_task("T2")]
    windows = [_make_window("W1"), _make_window("W2")]
    max_t = 10
    max_w = 10

    crews = [
        Crew(
            crew_id="CRW-01",
            crew_type="P.Way Gang",
            department=Department.ENGINEERING,
            zone="WR",
            division="Mumbai",
            home_location="BVI",
            crew_size=4,
        )
    ]
    crew_avail = [
        CrewAvailability(
            crew_id="CRW-01",
            available_from=datetime(2026, 9, 1),
            available_to=datetime(2026, 9, 30),
            status="AVAILABLE",
        )
    ]

    mask = compute_action_mask(
        tasks=tasks,
        windows=windows,
        scheduled_task_ids=set(),
        deferred_task_ids=set(),
        window_assignments={"W1": [], "W2": []},
        crews=crews,
        crew_availability=crew_avail,
        equipment=[],
        equip_availability=[],
        locked_blocks=[],
        max_tasks=max_t,
        max_windows=max_w,
    )

    expected_len = max_t * (max_w + 1)
    assert mask.shape == (expected_len,)
    assert mask.dtype == bool
    assert np.any(mask)  # Must have valid actions

    # Deferral action for T1: index 0 * 11 + 10 = 10 must be True
    assert mask[10]
    # Deferral action for T2: index 1 * 11 + 10 = 21 must be True
    assert mask[21]
    # Padding task (index 5) actions must all be False
    assert not np.any(mask[5 * 11 : 6 * 11])
