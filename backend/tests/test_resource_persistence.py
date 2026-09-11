from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.database import Base
from app.db.models import CrewAvailabilityModel, CrewModel, EquipmentAvailabilityModel
from app.db.sync import (
    backfill_legacy_synthetic_resource_availability,
    load_dataset_from_db,
    save_generated_data_to_db,
)
from app.generators.seed_generator import SeedGenerator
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


def test_backfills_only_the_complete_legacy_synthetic_resource_set(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)
    seeded = SeedGenerator(seed=42).generate_all()

    save_generated_data_to_db(session, {
        "crews": seeded["crews"],
        "equipment": seeded["equipment"],
    })
    repaired = backfill_legacy_synthetic_resource_availability(session)

    assert repaired == {
        "crews_added": 0,
        "crew_availability_restored": len(seeded["crew_availability"]),
        "equipment_availability_restored": len(seeded["equipment_availability"]),
    }
    assert session.query(CrewAvailabilityModel).count() == len(seeded["crew_availability"])
    assert session.query(EquipmentAvailabilityModel).count() == len(seeded["equipment_availability"])


def test_does_not_infer_availability_for_non_seeded_resources(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)

    save_generated_data_to_db(session, {
        "crews": [Crew(
            crew_id="CRW-IMPORTED-001", department=Department.ENGINEERING,
            crew_type="P.Way Gang", skill_tags=[], crew_size=8, home_location="Imported Depot",
        )],
    })

    assert backfill_legacy_synthetic_resource_availability(session) == {
        "crews_added": 0,
        "crew_availability_restored": 0,
        "equipment_availability_restored": 0,
    }
    assert session.query(CrewAvailabilityModel).count() == 0


def test_upgrades_the_exact_original_seeded_crew_pool(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)
    seeded = SeedGenerator(seed=42).generate_all()

    save_generated_data_to_db(session, {"crews": seeded["crews"][:18]})
    repaired = backfill_legacy_synthetic_resource_availability(session)

    assert repaired["crews_added"] == len(seeded["crews"]) - 18
    assert repaired["crew_availability_restored"] == len(seeded["crew_availability"])
    assert session.query(CrewModel).count() == len(seeded["crews"])
    assert session.query(CrewAvailabilityModel).count() == len(seeded["crew_availability"])


def test_upgrades_pre_relief_synthetic_pool_with_large_and_trc_crews(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.db.sync.init_db", lambda: None)
    seeded = SeedGenerator(seed=42).generate_all()

    save_generated_data_to_db(session, {"crews": seeded["crews"][:42]})
    repaired = backfill_legacy_synthetic_resource_availability(session)

    assert repaired["crews_added"] == 21
    crews = session.query(CrewModel).all()
    assert any(crew.crew_type == "TRC Operator" and crew.crew_size >= 3 for crew in crews)
    assert any(crew.crew_type == "S&T Technician" and crew.crew_size >= 12 for crew in crews)
    assert any(crew.crew_type == "OHE Lineman" and crew.crew_size >= 12 for crew in crews)
