"""
Block schemas — BlockRequest, CandidateWindow, and PlannedBlock.

BlockRequest represents a departmental request for line possession.
CandidateWindow is a computed free slot on a corridor.
PlannedBlock is the optimizer's output — an approved or proposed block.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.enums import (
    BlockRequestStatus,
    BlockType,
    CandidateStatus,
    Department,
    PlannedBlockStatus,
    SourceSystem,
)


class BlockRequest(BaseModel):
    """A departmental request for a maintenance block on a corridor."""

    request_id: str
    task_ids: List[str] = Field(..., min_length=1)
    department: Department
    corridor_id: str
    requested_date: date
    requested_start: datetime
    requested_end: datetime
    block_type: BlockType
    isolation_type: Optional[str] = None
    priority: float = Field(0.0, ge=0, le=100)
    status: BlockRequestStatus = BlockRequestStatus.REQUESTED
    source: SourceSystem = SourceSystem.BDMS


class CandidateWindow(BaseModel):
    """A computed free time slot on a corridor available for maintenance."""

    window_id: str
    corridor_id: str
    date: date
    start_time: datetime
    end_time: datetime
    duration_minutes: int = Field(..., gt=0)
    train_conflict_cost: float = Field(0.0, ge=0)
    goods_conflict_cost: float = Field(0.0, ge=0)
    existing_block_conflict: bool = False
    candidate_status: CandidateStatus = CandidateStatus.VALID
    trains_regulated: int = Field(
        0, ge=0,
        description="Services this possession would directly displace (held/diverted)",
    )
    max_train_priority_weight: float = Field(
        0.0, ge=0,
        description="Heaviest service the window would regulate (0 if none)",
    )
    affected_trains: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Train-level operational impacts that contribute to train_conflict_cost",
    )
    rejection_reason: Optional[str] = Field(
        None,
        description="Why the window was marked INVALID, for operator explainability",
    )


class PlannedBlock(BaseModel):
    """A scheduled maintenance block — the primary output of the CP-SAT optimizer."""

    block_id: str
    plan_id: str
    corridor_id: str
    date: date
    start_time: datetime
    end_time: datetime
    block_type: BlockType
    task_ids: List[str] = Field(default_factory=list)
    department_set: List[str] = Field(
        default_factory=list,
        description="Departments sharing this block, e.g. ['ENGINEERING', 'S_AND_T']",
    )
    crew_ids: List[str] = Field(default_factory=list)
    equipment_ids: List[str] = Field(default_factory=list)
    isolation_requirements: List[str] = Field(default_factory=list)
    status: PlannedBlockStatus = PlannedBlockStatus.PROPOSED
    objective_score: float = Field(0.0)
    operational_cost: float = Field(0.0)
    utilization: float = Field(0.0, ge=0, le=1.0)
    locked: bool = False
    explanation: Dict[str, Any] = Field(
        default_factory=dict,
        description="Structured explanation: why this window, batching rationale, conflicts avoided",
    )
