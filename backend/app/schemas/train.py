"""
Train, TrainMovement, and GoodsForecast schemas.

TrainMovement records come from COA / real timetable data and define
when a corridor is occupied by a train. GoodsForecast provides
predicted freight traffic windows. Together they drive the
availability engine's candidate window generation.
"""

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.enums import Direction, SourceSystem


class Train(BaseModel):
    """A train service with its priority classification."""

    train_id: str = Field(..., description="Internal ID, e.g. TR-12951")
    train_no: str = Field(..., description="Indian Railways number, e.g. 12951")
    train_name: str = Field(..., description="e.g. Mumbai Rajdhani Express")
    train_type: str = Field(..., description="e.g. Rajdhani, Vande Bharat, Mail/Express, Passenger, Goods")
    priority_class: str = Field(
        ...,
        description="Priority bucket: HIGHEST | HIGH | MEDIUM | LOW",
    )
    priority_weight: float = Field(
        ...,
        gt=0,
        description="Numeric disruption weight used in conflict cost calculation",
    )

    model_config = {"json_schema_extra": {"examples": [
        {
            "train_id": "TR-12951",
            "train_no": "12951",
            "train_name": "Mumbai Rajdhani Express",
            "train_type": "Rajdhani",
            "priority_class": "HIGHEST",
            "priority_weight": 10.0,
        }
    ]}}


class TrainMovement(BaseModel):
    """A single train passing through a corridor on a given date."""

    movement_id: str = Field(..., description="Unique movement ID, e.g. MOV-0001")
    train_id: str
    corridor_id: str
    service_date: date
    direction: Direction
    entry_time: datetime = Field(..., description="When the train enters this corridor section")
    exit_time: datetime = Field(..., description="When the train clears this corridor section")
    source: SourceSystem = Field(
        ...,
        description="COA (real timetable), TIMETABLE, or SYNTHETIC",
    )

    model_config = {"json_schema_extra": {"examples": [
        {
            "movement_id": "MOV-00001",
            "train_id": "TR-12951",
            "corridor_id": "COR-KYN-KSRA",
            "service_date": "2026-09-08",
            "direction": "UP",
            "entry_time": "2026-09-08T06:15:00",
            "exit_time": "2026-09-08T06:45:00",
            "source": "TIMETABLE",
        }
    ]}}


class GoodsForecast(BaseModel):
    """Predicted goods/freight train occupancy for a corridor window."""

    forecast_id: str
    corridor_id: str
    service_date: date
    window_start: datetime
    window_end: datetime
    expected_goods_trains: int = Field(..., ge=0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    commodity_class: Optional[str] = None
    source: SourceSystem = SourceSystem.SYNTHETIC
