"""
Unit Tests for RL Reward Function (app.domain.rl_reward).
"""

from datetime import date, datetime, timedelta

import pytest

from app.domain.rl_reward import (
    RewardBreakdown,
    RewardConfig,
    calculate_step_reward,
    calculate_terminal_penalties,
    calculate_total_schedule_reward,
)
from app.schemas.block import CandidateWindow
from app.schemas.enums import BlockType, CandidateStatus, Department, Severity, SourceSystem
from app.schemas.task import MaintenanceTask


def _make_task(
    task_id: str = "T1",
    department: Department = Department.ENGINEERING,
    priority_score: float = 70.0,
    safety_critical: bool = False,
    overdue_days: int = 0,
    estimated_work_minutes: int = 60,
) -> MaintenanceTask:
    t = MaintenanceTask(
        task_id=task_id,
        source_system=SourceSystem.TMS,
        source_record_id=f"REC-{task_id}",
        department=department,
        asset_id="AST-001",
        corridor_id="WR-BDTS-BVI",
        defect_type="Rail Fracture",
        severity=Severity.HIGH,
        safety_critical=safety_critical,
        detected_at=datetime(2026, 9, 1),
        overdue_days=overdue_days,
        estimated_work_minutes=estimated_work_minutes,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type=BlockType.TRACK,
        required_crew_type="P.Way Gang",
        required_crew_count=2,
    )
    setattr(t, "priority_score", priority_score)
    return t


def _make_window(
    window_id: str = "W1",
    duration_minutes: int = 120,
    train_conflict_cost: float = 100.0,
    goods_conflict_cost: float = 50.0,
) -> CandidateWindow:
    return CandidateWindow(
        window_id=window_id,
        corridor_id="WR-BDTS-BVI",
        date=date(2026, 9, 8),
        start_time=datetime(2026, 9, 8, 1, 0),
        end_time=datetime(2026, 9, 8, 3, 0),
        duration_minutes=duration_minutes,
        train_conflict_cost=train_conflict_cost,
        goods_conflict_cost=goods_conflict_cost,
        candidate_status=CandidateStatus.VALID,
    )


def test_reward_config_defaults():
    cfg = RewardConfig()
    assert cfg.priority_weight == 10.0
    assert cfg.batching_bonus == 500.0
    assert cfg.urgency_weight == 15.0
    assert cfg.safety_critical_bonus == 200.0
    assert cfg.train_conflict_weight == 0.1
    assert cfg.goods_conflict_weight == 0.05


def test_step_reward_maintenance_benefit():
    task = _make_task(priority_score=80.0)
    window = _make_window()
    breakdown = calculate_step_reward(
        task=task,
        window=window,
        existing_tasks_in_window=[],
        window_first_use=False,
    )
    # 80.0 * 10.0 = 800.0
    assert breakdown.maintenance_benefit == pytest.approx(800.0)
    assert breakdown.total_reward == pytest.approx(800.0)


def test_step_reward_safety_and_urgency_bonus():
    task = _make_task(
        priority_score=50.0,
        safety_critical=True,
        overdue_days=4,
    )
    window = _make_window()
    breakdown = calculate_step_reward(
        task=task,
        window=window,
        existing_tasks_in_window=[],
        window_first_use=False,
    )
    # maintenance: 50*10 = 500
    # safety bonus: 200
    # urgency: 4 * 15 = 60
    assert breakdown.maintenance_benefit == 500.0
    assert breakdown.safety_bonus == 200.0
    assert breakdown.urgency_bonus == 60.0
    assert breakdown.total_reward == 760.0


def test_step_reward_batching_bonus():
    t1 = _make_task("T1", department=Department.ENGINEERING)
    t2 = _make_task("T2", department=Department.S_AND_T)
    window = _make_window()

    breakdown = calculate_step_reward(
        task=t2,
        window=window,
        existing_tasks_in_window=[t1],
        window_first_use=False,
    )
    assert breakdown.batching_bonus == 500.0


def test_step_reward_window_first_use_penalty():
    task = _make_task(priority_score=50.0)
    window = _make_window(train_conflict_cost=400.0, goods_conflict_cost=200.0)

    breakdown = calculate_step_reward(
        task=task,
        window=window,
        existing_tasks_in_window=[],
        window_first_use=True,
    )
    # 500 - 400*0.1 - 200*0.05 = 500 - 40 - 10 = 450
    assert breakdown.train_disruption_cost == 40.0
    assert breakdown.goods_disruption_cost == 10.0
    assert breakdown.total_reward == 450.0


def test_step_reward_deferral():
    breakdown = calculate_step_reward(
        task=None,
        window=None,
        existing_tasks_in_window=[],
    )
    assert breakdown.action_penalty == -50.0
    assert breakdown.total_reward == -50.0


def test_terminal_penalties_overdue_and_idle():
    unscheduled = [_make_task("T_OLD", overdue_days=5)]
    w = _make_window("W1", duration_minutes=180)
    assigned_task = _make_task("T_WORK", estimated_work_minutes=60) # total used = 60+15+15=90 min
    # idle = 180 - 90 = 90 min
    # idle penalty = 90 * 2.0 = 180.0
    # lateness = 5 * 10.0 = 50.0
    penalties = calculate_terminal_penalties(
        unscheduled_tasks=unscheduled,
        window_assignments={"W1": [assigned_task]},
        windows_dict={"W1": w},
    )
    assert penalties.lateness_penalty == 50.0
    assert penalties.resource_idle_penalty == 180.0
    assert penalties.total_reward == -230.0
