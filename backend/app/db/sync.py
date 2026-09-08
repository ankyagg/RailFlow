"""
Database Persistence & Synchronization Layer for RailFlow.

Connects Pydantic schemas / generators with PostgreSQL / SQLite ORM models.
Ensures approved/locked blocks and audit logs persist across restarts and re-generations.
Highly optimized with batch ID checks and bulk operations.
"""

from datetime import datetime, date
from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.db.database import SessionLocal, init_db
from app.db.models import (
    CorridorModel,
    AssetModel,
    MaintenanceTaskModel,
    TrainModel,
    TrainMovementModel,
    GoodsForecastModel,
    CrewModel,
    CrewAvailabilityModel,
    EquipmentModel,
    EquipmentAvailabilityModel,
    PlannedBlockModel,
    AuditLogModel,
    QuarantinedRecordModel,
    BlockApprovalAssessmentModel,
)
from app.schemas.asset import Asset
from app.schemas.task import MaintenanceTask
from app.schemas.train import Train, TrainMovement, GoodsForecast
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.enums import Department, SourceSystem, Severity, BlockType, PlannedBlockStatus


def save_generated_data_to_db(db: Session, generated_data: dict, preserve_locked: bool = True) -> None:
    """
    Persist generated dataset to database.
    Optimized with set-based ID existence checks for high performance.
    """
    init_db()

    # 1. Corridors
    corridors = generated_data.get("corridors", [])
    if corridors:
        existing_cids = {row[0] for row in db.query(CorridorModel.corridor_id).all()}
        new_corridors = [
            CorridorModel(
                corridor_id=c["corridor_id"],
                name=c["name"],
                km_start=c.get("km_start", 0),
                km_end=c.get("km_end", 100),
                number_of_tracks=c.get("number_of_tracks", 1),
            )
            for c in corridors
            if c["corridor_id"] not in existing_cids
        ]
        if new_corridors:
            db.add_all(new_corridors)
            db.commit()

    # 2. Assets
    assets = generated_data.get("assets", [])
    if assets:
        existing_aids = {row[0] for row in db.query(AssetModel.asset_id).all()}
        new_assets = [
            AssetModel(
                asset_id=a.asset_id,
                asset_type=a.asset_type,
                department=a.department.value if isinstance(a.department, Department) else str(a.department),
                corridor_id=a.corridor_id,
                location_description=a.location_description,
                criticality_score=a.criticality_score,
                status=a.status,
                installation_date=a.installation_date,
            )
            for a in assets
            if a.asset_id not in existing_aids
        ]
        if new_assets:
            db.add_all(new_assets)
            db.commit()

    # 3. Tasks
    tasks = generated_data.get("tasks", [])
    if tasks:
        existing_tasks = {t.task_id: t for t in db.query(MaintenanceTaskModel).all()}
        new_tasks = []
        for t in tasks:
            dept_str = t.department.value if isinstance(t.department, Department) else str(t.department)
            source_str = t.source_system.value if isinstance(t.source_system, SourceSystem) else str(t.source_system)
            sev_str = t.severity.value if isinstance(t.severity, Severity) else str(t.severity)
            block_type_str = t.required_block_type.value if isinstance(t.required_block_type, BlockType) else str(t.required_block_type)
            status_str = t.status.value if hasattr(t.status, "value") else str(t.status)

            if t.task_id in existing_tasks:
                rec = existing_tasks[t.task_id]
                rec.failure_risk = t.failure_risk
                rec.operational_impact = t.operational_impact
            else:
                new_tasks.append(MaintenanceTaskModel(
                    task_id=t.task_id,
                    source_system=source_str,
                    source_record_id=t.source_record_id,
                    department=dept_str,
                    asset_id=t.asset_id,
                    corridor_id=t.corridor_id,
                    defect_type=t.defect_type,
                    severity=sev_str,
                    safety_critical=t.safety_critical,
                    detected_at=t.detected_at,
                    due_at=t.due_at,
                    overdue_days=t.overdue_days,
                    failure_risk=t.failure_risk,
                    operational_impact=t.operational_impact,
                    estimated_work_minutes=t.estimated_work_minutes,
                    setup_minutes=t.setup_minutes,
                    clearance_minutes=t.clearance_minutes,
                    required_block_type=block_type_str,
                    track_occupation_required=t.track_occupation_required,
                    signal_disconnection_required=t.signal_disconnection_required,
                    power_isolation_required=t.power_isolation_required,
                    required_crew_type=t.required_crew_type,
                    required_crew_count=t.required_crew_count,
                    required_equipment_ids=t.required_equipment_ids,
                    dependency_ids=t.dependency_ids,
                    status=status_str,
                    zone=t.zone,
                    division=t.division,
                    section=t.section,
                    line=t.line,
                    km_chainage=t.km_chainage,
                    location_description=t.location_description,
                ))
        if new_tasks:
            db.add_all(new_tasks)
        db.commit()

    # 4. Trains
    trains = generated_data.get("trains", [])
    if trains:
        existing_tids = {row[0] for row in db.query(TrainModel.train_id).all()}
        new_trains = []
        for tr in trains:
            if tr.train_id not in existing_tids:
                p_class = tr.priority_class.value if hasattr(tr.priority_class, "value") else str(tr.priority_class)
                new_trains.append(TrainModel(
                    train_id=tr.train_id,
                    train_no=tr.train_no,
                    train_name=tr.train_name,
                    train_type=tr.train_type,
                    priority_class=p_class,
                    priority_weight=tr.priority_weight,
                ))
        if new_trains:
            db.add_all(new_trains)
            db.commit()

    # 5. Movements
    movements = generated_data.get("movements", [])
    if movements:
        existing_mids = {row[0] for row in db.query(TrainMovementModel.movement_id).all()}
        new_movements = []
        for m in movements:
            if m.movement_id not in existing_mids:
                dir_str = m.direction.value if hasattr(m.direction, "value") else str(m.direction)
                src_str = m.source.value if hasattr(m.source, "value") else str(m.source)
                new_movements.append(TrainMovementModel(
                    movement_id=m.movement_id,
                    train_id=m.train_id,
                    corridor_id=m.corridor_id,
                    service_date=m.service_date,
                    direction=dir_str,
                    entry_time=m.entry_time,
                    exit_time=m.exit_time,
                    source=src_str,
                ))
        if new_movements:
            db.add_all(new_movements)
            db.commit()

    # 6. Crews
    crews = generated_data.get("crews", [])
    if crews:
        existing_crws = {row[0] for row in db.query(CrewModel.crew_id).all()}
        new_crews = []
        for c in crews:
            if c.crew_id not in existing_crws:
                dept_str = c.department.value if hasattr(c.department, "value") else str(c.department)
                new_crews.append(CrewModel(
                    crew_id=c.crew_id,
                    department=dept_str,
                    crew_type=c.crew_type,
                    skill_tags=c.skill_tags,
                    crew_size=c.crew_size,
                    home_location=c.home_location,
                ))
        if new_crews:
            db.add_all(new_crews)
            db.commit()

    # 7. Equipment
    equip = generated_data.get("equipment", [])
    if equip:
        existing_eqs = {row[0] for row in db.query(EquipmentModel.equipment_id).all()}
        new_eq = []
        for eq in equip:
            if eq.equipment_id not in existing_eqs:
                new_eq.append(EquipmentModel(
                    equipment_id=eq.equipment_id,
                    equipment_type=eq.equipment_type,
                    home_location=eq.home_location,
                    compatible_task_types=eq.compatible_task_types,
                    status=eq.status,
                ))
        if new_eq:
            db.add_all(new_eq)
            db.commit()

    # 7a. Crew availability (required solver input, retained across restarts)
    crew_availability = generated_data.get("crew_availability", [])
    if crew_availability:
        existing = {
            (record.crew_id, record.available_from, record.available_to)
            for record in db.query(CrewAvailabilityModel).all()
        }
        new_records = [
            CrewAvailabilityModel(
                crew_id=record.crew_id,
                available_from=record.available_from,
                available_to=record.available_to,
                status=record.status.value if hasattr(record.status, "value") else str(record.status),
            )
            for record in crew_availability
            if (record.crew_id, record.available_from, record.available_to) not in existing
        ]
        if new_records:
            db.add_all(new_records)
            db.commit()

    # 7b. Equipment availability (required solver input, retained across restarts)
    equipment_availability = generated_data.get("equipment_availability", [])
    if equipment_availability:
        existing = {
            (record.equipment_id, record.available_from, record.available_to)
            for record in db.query(EquipmentAvailabilityModel).all()
        }
        new_records = [
            EquipmentAvailabilityModel(
                equipment_id=record.equipment_id,
                available_from=record.available_from,
                available_to=record.available_to,
                status=record.status.value if hasattr(record.status, "value") else str(record.status),
            )
            for record in equipment_availability
            if (record.equipment_id, record.available_from, record.available_to) not in existing
        ]
        if new_records:
            db.add_all(new_records)
            db.commit()

    # 8. Goods Forecasts
    goods = generated_data.get("goods_forecasts", [])
    if goods:
        existing_gfs = {row[0] for row in db.query(GoodsForecastModel.forecast_id).all()}
        new_goods = []
        for g in goods:
            if g.forecast_id not in existing_gfs:
                src_str = g.source.value if hasattr(g.source, "value") else str(g.source)
                new_goods.append(GoodsForecastModel(
                    forecast_id=g.forecast_id,
                    corridor_id=g.corridor_id,
                    service_date=g.service_date,
                    window_start=g.window_start,
                    window_end=g.window_end,
                    expected_goods_trains=g.expected_goods_trains,
                    confidence=g.confidence,
                    commodity_class=g.commodity_class,
                    source=src_str,
                ))
        if new_goods:
            db.add_all(new_goods)
            db.commit()


def load_dataset_from_db(db: Session) -> dict:
    """
    Load dataset from database into dict format expected by get_data_store().
    Reconstructs Pydantic objects for assets, tasks, trains, crews, equipment, etc.
    """
    init_db()

    # Corridors
    cor_records = db.query(CorridorModel).all()
    corridors = [
        {
            "corridor_id": c.corridor_id,
            "name": c.name,
            "km_start": c.km_start,
            "km_end": c.km_end,
            "number_of_tracks": c.number_of_tracks,
        }
        for c in cor_records
    ]

    # Assets
    asset_records = db.query(AssetModel).all()
    assets = [
        Asset(
            asset_id=a.asset_id,
            asset_type=a.asset_type,
            department=Department(a.department) if a.department in Department.__members__ or a.department in [d.value for d in Department] else a.department,
            corridor_id=a.corridor_id,
            location_description=a.location_description,
            criticality_score=a.criticality_score,
            status=a.status,
            installation_date=a.installation_date,
        )
        for a in asset_records
    ]

    # Maintenance Tasks
    task_records = db.query(MaintenanceTaskModel).all()
    tasks = []
    quarantined_task_ids = set()
    for t in task_records:
        try:
            tasks.append(MaintenanceTask(
                task_id=t.task_id,
                source_system=t.source_system,
                source_record_id=t.source_record_id,
                department=t.department,
                asset_id=t.asset_id,
                corridor_id=t.corridor_id,
                defect_type=t.defect_type,
                severity=t.severity,
                safety_critical=t.safety_critical,
                detected_at=t.detected_at,
                due_at=t.due_at,
                overdue_days=t.overdue_days,
                failure_risk=t.failure_risk,
                operational_impact=t.operational_impact,
                estimated_work_minutes=t.estimated_work_minutes,
                setup_minutes=t.setup_minutes,
                clearance_minutes=t.clearance_minutes,
                required_block_type=t.required_block_type,
                track_occupation_required=t.track_occupation_required,
                signal_disconnection_required=t.signal_disconnection_required,
                power_isolation_required=t.power_isolation_required,
                required_crew_type=t.required_crew_type,
                required_crew_count=t.required_crew_count,
                required_equipment_ids=t.required_equipment_ids or [],
                dependency_ids=t.dependency_ids or [],
                status=t.status,
                zone=t.zone,
                division=t.division,
                section=t.section,
                line=t.line,
                km_chainage=t.km_chainage,
                location_description=t.location_description,
            ))
        except Exception as err:
            import logging
            task_id = getattr(t, "task_id", "UNKNOWN")
            quarantine_id = f"QTN-MAINTENANCE-TASK-{task_id}"
            raw_payload = {
                column.name: (
                    getattr(t, column.name).isoformat()
                    if isinstance(getattr(t, column.name), (date, datetime))
                    else getattr(t, column.name)
                )
                for column in MaintenanceTaskModel.__table__.columns
            }
            existing = db.query(QuarantinedRecordModel).filter_by(quarantine_id=quarantine_id).first()
            if existing:
                existing.validation_error = str(err)
                existing.raw_payload = raw_payload
                existing.last_detected_at = datetime.utcnow()
                existing.status = "QUARANTINED"
            else:
                db.add(QuarantinedRecordModel(
                    quarantine_id=quarantine_id,
                    entity_type="MaintenanceTask",
                    source_system=getattr(t, "source_system", None),
                    source_record_id=getattr(t, "source_record_id", None),
                    canonical_record_id=task_id,
                    validation_error=str(err),
                    raw_payload=raw_payload,
                ))
            quarantined_task_ids.add(task_id)
            logging.getLogger(__name__).warning(
                f"[sync] Could not reconstruct task {getattr(t, 'task_id', '?')} "
                f"from DB — skipping. Reason: {err}"
            )

    if quarantined_task_ids:
        db.commit()

    # Trains
    train_records = db.query(TrainModel).all()
    trains = [
        Train(
            train_id=tr.train_id,
            train_no=tr.train_no,
            train_name=tr.train_name,
            train_type=tr.train_type,
            priority_class=tr.priority_class,
            priority_weight=tr.priority_weight,
        )
        for tr in train_records
    ]

    # Movements
    mov_records = db.query(TrainMovementModel).all()
    movements = [
        TrainMovement(
            movement_id=m.movement_id,
            train_id=m.train_id,
            corridor_id=m.corridor_id,
            service_date=m.service_date,
            direction=m.direction,
            entry_time=m.entry_time,
            exit_time=m.exit_time,
            source=m.source,
        )
        for m in mov_records
    ]

    # Crews
    crew_records = db.query(CrewModel).all()
    crews = [
        Crew(
            crew_id=c.crew_id,
            department=c.department,
            crew_type=c.crew_type,
            skill_tags=c.skill_tags or [],
            crew_size=c.crew_size,
            home_location=c.home_location,
        )
        for c in crew_records
    ]
    crew_availability = [
        CrewAvailability(
            crew_id=record.crew_id,
            available_from=record.available_from,
            available_to=record.available_to,
            status=record.status,
        )
        for record in db.query(CrewAvailabilityModel).all()
    ]

    # Equipment
    eq_records = db.query(EquipmentModel).all()
    equipment = [
        Equipment(
            equipment_id=eq.equipment_id,
            equipment_type=eq.equipment_type,
            home_location=eq.home_location,
            compatible_task_types=eq.compatible_task_types or [],
            status=eq.status,
        )
        for eq in eq_records
    ]
    equipment_availability = [
        EquipmentAvailability(
            equipment_id=record.equipment_id,
            available_from=record.available_from,
            available_to=record.available_to,
            status=record.status,
        )
        for record in db.query(EquipmentAvailabilityModel).all()
    ]

    # Goods Forecasts
    goods_records = db.query(GoodsForecastModel).all()
    goods_forecasts = [
        GoodsForecast(
            forecast_id=g.forecast_id,
            corridor_id=g.corridor_id,
            service_date=g.service_date,
            window_start=g.window_start,
            window_end=g.window_end,
            expected_goods_trains=g.expected_goods_trains,
            confidence=g.confidence,
            commodity_class=g.commodity_class,
            source=g.source,
        )
        for g in goods_records
    ]

    # Planned Blocks (dict registry format for API compatibility)
    block_records = db.query(PlannedBlockModel).all()
    planned_blocks = {}
    for b in block_records:
        planned_blocks[b.block_id] = {
            "block_id": b.block_id,
            "plan_id": b.plan_id,
            "corridor_id": b.corridor_id,
            "date": b.date.isoformat() if isinstance(b.date, (date, datetime)) else str(b.date),
            "start_time": b.start_time.isoformat() if isinstance(b.start_time, datetime) else str(b.start_time),
            "end_time": b.end_time.isoformat() if isinstance(b.end_time, datetime) else str(b.end_time),
            "block_type": b.block_type,
            "task_ids": b.task_ids or [],
            "department_set": b.department_set or [],
            "crew_ids": b.crew_ids or [],
            "equipment_ids": b.equipment_ids or [],
            "isolation_requirements": b.isolation_requirements or [],
            "status": b.status,
            "objective_score": b.objective_score,
            "operational_cost": b.operational_cost,
            "utilization": b.utilization,
            "locked": b.locked,
            "explanation": b.explanation or {},
            "approval": b.approval,
            "rejection": b.rejection,
            "stored_at": b.stored_at.isoformat() if isinstance(b.stored_at, datetime) else str(b.stored_at),
        }

    # Audit logs
    audit_records = db.query(AuditLogModel).order_by(AuditLogModel.timestamp.desc()).all()
    audits = [
        {
            "audit_id": a.audit_id,
            "timestamp": a.timestamp.isoformat() if isinstance(a.timestamp, datetime) else str(a.timestamp),
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "action": a.action,
            "actor": a.actor,
            "reason": a.reason,
            "before": a.before_state,
            "after": a.after_state,
        }
        for a in audit_records
    ]

    validation_issues = [
        {
            "quarantine_id": record.quarantine_id,
            "entity_type": record.entity_type,
            "source_system": record.source_system,
            "source_record_id": record.source_record_id,
            "canonical_record_id": record.canonical_record_id,
            "validation_error": record.validation_error,
            "status": record.status,
            "first_detected_at": record.first_detected_at.isoformat(),
            "last_detected_at": record.last_detected_at.isoformat(),
        }
        for record in db.query(QuarantinedRecordModel)
        .filter_by(status="QUARANTINED")
        .order_by(QuarantinedRecordModel.last_detected_at.desc())
        .all()
    ]

    # Block approval assessments — reload from DB so they survive restarts
    block_approval_assessments: dict = {}
    try:
        from app.schemas.approval import BlockAssessment
        for r in db.query(BlockApprovalAssessmentModel).all():
            try:
                a = BlockAssessment(**(r.payload or {}))
                if r.decision:
                    a.decision = r.decision
                a.status = r.status
                block_approval_assessments[r.assessment_id] = a
            except Exception:
                pass  # Malformed record — skip
    except Exception:
        pass

    return {
        "corridors": corridors,
        "assets": assets,
        "tasks": tasks,
        "trains": trains,
        "movements": movements,
        "crews": crews,
        "crew_availability": crew_availability,
        "equipment": equipment,
        "equipment_availability": equipment_availability,
        "goods_forecasts": goods_forecasts,
        "planned_blocks": planned_blocks,
        "block_approval_audits": audits,
        "validation_issues": validation_issues,
        "block_approval_assessments": block_approval_assessments,
        "dataset_metadata": {"persisted": True, "source": "PostgreSQL/SQLite Database"},
    }


def save_task_to_db(db: Session, t: MaintenanceTask) -> None:
    """Save or update an individual MaintenanceTask directly in the database."""
    init_db()
    dept_str = t.department.value if isinstance(t.department, Department) else str(t.department)
    source_str = t.source_system.value if isinstance(t.source_system, SourceSystem) else str(t.source_system)
    sev_str = t.severity.value if isinstance(t.severity, Severity) else str(t.severity)
    block_type_str = t.required_block_type.value if isinstance(t.required_block_type, BlockType) else str(t.required_block_type)
    status_str = t.status.value if hasattr(t.status, "value") else str(t.status)

    existing = db.query(MaintenanceTaskModel).filter_by(task_id=t.task_id).first()
    if existing:
        existing.failure_risk = t.failure_risk
        existing.operational_impact = t.operational_impact
        existing.status = status_str
    else:
        db.add(MaintenanceTaskModel(
            task_id=t.task_id,
            source_system=source_str,
            source_record_id=t.source_record_id,
            department=dept_str,
            asset_id=t.asset_id,
            corridor_id=t.corridor_id,
            defect_type=t.defect_type,
            severity=sev_str,
            safety_critical=t.safety_critical,
            detected_at=t.detected_at,
            due_at=t.due_at,
            overdue_days=t.overdue_days,
            failure_risk=t.failure_risk,
            operational_impact=t.operational_impact,
            estimated_work_minutes=t.estimated_work_minutes,
            setup_minutes=t.setup_minutes,
            clearance_minutes=t.clearance_minutes,
            required_block_type=block_type_str,
            track_occupation_required=t.track_occupation_required,
            signal_disconnection_required=t.signal_disconnection_required,
            power_isolation_required=t.power_isolation_required,
            required_crew_type=t.required_crew_type,
            required_crew_count=t.required_crew_count,
            required_equipment_ids=t.required_equipment_ids or [],
            dependency_ids=t.dependency_ids or [],
            status=status_str,
            zone=t.zone,
            division=t.division,
            section=t.section,
            line=t.line,
            km_chainage=t.km_chainage,
            location_description=t.location_description,
        ))
    db.commit()


def save_planned_block_to_db(db: Session, block_dict: dict) -> None:
    """Save or update a PlannedBlock entry in database."""
    init_db()
    block_id = block_dict["block_id"]
    existing = db.query(PlannedBlockModel).filter_by(block_id=block_id).first()

    def _parse_dt(val):
        if isinstance(val, datetime):
            return val
        if isinstance(val, str):
            return datetime.fromisoformat(val.replace("Z", "+00:00"))
        return datetime.utcnow()

    def _parse_date(val):
        if isinstance(val, date):
            return val
        if isinstance(val, str):
            return date.fromisoformat(val.split("T")[0])
        return date.today()

    b_date = _parse_date(block_dict.get("date", date.today()))
    b_start = _parse_dt(block_dict.get("start_time"))
    b_end = _parse_dt(block_dict.get("end_time"))

    if existing:
        existing.status = block_dict.get("status", existing.status)
        existing.locked = block_dict.get("locked", existing.locked)
        existing.approval = block_dict.get("approval", existing.approval)
        existing.rejection = block_dict.get("rejection", existing.rejection)
        existing.task_ids = block_dict.get("task_ids", existing.task_ids)
        existing.department_set = block_dict.get("department_set", existing.department_set)
        existing.explanation = block_dict.get("explanation", existing.explanation)
    else:
        db.add(PlannedBlockModel(
            block_id=block_id,
            plan_id=block_dict.get("plan_id"),
            corridor_id=block_dict.get("corridor_id", "WR-BDTS-BVI"),
            date=b_date,
            start_time=b_start,
            end_time=b_end,
            block_type=block_dict.get("block_type", "TRACK"),
            task_ids=block_dict.get("task_ids", []),
            department_set=block_dict.get("department_set", []),
            crew_ids=block_dict.get("crew_ids", []),
            equipment_ids=block_dict.get("equipment_ids", []),
            isolation_requirements=block_dict.get("isolation_requirements", []),
            status=block_dict.get("status", "PROPOSED"),
            objective_score=block_dict.get("objective_score", 0.0),
            operational_cost=block_dict.get("operational_cost", 0.0),
            utilization=block_dict.get("utilization", 0.0),
            locked=block_dict.get("locked", False),
            explanation=block_dict.get("explanation", {}),
            approval=block_dict.get("approval"),
            rejection=block_dict.get("rejection"),
        ))
    db.commit()


def save_audit_log_to_db(db: Session, audit_dict: dict) -> None:
    """Save an audit log entry into the database (idempotent)."""
    init_db()
    ts = audit_dict.get("timestamp")
    if isinstance(ts, str):
        try:
            ts = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        except Exception:
            ts = datetime.utcnow()
    elif not isinstance(ts, datetime):
        ts = datetime.utcnow()

    aid = audit_dict.get("audit_id", f"AUD-{datetime.utcnow().timestamp()}")
    existing = db.query(AuditLogModel).filter_by(audit_id=aid).first()
    if existing:
        existing.timestamp = ts
        existing.entity_type = audit_dict.get("entity_type", "PlannedBlock")
        existing.entity_id = audit_dict.get("entity_id", "UNKNOWN")
        existing.action = audit_dict.get("action", "UNKNOWN")
        existing.actor = audit_dict.get("actor", "SYSTEM")
        existing.reason = audit_dict.get("reason")
        existing.before_state = audit_dict.get("before")
        existing.after_state = audit_dict.get("after")
    else:
        db.add(AuditLogModel(
            audit_id=aid,
            timestamp=ts,
            entity_type=audit_dict.get("entity_type", "PlannedBlock"),
            entity_id=audit_dict.get("entity_id", "UNKNOWN"),
            action=audit_dict.get("action", "UNKNOWN"),
            actor=audit_dict.get("actor", "SYSTEM"),
            reason=audit_dict.get("reason"),
            before_state=audit_dict.get("before"),
            after_state=audit_dict.get("after"),
        ))
    db.commit()


def delete_planned_block_from_db(db: Session, block_id: str) -> None:
    """Delete a planned block from DB."""
    init_db()
    block = db.query(PlannedBlockModel).filter_by(block_id=block_id).first()
    if block:
        db.delete(block)
        db.commit()


def save_assessment_to_db(db: Session, assessment) -> None:
    """
    Persist a BlockAssessment Pydantic object to the
    block_approval_assessments table. Uses model_dump(mode='json')
    to ensure datetime/date/time fields are JSON-serialisable.
    """
    init_db()
    aid = assessment.assessment_id
    existing = db.query(BlockApprovalAssessmentModel).filter_by(assessment_id=aid).first()

    # Use mode='json' so datetime, date, time objects become ISO strings
    payload_dict = assessment.model_dump(mode='json')

    block_id = payload_dict.get("request", {}).get("block_id", aid)

    if existing:
        existing.validation_status = assessment.validation_status
        existing.status = assessment.status
        existing.revision_no = assessment.revision_no
        existing.payload = payload_dict
        existing.decision = assessment.decision
    else:
        db.add(BlockApprovalAssessmentModel(
            assessment_id=aid,
            block_id=block_id,
            validation_status=assessment.validation_status,
            status=assessment.status,
            revision_no=assessment.revision_no,
            payload=payload_dict,
            decision=assessment.decision,
        ))
    db.commit()


def load_assessments_from_db(db: Session) -> dict:
    """
    Reload all BlockApprovalAssessment records from DB into a dict keyed
    by assessment_id.  Returns empty dict if none.  Used by get_data_store()
    to restore in-memory assessment cache on startup.
    """
    from app.schemas.approval import BlockAssessment
    records = db.query(BlockApprovalAssessmentModel).all()
    result = {}
    for r in records:
        try:
            payload = r.payload or {}
            assessment = BlockAssessment(**payload)
            if r.decision:
                assessment.decision = r.decision
            assessment.status = r.status
            result[r.assessment_id] = assessment
        except Exception:
            pass  # Malformed record — skip silently, log would be better
    return result


def sync_corridors_from_csv(db: Session) -> int:
    """
    Bulk-upsert all corridors from corridors_maharashtra_with_locals.csv
    into the corridors table.  Called during generate_data() so the DB
    always has the full 371-corridor dataset, not just the 17 pilot ones.
    Returns the number of corridors upserted.
    """
    import os, csv as csv_mod
    init_db()

    csv_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "raw",
                     "corridors_maharashtra_with_locals.csv")
    )
    if not os.path.exists(csv_path):
        print(f"[Corridors] CSV not found at {csv_path} — skipping full sync.")
        return 0

    # Deduplicate by corridor_id (CSV has one row per day_of_week)
    seen: set = set()
    rows = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        for row in csv_mod.DictReader(f):
            cid = row.get("corridor_id", "").strip()
            if not cid or cid in seen:
                continue
            seen.add(cid)

            def _f(v):
                try: return float(v) if v and v.strip() else None
                except: return None
            def _i(v):
                try: return int(float(v)) if v and v.strip() else 0
                except: return 0
            def _b(v):
                return str(v).upper().strip() == "TRUE"

            from_name = row.get("from_station_name", "").strip()
            to_name   = row.get("to_station_name",   "").strip()
            name      = f"{from_name} – {to_name}" if from_name and to_name else cid
            tracks    = _i(row.get("number_of_tracks", "1")) or 1

            rows.append({
                "corridor_id":      cid,
                "name":             name,
                "km_start":         0,
                "km_end":           int(_f(row.get("length_km")) or 0),
                "number_of_tracks": tracks,
                "from_code":        row.get("from_station_code", "").strip() or None,
                "from_name":        from_name or None,
                "to_code":          row.get("to_station_code",   "").strip() or None,
                "to_name":          to_name   or None,
                "zone":             row.get("zone_code", "").strip() or None,
                "division":         row.get("division",  "").strip() or None,
                "length_km":        _f(row.get("length_km")),
                "from_lat":         _f(row.get("from_latitude")),
                "from_lng":         _f(row.get("from_longitude")),
                "to_lat":           _f(row.get("to_latitude")),
                "to_lng":           _f(row.get("to_longitude")),
                "total_trains":     _i(row.get("total_train_count")),
                "is_bidirectional": _b(row.get("is_bidirectional", "True")),
            })

    if not rows:
        return 0

    # Upsert — update existing, insert new
    existing_ids = {r[0] for r in db.query(CorridorModel.corridor_id).all()}
    new_rows = []
    for r in rows:
        if r["corridor_id"] in existing_ids:
            rec = db.query(CorridorModel).filter_by(corridor_id=r["corridor_id"]).first()
            if rec:
                for k, v in r.items():
                    if k != "corridor_id":
                        setattr(rec, k, v)
        else:
            new_rows.append(CorridorModel(**r))

    if new_rows:
        db.add_all(new_rows)
    db.commit()
    print(f"[Corridors] Synced {len(rows)} corridors from CSV to DB.")
    return len(rows)
