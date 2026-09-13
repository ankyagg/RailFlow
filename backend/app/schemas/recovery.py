"""
Traffic Recovery Schemas.

Defines typed Pydantic models for human-approved traffic recovery proposals,
maintenance splitting, and train regulation options for deferred maintenance tasks.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class RecoveryActionType(str, Enum):
    """Types of recovery actions that can be proposed for deferred maintenance."""
    SPLIT_MAINTENANCE = "SPLIT_MAINTENANCE"
    NEXT_WINDOW = "NEXT_WINDOW"
    CO_POSSESSION = "CO_POSSESSION"
    HOLD_AT_LOOP = "HOLD_AT_LOOP"
    DELAY = "DELAY"
    DIVERT = "DIVERT"
    CANCEL = "CANCEL"


class RecoveryActionStatus(str, Enum):
    """Lifecycle status of a recovery proposal."""
    PROPOSED = "PROPOSED"
    PENDING_COA_APPROVAL = "PENDING_COA_APPROVAL"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXECUTED = "EXECUTED"


class TrafficRecoveryAction(BaseModel):
    """An individual recovery action proposed for one or more deferred tasks."""
    proposal_id: str = Field(..., description="Unique proposal identifier")
    action_type: RecoveryActionType = Field(..., description="Classification of the recovery action")
    status: RecoveryActionStatus = Field(default=RecoveryActionStatus.PROPOSED)
    task_ids: List[str] = Field(default_factory=list, description="IDs of tasks this action addresses")
    corridor_id: str = Field(..., description="Corridor where action takes place")
    train_ids: List[str] = Field(default_factory=list, description="Affected train numbers/IDs")
    affected_train_details: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Evidence manifest for each affected service: identity, priority, date, and corridor timings",
    )
    split_phases: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Sequential work phases and controls required for a split-maintenance action",
    )
    split_provenance: Optional[str] = Field(default=None, description="Why the split plan was proposed")
    window_details: Optional[Dict[str, Any]] = Field(default=None, description="Proposed possession window and conflict assessment")
    proposed_delay_minutes: float = Field(default=0.0, description="Proposed train delay in minutes")
    impact_basis: Optional[str] = Field(default=None, description="Structured explanation of how operational impact was calculated")
    station_or_loop: Optional[str] = Field(default=None, description="Station or loop where train would be held/diverted")
    reason: str = Field(default="", description="Operational rationale for this proposal")
    safety_notes: Optional[str] = Field(default=None, description="Safety considerations or constraints")
    priority_score: float = Field(default=0.0, description="Calculated penalty / priority impact score")
    requires_coa_approval: bool = Field(default=True, description="Always true; rail ops requires controller approval")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    decision: Optional[Dict[str, Any]] = Field(default=None, description="Approval decision metadata if recorded")


class SplitPhase(BaseModel):
    """A single phase of a split maintenance task."""
    phase_name: str
    estimated_duration_minutes: int
    required_crew_type: Optional[str] = None
    required_crew_count: int = 1
    equipment_requirements: List[str] = Field(default_factory=list)
    isolation_requirements: List[str] = Field(default_factory=list)
    dependency_order: int = 1
    requires_engineering_validation: bool = Field(
        default=True,
        description="Always true; splitting work requires civil/electrical/signaling engineering sign-off"
    )


class SplitMaintenanceProposal(BaseModel):
    """Proposal to divide an oversized maintenance task into sequential phases."""
    original_task_id: str
    phases: List[SplitPhase] = Field(default_factory=list)
    provenance: str = Field(default="", description="Explanation of why and how the split was formed")


class RecoveryPlan(BaseModel):
    """Complete recovery package for a deferred task."""
    task_id: str
    corridor_id: str
    failure_reason: str
    recommended_action: Optional[TrafficRecoveryAction] = None
    alternatives: List[TrafficRecoveryAction] = Field(default_factory=list)
    next_windows: List[Dict[str, Any]] = Field(default_factory=list)
    split_proposal: Optional[SplitMaintenanceProposal] = None
    affected_trains: List[Dict[str, Any]] = Field(default_factory=list)
    escalation_required: bool = False
    human_approval_required: bool = True


class RecoveryDecisionRequest(BaseModel):
    """Request payload for recording human approval or rejection of a recovery action."""
    decision: Literal["APPROVED", "REJECTED", "RETURNED_FOR_REVIEW"]
    inspector: str = Field(..., description="Identity / designation of approving official (COA/Controller)")
    reason: str = Field(..., description="Operational rationale or rejection note")
