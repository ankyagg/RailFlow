"""
Data generation endpoint — triggers synthetic data creation and returns the full dataset.
"""

from fastapi import APIRouter
from datetime import date
from threading import Lock

from app.generators.seed_generator import SeedGenerator

router = APIRouter()

# In-memory data store (will be replaced by PostgreSQL in later phases)
_data_store: dict = {}
_coa_cache_lock = Lock()
_loaded_coa_corridors: set[str] = set()


@router.post("/generate", summary="Generate synthetic pilot dataset")
def generate_data():
    """
    Generate the full synthetic dataset for pilot corridors.

    Creates TMS, SMMS, TDMS tasks, assets, crews, equipment,
    and goods forecasts. Results are stored in memory and returned.
    """
    global _data_store
    gen = SeedGenerator(seed=42)
    _data_store = gen.generate_all()
    _loaded_coa_corridors.clear()

    # Generate timetable and train movements
    from app.generators.timetable_generator import generate_timetable_and_movements
    from app.generators.coa_loader import COALoader

    loader = COALoader()
    trains, movements = generate_timetable_and_movements(base_date=gen.base_date, days=7)
    _data_store["trains"] = trains
    _data_store["movements"] = movements
    _data_store["dataset_metadata"] = loader.get_metadata()

    # ML Phase 14: auto-enrich all tasks with failure_risk predictions
    try:
        from app.ml.failure_risk_model import predict_failure_risks_batch
        risk_map = predict_failure_risks_batch(_data_store["tasks"], _data_store["assets"])
        _data_store["tasks"] = [
            t.model_copy(update={"failure_risk": risk_map.get(t.task_id, t.failure_risk)})
            for t in _data_store["tasks"]
        ]
    except Exception as e:
        print(f"[ML] failure_risk enrichment skipped: {e}")

    # Serialize Pydantic models
    return {
        "status": "generated",
        "summary": {
            "corridors": len(_data_store["corridors"]),
            "assets": len(_data_store["assets"]),
            "tasks": len(_data_store["tasks"]),
            "crews": len(_data_store["crews"]),
            "equipment": len(_data_store["equipment"]),
            "goods_forecasts": len(_data_store["goods_forecasts"]),
            "trains": len(_data_store["trains"]),
            "movements": len(_data_store["movements"]),
        },
        "dataset_metadata": _data_store["dataset_metadata"],
        "corridors": _data_store["corridors"],
        "assets": [a.model_dump() for a in _data_store["assets"]],
        "tasks": [t.model_dump() for t in _data_store["tasks"]],
        "crews": [c.model_dump() for c in _data_store["crews"]],
        "equipment": [e.model_dump() for e in _data_store["equipment"]],
        "goods_forecasts": [g.model_dump() for g in _data_store["goods_forecasts"]],
        "trains": [t.model_dump() for t in _data_store["trains"]],
        "movements_count": len(_data_store["movements"]),
    }


@router.get("/store", summary="Get current in-memory dataset")
def get_store():
    """Return a summary of currently loaded data."""
    if not _data_store:
        return {"status": "empty", "message": "Call POST /api/data/generate first"}
    return {
        "status": "loaded",
        "summary": {
            "corridors": len(_data_store.get("corridors", [])),
            "assets": len(_data_store.get("assets", [])),
            "tasks": len(_data_store.get("tasks", [])),
            "crews": len(_data_store.get("crews", [])),
            "equipment": len(_data_store.get("equipment", [])),
            "goods_forecasts": len(_data_store.get("goods_forecasts", [])),
            "trains": len(_data_store.get("trains", [])),
            "movements": len(_data_store.get("movements", [])),
        },
        "dataset_metadata": _data_store.get("dataset_metadata", {}),
    }


def get_data_store() -> dict:
    """Accessor for other modules to read the in-memory store. Auto-generates if empty."""
    global _data_store
    if not _data_store:
        generate_data()
    return _data_store


def ensure_coa_traffic_for_corridor(corridor_id: str) -> list:
    """Load local timetable-pattern traffic when a CSV corridor is selected.

    This lazy cache prevents the 208k-row COA source from delaying startup,
    but makes its train occupancy available to the traffic and window APIs.
    """
    store = get_data_store()
    with _coa_cache_lock:
        existing = [m for m in store.get("movements", []) if m.corridor_id == corridor_id]
        if corridor_id in _loaded_coa_corridors or existing:
            _loaded_coa_corridors.add(corridor_id)
            return existing

        from app.generators.coa_loader import COALoader

        loader = COALoader()
        trains, movements = loader.load_timetable_patterns_for_corridor(
            corridor_id=corridor_id,
            base_date=date(2026, 9, 8),
            days=7,
        )
        _loaded_coa_corridors.add(corridor_id)
        if not movements:
            return []

        known_train_ids = {train.train_id for train in store.get("trains", [])}
        store.setdefault("trains", []).extend(
            train for train in trains if train.train_id not in known_train_ids
        )
        store.setdefault("movements", []).extend(movements)
        return movements

def clear_coa_cache_for_corridor(corridor_id: str) -> None:
    """Evict a corridor from the COA cache so it reloads on next access."""
    with _coa_cache_lock:
        _loaded_coa_corridors.discard(corridor_id)
        store = _data_store
        if store:
            # Remove existing movements for this corridor so fresh data is loaded
            store["movements"] = [
                m for m in store.get("movements", [])
                if m.corridor_id != corridor_id
            ]
            # Remove trains that were only loaded for this corridor
            # (keep trains that have movements on other corridors)
            corridors_still_active = {m.corridor_id for m in store.get("movements", [])}
            store["trains"] = [
                t for t in store.get("trains", [])
                if any(
                    m.train_id == t.train_id
                    for m in store.get("movements", [])
                )
            ]
