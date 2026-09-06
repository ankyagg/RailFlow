"""
Shared enumerations for the RailFlow canonical data model.

These enums are used across all schemas to ensure consistent
values for departments, severities, statuses, and block types.
"""

from enum import Enum


class Department(str, Enum):
    """The three fixed-infrastructure maintenance departments."""
    ENGINEERING = "ENGINEERING"
    S_AND_T = "S_AND_T"
    TRACTION = "TRACTION"


class Severity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class SourceSystem(str, Enum):
    """External systems that feed maintenance demand."""
    TMS = "TMS"
    SMMS = "SMMS"
    TDMS = "TDMS"
    COA = "COA"
    BDMS = "BDMS"
    SYNTHETIC = "SYNTHETIC"
    TIMETABLE = "TIMETABLE"


class AssetStatus(str, Enum):
    ACTIVE = "ACTIVE"
    OUT_OF_SERVICE = "OUT_OF_SERVICE"
    RETIRED = "RETIRED"


class TaskStatus(str, Enum):
    OPEN = "OPEN"
    PLANNED = "PLANNED"
    APPROVED = "APPROVED"
    DEFERRED = "DEFERRED"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    ESCALATED = "ESCALATED"


class BlockType(str, Enum):
    TRACK = "TRACK"
    SIGNAL = "SIGNAL"
    OHE = "OHE"
    COMBINED = "COMBINED"
    TRC = "TRC"      # Track Recording Car inspection run


class BlockRequestStatus(str, Enum):
    REQUESTED = "REQUESTED"
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class PlannedBlockStatus(str, Enum):
    PROPOSED = "PROPOSED"
    APPROVED = "APPROVED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"


class PlanningRunStatus(str, Enum):
    RUNNING = "RUNNING"
    FEASIBLE = "FEASIBLE"
    OPTIMAL = "OPTIMAL"
    INFEASIBLE = "INFEASIBLE"
    TIMEOUT = "TIMEOUT"
    FAILED = "FAILED"


class PlanningHorizon(str, Enum):
    WEEKLY = "WEEKLY"
    MONTHLY = "MONTHLY"


class Direction(str, Enum):
    UP = "UP"
    DOWN = "DOWN"
    OTHER = "OTHER"


class EventType(str, Enum):
    NEW_CRITICAL_TASK = "NEW_CRITICAL_TASK"
    TRAIN_DELAY_CHANGE = "TRAIN_DELAY_CHANGE"
    TRAIN_CANCELLED = "TRAIN_CANCELLED"
    BLOCK_CANCELLED = "BLOCK_CANCELLED"
    RESOURCE_UNAVAILABLE = "RESOURCE_UNAVAILABLE"
    FORECAST_CHANGE = "FORECAST_CHANGE"
    EMERGENCY_BLOCK = "EMERGENCY_BLOCK"
    EXTERNAL_CONDITION_CHANGE = "EXTERNAL_CONDITION_CHANGE"


class AvailabilityStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    UNAVAILABLE = "UNAVAILABLE"


class CandidateStatus(str, Enum):
    VALID = "VALID"
    INVALID = "INVALID"
