"""Schemas for the human-reviewed railway block approval workflow."""

from datetime import date, datetime, time
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, model_validator


class BlockApprovalRequest(BaseModel):
    """Requester-entered work scope. Traffic impact is never requester input."""

    block_id: str = Field(..., min_length=3, max_length=80)
    block_date: date
    start_time: time
    end_time: time
    corridor_id: str = Field(..., min_length=3)
    track_ids: List[str] = Field(..., min_length=1)
    work_type: str = Field(..., min_length=2)
    block_type: str = Field(..., min_length=2)
    departments: List[str] = Field(..., min_length=1)
    work_purpose: str = Field(..., min_length=3)
    detailed_work_description: str = Field(..., min_length=3)
    protection_requirements: str = "Data unavailable - manual verification required"
    personnel_equipment_departments: str = "Data unavailable - manual verification required"
    engineering_notes: Optional[str] = None
    prepared_by: str = "Requester"
    source_task_ids: List[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_window(self):
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time; overnight blocks require manual review")
        return self


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "APPROVED_WITH_CONDITIONS", "RETURNED_FOR_REVISION", "REJECTED"]
    inspector: str = Field(..., min_length=2)
    reason_or_conditions: str = Field(..., min_length=2)


class AffectedTrain(BaseModel):
    train_id: str
    movement_id: str
    train_no: str
    train_name: str
    train_type: str
    direction: str
    operating_day: str
    scheduled_time: str
    corridor_id: str
    track: str
    impact_type: str
    operational_action: str
    delay_minutes: Optional[float] = None
    cost_contribution: float
    direct_overlap_minutes: float
    proximity_minutes: float
    requires_manual_review: bool = False


class BlockAssessment(BaseModel):
    assessment_id: str
    assessment_timestamp: datetime
    request: BlockApprovalRequest
    corridor: Dict[str, Any]
    affected_trains: List[AffectedTrain]
    train_cost: float
    train_cost_formula: str
    train_cost_engine_version: str
    trains_in_window: int
    impact_summary: Dict[str, Dict[str, Any]]
    validation_status: str
    validation_errors: List[str] = Field(default_factory=list)
    provenance: Dict[str, Any]
    status: str = "DRAFT"
    revision_no: int = 1
    decision: Optional[Dict[str, Any]] = None
