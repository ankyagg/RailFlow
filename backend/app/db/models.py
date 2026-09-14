"""
SQLAlchemy ORM Models for RailFlow.
Matches the canonical schemas in DATA_MODEL.md.
"""

from datetime import datetime, date
from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    DateTime,
    Date,
    Text,
    JSON,
    ForeignKey,
    Index,
)
from app.db.database import Base


class CorridorModel(Base):
    __tablename__ = "corridors"

    corridor_id        = Column(String(64),  primary_key=True, index=True)
    name               = Column(String(128), nullable=False)
    km_start           = Column(Integer,     default=0)
    km_end             = Column(Integer,     default=100)
    number_of_tracks   = Column(Integer,     default=1)
    # Full fields from corridors_maharashtra_with_locals.csv
    from_code          = Column(String(16),  nullable=True)
    from_name          = Column(String(128), nullable=True)
    to_code            = Column(String(16),  nullable=True)
    to_name            = Column(String(128), nullable=True)
    zone               = Column(String(16),  nullable=True)
    division           = Column(String(128), nullable=True)
    length_km          = Column(Float,       nullable=True)
    from_lat           = Column(Float,       nullable=True)
    from_lng           = Column(Float,       nullable=True)
    to_lat             = Column(Float,       nullable=True)
    to_lng             = Column(Float,       nullable=True)
    total_trains       = Column(Integer,     default=0)
    is_bidirectional   = Column(Boolean,     default=True)


class AssetModel(Base):
    __tablename__ = "assets"

    asset_id = Column(String(64), primary_key=True, index=True)
    asset_type = Column(String(64), nullable=False)
    department = Column(String(32), nullable=False)
    corridor_id = Column(String(64), ForeignKey("corridors.corridor_id"), nullable=False, index=True)
    location_description = Column(Text, nullable=True)
    criticality_score = Column(Integer, default=50)
    status = Column(String(32), default="ACTIVE")
    installation_date = Column(Date, nullable=True)


class MaintenanceTaskModel(Base):
    __tablename__ = "maintenance_tasks"

    task_id = Column(String(64), primary_key=True, index=True)
    source_system = Column(String(32), nullable=False)
    source_record_id = Column(String(64), nullable=False)
    department = Column(String(32), nullable=False, index=True)
    asset_id = Column(String(64), ForeignKey("assets.asset_id"), nullable=False, index=True)
    corridor_id = Column(String(64), ForeignKey("corridors.corridor_id"), nullable=False, index=True)
    defect_type = Column(String(128), nullable=False)
    severity = Column(String(32), nullable=False)
    safety_critical = Column(Boolean, default=False)
    detected_at = Column(DateTime, nullable=False)
    due_at = Column(DateTime, nullable=True)
    overdue_days = Column(Integer, default=0)
    failure_risk = Column(Float, nullable=True)
    operational_impact = Column(Integer, default=50)
    estimated_work_minutes = Column(Integer, nullable=False)
    setup_minutes = Column(Integer, default=15)
    clearance_minutes = Column(Integer, default=15)
    required_block_type = Column(String(32), nullable=False)
    track_occupation_required = Column(Boolean, default=True)
    signal_disconnection_required = Column(Boolean, default=False)
    power_isolation_required = Column(Boolean, default=False)
    required_crew_type = Column(String(64), nullable=True)
    required_crew_count = Column(Integer, default=2)
    required_equipment_ids = Column(JSON, default=list)
    dependency_ids = Column(JSON, default=list)
    status = Column(String(32), default="OPEN", index=True)
    zone = Column(String(16), nullable=True)
    division = Column(String(32), nullable=True)
    section = Column(String(64), nullable=True)
    line = Column(String(64), nullable=True)
    km_chainage = Column(String(32), nullable=True)
    location_description = Column(Text, nullable=True)


class TrainModel(Base):
    __tablename__ = "trains"

    train_id = Column(String(64), primary_key=True, index=True)
    train_no = Column(String(32), nullable=False)
    train_name = Column(String(128), nullable=False)
    train_type = Column(String(32), nullable=False)
    priority_class = Column(String(32), nullable=False)
    priority_weight = Column(Float, default=1.0)


class TrainMovementModel(Base):
    __tablename__ = "train_movements"

    movement_id = Column(String(64), primary_key=True, index=True)
    train_id = Column(String(64), ForeignKey("trains.train_id"), nullable=False, index=True)
    corridor_id = Column(String(64), ForeignKey("corridors.corridor_id"), nullable=False, index=True)
    service_date = Column(Date, nullable=False, index=True)
    direction = Column(String(16), nullable=False)
    entry_time = Column(DateTime, nullable=False)
    exit_time = Column(DateTime, nullable=False)
    source = Column(String(32), default="COA")

    __table_args__ = (
        Index("idx_movement_corridor_time", "corridor_id", "entry_time", "exit_time"),
    )


class GoodsForecastModel(Base):
    __tablename__ = "goods_forecasts"

    forecast_id = Column(String(64), primary_key=True, index=True)
    corridor_id = Column(String(64), ForeignKey("corridors.corridor_id"), nullable=False, index=True)
    service_date = Column(Date, nullable=False, index=True)
    window_start = Column(DateTime, nullable=False)
    window_end = Column(DateTime, nullable=False)
    expected_goods_trains = Column(Integer, default=1)
    confidence = Column(Float, default=0.8)
    commodity_class = Column(String(64), nullable=True)
    source = Column(String(32), default="COA")


class CrewModel(Base):
    __tablename__ = "crews"

    crew_id = Column(String(64), primary_key=True, index=True)
    department = Column(String(32), nullable=False)
    crew_type = Column(String(64), nullable=False)
    skill_tags = Column(JSON, default=list)
    crew_size = Column(Integer, default=4)
    home_location = Column(String(128), nullable=True)


class CrewAvailabilityModel(Base):
    __tablename__ = "crew_availability"

    id = Column(Integer, primary_key=True, autoincrement=True)
    crew_id = Column(String(64), ForeignKey("crews.crew_id"), nullable=False, index=True)
    available_from = Column(DateTime, nullable=False)
    available_to = Column(DateTime, nullable=False)
    status = Column(String(32), default="AVAILABLE")


class EquipmentModel(Base):
    __tablename__ = "equipment"

    equipment_id = Column(String(64), primary_key=True, index=True)
    equipment_type = Column(String(64), nullable=False)
    home_location = Column(String(128), nullable=True)
    compatible_task_types = Column(JSON, default=list)
    status = Column(String(32), default="ACTIVE")


class EquipmentAvailabilityModel(Base):
    __tablename__ = "equipment_availability"

    id = Column(Integer, primary_key=True, autoincrement=True)
    equipment_id = Column(String(64), ForeignKey("equipment.equipment_id"), nullable=False, index=True)
    available_from = Column(DateTime, nullable=False)
    available_to = Column(DateTime, nullable=False)
    status = Column(String(32), default="AVAILABLE")


class PlannedBlockModel(Base):
    __tablename__ = "planned_blocks"

    block_id = Column(String(64), primary_key=True, index=True)
    plan_id = Column(String(64), nullable=True, index=True)
    corridor_id = Column(String(64), ForeignKey("corridors.corridor_id"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    block_type = Column(String(32), nullable=False)
    task_ids = Column(JSON, default=list)
    department_set = Column(JSON, default=list)
    crew_ids = Column(JSON, default=list)
    equipment_ids = Column(JSON, default=list)
    isolation_requirements = Column(JSON, default=list)
    status = Column(String(32), default="PROPOSED", index=True)
    objective_score = Column(Float, default=0.0)
    operational_cost = Column(Float, default=0.0)
    utilization = Column(Float, default=0.0)
    locked = Column(Boolean, default=False, index=True)
    explanation = Column(JSON, default=dict)
    approval = Column(JSON, nullable=True)
    rejection = Column(JSON, nullable=True)
    dept_concurrences = Column(JSON, nullable=True)  # {dept: {officer, timestamp, status, conditions}}
    stored_at = Column(DateTime, default=datetime.utcnow)


class PlanningRunModel(Base):
    __tablename__ = "planning_runs"

    run_id               = Column(String(64),  primary_key=True, index=True)
    plan_id              = Column(String(64),  nullable=False, index=True)
    planning_horizon     = Column(String(32),  default="WEEKLY")
    trigger              = Column(String(32),  default="MANUAL")   # MANUAL | EVENT | REOPTIMIZE
    triggered_by         = Column(String(64),  nullable=True)       # actor / event_id
    planning_week_start  = Column(Date,        nullable=True)
    planning_days        = Column(Integer,     default=7)
    data_version         = Column(String(64),  nullable=True)
    solver_version       = Column(String(64),  nullable=True)
    started_at           = Column(DateTime,    default=datetime.utcnow, index=True)
    completed_at         = Column(DateTime,    nullable=True)
    status               = Column(String(32),  default="RUNNING")   # RUNNING | OPTIMAL | FEASIBLE | INFEASIBLE | FAILED
    objective_value      = Column(Float,       nullable=True)
    tasks_considered     = Column(Integer,     default=0)
    tasks_scheduled      = Column(Integer,     default=0)
    tasks_deferred       = Column(Integer,     default=0)
    blocks_produced      = Column(Integer,     default=0)
    locked_blocks_protected = Column(Integer,  default=0)
    solver_wall_seconds  = Column(Float,       nullable=True)
    scheduler_type       = Column(String(32),  default="CPSAT")   # CPSAT | RL | BASELINE
    # Full result snapshot so the UI can reload the last plan without re-running
    result_snapshot      = Column(JSON,        nullable=True)


class RLModelVersionModel(Base):
    """Registry table for tracking trained RL model artifacts and metrics."""
    __tablename__ = "rl_model_versions"

    model_id             = Column(String(64),  primary_key=True, index=True)
    version              = Column(String(32),  nullable=False)
    algorithm            = Column(String(32),  default="MaskablePPO")
    training_stage       = Column(String(32),  default="behavior_cloning")
    training_episodes    = Column(Integer,     default=0)
    training_scenarios   = Column(Integer,     default=0)
    reward_config        = Column(JSON,        default=dict)
    feature_version      = Column(String(16),  default="v1")
    evaluation_metrics   = Column(JSON,        default=dict)
    cpsat_comparison     = Column(JSON,        default=dict)
    created_at           = Column(DateTime,    default=datetime.utcnow)
    model_path           = Column(String(256), nullable=False)
    is_active            = Column(Boolean,     default=False, index=True)
    model_type           = Column(String(32),  default="sb3_maskable_ppo")


class AuditLogModel(Base):
    __tablename__ = "audit_logs"

    audit_id = Column(String(64), primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(64), nullable=False, index=True)
    action = Column(String(32), nullable=False)
    actor = Column(String(64), nullable=False)
    reason = Column(Text, nullable=True)
    before_state = Column(JSON, nullable=True)
    after_state = Column(JSON, nullable=True)


class QuarantinedRecordModel(Base):
    """Invalid source data retained outside planning input for operator review."""
    __tablename__ = "quarantined_records"

    quarantine_id = Column(String(96), primary_key=True, index=True)
    entity_type = Column(String(64), nullable=False, index=True)
    source_system = Column(String(32), nullable=True, index=True)
    source_record_id = Column(String(64), nullable=True, index=True)
    canonical_record_id = Column(String(64), nullable=True, index=True)
    validation_error = Column(Text, nullable=False)
    raw_payload = Column(JSON, nullable=False)
    first_detected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    last_detected_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    status = Column(String(32), default="QUARANTINED", nullable=False, index=True)


class BlockApprovalAssessmentModel(Base):
    __tablename__ = "block_approval_assessments"

    assessment_id = Column(String(64), primary_key=True, index=True)
    block_id = Column(String(64), nullable=False, index=True)
    validation_status = Column(String(32), default="VALID")
    status = Column(String(32), default="PENDING")
    revision_no = Column(Integer, default=1)
    payload = Column(JSON, nullable=False)
    decision = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AssetMaintenanceHistoryModel(Base):
    """
    Historical maintenance, failure and condition records per asset.
    Used as training data for the XGBoost failure-risk prediction model.
    Loaded from data/raw/asset_maintenance_history_v3.csv on startup.
    """
    __tablename__ = "asset_maintenance_history"

    record_id                  = Column(String(64),  primary_key=True, index=True)
    asset_id                   = Column(String(64),  nullable=False, index=True)
    asset_type                 = Column(String(64),  nullable=False)
    department                 = Column(String(32),  nullable=False, index=True)
    corridor_id                = Column(String(64),  nullable=False, index=True)
    zone                       = Column(String(16),  nullable=True)
    division                   = Column(String(128), nullable=True)
    installation_year          = Column(Integer,     nullable=True)
    asset_age_years            = Column(Integer,     nullable=True)
    cumulative_tonnage_mt      = Column(Float,       nullable=True)
    total_trains_per_week      = Column(Integer,     nullable=True)
    last_inspection_date       = Column(Date,        nullable=True)
    days_since_inspection      = Column(Integer,     nullable=True)
    last_maintenance_date      = Column(Date,        nullable=True)
    days_since_maintenance     = Column(Integer,     nullable=True)
    maintenance_count_lifetime = Column(Integer,     nullable=True)
    failure_count_lifetime     = Column(Integer,     nullable=True)
    last_failure_date          = Column(Date,        nullable=True)
    days_since_last_failure    = Column(Float,       nullable=True)   # Float — CSV has 1025.0 style values
    track_geometry_index       = Column(Float,       nullable=True)
    season_risk_category       = Column(String(16),  nullable=True)
    defect_count_last_12m      = Column(Integer,     nullable=True)
    last_renewal_year          = Column(Integer,     nullable=True)
    days_since_renewal         = Column(Integer,     nullable=True)
    inspection_defects_found   = Column(Integer,     nullable=True)
    maintenance_type_last      = Column(String(32),  nullable=True)
    failure_risk_label         = Column(Float,       nullable=True)   # Target variable for ML training


class UserModel(Base):
    """
    Platform users with bcrypt-hashed passwords and RBAC roles.
    Demo users are seeded on startup from auth/models.py.
    All demo data is labelled synthetic.
    """
    __tablename__ = "users"

    username         = Column(String(64),  primary_key=True, index=True)
    hashed_password  = Column(String(256), nullable=False)
    role             = Column(String(32),  nullable=False, index=True)
    display_name     = Column(String(128), nullable=False)
    designation      = Column(String(128), default="")
    is_active        = Column(Boolean,     default=True,  index=True)
    is_synthetic     = Column(Boolean,     default=False, index=True)  # True for seeded demo accounts
    created_at       = Column(DateTime,    default=datetime.utcnow)
    last_login_at    = Column(DateTime,    nullable=True)


class RecoveryProposalModel(Base):
    """
    Traffic recovery proposals for deferred maintenance tasks.
    Maintains provenance, engineering validation flags, and COA approval decisions.
    """
    __tablename__ = "recovery_proposals"

    proposal_id   = Column(String(64), primary_key=True, index=True)
    task_id       = Column(String(64), nullable=False, index=True)
    corridor_id   = Column(String(64), nullable=False, index=True)
    action_type   = Column(String(32), nullable=False, index=True)
    status        = Column(String(32), default="PROPOSED", nullable=False, index=True)
    proposal_data = Column(JSON, nullable=False)
    decision_data = Column(JSON, nullable=True)
    created_at    = Column(DateTime, default=datetime.utcnow)
    updated_at    = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

