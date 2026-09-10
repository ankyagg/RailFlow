"""
Unit Tests for RailFlow Gymnasium Scheduling Environment (app.domain.rl_environment).
"""

from datetime import date, datetime, timedelta

import numpy as np
import pytest

from app.domain.rl_environment import RailFlowSchedulingEnv
from app.domain.solver import SolverInput
from app.schemas.block import CandidateWindow
from app.schemas.enums import BlockType, CandidateStatus, Department, Severity, SourceSystem
from app.schemas.resource import Crew, CrewAvailability
from app.schemas.task import MaintenanceTask


def _build_test_solver_input():
    corridor_id = "WR-BDTS-BVI"
    t1 = MaintenanceTask(
        task_id="T1",
        source_system=SourceSystem.TMS,
        source_record_id="REC-T1",
        department=Department.ENGINEERING,
        asset_id="AST-001",
        corridor_id=corridor_id,
        defect_type="Rail Fracture",
        severity=Severity.HIGH,
        safety_critical=True,
        detected_at=datetime(2026, 9, 1),
        estimated_work_minutes=45,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type=BlockType.TRACK,
        required_crew_type="P.Way Gang",
        required_crew_count=2,
    )
    t2 = MaintenanceTask(
        task_id="T2",
        source_system=SourceSystem.SMMS,
        source_record_id="REC-T2",
        department=Department.S_AND_T,
        asset_id="AST-002",
        corridor_id=corridor_id,
        defect_type="Point Machine Overhaul",
        severity=Severity.HIGH,
        safety_critical=False,
        detected_at=datetime(2026, 9, 2),
        estimated_work_minutes=60,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type=BlockType.TRACK,
        required_crew_type="P.Way Gang",
        required_crew_count=2,
    )
    setattr(t1, "priority_score", 90.0)
    setattr(t2, "priority_score", 75.0)

    w1 = CandidateWindow(
        window_id="WIN-001",
        corridor_id=corridor_id,
        date=date(2026, 9, 8),
        start_time=datetime(2026, 9, 8, 1, 0),
        end_time=datetime(2026, 9, 8, 4, 0),
        duration_minutes=180,
        train_conflict_cost=50.0,
        goods_conflict_cost=20.0,
        candidate_status=CandidateStatus.VALID,
    )

    crew = Crew(
        crew_id="CRW-01",
        crew_type="P.Way Gang",
        department=Department.ENGINEERING,
        zone="WR",
        division="Mumbai",
        home_location="BVI",
        crew_size=5,
    )
    crew_avail = CrewAvailability(
        crew_id="CRW-01",
        available_from=datetime(2026, 9, 1),
        available_to=datetime(2026, 9, 30),
        status="AVAILABLE",
    )

    windows_map = {corridor_id: {date(2026, 9, 8): [w1]}}

    return SolverInput(
        tasks=[t1, t2],
        assets=[],
        corridors=[{"corridor_id": corridor_id, "number_of_tracks": 4}],
        windows_by_corridor_date=windows_map,
        crews=[crew],
        crew_availability=[crew_avail],
        equipment=[],
        equip_availability=[],
        train_movements=[],
        goods_forecasts=[],
        planning_week_start=date(2026, 9, 8),
        planning_days=7,
    )


def test_env_init_and_reset():
    solver_input = _build_test_solver_input()
    env = RailFlowSchedulingEnv(solver_input, max_tasks=10, max_windows=10)

    assert len(env.tasks) == 2
    assert len(env.windows) == 1
    assert env.action_space.n == 10 * 11

    obs, info = env.reset()
    assert isinstance(obs, np.ndarray)
    assert obs.shape == (env.observation_space.shape[0],)
    assert info["tasks_count"] == 2
    assert info["windows_count"] == 1


def test_env_action_mask():
    solver_input = _build_test_solver_input()
    env = RailFlowSchedulingEnv(solver_input, max_tasks=10, max_windows=10)
    env.reset()

    mask = env.action_masks()
    assert mask.shape == (110,)
    assert mask.dtype == bool

    # Action 0: Task 0 -> Window 0 should be feasible
    assert mask[0]
    # Action 10: Task 0 -> Defer should be feasible
    assert mask[10]


def test_env_step_schedule_and_terminate():
    solver_input = _build_test_solver_input()
    env = RailFlowSchedulingEnv(solver_input, max_tasks=10, max_windows=10)
    env.reset()

    # Step 1: Schedule Task 0 into Window 0 (Action 0)
    obs, reward, terminated, truncated, info = env.step(0)
    assert "T1" in env.scheduled_task_ids
    assert reward > 0.0  # High priority + safety bonus
    assert not terminated

    # Step 2: Schedule Task 1 into Window 0 (Action 11 = 1 * 11 + 0) (Co-possession!)
    obs, reward, terminated, truncated, info = env.step(11)
    assert "T2" in env.scheduled_task_ids
    assert terminated is True  # All 2 tasks processed!

    # Verify SolverResult output
    result = env.get_solver_result(solve_time_seconds=0.05)
    assert len(result.planned_blocks) == 1
    block = result.planned_blocks[0]
    assert set(block.task_ids) == {"T1", "T2"}
    assert len(block.department_set) == 2  # Co-possession!
    assert block.block_type == BlockType.COMBINED
    assert result.validation_passed is True


def test_env_step_invalid_action():
    solver_input = _build_test_solver_input()
    env = RailFlowSchedulingEnv(solver_input, max_tasks=10, max_windows=10)
    env.reset()

    # Action for unpopulated task (e.g. task 5 action: 5 * 11 = 55) is invalid
    obs, reward, terminated, truncated, info = env.step(55)
    assert reward == env.reward_config.invalid_action_penalty
    assert "error" in info
