from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.sync import load_dataset_from_db, save_generated_data_to_db
from app.schemas.enums import Department
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability


def test_resource_availability_survives_save_and_reload(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)

    crew = Crew(
        crew_id="CRW-TEST-001", department=Department.ENGINEERING,
        crew_type="P.Way Gang", skill_tags=["welding"], crew_size=8,
        home_location="Test Depot",
    )
    crew_availability = CrewAvailability(
        crew_id="CRW-TEST-001", available_from=datetime(2026, 9, 8, 6, 0),
        available_to=datetime(2026, 9, 8, 18, 0), status="AVAILABLE",
    )
    equipment = Equipment(
        equipment_id="EQ-TEST-001", equipment_type="Rail Grinder",
        home_location="Test Depot", compatible_task_types=["Rail Grinding"], status="ACTIVE",
    )
    equipment_availability = EquipmentAvailability(
        equipment_id="EQ-TEST-001", available_from=datetime(2026, 9, 8, 0, 0),
        available_to=datetime(2026, 9, 8, 23, 59), status="AVAILABLE",
    )

    save_generated_data_to_db(session, {
        "crews": [crew],
        "crew_availability": [crew_availability],
        "equipment": [equipment],
        "equipment_availability": [equipment_availability],
    })
    reloaded = load_dataset_from_db(session)

    assert [item.crew_id for item in reloaded["crews"]] == ["CRW-TEST-001"]
    assert [item.crew_id for item in reloaded["crew_availability"]] == ["CRW-TEST-001"]
    assert [item.equipment_id for item in reloaded["equipment"]] == ["EQ-TEST-001"]
    assert [item.equipment_id for item in reloaded["equipment_availability"]] == ["EQ-TEST-001"]
