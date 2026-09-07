"""
MaintenanceTask schema — the unified defect/work record from TMS, SMMS, or TDMS.

This is the core entity that drives the entire planning pipeline.
Each task carries its source system origin, required resources,
isolation needs, and the fields the priority engine scores against.
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.enums import (
    BlockType,
    Department,
    Severity,
    SourceSystem,
    TaskStatus,
)


class MaintenanceTask(BaseModel):
    """Canonical maintenance task — one defect or work item from any department."""

    task_id: str = Field(..., description="Unique task ID, e.g. TMS-01042")
    source_system: SourceSystem = Field(..., description="Originating system: TMS | SMMS | TDMS")
    source_record_id: str = Field(..., description="Original record ID in the source system")
    department: Department
    asset_id: str = Field(..., description="Asset this task relates to")
    corridor_id: str = Field(..., description="Corridor where work is required")

    # Defect description
    defect_type: str = Field(..., description="e.g. Rail Fracture, Point Machine Overhaul, OHE Inspection")
    severity: Severity
    safety_critical: bool = Field(False, description="True if failure poses immediate safety risk")

    # Timing
    detected_at: datetime
    due_at: Optional[datetime] = None
    overdue_days: int = Field(0, ge=0)

    # Risk & impact scores (inputs to priority engine)
    failure_risk: Optional[int] = Field(None, ge=0, le=100, description="ML failure-risk score, null until Phase 14")
    operational_impact: int = Field(0, ge=0, le=100, description="Impact on train operations if not fixed")

    # Work requirements
    estimated_work_minutes: int = Field(..., gt=0)
    setup_minutes: int = Field(0, ge=0)
    clearance_minutes: int = Field(0, ge=0)

    # Block & isolation requirements
    required_block_type: BlockType
    track_occupation_required: bool = True
    signal_disconnection_required: bool = False
    power_isolation_required: bool = False

    # Resource requirements
    required_crew_type: str = Field(..., description="e.g. P.Way Gang, S&T Crew, OHE Crew")
    required_crew_count: int = Field(1, ge=1)
    required_equipment_ids: List[str] = Field(default_factory=list)

    # Dependencies
    dependency_ids: List[str] = Field(
        default_factory=list,
        description="Task IDs that must complete before this task",
    )

    # Status
    status: TaskStatus = TaskStatus.OPEN

    # Railway location details (Zone, Division, Section, Line, KM/Chainage)
    zone: Optional[str] = Field(None, description="Railway Zone e.g. CR, WR, KR")
    division: Optional[str] = Field(None, description="Railway Division e.g. Mumbai, Pune")
    section: Optional[str] = Field(None, description="Railway Section e.g. Kalyan - Kasara")
    line: Optional[str] = Field(None, description="Track Line e.g. UP Line, DOWN Line")
    km_chainage: Optional[str] = Field(None, description="Railway KM Marker & Chainage offset e.g. 12/4")
    latitude: Optional[float] = Field(None, description="Optional GPS Latitude")
    longitude: Optional[float] = Field(None, description="Optional GPS Longitude")
    location_description: Optional[str] = Field(None, description="Full formatted location summary")

    # Station pair
    from_station: Optional[str] = Field(None, description="Start station of affected section")
    to_station: Optional[str] = Field(None, description="End station of affected section")

    # Requested block window (inspector preference)
    requested_date: Optional[str] = Field(None, description="Preferred block date ISO e.g. 2026-09-15")
    block_start_time: Optional[str] = Field(None, description="Preferred block start HH:MM")
    block_end_time: Optional[str] = Field(None, description="Preferred block end HH:MM")

    # Operational risk assessment
    risk_likelihood: Optional[str] = Field(None, description="LOW | MEDIUM | HIGH")
    risk_severity_level: Optional[str] = Field(None, description="MINOR | MODERATE | MAJOR | CATASTROPHIC")
    risk_mitigation: Optional[str] = Field(None, description="Mitigation measures")
    risk_owner: Optional[str] = Field(None, description="Responsible owner name/designation")

    # Alternative operating arrangements
    alternative_arrangements: Optional[str] = Field(None, description="Notes on single-line working, diversion etc.")

    # Priority score (computed by priority engine, not set at ingestion)
    priority_score: Optional[float] = Field(None, ge=0, le=100)

    model_config = {"json_schema_extra": {"examples": [
        {
            "task_id": "TMS-00101",
            "source_system": "TMS",
            "source_record_id": "TMS-RAW-00101",
            "department": "ENGINEERING",
            "asset_id": "AST-ENG-001",
            "corridor_id": "CR-KYN-KSRA",
            "defect_type": "Rail Fracture",
            "severity": "CRITICAL",
            "safety_critical": True,
            "detected_at": "2026-09-01T08:30:00",
            "overdue_days": 0,
            "operational_impact": 90,
            "estimated_work_minutes": 120,
            "setup_minutes": 15,
            "clearance_minutes": 10,
            "required_block_type": "TRACK",
            "required_crew_type": "P.Way Gang",
            "required_crew_count": 8,
            "zone": "CR",
            "division": "Mumbai",
            "section": "Kalyan – Kasara",
            "line": "UP Line",
            "km_chainage": "58/14",
            "location_description": "CR / Mumbai Div / Kalyan – Kasara / UP Line @ KM 58/14",
            "status": "OPEN",
        }
    ]}}


class CreateTaskRequest(BaseModel):
    """Payload for submitting a new field defect/maintenance demand from TMS, SMMS, or TDMS."""

    department: Department
    defect_type: str
    corridor_id: str
    asset_id: Optional[str] = None
    severity: Severity = Severity.MEDIUM
    safety_critical: bool = False
    estimated_work_minutes: int = Field(60, gt=0)
    setup_minutes: int = Field(15, ge=0)
    clearance_minutes: int = Field(10, ge=0)
    operational_impact: int = Field(50, ge=0, le=100)
    required_block_type: Optional[BlockType] = None
    track_occupation_required: bool = True
    signal_disconnection_required: bool = False
    power_isolation_required: bool = False
    required_crew_type: Optional[str] = None
    required_crew_count: int = Field(4, ge=1)

    # Railway Location Reporting Fields
    zone: Optional[str] = Field(None, description="Railway Zone e.g. CR, WR, KR")
    division: Optional[str] = Field(None, description="Railway Division e.g. Mumbai, Pune")
    section: Optional[str] = Field(None, description="Railway Section e.g. Kalyan – Kasara")
    line: Optional[str] = Field(None, description="Track Line e.g. UP Line, DOWN Line")
    km_chainage: Optional[str] = Field(None, description="Railway KM Marker & Chainage offset e.g. 12/4")
    latitude: Optional[float] = Field(None, description="Optional GPS Latitude")
    longitude: Optional[float] = Field(None, description="Optional GPS Longitude")
    location_description: Optional[str] = Field(None, description="Custom location text summary")

    # Station pair (from/to) — now captured at defect submission
    from_station: Optional[str] = Field(None, description="Start station of affected section e.g. Kalyan")
    to_station: Optional[str] = Field(None, description="End station of affected section e.g. Kasara")

    # Requested block window — inspector's preferred date and time window
    requested_date: Optional[str] = Field(None, description="Preferred block date ISO e.g. 2026-09-15")
    block_start_time: Optional[str] = Field(None, description="Preferred block start time HH:MM e.g. 01:00")
    block_end_time: Optional[str] = Field(None, description="Preferred block end time HH:MM e.g. 04:30")

    # Operational risk assessment (inspector-provided)
    risk_likelihood: Optional[str] = Field(None, description="Risk likelihood: LOW | MEDIUM | HIGH")
    risk_severity_level: Optional[str] = Field(None, description="Risk consequence severity: MINOR | MODERATE | MAJOR | CATASTROPHIC")
    risk_mitigation: Optional[str] = Field(None, description="Mitigation measures described by inspector")
    risk_owner: Optional[str] = Field(None, description="Name/designation responsible for risk management")

    # Alternative operating arrangements — inspector notes
    alternative_arrangements: Optional[str] = Field(None, description="Single-line working, diversion routes, bus substitution etc.")

