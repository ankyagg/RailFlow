"""
Planning schemas — PlanningRun, PlanningEvent, and AuditLog.

PlanningRun tracks each optimizer execution.
PlanningEvent represents real-time triggers for re-planning.
AuditLog records every human action on the plan.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.enums import EventType, PlanningHorizon, PlanningRunStatus


class PlanningRun(BaseModel):
    """Metadata for a single optimizer execution."""

    run_id: str
    plan_id: str
    planning_horizon: PlanningHorizon
    data_version: str = Field(..., description="Hash or version tag of input data snapshot")
    configuration_version: str = Field("v1", description="Optimizer config version")
    solver_version: str = Field("ortools-9.10", description="OR-Tools version used")
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: PlanningRunStatus = PlanningRunStatus.RUNNING
    objective_value: Optional[float] = None
    tasks_considered: int = Field(0, ge=0)
    tasks_scheduled: int = Field(0, ge=0)
    tasks_deferred: int = Field(0, ge=0)


class PlanningEvent(BaseModel):
    """A real-time event that may trigger re-planning."""

    event_id: str
    event_type: EventType
    timestamp: datetime
    corridor_ids: List[str] = Field(default_factory=list)
    task_ids: List[str] = Field(default_factory=list)
    severity: str = Field("MEDIUM")
    payload: Dict[str, Any] = Field(default_factory=dict)


class AuditLog(BaseModel):
    """Record of a human or system action on a planning entity."""

    audit_id: str
    entity_type: str = Field(..., description="e.g. PlannedBlock, MaintenanceTask")
    entity_id: str
    action: str = Field(..., description="e.g. APPROVE, REJECT, MODIFY, LOCK, UNLOCK")
    actor_id: str = Field(..., description="User or system ID")
    timestamp: datetime
    before_state: Optional[Dict[str, Any]] = None
    after_state: Optional[Dict[str, Any]] = None
    reason: Optional[str] = None
