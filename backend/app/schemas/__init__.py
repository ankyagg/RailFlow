"""Schemas package — canonical data models for RailFlow."""

from app.schemas.asset import Asset
from app.schemas.block import BlockRequest, CandidateWindow, PlannedBlock
from app.schemas.enums import (
    AvailabilityStatus,
    BlockRequestStatus,
    BlockType,
    CandidateStatus,
    Department,
    Direction,
    EventType,
    PlannedBlockStatus,
    PlanningHorizon,
    PlanningRunStatus,
    Severity,
    SourceSystem,
    TaskStatus,
)
from app.schemas.planning import AuditLog, PlanningEvent, PlanningRun
from app.schemas.resource import Crew, CrewAvailability, Equipment, EquipmentAvailability
from app.schemas.task import MaintenanceTask
from app.schemas.train import GoodsForecast, Train, TrainMovement

__all__ = [
    "Asset",
    "MaintenanceTask",
    "Train",
    "TrainMovement",
    "GoodsForecast",
    "Crew",
    "CrewAvailability",
    "Equipment",
    "EquipmentAvailability",
    "BlockRequest",
    "CandidateWindow",
    "PlannedBlock",
    "PlanningRun",
    "PlanningEvent",
    "AuditLog",
    # Enums
    "Department",
    "Severity",
    "SourceSystem",
    "TaskStatus",
    "BlockType",
    "BlockRequestStatus",
    "PlannedBlockStatus",
    "PlanningRunStatus",
    "PlanningHorizon",
    "Direction",
    "EventType",
    "AvailabilityStatus",
    "CandidateStatus",
    "AssetStatus",
]
