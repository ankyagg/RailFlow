from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import MaintenanceTaskModel, QuarantinedRecordModel
from app.db.sync import load_dataset_from_db


def test_invalid_task_is_quarantined_with_source_traceability(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)

    session.add(MaintenanceTaskModel(
        task_id="TMS-INVALID-001",
        source_system="TMS",
        source_record_id="RAW-INVALID-001",
        department="ENGINEERING",
        asset_id="AST-MISSING",
        corridor_id="COR-MISSING",
        defect_type="Invalid imported task",
        severity="NOT_A_SEVERITY",
        safety_critical=False,
        detected_at=datetime(2026, 9, 8),
        overdue_days=0,
        operational_impact=50,
        estimated_work_minutes=60,
        setup_minutes=15,
        clearance_minutes=15,
        required_block_type="TRACK",
        track_occupation_required=True,
        signal_disconnection_required=False,
        power_isolation_required=False,
        required_crew_type="P.Way Gang",
        required_crew_count=4,
        required_equipment_ids=[],
        dependency_ids=[],
        status="OPEN",
    ))
    session.commit()

    store = load_dataset_from_db(session)

    assert store["tasks"] == []
    assert len(store["validation_issues"]) == 1
    issue = store["validation_issues"][0]
    assert issue["canonical_record_id"] == "TMS-INVALID-001"
    assert issue["source_record_id"] == "RAW-INVALID-001"
    assert issue["status"] == "QUARANTINED"
    assert "severity" in issue["validation_error"]
    assert session.query(QuarantinedRecordModel).count() == 1
