"""
Asset schema — represents any fixed railway infrastructure asset.

Assets belong to one of the three departments (Engineering, S&T, Traction)
and are located on a specific corridor. Each asset has a criticality score
that feeds into the priority engine.
"""

from datetime import date
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.enums import AssetStatus, Department


class Asset(BaseModel):
    """Canonical asset record — track, signal, or OHE equipment."""

    asset_id: str = Field(..., description="Unique asset ID, e.g. AST-000123")
    asset_type: str = Field(..., description="e.g. Rail Section, Point Machine, OHE Mast")
    department: Department
    corridor_id: str = Field(..., description="Corridor this asset belongs to, e.g. COR-KYN-KSRA")
    location_description: str = Field(..., description="Human-readable location, e.g. KM 54/200 – 56/400")
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    criticality_score: int = Field(..., ge=0, le=100, description="Asset criticality 0–100")
    status: AssetStatus = AssetStatus.ACTIVE
    installation_date: Optional[date] = None

    model_config = {"json_schema_extra": {"examples": [
        {
            "asset_id": "AST-ENG-001",
            "asset_type": "Rail Section",
            "department": "ENGINEERING",
            "corridor_id": "COR-KYN-KSRA",
            "location_description": "KM 54/200 – KM 56/400, Kalyan–Kasara UP line",
            "criticality_score": 85,
            "status": "ACTIVE",
        }
    ]}}
