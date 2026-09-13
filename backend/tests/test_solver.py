"""
Comprehensive Tests for Phase 7 — CP-SAT Optimizer & Post-Solve Validation.
"""

from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.domain.solver import (
    SolverInput,
    prepare_solver_input,
    solve_weekly_plan,
    validate_solution,
)
from app.main import app
from app.schemas.asset import Asset
from app.schemas.block import CandidateWindow, PlannedBlock
from app.schemas.enums import (
    AssetStatus,
    BlockType,
    CandidateStatus,
    Department,
    PlannedBlockStatus,
    Severity,
    SourceSystem,
)
from app.schemas.task import MaintenanceTask
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability

client = TestClient(app)


def _admin_headers():
    login = client.post("/api/auth/login", json={"username": "admin", "password": "admin123"})
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def _make_test_task(
    task_id: str,
    corridor_id: str = "COR-KYN-KSRA",
    dept: Department = Department.ENGINEERING,
    work_min: int = 60,
    safety_critical: bool = False,
    overdue_days: int = 0,
    required_equip: list = None,
    power_iso: bool = False,
    signal_disc: bool = False,
    dep_ids: list = None,
) -> MaintenanceTask:
    return MaintenanceTask(
        task_id=task_id,
        source_system=SourceSystem.TMS if dept == Department.ENGINEERING else SourceSystem.SMMS,
        source_record_id=f"RAW-{task_id}",
        department=dept,
        asset_id="AST-001",
        corridor_id=corridor_id,
        defect_type="Track Geometry Correction",
        severity=Severity.HIGH,
        safety_critical=safety_critical,
        detected_at=datetime(2026, 9, 1),
        overdue_days=overdue_days,
        operational_impact=80,
        estimated_work_minutes=work_min,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type=BlockType.TRACK if dept == Department.ENGINEERING else BlockType.SIGNAL,
        required_crew_type="P.Way Gang" if dept == Department.ENGINEERING else "Signal Crew",
        required_crew_count=4,
        required_equipment_ids=required_equip or [],
        dependency_ids=dep_ids or [],
        power_isolation_required=power_iso,
        signal_disconnection_required=signal_disc,
        status="OPEN",
        priority_score=85.0,
    )


class TestSolverAPI:
    """API endpoint integration tests."""

    @pytest.fixture(autouse=True)
    def _generate_data(self):
        res = client.post("/api/data/generate", headers=_admin_headers())
        assert res.status_code == 200

    def test_solver_status(self):
        res = client.get("/api/solve/status", headers=_admin_headers())
        assert res.status_code == 200
        assert res.json()["status"] == "ok"
        assert "CP-SAT" in res.json()["solver"]

    def test_solver_runs_and_returns_valid_plan(self):
        res = client.post("/api/solve?max_time_seconds=20", headers=_admin_headers())
        assert res.status_code == 200
        data = res.json()
        assert data["status"] in ("OPTIMAL", "FEASIBLE")
        assert data["tasks_scheduled"] > 0
        assert len(data["planned_blocks"]) > 0
        assert data["validation_passed"] is True
        assert len(data["validation_errors"]) == 0

    def test_planned_blocks_have_detailed_explanation(self):
        res = client.post("/api/solve?max_time_seconds=20", headers=_admin_headers())
        data = res.json()
        if data["planned_blocks"]:
            block = data["planned_blocks"][0]
            assert "block_id" in block
            assert "task_ids" in block
            assert "explanation" in block
            exp = block["explanation"]
            assert "utilization_pct" in exp
            assert "train_conflict_cost" in exp
            assert "selection_rationale" in exp

    def test_solver_explanation_metrics(self):
        res = client.post("/api/solve?max_time_seconds=20", headers=_admin_headers())
        data = res.json()
        assert "explanation" in data
        exp = data["explanation"]
        assert "blocks_created" in exp
        assert "co_possession_rate_pct" in exp
        assert "average_utilization_pct" in exp
        assert exp["validation_passed"] is True


class TestSolverDomainRules:
    """Unit tests for specific mathematical constraint logic in CP-SAT."""

    def test_locked_block_removes_overlapping_candidate_window(self):
        """Approved commitments are immutable during a re-plan."""
        task = _make_test_task("T-NEW", work_min=30)
        window = CandidateWindow(
            window_id="WIN-LOCKED",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            duration_minutes=120,
            candidate_status=CandidateStatus.VALID,
        )
        locked_block = PlannedBlock(
            block_id="BLK-APPROVED",
            plan_id="PLAN-APPROVED",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 30),
            end_time=datetime(2026, 9, 8, 11, 30),
            block_type=BlockType.TRACK,
            task_ids=["T-COMMITTED"],
            status=PlannedBlockStatus.APPROVED,
            locked=True,
        )
        solver_in = SolverInput(
            tasks=[task], assets=[], corridors=[{"corridor_id": "COR-KYN-KSRA"}],
            windows_by_corridor_date={"COR-KYN-KSRA": {date(2026, 9, 8): [window]}},
            crews=[], crew_availability=[], equipment=[], equip_availability=[],
            train_movements=[], goods_forecasts=[], planning_week_start=date(2026, 9, 8),
            planning_days=1, locked_blocks=[locked_block],
        )

        result = solve_weekly_plan(solver_in, max_time_seconds=10)

        assert result.status == "NO_WINDOWS"
        assert result.planned_blocks == []
        assert result.unscheduled_tasks == ["T-NEW"]

    def test_unavailable_crew_is_a_hard_scheduling_constraint(self):
        task = _make_test_task("T-CREW", work_min=30)
        window = CandidateWindow(
            window_id="WIN-CREW", corridor_id="COR-KYN-KSRA", date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0), end_time=datetime(2026, 9, 8, 11, 0),
            duration_minutes=60,
        )
        crew = Crew(crew_id="CRW-001", department=Department.ENGINEERING,
                    crew_type="P.Way Gang", skill_tags=[], crew_size=8, home_location="Depot")
        unavailable = CrewAvailability(
            crew_id="CRW-001", available_from=datetime(2026, 9, 8, 6, 0),
            available_to=datetime(2026, 9, 8, 8, 0), status="AVAILABLE",
        )
        solver_in = SolverInput(
            tasks=[task], assets=[], corridors=[{"corridor_id": "COR-KYN-KSRA"}],
            windows_by_corridor_date={"COR-KYN-KSRA": {date(2026, 9, 8): [window]}},
            crews=[crew], crew_availability=[unavailable], equipment=[], equip_availability=[],
            train_movements=[], goods_forecasts=[], planning_week_start=date(2026, 9, 8), planning_days=1,
        )

        result = solve_weekly_plan(solver_in, max_time_seconds=10)

        assert result.status == "INFEASIBLE"
        assert "No available P.Way Gang crew" in result.deferral_reasons["T-CREW"]

    def test_unavailable_or_incompatible_equipment_is_not_scheduled(self):
        task = _make_test_task("T-EQUIPMENT", work_min=30, required_equip=["EQ-001"])
        task = task.model_copy(update={"defect_type": "Rail Grinding"})
        window = CandidateWindow(
            window_id="WIN-EQUIPMENT", corridor_id="COR-KYN-KSRA", date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0), end_time=datetime(2026, 9, 8, 11, 0),
            duration_minutes=60,
        )
        crew = Crew(crew_id="CRW-001", department=Department.ENGINEERING,
                    crew_type="P.Way Gang", skill_tags=[], crew_size=8, home_location="Depot")
        crew_availability = CrewAvailability(
            crew_id="CRW-001", available_from=datetime(2026, 9, 8, 6, 0),
            available_to=datetime(2026, 9, 8, 18, 0), status="AVAILABLE",
        )
        equipment = Equipment(equipment_id="EQ-001", equipment_type="Rail Grinder", home_location="Depot",
                              compatible_task_types=["Track Geometry"], status="ACTIVE")
        equipment_availability = EquipmentAvailability(
            equipment_id="EQ-001", available_from=datetime(2026, 9, 8, 0, 0),
            available_to=datetime(2026, 9, 8, 23, 0), status="AVAILABLE",
        )
        solver_in = SolverInput(
            tasks=[task], assets=[], corridors=[{"corridor_id": "COR-KYN-KSRA"}],
            windows_by_corridor_date={"COR-KYN-KSRA": {date(2026, 9, 8): [window]}},
            crews=[crew], crew_availability=[crew_availability],
            equipment=[equipment], equip_availability=[equipment_availability],
            train_movements=[], goods_forecasts=[], planning_week_start=date(2026, 9, 8), planning_days=1,
        )

        result = solve_weekly_plan(solver_in, max_time_seconds=10)

        assert result.status == "INFEASIBLE"
        assert "incompatible" in result.deferral_reasons["T-EQUIPMENT"]

    def test_post_solve_validator_detects_capacity_overflow(self):
        task = _make_test_task("T1", work_min=180)  # total 210 min
        window = CandidateWindow(
            window_id="WIN-01",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            duration_minutes=120,  # 120m < 210m
            candidate_status=CandidateStatus.VALID,
        )
        block = PlannedBlock(
            block_id="BLK-001",
            plan_id="PLAN-001",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            block_type=BlockType.TRACK,
            task_ids=["T1"],
            status=PlannedBlockStatus.PROPOSED,
            explanation={"window_selected": "WIN-01"},
        )
        ok, errors = validate_solution([block], {"T1": task}, {"WIN-01": window})
        assert ok is False
        assert any("exceeds" in e for e in errors)

    def test_post_solve_validator_detects_isolation_conflict(self):
        t_power = _make_test_task("T-PWR", work_min=30, power_iso=True)
        t_sig = _make_test_task("T-SIG", work_min=30, signal_disc=True)
        window = CandidateWindow(
            window_id="WIN-01",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            duration_minutes=120,
            candidate_status=CandidateStatus.VALID,
        )
        block = PlannedBlock(
            block_id="BLK-001",
            plan_id="PLAN-001",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            block_type=BlockType.COMBINED,
            task_ids=["T-PWR", "T-SIG"],
            status=PlannedBlockStatus.PROPOSED,
            explanation={"window_selected": "WIN-01"},
        )
        ok, errors = validate_solution([block], {"T-PWR": t_power, "T-SIG": t_sig}, {"WIN-01": window})
        assert ok is False
        assert any("isolation" in e for e in errors)

    def test_post_solve_validator_allows_one_task_with_both_isolation_requirements(self):
        task = _make_test_task("T-BOTH", work_min=30, power_iso=True, signal_disc=True)
        window = CandidateWindow(
            window_id="WIN-01",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            duration_minutes=120,
            candidate_status=CandidateStatus.VALID,
        )
        block = PlannedBlock(
            block_id="BLK-001",
            plan_id="PLAN-001",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 12, 0),
            block_type=BlockType.COMBINED,
            task_ids=["T-BOTH"],
            status=PlannedBlockStatus.PROPOSED,
            explanation={"window_selected": "WIN-01"},
        )
        ok, errors = validate_solution([block], {"T-BOTH": task}, {"WIN-01": window})
        assert ok is True
        assert errors == []

    def test_multi_department_co_possession_batching(self):
        """Verify CP-SAT batches Engineering and S&T tasks together on the same corridor."""
        t_eng = _make_test_task("T-ENG", dept=Department.ENGINEERING, work_min=40)
        t_snt = _make_test_task("T-SNT", dept=Department.S_AND_T, work_min=40)
        window = CandidateWindow(
            window_id="WIN-01",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 14, 0),
            duration_minutes=240,
            candidate_status=CandidateStatus.VALID,
        )
        solver_in = SolverInput(
            tasks=[t_eng, t_snt],
            assets=[],
            corridors=[{"corridor_id": "COR-KYN-KSRA"}],
            windows_by_corridor_date={"COR-KYN-KSRA": {date(2026, 9, 8): [window]}},
            crews=[],
            crew_availability=[],
            equipment=[Equipment(
                equipment_id="EQ-TMM-001", equipment_type="Tamping Machine", home_location="Depot",
                compatible_task_types=["Track Geometry Correction"], status="ACTIVE",
            )],
            equip_availability=[EquipmentAvailability(
                equipment_id="EQ-TMM-001", available_from=datetime(2026, 9, 8, 0, 0),
                available_to=datetime(2026, 9, 8, 23, 59), status="AVAILABLE",
            )],
            train_movements=[],
            goods_forecasts=[],
            planning_week_start=date(2026, 9, 8),
            planning_days=1,
        )
        res = solve_weekly_plan(solver_in, max_time_seconds=10)
        assert res.status in ("OPTIMAL", "FEASIBLE")
        assert len(res.planned_blocks) == 1
        block = res.planned_blocks[0]
        # Both tasks batched together
        assert set(block.task_ids) == {"T-ENG", "T-SNT"}
        assert block.block_type == BlockType.COMBINED
        assert "ENGINEERING" in block.department_set
        assert "S_AND_T" in block.department_set
        assert res.validation_passed is True

    def test_heavy_equipment_exclusivity_prevent_simultaneous_overlap(self):
        """Verify 2 tasks needing the same machinery on overlapping windows are not scheduled simultaneously."""
        t1 = _make_test_task("T1", corridor_id="COR-KYN-KSRA", required_equip=["EQ-TMM-001"], work_min=30)
        t2 = _make_test_task("T2", corridor_id="COR-KYN-KJT", required_equip=["EQ-TMM-001"], work_min=30)

        # 2 overlapping windows at the same time
        w1 = CandidateWindow(
            window_id="WIN-01",
            corridor_id="COR-KYN-KSRA",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 11, 30),
            duration_minutes=90,
            candidate_status=CandidateStatus.VALID,
        )
        w2 = CandidateWindow(
            window_id="WIN-02",
            corridor_id="COR-KYN-KJT",
            date=date(2026, 9, 8),
            start_time=datetime(2026, 9, 8, 10, 0),
            end_time=datetime(2026, 9, 8, 11, 30),
            duration_minutes=90,
            candidate_status=CandidateStatus.VALID,
        )
        solver_in = SolverInput(
            tasks=[t1, t2],
            assets=[],
            corridors=[{"corridor_id": "COR-KYN-KSRA"}, {"corridor_id": "COR-KYN-KJT"}],
            windows_by_corridor_date={
                "COR-KYN-KSRA": {date(2026, 9, 8): [w1]},
                "COR-KYN-KJT": {date(2026, 9, 8): [w2]},
            },
            crews=[],
            crew_availability=[],
            equipment=[Equipment(
                equipment_id="EQ-TMM-001", equipment_type="Tamping Machine", home_location="Depot",
                compatible_task_types=["Track Geometry Correction"], status="ACTIVE",
            )],
            equip_availability=[EquipmentAvailability(
                equipment_id="EQ-TMM-001", available_from=datetime(2026, 9, 8, 0, 0),
                available_to=datetime(2026, 9, 8, 23, 59), status="AVAILABLE",
            )],
            train_movements=[],
            goods_forecasts=[],
            planning_week_start=date(2026, 9, 8),
            planning_days=1,
        )
        res = solve_weekly_plan(solver_in, max_time_seconds=10)
        assert res.status in ("OPTIMAL", "FEASIBLE")
        # Only 1 of the 2 can be scheduled due to single equipment availability
        scheduled = sum(len(b.task_ids) for b in res.planned_blocks)
        assert scheduled == 1
        assert len(res.unscheduled_tasks) == 1
