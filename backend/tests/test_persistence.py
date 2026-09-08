"""
Tests for PostgreSQL / SQLite Database Persistence in RailFlow.
Verifies that approved and locked blocks survive dataset resets and server restarts.
"""

import pytest
from datetime import datetime, date
from app.db.database import SessionLocal, init_db, engine, Base
from app.db.models import PlannedBlockModel, AuditLogModel, MaintenanceTaskModel
from app.db.sync import save_planned_block_to_db, save_audit_log_to_db, load_dataset_from_db, save_generated_data_to_db
from app.api.data import generate_data, get_data_store
from app.api.blocks import store_blocks, approve_block, StoreBlocksRequest, ApproveRequest


def test_database_initialization():
    """Verify that tables are created without error."""
    init_db()
    db = SessionLocal()
    try:
        # Query planned blocks table
        blocks_count = db.query(PlannedBlockModel).count()
        assert isinstance(blocks_count, int)
    finally:
        db.close()

def test_approved_block_persistence():
    """
    Test that an approved/locked block:
    1. Saves properly into PlannedBlockModel and AuditLogModel.
    2. Survives calls to load_dataset_from_db.
    3. Survives re-running generate_data (preserve_locked=True).
    """
    init_db()
    db = SessionLocal()

    test_block = {
        "block_id": "BLK-PERSIST-TEST-001",
        "plan_id": "PLN-TEST-001",
        "corridor_id": "WR-BDTS-BVI",
        "date": "2026-09-08",
        "start_time": "2026-09-08T10:00:00",
        "end_time": "2026-09-08T12:00:00",
        "block_type": "TRACK",
        "task_ids": ["TMS-00001"],
        "department_set": ["ENGINEERING"],
        "status": "APPROVED",
        "locked": True,
        "approval": {
            "inspector": "Sr. DEN Mumbai",
            "approved_at": datetime.utcnow().isoformat(),
            "conditions": "Speed restriction 30 km/h after block",
        },
    }

    try:
        # Save block to DB
        save_planned_block_to_db(db, test_block)

        # Save audit log
        save_audit_log_to_db(db, {
            "audit_id": "AUD-PERSIST-001",
            "entity_type": "PlannedBlock",
            "entity_id": "BLK-PERSIST-TEST-001",
            "action": "APPROVE",
            "actor": "Sr. DEN Mumbai",
            "reason": "Routine track renewal approved",
        })

        # Reload from DB
        loaded_store = load_dataset_from_db(db)
        blocks = loaded_store.get("planned_blocks", {})
        assert "BLK-PERSIST-TEST-001" in blocks
        assert blocks["BLK-PERSIST-TEST-001"]["status"] == "APPROVED"
        assert blocks["BLK-PERSIST-TEST-001"]["locked"] is True
        assert blocks["BLK-PERSIST-TEST-001"]["approval"]["inspector"] == "Sr. DEN Mumbai"

        # Verify audit record was reloaded
        audits = loaded_store.get("block_approval_audits", [])
        assert any(a["entity_id"] == "BLK-PERSIST-TEST-001" and a["action"] == "APPROVE" for a in audits)

    finally:
        db.close()


def test_reseed_preserves_approved_blocks():
    """
    Verify that triggering data generation re-seeds base data
    while keeping previously approved/locked blocks intact.
    """
    db = SessionLocal()
    try:
        # 1. Save an approved block
        test_block = {
            "block_id": "BLK-LOCKED-KEEP-002",
            "plan_id": "PLN-TEST-002",
            "corridor_id": "CR-PNVL-ROHA",
            "date": "2026-09-09",
            "start_time": "2026-09-09T01:00:00",
            "end_time": "2026-09-09T04:00:00",
            "block_type": "OHE",
            "task_ids": ["TDMS-00002"],
            "department_set": ["TRACTION"],
            "status": "APPROVED",
            "locked": True,
        }
        save_planned_block_to_db(db, test_block)

        # 2. Trigger generate_data API function
        # Generate endpoint is intentionally admin-protected; call its logic
        # with the required synthetic admin identity in this persistence test.
        from app.auth.models import User, UserRole
        result = generate_data(User(
            username="admin", role=UserRole.ADMIN, display_name="Administrator",
            designation="DRM", allowed_systems=[], color="rose",
        ))
        assert result["status"] == "generated_and_persisted"

        # 3. Check that the locked block is STILL in the data store
        store = get_data_store()
        assert "BLK-LOCKED-KEEP-002" in store["planned_blocks"]
        assert store["planned_blocks"]["BLK-LOCKED-KEEP-002"]["locked"] is True
        assert store["planned_blocks"]["BLK-LOCKED-KEEP-002"]["status"] == "APPROVED"

    finally:
        db.close()


def test_create_task_persists_to_database():
    """
    Verify that reporting a defect via create_task writes directly
    to the maintenance_tasks table and shows up in the department view.
    """
    from fastapi.testclient import TestClient
    from app.main import app
    from sqlalchemy import text

    client = TestClient(app)
    login = client.post("/api/auth/login", json={"username": "eng_officer", "password": "railflow123"})
    res = client.post("/api/tasks/", json={
        "department": "ENGINEERING",
        "corridor_id": "WR-BDTS-BVI",
        "defect_type": "Switch/Crossing Chipping Defect",
        "severity": "HIGH",
        "safety_critical": True,
        "operational_impact": 75,
        "estimated_work_minutes": 110,
        "setup_minutes": 15,
        "clearance_minutes": 15,
        "required_crew_count": 6,
        "location_description": "WR / Mumbai Div / Down Fast @ KM 12/4",
    }, headers={"Authorization": f"Bearer {login.json()['access_token']}"})
    assert res.status_code == 200
    created_task = res.json()["task"]
    task_id = created_task["task_id"]

    # Verify task exists in maintenance_tasks table and tms_tasks view
    db = SessionLocal()
    try:
        task_in_db = db.query(MaintenanceTaskModel).filter_by(task_id=task_id).first()
        assert task_in_db is not None
        assert task_in_db.defect_type == "Switch/Crossing Chipping Defect"

        # Check view
        view_row = db.execute(text(f"SELECT task_id, source_system FROM tms_tasks WHERE task_id = '{task_id}';")).fetchone()
        assert view_row is not None
        assert view_row[0] == task_id
        assert view_row[1] == "TMS"
    finally:
        db.close()
