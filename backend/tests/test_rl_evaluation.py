"""
Unit Tests for RL Evaluation & Benchmarking (app.ml.evaluation).
"""

from datetime import date, datetime

import pytest

from app.domain.solver import SolverInput
from app.ml.evaluation import compare_three_way, evaluate_plan_kpis
from app.ml.model_registry import ModelRegistry, RLModelVersion
from app.schemas.block import CandidateWindow, PlannedBlock
from app.schemas.enums import BlockType, CandidateStatus, Department, PlannedBlockStatus, Severity, SourceSystem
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


def test_compare_three_way_evaluation():
    solver_input = _build_test_solver_input()
    report = compare_three_way(solver_input, max_cpsat_seconds=5)

    assert "summary" in report
    assert "rl" in report
    assert "cpsat" in report
    assert "baseline" in report

    summary = report["summary"]
    assert "speedup_factor" in summary
    assert "rl_vs_cpsat_task_match_pct" in summary
    assert summary["rl_validation_passed"] is True

    # RL result and CP-SAT result dictionaries present
    assert "rl_result" in report
    assert "cpsat_result" in report


def test_model_registry_lifecycle(tmp_path):
    reg = ModelRegistry(artifacts_dir=tmp_path)
    assert len(reg.list_models()) == 0

    ver1 = RLModelVersion(
        model_id="m1",
        version="1.0.0",
        algorithm="MaskablePPO",
        model_path=str(tmp_path / "m1.zip"),
    )
    reg.register_model(ver1)

    active = reg.get_active_model()
    assert active is not None
    assert active.model_id == "m1"

    ver2 = RLModelVersion(
        model_id="m2",
        version="1.1.0",
        algorithm="MaskablePPO",
        model_path=str(tmp_path / "m2.zip"),
    )
    reg.register_model(ver2)
    assert len(reg.list_models()) == 2

    reg.set_active_model("m2")
    assert reg.get_active_model().model_id == "m2"
