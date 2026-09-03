"""
Resource schemas — Crew and Equipment with availability windows.

Crew and equipment are shared resources that the CP-SAT solver
must schedule without overlap (BR-05: Resource exclusivity).
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field

from app.schemas.enums import AvailabilityStatus, Department


class Crew(BaseModel):
    """A maintenance crew unit (gang)."""

    crew_id: str = Field(..., description="e.g. CRW-ENG-001")
    department: Department
    crew_type: str = Field(..., description="e.g. P.Way Gang, S&T Technician, OHE Lineman")
    skill_tags: List[str] = Field(default_factory=list, description="e.g. ['welding', 'tamping']")
    crew_size: int = Field(..., ge=1)
    home_location: str = Field(..., description="Depot or station base")

    model_config = {"json_schema_extra": {"examples": [
        {
            "crew_id": "CRW-ENG-001",
            "department": "ENGINEERING",
            "crew_type": "P.Way Gang",
            "skill_tags": ["track_renewal", "welding", "tamping"],
            "crew_size": 12,
            "home_location": "Kalyan Depot",
        }
    ]}}


class CrewAvailability(BaseModel):
    """Availability window for a crew unit."""

    crew_id: str
    available_from: datetime
    available_to: datetime
    status: AvailabilityStatus = AvailabilityStatus.AVAILABLE


class Equipment(BaseModel):
    """A piece of heavy maintenance machinery."""

    equipment_id: str = Field(..., description="e.g. EQ-TMM-001")
    equipment_type: str = Field(..., description="e.g. Tamping Machine, Tower Wagon, Rail Grinder")
    home_location: str
    compatible_task_types: List[str] = Field(
        default_factory=list,
        description="Task defect_types this equipment can service",
    )
    status: str = Field("ACTIVE", description="ACTIVE | MAINTENANCE | UNAVAILABLE")

    model_config = {"json_schema_extra": {"examples": [
        {
            "equipment_id": "EQ-TMM-001",
            "equipment_type": "Tamping Machine",
            "home_location": "Kalyan Depot",
            "compatible_task_types": ["Track Geometry", "Ballast Renewal"],
            "status": "ACTIVE",
        }
    ]}}


class EquipmentAvailability(BaseModel):
    """Availability window for an equipment unit."""

    equipment_id: str
    available_from: datetime
    available_to: datetime
    status: AvailabilityStatus = AvailabilityStatus.AVAILABLE
