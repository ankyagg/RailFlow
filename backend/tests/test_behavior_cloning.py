"""
Unit Tests for Behavior Cloning Pipeline (app.ml.behavior_cloning).
"""

from datetime import date, datetime, timedelta

import numpy as np
import pytest
import torch

from app.domain.rl_environment import RailFlowSchedulingEnv
from app.domain.solver import SolverInput, solve_weekly_plan
from app.ml.behavior_cloning import (
    BehaviorCloningTrainer,
    DemonstrationDataset,
    extract_demonstrations,
)
from app.ml.policy import RailFlowPolicyNet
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
    setattr(t1, "priority_score", 90.0)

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
        tasks=[t1],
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


def test_extract_demonstrations_and_dataset():
    solver_input = _build_test_solver_input()
    cpsat_res = solve_weekly_plan(solver_input, max_time_seconds=5)
    assert cpsat_res.status in ("OPTIMAL", "FEASIBLE")

    obs, acts, masks = extract_demonstrations(solver_input, cpsat_res)
    assert len(obs) > 0
    assert len(acts) == len(obs)
    assert len(masks) == len(obs)

    dataset = DemonstrationDataset(obs, acts, masks)
    assert len(dataset) == len(acts)

    o, a, m = dataset[0]
    assert isinstance(o, torch.Tensor)
    assert isinstance(a, torch.Tensor)
    assert isinstance(m, torch.Tensor)


def test_behavior_cloning_training_loop():
    solver_input = _build_test_solver_input()
    cpsat_res = solve_weekly_plan(solver_input, max_time_seconds=5)
    obs, acts, masks = extract_demonstrations(solver_input, cpsat_res)

    dataset = DemonstrationDataset(obs, acts, masks)
    obs_dim = obs.shape[1]
    action_dim = masks.shape[1]

    policy = RailFlowPolicyNet(obs_dim=obs_dim, action_dim=action_dim)
    trainer = BehaviorCloningTrainer(policy, learning_rate=1e-3, batch_size=4)

    history = trainer.train(dataset, epochs=3, validation_split=0.0)
    assert len(history["train_loss"]) == 3
    assert history["train_loss"][-1] >= 0.0

    # Test prediction
    pred_action = policy.predict_action(obs[0], masks[0], deterministic=True)
    assert isinstance(pred_action, int)
    assert masks[0][pred_action]  # Must be a valid action per mask!
