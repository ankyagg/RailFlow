"""
Data generation endpoint — triggers synthetic data creation, persists to PostgreSQL/SQLite DB,
and returns the full dataset.
"""

from fastapi import APIRouter, Depends, HTTPException
from datetime import date
from threading import Lock

from app.generators.seed_generator import SeedGenerator
from app.auth.jwt_handler import get_current_user, require_system
from app.auth.models import User, UserRole, build_user_profile, get_demo_user
from app.db.database import SessionLocal, init_db
from app.db.sync import (
    backfill_legacy_synthetic_resource_availability,
    load_dataset_from_db,
    save_generated_data_to_db,
)

router = APIRouter()

# In-memory cached data store synced with Database
_data_store: dict = {}
_coa_cache_lock = Lock()
_data_store_lock = Lock()
_loaded_coa_corridors: set[tuple[str, date]] = set()


@router.post("/generate", summary="Generate synthetic pilot dataset and persist to DB")
def generate_data(current_user: User = Depends(get_current_user)):
    """
    Regenerates the full dataset. ADMIN only — this wipes and replaces all tasks.
    """
    if current_user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Only ADMIN (DRM) can regenerate the dataset."
        )
    global _data_store
    gen = SeedGenerator(seed=42)
    new_data = gen.generate_all()
    _loaded_coa_corridors.clear()

    # Generate timetable and train movements
    from app.generators.timetable_generator import generate_timetable_and_movements
    from app.generators.coa_loader import COALoader

    loader = COALoader()
    trains, movements = generate_timetable_and_movements(base_date=gen.base_date, days=7)
    new_data["trains"] = trains
    new_data["movements"] = movements
    new_data["dataset_metadata"] = loader.get_metadata()

    # ML Phase 14: auto-enrich all tasks with failure_risk predictions
    try:
        from app.ml.failure_risk_model import predict_failure_risks_batch
        risk_map = predict_failure_risks_batch(new_data["tasks"], new_data["assets"])
        new_data["tasks"] = [
            t.model_copy(update={"failure_risk": risk_map.get(t.task_id, t.failure_risk)})
            for t in new_data["tasks"]
        ]
    except Exception as e:
        print(f"[ML] failure_risk enrichment skipped: {e}")

    # Persist generated entities to PostgreSQL / SQLite database
    db = SessionLocal()
    try:
        save_generated_data_to_db(db, new_data, preserve_locked=True)

        # Sync all 371 corridors from CSV into DB (not just the 17 pilot ones)
        from app.db.sync import sync_corridors_from_csv
        sync_corridors_from_csv(db)

        # Load asset maintenance history from CSV into DB (idempotent upsert)
        from app.db.history_loader import load_maintenance_history
        load_maintenance_history(db)

        # Reload state from DB (preserving locked blocks and audit logs across resets)
        _data_store = load_dataset_from_db(db)
    finally:
        db.close()

    # Return serialized response
    return {
        "status": "generated_and_persisted",
        "summary": {
            "corridors": len(_data_store["corridors"]),
            "assets": len(_data_store["assets"]),
            "tasks": len(_data_store["tasks"]),
            "crews": len(_data_store["crews"]),
            "equipment": len(_data_store["equipment"]),
            "goods_forecasts": len(_data_store["goods_forecasts"]),
            "trains": len(_data_store["trains"]),
            "movements": len(_data_store["movements"]),
            "planned_blocks": len(_data_store.get("planned_blocks", {})),
            "audits": len(_data_store.get("block_approval_audits", [])),
            "validation_issues": len(_data_store.get("validation_issues", [])),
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


@router.get(
    "/store",
    summary="Get current dataset summary",
    dependencies=[Depends(require_system("planner"))],
)
def get_store():
    """Return a summary of currently loaded data from DB/memory."""
    store = get_data_store()
    return {
        "status": "loaded",
        "summary": {
            "corridors": len(store.get("corridors", [])),
            "assets": len(store.get("assets", [])),
            "tasks": len(store.get("tasks", [])),
            "crews": len(store.get("crews", [])),
            "equipment": len(store.get("equipment", [])),
            "goods_forecasts": len(store.get("goods_forecasts", [])),
            "trains": len(store.get("trains", [])),
            "movements": len(store.get("movements", [])),
            "planned_blocks": len(store.get("planned_blocks", {})),
            "audits": len(store.get("block_approval_audits", [])),
            "validation_issues": len(store.get("validation_issues", [])),
        },
        "dataset_metadata": store.get("dataset_metadata", {}),
    }


@router.get("/validation", summary="List quarantined invalid source records")
def get_validation_issues(current_user: User = Depends(get_current_user)):
    """Expose retained validation failures; invalid source data is never silently omitted."""
    issues = get_data_store().get("validation_issues", [])
    return {"count": len(issues), "issues": issues}


def get_data_store() -> dict:
    """Accessor for other modules to read the data store. Syncs with DB if empty."""
    global _data_store
    if not _data_store:
        # Several frontend requests arrive together on a cold start. Only one
        # request may hydrate the in-memory store and open initialization sessions.
        with _data_store_lock:
            if not _data_store:
                init_db()
                db = SessionLocal()
                try:
                    # A legacy seed revision persisted resource identities without the
                    # deterministic synthetic availability rows. Repair only that
                    # exact known state; never infer availability for other data.
                    backfill_legacy_synthetic_resource_availability(db)
                    loaded = load_dataset_from_db(db)
                    if loaded.get("tasks"):
                        _data_store = loaded
                    else:
                        admin = get_demo_user("admin")
                        if admin is None:
                            raise RuntimeError("Configured admin demo user is missing")
                        generate_data(current_user=build_user_profile(admin))
                finally:
                    db.close()
    return _data_store


def refresh_resource_data(store: dict) -> dict:
    """Refresh mutable crew/equipment records without replacing the full cache."""
    db = SessionLocal()
    try:
        loaded = load_dataset_from_db(db)
        for key in (
            "crews",
            "crew_availability",
            "equipment",
            "equipment_availability",
        ):
            if key in loaded:
                store[key] = loaded[key]
    finally:
        db.close()
    return store


def ensure_coa_traffic_for_corridor(corridor_id: str, service_date: date | None = None) -> list:
    """Load local timetable-pattern traffic for the requested service date."""
    store = get_data_store()
    requested_date = service_date or date(2026, 9, 8)
    cache_key = (corridor_id, requested_date)
    with _coa_cache_lock:
        existing = [
            m for m in store.get("movements", [])
            if m.corridor_id == corridor_id and m.service_date == requested_date
        ]
        if cache_key in _loaded_coa_corridors or existing:
            _loaded_coa_corridors.add(cache_key)
            return existing

        from app.generators.coa_loader import COALoader

        loader = COALoader()
        trains, movements = loader.load_timetable_patterns_for_corridor(
            corridor_id=corridor_id,
            base_date=requested_date,
            days=1,
        )
        _loaded_coa_corridors.add(cache_key)
        if not movements:
            return []

        known_train_ids = {train.train_id for train in store.get("trains", [])}
        store.setdefault("trains", []).extend(
            train for train in trains if train.train_id not in known_train_ids
        )
        store.setdefault("movements", []).extend(movements)

        # Persist new movements to DB
        db = SessionLocal()
        try:
            save_generated_data_to_db(db, {"trains": trains, "movements": movements})
        finally:
            db.close()

        return movements


def clear_coa_cache_for_corridor(corridor_id: str) -> None:
    """Evict a corridor from the COA cache so it reloads on next access."""
    with _coa_cache_lock:
        _loaded_coa_corridors.discard(corridor_id)
        store = _data_store
        if store:
            store["movements"] = [
                m for m in store.get("movements", [])
                if m.corridor_id != corridor_id
            ]
            store["trains"] = [
                t for t in store.get("trains", [])
                if any(
                    m.train_id == t.train_id
                    for m in store.get("movements", [])
                )
            ]
