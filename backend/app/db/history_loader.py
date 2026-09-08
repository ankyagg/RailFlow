"""
Asset Maintenance History Loader.

Reads data/raw/asset_maintenance_history_v3.csv and bulk-upserts all 500 rows
into the asset_maintenance_history table in SQLite/PostgreSQL.

Called once during generate_data() so the table is always populated and
ready for the XGBoost ML training pipeline to read from.
"""

import csv
import os
from datetime import date
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.db.models import AssetMaintenanceHistoryModel

_CSV_PATH = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "data", "raw",
                 "asset_maintenance_history_v3.csv")
)


def _parse_date(val: str) -> Optional[date]:
    """Parse YYYY-MM-DD string → date, or None if empty."""
    v = val.strip()
    if not v:
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def _parse_float(val: str) -> Optional[float]:
    v = val.strip()
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _parse_int(val: str) -> Optional[int]:
    v = val.strip()
    if not v:
        return None
    try:
        return int(float(v))   # handles "1025.0" → 1025
    except ValueError:
        return None


def load_maintenance_history(db: Session) -> int:
    """
    Bulk-upsert all rows from the CSV into asset_maintenance_history.
    Uses INSERT OR REPLACE (SQLite) so re-running generate_data() is idempotent.
    Returns the number of rows upserted.
    """
    if not os.path.exists(_CSV_PATH):
        print(f"[History] CSV not found at {_CSV_PATH} — skipping history load.")
        return 0

    rows = []
    with open(_CSV_PATH, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append({
                "record_id":                  r["record_id"].strip(),
                "asset_id":                   r["asset_id"].strip(),
                "asset_type":                 r["asset_type"].strip(),
                "department":                 r["department"].strip(),
                "corridor_id":                r["corridor_id"].strip(),
                "zone":                       r["zone"].strip() or None,
                "division":                   r["division"].strip() or None,
                "installation_year":          _parse_int(r["installation_year"]),
                "asset_age_years":            _parse_int(r["asset_age_years"]),
                "cumulative_tonnage_mt":      _parse_float(r["cumulative_tonnage_mt"]),
                "total_trains_per_week":      _parse_int(r["total_trains_per_week"]),
                "last_inspection_date":       _parse_date(r["last_inspection_date"]),
                "days_since_inspection":      _parse_int(r["days_since_inspection"]),
                "last_maintenance_date":      _parse_date(r["last_maintenance_date"]),
                "days_since_maintenance":     _parse_int(r["days_since_maintenance"]),
                "maintenance_count_lifetime": _parse_int(r["maintenance_count_lifetime"]),
                "failure_count_lifetime":     _parse_int(r["failure_count_lifetime"]),
                "last_failure_date":          _parse_date(r["last_failure_date"]),
                "days_since_last_failure":    _parse_float(r["days_since_last_failure"]),
                "track_geometry_index":       _parse_float(r["track_geometry_index"]),
                "season_risk_category":       r["season_risk_category"].strip() or None,
                "defect_count_last_12m":      _parse_int(r["defect_count_last_12m"]),
                "last_renewal_year":          _parse_int(r["last_renewal_year"]),
                "days_since_renewal":         _parse_int(r["days_since_renewal"]),
                "inspection_defects_found":   _parse_int(r["inspection_defects_found"]),
                "maintenance_type_last":      r["maintenance_type_last"].strip() or None,
                "failure_risk_label":         _parse_float(r["failure_risk_label"]),
            })

    if not rows:
        return 0

    # Use INSERT OR REPLACE for SQLite (idempotent upsert)
    stmt = sqlite_insert(AssetMaintenanceHistoryModel).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=["record_id"],
        set_={col: stmt.excluded[col] for col in rows[0].keys() if col != "record_id"},
    )
    db.execute(stmt)
    db.commit()
    print(f"[History] Loaded {len(rows)} asset maintenance history records into DB.")
    return len(rows)


def get_history_for_asset(db: Session, asset_id: str) -> Optional[AssetMaintenanceHistoryModel]:
    """
    Return the single most informative history record for an asset —
    the one with the highest failure_risk_label (worst condition seen).
    Used by the ML inference pipeline to enrich feature extraction.
    """
    return (
        db.query(AssetMaintenanceHistoryModel)
        .filter(AssetMaintenanceHistoryModel.asset_id == asset_id)
        .order_by(AssetMaintenanceHistoryModel.failure_risk_label.desc())
        .first()
    )


def get_all_history_for_training(db: Session):
    """Return all rows as ORM objects for ML training."""
    return db.query(AssetMaintenanceHistoryModel).all()
