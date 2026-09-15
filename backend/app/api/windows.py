"""
Candidate Windows API — query available maintenance blocks derived from train movements.
"""

from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.data import ensure_coa_traffic_for_corridor, get_data_store
from app.auth.jwt_handler import require_system
from app.domain.availability import compute_candidate_windows

router = APIRouter(dependencies=[Depends(require_system("coa"))])


@router.get("/", summary="Compute and list candidate maintenance windows for a corridor")
def get_candidate_windows(
    corridor_id: str = Query(..., description="Target corridor ID, e.g. COR-KYN-KSRA"),
    target_date: Optional[date] = Query(None, description="Target date (default: first planning day)"),
    min_duration: int = Query(60, ge=30, le=480, description="Minimum window duration in minutes"),
):
    """
    Computes conflict-free candidate maintenance windows by subtracting
    scheduled train movements and goods train forecast intervals from the
    24-hour timeline on the selected corridor.
    """
    store = get_data_store()
    if not store:
        raise HTTPException(status_code=404, detail="No data loaded. Call POST /api/data/generate first.")

    ensure_coa_traffic_for_corridor(corridor_id, target_date)
    movements = store.get("movements", [])
    goods = store.get("goods_forecasts", [])

    if not target_date:
        # Default to first service date in store
        target_date = date(2026, 9, 8)

    windows = compute_candidate_windows(
        corridor_id=corridor_id,
        target_date=target_date,
        train_movements=movements,
        goods_forecasts=goods,
        min_duration_minutes=min_duration,
    )

    corridor_goods = [
        g.model_dump() for g in goods 
        if g.corridor_id == corridor_id and (g.service_date == target_date or g.window_start.date() == target_date)
    ]

    return {
        "corridor_id": corridor_id,
        "target_date": target_date.isoformat(),
        "min_duration_minutes": min_duration,
        "count": len(windows),
        "windows": [w.model_dump() for w in windows],
        "goods_forecasts": corridor_goods,
    }


@router.post("/recompute", summary="Force-recompute availability for a corridor (clears cache)")
def recompute_availability(
    corridor_id: str = Query(..., description="Target corridor ID"),
    target_date: Optional[date] = Query(None, description="Target date (default: first planning day)"),
    min_duration: int = Query(60, ge=30, le=480, description="Minimum window duration in minutes"),
):
    """
    Clears the COA traffic cache for the given corridor, reloads train movements
    from timetable patterns, and recomputes candidate windows. Forces fresh computation
    regardless of cached state.
    """
    from app.api.data import clear_coa_cache_for_corridor, ensure_coa_traffic_for_corridor, get_data_store

    # Clear stale cache
    clear_coa_cache_for_corridor(corridor_id)

    # Reload from source
    ensure_coa_traffic_for_corridor(corridor_id, target_date)

    store = get_data_store()
    movements = store.get("movements", [])
    goods = store.get("goods_forecasts", [])

    if not target_date:
        target_date = date(2026, 9, 8)

    windows = compute_candidate_windows(
        corridor_id=corridor_id,
        target_date=target_date,
        train_movements=movements,
        goods_forecasts=goods,
        min_duration_minutes=min_duration,
    )

    corridor_movements = [
        m for m in movements
        if m.corridor_id == corridor_id and m.service_date == target_date
    ]

    corridor_goods = [
        g.model_dump() for g in goods
        if g.corridor_id == corridor_id and (g.service_date == target_date or g.window_start.date() == target_date)
    ]

    from app.api.trains import _enrich_movement
    trains = store.get("trains", [])
    train_map = {t.train_id: t for t in trains}

    return {
        "corridor_id": corridor_id,
        "target_date": target_date.isoformat(),
        "min_duration_minutes": min_duration,
        "recomputed": True,
        "count": len(windows),
        "windows": [w.model_dump() for w in windows],
        "movements": [_enrich_movement(m, train_map) for m in corridor_movements],
        "goods_forecasts": corridor_goods,
    }
