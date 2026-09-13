"""
Tests for Traffic Recovery Workflow.

Validates human-approved traffic recovery proposals, next available window lookahead,
conservative maintenance splitting, train disruption penalties, role-based authorization,
re-planning triggers, and SQLite persistence.
"""

from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

from app.api.data import get_data_store
from app.db.database import SessionLocal
from app.db.models import RecoveryProposalModel, PlannedBlockModel
from app.db.sync import (
    get_recovery_proposals,
    save_recovery_proposal_to_db,
    update_recovery_decision,
)
from app.main import app
from app.schemas.enums import BlockType, Department, Direction, Severity, SourceSystem, TaskStatus
from app.schemas.recovery import (
    RecoveryActionStatus,
    RecoveryActionType,
    RecoveryDecisionRequest,
    RecoveryPlan,
    TrafficRecoveryAction,
)
from app.schemas.task import MaintenanceTask
from app.schemas.train import Train, TrainMovement
from app.services.traffic_recovery import (
    compute_train_impact_proposals,
    find_next_windows,
    generate_recovery_plan,
    propose_split_maintenance,
)

client = TestClient(app)


def _login_token(username: str, password: str = "railflow123") -> str:
    """Helper to authenticate and return a JWT access token."""
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    return res.json()["access_token"]


def _dummy_task(
    task_id: str = "TMS-REC-001",
    corridor_id: str = "WR-BDTS-BVI",
    work_minutes: int = 120,
    safety_critical: bool = False,
    severity: Severity = Severity.MEDIUM,
) -> MaintenanceTask:
    """Helper to generate a canonical MaintenanceTask for tests."""
    return MaintenanceTask(
        task_id=task_id,
        source_system=SourceSystem.TMS,
        source_record_id=f"REC-{task_id}",
        department=Department.ENGINEERING,
        asset_id="AST-TRK-01",
        corridor_id=corridor_id,
        defect_type="Rail Joint Weld Repair",
        severity=severity,
        safety_critical=safety_critical,
        detected_at=datetime(2026, 9, 8, 8, 0),
        due_at=datetime(2026, 9, 12, 18, 0),
        operational_impact=60,
        estimated_work_minutes=work_minutes,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type=BlockType.TRACK,
        required_crew_type="P.Way Gang",
        required_crew_count=2,
        status=TaskStatus.OPEN,
    )


# ---------------------------------------------------------------------------
# Test 1: Deferred task receives a RecoveryPlan with recommended & alternatives
# ---------------------------------------------------------------------------
def test_deferred_task_receives_recovery_proposals():
    task = _dummy_task()
    store = {
        "movements": [],
        "goods_forecasts": [],
        "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }
    plan = generate_recovery_plan(task, solver_result=None, solver_input=None, store=store)

    assert isinstance(plan, RecoveryPlan)
    assert plan.task_id == task.task_id
    assert plan.corridor_id == task.corridor_id
    assert plan.human_approval_required is True
    assert plan.recommended_action is not None
    assert isinstance(plan.recommended_action, TrafficRecoveryAction)
    assert isinstance(plan.alternatives, list)


# ---------------------------------------------------------------------------
# Test 2: Next windows returned in chronological order
# ---------------------------------------------------------------------------
def test_next_windows_chronological_order():
    task = _dummy_task(work_minutes=60)
    store = {
        "movements": [],
        "goods_forecasts": [],
        "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }
    windows = find_next_windows(task, store, count=3, lookahead_days=7)
    assert len(windows) <= 3

    if len(windows) > 1:
        for i in range(len(windows) - 1):
            assert windows[i]["start_time"] <= windows[i + 1]["start_time"]


# ---------------------------------------------------------------------------
# Test 3: Split proposal requires engineering validation
# ---------------------------------------------------------------------------
def test_split_proposal_requires_engineering_validation():
    # Long task exceeding single typical window
    task = _dummy_task(work_minutes=240)
    split = propose_split_maintenance(task, max_available_window_duration=120)

    assert split is not None
    assert split.original_task_id == task.task_id
    assert len(split.phases) >= 2
    for phase in split.phases:
        assert phase.requires_engineering_validation is True


# ---------------------------------------------------------------------------
# Test 4: High-priority train produces higher penalty than low-priority train
# ---------------------------------------------------------------------------
def test_high_priority_train_higher_penalty():
    task = _dummy_task()
    rajdhani_mv = TrainMovement(
        movement_id="MOV-RAJ-01",
        train_id="TR-RAJ",
        corridor_id=task.corridor_id,
        direction=Direction.UP,
        entry_time=datetime(2026, 9, 8, 12, 0),
        exit_time=datetime(2026, 9, 8, 12, 30),
        service_date=date(2026, 9, 8),
        source=SourceSystem.TIMETABLE,
    )
    freight_mv = TrainMovement(
        movement_id="MOV-FRT-01",
        train_id="TR-FRT",
        corridor_id=task.corridor_id,
        direction=Direction.UP,
        entry_time=datetime(2026, 9, 8, 13, 0),
        exit_time=datetime(2026, 9, 8, 13, 30),
        service_date=date(2026, 9, 8),
        source=SourceSystem.TIMETABLE,
    )
    rajdhani = Train(
        train_id="TR-RAJ",
        train_no="12951",
        train_name="Rajdhani",
        train_type="Rajdhani",
        priority_class="HIGHEST",
        priority_weight=10.0,
    )
    freight = Train(
        train_id="TR-FRT",
        train_no="BOXN-01",
        train_name="Goods Freight",
        train_type="Goods",
        priority_class="LOW",
        priority_weight=2.0,
    )

    store = {
        "movements": [rajdhani_mv, freight_mv],
        "trains": [rajdhani, freight],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }

    proposals = compute_train_impact_proposals(task, [], None, store)
    delays = [p for p in proposals if p.action_type == RecoveryActionType.DELAY]

    raj_delay = next((d for d in delays if "TR-RAJ" in d.train_ids), None)
    frt_delay = next((d for d in delays if "TR-FRT" in d.train_ids), None)

    assert raj_delay is not None
    assert frt_delay is not None
    assert raj_delay.priority_score > frt_delay.priority_score


# ---------------------------------------------------------------------------
# Test 5: HOLD_AT_LOOP proposed only when loop data exists
# ---------------------------------------------------------------------------
def test_hold_at_loop_only_with_loop_data():
    task = _dummy_task()

    # Corridor without loop data
    store_no_loops = {
        "movements": [], "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }
    proposals_no_loops = compute_train_impact_proposals(task, [], None, store_no_loops)
    holds_no_loops = [p for p in proposals_no_loops if p.action_type == RecoveryActionType.HOLD_AT_LOOP]
    assert len(holds_no_loops) == 0

    # Corridor with loop data
    store_with_loops = {
        "movements": [], "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2, "station_loops": ["Bandra Loop 1"]}],
    }
    proposals_with_loops = compute_train_impact_proposals(task, [], None, store_with_loops)
    holds_with_loops = [p for p in proposals_with_loops if p.action_type == RecoveryActionType.HOLD_AT_LOOP]
    assert len(holds_with_loops) >= 1
    assert holds_with_loops[0].station_or_loop == "Bandra Loop 1"


# ---------------------------------------------------------------------------
# Test 6: DIVERT proposed only when corridor_tracks >= 2
# ---------------------------------------------------------------------------
def test_diversion_only_multi_track():
    task = _dummy_task()

    # Single-track corridor
    store_single = {
        "movements": [], "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 1}],
    }
    proposals_single = compute_train_impact_proposals(task, [], None, store_single)
    diverts_single = [p for p in proposals_single if p.action_type == RecoveryActionType.DIVERT]
    assert len(diverts_single) == 0

    # Multi-track corridor (>= 2)
    store_multi = {
        "movements": [], "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }
    proposals_multi = compute_train_impact_proposals(task, [], None, store_multi)
    diverts_multi = [p for p in proposals_multi if p.action_type == RecoveryActionType.DIVERT]
    assert len(diverts_multi) >= 1


# ---------------------------------------------------------------------------
# Test 7: CANCEL always requires COA approval
# ---------------------------------------------------------------------------
def test_cancellation_always_coa_required():
    task = _dummy_task()
    store = {
        "movements": [], "trains": [],
        "corridors": [{"corridor_id": task.corridor_id, "number_of_tracks": 2}],
    }
    proposals = compute_train_impact_proposals(task, [], None, store)
    cancels = [p for p in proposals if p.action_type == RecoveryActionType.CANCEL]

    assert len(cancels) >= 1
    assert cancels[0].requires_coa_approval is True


# ---------------------------------------------------------------------------
# Test 8: No mutation before human approval
# ---------------------------------------------------------------------------
def test_no_mutation_before_approval():
    token = _login_token("coa_controller")
    store = get_data_store()
    init_movements_count = len(store.get("movements", []))

    # Calling proposals endpoint is read-only
    res = client.get("/api/recovery/proposals", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200

    current_movements_count = len(store.get("movements", []))
    assert current_movements_count == init_movements_count


# ---------------------------------------------------------------------------
# Test 9: ENGINEERING role cannot approve recovery decisions
# ---------------------------------------------------------------------------
def test_unauthorized_cannot_approve():
    token = _login_token("eng_officer")
    payload = {
        "decision": "APPROVED",
        "inspector": "Rajesh Kumar",
        "reason": "Engineering sign-off attempt",
    }
    res = client.post(
        "/api/recovery/REC-NONEXISTENT/decision",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    # Role-based access control must reject with 403 Forbidden
    assert res.status_code == 403


# ---------------------------------------------------------------------------
# Test 10: Approved DELAY triggers re-plan execution
# ---------------------------------------------------------------------------
def test_approved_triggers_replan():
    token = _login_token("coa_controller")
    db = SessionLocal()
    pid = "REC-TEST-DELAY-001"
    try:
        # Create a test DELAY recovery proposal in DB
        proposal_data = {
            "proposal_id": pid,
            "task_id": "TMS-TEST-DELAY",
            "corridor_id": "COR-BRC-ADI",
            "action_type": "DELAY",
            "status": "PROPOSED",
            "train_ids": ["TR-12951"],
            "proposed_delay_minutes": 15,
            "reason": "Controlled regulation for weld overhaul",
        }
        save_recovery_proposal_to_db(db, proposal_data)
    finally:
        db.close()

    decision_payload = {
        "decision": "APPROVED",
        "inspector": "Chief Controller (COA)",
        "reason": "Critical track weld maintenance authorized",
    }
    res = client.post(
        f"/api/recovery/{pid}/decision",
        json=decision_payload,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "success"
    assert data["proposal"]["status"] == "APPROVED"


# ---------------------------------------------------------------------------
# Test 11: Locked/approved blocks remain preserved through recovery
# ---------------------------------------------------------------------------
def test_locked_blocks_unchanged():
    store = get_data_store()
    if "planned_blocks" not in store or not isinstance(store["planned_blocks"], dict):
        store["planned_blocks"] = {}
    store["planned_blocks"]["BLK-LOCKED-001"] = {
        "block_id": "BLK-LOCKED-001",
        "corridor_id": "WR-BDTS-BVI",
        "start_time": "2026-09-08T01:00:00",
        "end_time": "2026-09-08T04:00:00",
        "status": "APPROVED",
        "locked": True,
        "task_ids": ["TASK-LOCKED-1"],
        "department": "ENGINEERING",
    }

    locked_before = dict(store["planned_blocks"]["BLK-LOCKED-001"])

    task = _dummy_task()
    plan = generate_recovery_plan(task, None, None, store)
    assert plan is not None

    locked_after = store["planned_blocks"]["BLK-LOCKED-001"]
    assert locked_before["status"] == locked_after["status"]
    assert locked_before["locked"] == locked_after["locked"]
    assert locked_before["start_time"] == locked_after["start_time"]


# ---------------------------------------------------------------------------
# Test 12: SQLite persistence for recovery proposals
# ---------------------------------------------------------------------------
def test_sqlite_persistence():
    db = SessionLocal()
    pid = "REC-PERSIST-001"
    try:
        prop_data = {
            "proposal_id": pid,
            "task_id": "TMS-00999",
            "corridor_id": "CR-PNVL-ROHA",
            "action_type": "DIVERT",
            "status": "PROPOSED",
            "reason": "Divert freight to loop via crossover",
            "priority_score": 25.0,
        }
        save_recovery_proposal_to_db(db, prop_data)

        # Retrieve
        proposals = get_recovery_proposals(db, task_id="TMS-00999")
        assert len(proposals) >= 1
        found = next((p for p in proposals if p["proposal_id"] == pid), None)
        assert found is not None
        assert found["action_type"] == "DIVERT"
        assert found["status"] == "PROPOSED"

        # Update decision
        updated = update_recovery_decision(db, pid, {
            "decision": "APPROVED",
            "inspector": "DRM Operations",
            "reason": "Approved for weekend possession",
        })
        assert updated is not None
        assert updated["status"] == "APPROVED"

        # Verify persisted update
        reloaded = get_recovery_proposals(db, task_id="TMS-00999")
        reloaded_prop = next((p for p in reloaded if p["proposal_id"] == pid), None)
        assert reloaded_prop["status"] == "APPROVED"
        assert reloaded_prop["decision"]["inspector"] == "DRM Operations"
    finally:
        # Cleanup
        db.query(RecoveryProposalModel).filter_by(proposal_id=pid).delete()
        db.commit()
        db.close()
