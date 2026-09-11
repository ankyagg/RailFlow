"""
Track Distribution & Traffic Divergence API — Endpoints for Track Topology and Rerouting.
"""

from datetime import date, datetime
from typing import Dict, Optional

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from app.services.track_divergence import get_corridor_track_distribution

router = APIRouter()


class SimulateDelayRequest(BaseModel):
    corridor_id: str = Field(..., description="Target corridor ID")
    target_date: Optional[date] = Field(None, description="Planning date")
    blocked_track: str = Field("UP", description="Blocked track line (UP, DOWN, or SINGLE)")
    block_start_time: Optional[str] = Field("01:00", description="Block start time (HH:MM)")
    block_end_time: Optional[str] = Field("04:30", description="Block end time (HH:MM)")
    block_from_station: Optional[str] = Field(None, description="Selected start station within corridor")
    block_to_station: Optional[str] = Field(None, description="Selected end station within corridor")
    simulated_delays: Dict[str, int] = Field(default_factory=dict, description="Train number or ID -> delay minutes")


@router.get("/corridors/{corridor_id}/track-distribution",
            summary="Get physical track layout, crossover points, and dynamic train assignments")
def get_track_distribution(
    corridor_id: str,
    target_date: Optional[date] = Query(None, description="Service date"),
    blocked_track: str = Query("UP", description="Blocked track: UP, DOWN, or SINGLE"),
    block_start: Optional[str] = Query("01:00", description="Block start time (HH:MM)"),
    block_end: Optional[str] = Query("04:30", description="Block end time (HH:MM)"),
    block_from_station: Optional[str] = Query(None, description="Block start station within selected corridor"),
    block_to_station: Optional[str] = Query(None, description="Block end station within selected corridor"),
):
    """
    Returns the Track Topology Graph (nodes, edges, crossovers, station loops)
    and dynamic train pathing (TSLW crossover vs loop line stabling) for the selected corridor.
    """
    t_date = target_date or date(2026, 9, 8)

    # Parse HH:MM into full datetimes
    try:
        sh, sm = map(int, block_start.split(":"))
        eh, em = map(int, block_end.split(":"))
        dt_start = datetime(t_date.year, t_date.month, t_date.day, sh, sm)
        dt_end = datetime(t_date.year, t_date.month, t_date.day, eh, em)
    except Exception:
        dt_start = datetime(t_date.year, t_date.month, t_date.day, 1, 0)
        dt_end = datetime(t_date.year, t_date.month, t_date.day, 4, 30)

    result = get_corridor_track_distribution(
        corridor_id=corridor_id,
        target_date=t_date,
        block_start=dt_start,
        block_end=dt_end,
        blocked_track=blocked_track,
        block_from_station=block_from_station,
        block_to_station=block_to_station,
    )
    return result


@router.post("/simulate-delay",
             summary="Inject a hypothetical delay and re-evaluate dynamic track divergence")
def simulate_delay(req: SimulateDelayRequest):
    """
    Simulates a hypothetical schedule variation (e.g. Train 12952 delayed by 45 min)
    and dynamically re-computes whether the train diverts across the crossover
    or is held before the blocked section. It is not a live train feed or authority.
    """
    t_date = req.target_date or date(2026, 9, 8)

    try:
        sh, sm = map(int, (req.block_start_time or "01:00").split(":"))
        eh, em = map(int, (req.block_end_time or "04:30").split(":"))
        dt_start = datetime(t_date.year, t_date.month, t_date.day, sh, sm)
        dt_end = datetime(t_date.year, t_date.month, t_date.day, eh, em)
    except Exception:
        dt_start = datetime(t_date.year, t_date.month, t_date.day, 1, 0)
        dt_end = datetime(t_date.year, t_date.month, t_date.day, 4, 30)

    result = get_corridor_track_distribution(
        corridor_id=req.corridor_id,
        target_date=t_date,
        block_start=dt_start,
        block_end=dt_end,
        blocked_track=req.blocked_track,
        simulated_delays=req.simulated_delays,
        block_from_station=req.block_from_station,
        block_to_station=req.block_to_station,
    )
    return result
