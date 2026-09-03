"""
Tests for Phase 6 — Compatibility Engine.
"""

from datetime import date, datetime

from app.domain.compatibility import (
    check_block_type,
    check_crew_availability,
    check_dependencies,
    check_duration_fit,
    check_equipment_availability,
    check_isolation,
)
from app.schemas.enums import BlockType, Department, Severity, SourceSystem
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask


def _make_task(**kwargs) -> MaintenanceTask:
    defaults = dict(
        task_id="TMS-00001",
        source_system=SourceSystem.TMS,
        source_record_id="TMS-RAW-00001",
        department=Department.ENGINEERING,
        asset_id="AST-ENG-001",
        corridor_id="COR-KYN-KSRA",
        defect_type="Rail Fracture",
        severity=Severity.CRITICAL,
        safety_critical=True,
        detected_at=datetime(2026, 9, 1),
        overdue_days=0,
        operational_impact=90,
        estimated_work_minutes=60,
        setup_minutes=10,
        clearance_minutes=5,
        required_block_type=BlockType.TRACK,
        required_crew_type="P.Way Gang",
        required_crew_count=4,
        status="OPEN",
    )
    defaults.update(kwargs)
    return MaintenanceTask(**defaults)


class TestBlockType:
    def test_track_task_in_track_block(self):
        task = _make_task(required_block_type=BlockType.TRACK)
        ok, _ = check_block_type(task, BlockType.TRACK)
        assert ok

    def test_signal_task_in_track_block(self):
        task = _make_task(required_block_type=BlockType.SIGNAL)
        ok, _ = check_block_type(task, BlockType.TRACK)
        assert ok  # Track blocks can host signal work

    def test_ohe_task_in_track_block(self):
        task = _make_task(required_block_type=BlockType.OHE)
        ok, _ = check_block_type(task, BlockType.TRACK)
        assert not ok

    def test_any_task_in_combined_block(self):
        for bt in [BlockType.TRACK, BlockType.SIGNAL, BlockType.OHE]:
            task = _make_task(required_block_type=bt)
            ok, _ = check_block_type(task, BlockType.COMBINED)
            assert ok


class TestIsolation:
    def test_no_conflict(self):
        task1 = _make_task(task_id="T1", power_isolation_required=False, signal_disconnection_required=False)
        ok, _ = check_isolation(task1, [])
        assert ok

    def test_power_vs_signal_conflict(self):
        task1 = _make_task(task_id="T1", power_isolation_required=True)
        task2 = _make_task(task_id="T2", signal_disconnection_required=True)
        ok, reason = check_isolation(task1, [task2])
        assert not ok
        assert "incompatible" in reason.lower()


class TestDurationFit:
    def test_fits(self):
        task = _make_task(estimated_work_minutes=60, setup_minutes=10, clearance_minutes=5)
        ok, _ = check_duration_fit(task, 120)
        assert ok

    def test_too_long(self):
        task = _make_task(estimated_work_minutes=100, setup_minutes=15, clearance_minutes=10)
        ok, _ = check_duration_fit(task, 60)
        assert not ok


class TestCrewAvailability:
    def test_matching_crew(self):
        task = _make_task(required_crew_type="P.Way Gang", required_crew_count=4)
        crews = [Crew(crew_id="CRW-001", department=Department.ENGINEERING, crew_type="P.Way Gang",
                       skill_tags=["welding"], crew_size=12, home_location="Kalyan Depot")]
        avail = [CrewAvailability(crew_id="CRW-001",
                                   available_from=datetime(2026, 9, 8, 6, 0),
                                   available_to=datetime(2026, 9, 8, 18, 0))]
        ok, _, crew_id = check_crew_availability(
            task, datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 12, 0),
            crews, avail,
        )
        assert ok
        assert crew_id == "CRW-001"

    def test_no_matching_type(self):
        task = _make_task(required_crew_type="OHE Lineman", required_crew_count=2)
        crews = [Crew(crew_id="CRW-001", department=Department.ENGINEERING, crew_type="P.Way Gang",
                       skill_tags=[], crew_size=12, home_location="Depot")]
        avail = [CrewAvailability(crew_id="CRW-001",
                                   available_from=datetime(2026, 9, 8, 6, 0),
                                   available_to=datetime(2026, 9, 8, 18, 0))]
        ok, _, _ = check_crew_availability(
            task, datetime(2026, 9, 8, 10, 0), datetime(2026, 9, 8, 12, 0),
            crews, avail,
        )
        assert not ok


class TestDependencies:
    def test_no_deps(self):
        task = _make_task(dependency_ids=[])
        ok, _ = check_dependencies(task, [])
        assert ok

    def test_unmet_dependency(self):
        task = _make_task(dependency_ids=["TMS-00099"])
        ok, reason = check_dependencies(task, ["TMS-00001"])
        assert not ok
        assert "TMS-00099" in reason

    def test_met_dependency(self):
        task = _make_task(dependency_ids=["TMS-00099"])
        ok, _ = check_dependencies(task, ["TMS-00099"])
        assert ok
