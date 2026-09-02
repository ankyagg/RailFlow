"""
Trains & Timetable API — access train movements and timetable occupancy.
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from app.api.data import get_data_store

router = APIRouter()


@router.get("/", summary="List train movements with corridor and date filtering")
def list_movements(
    corridor_id: Optional[str] = Query(None, description="Filter by corridor"),
    service_date: Optional[date] = Query(None, description="Filter by date (YYYY-MM-DD)"),
):
    """Returns scheduled train movements."""
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded. Call POST /api/data/generate first.")

    movements = store.get("movements", [])
    trains = store.get("trains", [])
    train_map = {t.train_id: t for t in trains}

    if corridor_id:
        movements = [m for m in movements if m.corridor_id == corridor_id]
    if service_date:
        movements = [m for m in movements if m.service_date == service_date]

    # Attach train metadata
    results = []
    for m in movements:
        m_dict = m.model_dump()
        t = train_map.get(m.train_id)
        if t:
            m_dict["train_no"] = t.train_no
            m_dict["train_name"] = t.train_name
            m_dict["train_type"] = t.train_type
            m_dict["priority_class"] = t.priority_class
            m_dict["priority_weight"] = t.priority_weight
        results.append(m_dict)

    # Sort chronologically by entry_time
    results.sort(key=lambda x: x["entry_time"])

    return {
        "count": len(results),
        "movements": results,
    }


@router.get("/catalog", summary="Master catalog of trains and priority weights")
def list_train_catalog():
    """Returns the master catalog of all configured train services."""
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded.")

    trains = store.get("trains", [])
    return {
        "count": len(trains),
        "trains": [t.model_dump() for t in trains],
    }
